"""Today's TG_FUSION (models/fusion/LATEST) on RAGTruth dev and HaluEval dev, from saved signals (D-304): no model is
run and no locked set is read. RAGTruth dev's four base signals come from the local rebuild of the fusion model
(training/p3-flips/out/fusion_rebuild), TG3 V2's and TG4's dev scores from their Kaggle runs (kaggle_p3_v2_output,
kaggle_p4_output), as the fusion run read them; HaluEval dev's signals from data/features (D-279). The fusion model's own
risk, before the app's routing and rules, the same for both sets. Writes eval/predictions/today__<set>.jsonl, which
scripts/evaluate_calibration.py --today bins.

usage: uv run python scripts/today_dev_predictions.py
"""

import json
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

from truth_guardian import fusion
from truth_guardian.features import load_rows
from truth_guardian.schema import read_jsonl
from truth_guardian.text import split_sentences

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ROOT.parent / "training"  # the training branches' worktrees beside the project (train/p3-flips, train/p4-summaries)
BASE = ["lexical", "symbolic", "dense", "hhem"]
EXTRA = {"p3": (TRAIN / "p3-flips/out/kaggle_p3_v2_output/eval_scores.jsonl", "p3_risk"),
         "p4": (TRAIN / "p4-summaries/out/kaggle_p4_output/eval_scores.jsonl", "p4_risk")}


def save(model, name: str, samples: list, rows: dict) -> None:
    assert all(s.id in rows[n] for n in model.signals for s in samples), f"{name}: a signal is missing"
    predictions = {p.id: p for p in model.predictions(samples, fusion.build_table(samples, rows, model.signals, model.structure))}
    out = ROOT / "eval" / "predictions" / f"today__{name}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for s in samples:
            f.write(predictions[s.id].model_dump_json() + "\n")
    y = np.array([s.labels.response == "hallucinated" for s in samples], dtype=int)
    print(f"{name}: {len(samples)} answers, AUROC {roc_auc_score(y, [predictions[s.id].score for s in samples]):.4f} -> {out.relative_to(ROOT).as_posix()}")


def main() -> None:
    model, manifest = fusion.load(ROOT / "models" / "fusion")
    print("model", manifest["version"], model.signals)
    dataset = ROOT / "data/processed/ragtruth_dev.jsonl"
    samples = list(read_jsonl(dataset))
    rows = load_rows(BASE, dataset, TRAIN / "p3-flips/out/fusion_rebuild/features")
    sentences = {s.id: split_sentences(s.answer) for s in samples}
    for name, (path, column) in EXTRA.items():
        scores = {r["id"]: r["score"] for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r.get("set") == "ragtruth_dev"}
        missing = 0
        rows[name] = {}
        for s in samples:
            out = []
            for i, x in enumerate(sentences[s.id]):
                v = scores.get(f"{s.id}:{i}")
                if v is None:  # as the fusion run did
                    missing += 1
                    v = 0.5
                out.append({"start": x.start, "end": x.end, column: float(v)})
            rows[name][s.id] = out
        print(f"{name}: dev scores missing (set to 0.5 as in the fusion run): {missing}")
    save(model, "ragtruth_dev", samples, rows)
    for task in ("qa", "dialogue", "summary"):
        dataset = ROOT / f"data/processed/xdev_halueval_{task}.jsonl"
        samples = list(read_jsonl(dataset))
        save(model, f"xdev_halueval_{task}", samples, load_rows(model.signals, dataset, ROOT / "data/features"))


if __name__ == "__main__":
    main()
