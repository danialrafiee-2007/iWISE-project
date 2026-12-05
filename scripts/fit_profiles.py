"""Fit the domain profiles the app ships: HaluEval QA, dialogue and summary, 50 labelled answers each.

The 50 answers are drawn at random from each domain's external dev set (never the locked test); the profile
(recalibration, re-weighting and conformal thresholds, adapt.py) is saved to models/profiles/, and checked on the
domain's other 450 answers against the model with its RAGTruth calibration. Output: eval/results/profiles.json

Each answer's risk is the one the app's engine gives it before a profile (D-279): sources too short for TG4 go to the
newest TG_FUSION without TG4 (web/engine.py, D-231), and an answer of a few words with a question takes TG6's risk
(pipeline.analyze, D-232); the overrides apply where their signals are cached. So a profile recalibrates the very risk
it meets in the app.
"""

import json
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

from truth_guardian import adapt, fusion, shortanswer
from truth_guardian.evaluation import expected_calibration_error
from truth_guardian.features import load_rows
from truth_guardian.overrides import cached_predictions
from truth_guardian.signals import p4_suits

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ROOT / "data" / "features"
DOMAINS = {"qa": "HaluEval QA", "dialogue": "HaluEval dialogue", "summary": "HaluEval summary"}


def main() -> None:
    model, manifest = fusion.load(ROOT / "models" / "fusion")
    short_version = fusion.usable_version(ROOT / "models" / "fusion", avoid=("p4",)) if "p4" in manifest["signals"] else None
    short_model = fusion.load(ROOT / "models" / "fusion", short_version)[0] if short_version else None
    folder = ROOT / "models" / "profiles"
    folder.mkdir(parents=True, exist_ok=True)
    report = {"model_version": manifest["version"], "labelled": adapt.SHIPPED_LABELLED, "profiles": {}}
    for domain, title in DOMAINS.items():
        path = ROOT / "data/processed" / f"xdev_halueval_{domain}.jsonl"
        samples, predictions = cached_predictions(model, path, FEATURES)
        short_predictions = cached_predictions(short_model, path, FEATURES)[1] if short_model else {}

        def app_prediction(s):
            routed, prediction = (short_model, short_predictions[s.id]) if short_model and not p4_suits(s) else (model, predictions[s.id])
            if shortanswer.applies(s):
                prediction = shortanswer.apply(prediction, shortanswer.risk(s), routed.thresholds)
            return routed, prediction

        routed = {s.id: app_prediction(s) for s in samples}
        predictions = {k: v[1] for k, v in routed.items()}
        thresholds = np.array([routed[s.id][0].thresholds["response"] for s in samples])
        rows = load_rows(["lexical", "dense", "hhem"], path, FEATURES)
        risks = np.array([predictions[s.id].score for s in samples])
        features = np.array([
            adapt.domain_features(predictions[s.id].score, [{**a, **b, **c} for a, b, c in zip(rows["lexical"][s.id], rows["dense"][s.id], rows["hhem"][s.id])])
            for s in samples
        ])
        labels = np.array([s.labels.response == "hallucinated" for s in samples], dtype=int)
        chosen = np.array(adapt.labelled_choice(len(samples), domain))
        rest = np.setdiff1d(np.arange(len(samples)), chosen)
        profile = adapt.fit(title, risks[chosen], labels[chosen], manifest["version"], features=features[chosen])
        name = f"halueval-{domain}"
        profile.save(folder / f"{name}.json")
        domain_risk = np.array([profile.domain_risk(r, f.tolist()) for r, f in zip(risks[rest], features[rest])])
        base_verdict = risks[rest] >= thresholds[rest]
        report["profiles"][name] = {
            "title": title,
            "routed": {"short_sources": int(sum(1 for s in samples if short_model and not p4_suits(s))),
                       "short_answer": int(sum(1 for s in samples if shortanswer.applies(s)))}, "labelled": {"hallucinated": profile.hallucinated, "grounded": profile.grounded},
            "held_out_answers": len(rest),
            "auroc": {"model": float(roc_auc_score(labels[rest], risks[rest])), "profile": float(roc_auc_score(labels[rest], domain_risk))},
            "ece": {"model": expected_calibration_error(labels[rest], risks[rest]), "profile": expected_calibration_error(labels[rest], domain_risk)},
            "verdict_accuracy": {"model": float(np.mean(base_verdict == labels[rest])), "profile": float(np.mean((domain_risk >= profile.decision) == labels[rest]))},
            "weights": dict(zip(profile.ranking.features, profile.ranking.coef)) if profile.ranking else None,
        }
        r = report["profiles"][name]
        print(f"{name}: AUROC {r['auroc']['model']:.3f} -> {r['auroc']['profile']:.3f}, ECE {r['ece']['model']:.3f} -> {r['ece']['profile']:.3f}, verdict accuracy {r['verdict_accuracy']['model']:.3f} -> {r['verdict_accuracy']['profile']:.3f}")
    out = ROOT / "eval" / "results" / "profiles.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8", newline="\n")
    print(f"saved {out.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
