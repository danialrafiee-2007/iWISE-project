"""TG3 trained again (D-408): the share of the new weights, the map of its score, and what it does to the verdict.

    python scripts/evaluate_tg3_round_three.py fit --scores gentle.json --signals <features>    # the share and the map
    python scripts/evaluate_tg3_round_three.py mix --scores gentle.json --trained <folder> --share 0.5 --to <folder>
    python scripts/evaluate_tg3_round_three.py app --pairs new_dev.jsonl.gz --before <folder> --each 30

TG_FUSION learned how far to trust TG3 from the old one's scores. The new one orders the sentences better, but the same
number means another thing. Its score is moved to the old scale by a map that keeps the order, fitted without any label on
the RAGTruth development sentences of the first half (by source); everything after it is the shipped one. "raw" is the score
as it is, "moments" gives it the old mean and spread in log-odds, "quantiles" the old spread at every twentieth part. The
first half of the answers chooses the share and the map, the second confirms them.

"app" puts pairs no training saw (a right sentence and one with a wrong name, cause, sign or unit, same evidence) through the
app's whole check, with the TG3 before and the one in models/p3. Scores and pairs come from scripts/kaggle_tg3_round_three.py.
"""

import argparse
import gzip
import json
import random
import shutil
import sys
import zlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from truth_guardian import models
from truth_guardian.schema import Sample, read_jsonl
from truth_guardian.text import split_sentences

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
SETS = ("ragtruth_dev", "xdev_halueval_qa", "xdev_halueval_dialogue", "xdev_halueval_summary")
PARTS = np.linspace(0, 1, 21)


def half(sample) -> int:
    return zlib.crc32(sample.meta.group_id.encode()) % 2


def logit(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def quantiles(new, old) -> dict:
    """The map the manifest keeps: this log-odds of the new TG3 stands for that one of the old."""
    start = np.quantile(logit(new), PARTS) + np.arange(len(PARTS)) * 1e-9
    return {"from": [round(float(v), 4) for v in np.maximum.accumulate(start)], "to": [round(float(v), 4) for v in np.quantile(logit(old), PARTS)]}


def moments(new, old) -> dict:
    a, b = logit(new), logit(old)
    ends = np.array([-9.3, 9.3])
    return {"from": ends.tolist(), "to": (b.mean() + (ends - a.mean()) * b.std() / a.std()).tolist()}


def scored(path: Path):
    """The scores by model, where each sentence's stands, and the first half's RAGTruth sentences."""
    told = json.loads(path.read_text(encoding="utf-8"))
    at = {(r[1], r[0]): i for i, r in enumerate(told["rows"])}
    first = {s.id for s in read_jsonl(DATA / "ragtruth_dev.jsonl") if half(s) == 0}
    on = [i for i, r in enumerate(told["rows"]) if r[1] == "ragtruth_dev" and r[0].rsplit(":", 1)[0] in first]
    return {m: np.array(s, float) for m, s in told["scores"].items()}, at, on


def fit(given) -> dict:
    from sklearn.metrics import roc_auc_score

    from truth_guardian import fusion, overrides, signals
    from truth_guardian.elsewhere import misplaced
    from truth_guardian.features import load_rows

    scores, at, on = scored(given.scores)
    folder = ROOT / "models" / "fusion"
    engines = {"p4": fusion.load(folder), "p3": fusion.load(folder, (folder / "FALLBACK").read_text(encoding="utf-8").split()[0])}
    rules = {"polarity": overrides.apply_polarity, "shifts": overrides.apply_shifts, "flips": overrides.apply_flips, "values": overrides.apply_values, "calc": overrides.apply_calc}
    tried = {"shipped": scores["shipped"]}
    for name, s in scores.items():
        if name != "shipped":
            maps = {"raw": None, "moments": moments(s[on], scores["shipped"][on]), "quantiles": quantiles(s[on], scores["shipped"][on])}
            tried |= {f"{name} {how}": models.on_scale(s, scale) for how, scale in maps.items()}
    out: dict = {}
    for name in SETS:
        samples = list(read_jsonl(DATA / f"{name}.jsonl"))
        stored = given.signals if name == "ragtruth_dev" else ROOT / "data" / "features"
        rows = load_rows([*engines["p4"][0].signals, *rules], DATA / f"{name}.jsonl", stored)
        split = {s.id: split_sentences(s.answer) for s in samples}
        mark = ":" if name == "ragtruth_dev" else "#"
        wrong, halves = np.array([s.labels.response == "hallucinated" for s in samples]), np.array([half(s) for s in samples])
        for model, values in tried.items():
            p3 = {s.id: [{**old, "p3_risk": float(values[at[(name, f"{s.id}{mark}{n}")]])} for n, old in enumerate(rows["p3"][s.id])] for s in samples}
            read = {**rows, "p3": p3, "symbolic": {s.id: misplaced(s, split[s.id], rows["symbolic"][s.id], p3[s.id]) for s in samples}}
            risk, over = np.zeros(len(samples)), np.zeros(len(samples), bool)
            for engine, (guardian, _) in engines.items():
                mine = [i for i, s in enumerate(samples) if signals.p4_suits(s) == (engine == "p4")]
                if not mine:
                    continue
                chosen = [samples[i] for i in mine]
                for i, p in zip(mine, guardian.predictions(chosen, fusion.build_table(chosen, read, guardian.signals, guardian.structure))):
                    p = overrides.whole_answer(p, guardian.thresholds)
                    for rule, apply in rules.items():
                        p = apply(p, rows[rule][samples[i].id])
                    risk[i], over[i] = p.score, p.score >= guardian.thresholds["response"]
            for which, m in (("first", halves == 0), ("second", halves == 1), ("all", halves >= 0)):
                told = (roc_auc_score(wrong[m], risk[m]), over[m & wrong].mean(), over[m & ~wrong].mean(), (over == wrong)[m].mean())
                out.setdefault(which, {}).setdefault(model, {})[name] = dict(zip(("auroc", "caught", "false_alarms", "right_verdicts"), (round(float(x), 4) for x in told)))
        print(name, "done", flush=True)
    return out


def mix(given) -> None:
    from safetensors.torch import load_file, save_file

    scores, _, on = scored(given.scores)
    shipped, trained = load_file(given.before / "model.safetensors"), load_file(given.trained / "model.safetensors")
    assert shipped.keys() == trained.keys()
    mixed = {k: ((1 - given.share) * v.float() + given.share * trained[k].float()).to(v.dtype).contiguous() if v.is_floating_point() else v for k, v in shipped.items()}
    given.to.mkdir(parents=True, exist_ok=True)
    save_file(mixed, given.to / "model.safetensors", metadata={"format": "pt"})
    for name in ("config.json", "tokenizer.json", "tokenizer_config.json"):
        shutil.copyfile(given.before / name, given.to / name)
    manifest = json.loads((given.before / "p3_manifest.json").read_text(encoding="utf-8"))
    manifest["round_three"] = {"run": given.trained.name, "share_of_the_new_weights": given.share, "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "lr": 5e-06, "epochs": 1, "batch": 32, "seed": 0, "data": {"rows": 214_427, "new_rows": 66_360, "old_rows": 148_067}}
    manifest["scale"] = {"why": "its score, moved to the scale TG_FUSION learned on (D-408)", "fitted_on": f"{len(on)} RAGTruth dev sentences, no labels",
                         **quantiles(scores[f"{given.trained.name} {given.share}"][on], scores["shipped"][on])}
    (given.to / "p3_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")


def app(given) -> dict:
    from truth_guardian.web.engine import Engine

    pairs = [json.loads(line) for line in gzip.open(given.pairs, "rt", encoding="utf-8")]
    random.Random(given.seed).shuffle(pairs)
    took, rows = Counter(), []
    for r in pairs:
        if took[r["kind"]] < given.each:
            took[r["kind"]] += 1
            rows.append(r)
    engine = Engine(ROOT, readers=False)
    engine.load()
    told, now = {}, models.P3_MODEL
    for which, folder in (("before", given.before), ("after", now)):
        models.forget()
        models._p3.cache_clear()
        models.P3_MODEL = folder
        for r in rows:
            for side in ("right", "wrong"):
                premise = (r.get("premise_right") or r["premise"]) if side == "right" else r["premise"]
                sample = Sample.model_validate({"id": f"{r['id']}-{side}", "documents": [{"id": "d1", "text": premise}], "answer": r[side],
                                                "meta": {"dataset": "t", "task": "qa", "split": "dev", "group_id": "t"}})
                told[which, r["id"], side] = engine.analyze(sample).verdict
        print(which, "done", flush=True)
    out = {}
    for kind in (*sorted(took), "all"):
        mine = [r["id"] for r in rows if kind in (r["kind"], "all")]
        line = out[kind] = {"pairs": len(mine)}
        for side, name in (("wrong", "wrong_not_grounded"), ("right", "right_not_grounded")):
            before, after = ([told[w, i, side] != "grounded" for i in mine] for w in ("before", "after"))
            line[name] = [sum(before), sum(after)]
            line[name + "_gained_lost"] = [sum(b > a for a, b in zip(before, after)), sum(a > b for a, b in zip(before, after))]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("fit", "mix", "app"))
    for name in ("--scores", "--signals", "--trained", "--to", "--pairs", "--out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--before", type=Path, default=ROOT / "models" / "p3")
    parser.add_argument("--share", type=float, default=0.5)
    parser.add_argument("--each", type=int, default=30)
    parser.add_argument("--seed", default="tg3")
    given = parser.parse_args()
    told = {"fit": fit, "mix": mix, "app": app}[given.what](given)
    if told:
        print(json.dumps(told))
        if given.out:
            given.out.write_text(json.dumps(told, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
