"""The kind of task an answer was written for, told from its texts when no one says (D-339).

The check's line is set apart for each kind of task (conformal.py, per task) and the question feeds a signal only in
question answering (signals.py). The Check page asked the person for the kind; it is told here instead, as RAGTruth's
three tasks are built:
- a question is given: question answering;
- a source is data, JSON or "key: value" fields ("name: Apna Indian Kitchen | city: Santa Barbara | ...") or a table:
  data to text;
- otherwise: a summary of the sources.
"""

import json
import re

KINDS = ("qa", "summary", "data2text")
_FIELD = re.compile(r"^\s*[A-Za-z][\w .'/()-]{0,40}:\s*\S")
MIN_FIELDS = 3


def guess_task(question: str | None, sources: list[str]) -> str:
    if question and question.strip():
        return "qa"
    if any(is_data(s) for s in sources):
        return "data2text"
    return "summary"


def is_data(text: str) -> bool:
    """JSON, at least MIN_FIELDS "key: value" fields making up most of the text's parts, or a table: three lines or more
    cut by one separator as many times each."""
    text = text.strip()
    if not text:
        return False
    if text[:1] in "{[":
        try:
            json.loads(text)
            return True
        except ValueError:
            pass
    parts = [p for p in re.split(r"\s\|\s|\n", text) if p.strip()]
    fields = sum(bool(_FIELD.match(p)) for p in parts)
    if fields >= MIN_FIELDS and fields >= 0.6 * len(parts):
        return True
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) >= 3:
        for sep, least in (("|", 1), ("\t", 1), (";", 2), (",", 2)):
            counts = {line.count(sep) for line in lines}
            if len(counts) == 1 and min(counts) >= least:
                return True
    return False
