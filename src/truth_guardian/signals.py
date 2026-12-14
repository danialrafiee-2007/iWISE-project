"""Per-sentence signals for the fusion model. Each signal returns one dict per answer sentence.

Bump a signal's version whenever its output could change, so cached features are rebuilt.
"""

import hashlib
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import numpy as np

from truth_guardian import models, multicheck
from truth_guardian.baselines.lexical import sentence_score
from truth_guardian.evidence import CACHED_SETS, _evidence, evidence_for
from truth_guardian.retrieval import Bm25, ranked, retrieve
from truth_guardian.schema import Sample
from truth_guardian.symbolic import check_sample
from truth_guardian.text import Sentence, content_words, split_sentences

PREMISE_SENTENCES = 5


@lru_cache(maxsize=CACHED_SETS)
def _bm25(sentences: tuple[str, ...]) -> Bm25:
    return Bm25(list(sentences))


def premises(sample: Sample, sentences: list[Sentence]) -> list[str]:
    """Hybrid-retrieved evidence (BM25 + embeddings, top 5 source sentences) for each answer sentence."""
    evidence = evidence_for(sample, models.encode)
    if not evidence.sentences:
        return ["" for _ in sentences]
    bm25 = _bm25(tuple(evidence.sentences))
    embeddings = models.encode([s.text for s in sentences])
    return [
        " ".join(evidence.sentences[i] for i in retrieve(s.text, e, evidence, bm25, PREMISE_SENTENCES))
        for s, e in zip(sentences, embeddings)
    ]


def sentences_read(sample: Sample, sentences: list[Sentence], encode=None) -> list[list[str]]:
    """The same five source sentences as premises() gives the models, for each answer sentence, the closest first (D-387):
    what the report shows of a claim's evidence beside the first."""
    encode = encode or models.encode
    evidence = evidence_for(sample, encode)
    if not evidence.sentences or not sentences:
        return [[] for _ in sentences]
    bm25 = _bm25(tuple(evidence.sentences))
    return [
        [evidence.sentences[i] for i in ranked(s.text, e, evidence, bm25, PREMISE_SENTENCES)]
        for s, e in zip(sentences, encode([s.text for s in sentences]))
    ]


def closest(sample: Sample, queries: list[str], room: int, sizes: Callable[[list[str]], list[int]], encode=None) -> str:
    """The source sentences closest to the queries (the hybrid search above) that fit in `room` tokens, in the sources'
    order: what a model with a limit reads of sources beyond it (P7, D-392; P4, D-393). Each query gives its next closest
    in turn, so every one has its evidence in. sizes: the model's token count of each text. "" when nothing fits."""
    encode = encode or models.encode
    texts = tuple(d.text for d in sample.documents if d.source != "question")
    places = [(k, s.start, s.end) for k, text in enumerate(texts) for s in split_sentences(text)]
    if not places:
        return ""
    evidence = _evidence(encode, texts)
    bm25 = _bm25(tuple(evidence.sentences))
    size = sizes(evidence.sentences)
    orders = [ranked(q, e, evidence, bm25, len(places)) for q, e in zip(queries, encode(queries))]
    kept: set[int] = set()
    for i in (i for turn in zip(*orders) for i in turn):
        if i not in kept and size[i] < room:
            kept.add(i)
            room -= size[i] + 1
    # What stood between two kept neighbours stays as it was; a line break stands where sentences were left out.
    text = ""
    for i in sorted(kept):
        k, start, end = places[i]
        joined = i - 1 in kept and places[i - 1][0] == k
        text += (texts[k][places[i - 1][2]:start] if joined else "\n" if text else "") + texts[k][start:end]
    return text


def lexical(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    context = content_words(" ".join([sample.question or "", *(d.text for d in sample.documents)]))
    return [{"lex_unsupported": sentence_score(s.text, context)} for s in sentences]


def dense(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    evidence = evidence_for(sample, models.encode)
    if not evidence.sentences:
        return [{"dense_max": 0.0} for _ in sentences]
    similarities = models.encode([s.text for s in sentences]) @ evidence.embeddings.T
    return [{"dense_max": float(v)} for v in similarities.max(axis=1)]


def symbolic(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    return [
        {
            "sym_numbers": c.numbers,
            "sym_numbers_unmatched": c.numbers_unmatched,
            "sym_entities": c.entities,
            "sym_entities_unmatched": c.entities_unmatched,
            "sym_null_mentions": c.null_mentions,
            "sym_spans": [list(span) for span in c.spans],
        }
        for c in check_sample(sample, sentences)
    ]


def _nli_rows(sample: Sample, sentences: list[Sentence], model_name: str, prefix: str) -> list[dict]:
    pairs = list(zip(premises(sample, sentences), (s.text for s in sentences)))
    probs = models.nli_probabilities(pairs, model_name) if pairs else np.zeros((0, 3))
    return [{f"{prefix}_{label}": float(p) for label, p in zip(models.NLI_LABELS, row)} for row in probs]


def nli(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    return _nli_rows(sample, sentences, models.NLI_MODEL, "nli")


def nli_large(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    return _nli_rows(sample, sentences, models.NLI_LARGE_MODEL, "nlil")


def hhem(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    pairs = list(zip(premises(sample, sentences), (s.text for s in sentences)))
    return [{"hhem_consistency": float(v)} for v in (models.hhem_consistency(pairs) if pairs else [])]


def p3(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    """P3's risk that each sentence is not supported by its evidence (models.p3_risk, D-229), on the same evidence HHEM
    reads; the fusion model reads it beside the other signals."""
    pairs = list(zip(premises(sample, sentences), (s.text for s in sentences)))
    return [{"p3_risk": float(v)} for v in (models.p3_risk(pairs) if pairs else [])]


# The P3 model this signal was trained into the fusion model with: the Kaggle run that made it (scriptVersionId). The
# one trained again (D-408) is read on this one's scale (models.on_scale), so the fusion model stays.
P3_VERSION = "v1:p3-nli-deberta-v3-base:kaggle-374823165"


def p4_premise(sample: Sample) -> str:
    """What P4 reads the answer beside, as it was trained (training/p4-summaries/p4_data.py): the question, a line
    break, then every source one per line."""
    question = (sample.question or "").strip()
    documents = "\n".join(d.text for d in sample.documents if d.source != "question")
    return f"{question}\n{documents}" if question else documents


# Of sources longer than P4 can hold beside the answer, the tokens it reads: the sentences closest to the answer's. Cut at
# its limit instead, a long file put first left it none of the sources after it (D-393).
P4_READS = 1024


def p4_reads(sample: Sample, sentences: list[Sentence], encode=None) -> str:
    """What P4 reads beside the answer: the question and the sources whole, as it was trained, when they fit in its limit
    with the answer, else the question and the source sentences closest to the answer's sentences (D-393)."""
    whole = p4_premise(sample)
    if len((whole + sample.answer).encode("utf-8")) < models.P4_MAX_LENGTH - 3:  # a token is a byte or more
        return whole
    question = (sample.question or "").strip()
    sources, answer, asked = models.p4_sizes([whole, sample.answer, question])
    if sources + answer <= models.P4_MAX_LENGTH - 3:
        return whole
    room = min(P4_READS, models.P4_MAX_LENGTH - 3 - answer) - asked - 1
    text = closest(sample, [s.text for s in sentences], room, models.p4_sizes, encode)
    return (f"{question}\n{text}" if question else text) if text else whole


def p4(sample: Sample, sentences: list[Sentence], encode=None) -> list[dict]:
    """P4's risk for each sentence (D-231): the highest probability of its tokens, read once for the whole answer beside
    the sources (p4_reads, models.p4_tokens); its tokens are kept for the suspect words (p4_words)."""
    if not sentences:
        return []
    tokens = models.p4_tokens(p4_reads(sample, sentences, encode), sample.answer)
    rows = []
    for s in sentences:
        mine = [[a, b, p] for a, b, p in tokens if a < s.end and s.start < b]
        rows.append({"p4_risk": max((p for *_, p in mine), default=0.0), "p4_tokens": mine})
    return rows


# The P4 run this signal was trained into the fusion model with (its out-of-fold scores on train, the full model's on dev).
P4_VERSION = "v1:p4-modernbert-long-4096:kaggle-notebook11fcb1a9f7"
# P4 learned on RAGTruth, whose sources are 76 words and more (every dev one 113 and more); on shorter ones it reads
# poorly (one-sentence sources: right answers marked; HaluEval QA, sources about 70 words: answer AUROC 0.674 alone), so
# the app reads answers over shorter sources with the model before P4 (web/engine.py).
P4_MIN_WORDS = 100


def p4_suits(sample: Sample) -> bool:
    """Whether the sources (with the question) are long enough for P4, as it was trained and measured."""
    return len(p4_premise(sample).split()) >= P4_MIN_WORDS


# P4's word line for the suspect words: chosen on each half of RAGTruth dev's source groups on Kaggle (0.4 and 0.3) and
# measured on the other (span F1 0.576 and 0.618, cross-fitted 0.597); the app uses their mean.
P4_WORD_LINE = 0.35


def p4_words(rows: list[dict]) -> list[tuple[int, int, float]]:
    """The answer's suspect words by P4: ranges of tokens at or above its word line, each with its highest probability.
    A token across two sentences is counted once."""
    from truth_guardian.detector import merged

    tokens = sorted({tuple(t) for row in rows for t in row.get("p4_tokens", [])})
    return [(a, b, round(max(p for x, y, p in tokens if a <= x and y <= b), 4)) for a, b in merged(tokens, P4_WORD_LINE)]


def polarity(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    from truth_guardian.polarity import check_sample as polarity_check

    return [
        {
            "pol_candidate": int(c.candidate),
            "pol_confirmed": int(c.confirmed),
            "pol_contradiction": c.contradiction if c.contradiction is not None else 0.0,
            "pol_spans": [list(s) for s in c.negation_spans + c.antonym_spans] if c.confirmed else [],
            "pol_evidence": c.evidence if c.confirmed else "",
        }
        for c in polarity_check(sample, sentences)
    ]


def nearly(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    """A sentence that nearly repeats a source sentence with a word or two changed, which the source contradicts
    (nearly.py, D-331): a caution on the claim, no change to the risk."""
    from truth_guardian.nearly import check_sample as nearly_check

    return [
        {
            "near_candidate": int(c.candidate),
            "near_confirmed": int(c.confirmed),
            "near_contradiction": c.contradiction if c.contradiction is not None else 0.0,
            "near_evidence": c.evidence if c.confirmed else "",
        }
        for c in nearly_check(sample, sentences)
    ]


def shifts(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    from truth_guardian.shifts import check_sample as shift_check

    return [
        {
            "shift_kind": c.kind if c.confirmed else "",
            "shift_candidate": int(c.candidate),
            "shift_confirmed": int(c.confirmed),
            "shift_overrides": int(c.overrides),
            "shift_entailment": c.entailment if c.entailment is not None else 1.0,
            "shift_spans": [list(x) for x in c.spans] if c.confirmed else [],
            "shift_evidence": c.evidence if c.confirmed else "",
            "shift_detail": c.detail if c.confirmed else "",
        }
        for c in shift_check(sample, sentences)
    ]


def flips(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    from truth_guardian.flips import check_sample as flip_check

    return [
        {
            "flip_kind": c.kind if c.confirmed else "",
            "flip_confirmed": int(c.confirmed),
            "flip_original": c.original_entailment if c.original_entailment is not None else 0.0,
            "flip_flipped": c.flipped_entailment if c.flipped_entailment is not None else 0.0,
            "flip_spans": [list(x) for x in c.spans] if c.confirmed else [],
            "flip_detail": c.detail if c.confirmed else "",
        }
        for c in flip_check(sample, sentences, premises(sample, sentences))
    ]


def values(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    from truth_guardian.values import check_sample as value_check

    return [
        {
            "val_tries": c.tries,
            "val_confirmed": int(c.confirmed),
            "val_contradiction": c.contradiction,
            "val_entailment": c.entailment,
            "val_spans": [list(c.span)] if c.confirmed else [],
            "val_original": c.original,
            "val_replacement": c.replacement,
            "val_evidence": c.evidence,
        }
        for c in value_check(sample, sentences)
    ]


def calc(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    """Calculations of each sentence recomputed (calc.py): the first wrong one, and the formulas of those borne out."""
    from truth_guardian.calc import check_sample as calc_check

    rows = []
    for s, c in zip(sentences, calc_check(sample, sentences)):
        wrong = c.wrong[0] if c.wrong else None
        rows.append({
            "calc_checked": len(c.findings),
            "calc_verified": len(c.verified),
            "calc_wrong": int(wrong is not None),
            "calc_spans": [[s.start + wrong.span[0], s.start + wrong.span[1]]] if wrong else [],
            "calc_original": wrong.stated if wrong else "",
            "calc_replacement": wrong.expected if wrong else "",
            "calc_detail": wrong.detail if wrong else "",
            "calc_evidence": wrong.evidence if wrong else "",
            "calc_verified_detail": [f.detail for f in c.verified],
        })
    return rows


def mismatch(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    """A detail of the source sentence a sentence restates changed into another of its kind, or two of its values or
    names exchanged (mismatch.py, D-342)."""
    from truth_guardian.mismatch import check_sample as mismatch_check

    return [
        {
            "mis_confirmed": int(c.confirmed),
            "mis_kind": c.kind,
            "mis_spans": [list(x) for x in c.spans],
            "mis_original": c.original,
            "mis_replacement": c.replacement,
            "mis_evidence": c.evidence,
            "mis_detail": c.detail,
        }
        for c in mismatch_check(sample, sentences)
    ]


def detector(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    """Token probabilities of the trained detector (detector.py), as absolute character ranges in the answer."""
    from truth_guardian.detector import shipped

    model = shipped()
    if model is None or not sentences:
        return [{"det_max": 0.0, "det_tokens": []} for _ in sentences]
    # Kept per (evidence, sentence) like the other models' outputs (D-322): an answer checked again, or a healing round
    # that leaves most sentences as they were, reads only what changed.
    pairs = list(zip(premises(sample, sentences), (s.text for s in sentences)))
    tokens = models.cached_rows("detector", pairs, model.tokens)
    return [
        {"det_max": max((p for *_, p in t), default=0.0), "det_tokens": [[s.start + a, s.start + b, round(p, 4)] for a, b, p in t]}
        for s, t in zip(sentences, tokens)
    ]


def _detector_version() -> str:
    """Keyed by the active detector's weights (ModernBERT when present, D-228), found as detector.active_path does but
    without importing it (detector.py imports this module)."""
    folder = Path(__file__).resolve().parents[2] / "models" / "detector"
    modern = folder / "modernbert"
    weights = (modern if (modern / "model.safetensors").exists() and (modern / "thresholds.json").exists() else folder / "full") / "model.safetensors"
    fingerprint = hashlib.sha256(weights.read_bytes()).hexdigest()[:12] if weights.exists() else "missing"
    return f"v1:{fingerprint}:top{PREMISE_SENTENCES}"


def _flip_version() -> str:
    from truth_guardian.flips import ACTIVE, MAX_FLIPS, MIN_FLIPPED_ENTAILMENT, MIN_GAIN

    return f"v1:wordnet3.0:{models.NLI_MODEL}:top{PREMISE_SENTENCES}:max{MAX_FLIPS}:" + ":".join(f"{k}{MIN_FLIPPED_ENTAILMENT[k]}-{MIN_GAIN[k]}" for k in ACTIVE)


def _value_version() -> str:
    from truth_guardian.values import CANDIDATES, CONFIRM_CONTRADICTION, CONFIRM_CONTRAST, CONFIRM_ENTAILMENT, HOLDING_ENTAILMENT, MIN_OVERLAP

    return f"v1:{models.NLI_MODEL}:top{CANDIDATES}:overlap{MIN_OVERLAP}:e{CONFIRM_ENTAILMENT}:c{CONFIRM_CONTRADICTION}:x{CONFIRM_CONTRAST}:h{HOLDING_ENTAILMENT}"


def _calc_version() -> str:
    from truth_guardian.calc import HEDGE_SLACK, MAX_PARTS, MIN_OVERLAP, TOP_SOURCES, TOTALS_FROM_SOURCES

    return f"v1:top{TOP_SOURCES}:overlap{MIN_OVERLAP}:parts{MAX_PARTS}:totals{int(TOTALS_FROM_SOURCES)}:hedge{HEDGE_SLACK}"


def _mismatch_version() -> str:
    """Keyed by the rule's own file, since its word families are its settings."""
    from truth_guardian import mismatch as rule

    families = hashlib.sha256(Path(rule.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
    return f"v1:{families}:top{rule.CANDIDATES}"


def _shift_version() -> str:
    from truth_guardian.shifts import CONFIRM_ENTAILMENT, QUANTIFIER_OVERLAP

    return f"v3:wordnet3.0:{models.NLI_MODEL}:" + ":".join(f"{k}{v}" for k, v in CONFIRM_ENTAILMENT.items()) + f":qoverlap{QUANTIFIER_OVERLAP}"


def spans_per_sentence(spans: list[dict], sentences: list[Sentence]) -> list[dict]:
    """Share of each sentence covered by predicted spans, and the highest span confidence touching it."""
    rows = []
    for s in sentences:
        covered = {i for sp in spans for i in range(max(sp["start"], s.start), min(sp["end"], s.end))}
        touching = [sp["confidence"] for sp in spans if sp["start"] < s.end and s.start < sp["end"]]
        rows.append({"cover": len(covered) / max(s.end - s.start, 1), "max_confidence": max(touching, default=0.0)})
    return rows


def lettuce(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    question = sample.question if sample.meta.task in {"qa", "dialogue"} else None
    spans = models.lettuce_spans([d.text for d in sample.documents], question, sample.answer)
    return [
        {"lettuce_cover": r["cover"], "lettuce_max": r["max_confidence"]}
        for r in spans_per_sentence(spans, sentences)
    ]


SIGNALS: dict[str, tuple[str, Callable]] = {
    "lexical": ("v1", lexical),
    "dense": (f"v1:{models.EMBEDDING_MODEL}", dense),
    "symbolic": ("v2", symbolic),
    "nli": (f"v1:{models.NLI_MODEL}:hybrid-top{PREMISE_SENTENCES}", nli),
    "nli_large": (f"v1:{models.NLI_LARGE_MODEL}:hybrid-top{PREMISE_SENTENCES}", nli_large),
    "hhem": (f"v1:{models.HHEM_REVISION[:8]}:hybrid-top{PREMISE_SENTENCES}", hhem),
    "p3": (P3_VERSION, p3),
    "p4": (P4_VERSION, p4),
    "lettuce": (f"v1:{models.LETTUCE_MODEL}", lettuce),
    "polarity": (f"v2:wordnet3.0:{models.NLI_MODEL}:overlap0.65:ratio2.5:confirm0.8", polarity),
    "shifts": (_shift_version(), shifts),
    "flips": (_flip_version(), flips),
    "values": (_value_version(), values),
    "calc": (_calc_version(), calc),
    "mismatch": (_mismatch_version(), mismatch),
    "detector": (_detector_version(), detector),
    "nearly": (f"v1:{models.NLI_MODEL}:shared0.6:new3:confirm0.9", nearly),
    "multilingual": (multicheck.version(), multicheck.signal),
}
