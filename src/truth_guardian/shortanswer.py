"""The short-answer check (D-232, P6): an answer of a few words, read after its question against the sources.

Both of the brain's checks read a sentence against its evidence and never ask whether it answers the question, so an
answer of a few words that the sources hold but that answers another question ("308", the year of another event)
passes them: on the app's own XQuAD cases (D-172) the multilingual check reached AUROC 0.48 to 0.54 and the English
engine 0.495. P6 is the app's multilingual NLI model (MoritzLaurer/mDeBERTa-v3-base-mnli-xnli) trained on a Kaggle GPU
on SQuAD v1.1 train (branch train/p6-short-answers, notebook1a626c823d) into "does this answer, by this passage, answer
this question?": premise = the passage, hypothesis = the question, a line break, the answer. On the same XQuAD cases it
reaches AUROC 0.977 (English) and 0.973 to 0.996 in Spanish, Arabic, Russian and Chinese (never trained on); on
HaluEval QA, another kind of wrong answer, 0.915 (the English engine 0.913).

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


def risk(sample: Sample) -> float:
    """P6's probability that the answer does not answer the question by the sources (lowest over the windows)."""
    import torch

    tokenizer, model = _model()
    sources = "\n".join(d.text for d in sample.documents if d.source != "question").strip()
    hypothesis = f"{sample.question.strip()}\n{_CITATION.sub('', sample.answer).strip()}"
    windows = passages(tokenizer, sources, hypothesis)
    enc = tokenizer(windows, [hypothesis] * len(windows), truncation="only_first", max_length=MAX_LENGTH, padding=True, return_tensors="pt")
    with torch.no_grad():
        probs = torch.softmax(model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"]).logits.float(), dim=-1)[:, 1]
    return float(probs.min())


def on_scale(p: float, line: float) -> float:
    """P6's probability placed on a model's scale: 0 to 0.5 onto 0 to the line, 0.5 to 1 onto the line to 1."""
    return p / LINE * line if p <= LINE else line + (p - LINE) / (1 - LINE) * (1 - line)


def apply(prediction, p: float, thresholds: dict):
    """The prediction with the answer's and every sentence's score set from P6's probability."""
    sentences = [s.model_copy(update={"score": on_scale(p, thresholds["sentence"])}) for s in prediction.sentences]
    return prediction.model_copy(update={"score": on_scale(p, thresholds["response"]), "sentences": sentences})
