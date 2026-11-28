"""The Persian check (D-230) on PsiloQA's Persian dev, through the engine's own path: each answer, its question and its
Wikipedia passage go to pipeline.analyze_persian exactly as a check from the app would (long passages read in windows).

Measures the answer AUROC (answer risk against whether GPT-4o marked wrong words in it), the share of answers with
and without wrong words flagged at the answer line, and the span F1 of the suspect words. The word line was chosen by
the Kaggle run on one half of the articles and measured on the other, both ways (0.2 on both halves); the answer line
was chosen here, on this same dev, on its 12 clean answers, so its rates are optimistic. PsiloQA's test split is
locked and not read. Writes eval/results/persian_dev.json. With --thresholds it first writes the lines into the
detector's folder (models/detector/persian/thresholds.json).
"""

import argparse
import hashlib
import json
import time
from pathlib import Path

from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "psiloqa" / "validation-00000-of-00001.parquet"
OUT = ROOT / "eval" / "results" / "persian_dev.json"
ANSWER_LINE, WORD_LINE = 0.8, 0.2  # see the module's docstring and D-230


def half(row: dict) -> int:
    """The Kaggle run's halves, by Wikipedia article (training/p2-persian/p2_data.py)."""
    return int(hashlib.sha256(f"p2-half-v1:{row['lang']}-{row['wiki_title']}".encode()).hexdigest(), 16) % 2


def labels_of(row: dict) -> list[tuple[int, int]]:
    labels = row["labels"] or []
    return [tuple(s) for s in (json.loads(labels) if isinstance(labels, str) else labels)]


def overlap(pred: list[tuple[int, int]], gold: list[tuple[int, int]]) -> tuple[int, int, int]:
    return (sum(max(0, min(b, d) - max(a, c)) for a, b in pred for c, d in gold), sum(b - a for a, b in pred), sum(b - a for a, b in gold))


def f1(parts: list[tuple[int, int, int]]) -> float:
    o, p, g = (sum(x[i] for x in parts) for i in range(3))
    precision, recall = (o / p if p else 0.0), (o / g if g else 0.0)
    return round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--thresholds", action="store_true", help="write the answer and word lines into the detector's folder first")
    args = parser.parse_args()

    from truth_guardian import persian

    if args.thresholds:
        (persian.FOLDER / "thresholds.json").write_text(json.dumps({
            "answer_threshold": ANSWER_LINE, "word_threshold": WORD_LINE,
            "chosen": "word line on PsiloQA Persian dev halves on Kaggle (0.2 on both); answer line on the same dev here "
                      "(the highest balanced accuracy, 12 clean answers): scripts/evaluate_persian.py, D-230",
        }, indent=2), encoding="utf-8")
        persian.thresholds.cache_clear()

    import pyarrow.parquet as pq

    from truth_guardian.pipeline import analyze_persian, make_sample
    from truth_guardian.report import LanguageReport

    rows = [r for r in pq.read_table(RAW).to_pylist() if r["lang"] == "fa" and (r["llm_answer"] or "").strip()]
    language = LanguageReport(check="persian", answer="fa", sources=["fa"])
    scores, wrong, spans, seconds = [], [], [], []
    for i, r in enumerate(rows):
        started = time.perf_counter()
        report = analyze_persian(make_sample(r["llm_answer"], [r["wiki_passage"]], r["question"], sample_id=f"psiloqa-{r['id']}"), language)
        seconds.append(time.perf_counter() - started)
        gold = labels_of(r)
        scores.append(report.risk)
        wrong.append(int(bool(gold)))
        spans.append((half(r), overlap([(w.start, w.end) for w in report.suspect_words], gold)))
        if (i + 1) % 20 == 0:
            print(f"{i + 1}/{len(rows)} answers, {sum(seconds) / len(seconds):.2f} s each", flush=True)

    flagged = [s >= ANSWER_LINE for s in scores]
    result = {
        "model": persian.version(),
        "data": "PsiloQA validation, Persian (CC BY 4.0; wrong words marked by GPT-4o); never trained on",
        "answers": len(rows), "with_wrong_words": sum(wrong),
        "answer_auroc": round(float(roc_auc_score(wrong, scores)), 4),
        "answer_line": ANSWER_LINE, "word_line": WORD_LINE,
        "flagged_with_wrong_words": round(sum(f for f, y in zip(flagged, wrong) if y) / sum(wrong), 4),
        "flagged_clean": round(sum(f for f, y in zip(flagged, wrong) if not y) / (len(wrong) - sum(wrong)), 4),
        "suspect_words_span_f1": f1([p for _, p in spans]),
        "suspect_words_span_f1_halves": [f1([p for h, p in spans if h == k]) for k in (0, 1)],
        "seconds_per_answer": round(sum(seconds) / len(seconds), 2),
        "kaggle": {"notebook": "notebook02d0a8ca10", "scriptVersionId": 374985432, "answer_auroc": 0.886, "span_f1": 0.6698,
                   "start_answer_auroc": 0.7884, "start_span_f1": 0.5649},
        "note": "the answer line was chosen on this dev (12 clean answers), so the flagged shares are optimistic",
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
