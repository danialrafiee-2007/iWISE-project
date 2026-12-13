"""Explanations for flagged sentences: hallucination type, word-level spans and a human-readable reason.

Types follow the project taxonomy; the evidence text shown to users is the retrieved premise.
"""

from typing import NamedTuple

from truth_guardian.schema import HallucinationType

WEAK_EVIDENCE_SIMILARITY = 0.3


class Explanation(NamedTuple):
    type: HallucinationType
    spans: list[tuple[int, int]]
    reason: str


ELSEWHERE = "the sources have this number, but not where they speak of this"


def _absent(row: dict) -> str:
    """What is said of the numbers and names the sentence's unmatched ones are: in no source, or only elsewhere in them (D-399)."""
    only = len(row.get("sym_elsewhere", [])) == row.get("sym_numbers_unmatched", 0) and not row.get("sym_entities_unmatched", 0)
    return ELSEWHERE if only else "a number, date or name does not appear in the sources"


def explain_sentence(row: dict, start: int, end: int) -> Explanation:
    """row holds one sentence's cached signals (symbolic, nli and dense keys are used when present)."""
    symbolic_spans = [tuple(span) for span in row.get("sym_spans", [])]
    if row.get("pol_confirmed", 0):
        spans = [tuple(span) for span in row.get("pol_spans", [])] or [(start, end)]
        return Explanation(HallucinationType.CONTRADICTED, spans, "it states the opposite of a source sentence it otherwise repeats")
    if row.get("shift_overrides", 0):
        spans = [tuple(span) for span in row.get("shift_spans", [])] or [(start, end)]
        return Explanation(HallucinationType.CONTRADICTED, spans, f"it swaps who did what: {row.get('shift_detail', '')}")
    if row.get("val_confirmed", 0):
        spans = [tuple(span) for span in row.get("val_spans", [])] or [(start, end)]
        other = f": the source it restates has {row['val_replacement']} here" if row.get("val_replacement") else ""
        return Explanation(HallucinationType.CONTRADICTED, spans, f"it puts a value of the sources on the wrong subject{other}")
    if row.get("calc_wrong", 0):
        spans = [tuple(span) for span in row.get("calc_spans", [])] or [(start, end)]
        return Explanation(HallucinationType.CONTRADICTED, spans, f"the calculation does not hold: {row.get('calc_detail', '')}")
    if row.get("mis_confirmed", 0):  # mismatch.py (D-342)
        spans = [tuple(span) for span in row.get("mis_spans", [])] or [(start, end)]
        return Explanation(HallucinationType.CONTRADICTED, spans, f"it changes a detail of the source: {row.get('mis_detail', '')}")
    if row.get("shift_confirmed", 0):
        spans = [tuple(span) for span in row.get("shift_spans", [])] or [(start, end)]
        return Explanation(HallucinationType.OVERCLAIM, spans, f"it claims more than the sources: {row.get('shift_detail', '')}")
    if row.get("flip_confirmed", 0):
        spans = [tuple(span) for span in row.get("flip_spans", [])] or [(start, end)]
        return Explanation(HallucinationType.OVERCLAIM, spans, f"it claims more than the sources: {row.get('flip_detail', '')}")
    if row.get("p7_kind") is not None:  # P7 decides conflict or baseless where no rule proves either (D-233)
        return _by_kind(row, row["p7_kind"], symbolic_spans, start, end)
    if row.get("sym_numbers_unmatched", 0) or row.get("sym_entities_unmatched", 0):
        # errortype.differs (D-387): a source sentence says it with another value, or none speaks of it.
        said = "a number, date or name differs from what the sources say" if row.get("differs") else _absent(row)
        return Explanation(HallucinationType.NUMERIC_ENTITY_MISMATCH, symbolic_spans, said)
    if row.get("sym_null_mentions", 0):
        return Explanation(HallucinationType.UNSUPPORTED, symbolic_spans, "the sources leave this attribute unspecified")
    if row.get("m_numbers_unmatched", 0):  # the multilingual check (multicheck.py)
        spans = [tuple(span) for span in row.get("m_number_spans", [])] or [(start, end)]
        return Explanation(HallucinationType.NUMERIC_ENTITY_MISMATCH, spans, "a number or date does not appear in the sources")
    contradiction, entailment, neutral = (row.get(f"nli_{k}", row.get(f"m_nli_{k}", 0.0)) for k in ("contradiction", "entailment", "neutral"))
    if contradiction >= 0.5 and contradiction >= neutral:
        return Explanation(HallucinationType.CONTRADICTED, [(start, end)], "the closest source passage says otherwise")
    if row.get("dense_max", 1.0) < WEAK_EVIDENCE_SIMILARITY:
        return Explanation(HallucinationType.WEAK_EVIDENCE, [(start, end)], "no source passage is about this claim")
    return Explanation(HallucinationType.UNSUPPORTED, [(start, end)], "the sources do not support this claim")


def _by_kind(row: dict, probabilities: list[float], symbolic_spans: list[tuple[int, int]], start: int, end: int) -> Explanation:
    """P7's call (errortype.py): conflict with the sources or baseless, evident or subtle; the symbolic check's spans and
    words are kept when it found a number, date or name the sources do not hold."""
    from truth_guardian import errortype

    kind = errortype.label(probabilities)
    numbers = row.get("sym_numbers_unmatched", 0) or row.get("sym_entities_unmatched", 0)
    spans = symbolic_spans if (numbers or row.get("sym_null_mentions", 0)) and symbolic_spans else [(start, end)]
    if errortype.conflict(probabilities):
        said = "a number, date or name differs from what the sources say" if numbers else "the sources say otherwise"
        return Explanation(HallucinationType.CONTRADICTED, spans, f"{said} ({kind})")
    if numbers:
        said = _absent(row)
    elif row.get("sym_null_mentions", 0):
        said = "the sources leave this attribute unspecified"
    elif row.get("dense_max", 1.0) < WEAK_EVIDENCE_SIMILARITY:
        return Explanation(HallucinationType.WEAK_EVIDENCE, spans, f"no source passage is about this claim ({kind})")
    else:
        said = "the sources do not support this claim"
    return Explanation(HallucinationType.UNSUPPORTED, spans, f"{said} ({kind})")


def refine_spans(flagged: list[tuple[int, int]], rows: list[dict], starts: list[int], ends: list[int]) -> list[tuple[int, int]]:
    """Inside flagged sentences, prefer exact symbolic spans; otherwise keep the whole sentence."""
    spans: list[tuple[int, int]] = []
    for row, start, end in zip(rows, starts, ends):
        if (start, end) not in flagged:
            continue
        spans += explain_sentence(row, start, end).spans
    return spans
