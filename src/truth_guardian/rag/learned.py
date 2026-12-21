"""What the Guardian learned online (D-222): an online answer the Guardian found grounded is kept, so the same question is
answered the next time on this computer, offline.

When the documents hold no answer, a free model answers online and the Guardian checks it against sources (rag/free.py).
When that check finds the answer grounded, with at least one source supporting it and none contradicting it, the
question, the answer and the supporting sources' own words are kept in the library's own collection, "learned". The next
time the question (or one close to it) is asked, the library finds it there: the local model answers from those words,
offline, and the Guardian checks that answer again before it is shown. The very same question asked again (D-255) gets
the kept answer itself, checked again against the sources kept with it (again): asked "What is the distance from the
Earth to the Moon?" a second time, the local model rewrote the kept answer, the check found it hallucinated and the
question went online once more, 56 s spent for nothing.

Nothing is trained. The models stay exactly as measured on the locked test sets; only the library grows, and only with
answers that passed the full check. A person sees what is kept, switches the keeping off, and removes any of it, in the
chat ("What it learned online"). What a person asked stays on this computer: the ready-made package carries none of it,
only the project's own examples in data/web/learned_seed.json, each one an online answer the Guardian checked, kept as
it was and loaded when the library first opens.
"""

import hashlib
import json
import re
import time
from pathlib import Path

from truth_guardian.language import same_language
from truth_guardian.rag.library import LEARNED
from truth_guardian.rag.memory import CONVERSATION
from truth_guardian.text import split_sentences

SETTINGS = Path("data") / "web" / "library" / "learned.json"
SEED = Path("data") / "web" / "learned_seed.json"
# The oldest go past it. It was 100 until the encyclopedia bot had 3,552 right answers in three days and only its last
# hundred stayed (D-474). Each answer added makes the library's word index again: 1.2 s at 1,000 answers, 4.3 s at 3,500.
MAX_KEPT = 1000
MAX_SOURCES = 3
SOURCE_CHARS = 900
# The evidence the check found for the answer's claims, kept with it (D-255): the sources' first 900 characters often miss
# it, so the kept answer checked again against them alone was found hallucinated (risk 0.94 on the Moon's distance).
MAX_EVIDENCE = 12
EVIDENCE_CHARS = 400
PREFIX = "Learned online - "
_EVIDENCE_PART = "Evidence the check found:"
_SPACE = re.compile(r"\s+")
_UNSAFE = re.compile(r"[\x00-\x1f]")  # a name in the library, not a file on disk: only control characters go


def settings(root: Path) -> dict:
    """{"on": whether answers are kept, "dismissed": the project's examples a person removed, so they stay removed}."""
    try:
        values = json.loads((root / SETTINGS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        values = {}
    return {"on": bool(values.get("on", True)), "dismissed": [str(d) for d in values.get("dismissed", [])]}


def save_settings(root: Path, values: dict) -> dict:
    path = root / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = {"on": bool(values.get("on", True)), "dismissed": sorted(set(values.get("dismissed", [])))}
    path.write_text(json.dumps(kept, indent=1), encoding="utf-8")
    return kept


def _excerpt(text: str, limit: int = SOURCE_CHARS) -> str:
    """The source's words, cut at a sentence end before the limit when there is one."""
    text = _SPACE.sub(" ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("。"), cut.rfind("؟ "), cut.rfind("! "))
    return (cut[: end + 1] if end > limit // 2 else cut.rstrip()) + " …"


def record_of(answer, nearly: bool = False) -> dict | None:
    """What is kept of an online answer (rag/answer.py's Answer), or None when it is not worth keeping: only an answer
    the full check found grounded, with a source that supports it and none that contradicts it. nearly: the requery bot
    took it as nearly right (rag/free.py's nearly, D-467), so a verdict short of grounded does not keep it out."""
    report = answer.report
    if answer.status != "checked" or report is None or (report.verdict != "grounded" and not nearly) or not answer.text.strip() or not answer.question.strip():
        return None
    # What the answer says of the model that wrote it is true of that model only, not of the one that answers later (D-251).
    if getattr(answer, "identity", None) is not None and answer.identity.claims:
        return None
    if "contradicts" in [c.stance for c in answer.citations]:
        return None
    # An answer in another language than the question's is not kept to be given again (D-256): asked in Persian whether
    # the Earth is flat, the online model answered in Pashto, and that answer was learned on the owner's computer.
    if not same_language(answer.question, answer.text):
        return None
    # What the person said earlier in the conversation is theirs, not a public source: an answer resting on it ("your name
    # is Majid") is not learned, to be given to anyone who asks later (D-252).
    if any(c.stance == "supports" and getattr(c, "collection", None) == CONVERSATION for c in answer.citations):
        return None
    supporting = [c for c in answer.citations if c.stance == "supports"][:MAX_SOURCES]
    if not supporting:
        return None
    return {
        "question": _SPACE.sub(" ", answer.question).strip(),
        "answer": answer.text.strip(),
        "date": time.strftime("%Y-%m-%d"),
        "generator": answer.generator or "",
        "risk": round(float(report.risk), 3),
        "sources": [{"title": c.document, "url": c.place or "", "text": _excerpt(c.text)} for c in supporting],
        # The whole answer with the Guardian's report, kept beside the library by keep (D-255); not part of the record.
        "kept": answer.model_dump(mode="json") if hasattr(answer, "model_dump") else None,
        "evidence": list(dict.fromkeys(
            _excerpt(claim.evidence.text, EVIDENCE_CHARS) for claim in getattr(report, "claims", None) or []
            if getattr(claim, "evidence", None) is not None and claim.evidence.text.strip()
        ))[:MAX_EVIDENCE],
    }


def name_of(record: dict) -> str:
    question = _UNSAFE.sub(" ", record["question"])
    question = _SPACE.sub(" ", question).strip().rstrip(".")
    return f"{PREFIX}{question[:90].rstrip()}.txt"


def text_of(record: dict) -> str:
    """The document kept in the library: the question and the answer first, so a question close to it finds them, then
    the sources' own words, so the next check reads the sources and not only the answer."""
    lines = [
        f"Question: {record['question']}",
        f"Answer: {record['answer']}",
        f"Checked by Truth Guardian on {record['date']}: grounded (risk {record['risk']:.2f}); answered online by {record['generator']}.",
        "Sources that support it:",
    ]
    for n, source in enumerate(record["sources"], 1):
        lines.append(f"[{n}] {source['title']}" + (f" ({source['url']})" if source["url"] and source["url"] != source["title"] else ""))
        lines.append(source["text"])
    if record.get("evidence"):
        lines.append(_EVIDENCE_PART)
        lines += [f"[e{n}] {text}" for n, text in enumerate(record["evidence"], 1)]
    return "\n".join(lines) + "\n"


def digest(record: dict) -> str:
    return hashlib.sha256(text_of(record).encode("utf-8")).hexdigest()


def keep(library, record: dict | None, root: Path):
    """Keeps an answer's record in the library, in place of an earlier one for the same question; the oldest go past
    MAX_KEPT. Returns the library's entry, or None when keeping is off or there is nothing to keep."""
    shown = record.pop("kept", None) if record is not None else None
    if record is None or not settings(root)["on"]:
        return None
    name = name_of(record)
    for entry in library.documents(LEARNED):
        if entry.name == name:
            library.remove(entry.id, LEARNED)
    entry = library.add(name, text_of(record).encode("utf-8"), LEARNED)
    if shown:
        _answer_file(library, name).parent.mkdir(parents=True, exist_ok=True)
        _answer_file(library, name).write_text(json.dumps({"question": record["question"], "date": record["date"], "answer": shown}, ensure_ascii=False), encoding="utf-8")
    kept = library.documents(LEARNED)
    for old in kept[: max(0, len(kept) - MAX_KEPT)]:
        library.remove(old.id, LEARNED)
        _answer_file(library, old.name).unlink(missing_ok=True)
    return entry


ANSWERS = "answers"  # beside the library: each kept answer with its report (D-255), left out of the ready-made package


def _answer_file(library, name: str) -> Path:
    """Named by the question's words only, whatever their case and punctuation, as again() finds it."""
    return Path(library.folder) / ANSWERS / f"{hashlib.sha256(_same(name).encode('utf-8')).hexdigest()[:32]}.json"


def kept_answer(library, question: str, versions: set[str]) -> dict | None:
    """The answer kept with its report for this very question, when that report was made by models the engine still
    runs (its model_version among versions): {"question", "date", "answer"}; None otherwise (D-255)."""
    try:
        kept = json.loads(_answer_file(library, name_of({"question": question})).read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return None
    report = (kept.get("answer") or {}).get("report") or {}
    if _same(kept.get("question", "")) != _same(question) or report.get("model_version") not in versions:
        return None
    return kept


def shown(library, question: str, root: Path | None = None) -> dict:
    """D-469: a kept answer's words and its supporting sources' links, for the Improvement page to open on a click:
    {"answer", "links"}; from the project's own examples when no answer file was kept; {} when neither has it."""
    try:
        kept = json.loads(_answer_file(library, name_of({"question": question})).read_text(encoding="utf-8"))
        answer = kept.get("answer") or {}
        return {"answer": (answer.get("text") or "")[:1200] or None,
                "links": [{"title": str(c.get("document") or ""), "url": str(c.get("place") or "")} for c in answer.get("citations") or []
                          if c.get("stance") == "supports"][:6]}
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    record = next((r for r in (seeds(root) if root is not None else []) if _same(r.get("question", "")) == _same(question)), None)
    if record is None:
        return {}
    return {"answer": (record.get("answer") or "")[:1200] or None,
            "links": [{"title": str(s.get("title") or ""), "url": str(s.get("url") or "")} for s in record.get("sources") or []][:6]}


def seeds(root: Path) -> list[dict]:
    try:
        return json.loads((root / SEED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def ensure_seed(library, root: Path) -> int:
    """Adds the project's own learned examples the library does not hold yet, except those a person removed."""
    dismissed = set(settings(root)["dismissed"])
    have = {entry.name for entry in library.documents(LEARNED)}
    added = 0
    for record in seeds(root):
        if digest(record) in dismissed or name_of(record) in have:
            continue
        library.add(name_of(record), text_of(record).encode("utf-8"), LEARNED)
        added += 1
    return added


def items(library, root: Path) -> list[dict]:
    """What is kept, newest first, with whether each is one of the project's own examples."""
    shipped = {name_of(record) for record in seeds(root)}
    out = []
    for entry in reversed(library.documents(LEARNED)):
        question = entry.name.removeprefix(PREFIX).removesuffix(".txt")
        out.append({"id": entry.id, "question": question, "added_at": entry.added_at, "language": entry.language, "seed": entry.name in shipped})
    return out


def key(question: str) -> str:
    """What makes two kept questions one, as the library's names do."""
    return _same(name_of({"question": question}))


def with_bots(kept: list[dict], bots: list[dict]) -> list[dict]:
    """D-474: items, with the encyclopedia bot's kept answers the library no longer holds (rag/requery.py's Queue.kept),
    newest first, for the Improvement page to list all that was kept and not only the library's newest."""
    have = {key(item["question"]) for item in kept}
    return sorted([*kept, *(b for b in bots if key(b["question"]) not in have)], key=lambda item: item["added_at"][:16].replace("T", " "), reverse=True)


def forget(library, root: Path, document_id: int) -> bool:
    """Removes one kept answer; one of the project's examples is also noted, so it is not loaded again."""
    entry = next((e for e in library.documents(LEARNED) if e.id == document_id), None)
    if entry is None:
        return False
    record = next((r for r in seeds(root) if name_of(r) == entry.name), None)
    if record is not None:
        values = settings(root)
        save_settings(root, {**values, "dismissed": [*values["dismissed"], digest(record)]})
    _answer_file(library, entry.name).unlink(missing_ok=True)
    return library.remove(document_id, LEARNED)


_KEPT = re.compile(r"\s*Question:\s*(.*?)\s*Answer:\s*(.*?)\s*Checked by Truth Guardian on \S+: grounded \(risk [\d.]+\); answered online by (\S*?)\.\s", re.S)
_SOURCES_PART = "Sources that support it:"
_SOURCE_MARK = re.compile(r"\[\d+\]\s")
_EVIDENCE_MARK = re.compile(r"\[e\d+\]\s")


def _same(text: str) -> str:
    """A question as compared: its words only, whatever their case and punctuation."""
    return " ".join(re.findall(r"\w+", text.casefold()))


def _whole(passages: list[str]) -> str:
    """A kept document's text from its passages, each of which repeats the last sentence of the one before (chunks.py)."""
    out: list[str] = []
    for text in passages:
        last = split_sentences(out[-1]) if out else []
        if last and text.startswith(last[-1].text):
            text = text[len(last[-1].text):].lstrip()
        if text:
            out.append(text)
    return " ".join(out)


def again(library, question: str):
    """The answer kept for this very question, when one is (D-255): (its library entry, the answer, the model that wrote
    it online, the kept sources' words), read back from the library; None when no kept answer is for this question."""
    wanted = _same(question)
    named = _same(name_of({"question": question}))
    if not wanted:
        return None
    for entry in reversed(library.documents(LEARNED)):
        if _same(entry.name) != named:
            continue
        text = _whole([p.text for p in library.passages_of(entry.id)])
        found = _KEPT.match(text)
        if not found or _same(found.group(1)) != wanted or _SOURCES_PART not in text:
            continue
        kept, _, evidence = text.split(_SOURCES_PART, 1)[1].partition(_EVIDENCE_PART)
        pieces = [s.strip() for s in _SOURCE_MARK.split(kept) if s.strip()]
        pieces += [e.strip() for e in _EVIDENCE_MARK.split(evidence) if e.strip()]
        # A source's heading the overlap of two passages repeated stands alone before the source itself: left out.
        sources = list(dict.fromkeys(s for s in pieces if not any(len(o) > len(s) and o.startswith(s) for o in pieces)))
        if found.group(2).strip() and sources:
            return entry, found.group(2).strip(), found.group(3), sources
    return None
