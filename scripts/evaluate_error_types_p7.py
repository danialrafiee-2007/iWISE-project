"""The kind of error through the app (D-233): on RAGTruth dev, the sentences the English engine flags that hold a wrong
span, the gold type (a conflict wins, as labels.sentence_types does) against the type the report gives, without P7 (the
rules alone, as before) and with P7 (errortype.py).

Mirrors pipeline.analyze: the latest usable fusion model, its overrides (polarity, shifts, flips, values, calc) from
the cached signal rows, the model's own sentence line. Writes eval/results/error_types_p7_dev.json.
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

from truth_guardian import errortype, fusion
from truth_guardian.explain import explain_sentence
from truth_guardian.features import load_rows, usable
from truth_guardian.labels import sentence_types
from truth_guardian.pipeline import apply_calc, apply_flips, apply_polarity, apply_shifts, apply_values
from truth_guardian.schema import HallucinationType, read_jsonl

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ROOT / "data" / "features"
DEV = ROOT / "data" / "processed" / "ragtruth_dev.jsonl"
OUT = ROOT / "eval" / "results" / "error_types_p7_dev.json"
OVERRIDES = [("polarity", apply_polarity), ("shifts", apply_shifts), ("flips", apply_flips), ("values", apply_values), ("calc", apply_calc)]


def scores(confusion: Counter) -> dict:
    total = sum(confusion.values())
    gold_conflict = sum(n for (g, _), n in confusion.items() if g == "contradicted")
    right = sum(n for (g, p), n in confusion.items() if (g == "contradicted") == (p == "contradicted"))
    tp = sum(n for (g, p), n in confusion.items() if g == "contradicted" and p == "contradicted")
    fp = sum(n for (g, p), n in confusion.items() if g != "contradicted" and p == "contradicted")
    fn = gold_conflict - tp
    tn = total - tp - fp - fn
    f1 = lambda a, b, c: 2 * a / (2 * a + b + c) if a else 0.0
    return {"sentences": total, "gold_conflicts": gold_conflict, "conflict_vs_other_accuracy": round(right / total, 4) if total else None,
            "majority": round(max(gold_conflict, total - gold_conflict) / total, 4) if total else None,
            "macro_f1": round((f1(tp, fp, fn) + f1(tn, fn, fp)) / 2, 4), "conflicts_called": tp + fp,
            "confusion": {f"{g} -> {p}": n for (g, p), n in sorted(confusion.items())}}


def main() -> int:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    directory = ROOT / "models" / "fusion"
    version = fusion.usable_version(directory)
    model = fusion.load(directory, version)[0]
    names = [*model.signals, *[n for n, _ in OVERRIDES]]
    rows = load_rows(names, DEV, FEATURES)
    dev = usable(list(read_jsonl(DEV)), {n: rows[n] for n in model.signals})
    dev = [s for s in dev if all(s.id in rows[n] for n, _ in OVERRIDES)][:limit]
    table = fusion.build_table(dev, {n: rows[n] for n in model.signals}, model.signals, model.structure)
    predictions = model.predictions(dev, table)
    line = model.thresholds["sentence"]
    before, after, kinds = Counter(), Counter(), Counter()
    started, done = time.time(), 0
    for i, (sample, prediction) in enumerate(zip(dev, predictions)):
        for name, apply in OVERRIDES:
            prediction = apply(prediction, rows[name][sample.id])
        flagged = {(s.start, s.end) for s in prediction.sentences if s.score >= line}
        merged = [{k: v for n in names for k, v in rows[n][sample.id][j].items()} for j in range(len(rows[model.signals[0]][sample.id]))]
        gold = sentence_types(sample, table.sentences[i])
        pick = [(row, g) for row, g in zip(merged, gold) if g is not None and (row["start"], row["end"]) in flagged]
        if not pick or not errortype.suits(sample):  # as the app: short sources keep the rules (none in RAGTruth dev)
            continue
        probabilities = errortype.kinds(sample, [(row["start"], row["end"]) for row, _ in pick])
        for (row, g), p in zip(pick, probabilities):
            before[(g.value, explain_sentence(row, row["start"], row["end"]).type.value)] += 1
            after[(g.value, explain_sentence({**row, "p7_kind": p}, row["start"], row["end"]).type.value)] += 1
            kinds[errortype.label(p)] += 1
        done += len(pick)
        if i % 25 == 0:
            print(f"{i + 1}/{len(dev)} answers, {done} flagged sentences, {time.time() - started:.0f} s", flush=True)
    result = {"fusion_model": version, "sentence_line": line, "p7": errortype.version(), "answers": len(dev),
              "rules_only": scores(before), "with_p7": scores(after), "p7_labels": dict(kinds),
              "note": "gold: RAGTruth dev span types on the sentences the app flags; conflict (contradicted) vs any other type"}
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items()}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
