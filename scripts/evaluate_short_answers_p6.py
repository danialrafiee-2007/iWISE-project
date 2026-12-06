"""The short-answer check (D-232, P6) on the app's own short-answer cases (D-172), through the app's code.

The same XQuAD cases as scripts/evaluate_short_answers.py (the half of the articles used for choosing lines, 60
questions per language, the same seeds), in English as well: each question's gold answer (right) and another
question's gold answer from the same paragraph (wrong), written as the RAG writes them ("308 [1]"). For each, P6's
probability (shortanswer.risk, CPU) and the risk the report then carries (shortanswer.on_scale, on the English or the
multilingual fusion model's scale); counted as in D-172: right answers not shown as grounded (risk at or above the
response line less the uncertain band) and wrong ones shown as grounded, and the AUROC. Also the largest difference
from the Kaggle run's own scores on these cases (fp16 on a GPU there, fp32 here).
Output: eval/results/short_answers_p6_dev.json
"""

import json
from pathlib import Path

from sklearn.metrics import roc_auc_score

from evaluate_short_answers import cases
from truth_guardian import fusion, shortanswer
from truth_guardian.pipeline import make_sample
from truth_guardian.report import UNCERTAIN_BAND

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ("en", "es", "ar", "ru", "zh")
D172 = {"en": 0.495, "es": 0.5331, "ar": 0.4789, "ru": 0.5408, "zh": 0.5175}
KAGGLE = ROOT.parent / "training" / "p6-short-answers" / "out" / "kaggle_p6_output" / "scores_e2.jsonl"  # beside the project (D-333)


def main() -> None:
    english = fusion.load(ROOT / "models" / "fusion", fusion.usable_version(ROOT / "models" / "fusion"))[0]
    multilingual = fusion.load(ROOT / "models" / "fusion-multilingual")[0]
    kaggle = {}
    if KAGGLE.exists():
        for line in KAGGLE.open(encoding="utf-8"):
            r = json.loads(line)
            if r["set"].startswith("xquad/sample60/"):
                kaggle.setdefault(r["set"].split("/")[-1], []).append(r["score"])
    report = {"model": shortanswer.version(), "max_words": shortanswer.MAX_WORDS, "per_language": 60, "languages": {}}
    for code in LANGUAGES:
        model = english if code == "en" else multilingual
        shown = model.thresholds["response"] - UNCERTAIN_BAND
        chosen = cases(ROOT / "data" / "raw", code, 60)
        probs, covered = {"right": [], "wrong": []}, {"right": [], "wrong": []}
        for c in chosen:
            for kind in ("right", "wrong"):
                sample = make_sample(f"{c[kind]} [1]", [c["source"]], c["question"])
                probs[kind].append(shortanswer.risk(sample))
                covered[kind].append(shortanswer.applies(sample))
        right = [shortanswer.on_scale(p, model.thresholds["response"]) for p in probs["right"]]
        wrong = [shortanswer.on_scale(p, model.thresholds["response"]) for p in probs["wrong"]]
        here = [x for pair in zip(probs["right"], probs["wrong"]) for x in pair]
        row = {
            "answers": len(chosen),
            "auroc": round(roc_auc_score([0] * len(right) + [1] * len(wrong), right + wrong), 4),
            "auroc_before_d172": D172[code],
            "right_not_shown_as_grounded": round(sum(r >= shown for r in right) / len(right), 4),
            "wrong_shown_as_grounded": round(sum(w < shown for w in wrong) / len(wrong), 4),
            "answers_p6_decides": round(sum(covered["right"] + covered["wrong"]) / (2 * len(chosen)), 4),
            "word_counts": sorted(shortanswer.words(c[k]) for c in chosen for k in ("right", "wrong")),
            "max_difference_from_kaggle": round(max(abs(a - b) for a, b in zip(here, kaggle[code])), 4) if code in kaggle else None,
        }
        report["languages"][code] = row
        print(code, json.dumps(row), flush=True)
    out = ROOT / "eval" / "results" / "short_answers_p6_dev.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"saved {out.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
