"""The kind of error of a flagged claim (D-233, P7): conflict with the sources or baseless, evident or subtle.

The brain decided a flagged claim's type by rules and, where none fired, by the NLI model's contradiction score, and on
RAGTruth dev it never called a flagged sentence contradicted: on the sentences the fusion model flags, its
contradiction-vs-other accuracy was 0.791, exactly the majority. P7 is P4's ModernBERT (answerdotai/ModernBERT-base,
trained on Kaggle for P4) trained again on a Kaggle GPU (branch train/p7-error-types, notebookf62280e3e6) on RAGTruth
train's four labels, Evident Conflict, Subtle Conflict, Evident Baseless Info and Subtle Baseless Info, as a sequence
classifier: it reads the question and the sources (a line break, then every source one per line, as P4 reads them)
beside the answer with the claim marked by ⟦ ⟧, up to MAX_LENGTH tokens. On RAGTruth dev (never trained on): conflict
vs baseless on sentences accuracy 0.891 (majority 0.663), macro F1 0.881, AUROC 0.948; evident vs subtle macro F1
0.709; the four labels 0.537.

It is read only for the sentences the English engine flags (it says what kind of error, not whether there is one).
The rules that prove a conflict (a reversed statement, swapped roles, a value moved to another subject, a wrong
calculation) and those that find a claim saying more than the sources keep their type; P7 decides between conflict and
baseless where they leave it open, including a number or name that does not appear in the sources. Like P4, it learned on
long sources and reads short ones poorly (over a 13-word source it called a changed year baseless at 0.93), so it is
read only when the question and the sources hold at least MIN_WORDS words (every RAGTruth dev answer does); shorter
ones keep the rules' type until P7 is trained on short sources too. Without models/p7 nothing changes.
"""

import hashlib
from functools import lru_cache
from pathlib import Path

from truth_guardian.schema import Sample

FOLDER = Path(__file__).resolve().parents[2] / "models" / "p7"
MAX_LENGTH = 4096  # as trained
OPEN, CLOSE = "⟦", "⟧"
LABELS = ("evident conflict", "subtle conflict", "evident baseless information", "subtle baseless information")
CONFLICT_LINE = 0.5  # the probability of the two conflict labels together, as measured on Kaggle
MIN_WORDS = 100  # as P4 (signals.P4_MIN_WORDS): the sources it learned on were longer


def available(folder: Path = FOLDER) -> bool:
    return (folder / "model.safetensors").exists()


@lru_cache(maxsize=1)
def version() -> str:
    digest = hashlib.sha256((FOLDER / "model.safetensors").read_bytes()).hexdigest()[:12]
    return f"p7-modernbert-error-type:{digest}"


@lru_cache(maxsize=1)
def _model():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    # Saved in float16 on the GPU; the CPU computes in float32.
    return AutoTokenizer.from_pretrained(FOLDER), AutoModelForSequenceClassification.from_pretrained(FOLDER).float().eval()


def premise(sample: Sample) -> str:
    """As P7 was trained (training/p7-error-types/p7_data.py): the question, a line break, every source one per line."""
    question = (sample.question or "").strip()
    documents = "\n".join(d.text for d in sample.documents if d.source != "question")
    return f"{question}\n{documents}" if question else documents


def suits(sample: Sample) -> bool:
    """Whether the question and the sources are long enough for P7, as it was trained and measured."""
    return len(premise(sample).split()) >= MIN_WORDS


def marked(answer: str, start: int, end: int) -> str:
    return answer[:start] + OPEN + answer[start:end] + CLOSE + answer[end:]


@lru_cache(maxsize=256)
def _probabilities(premise_text: str, answer: str) -> tuple[float, ...]:
    import torch

    tokenizer, model = _model()
    encoded = tokenizer(premise_text, answer, truncation="only_first", max_length=MAX_LENGTH, return_tensors="pt")
    with torch.no_grad():
        return tuple(round(float(p), 5) for p in torch.softmax(model(**encoded).logits[0].float(), dim=-1))


def kinds(sample: Sample, spans: list[tuple[int, int]]) -> list[list[float]]:
    """The four labels' probabilities for each (start, end) of the answer, in LABELS order."""
    text = premise(sample)
    return [list(_probabilities(text, marked(sample.answer, a, b))) for a, b in spans]


def conflict(probabilities: list[float]) -> bool:
    return probabilities[0] + probabilities[1] >= CONFLICT_LINE


def evident(probabilities: list[float]) -> bool:
    return probabilities[0] + probabilities[2] >= 0.5


def label(probabilities: list[float]) -> str:
    """Conflict or baseless first (as measured), then evident or subtle within it."""
    return LABELS[(0 if conflict(probabilities) else 2) + (0 if evident(probabilities) else 1)]
