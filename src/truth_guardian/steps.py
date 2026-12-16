"""What a check tells while it runs, for the page's diagram (D-434): the steps it will take, each step as it starts, and
what the step gave to the next ones, the very values the engine goes on with. Nothing here changes a report, nothing is
worked out when nobody listens, and what fails in telling never stops a check.

A check takes its listener as `progress`: a plain function is told the name of each step as it starts; a Steps is told
the rest as well.
"""

import logging
import time
from collections.abc import Callable, Iterable

log = logging.getLogger(__name__)


class Steps:
    """started(stage) when a step begins; gave(stage, output, seconds) when it ends; plan(stages) once, before the first.
    then: the steps that come after the engine's own (the evidence given with the answer)."""

    then: tuple[str, ...] = ()
    sample = None  # the sample as it was given, when the check reads another writing of it (through)

    def __init__(
        self, started: Callable[[str], None] | None = None, gave: Callable[[str, dict | None, float | None], None] | None = None,
        plan: Callable[[list[str]], None] | None = None,
    ):
        self._started, self._gave, self._planned = started, gave, plan
        self._at: dict[str, float] = {}

    @classmethod
    def of(cls, progress) -> "Steps":
        return progress if isinstance(progress, Steps) else cls(progress)

    def __call__(self, stage: str) -> None:
        self._at[stage] = time.perf_counter()
        if self._started:
            self._started(stage)

    def plan(self, stages: Iterable[str]) -> None:
        if self._planned:
            self._planned([*stages, *self.then])

    def gave(self, stage: str, output: Callable[[], dict], took: float | None = None) -> None:
        """output is worked out only when someone listens; took: the step's own seconds, when others ran beside it."""
        if not self._gave:
            return
        if took is None and stage in self._at:
            took = time.perf_counter() - self._at[stage]
        try:
            out = output()
        except Exception:
            log.exception("what the step %s gave could not be told", stage)
            out = None
        self._gave(stage, out, took)

    def through(self, back: Callable[[dict], dict], sample) -> "Steps":
        """The same listener, each output passed through back first (quantities.py shows the sources as they are); sample:
        the sample before its sources were written anew."""
        if not self._gave:
            return self
        inner = Steps(self._started, lambda stage, out, took: self._gave(stage, back(out) if out else out, took), self._planned)
        inner.then, inner.sample = self.then, sample
        return inner

    def given(self, sample, sentences) -> None:
        """What the check was given, told before its first step."""
        self.gave("answer", lambda: answer(sample, sentences))
        self.gave("sources", lambda: sources(self.sample or sample))


# ---- What each step gave, sentence by sentence ----

_r = lambda x: round(float(x or 0), 4)


def _words(answer: str, s, spans) -> list[list]:
    """The marked words of one sentence, each with its place in it: [word, start, end], in the sentence's characters."""
    found = []
    for a, b, *_ in sorted(tuple(span) for span in spans or []):
        a, b = max(a, s.start), min(b, s.end)
        word = answer[a:b]
        a += len(word) - len(word.lstrip())
        if word.strip():
            found.append([word.strip(), a - s.start, a - s.start + len(word.strip())])
    return found


def _rule(name: str, *more: str):
    """A rule's row: nothing but that it found nothing, or what it found."""
    fields = {"from": "original", "to": "replacement", "evidence": "evidence"}

    def read(answer: str, s, row: dict) -> dict:
        if not row.get(f"{name}_confirmed") and not row.get(f"{name}_wrong"):
            return {"found": False}
        told = {"found": True, "words": _words(answer, s, row.get(f"{name}_spans"))}
        return told | {key: row[f"{name}_{field}"] for key, field in fields.items() if key in more and row.get(f"{name}_{field}")}

    return read


def _calc(answer: str, s, row: dict) -> dict:
    return {"checked": int(row.get("calc_checked") or 0), **_rule("calc", "from", "to", "evidence")(answer, s, row), "formulas": list(row.get("calc_verified_detail") or [])}


def _symbolic(answer: str, s, row: dict) -> dict:
    elsewhere = len(row.get("sym_elsewhere") or [])  # numbers the sources have, but not beside this sentence's evidence (D-399)
    return {
        "numbers": [int(row.get("sym_numbers") or 0), int(row.get("sym_numbers_unmatched") or 0) - elsewhere],
        "names": [int(row.get("sym_entities") or 0), int(row.get("sym_entities_unmatched") or 0)],
        **({"elsewhere": elsewhere} if elsewhere else {}), "words": _words(answer, s, row.get("sym_spans")),
    }


def _p4(answer: str, s, row: dict) -> dict:
    from truth_guardian.signals import p4_words

    return {"value": _r(row.get("p4_risk")), "words": _words(answer, s, p4_words([row]))}


def _detector(answer: str, s, row: dict) -> dict:
    from truth_guardian.detector import suspects

    return {"value": _r(row.get("det_max")), "words": _words(answer, s, suspects([row]))}


def _exact(answer: str, s, row: dict) -> dict:
    """The detector asked for a flagged claim's exact words (D-322): its tokens from the word line on, as the report marks
    them; a sentence that is not flagged has none."""
    from truth_guardian.detector import merged, word_threshold

    words = merged([tuple(t) for t in row.get("det_tokens") or []], word_threshold()) if row.get("flagged") else []
    return {"value": _r(row.get("det_max")), "words": _words(answer, s, words)}


def _persian(answer: str, s, row: dict) -> dict:
    """value: the sentence's risk after the rule of the changed sign (D-407), whose finding is told beside the detector's words."""
    from truth_guardian.detector import merged

    read = merged([tuple(t) for t in row.get("det_tokens") or []], row.get("det_threshold") or 1.1)
    changed = _rule("mis", "from", "to", "evidence")(answer, s, row)
    return changed | {"value": _r(row.get("risk", row.get("det_max"))), "words": _words(answer, s, [*read, *(row.get("mis_spans") or [])])}


ROWS: dict[str, Callable[[str, object, dict], dict]] = {
    "lexical": lambda answer, s, row: {"value": _r(row.get("lex_unsupported"))},
    "dense": lambda answer, s, row: {"value": _r(row.get("dense_max"))},
    "symbolic": _symbolic,
    "hhem": lambda answer, s, row: {"value": _r(row.get("hhem_consistency"))},
    "p3": lambda answer, s, row: {"value": _r(row.get("p3_risk"))},
    "p4": _p4,
    "polarity": _rule("pol", "evidence"),
    "shifts": _rule("shift", "evidence"),
    "flips": _rule("flip"),
    "values": _rule("val", "from", "to", "evidence"),
    "calc": _calc,
    "mismatch": _rule("mis", "from", "to", "evidence"),
    "nearly": _rule("near", "evidence"),
    "detector": _detector,
    "exact": _exact,
    "persian": _persian,
    "multilingual": lambda answer, s, row: {
        "value": _r(row.get("m_dense_max")), "supports": _r(row.get("m_nli_entailment")), "contradicts": _r(row.get("m_nli_contradiction")),
        "numbers": [int(row.get("m_numbers") or 0), int(row.get("m_numbers_unmatched") or 0)],
    },
}


def rows(stage: str, answer: str, sentences, found: list[dict]) -> dict:
    return {"rows": [ROWS[stage](answer, s, row) for s, row in zip(sentences, found)]}


def answer(sample, sentences) -> dict:
    return {"sentences": [s.text for s in sentences], "question": sample.question or None}


def sources(sample) -> dict:
    from truth_guardian.text import split_sentences

    given = [d for d in sample.documents if d.source != "question"]
    return {"sources": [{"name": d.origin or d.id, "sentences": len(split_sentences(d.text)), "words": len(d.text.split())} for d in given]}


def score(before, after, thresholds: dict, short: float | None = None) -> dict:
    """The risk of each sentence and of the answer as the fusion model gave it, and after the rules (and TG6)."""
    return {
        "rows": [{"before": _r(b.score), "value": _r(a.score), "flagged": a.score >= thresholds["sentence"]} for b, a in zip(before.sentences, after.sentences)],
        "answer": {"before": _r(before.score), "value": _r(after.score)},
        "lines": {"answer": thresholds["response"], "sentence": thresholds["sentence"]},
        "short": None if short is None else _r(short),
    }


def claims(answer: str, sentences, flagged: set, found: list[dict], fixes: list[list], focus: list[list] | None = None) -> dict:
    """closest: the first of the source sentences read for the claim. The evidence the report shows is chosen with the verdict."""
    return {"rows": [
        {
            "flagged": (s.start, s.end) in flagged, "closest": next(iter(row.get("read") or row.get("m_closest") or []), ""),
            "fixes": [[f.original, f.replacement] for f in fix if f.replacement], "words": _words(answer, s, mark),
        }
        for s, row, fix, mark in zip(sentences, found, fixes, focus or [[] for _ in sentences])
    ]}


def checks(omissions, conflicts, citations, shares) -> dict:
    return {
        "missing": list(omissions.missing) if omissions else [],
        "conflicts": [[c.first_value, c.second_value] for c in conflicts],
        "citations": [sum(c is not None for c in citations), sum(c is not None and c.wrong for c in citations)],
        "rows": [{"value": None if s is None else _r(s)} for s in shares],
    }


def verdict(report) -> dict:
    risk = report.domain.calibrated_risk if report.domain else report.risk
    line = report.domain.decision if report.domain else report.response_threshold
    return {"verdict": report.verdict, "risk": _r(risk), "line": line, "grade": report.card.grade if report.card else None}


def given(report) -> dict:
    found = report.given
    return {"pieces": [{"text": p.text, "status": p.status} for p in found.pieces] if found else [], "as_source": bool(found and found.as_source)}
