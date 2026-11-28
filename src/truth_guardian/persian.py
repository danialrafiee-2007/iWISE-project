"""The Persian check (D-230, P2): answers in Persian over Persian sources, read by the exact-word detector trained for it.

The detector is P1's multilingual mDeBERTa token detector (trained on English RAGTruth) trained two more epochs on
PsiloQA (14 languages, the Persian rows three times) on a Kaggle GPU: branch train/p2-persian, notebook02d0a8ca10. It
lives in models/detector/persian with thresholds.json beside it (git-ignored, like the English detector). Each answer
sentence is read with the question and the sources as its premise, the way it was trained (the question, a line break,
the passage), and every token gets the probability that it is wrong. A sentence's risk is its highest token
probability and the answer's the highest of its sentences. Sources longer than the model reads at once are read in
overlapping windows, each after the question, and a token keeps its lowest probability over them: a word is wrong
only when no part of the sources supports it.

Measured on PsiloQA's Persian dev (164 answers, never trained on), numbers in eval/results/persian_dev.json: answer
AUROC 0.886 (0.788 before this training) and span F1 0.670. PsiloQA's wrong words were marked by GPT-4o, not people,
and 152 of the 164 answers have some, so the answer line rests on few clean answers. Left out, because they read
English only or were calibrated on it: the English rules, HHEM, atomic claims, the citation, omission, conflict and
blame checks, the RAGTruth guarantee and triage.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import torch

from truth_guardian.schema import Sample
from truth_guardian.text import Sentence

FOLDER = Path(__file__).resolve().parents[2] / "models" / "detector" / "persian"
MAX_LENGTH = 384  # as trained
STRIDE_SHARE = 0.5  # windows over long sources overlap by half
BATCH = 16


def available(folder: Path = FOLDER) -> bool:
    """Whether this computer has the Persian detector and its thresholds, without loading it."""
    return (folder / "model.safetensors").exists() and (folder / "thresholds.json").exists()


@lru_cache(maxsize=1)
def thresholds() -> dict:
    """"answer": the answer and sentence line; "word": the exact-word line (span F1 on dev, the same on both halves)."""
    found = json.loads((FOLDER / "thresholds.json").read_text(encoding="utf-8"))
    return {"answer": float(found["answer_threshold"]), "word": float(found["word_threshold"])}


@lru_cache(maxsize=1)
def version() -> str:
    """The detector's name and the first bytes of its weights' hash, so a report says which model read it."""
    digest = hashlib.sha256((FOLDER / "model.safetensors").read_bytes()).hexdigest()[:12]
    return f"p2-mdeberta-psiloqa-fa:{digest}"


@lru_cache(maxsize=1)
def _model():
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(FOLDER)
    # Saved in float16 on the GPU; the CPU computes in float32.
    return tokenizer, AutoModelForTokenClassification.from_pretrained(FOLDER).float().eval()


def premise_text(sample: Sample) -> tuple[str, str]:
    """The question (or nothing) and the sources' text, one source per line."""
    sources = "\n".join(d.text for d in sample.documents if d.source != "question")
    return (sample.question or "").strip(), sources.strip()


def windows(tokenizer, question: str, sources: str, sentence: str) -> list[str]:
    """The premises one sentence is read with: the question and the sources whole when they fit beside the sentence,
    else the question with each overlapping window of the sources (cut at token boundaries)."""
    whole = f"{question}\n{sources}" if question else sources
    room = MAX_LENGTH - len(tokenizer(sentence, add_special_tokens=False)["input_ids"]) - 4
    if room <= 0 or len(tokenizer(whole, add_special_tokens=False)["input_ids"]) <= room:
        return [whole]
    room -= len(tokenizer(question, add_special_tokens=False)["input_ids"]) + 1 if question else 0
    offsets = tokenizer(sources, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    size, step = max(16, room), max(8, int(max(16, room) * STRIDE_SHARE))
    out = []
    for first in range(0, len(offsets), step):
        last = min(len(offsets), first + size) - 1
        part = sources[offsets[first][0] : offsets[last][1]]
        out.append(f"{question}\n{part}" if question else part)
        if last == len(offsets) - 1:
            break
    return out


def tokens(sample: Sample, sentences: list[Sentence]) -> list[list[tuple[int, int, float]]]:
    """Per sentence: (start, end, probability) of each of its tokens, absolute in the answer; over several windows a
    token keeps its lowest probability."""
    tokenizer, model = _model()
    question, sources = premise_text(sample)
    pairs, owner = [], []
    for i, s in enumerate(sentences):
        for premise in windows(tokenizer, question, sources, s.text):
            pairs.append((premise, s.text))
            owner.append(i)
    read: list[list[tuple[int, int, float]]] = []
    for k in range(0, len(pairs), BATCH):
        chunk = pairs[k : k + BATCH]
        enc = tokenizer([p for p, _ in chunk], [t for _, t in chunk], truncation="longest_first", max_length=MAX_LENGTH,
                        padding=True, return_offsets_mapping=True, return_tensors="pt")
        offsets = enc.pop("offset_mapping")
        with torch.no_grad():
            probs = torch.softmax(model(**enc).logits, dim=-1)[:, :, 1]
        for j in range(len(chunk)):
            read.append([(a, b, float(p)) for part, (a, b), p in zip(enc.sequence_ids(j), offsets[j].tolist(), probs[j].tolist()) if part == 1 and b > a])
    out: list[list[tuple[int, int, float]]] = [[] for _ in sentences]
    for i, found in zip(owner, read):
        s = sentences[i]
        found = [(s.start + a, s.start + b, p) for a, b, p in found]
        if not out[i]:
            out[i] = found
        elif len(found) == len(out[i]):
            out[i] = [(a, b, min(p, q)) for (a, b, p), (_, _, q) in zip(out[i], found)]
    return out


def rows(sample: Sample, sentences: list[Sentence]) -> list[dict]:
    """One row per sentence, shaped like the English detector's (det_max, det_tokens rounded), plus its word line."""
    word = thresholds()["word"]
    return [
        {"det_max": max((p for *_, p in t), default=0.0), "det_tokens": [[a, b, round(p, 4)] for a, b, p in t], "det_threshold": word}
        for t in tokens(sample, sentences)
    ]
