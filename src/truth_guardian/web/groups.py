"""Several samples checked together on Check an answer, each with its own sources and its own report, then compared (D-400).

One answer, with one source or with ten, is checked as ever and nothing of it is kept. Several answers make a group: from a
JSONL file of samples (read), or one after the other from the page. Each sample of a group is its own record in
data/web/groups/groups.sqlite (Store): its question, answer, evidence, agent log and sources, the right answer when a person
gave it, and its report, written the moment its check ends, so a group stopped halfway keeps what it has. A check of one
sample reads that sample's sources and no other's. A group is kept only on the owner's own computer (app.py's owner) and
until the owner deletes it; on a hosted demo it is checked and shown but never written.

A sample that names no source of its own, beside files given with the group, is matched to a file by the words they share
(match): the page shows that guess before anything is checked, and a person can change it. Where the words do not tell the
files apart, no file is chosen and the person is asked. How many were right (score) is told only for samples whose right
answer is known.
"""

import json
import math
import re
import sqlite3
import threading
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal, NamedTuple

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from truth_guardian.pipeline import NO_WORDS, make_sample
from truth_guardian.report import Report
from truth_guardian.schema import Pages, Sample
from truth_guardian.tasks import guess_task
from truth_guardian.text import content_words, split_sentences
from truth_guardian.web.documents import MAX_BYTES, SUPPORTED, split

FOLDER = Path("data") / "web" / "groups"
FILE = "groups.sqlite"
MAX_SAMPLES = 100  # about 8 s each: a full group takes about a quarter of an hour
MAX_FILES = 1_000
MAX_QUESTION, MAX_ANSWER, MAX_PART, MAX_PARTS = 4_000, 5_000, 20_000, 10  # parts: of all the sources of one sample
MAX_STEPS, MAX_STEP, MAX_OBSERVATION, MAX_EVIDENCE = 100, 10_000, 20_000, 5_000
KEPT = 2  # the fewest samples that make a group worth keeping
SURE_WORDS, SURE_TIMES = 2, 1.5  # a file is chosen when it holds this many of the answer's words the next best lacks, and scores this many times as much

Verdict = Literal["grounded", "hallucinated", "uncertain"]
Label = Literal["grounded", "hallucinated"]
Text = Annotated[str, Field(max_length=MAX_EVIDENCE)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileOf(_Strict):
    """One source of the group: an uploaded file, or a text typed in the page or written in a line of the JSONL (own)."""

    name: str | None = Field(default=None, max_length=255)
    own: bool = False
    parts: Annotated[list[Annotated[str, Field(max_length=MAX_PART)]], Field(min_length=1, max_length=MAX_PARTS)]
    pages: Annotated[list[Pages | None], Field(max_length=MAX_PARTS)] = []


class StepOf(_Strict):
    step: int = Field(ge=0, le=1_000)
    kind: Literal["thought", "action", "observation", "answer"]
    content: str = Field(max_length=MAX_STEP)
    tool: str | None = Field(default=None, max_length=200)
    observation: str | None = Field(default=None, max_length=MAX_OBSERVATION)


class SampleOf(_Strict):
    key: int = Field(ge=0, description="the sample's own number in its group, kept when others are removed")
    question: str | None = Field(default=None, max_length=MAX_QUESTION)
    answer: str = Field(min_length=1, max_length=MAX_ANSWER)
    evidence: Annotated[list[Text], Field(max_length=MAX_PARTS)] = []
    steps: Annotated[list[StepOf], Field(max_length=MAX_STEPS)] = []
    files: Annotated[list[Annotated[int, Field(ge=0)]], Field(max_length=MAX_PARTS)] = Field(default=[], description="its sources, as places in the group's files")
    label: Label | None = Field(default=None, description="what a person says the answer really is")
    kind: str | None = Field(default=None, max_length=80, description="the kind of its hallucination, as the JSONL names it")
    task: Literal["qa", "summary", "data2text", "other"] | None = None
    profile: str | None = Field(default=None, max_length=80)
    chosen: bool | None = Field(default=None, description="whether a person gave or chose its files; none in a group kept before this was told")
    named: list[str] = Field(default=[], description="the files its line names without their text; one not added yet is waited for, also when the group is opened again")


class ResultOf(_Strict):
    """What a check of one sample found; the light check's claims when no check reads its language."""

    report: Report | None = None
    light: dict | None = None
    seconds: float = 0
    task: str | None = None
    profile: str | None = None


class GroupIn(_Strict):
    group: int | None = Field(default=None, description="the kept group these samples belong to; none for a new one")
    files: Annotated[list[FileOf], Field(max_length=MAX_FILES)] = []
    samples: Annotated[list[SampleOf], Field(min_length=1, max_length=MAX_SAMPLES)]
    run: list[int] = Field(description="the keys of the samples to check now; the others keep the report they have")
    gone: list[int] = Field(default=[], description="the keys whose kept report no longer stands, as when the person chose another file")
    ready: dict[int, ResultOf] = Field(default={}, description="reports the page already has, such as the one the group began with")


class ReadIn(_Strict):
    text: str = Field(max_length=MAX_BYTES)


class AnswerOf(_Strict):
    question: str | None = Field(default=None, max_length=MAX_QUESTION)
    answer: str = Field(max_length=MAX_ANSWER)


class MatchIn(_Strict):
    answers: Annotated[list[AnswerOf], Field(max_length=MAX_SAMPLES)]
    files: Annotated[list[str], Field(max_length=MAX_FILES)]


class RowOf(_Strict):
    key: int = Field(ge=0)
    label: Label | None = None
    verdict: Verdict | None = None
    kind: str | None = Field(default=None, max_length=80)


class ScoreIn(_Strict):
    group: int | None = None
    rows: Annotated[list[RowOf], Field(max_length=MAX_SAMPLES)]


# ---- A JSONL file of samples ----

# The names data sets give a sample's parts. The first one a line holds is read.
NAMES = {
    "question": ("question", "query", "prompt", "instruction", "user_input"),
    "answer": ("answer", "ai_answer", "response", "model_answer", "generated_answer", "final_answer", "output"),
    "documents": ("documents", "retrieved_documents", "sources", "contexts", "context", "passages", "document", "source_text", "knowledge", "source"),
    "evidence": ("evidence", "evidences", "supporting_evidence"),
    "steps": ("agent_log", "agent_logs", "trajectory", "steps", "logs", "log"),
    "label": ("label", "labels", "gold", "verdict", "expected", "ground_truth"),
    "wrong": ("hallucinated", "is_hallucinated", "is_hallucination", "has_hallucination", "hallucination"),
    "kind": ("type", "category", "hallucination_type", "error_type"),
    "file": ("file", "files", "file_name", "filename", "document_name", "source_name"),
}
TEXTS = ("text", "content", "body", "passage", "page_content", "snippet")
TITLES = ("origin", "name", "title", "file", "filename")
GROUNDED = {"grounded", "supported", "correct", "right", "true", "faithful", "consistent", "factual", "not hallucinated", "no hallucination", "pass", "entailment"}
HALLUCINATED = {"hallucinated", "hallucination", "unsupported", "incorrect", "wrong", "false", "unfaithful", "inconsistent", "contradicted", "contradiction", "fail"}
YES, NO = {"yes", "true", "1"}, {"no", "false", "0"}
KINDS = {
    **dict.fromkeys(("thought", "think", "reasoning", "plan", "assistant", "agent", "user", "system"), "thought"),
    **dict.fromkeys(("action", "act", "call", "tool_call"), "action"),
    **dict.fromkeys(("observation", "tool", "tool_output", "result", "function"), "observation"),
    **dict.fromkeys(("answer", "final", "final_answer"), "answer"),
}


class _Fault(ValueError):
    """Why a line is no sample: a code the page says in the person's language (html.group.fault.*)."""


def _first(line: dict, part: str):
    return next((line[name] for name in NAMES[part] if line.get(name) not in (None, "", [], {})), None)


def _text(value) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _is_file(text: str) -> bool:
    text = text.strip()
    return len(text) <= 255 and "\n" not in text and len(text.split()) <= 12 and Path(text).suffix.lower() in SUPPORTED


def _label(line: dict) -> tuple[str | None, bool]:
    """What the line says its answer is, and whether it says something that could not be read. A bare 0 or 1 under "label"
    is such a thing: data sets use it both ways, so it is never guessed."""
    for name in NAMES["wrong"]:
        word = str(line.get(name)).strip().lower()
        if word in YES or word in NO:
            return ("hallucinated" if word in YES else "grounded"), False
    told = _first(line, "label")
    if isinstance(told, dict):
        told = told.get("response")
    if told is None:
        return None, False
    word = told.strip().lower().replace("_", " ").replace("-", " ") if isinstance(told, str) else ""
    return ("grounded", False) if word in GROUNDED else ("hallucinated", False) if word in HALLUCINATED else (None, True)


def _steps(value) -> list[StepOf]:
    """An agent's log as its steps: each a text, or an object that names its kind, its words and what the tool gave back."""
    if isinstance(value, dict):
        value = value.get("steps") or value.get("history") or []
    if not isinstance(value, list) or not all(isinstance(s, str | dict) for s in value):
        raise _Fault("steps")
    if len(value) > MAX_STEPS:
        raise _Fault("long_steps")
    numbers = [s.get("step") if isinstance(s, dict) else None for s in value]
    own = all(type(n) is int and 0 <= n <= 1_000 for n in numbers) and numbers == sorted(set(numbers))
    steps = []
    for at, step in enumerate(value):
        if isinstance(step, str):
            step = {"content": step}
        told = str(step.get("kind") or step.get("type") or step.get("role") or "").strip().lower()
        kind = KINDS.get(told) or next((k for k in ("action", "answer", "observation", "thought") if step.get(k)), "thought")
        content = _text(next((step[k] for k in ("content", "text", kind, "thought", "action", "message") if step.get(k)), ""))
        seen = next((step[k] for k in ("observation", "output", "tool_output", "result") if step.get(k)), content if kind == "observation" else None)
        seen = _text(seen) if seen is not None else None  # what a tool gave back is a source the answer may rest on
        if (len(content) > MAX_STEP and kind != "observation") or len(seen or "") > MAX_OBSERVATION:
            raise _Fault("long_steps")
        tool = step.get("tool") or step.get("tool_name")
        steps.append(StepOf(step=numbers[at] if own else at + 1, kind=kind, content=content[:MAX_STEP], observation=seen, tool=str(tool)[:200] if tool else None))
    return steps


class Shelf:
    """The sources of the samples read, a text given in several lines kept once."""

    def __init__(self):
        self.files: list[FileOf] = []
        self._at: dict[tuple[str | None, str], int] = {}

    def add(self, name: str | None, text: str) -> int:
        key = (name, text)
        if key not in self._at:
            parts = split(text, MAX_PART)
            if len(parts) > MAX_PARTS:
                raise _Fault("long_documents")
            self._at[key] = len(self.files)
            self.files.append(FileOf(name=name, own=True, parts=parts))
        return self._at[key]


def _documents(value, shelf: Shelf, seen: set[str]) -> tuple[list[int], list[str]]:
    """The places of a line's own texts on the shelf, and the files it only names. A text a step of the log already holds
    (seen) is left to that step."""
    found, named = [], []
    for item in value if isinstance(value, list) else [value]:
        name = None
        if isinstance(item, dict) and any(isinstance(item.get(k), str) for k in TEXTS):
            text = next(item[k] for k in TEXTS if isinstance(item.get(k), str))
            name = next((str(item[k])[:255] for k in TITLES if item.get(k)), None)
        else:
            text = _text(item)
        text = text.strip()
        if not text:
            named += [name] if name and _is_file(name) else []
        elif _is_file(text):
            named.append(text)
        elif text not in seen and (at := shelf.add(name, text)) not in found:
            found.append(at)
    return found, named


def _sample(line, shelf: Shelf, key: int) -> dict:
    if not isinstance(line, dict):
        raise _Fault("object")
    log = _first(line, "steps")
    steps = _steps(log) if log is not None else []
    answer = _first(line, "answer") or next((s.content for s in reversed(steps) if s.kind == "answer"), None)
    if answer is None:
        raise _Fault("answer")
    answer, question = _text(answer), _first(line, "question")
    question = _text(question) if question is not None else None
    if not split_sentences(answer):
        raise _Fault("words")
    if len(answer) > MAX_ANSWER:
        raise _Fault("long_answer")
    if len(question or "") > MAX_QUESTION:
        raise _Fault("long_question")
    given = _first(line, "evidence")
    given = given if isinstance(given, list) else [given] if given is not None else []
    evidence = [_text(next((e[k] for k in TEXTS if e.get(k)), e) if isinstance(e, dict) else e) for e in given]
    if len(evidence) > MAX_PARTS or any(len(e) > MAX_EVIDENCE for e in evidence):
        raise _Fault("long_evidence")
    told, names = _first(line, "documents"), _first(line, "file")
    if isinstance(told, list):  # the project's own samples hold the question as a document where no source is (D-405)
        told = [d for d in told if not (isinstance(d, dict) and d.get("source") == "question" and str(d.get("text")).strip() == (question or "").strip())]
    files, named = _documents(told, shelf, {(s.observation or "").strip() for s in steps}) if told is not None else ([], [])
    named += [str(n).strip() for n in (names if isinstance(names, list) else [names] if names is not None else [])]
    if sum(len(shelf.files[i].parts) for i in files) > MAX_PARTS:
        raise _Fault("long_documents")
    label, odd = _label(line)
    kind = _first(line, "kind") or (line["labels"].get("category") if isinstance(line.get("labels"), dict) else None)
    made = SampleOf(key=key, question=question, answer=answer, evidence=evidence, steps=steps, files=files, label=label, kind=kind[:80] if isinstance(kind, str) else None)
    return {**made.model_dump(mode="json"), "named": named, "odd_label": odd}


def _load(text: str):
    """The JSON of a text. Half of a cut emoji, which no report can carry, is read as "?"."""
    try:
        return json.loads(json.dumps(json.loads(text), ensure_ascii=False).encode("utf-8", "replace"))
    except RecursionError:
        raise ValueError("nested too deep") from None


def read(text: str) -> dict:
    """The samples of a JSONL file (or of a JSON list), their own sources, and for each line that is no sample why. A
    sample's "named" are the files it names without their text, to be found among the files given beside it."""
    text = text.lstrip("﻿")
    lines: list[tuple[int, object]] = []
    faults = []
    if text.lstrip()[:1] == "[":
        try:
            lines = list(enumerate(_load(text), 1))
        except ValueError:
            faults.append({"line": 1, "code": "json"})
    else:
        for number, line in enumerate(text.split("\n"), 1):
            if line.strip():
                try:
                    lines.append((number, _load(line)))
                except ValueError:
                    faults.append({"line": number, "code": "json"})
    shelf, samples, left = Shelf(), [], 0
    for number, line in lines:
        if len(samples) == MAX_SAMPLES:
            left += 1
            continue
        try:
            samples.append({**_sample(line, shelf, len(samples)), "line": number})
        except _Fault as e:
            faults.append({"line": number, "code": str(e)})
    faults.sort(key=lambda f: f["line"])
    return {"files": [f.model_dump(mode="json") for f in shelf.files], "samples": samples, "faults": faults, "left": left, "most": MAX_SAMPLES}


# ---- Which file an answer is about ----

_SAME = str.maketrans("يىكةأإآ۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "ییکهااا01234567890123456789")
_NO_SPACES = re.compile(r"[぀-ヿ㐀-鿿]+")


def _words(text: str) -> set[str]:
    """Content words, one spelling each; a script written without spaces gives its pairs of characters."""
    text = unicodedata.normalize("NFKC", text).translate(_SAME)
    pairs = {run[i : i + 2] for run in _NO_SPACES.findall(text) for i in range(len(run) - 1)}
    return {w for w in content_words(_NO_SPACES.sub(" ", text)) if len(w) > 1 or w.isdigit()} | pairs


def match(answers: Sequence[tuple[str | None, str]], files: Sequence[str]) -> list[int | None]:
    """The file each answer, with its question, is about: the one that holds most of its words, a word in few of the files
    counting more. None where no file stands out: the person chooses. With one file there is nothing to choose."""
    if len(files) < 2:
        return [0 if files else None] * len(answers)
    held = [_words(f) for f in files]
    often = Counter(w for words in held for w in words)

    def weigh(words: set[str]) -> float:
        return sum(math.log((len(files) + 1) / (often[w] + 0.5)) for w in words)

    found: list[int | None] = []
    for question, answer in answers:
        asked = _words(f"{question or ''} {answer}")
        shared = [asked & words for words in held]
        best, second = sorted(range(len(files)), key=lambda i: -weigh(shared[i]))[:2]
        sure = len(shared[best] - shared[second]) >= SURE_WORDS and weigh(shared[best]) >= SURE_TIMES * weigh(shared[second])
        found.append(best if sure else None)
    return found


# ---- How many were right ----

def score(rows: Sequence[RowOf]) -> dict:
    """The verdicts counted, and against the right answers where they are known. An uncertain verdict is neither right nor
    wrong; it stays among the labelled samples, so it lowers the accuracy and the share of hallucinations caught."""
    of = Counter(r.verdict for r in rows if r.verdict)
    known = [r for r in rows if r.label and r.verdict]
    bad = [r for r in known if r.label == "hallucinated"]
    caught = [r for r in bad if r.verdict == "hallucinated"]
    alarms = [r for r in known if r.label == "grounded" and r.verdict == "hallucinated"]
    right, unsure = sum(r.label == r.verdict for r in known), sum(r.verdict == "uncertain" for r in known)
    kinds = Counter(r.kind for r in bad if r.kind)

    def share(n: int, of_all: int) -> float | None:
        return n / of_all if of_all else None

    return {
        "samples": len(rows), "checked": sum(of.values()), **{v: of[v] for v in ("grounded", "hallucinated", "uncertain")},
        "labelled": len(known), "right": right, "wrong": len(known) - right - unsure, "unsure": unsure, "accuracy": share(right, len(known)),
        "precision": share(len(caught), len(caught) + len(alarms)), "recall": share(len(caught), len(bad)),
        "f1": share(2 * len(caught), len(caught) + len(alarms) + len(bad)) if bad else None,
        "missed": [r.key for r in bad if r.verdict == "grounded"], "alarms": [r.key for r in alarms],
        "kinds": [{"kind": k, "samples": n, "caught": sum(r.kind == k for r in caught)} for k, n in kinds.most_common()],
    }


# ---- The groups kept on this computer ----

SCHEMA = """
CREATE TABLE IF NOT EXISTS groups (id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL, files TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS samples (
    group_id INTEGER NOT NULL REFERENCES groups (id) ON DELETE CASCADE, key INTEGER NOT NULL, sample TEXT NOT NULL, label TEXT,
    verdict TEXT, risk REAL, result TEXT, version TEXT, checked TEXT, PRIMARY KEY (group_id, key)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    """The groups of samples checked on this computer, each sample a record of its own. What is deleted is overwritten in
    the file (secure_delete), since it may hold a person's document."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA secure_delete = ON")
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()

    def close(self) -> None:
        self._db.close()

    def save(self, group: int | None, files: Sequence[FileOf], samples: Sequence[SampleOf], bare: Iterable[int]) -> int:
        """The samples as the page has them now: those no longer in the group go, and the bare ones (about to be checked,
        or whose sources changed) lose their old report. Returns the group's id; a group deleted meanwhile begins anew."""
        shelf = json.dumps([f.model_dump(mode="json") for f in files], ensure_ascii=False)
        with self._lock, self._db:
            if group is None or not self._db.execute("UPDATE groups SET files = ? WHERE id = ?", (shelf, group)).rowcount:
                group = self._db.execute("INSERT INTO groups (created, files) VALUES (?, ?)", (_now(), shelf)).lastrowid
            keys = {s.key for s in samples}
            gone = [(group, key) for (key,) in self._db.execute("SELECT key FROM samples WHERE group_id = ?", (group,)) if key not in keys]
            self._db.executemany("DELETE FROM samples WHERE group_id = ? AND key = ?", gone)
            self._db.executemany(
                "INSERT INTO samples (group_id, key, sample, label) VALUES (?, ?, ?, ?)"
                " ON CONFLICT (group_id, key) DO UPDATE SET sample = excluded.sample, label = excluded.label",
                [(group, s.key, s.model_dump_json(), s.label) for s in samples])
            self._db.executemany(
                "UPDATE samples SET verdict = NULL, risk = NULL, result = NULL, version = NULL, checked = NULL WHERE group_id = ? AND key = ?",
                [(group, key) for key in bare])
        return group

    def done(self, group: int, key: int, result: ResultOf, version: str | None) -> None:
        report = result.report
        with self._lock, self._db:
            self._db.execute(
                "UPDATE samples SET verdict = ?, risk = ?, result = ?, version = ?, checked = ? WHERE group_id = ? AND key = ?",
                (report.verdict if report else None, report.risk if report else None, result.model_dump_json(), version, _now(), group, key))

    def label(self, group: int, rows: Sequence[RowOf]) -> None:
        with self._lock, self._db:
            self._db.executemany("UPDATE samples SET label = ? WHERE group_id = ? AND key = ?", [(r.label, group, r.key) for r in rows])

    def groups(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT g.id, g.created, COUNT(s.key), COUNT(s.result), SUM(s.verdict = 'hallucinated') FROM groups g"
                " LEFT JOIN samples s ON s.group_id = g.id GROUP BY g.id ORDER BY g.id DESC").fetchall()
        return [{"id": i, "created": created, "samples": n, "checked": checked, "hallucinated": bad or 0} for i, created, n, checked, bad in rows]

    def group(self, group: int) -> dict | None:
        with self._lock:
            found = self._db.execute("SELECT created, files FROM groups WHERE id = ?", (group,)).fetchone()
            rows = self._db.execute("SELECT sample, label, result, version, checked FROM samples WHERE group_id = ? ORDER BY key", (group,)).fetchall()
        if found is None:
            return None
        samples = [
            {**json.loads(sample), "label": label, "result": json.loads(result) if result else None, "version": version, "checked": checked}
            for sample, label, result, version, checked in rows
        ]
        return {"id": group, "created": found[0], "files": json.loads(found[1]), "samples": samples}

    def delete(self, group: int, key: int | None = None) -> bool:
        with self._lock, self._db:
            if key is None:
                return bool(self._db.execute("DELETE FROM groups WHERE id = ?", (group,)).rowcount)
            if not self._db.execute("DELETE FROM samples WHERE group_id = ? AND key = ?", (group, key)).rowcount:
                return False
            # A text only that sample had goes with it; its place stays, since the others name theirs by number.
            files = json.loads(self._db.execute("SELECT files FROM groups WHERE id = ?", (group,)).fetchone()[0])
            used = {i for (sample,) in self._db.execute("SELECT sample FROM samples WHERE group_id = ?", (group,)) for i in json.loads(sample)["files"]}
            files = [{"name": None, "own": True, "parts": [""], "pages": []} if f["own"] and i not in used else f for i, f in enumerate(files)]
            self._db.execute("UPDATE groups SET files = ? WHERE id = ?", (json.dumps(files, ensure_ascii=False), group))
            return True


# ---- The check, and the app's routes ----

def sample_of(s: SampleOf, files: Sequence[FileOf]) -> Sample:
    """The sample as one check reads it, with its own sources alone."""
    if not split_sentences(s.answer):
        raise ValueError(NO_WORDS)
    if any(i >= len(files) for i in s.files):
        raise ValueError("the sample names a source the group does not have")
    parts = [(part, files[i].name, page) for i in s.files for part, page in zip(files[i].parts, [*files[i].pages, *[None] * len(files[i].parts)])]
    if len(parts) > MAX_PARTS:
        raise ValueError(f"the sources of one sample are more than {MAX_PARTS} parts of {MAX_PART:,} characters")
    if not parts and not any(e.strip() for e in s.evidence) and not (s.question or "").strip() and not any((x.observation or "").strip() for x in s.steps):
        raise ValueError("give at least one source (or a question) to check the answer against")
    texts, names, pages = (list(x) for x in zip(*parts)) if parts else ([], [], [])
    steps = [x.model_dump(exclude_none=True) for x in s.steps]
    made = make_sample(s.answer, texts, s.question or None, steps or None, sample_id=f"sample-{s.key + 1}", origins=names, evidence=s.evidence, pages=pages)
    if steps:
        return made
    return made.model_copy(update={"meta": made.meta.model_copy(update={"task": s.task or guess_task(s.question, texts)})})


class Checks(NamedTuple):
    """What app.py gives the routes: look checks one sample as Check an answer does and returns its report (or the light
    check's claims), owner tells this computer's own person from a visitor, ready refuses while the models load."""

    look: Callable[..., dict]
    owner: Callable[[Request], bool]
    ready: Callable[[], None]
    stream: Callable[..., object]
    version: Callable[[], str | None]
    cancelled: type[Exception]


def add_routes(app: FastAPI, root: Path, checks: Checks, log=None) -> None:
    kept: list[Store] = []
    opening = threading.Lock()

    def store(request: Request) -> Store | None:
        """The kept groups, opened on first use; none for a visitor of a hosted demo."""
        if not checks.owner(request):
            return None
        with opening:
            if not kept:
                kept.append(Store(root / FOLDER / FILE))
            return kept[0]

    def mine(request: Request) -> Store:
        found = store(request)
        if found is None:
            raise HTTPException(404, "no groups are kept here")
        return found

    @app.post("/api/groups/read")
    def read_samples(body: ReadIn) -> dict:
        return read(body.text)

    @app.post("/api/groups/match")
    def match_files(body: MatchIn) -> dict:
        return {"files": match([(a.question, a.answer) for a in body.answers], body.files)}

    @app.post("/api/groups/score")
    def score_group(body: ScoreIn, request: Request) -> dict:
        if body.group is not None and (books := store(request)) is not None:
            books.label(body.group, body.rows)
        return score(body.rows)

    @app.post("/api/groups/check")
    def check_group(body: GroupIn, request: Request):
        """Checks the samples asked for one after the other, each told and kept as it ends. One whose check fails says why
        and the next goes on; when the page goes away or the person stops it, what is done stays."""
        keys = [s.key for s in body.samples]
        if len(set(keys)) != len(keys) or not set(body.run) <= set(keys):
            raise HTTPException(422, "each sample needs a key of its own")
        checks.ready()
        books = store(request) if len(body.samples) >= KEPT or body.group is not None else None
        waiting = [s for s in body.samples if s.key in body.run]

        def work(emit, cancelled) -> dict:
            group = None
            if books is not None:
                group = books.save(body.group, body.files, body.samples, {*body.run, *body.gone})
                for key, result in body.ready.items():
                    if key in keys and key not in body.run:
                        books.done(group, key, result, checks.version())
            emit({"type": "group", "group": group})
            failed = 0
            for s in waiting:
                if cancelled.is_set():
                    raise checks.cancelled
                emit({"type": "sample", "key": s.key, "state": "checking"})
                try:
                    found = checks.look(sample_of(s, body.files), s.profile, lambda event, key=s.key: emit({**event, "key": key}), cancelled)
                except checks.cancelled:
                    raise
                except Exception as e:  # one sample's failure is its own: the others are still checked
                    failed += 1
                    emit({"type": "sample", "key": s.key, "state": "failed", "error": str(e).strip("'\"") if isinstance(e, ValueError | KeyError) else type(e).__name__})
                    continue
                if group is not None:
                    books.done(group, s.key, ResultOf.model_validate(found), checks.version())
                emit({"type": "sample", "key": s.key, "state": "done", "result": found})
            return {"group": group, "checked": len(waiting) - failed, "failed": failed}

        return checks.stream(work, log, "check", f"a group of {len(body.samples)} samples")

    @app.get("/api/groups")
    def list_groups(request: Request) -> dict:
        books = store(request)
        return {"keeps": books is not None, "groups": books.groups() if books else [], "most": MAX_SAMPLES}

    @app.get("/api/groups/{group}")
    def one_group(group: int, request: Request) -> dict:
        found = mine(request).group(group)
        if found is None:
            raise HTTPException(404, "no such group")
        return found

    @app.delete("/api/groups/{group}")
    def delete_group(group: int, request: Request) -> dict:
        return {"deleted": mine(request).delete(group)}

    @app.delete("/api/groups/{group}/samples/{key}")
    def delete_sample(group: int, key: int, request: Request) -> dict:
        return {"deleted": mine(request).delete(group, key)}
