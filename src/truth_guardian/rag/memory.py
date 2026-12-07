"""The conversation's memory (D-252): every question asked in the chat and the answer it got are kept on this computer, so
the Guardian remembers what was said after the page is reloaded or the app restarted, in each of the site's seven languages.

The owner's case (2026-12-01): he told the online chat his name, asked it later, and the free model answered that it
could not know: it had been sent the question alone. Now:

- the online model is given the conversation (rag/free.py): the latest turns as they were said, and the earlier turns
  closest to the question by meaning (multilingual E5, so a question in Persian finds what was said in English);
- the person's own words become a source the Guardian checks the answer against, labelled as theirs, when they hold a
  word of the answer that the question does not (the name, the number): "your name is Majid" is checked against "my name
  is Majid", and the report says the answer rests on what the person said, not on a public source;
- when the online model has no answer, or does not answer, the Guardian looks again on this computer and says so when
  nothing holds one (rag/recall.py).

E5's closeness alone does not pick the right turn: measured on the owner's question in the seven languages, the Persian
"how old am I?" sat closer to "What is my name?" than "My name is Majid." did (0.834 against 0.825). So the online model
is given the closest turns and left to judge them, and a turn becomes a source only by the words it shares with the answer.

Nothing is trained in the app: this computer has no GPU, and every training runs on Kaggle (the owner's rule,
2026-11-27). What is kept also makes training examples for the next round there (training_examples,
scripts/chat_training_set.py): each answer the full check found grounded with a source that supports it, or hallucinated
with one that contradicts it, beside that source, as P6 learned (question, passage, answer, label). The questions stay on
this computer: the ready-made package leaves this folder out (scripts/build_portable.py).
"""

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from truth_guardian.language import detect
from truth_guardian.names import MIN_SKELETON, skeleton
from truth_guardian.rag.library import Hit
from truth_guardian.rag.words import terms

FOLDER = Path("data") / "web" / "memory"
# The collection the person's words carry as a source, beside the library's mine, project and learned.
CONVERSATION = "conversation"
MAX_TURNS = 2_000  # the oldest go past this
RECENT = 6  # the latest turns, given to the online model as they were said
EARLIER = 6  # and the earlier turns closest to the question
TURN_CHARS = 600  # of each turn told to a model, as rag/answer.py's HISTORY_CHARS
SAID = 4  # the person's turns closest to the question, beside the latest ones, that may become sources
SOURCES = 3  # at most this many of the person's turns are checked against
KEPT_SOURCES = 4  # of each answer's sources kept with it, for the training examples
SOURCE_CHARS = 900
TITLE = "Your words in this conversation ({at})"
SCHEMA = """
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL, language TEXT, status TEXT,
    verdict TEXT, risk REAL, generator TEXT, sources TEXT NOT NULL DEFAULT '[]', asked BLOB NOT NULL, answered BLOB NOT NULL
);
"""
_COLUMNS = "id, at, question, answer, language, status, verdict, risk, generator, sources"


class Turn(NamedTuple):
    id: int
    at: str
    question: str
    answer: str
    language: str | None
    status: str | None
    verdict: str | None
    risk: float | None
    generator: str | None
    sources: list[dict]


class Context(NamedTuple):
    """What the online model is given of the conversation (rag/free.py)."""

    messages: list[dict]  # the latest turns as they were said, oldest first
    earlier: str  # the earlier turns closest to the question, for the model's instructions
    said: list[dict]  # the person's words that may become sources: {"title", "text", "at"}


def _field(item: Any, name: str, default: Any = None) -> Any:
    """A field of an Answer, a dict, or a stand-in."""
    if item is None:
        return default
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


def _cut(text: str, limit: int = TURN_CHARS) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rstrip() + " …"


def _turn(row: tuple) -> Turn:
    return Turn(*row[:9], json.loads(row[9] or "[]"))


class Memory:
    def __init__(self, path: Path, encode: Callable[[list[str], str], np.ndarray]):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.encode = encode
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()
        self._index: tuple[list[int], np.ndarray, np.ndarray] | None = None

    def close(self) -> None:
        self._db.close()

    def add(self, question: str, answer: Any) -> Turn | None:
        """Keeps a question and the answer the page showed for it (rag/answer.py's Answer, or its dict): its text, status,
        verdict, risk, model and up to KEPT_SOURCES of its sources, those the check judged first."""
        question = str(question or "").strip()
        if not question:
            return None
        text = str(_field(answer, "text", "") or "").strip()
        report = _field(answer, "report")
        risk = _field(report, "risk")
        citations = list(_field(answer, "citations", []) or [])
        citations.sort(key=lambda c: _field(c, "stance") not in ("supports", "contradicts"))
        sources = [
            {"title": str(_field(c, "document", "") or ""), "url": str(_field(c, "place", "") or ""), "text": _cut(_field(c, "text", ""), SOURCE_CHARS),
             "stance": _field(c, "stance"), "collection": _field(c, "collection")}
            for c in citations[:KEPT_SOURCES]
        ]
        language = detect(question).code or detect(f"{question} {text}").code
        vectors = np.asarray(self.encode([question, text or question], "passage"), dtype=np.float32)
        row = (time.strftime("%Y-%m-%d %H:%M"), question, text, language, _field(answer, "status"), _field(report, "verdict"),
               None if risk is None else round(float(risk), 3), _field(answer, "generator"), json.dumps(sources, ensure_ascii=False),
               vectors[0].tobytes(), vectors[1].tobytes())
        with self._lock, self._db:
            made = self._db.execute("INSERT INTO turns (at, question, answer, language, status, verdict, risk, generator, sources, asked, answered) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", row)
            self._db.execute("DELETE FROM turns WHERE id NOT IN (SELECT id FROM turns ORDER BY id DESC LIMIT ?)", (MAX_TURNS,))
            self._index = None
        return self.get(made.lastrowid)

    def get(self, turn_id: int) -> Turn | None:
        with self._lock:
            row = self._db.execute(f"SELECT {_COLUMNS} FROM turns WHERE id = ?", (turn_id,)).fetchone()
        return _turn(row) if row else None

    def turns(self) -> list[Turn]:
        with self._lock:
            return [_turn(row) for row in self._db.execute(f"SELECT {_COLUMNS} FROM turns ORDER BY id")]

    def recent(self, n: int = RECENT) -> list[Turn]:
        """The latest n turns, oldest first."""
        with self._lock:
            rows = self._db.execute(f"SELECT {_COLUMNS} FROM turns ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [_turn(row) for row in reversed(rows)]

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM turns").fetchone()[0]

    def _vectors(self) -> tuple[list[int], np.ndarray, np.ndarray]:
        """Each turn's id and the vectors of its words and of its answer, oldest first, read once; call with the lock held."""
        if self._index is None:
            rows = self._db.execute("SELECT id, asked, answered FROM turns ORDER BY id").fetchall()
            ids = [row[0] for row in rows]
            asked = np.stack([np.frombuffer(row[1], dtype=np.float32) for row in rows]) if rows else np.zeros((0, 1), dtype=np.float32)
            answered = np.stack([np.frombuffer(row[2], dtype=np.float32) for row in rows]) if rows else np.zeros((0, 1), dtype=np.float32)
            self._index = (ids, asked, answered)
        return self._index

    def asked(self) -> tuple[list[int], np.ndarray]:
        """Each turn's id and the vector of the person's words, oldest first, with no model asked: the Improvement page
        groups questions alike by them (rag/improve.py, D-358)."""
        with self._lock:
            ids, asked, _ = self._vectors()
        return ids, asked

    def closeness(self, query: str) -> tuple[list[int], np.ndarray, np.ndarray]:
        """Each turn's id, and how close the person's words and the answer are to the query."""
        with self._lock:
            ids, asked, answered = self._vectors()
        if not ids:
            return [], np.zeros(0), np.zeros(0)
        vector = np.asarray(self.encode([query], "query")[0], dtype=np.float32)
        return ids, asked @ vector, answered @ vector

    def closest(self, query: str, k: int, said_only: bool = False) -> list[tuple[Turn, float]]:
        """The k turns closest to the query, closest first: by the person's words, and with said_only False also by the answer."""
        ids, asked, answered = self.closeness(query)
        return self.ranked(ids, asked if said_only else np.maximum(asked, answered), k)

    def ranked(self, ids: list[int], score: np.ndarray, k: int) -> list[tuple[Turn, float]]:
        found = [(self.get(ids[i]), float(score[i])) for i in np.argsort(-score, kind="stable")[:k]] if ids else []
        return [(turn, similarity) for turn, similarity in found if turn is not None]

    def items(self, limit: int = 50) -> list[dict]:
        """The latest turns, newest first, for the API."""
        with self._lock:
            rows = self._db.execute(f"SELECT {_COLUMNS} FROM turns ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{key: value for key, value in _turn(row)._asdict().items() if key != "sources"} for row in rows]

    def forget(self, turn_id: int) -> bool:
        with self._lock, self._db:
            removed = self._db.execute("DELETE FROM turns WHERE id = ?", (turn_id,)).rowcount
            self._index = None
        return bool(removed)

    def clear(self) -> int:
        with self._lock, self._db:
            removed = self._db.execute("DELETE FROM turns").rowcount
            self._index = None
        return removed


def open_memory(root: Path, encode: Callable[[list[str], str], np.ndarray]) -> Memory:
    return Memory(root / FOLDER / "memory.sqlite", encode)


def _said(turn: Turn) -> dict:
    return {"title": TITLE.format(at=turn.at), "text": turn.question, "at": turn.at}


def _given(turn: Turn) -> str:
    """The answer a model may go on from: none when it only said that nothing holds one, which a model given it wrote back
    as its answer to the next question in the owner's trial."""
    return "" if turn.status in ("no_data", "not_in_documents") else turn.answer


def context(memory: Memory | None, question: str) -> Context:
    """The latest RECENT turns as messages, the EARLIER turns closest to the question as a block for the instructions, and
    the person's words that may be checked against: theirs in the latest turns and the SAID closest to the question."""
    if memory is None or not memory.count():
        return Context([], "", [])
    recent = memory.recent(RECENT)
    ids, asked, answered = memory.closeness(question)
    near = memory.ranked(ids, np.maximum(asked, answered), EARLIER + len(recent))
    latest = {turn.id for turn in recent}
    earlier = sorted([turn for turn, _ in near if turn.id not in latest][:EARLIER], key=lambda turn: turn.id)
    messages = [
        message for turn in recent
        for message in ({"role": "user", "content": _cut(turn.question)}, {"role": "assistant", "content": _cut(_given(turn))})
        if message["content"]
    ]
    lines = []
    for turn in earlier:
        lines.append(f"[{turn.at}] The person: {_cut(turn.question)}")
        if _given(turn):
            lines.append(f"[{turn.at}] You: {_cut(turn.answer)}")
    block = ("Earlier in this conversation, oldest first:\n" + "\n".join(lines)) if lines else ""
    # Of the person's turns, those that can tell something (not their questions: in the owner's trial his questions
    # "What is my name?" and "اسم من چیه" were closer to the question than his "سلام، من مجید هستم." and took every place).
    telling: list[Turn] = []
    for i in np.argsort(-asked, kind="stable") if ids else []:
        turn = memory.get(ids[i])
        if turn is not None and tells(turn.question, question):
            telling.append(turn)
            if len(telling) == SAID:
                break
    said = list({turn.id: turn for turn in [*(t for t in recent if tells(t.question, question)), *telling]}.values())
    return Context(messages, block, [_said(turn) for turn in said])


def _skeletons(words) -> set[str]:
    """Words as names.py writes them in any of Latin, Arabic, Persian or Cyrillic letters ("Majid" and "مجید" alike)."""
    return {s for word in words if len(s := skeleton(word)) >= MIN_SKELETON}


def sources_from(said: list[dict], question: str, answer: str, limit: int = SOURCES) -> list[dict]:
    """The person's words worth checking the answer against: those holding a word of the answer that the question does
    not hold (the name in "your name is Majid", not "name"), also in another script (names.py: "مجید" for "Majid", as
    in the owner's trial, his name given in Persian and asked in English), most such words first, at most limit."""
    asked = set(terms(question))
    new = set(terms(answer)) - asked
    spelled = _skeletons(new) - _skeletons(asked)
    scored = [(len(new & set(terms(s["text"]))) + len(spelled & _skeletons(terms(s["text"]))), n, s) for n, s in enumerate(said)]
    return [s for shared, _, s in sorted(scored, key=lambda x: (-x[0], x[1])) if shared][:limit]


def tells(said: str, question: str) -> bool:
    """Whether the person's words can tell something: not a question of theirs (a question mark in any of the seven
    languages' scripts), nor words the question itself holds. In the owner's trial the local model, given his earlier
    "what is my house number?", wrote it back as the answer."""
    return not said.rstrip().endswith(("?", "؟", "？")) and not set(terms(said)) <= set(terms(question))


def said_hits(memory: Memory | None, question: str, k: int) -> list[Hit]:
    """The person's words for the local model to answer from, as library passages of the collection "conversation": theirs
    in the latest turns and those closest to the question that can tell something (tells), at most k, oldest first."""
    if memory is None or not memory.count():
        return []
    near = memory.closest(question, 3 * k, said_only=True)
    closeness = {turn.id: similarity for turn, similarity in near}
    turns = list({turn.id: turn for turn in [*memory.recent(k), *(turn for turn, _ in near)] if tells(turn.question, question)}.values())
    turns = sorted(turns, key=lambda turn: -closeness.get(turn.id, 0.0))[:k]
    return [
        Hit(-turn.id, None, TITLE.format(at=turn.at), CONVERSATION, None, turn.question, closeness.get(turn.id, 0.0), closeness.get(turn.id, 0.0))
        for turn in sorted(turns, key=lambda turn: turn.id)
    ]


def shown(answer: Any) -> bool:
    """Whether the page shows this answer written from the documents (chat.js, untrusted): not when they hold none, nor
    when the check found it hallucinated or half its sentences doubtful, since then the page asks online and keeps that."""
    status = _field(answer, "status")
    if status == "not_in_documents":
        return False
    if status == "light":
        light = list(_field(answer, "light", []) or [])
        doubtful = sum(1 for claim in light if _field(claim, "status") == "doubtful")
        return not (light and doubtful * 2 >= len(light))
    return not (status == "checked" and _field(_field(answer, "report"), "verdict") == "hallucinated")


def training_examples(memory: Memory) -> list[dict]:
    """Training examples for the next round on Kaggle, as P6 learned (question, passage, answer, label 1 = hallucinated):
    each answer the full check found grounded with a source that supports it (or a document passage it was written
    from), or hallucinated with one that contradicts it. The person's own words are never the passage: they are what the
    person said, not a check of the answer."""
    examples = []
    for turn in memory.turns():
        if turn.status not in ("checked", "healed") or turn.verdict not in ("grounded", "hallucinated") or not turn.answer:
            continue
        wanted = ("supports", None) if turn.verdict == "grounded" else ("contradicts",)
        source = next((s for s in turn.sources if s.get("stance") in wanted and s.get("collection") != CONVERSATION and s.get("text")), None)
        if source is None:
            continue
        examples.append({
            "set": "chat", "lang": turn.language or "", "id": f"chat-{turn.id}", "question": turn.question, "source": source["text"],
            "answer": turn.answer, "label": int(turn.verdict == "hallucinated"), "at": turn.at, "generator": turn.generator or "",
        })
    return examples
