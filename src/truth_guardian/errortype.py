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

It read everything up to MAX_LENGTH tokens again for every claim, so a check beside a file of four pages waited two minutes
for it. Now it reads at most READS tokens for a claim (D-392): the question and the sources whole when they fit, as before,
else the source sentences closest to the claim (nearest()). READS was chosen on RAGTruth train among 512, 1,024 and 1,536
and measured on dev: of 120 wrong sentences whose sources stood inside a file of about 4,000 tokens the kind was told right for 0.700
whole and 0.767 with the closest sentences, of about 8,000 tokens 0.733 and 0.750; of the 41 in dev whose own sources pass
READS, 32 and 32 (scripts/evaluate_error_types_long.py).

Where P7 is not asked, a claim whose number or name is in no source was always called a conflict, also when no source
speaks of it at all. differs() tells the two apart (D-387): it is a conflict when a source sentence the models read says the
same thing with another value, and baseless otherwise. It reads the part of the sentence that holds the value ("opened in
1975" of "It opened in 1975 and is 650 metres long"). Its lines were chosen on RAGTruth train (250 pairs of a grounded
claim with its value edited, beside a source under 100 words, and the claim as it was beside that source without the
sentences that hold its value) and measured on dev (150 pairs): right 0.833 (0.500 before), a changed value called a conflict
0.773 and an absent one 0.107 (both 1.000 before). It names the kind of error only: the risk and the verdict stay.
"""

import hashlib
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from truth_guardian.schema import Sample
from truth_guardian.text import content_words, split_sentences

FOLDER = Path(__file__).resolve().parents[2] / "models" / "p7"
MAX_LENGTH = 4096  # as trained
READS = 1024  # the tokens of the question and the sources it reads for a claim; longer ones give their sentences closest to it
OPEN, CLOSE = "⟦", "⟧"
LABELS = ("evident conflict", "subtle conflict", "evident baseless information", "subtle baseless information")
CONFLICT_LINE = 0.5  # the probability of the two conflict labels together, as measured on Kaggle
MIN_WORDS = 100  # as P4 (signals.P4_MIN_WORDS): the sources it learned on were longer


SAME_WORDS = 0.7  # the share of that part's other words a source sentence needs to be about the same thing
SOME_WORDS = 0.3  # enough when NLI also reads that sentence and the claim as a contradiction
CONTRADICTION = 0.5
_A_NUMBER = re.compile(
    r"\d[\d,.]*|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred|thousand|million|billion)\b", re.IGNORECASE
)
_PARTS = re.compile(r"(?:,|;|:)\s+(?:and\s+|but\s+)?|\s+(?:and|but|while|which|who|where|after|before)\s+")
_A_NAME = re.compile(r"(?<![.!?\"] )(?<!^)\b[A-Z][\w'’-]+")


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


def nearest(sample: Sample, claims: list[str], limit: int, encode=None) -> list[str]:
    """What P7 reads for each claim: the question and the sources whole when they hold at most `limit` tokens, else the
    source sentences closest to the claim (the hybrid search of the other models) that fit in it, in the sources' order."""
    from truth_guardian import models
    from truth_guardian.evidence import _evidence
    from truth_guardian.retrieval import ranked
    from truth_guardian.signals import _bm25

    whole = premise(sample)
    tokenizer = _model()[0]
    if len(tokenizer(whole)["input_ids"]) <= limit:
        return [whole] * len(claims)
    encode = encode or models.encode
    texts = tuple(d.text for d in sample.documents if d.source != "question")
    places = [(k, s.start, s.end) for k, text in enumerate(texts) for s in split_sentences(text)]
    if not places:
        return [whole] * len(claims)
    evidence = _evidence(encode, texts)
    bm25 = _bm25(tuple(evidence.sentences))
    sizes = [len(ids) for ids in tokenizer(evidence.sentences, add_special_tokens=False)["input_ids"]]
    question = (sample.question or "").strip()
    room = limit - len(tokenizer(question)["input_ids"])
    read = []
    for claim, embedding in zip(claims, encode(claims)):
        left, kept = room, []
        for i in ranked(claim, embedding, evidence, bm25, len(places)):
            if sizes[i] < left:
                kept.append(i)
                left -= sizes[i] + 1
        # What stood between two kept neighbours stays as it was; a line break stands where sentences were left out.
        text = ""
        for at, i in enumerate(kept := sorted(kept)):
            k, start, end = places[i]
            joined = at and kept[at - 1] == i - 1 and places[i - 1][0] == k
            text += (texts[k][places[i - 1][2]:start] if joined else "\n" if at else "") + texts[k][start:end]
        read.append((f"{question}\n{text}" if question else text) if kept else whole)
    return read


def kinds(sample: Sample, spans: list[tuple[int, int]], limit: int = READS, encode=None) -> list[list[float]]:
    """The four labels' probabilities for each (start, end) of the answer, in LABELS order."""
    texts = nearest(sample, [sample.answer[a:b] for a, b in spans], limit, encode)
    return [list(_probabilities(text, marked(sample.answer, a, b))) for text, (a, b) in zip(texts, spans)]


def conflict(probabilities: list[float]) -> bool:
    return probabilities[0] + probabilities[1] >= CONFLICT_LINE


def evident(probabilities: list[float]) -> bool:
    return probabilities[0] + probabilities[2] >= 0.5


def label(probabilities: list[float]) -> str:
    """Conflict or baseless first (as measured), then evident or subtle within it."""
    return LABELS[(0 if conflict(probabilities) else 2) + (0 if evident(probabilities) else 1)]


def _part(claim: str, wrong: str) -> str:
    """The part of the claim that holds the wrong value: the whole claim when that part says nothing beside the value."""
    at = claim.find(wrong)
    if at < 0:
        return claim
    start, end = 0, len(claim)
    for m in _PARTS.finditer(claim):
        if m.end() <= at:
            start = m.end()
        elif m.start() >= at + len(wrong):
            end = m.start()
            break
    part = claim[start:end]
    return part if content_words(part.replace(wrong, " ")) else claim


def differs(claim: str, wrong: list[str], read: list[str], classify) -> str:
    """The source sentence that says what the claim says with another number or name in the place of `wrong` (the claim's words
    that are in no source), or "" when none of the sentences read does. classify: NLI's probabilities for (source, claim) pairs."""
    from truth_guardian.models import NLI_LABELS

    if not wrong:
        return ""
    part = _part(claim, wrong[0])
    inside = [w for w in wrong if w in part]
    rest = part
    for word in inside:
        rest = rest.replace(word, " ")
    said, held = content_words(rest), part.casefold()
    kind = _A_NUMBER if any(_A_NUMBER.search(w) for w in inside) else _A_NAME
    about = []
    for sentence in read:
        share = len(said & content_words(sentence)) / len(said) if said else 0.0
        if share >= SOME_WORDS and any(m.group().casefold().strip(".,") not in held for m in kind.finditer(sentence)):
            about.append((share, sentence))
    about.sort(key=lambda x: -x[0])
    if about and about[0][0] >= SAME_WORDS:
        return about[0][1]
    if about:
        contradiction = np.asarray(classify([(sentence, part) for _, sentence in about]))[:, NLI_LABELS.index("contradiction")]
        if contradiction.max() >= CONTRADICTION:
            return about[int(contradiction.argmax())][1]
    return ""
