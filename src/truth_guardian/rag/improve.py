"""The improvement loop and the knowledge's life (D-358): what the conversation kept on this computer shows the library
lacks, and the state of each document in it, for the owner's Improvement page (js/improve.js).

The questions, from rag/memory.py's turns (what each answer shown was, its status, the Guardian's verdict and risk, the
model that wrote it and its sources):
- unanswered: nothing held an answer (status no_data, no_answer or not_in_documents), or no answer was written;
- flagged: the Guardian found the answer shown made up, or its risk high;
- online only: an online model answered and no passage of the library (the person's documents, the project's, or what
  was learned online) was among its sources, so a document on it would let the library answer.
Questions alike are grouped by the vectors kept with each turn (multilingual E5), no model asked. Measured on the
owner's memory (19 turns, 2026-12-07): the same question put two ways stood 0.967 apart, different ones 0.925 or less,
but for "what is my name?" and "what is your name?" at 0.974, which E5 does not tell apart; the same question in two
languages stood near 0.90, so those stay in groups of their own. A group is answered once a later question as close was
answered from this computer (the library, what was learned, or the local model) and not found made up: it leaves the
list and is counted as answered.

Documents the check found contradicting an answer it found grounded may be out of date: they are listed to be read again.

The knowledge's life: each of the person's documents with its state (read, read with doubts, nothing read), whether a
person reviewed what was read, and its versions (documents of the same name, newest last: an older one still answers
until it is removed); the readings waiting for review; and the files that could not be added, kept to be tried again
(RetryQueue).

Until D-449 the page showed all of it only on the owner's computer and the counts alone elsewhere. Since D-449 (the
owner's order, 2026-12-17) it shows everything to every visitor: the page is how the judges see the questions the team
asked, how the loop answered them and what it kept; nothing of it is hidden.

Since D-361 the page only shows, with no button: the unanswered and flagged questions wait in a queue that a bot asks
again online, each try kept, right or wrong (rag/requery.py; since D-449 at once, whoever uses the site), and a file
that could not be added is tried once more by itself.
"""

import hashlib
import json
import re
import secrets
import threading
import time
from pathlib import Path

import numpy as np

from truth_guardian.rag.library import LEARNED, MINE, PROJECT

SAME = 0.95  # questions at least this close are one question (see above)
RISKY = 0.5  # an answer's risk from which it is listed with the flagged ones
LIBRARY = (MINE, PROJECT, LEARNED)
UNANSWERED = ("no_data", "no_answer", "not_in_documents")
ANSWERED = ("checked", "healed", "light", "opinion")
OURS = ("local", "learned", "Truth Guardian")  # the writers on this computer (rag/generators.py, rag/answer.py)
KINDS = ("unanswered", "flagged", "online")
SHOWN = 50  # groups, documents or files of each list sent to the page, newest first
FOLDER = Path("data") / "web" / "retry"
MAX_KEPT = 10  # files kept to be tried again; the oldest goes first
_ID = re.compile(r"^[0-9a-f]{12}$")


def _from_library(turn) -> bool:
    return any(s.get("collection") in LIBRARY and s.get("stance") != "contradicts" for s in turn.sources)


def kind_of(turn) -> str | None:
    """Which list a turn belongs on, or None when the answer shown came from this computer and passed."""
    if turn.status == "stopped":
        return None
    if turn.status in UNANSWERED or not (turn.answer or "").strip():
        return "unanswered"
    if turn.verdict == "hallucinated" or (turn.risk is not None and turn.risk >= RISKY):
        return "flagged"
    if turn.generator and turn.generator not in OURS and not _from_library(turn):
        return "online"
    return None


def answers(turn) -> bool:
    """Whether this turn was answered from this computer, so the questions like it before it count as answered."""
    return turn.status in ANSWERED and kind_of(turn) is None


def _library_sources(turns) -> list[str]:
    seen = []
    for turn in turns:
        for s in turn.sources:
            title = s.get("title")
            if s.get("collection") in LIBRARY and title and title not in seen:
                seen.append(title)
    return seen[:3]


def bot_kind(bot: dict) -> str | None:
    """D-468: the list an encyclopedia bot's question joins, by the first answer it got, as kind_of does for a turn; None
    before its first try."""
    first = bot.get("first")
    if not first:
        return None
    if first.get("status") in UNANSWERED or not (first.get("answer") or "").strip():
        return "unanswered"
    if first.get("mended") or first.get("verdict") == "hallucinated" or (first.get("risk") is not None and first["risk"] >= RISKY):
        return "flagged"
    return "online"


LINE = 1_200  # the most of an answer a list shows when its question is opened (D-469)


def _links(sources) -> list[dict]:
    """D-469: a turn's or a try's sources as the page links them: {"title", "url"}, at most six, each once."""
    out, seen = [], set()
    for s in sources or []:
        title, url = str(s.get("title") or ""), str(s.get("url") or "")
        if (title or url) and (title, url) not in seen:
            seen.add((title, url))
            out.append({"title": title, "url": url})
    return out[:6]


def _newest(group: dict) -> str:
    return str(group.get("last") or "").replace("T", " ")[:19]


def _words(question: str) -> str:
    return " ".join(re.findall(r"\w+", question.casefold()))


def questions(turns: list, ids: list[int], vectors: np.ndarray, start: dict | None = None, upto: int = SHOWN, bots: list[dict] | None = None,
              states: dict[int, str] | None = None, people: dict[str, list[dict]] | None = None) -> dict:
    """The three lists of questions, each a list of groups newest first: {kind: {"groups", "count", "asked", "answered"}};
    each sends upto groups from its start (D-462). D-468: the encyclopedia bot's questions (rag/requery.py's Queue.bots)
    join them by their first answer, with that answer, and every group says who asked it ("by": people or bot) and where
    the bot's asking it again stands ("state", from Queue.states for the people's). D-475: people, the live site's own groups (rag/requery.py's people), join them in a
    copy of the project; one whose question was asked on this computer too is not listed twice."""
    here = {_words(turn.question) for turn in turns} if people else set()
    at = {turn_id: i for i, turn_id in enumerate(ids)}
    found = {kind: [] for kind in KINDS}
    for turn in reversed(turns):
        kind = kind_of(turn)
        if kind is None or turn.id not in at:
            continue
        vector = vectors[at[turn.id]]
        group = next((g for g in found[kind] if float(g["vector"] @ vector) >= SAME), None)
        if group is None:
            group = {"vector": vector, "turns": []}
            found[kind].append(group)
        group["turns"].append(turn)
    solvers = [(turn.id, vectors[at[turn.id]]) for turn in turns if turn.id in at and answers(turn)]
    out = {}
    for kind, groups in found.items():
        open_, answered = [], 0
        for group in groups:
            members = group["turns"]  # newest first
            if any(turn_id > members[0].id and float(group["vector"] @ v) >= SAME for turn_id, v in solvers):
                answered += 1
                continue
            newest = members[0]
            risks = [t.risk for t in members if t.risk is not None]
            open_.append({
                "id": newest.id, "ids": [t.id for t in members], "count": len(members), "question": newest.question,
                "first": members[-1].at, "last": newest.at, "languages": sorted({t.language for t in members if t.language}),
                "status": newest.status, "verdict": newest.verdict, "risk": max(risks) if risks else None,
                "generator": newest.generator, "sources": _library_sources(members), "by": "people", "answer": (newest.answer or "")[:LINE] or None,
                "links": _links(newest.sources),
                "state": next((states[t.id] for t in members if states and t.id in states), None),
            })
        for bot in bots or []:
            first = bot.get("first") or {}
            if bot_kind(bot) == kind:
                open_.append({
                    "id": bot["id"], "ids": [], "count": 1, "question": bot["question"], "first": bot["asked_at"], "last": first.get("at") or bot["last_at"],
                    "languages": [bot.get("language") or "en"], "status": first.get("status"), "verdict": first.get("verdict"), "risk": first.get("risk"),
                    "generator": first.get("generator"), "sources": [], "by": "bot", "answer": (first.get("answer") or "")[:LINE] or None, "state": bot["state"],
                    "links": _links(first.get("sources") or []),
                })
        open_ += [g for g in (people or {}).get(kind, []) if _words(g["question"]) not in here]
        open_.sort(key=_newest, reverse=True)
        s = max(0, (start or {}).get(kind, 0))
        out[kind] = {"groups": open_[s:s + upto], "count": len(open_), "asked": sum(g["count"] for g in open_), "answered": answered}
    return out


def disagreeing(turns: list, entries: list) -> list[dict]:
    """The library's documents that contradicted an answer the check found grounded, most often first."""
    found: dict[tuple[str, str], dict] = {}
    for turn in turns:
        if turn.verdict != "grounded":
            continue
        for s in turn.sources:
            title, collection = s.get("title"), s.get("collection")
            if collection in LIBRARY and title and s.get("stance") == "contradicts":
                item = found.setdefault((collection, title), {"title": title, "collection": collection, "count": 0})
                item["count"] += 1
                item.update(question=turn.question, at=turn.at)
    for item in found.values():
        same = [e for e in entries if e.collection == item["collection"] and e.name == item["title"]]
        item["document_id"] = same[-1].id if same else None  # the newest of that name, which the person may remove
    return sorted(found.values(), key=lambda item: (-item["count"], item["title"].casefold()))


def state(entry) -> str:
    if not entry.passages:
        return "empty"
    return "doubts" if entry.concerns else "ready"


def files(entries: list, start: dict | None = None, upto: int = SHOWN) -> dict:
    """The person's documents, newest first, each with its state and version, and the names held more than once."""
    mine = [e for e in entries if e.collection == MINE]
    by_name: dict[str, list] = {}
    for entry in mine:
        by_name.setdefault(entry.name.casefold(), []).append(entry)  # oldest first, as the library lists them
    items = []
    for entry in reversed(mine):
        same = by_name[entry.name.casefold()]
        version = same.index(entry) + 1
        items.append({
            "id": entry.id, "name": entry.name, "kind": entry.kind, "pages": entry.pages, "language": entry.language,
            "added_at": entry.added_at, "passages": entry.passages, "reader": entry.reader, "state": state(entry),
            "concerns": [line for line in (entry.concerns or "").splitlines() if line.strip()][:3], "reviewed": bool(entry.reviewed_at),
            "version": version, "versions": len(same),
        })
    versions = [
        {"name": same[-1].name, "versions": [{"id": e.id, "added_at": e.added_at, "passages": e.passages, "version": n, "latest": n == len(same)}
                                             for n, e in reversed(list(enumerate(same, 1)))]}
        for same in by_name.values() if len(same) > 1
    ]
    versions.sort(key=lambda v: v["versions"][0]["added_at"], reverse=True)
    states = {name: sum(1 for item in items if item["state"] == name) for name in ("ready", "doubts", "empty")}
    collections = {name: sum(1 for e in entries if e.collection == name) for name in LIBRARY}
    s, v = max(0, (start or {}).get("state", 0)), max(0, (start or {}).get("versions", 0))
    return {"items": items[s:s + upto], "count": len(items), "states": states, "collections": collections,
            "versions": {"items": versions[v:v + upto], "count": len(versions)}}


class RetryQueue:
    """Files that could not be added to the person's documents, kept on this computer to be tried again: the file
    itself, its name, why it failed and how often, at most MAX_KEPT, the oldest going first. The same file failing again
    is one entry, tried once more."""

    def __init__(self, folder: Path):
        self.folder = folder
        self._lock = threading.Lock()

    @property
    def _list_file(self) -> Path:
        return self.folder / "queue.json"

    def _read(self) -> list[dict]:
        try:
            items = json.loads(self._list_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [item for item in items if isinstance(item, dict) and _ID.match(str(item.get("id", ""))) and (self.folder / f"{item['id']}.bin").is_file()]

    def _write(self, items: list[dict]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        part = self._list_file.with_suffix(".part")
        part.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        part.replace(self._list_file)

    def keep(self, name: str, data: bytes, reason: str, languages=(), describe: bool = True) -> dict:
        digest = hashlib.sha256(data).hexdigest()
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        with self._lock:
            items = self._read()
            item = next((i for i in items if i.get("sha256") == digest and i.get("name") == name), None)
            if item is not None:
                items.remove(item)
                item.update(reason=reason, at=now, tries=int(item.get("tries", 1)) + 1)
            else:
                item = {"id": secrets.token_hex(6), "name": name, "sha256": digest, "bytes": len(data), "reason": reason, "at": now, "tries": 1,
                        "languages": list(languages), "describe": bool(describe)}
                self.folder.mkdir(parents=True, exist_ok=True)
                (self.folder / f"{item['id']}.bin").write_bytes(data)
            items.append(item)
            for old in items[:-MAX_KEPT]:
                (self.folder / f"{old['id']}.bin").unlink(missing_ok=True)
            self._write(items[-MAX_KEPT:])
        return item

    def items(self) -> list[dict]:
        """Newest first, without the file."""
        with self._lock:
            return [{key: value for key, value in item.items() if key != "sha256"} for item in reversed(self._read())]

    def get(self, item_id: str) -> tuple[dict, bytes] | None:
        if not _ID.match(item_id or ""):
            return None
        with self._lock:
            item = next((i for i in self._read() if i["id"] == item_id), None)
            if item is None:
                return None
            return item, (self.folder / f"{item_id}.bin").read_bytes()

    def failed_again(self, item_id: str, reason: str) -> None:
        with self._lock:
            items = self._read()
            for item in items:
                if item["id"] == item_id:
                    item.update(reason=reason, at=time.strftime("%Y-%m-%dT%H:%M:%S"), tries=int(item.get("tries", 1)) + 1)
            self._write(items)

    def drop(self, item_id: str) -> bool:
        if not _ID.match(item_id or ""):
            return False
        with self._lock:
            items = self._read()
            kept = [item for item in items if item["id"] != item_id]
            if len(kept) == len(items):
                return False
            (self.folder / f"{item_id}.bin").unlink(missing_ok=True)
            self._write(kept)
        return True


def _hour(at) -> str | None:
    """The hour of a time written "YYYY-MM-DD HH:MM" or "YYYY-MM-DDTHH:MM:SS", as "YYYY-MM-DD HH"."""
    text = str(at or "")
    return text[:13].replace("T", " ") if len(text) >= 13 else None


def growth(memory, library, queue: RetryQueue, learned: list[dict], requery: dict[str, int], bots: list[dict] | None = None,
           people: dict[str, list[dict]] | None = None) -> dict[str, dict[str, int]]:
    """For About's candles under How the models got better (D-461): each list of the page, how many of what it holds now
    joined it in each hour, by the time each first came (a group by its first question). requery: the queue's own
    counts (rag/requery.py's Queue.growth). Their sum is the list's count, so the last candle closes on it."""
    def count(times) -> dict[str, int]:
        out: dict[str, int] = {}
        for at in times:
            if (hour := _hour(at)):
                out[hour] = out.get(hour, 0) + 1
        return out
    turns = memory.turns() if memory is not None else []
    ids, vectors = memory.asked() if memory is not None else ([], np.zeros((0, 1), dtype=np.float32))
    entries = library.documents() if library is not None else []
    asked = questions(turns, ids, vectors, None, 10 ** 9, bots, None, people)
    found = {kind: count(g["first"] for g in asked.get(kind, {}).get("groups", [])) for kind in ("unanswered", "flagged", "online")}
    mine = files(entries, None, 10 ** 9)
    found.update({
        "requery": dict(requery), "learned": count(item["added_at"] for item in learned),
        "disagree": count(item["at"] for item in disagreeing(turns, entries)), "state": count(item["added_at"] for item in mine["items"]),
        "waiting": count(item["at"] for item in queue.items()), "versions": count(v["versions"][0]["added_at"] for v in mine["versions"]["items"]),
    })
    return found


def _with_answers(library, items: list[dict], root) -> list[dict]:
    """D-469: the kept answers shown, each with its words and its sources' links, for the page to open on a click."""
    if library is None:
        return items
    from truth_guardian.rag import learned

    return [{**item, **learned.shown(library, item.get("question", ""), root)} for item in items]


def report(memory, library, queue: RetryQueue, owner: bool, learned: list[dict], requery: dict | None = None, start: dict | None = None,
           bots: list[dict] | None = None, states: dict[int, str] | None = None, root=None, people: dict[str, list[dict]] | None = None) -> dict:
    """The page's whole report. memory or library is None when it cannot open (no multilingual E5): its lists are empty.
    requery: the questions asked again online (rag/requery.py's Queue.report, D-361). owner False: every list is emptied
    and the counts stay (the app asks for everything since D-449). Each list sends SHOWN items, newest first (D-459), from the
    place start gives for it ({list: offset}, D-462: the page pages through a long list fifty at a time); the counts are
    always the whole list's."""
    at = {name: max(0, n) for name, n in (start or {}).items()}
    upto = SHOWN
    turns = memory.turns() if memory is not None else []
    ids, vectors = memory.asked() if memory is not None else ([], np.zeros((0, 1), dtype=np.float32))
    entries = library.documents() if library is not None else []
    found = {
        "owner": owner,
        "turns": len(turns),
        "questions": questions(turns, ids, vectors, at, upto, bots, states, people),
        "learned": {"items": _with_answers(library, learned[at.get("learned", 0):at.get("learned", 0) + upto], root), "count": len(learned)},
        "disagree": {"items": (items := disagreeing(turns, entries))[at.get("disagree", 0):at.get("disagree", 0) + upto], "count": len(items)},
        "files": files(entries, at, upto),
        "waiting": {"retry": (retry := queue.items()), "drafts": (drafts := library.drafts() if library is not None else []), "count": len(retry) + len(drafts)},
        "requery": requery or {"count": 0, "states": {}, "items": [], "max_tries": 0},
    }
    if not owner:
        for part in found["questions"].values():
            part["groups"] = []
        for name in ("learned", "disagree"):
            found[name]["items"] = []
        found["files"]["items"], found["files"]["versions"]["items"] = [], []
        found["waiting"] = {"retry": [], "drafts": [], "count": found["waiting"]["count"]}
        found["requery"] = {**found["requery"], "items": []}
    return found
