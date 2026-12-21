"""The question queue and the bot that asks it again online (D-361), for the Improvement page, which only shows them.

The owner's order (2026-12-07): the Improvement page is for watching, with no button; behind it, every question the
conversation kept on this computer got no answer for, or whose answer the Guardian flagged, waits in a queue, and a bot
asks it again of the free online model, has the Guardian check what it answers, and keeps the history of each try, right
or wrong.

The queue (data/web/improve/requery.sqlite), filled from rag/memory.py's turns (sync), which it never changes:
- a turn rag/improve.py lists as unanswered or flagged becomes a question waiting, unless a later question as close was
  answered on this computer; questions alike (SAME, multilingual E5's vectors kept with each turn, no model asked) are one,
  with every turn it was asked in;
- each turn is read once (the seen table), the old ones the first time and the new ones as they come;
- a question answered later on this computer, before the bot asked it, leaves the waiting ones as answered here.

The bot (Bot), a thread of the app, asks one question at a time, at once. The owner's order (2026-12-17, D-449): it
asks whoever is using the site, so it no longer waits for the site to be idle, keeps no time between tries and does not
rest after one, and a person's request no longer stops its try. It looks every LOOK seconds and asks when the models
are loaded (the Guardian checks its answer) and the free services are online (rag/free.py's online_status); its check
takes its turn at the engine as a person's does. Each try asks the free online model the question alone, with no
conversation, and the local Guardian checks the answer against the pages it named and those it finds
(free.answer_free). It is right when it is what rag/learned.py keeps: the full check found it grounded, with a source
that supports it and none that contradicts it, in the question's language. A right answer is kept in the library to be
given offline next time (learned.keep, when keeping is on), and the question leaves the queue; a wrong one goes to the
back of the line and is asked again at a next look, and after TRIES wrong tries it stays unresolved, until a person asks
it again.

Nothing is trained: what is kept is a document of the library, read by the next question as any other.
"""

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from truth_guardian.language import same_language
from truth_guardian.rag import improve, learned
from truth_guardian.rag.generators import NotAvailable
from truth_guardian.rag.memory import CONVERSATION

FOLDER = Path("data") / "web" / "improve"
FILE = "requery.sqlite"
SEED = Path("data") / "encyclopedia-bot"  # the live site's encyclopedia bot, a file a day (D-474)
PEOPLE = "people.json"  # beside them: what people asked on the live site, as its Improvement page showed it (D-475)
QUEUED = ("unanswered", "flagged")  # rag/improve.py's lists the bot asks again
TRIES = 3  # wrong tries before a question stays unresolved
FIRST = 10  # seconds after the app starts before the bot first looks (then it waits for the models)
LOOK = 10  # seconds between two looks of the bot: one question at a time, no other wait (D-449)
ANSWER_CHARS = 600  # of each answer kept with its try
SHOWN = 50  # questions sent to the page, newest first
STATES = ("waiting", "right", "unresolved", "answered")
# Why a try was wrong, as judge says it and the page translates it (html.improve.why.*); "error": the try itself failed.
WHY = ("no_answer", "unchecked", "made_up", "not_found", "not_grounded", "about_itself", "contradicted", "language", "theirs", "unsupported", "error")
# The reasons a wrong answer is mended for (D-466): what the check found in it, not a refusal or no answer at all.
MENDED = ("made_up", "not_found", "not_grounded", "contradicted", "unsupported")

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    language TEXT,
    kind TEXT NOT NULL,
    status TEXT,
    verdict TEXT,
    risk REAL,
    generator TEXT,
    first_answer TEXT NOT NULL DEFAULT '',
    turns TEXT NOT NULL,
    asked_at TEXT NOT NULL,
    last_at TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'waiting',
    tries INTEGER NOT NULL DEFAULT 0,
    next_at REAL NOT NULL DEFAULT 0,
    vector BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL,
    at TEXT NOT NULL,
    generator TEXT,
    answer TEXT NOT NULL DEFAULT '',
    status TEXT,
    verdict TEXT,
    risk REAL,
    sources TEXT NOT NULL DEFAULT '[]',
    right INTEGER NOT NULL,
    why TEXT,
    kept INTEGER
);
CREATE TABLE IF NOT EXISTS seen (turn_id INTEGER PRIMARY KEY);
CREATE INDEX IF NOT EXISTS attempts_question ON attempts (question_id);
"""


def _cut(text: str, limit: int = ANSWER_CHARS) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rstrip() + " …"


def _now(clock: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(clock))


def judge(answer) -> tuple[bool, str]:
    """(right, why): right when rag/learned.py would keep the answer; why says what made it wrong, in the order learned's
    record_of looks, as a word the page translates ("" when right)."""
    if learned.record_of(answer) is not None:
        return True, ""
    report = getattr(answer, "report", None)
    citations = list(getattr(answer, "citations", None) or [])
    if answer.status == "no_answer" or not (answer.text or "").strip():
        return False, "no_answer"
    if answer.status != "checked" or report is None:
        return False, "unchecked"
    if report.verdict == "hallucinated":
        # D-464: the verdict and every number stay; only its word changes. "Made up" when a source says otherwise;
        # when none does and a claim is only missing from them ("popular in bars worldwide"), "not found in the sources".
        return False, "made_up" if any(c.stance == "contradicts" for c in citations) else "not_found"
    if report.verdict != "grounded":
        return False, "not_grounded"
    if getattr(answer, "identity", None) is not None and answer.identity.claims:
        return False, "about_itself"
    if any(c.stance == "contradicts" for c in citations):
        return False, "contradicted"
    if not same_language(answer.question, answer.text):
        return False, "language"
    if any(c.stance == "supports" and getattr(c, "collection", None) == CONVERSATION for c in citations):
        return False, "theirs"
    return False, "unsupported"


class Queue:
    """The questions waiting to be asked again, and every try of each (see the module's notes)."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(SCHEMA)
        # D-466: a try the Guardian mended keeps the mended answer and each change ({"healed", "changes"}).
        if "changes" not in {row[1] for row in self._db.execute("PRAGMA table_info(attempts)")}:
            self._db.execute("ALTER TABLE attempts ADD COLUMN changes TEXT")
            self._db.commit()
        self._lock = threading.Lock()
        self._listed: tuple[int | None, list[dict]] = (-1, [])  # kept()'s list, and the last try it was made from

    def close(self) -> None:
        self._db.close()

    def seed(self, folder: Path) -> int:
        """D-474: what the encyclopedia bot asked on the live site (its daily files, kept in git), so a new copy of the project
        shows it on the Improvement page. Put in once, in a queue that holds none of the bot's own rows (turn 0). A question
        still waiting there is left out: it would be asked online again here. Returns how many questions it put in."""
        with self._lock:
            if self._db.execute("SELECT 1 FROM questions WHERE turns = '[0]' LIMIT 1").fetchone():
                return 0
        questions = [q for day in sorted(folder.glob("20*.json")) for q in json.loads(day.read_text(encoding="utf-8"))["questions"]
                     if q["state"] in ("right", "unresolved")]
        with self._lock, self._db:  # all of it or nothing
            for q in questions:
                at = q["added"][:16]
                made = self._db.execute(
                    "INSERT INTO questions (question, language, kind, first_answer, turns, asked_at, last_at, state, tries, next_at, vector)"
                    " VALUES (?, 'en', 'unanswered', '', '[0]', ?, ?, ?, ?, 0, ?)",
                    (q["question"], at, at, q["state"], len(q["tries"]), np.zeros(1, dtype=np.float32).tobytes())).lastrowid
                self._tries(made, q["tries"])
        return len(questions)

    def seed_people(self, asked: list[dict]) -> int:
        """D-475: the live site's questions of people that were asked again online, beside the bot's, each once. Their turns
        are the live site's, not this computer's: numbers below 0, so no turn here is taken for one of them."""
        with self._lock, self._db:
            have = set(self._db.execute("SELECT question, asked_at FROM questions").fetchall())
            new = [q for q in asked if q["state"] in ("right", "unresolved", "answered") and (q["question"], q["asked_at"]) not in have]
            for q in new:
                made = self._db.execute(
                    "INSERT INTO questions (question, language, kind, status, verdict, risk, generator, first_answer, turns, asked_at, last_at, state, tries, next_at, vector)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
                    (q["question"], q["language"], q["kind"], q["status"], q["verdict"], q["risk"], q["generator"], q["first_answer"] or "",
                     json.dumps([-(100 * q["id"] + n) for n in range(max(1, q["asked"]))]), q["asked_at"], q["last_at"], q["state"], q["tries"],
                     np.zeros(1, dtype=np.float32).tobytes())).lastrowid
                self._tries(made, q["attempts"])
        return len(new)

    def _tries(self, question_id: int, tries: list[dict]) -> None:
        self._db.executemany(
            "INSERT INTO attempts (question_id, at, generator, answer, status, verdict, risk, sources, right, why, kept, changes)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(question_id, a["at"], a["generator"], a["answer"], a["status"], a["verdict"], a["risk"], json.dumps(a["sources"], ensure_ascii=False),
              int(a["right"]), a["why"], None if a["kept"] is None else int(a["kept"]),
              json.dumps({"healed": a["healed"], "changes": a["changes"]}, ensure_ascii=False) if a["healed"] else None) for a in tries])

    def sync(self, memory, clock: float | None = None) -> int:
        """Reads the turns of the conversation not read yet: a failed one joins the question it is close to, or waits as
        a new one; a waiting question answered later on this computer is marked answered here. Returns the questions
        added."""
        if memory is None:
            return 0
        turns = memory.turns()
        ids, vectors = memory.asked()
        at = {turn_id: i for i, turn_id in enumerate(ids)}
        solvers = [(t.id, vectors[at[t.id]]) for t in turns if t.id in at and improve.answers(t)]
        added = 0
        with self._lock, self._db:
            seen = {row[0] for row in self._db.execute("SELECT turn_id FROM seen")}
            fresh = [t for t in turns if t.id not in seen]
            if not fresh:
                return 0
            rows = self._db.execute("SELECT id, vector, state, turns FROM questions").fetchall()
            kept = [[qid, np.frombuffer(blob, dtype=np.float32), state, json.loads(made)] for qid, blob, state, made in rows]
            for turn in fresh:
                self._db.execute("INSERT OR IGNORE INTO seen (turn_id) VALUES (?)", (turn.id,))
                if turn.id not in at or improve.kind_of(turn) not in QUEUED:
                    continue
                vector = vectors[at[turn.id]]
                if any(sid > turn.id and float(vector @ sv) >= improve.SAME for sid, sv in solvers):
                    continue  # answered later on this computer: nothing to ask
                same = next((q for q in kept if q[1].shape == vector.shape and float(q[1] @ vector) >= improve.SAME), None)
                if same is not None:
                    same[3] = sorted({*same[3], turn.id})
                    # Asked again by a person after the bot gave up on it: it is tried again, its tries kept in its history.
                    again = ", state = 'waiting', tries = 0, next_at = 0" if same[2] == "unresolved" else ""
                    self._db.execute(f"UPDATE questions SET turns = ?, last_at = ?{again} WHERE id = ?", (json.dumps(same[3]), turn.at, same[0]))
                    if again:
                        same[2] = "waiting"
                    continue
                made = self._db.execute(
                    "INSERT INTO questions (question, language, kind, status, verdict, risk, generator, first_answer, turns, asked_at, last_at, vector)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (turn.question, turn.language, improve.kind_of(turn), turn.status, turn.verdict, turn.risk, turn.generator, _cut(turn.answer),
                     json.dumps([turn.id]), turn.at, turn.at, np.asarray(vector, dtype=np.float32).tobytes()),
                )
                kept.append([made.lastrowid, vector, "waiting", [turn.id]])
                added += 1
            # A waiting question a later turn answered on this computer: answered here, the bot need not ask it.
            for qid, vector, state, made in kept:
                if state == "waiting" and any(sid > max(made) and vector.shape == sv.shape and float(vector @ sv) >= improve.SAME for sid, sv in solvers):
                    self._db.execute("UPDATE questions SET state = 'answered' WHERE id = ?", (qid,))
        return added

    def due(self) -> dict | None:
        """The waiting question to ask next, at once (D-449: none waits for a time): the one tried longest ago or never
        (next_at is its place in the line), the oldest of those."""
        with self._lock:
            row = self._db.execute("SELECT id, question, language, tries FROM questions WHERE state = 'waiting' ORDER BY next_at, id LIMIT 1").fetchone()
        return {"id": row[0], "question": row[1], "language": row[2], "tries": row[3]} if row else None

    def record(self, question_id: int, answer, right: bool, why: str, kept: bool | None, clock: float, said: str | None = None,
               changes: list[dict] | None = None) -> dict:
        """Keeps one try and moves the question on: answered online, waiting for its next try, or unresolved. said: what the
        model said when the Guardian mended it (D-466); the try keeps it, the mended answer and each change."""
        report = getattr(answer, "report", None) if answer is not None else None
        sources = [{"title": c.document, "url": c.place or "", "stance": c.stance} for c in (getattr(answer, "citations", None) or []) if c.document][:6]
        mended = json.dumps({"healed": _cut(getattr(answer, "text", "")), "changes": changes or []}, ensure_ascii=False) if said else None
        row = (question_id, _now(clock), getattr(answer, "generator", None), _cut(said or getattr(answer, "text", "")), getattr(answer, "status", None),
               getattr(report, "verdict", None), None if report is None else round(float(report.risk), 3), json.dumps(sources, ensure_ascii=False),
               int(right), why or None, None if kept is None else int(kept), mended)
        with self._lock, self._db:
            self._db.execute("INSERT INTO attempts (question_id, at, generator, answer, status, verdict, risk, sources, right, why, kept, changes)"
                             " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", row)
            tries = self._db.execute("SELECT tries FROM questions WHERE id = ?", (question_id,)).fetchone()[0] + 1
            if right:
                state, next_at = "right", 0.0
            elif tries >= TRIES:
                state, next_at = "unresolved", 0.0
            else:
                state, next_at = "waiting", clock  # to the back of the line: the others waiting are asked first
            self._db.execute("UPDATE questions SET tries = ?, state = ?, next_at = ? WHERE id = ?", (tries, state, next_at, question_id))
        return {"state": state, "tries": tries}

    def report(self, owner: bool, start: int = 0) -> dict:
        """The page's list: how many questions in each state and SHOWN of them, newest first, from start (D-459, D-462: the
        page pages through them fifty at a time) with each try; owner False gives the counts alone (the app asks for everything since D-449)."""
        with self._lock:
            states = dict(self._db.execute("SELECT state, COUNT(*) FROM questions GROUP BY state").fetchall())
            count = sum(states.values())
            rows = self._db.execute(
                "SELECT id, question, language, kind, status, verdict, risk, generator, first_answer, turns, asked_at, last_at, state, tries, next_at"
                " FROM questions ORDER BY last_at DESC, id DESC LIMIT ? OFFSET ?", (SHOWN if owner else 0, max(0, start))).fetchall()
            tries = {}
            for qid, *rest in self._db.execute(
                    "SELECT question_id, at, generator, answer, status, verdict, risk, sources, right, why, kept, changes FROM attempts"
                    f" WHERE question_id IN ({','.join('?' * len(rows))}) ORDER BY id", [r[0] for r in rows]).fetchall() if rows else []:
                at, generator, text, status, verdict, risk, sources, right, why, kept, mended = rest
                mended = json.loads(mended) if mended else {}
                tries.setdefault(qid, []).append({
                    "at": at, "generator": generator, "answer": text, "status": status, "verdict": verdict, "risk": risk,
                    "sources": json.loads(sources), "right": bool(right), "why": why, "kept": None if kept is None else bool(kept),
                    "healed": mended.get("healed"), "changes": mended.get("changes", []),
                })
        items = [{
            "id": r[0], "question": r[1], "language": r[2], "kind": r[3], "status": r[4], "verdict": r[5], "risk": r[6], "generator": r[7],
            "first_answer": r[8], "asked": len(json.loads(r[9])), "asked_at": r[10], "last_at": r[11], "state": r[12], "tries": r[13],
            "next": None, "attempts": tries.get(r[0], []),  # D-449: a waiting question is asked at the bot's next looks, at no set time
        } for r in rows]
        return {"count": count, "states": {name: states.get(name, 0) for name in STATES}, "items": items, "max_tries": TRIES}

    def bots(self) -> list[dict]:
        """D-468: the encyclopedia bot's questions (its rows hold the turn 0), newest first, each with the first answer it
        got (None before its first try; mended: the Guardian corrected that answer, so the model's own was flagged)."""
        with self._lock:
            rows = self._db.execute("SELECT id, question, language, asked_at, last_at, state, tries FROM questions WHERE turns = '[0]' ORDER BY id DESC").fetchall()
            first: dict[int, dict] = {}
            for qid, at, status, verdict, risk, generator, answer, mended, sources in self._db.execute(
                    "SELECT question_id, at, status, verdict, risk, generator, answer, changes, sources FROM attempts"
                    " WHERE question_id IN (SELECT id FROM questions WHERE turns = '[0]') ORDER BY id"):
                first.setdefault(qid, {"at": at, "status": status, "verdict": verdict, "risk": risk, "generator": generator, "answer": answer,
                                       "mended": bool(mended and json.loads(mended).get("changes")), "sources": json.loads(sources or "[]")})
        return [{"id": r[0], "question": r[1], "language": r[2], "asked_at": r[3], "last_at": r[4], "state": r[5], "tries": r[6], "first": first.get(r[0])}
                for r in rows]

    def kept(self) -> list[dict]:
        """D-474: the bot's answers that were kept, newest first, one a question, as learned.items lists the library's: the
        library holds only the newest MAX_KEPT, and this record keeps every one with its sources."""
        with self._lock:
            newest = self._db.execute("SELECT MAX(id) FROM attempts").fetchone()[0]
            if self._listed[0] != newest:
                rows = self._db.execute(
                    "SELECT q.id, q.question, q.language, a.at, a.answer, a.sources, a.changes FROM attempts a JOIN questions q ON q.id = a.question_id"
                    " WHERE a.kept = 1 AND q.turns = '[0]' ORDER BY a.id DESC").fetchall()
                found: dict[str, dict] = {}
                for qid, question, language, at, text, sources, changes in rows:
                    healed = json.loads(changes).get("healed") if changes else None
                    found.setdefault(learned.key(question), {
                        "id": f"bot-{qid}", "question": question, "added_at": at, "language": language, "seed": False, "by": "bot",
                        "answer": healed or text or None, "links": improve._links(json.loads(sources or "[]"))})
                self._listed = (newest, list(found.values()))
            return self._listed[1]

    def states(self) -> dict[int, str]:
        """D-468: for each turn of the conversation whose question the bot asks again, where that question stands."""
        with self._lock:
            rows = self._db.execute("SELECT turns, state FROM questions WHERE turns != '[0]'").fetchall()
        return {int(turn_id): state for turns, state in rows for turn_id in json.loads(turns)}

    def growth(self) -> dict[str, int]:
        """How many questions joined the queue in each hour ("YYYY-MM-DD HH" of asked_at), for About's candles (D-461)."""
        with self._lock:
            return dict(self._db.execute("SELECT substr(asked_at, 1, 13), COUNT(*) FROM questions GROUP BY 1 ORDER BY 1").fetchall())


class Bot:
    """Asks the queue's questions again, one at a time, at once, whoever uses the site (see the module's notes). Each
    part is given, so the tests run it with no network, no models and no clock:
    - sync(): reads the conversation's new turns into the queue;
    - ready(): whether the models are loaded, so the Guardian can check an answer;
    - online(): whether the free services answer;
    - ask(question, cancelled): the online answer, checked (free.answer_free);
    - keep(record): keeps a right answer to be given offline (learned.keep); True when kept, False when keeping is off;
    - files(): tries once more a file that could not be added; True when it tried one;
    - note(what, text): a line of the activity log."""

    def __init__(self, queue: Queue, ask: Callable, keep: Callable[[dict], bool], ready: Callable[[], bool], online: Callable[[], bool],
                 sync: Callable[[], object] | None = None, files: Callable[[], bool] | None = None, note: Callable[[str, str], None] | None = None,
                 clock: Callable[[], float] = time.time, mend: Callable | None = None):
        self.queue, self.ask, self.keep, self.ready, self.online = queue, ask, keep, ready, online
        self.sync, self.files, self.note, self.clock = sync, files, note or (lambda what, text: None), clock
        # D-466: mend(answer, cancelled) -> (mended answer or None, changes): the Guardian corrects a wrong answer's wrong part.
        self.mend = mend
        self.asking: threading.Event | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def interrupt(self) -> None:
        """The app closes: the try under way stops, and is not counted (a person's request no longer stops it, D-449)."""
        asking = self.asking
        if asking is not None:
            asking.set()

    def step(self) -> str:
        """One look: what the bot did ("loading", "file", "nothing", "offline", "stopped", "right", "wrong"). It asks at
        once: no wait for the site to be idle, no rest after a try (D-449)."""
        if not self.ready():
            return "loading"
        if self.sync is not None:
            self.sync()
        if self.files is not None and self.files():
            return "file"
        item = self.queue.due()
        if item is None:
            return "nothing"
        if not self.online():
            return "offline"
        from truth_guardian.web.engine import Cancelled

        self.asking = asking = threading.Event()
        try:
            found = self.ask(item["question"], asking)
        except NotAvailable as e:
            self.note("offline", str(e)[:200])
            return "offline"
        except Cancelled:
            return "stopped"
        except Exception as e:  # a try that failed is a wrong try, so a question that always fails ends unresolved
            if asking.is_set():
                return "stopped"
            self.queue.record(item["id"], None, False, "error", None, self.clock())
            self.note("error", f"{type(e).__name__}: {e}"[:200])
            return "wrong"
        finally:
            self.asking = None
        right, why = judge(found)
        said, changes = None, []
        if not right and self.mend is not None and why in MENDED:
            # D-466 (the owner's rule): an answer right but for a part is taken, its wrong part struck through and the
            # sources' words put in its place, when the mended answer is judged grounded; the page shows both.
            self.asking = asking = threading.Event()
            try:
                healed, changes = self.mend(found, asking)
            except Exception as e:  # mending is a help: the try stays wrong
                if asking.is_set():
                    return "stopped"
                healed, changes = None, []
                self.note("error", f"mend: {type(e).__name__}: {e}"[:200])
            finally:
                self.asking = None
            if healed is not None:  # mended, or nearly right as it stands (D-467): heal_online takes it only then
                said, found, right, why = found.text, healed, True, ""
            else:
                changes = []
        kept = None
        if right:
            record = learned.record_of(found, nearly=said is not None)
            try:
                kept = bool(self.keep(record)) if record is not None else None
            except (OSError, ValueError, RuntimeError):
                kept = None  # keeping is a help; the try is right all the same
        moved = self.queue.record(item["id"], found, right, why, kept, self.clock(), said, changes)
        self.note("right" if right else "wrong", f"{item['question'][:80]} · {moved['state']} · try {moved['tries']}")
        return "right" if right else "wrong"

    def _run(self, first: float, look: float) -> None:
        if self._stop.wait(first):
            return
        while not self._stop.is_set():
            try:
                self.step()
            except Exception as e:  # the bot never stops the app
                self.note("error", f"{type(e).__name__}: {e}"[:200])
            self._stop.wait(look)

    def start(self, first: float = FIRST, look: float = LOOK) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, args=(first, look), name="requery", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.interrupt()


def people(root: Path) -> dict:
    """D-475: what people asked on the live site, read from its Improvement page: {"groups": {kind: the page's groups},
    "queue": those asked again online, with each try}; empty lists without the file."""
    found = {"groups": {}, "queue": []}
    try:
        return {**found, **json.loads((root / SEED / PEOPLE).read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        return found


def open_queue(root: Path) -> Queue:
    queue = Queue(root / FOLDER / FILE)
    try:
        queue.seed(root / SEED)
        queue.seed_people(people(root)["queue"])
    except (OSError, ValueError, KeyError, TypeError):
        pass  # a file missing or broken: the queue opens without the bot's questions
    return queue
