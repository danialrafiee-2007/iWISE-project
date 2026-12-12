"""The short-answer check (D-232, P6): an answer of a few words, read after its question against the sources.

Both of the brain's checks read a sentence against its evidence and never ask whether it answers the question, so an
answer of a few words that the sources hold but that answers another question ("308", the year of another event)
passes them: on the app's own XQuAD cases (D-172) the multilingual check reached AUROC 0.48 to 0.54 and the English
engine 0.495. P6 is the app's multilingual NLI model (MoritzLaurer/mDeBERTa-v3-base-mnli-xnli) trained on a Kaggle GPU
on SQuAD v1.1 train (branch train/p6-short-answers, notebook1a626c823d) into "does this answer, by this passage, answer
this question?": premise = the passage, hypothesis = the question, a line break, the answer. On HaluEval QA, another
kind of wrong answer, it reached AUROC 0.915 (the English engine 0.913).

Two faults showed later and were mended in D-390. An answer right about what was asked passed with a false detail beside
it ("The bridge opened in 1998 and is 900 metres long"), for P6 looked only for the answer and its word replaced the
engine's: now a sentence in which the engine's own rules found a wrong detail is never lowered (`apply`). And an answer to
one part of a question of two parts was called a hallucination: now each part is read by itself (`parts`, `read`), and the
report names the part left out. P6 was then trained once more, on SQuAD train only, to read also what an answer says
beside the answer, and its weights are the mean of the two trainings (scripts/kaggle_tg6_round_two.py, kaggle_tg6_mix.py):
of 2,053 purposely hard short answers no choice had read, 94% are told right, 73% before, and of their 1,172 wrong ones 59
pass, 313 before. On D-172's XQuAD cases AUROC is 0.981 (English) and 0.977 to 0.994 in Spanish, Arabic, Russian and
Chinese (never trained on). A question that joins two facts of its sources costs it a little: of 452 right HaluEval QA
answers it shows 83.6%, 85.6% before. Every figure is in eval/results/tg6_round_two_20261212.json.

For an answer of at most MAX_WORDS words (citations left out; Chinese characters count as half a word) with a
question, the answer's and its sentences' risk become P6's, placed on the fusion model's scale so that P6's own line,
0.5, falls on the model's line: the verdict, the claims, the guarantee and triage follow. Sources longer than P6 reads
at once are read in overlapping windows; the answer is as right as its best window. P6 learned on passages that hold
the answer (a right one, or another question's): it decides only when the sources hold at least IN_SOURCES of the
answer's words. An answer the sources do not hold is left to the fusion model, which reads unsupported words: over a
text about ghee, P6 put "Anne Frank died in 1945 in Bergen-Belsen" at 0.03. Persian is not routed here (P6 is
unmeasured in Persian). Without models/p6 nothing changes.
"""

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from truth_guardian.schema import Sample

FOLDER = Path(__file__).resolve().parents[2] / "models" / "p6"
MAX_LENGTH = 512  # as trained
MAX_WORDS = 10  # 93 to 98% of XQuAD's answers (6 words: 90 to 95%); longer answers are sentences the fusion model reads
LINE = 0.5  # P6's own line: a probability
STRIDE_SHARE = 0.5
_CITATION = re.compile(r"\[\d+\]")
_HAN = re.compile(r"[一-鿿]")


def available(folder: Path = FOLDER) -> bool:
    return (folder / "model.safetensors").exists()


def words(answer: str) -> float:
    plain = _CITATION.sub("", answer)
    return len(_HAN.findall(plain)) / 2 if _HAN.search(plain) else len(plain.split())


IN_SOURCES = 0.8
_WORD = re.compile(r"\w+")


def in_sources(sample: Sample) -> float:
    """The share of the answer's words (a run of Chinese characters is one) that the sources' text holds."""
    sources = " ".join(d.text for d in sample.documents if d.source != "question").casefold()
    known = set(_WORD.findall(sources))
    found = _WORD.findall(_CITATION.sub("", sample.answer).casefold())
    # a word as a whole word; a run of Chinese characters (no spaces between words) anywhere in the text
    return sum(w in known or (bool(_HAN.search(w)) and w in sources) for w in found) / len(found) if found else 0.0


def applies(sample: Sample) -> bool:
    """A question, an answer of at most MAX_WORDS words whose words the sources hold, and the model on this computer."""
    return (bool((sample.question or "").strip()) and 0 < words(sample.answer) <= MAX_WORDS and available()
            and in_sources(sample) >= IN_SOURCES)


@lru_cache(maxsize=1)
def version() -> str:
    digest = hashlib.sha256((FOLDER / "model.safetensors").read_bytes()).hexdigest()[:12]
    return f"p6-mdeberta-xnli-squad:{digest}"


@lru_cache(maxsize=1)
def _model():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    # Saved in float16 on the GPU; the CPU computes in float32.
    return AutoTokenizer.from_pretrained(FOLDER), AutoModelForSequenceClassification.from_pretrained(FOLDER).float().eval()


def passages(tokenizer, sources: str, hypothesis: str) -> list[str]:
    """The sources whole when they fit beside the hypothesis, else overlapping windows cut at token boundaries."""
    room = MAX_LENGTH - len(tokenizer(hypothesis, add_special_tokens=False)["input_ids"]) - 4
    offsets = tokenizer(sources, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    if room <= 0 or len(offsets) <= room:
        return [sources]
    size, step = max(16, room), max(8, int(max(16, room) * STRIDE_SHARE))
    out = []
    for first in range(0, len(offsets), step):
        last = min(len(offsets), first + size) - 1
        out.append(sources[offsets[first][0] : offsets[last][1]])
        if last == len(offsets) - 1:
            break
    return out


# A question of two parts ("When did it open and who designed it?") is read as the questions it asks, in English only.
_AUXILIARY = r"(?:is|are|was|were|do|does|did|has|have|had|can|could|will|would|should|may|might|must)\b"
_PREPOSITION = r"(?:in|on|at|for|by|to|from|of|with|during|under|about)\s+"
# After a preposition the question turns its verb round ("by whom was it", "in what year did it"); "for whom an article was
# written" is part of the question before it.
_ASKS = rf"(?:(?:who|whom|whose|what|which|when|where|why|how)\b|{_PREPOSITION}(?:whom\s+{_AUXILIARY}|(?:what|which)\s+(?:\w+\s+){{0,2}}{_AUXILIARY}|how\s+(?:many|much|long|often|far)\b))"
_WORD_ASKS = rf"(?:{_PREPOSITION})?(?:who|whom|whose|what|which|when|where|why|how)\b"
_TWO_WORDS = re.compile(rf"^({_WORD_ASKS})\s+and\s+({_WORD_ASKS}(?:\s+(?:many|much|long|old|far|often|tall|big|large|high))?)\s+({_AUXILIARY}.+)$", re.IGNORECASE)
_AND_ASKS = re.compile(rf"(?:\s*[,;])?\s+and\s+(?={_ASKS})", re.IGNORECASE)
_STARTS = re.compile(rf"^(?:{_ASKS}|{_AUXILIARY})", re.IGNORECASE)


def parts(question: str) -> list[str]:
    """The questions a question asks, each on its own; the question itself when it asks one."""
    found = []
    for piece in (x.strip() for x in question.split("?")):
        if not piece:
            continue
        two = _TWO_WORDS.match(piece)  # "When and where was she born": one ending for both
        found += [f"{two[1]} {two[3]}", f"{two[2]} {two[3]}"] if two else _AND_ASKS.split(piece)
    if len(found) < 2 or not all(_STARTS.match(x) and len(x.split()) > 1 for x in found):
        return [question]
    return [x[0].upper() + x[1:].rstrip(" ,;") + "?" for x in found]


def risk(sample: Sample, question: str | None = None) -> float:
    """P6's probability that the answer does not answer the question (or the one given: a part of it) by the sources
    (lowest over the windows)."""
    import torch

    tokenizer, model = _model()
    sources = "\n".join(d.text for d in sample.documents if d.source != "question").strip()
    hypothesis = f"{(question or sample.question).strip()}\n{_CITATION.sub('', sample.answer).strip()}"
    windows = passages(tokenizer, sources, hypothesis)
    enc = tokenizer(windows, [hypothesis] * len(windows), truncation="only_first", max_length=MAX_LENGTH, padding=True, return_tensors="pt")
    with torch.no_grad():
        probs = torch.softmax(model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"]).logits.float(), dim=-1)[:, 1]
    return float(probs.min())


def on_scale(p: float, line: float) -> float:
    """P6's probability placed on a model's scale: 0 to 0.5 onto 0 to the line, 0.5 to 1 onto the line to 1."""
    return p / LINE * line if p <= LINE else line + (p - LINE) / (1 - LINE) * (1 - line)


class Reading(NamedTuple):
    risk: float  # the answer's: the lowest over the question and its parts
    unanswered: list[str]  # the parts it leaves out, when it answers another


def read(sample: Sample) -> Reading:
    """An answer that is right for one part of a question is right and incomplete, not a hallucination. A part is named as
    left out only when the answer is not read as answering the whole question."""
    whole, asked = risk(sample), parts(sample.question)
    if len(asked) == 1:
        return Reading(whole, [])
    each = [risk(sample, part) for part in asked]
    answered = [p <= LINE for p in each]
    return Reading(min(whole, *each), [part for part, yes in zip(asked, answered) if not yes] if whole > LINE and any(answered) else [])


RULES = ("val_confirmed", "mis_confirmed", "calc_wrong", "pol_confirmed", "flip_confirmed", "shift_confirmed")
TRIGGER = "all"
RESPONSE = "floor"
FLOOR = 0.75


def found_wrong(row: dict, trigger: str) -> bool:
    """The engine's own rules found a detail of this sentence that the sources do not hold or contradict."""
    number, name = bool(row.get("sym_numbers_unmatched")), bool(row.get("sym_entities_unmatched"))
    rule = any(row.get(k) for k in RULES)
    return {"none": False, "number": number, "rule": number or rule, "name": number or name, "all": number or name or rule, "always": True}[trigger]


def _moved(score: float, line: float, to: float) -> float:
    """A score on one line's scale placed on another's."""
    return score / line * to if score <= line else to + (score - line) / (1 - line) * (1 - to)


def apply(prediction, p: float, thresholds: dict, rows: list[dict] | None = None, trigger: str = TRIGGER, response: str = RESPONSE):
    """The prediction with the answer's and every sentence's score set from P6's probability. A sentence in which the
    engine found a wrong detail (rows: its signals) keeps its own risk when that is higher, and the answer with it: P6
    reads whether the answer answers the question, not whether what it adds is true."""
    line, whole = thresholds["sentence"], thresholds["response"]
    placed, answer, sentences = on_scale(p, line), on_scale(p, whole), []
    for s, row in zip(prediction.sentences, rows or [{}] * len(prediction.sentences)):
        score = placed
        if row and found_wrong(row, trigger):
            score = max(placed, s.score, on_scale(FLOOR, line) if response == "floor" else 0.0)
            answer = max(answer, prediction.score, _moved(score, line, whole) if response in ("claim", "floor") else 0.0)
        sentences.append(s.model_copy(update={"score": score}))
    return prediction.model_copy(update={"score": answer, "sentences": sentences})
