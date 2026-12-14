"""Shared pretrained models, loaded lazily on CPU from the Hugging Face cache.

Outputs are memoised per input (sentence or sentence pair), so re-checking an edited answer only computes what changed.
HHEM, the slowest model, runs from an exact ONNX export when scripts/export_onnx.py has made one (1.8x faster on the
laptop CPU); TG_NO_ONNX=1 forces PyTorch.
"""

import hashlib
import json
import os
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

import numpy as np

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
# ONNX Runtime starts its usage telemetry when imported unless this is set; nothing here should report anywhere
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
NLI_MODEL = "cross-encoder/nli-deberta-v3-base"
NLI_LARGE_MODEL = "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli"
NLI_LABELS = ("contradiction", "entailment", "neutral")
HHEM_MODEL = "vectara/hallucination_evaluation_model"
HHEM_REVISION = "de9a5e6ba9ba49531a022dba17e35ffeb2a6fad8"
LETTUCE_MODEL = "KRLabsOrg/lettucedect-base-modernbert-en-v1"
# The live models load from these exact Hub commits, so every setup and image gets the files the results were made with
REVISIONS = {
    EMBEDDING_MODEL: "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    NLI_MODEL: "6c749ce3425cd33b46d187e45b92bbf96ee12ec7",
    HHEM_MODEL: HHEM_REVISION,
}
CACHE_SIZE = 50_000
# P3 (D-229): the NLI model above fine-tuned on a Kaggle GPU into "is this sentence unsupported by its evidence?"
# (branch train/p3-flips, notebook6a7b606cfa), and again on new kinds of error (D-408); scored exactly as on Kaggle: the pair cut to 320 tokens from the evidence.
P3_MODEL = Path(__file__).resolve().parents[2] / "models" / "p3"
P3_MAX_LENGTH = 320
# P4 (D-231): a long-context exact-word detector, answerdotai/ModernBERT-base fine-tuned on a Kaggle GPU (branch
# train/p4-summaries, notebook11fcb1a9f7) to read the whole answer beside the whole sources, the question first, in up
# to 4,096 tokens (the sources cut first, as trained); every RAGTruth answer fits whole,
# and of longer sources signals.p4_reads() gives it the sentences closest to the answer's (D-393).
P4_MODEL = P3_MODEL.parent / "p4"
P4_MAX_LENGTH = 4096
HHEM_ONNX = Path(__file__).resolve().parents[2] / "models" / "onnx" / f"hhem-{HHEM_REVISION[:8]}.onnx"
HHEM_TOKENIZER = HHEM_ONNX.with_name(f"hhem-{HHEM_REVISION[:8]}-tokenizer")

_memo: dict[str, OrderedDict] = {}
# D-322: the heavy models may read side by side (pipeline.py), so the cache is looked up and filled under a lock; the
# models themselves compute outside it.
_memo_lock = threading.Lock()


def _remembered(name: str, keys: list, compute) -> list:
    """Each key's value from a bounded per-model cache, the missing ones computed in one batch (outside the lock)."""
    with _memo_lock:
        cache = _memo.setdefault(name, OrderedDict())
        known = {k: cache[k] for k in keys if k in cache}
    missing = list(dict.fromkeys(k for k in keys if k not in known))
    computed = dict(zip(missing, compute(missing))) if missing else {}
    with _memo_lock:
        cache.update(computed)
        while len(cache) > CACHE_SIZE:
            cache.popitem(last=False)
    return [known[k] if k in known else computed[k] for k in keys]


def _cached(name: str, keys: list, compute) -> np.ndarray:
    """Look inputs up in a bounded per-model cache and compute only the missing ones, in one batch."""
    if not keys:
        return compute(keys)
    return np.array(_remembered(name, keys, compute))


def cached_rows(name: str, keys: list, compute) -> list:
    """As _cached, for values of different lengths (a sentence's tokens, D-322): a list, not an array."""
    return _remembered(name, keys, compute) if keys else compute(keys)


def forget() -> None:
    """Drops every reading the models keep from earlier inputs (D-353): the scores of sentence pairs and P4's tokens;
    the loaded models stay. The web app calls it before each check, so a question asked again is read again."""
    with _memo_lock:
        _memo.clear()
    p4_tokens.cache_clear()


@lru_cache(maxsize=1)
def _embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL, device="cpu", revision=REVISIONS[EMBEDDING_MODEL])


@lru_cache(maxsize=2)
def _nli(name: str = NLI_MODEL):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(name, device="cpu", revision=REVISIONS.get(name))


@lru_cache(maxsize=1)
def _hhem():
    """HHEM runs its own model code from the Hub, pinned to a reviewed revision."""
    from transformers import AutoModelForSequenceClassification

    return AutoModelForSequenceClassification.from_pretrained(HHEM_MODEL, trust_remote_code=True, revision=HHEM_REVISION).eval()


@lru_cache(maxsize=1)
def _lettuce():
    from lettucedetect.models.inference import HallucinationDetector

    return HallucinationDetector(method="transformer", model_path=LETTUCE_MODEL, device="cpu")


def encode(texts: list[str]) -> np.ndarray:
    """Unit-length sentence embeddings, shape (len(texts), dim)."""
    return _cached("encode", list(texts), lambda batch: _embedder().encode(batch, batch_size=64, normalize_embeddings=True, convert_to_numpy=True))


def canonical_columns(id2label: dict[int, str]) -> list[int]:
    """Model output columns reordered to NLI_LABELS, so any NLI model can be swapped in."""
    index = {label.lower(): i for i, label in id2label.items()}
    return [index[label] for label in NLI_LABELS]


def nli_probabilities(pairs: list[tuple[str, str]], model_name: str = NLI_MODEL) -> np.ndarray:
    """(premise, hypothesis) pairs to probabilities with columns in NLI_LABELS order."""

    def compute(batch):
        model = _nli(model_name)
        probs = model.predict(batch, batch_size=16, apply_softmax=True, convert_to_numpy=True)
        return probs[:, canonical_columns(model.config.id2label)]

    return _cached(f"nli:{model_name}", [tuple(p) for p in pairs], compute)


@lru_cache(maxsize=1)
def _hhem_onnx():
    """(session, tokenizer, prompt) for the ONNX export, or None when absent, disabled or not matching its manifest."""
    manifest_path = HHEM_ONNX.with_suffix(".json")
    if os.environ.get("TG_NO_ONNX") or not HHEM_ONNX.exists() or not manifest_path.exists():
        return None
    try:
        import onnxruntime as ort
    except ImportError:
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("revision") != HHEM_REVISION or manifest.get("sha256") != hashlib.sha256(HHEM_ONNX.read_bytes()).hexdigest():
        return None
    from transformers import AutoTokenizer

    options = ort.SessionOptions()
    options.intra_op_num_threads = os.cpu_count() or 4
    session = ort.InferenceSession(str(HHEM_ONNX), options, providers=["CPUExecutionProvider"])
    tokenizer = AutoTokenizer.from_pretrained(HHEM_TOKENIZER if HHEM_TOKENIZER.exists() else manifest["foundation"])
    return session, tokenizer, manifest["prompt"]


def _hhem_scores(pairs: list[tuple[str, str]]) -> np.ndarray:
    """One pair at a time: padding a batch to its longest pair costs more than batching saves on a CPU."""
    onnx = _hhem_onnx()
    if onnx is None:
        import torch

        model = _hhem()
        with torch.no_grad():
            return np.array([model.predict([pair]).numpy()[0] for pair in pairs], dtype=float)
    session, tokenizer, prompt = onnx
    scores = []
    for premise, hypothesis in pairs:
        enc = tokenizer([prompt.format(text1=premise, text2=hypothesis)], return_tensors="np")
        feed = {"input_ids": enc["input_ids"].astype(np.int64), "attention_mask": enc["attention_mask"].astype(np.int64)}
        scores.append(session.run(None, feed)[0][0])
    return np.array(scores, dtype=float)


@lru_cache(maxsize=1)
def _p3():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    return AutoTokenizer.from_pretrained(P3_MODEL), AutoModelForSequenceClassification.from_pretrained(P3_MODEL).float().eval()


def p3_available() -> bool:
    return (P3_MODEL / "model.safetensors").exists()


def p3_scale() -> dict | None:
    """The map of P3's score to the scale TG_FUSION learned on, from its manifest (D-408); none for the weights before."""
    path = P3_MODEL / "p3_manifest.json"
    return json.loads(path.read_text(encoding="utf-8")).get("scale") if path.exists() else None


def on_scale(risks, scale: dict | None) -> np.ndarray:
    """Risks moved between a scale's points, "from" to "to", both log-odds in rising order: which of two sentences is the
    riskier stays. TG_FUSION learned how far to trust P3 from the scores of the one before; the one trained again orders
    the sentences better, but says the same thing with other numbers."""
    risks = np.asarray(risks, dtype=float)
    if not scale or not len(risks):
        return risks
    p = np.clip(risks, 1e-4, 1 - 1e-4)
    return 1 / (1 + np.exp(-np.interp(np.log(p / (1 - p)), scale["from"], scale["to"])))


def p3_risk(pairs: list[tuple[str, str]]) -> np.ndarray:
    """(evidence, sentence) pairs to P3's probability that the sentence is not supported, in [0, 1]."""

    def compute(batch):
        import torch

        tokenizer, model = _p3()
        out = []
        with torch.no_grad():
            for i in range(0, len(batch), 16):
                chunk = batch[i : i + 16]
                enc = tokenizer([p for p, _ in chunk], [h for _, h in chunk], truncation="only_first", max_length=P3_MAX_LENGTH,
                                padding=True, return_tensors="pt")
                out += torch.softmax(model(**enc).logits.float(), dim=-1)[:, 1].tolist()
        return on_scale(out, p3_scale())

    return _cached("p3", [tuple(p) for p in pairs], compute)


@lru_cache(maxsize=1)
def _p4():
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    # Saved in float16 on the GPU; the CPU computes in float32.
    return AutoTokenizer.from_pretrained(P4_MODEL), AutoModelForTokenClassification.from_pretrained(P4_MODEL).float().eval()


def p4_available() -> bool:
    return (P4_MODEL / "model.safetensors").exists()


def p4_sizes(texts: list[str]) -> list[int]:
    """How many of P4's tokens each text is."""
    return [len(ids) for ids in _p4()[0](texts, add_special_tokens=False, verbose=False)["input_ids"]]


@lru_cache(maxsize=256)
def p4_tokens(premise: str, answer: str) -> tuple[tuple[int, int, float], ...]:
    """P4's probability that each token of the answer is wrong, read beside the premise (the question, a line break,
    the sources one per line): (start, end, probability) with offsets in the answer."""
    import torch

    tokenizer, model = _p4()
    enc = tokenizer(premise, answer, truncation="only_first", max_length=P4_MAX_LENGTH, return_offsets_mapping=True, return_tensors="pt")
    parts, offsets = enc.sequence_ids(0), enc["offset_mapping"][0].tolist()
    with torch.no_grad():
        probs = torch.softmax(model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"]).logits.float(), dim=-1)[0, :, 1].tolist()
    return tuple((a, b, round(p, 5)) for part, (a, b), p in zip(parts, offsets, probs) if part == 1 and b > a)


def hhem_consistency(pairs: list[tuple[str, str]]) -> np.ndarray:
    """(premise, hypothesis) pairs to HHEM consistency scores in [0, 1] (1 = consistent)."""
    return _cached("hhem", [tuple(p) for p in pairs], _hhem_scores)


def lettuce_spans(context: list[str], question: str | None, answer: str) -> list[dict]:
    """Hallucinated character spans in the answer, each with start, end and confidence."""
    return _lettuce().predict(context=context, question=question, answer=answer, output_format="spans")
