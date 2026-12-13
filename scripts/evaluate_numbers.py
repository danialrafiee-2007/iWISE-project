"""A wrong number beside a long file, through the app's own engine (D-399).

A long file holds most small numbers somewhere, so a wrong number of an answer is seldom one that is in no source. Each of
RAGTruth dev's question-answering and summary answers people marked as having no error gives one sentence with a number of its
own source, on its own and inside its answer, beside a file of other news articles (at least FILE_TOKENS of TG4's tokens, as
in scripts/evaluate_long_file.py). It is checked as it is and with that number changed into another of its kind (a year for a
year, a share for a share) that stands in the file and not in its own source. The rule was chosen on one half of the sources
(--half choose) and is reported on the other.

    python scripts/evaluate_numbers.py --half choose|report
    python scripts/evaluate_numbers.py --labelled

Each answer is told twice over the same signals: as before D-399 (a number known when it is anywhere in the sources, and
TG_FUSION's answer level alone) and as now. --labelled does the same for every RAGTruth and HaluEval dev answer from their
stored signals, with the rules but without TG6, and reads what the guarantee and the triage lines promise on each side; no
model is run. Writes eval/results/numbers_20261213.json.
"""

import argparse
import json
import random
import re

from truth_guardian import models, pipeline, signals
from truth_guardian.pipeline import make_sample
from truth_guardian.schema import Sample
from truth_guardian.text import split_sentences
from truth_guardian.values import Value, values
from truth_guardian.web.engine import ROOT, Engine

DEV = ROOT / "data" / "processed" / "ragtruth_dev.jsonl"
KEPT = ROOT / "runtime" / "tmp" / "numbers"
OUT = ROOT / "eval" / "results" / "numbers_20261213.json"
FILE_TOKENS = 4_500
ABOUT = {"script": "scripts/evaluate_numbers.py", "data": "RAGTruth dev, question answering and summaries marked as having no error, one answer per source, one number changed",
         "file": f"other news articles, at least {FILE_TOKENS} of TG4's tokens, which hold the wrong number", "engine": "the app's own, every rule and model"}
SIZE = {"choose": 40, "report": 50}
LEANS = re.compile(r"(?:He|She|It|They|We|This|That|These|Those|His|Her|Its|Their|However|Additionally|Also|But|And|Then|There)\b")


def numbers(text: str) -> set[str]:
    return {form for v in values(text) for form in v.forms}


def other(value: Value, file: str, own: set[str], rng: random.Random) -> str | None:
    """Another number of the file, of the value's kind and about as long, that its own source does not hold."""
    digits = lambda text: sum(c.isdigit() for c in text)
    found = sorted({v.text for v in values(file) if v.kind == value.kind and not v.forms & own and abs(digits(v.text) - digits(value.text)) <= 1
                    and v.text.replace(",", "").replace(".", "").isdigit() == value.text.replace(",", "").replace(".", "").isdigit()})
    return rng.choice(found) if found else None


def cases(half: str) -> list[dict]:
    rows = [Sample.model_validate_json(line) for line in DEV.open(encoding="utf-8")]
    rows = [r for r in rows if r.meta.task in ("qa", "summary")]
    rng = random.Random(397)
    groups = sorted({r.meta.group_id for r in rows})
    rng.shuffle(groups)
    mine = set(groups[::2] if half == "choose" else groups[1::2])
    rng.shuffle(rows)
    news = [r for r in rows if r.meta.task == "summary" and r.meta.group_id in mine]
    picked, seen = [], set()
    for r in rows:
        if r.meta.group_id not in mine or r.meta.group_id in seen or r.labels.response != "grounded" or r.labels.spans:
            continue
        own = "\n".join(d.text for d in r.documents)
        known, asked = numbers(own), numbers(r.question or "")
        found = [(s, v) for s in split_sentences(r.answer) if len(s.text.split()) >= 6 and not LEANS.match(s.text) for v in values(s.text) if v.forms & known and not v.forms & asked]
        if not found:
            continue
        file, used = "", {r.meta.group_id}
        for article in rng.sample(news, len(news)):
            if article.meta.group_id not in used:
                used.add(article.meta.group_id)
                file += ("\n\n" if file else "") + article.documents[0].text
                if models.p4_sizes([file])[0] >= FILE_TOKENS:
                    break
        sentence, value = rng.choice(found)
        wrong = other(value, file, known | asked, rng)
        if wrong is None:
            continue
        seen.add(r.meta.group_id)
        at = sentence.start + value.start
        changed = r.answer[:at] + wrong + r.answer[at + len(value.text) :]
        picked.append({"id": r.id, "task": r.meta.task, "question": r.question, "own": own, "file": file, "number": value.text, "wrong": wrong,
                       "one": [sentence.text, sentence.text[: value.start] + wrong + sentence.text[value.end :], value.start], "whole": [r.answer, changed, at]})
        if len(picked) == SIZE[half]:
            break
    return picked


def measure(half: str, only: int | None) -> None:
    engine = Engine(ROOT, readers=False)
    engine.load()
    known, held = dict(signals.SIGNALS), {}
    # Both ways read the same signals: the second asks the models nothing again.
    signals.SIGNALS.update({name: (version, lambda sample, sentences, name=name, fn=fn: held[name] if name in held else held.setdefault(name, fn(sample, sentences)))
                            for name, (version, fn) in known.items()})
    now = {"misplaced": pipeline.misplaced, "whole_answer": pipeline.whole_answer}
    before = {"misplaced": lambda sample, sentences, symbolic, p3: symbolic, "whole_answer": lambda prediction, thresholds: prediction}
    KEPT.mkdir(parents=True, exist_ok=True)
    with (KEPT / f"{half}_ways.jsonl").open("w", encoding="utf-8") as out:
        for n, case in enumerate(cases(half)[:only], 1):
            for way, beside in (("one", "file"), ("one", "alone"), ("whole", "file")):
                for i, kind in enumerate(("right", "wrong")):
                    held.clear()
                    sample = make_sample(case[way][i], ([case["file"]] if beside == "file" else []) + [case["own"]], case["question"])
                    row = {"id": case["id"], "way": way, "beside": beside, "kind": kind, "number": case["wrong"] if i else case["number"], "answer": case[way][i]}
                    for when, parts in (("before", before), ("now", now)):
                        vars(pipeline).update(parts)
                        report = engine.analyze(sample)
                        claim = next(c for c in report.claims if c.start <= case[way][2] < c.end)
                        row[when] = {"verdict": report.verdict, "risk": round(report.risk, 4), "claim": claim.status, "claim_risk": round(claim.risk, 4), "said": claim.explanation,
                                     "flagged": [c.status != "supported" for c in report.claims]}
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    out.flush()
            print(n, case["id"], flush=True)


def told(half: str) -> dict:
    rows = [json.loads(line) for line in (KEPT / f"{half}_ways.jsonl").open(encoding="utf-8")]
    found = {"answers": len({r["id"] for r in rows})}
    for way, beside, name in (("one", "file", "one_sentence_beside_a_long_file"), ("one", "alone", "one_sentence_beside_its_own_source"), ("whole", "file", "whole_answer_beside_a_long_file")):
        for kind in ("wrong", "right"):
            mine = [r for r in rows if (r["way"], r["beside"], r["kind"]) == (way, beside, kind)]
            found.setdefault(name, {})[f"{kind}_number"] = {
                when: {**{v: sum(r[when]["verdict"] == v for r in mine) for v in ("hallucinated", "uncertain", "grounded")}, "its_claim_flagged": sum(r[when]["claim"] != "supported" for r in mine)}
                for when in ("before", "now")}
    return found


def labelled() -> dict:
    """Every dev answer people labelled, before and now, routed as the app routes it, from stored signals."""
    import numpy as np
    from sklearn.metrics import roc_auc_score

    from truth_guardian import conformal, fusion, overrides, triage
    from truth_guardian.elsewhere import misplaced
    from truth_guardian.features import load_rows
    from truth_guardian.schema import read_jsonl

    folder = ROOT / "models" / "fusion"
    shorter = (folder / "FALLBACK").read_text(encoding="utf-8").split()[0]
    engines = {"p4": fusion.load(folder), "p3": fusion.load(folder, shorter)}
    rules = {"polarity": overrides.apply_polarity, "shifts": overrides.apply_shifts, "flips": overrides.apply_flips, "values": overrides.apply_values, "calc": overrides.apply_calc}
    found = {}
    for name in ("ragtruth_dev", "xdev_halueval_qa", "xdev_halueval_dialogue", "xdev_halueval_summary"):
        dataset = DEV.with_name(f"{name}.jsonl")
        stored = ROOT / "data" / "features" if name != "ragtruth_dev" else ROOT.parent / "features" / "r-unified" / "data" / "features"
        samples = list(read_jsonl(dataset))
        rows = load_rows([*engines["p4"][0].signals, *rules], dataset, stored)
        split = {s.id: split_sentences(s.answer) for s in samples}
        symbolic = {s.id: misplaced(s, split[s.id], rows["symbolic"][s.id], rows["p3"][s.id]) for s in samples}
        wrong = np.array([s.labels.response == "hallucinated" for s in samples])
        one = np.array([len(split[s.id]) == 1 for s in samples])
        sides, lanes, kept = {}, {}, {}
        for when in ("before", "now"):
            risk, over, lane, under = np.zeros(len(samples)), np.zeros(len(samples), bool), [""] * len(samples), np.zeros(len(samples), bool)
            for key, (model, manifest) in engines.items():
                mine = [i for i, s in enumerate(samples) if signals.p4_suits(s) == (key == "p4")]
                if not mine:
                    continue
                chosen = [samples[i] for i in mine]
                read = {**rows, "symbolic": symbolic} if when == "now" else rows
                policy = triage.load(folder / manifest["version"], manifest["version"])
                catch = next(t.catch for t in conformal.load(folder / manifest["version"], manifest["version"]).pooled if t.alpha == 0.1)
                for i, p in zip(mine, model.predictions(chosen, fusion.build_table(chosen, read, model.signals, model.structure))):
                    if when == "now":
                        p = overrides.whole_answer(p, model.thresholds)
                    for rule, apply in rules.items():
                        p = apply(p, rows[rule][samples[i].id])
                    risk[i], over[i], lane[i], under[i] = p.score, p.score >= model.thresholds["response"], policy.lane(p.score), p.score < catch
            tell = lambda m: {"answers": int(m.sum()), "wrong": int((m & wrong).sum()), "auroc": round(float(roc_auc_score(wrong[m], risk[m])), 4) if 0 < wrong[m].sum() < m.sum() else None,
                              "caught": round(float(over[m & wrong].mean()), 4) if (m & wrong).any() else None, "false_alarms": round(float(over[m & ~wrong].mean()), 4) if (m & ~wrong).any() else None}
            lane = np.array(lane)
            kept[when] = over
            sides[when] = tell(np.ones(len(samples), bool))
            lanes[when] = {"one_sentence": tell(one), "passed": int((lane == "pass").sum()), "wrong_among_passed": round(float(wrong[lane == "pass"].mean()), 4) if (lane == "pass").any() else None,
                           "right_answers_blocked": round(float((lane == "block")[~wrong].mean()), 4), "wrong_under_the_10_percent_line": round(float(under[wrong].mean()), 4)}
        changed = kept["before"] != kept["now"]
        found[name] = {when: {**sides[when], **lanes[when]} for when in sides} | {"verdicts_changed": {
            "to_flagged": {"wrong": int((changed & kept["now"] & wrong).sum()), "right": int((changed & kept["now"] & ~wrong).sum())},
            "to_passed": {"wrong": int((changed & ~kept["now"] & wrong).sum()), "right": int((changed & ~kept["now"] & ~wrong).sum())}}}
    return found


def keep(name: str, found: dict) -> None:
    kept = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    OUT.write_text(json.dumps({**ABOUT, **{k: v for k, v in kept.items() if k not in ABOUT}, name: found}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--half", choices=SIZE, default="report")
    parser.add_argument("--only", type=int, help="a quick trial: the first answers alone")
    parser.add_argument("--labelled", action="store_true", help="the dev answers people labelled, from stored signals")
    args = parser.parse_args()
    if args.labelled:
        found = labelled()
        print(json.dumps(found, indent=1))
        return keep("labelled", found)
    measure(args.half, args.only)
    found = told(args.half)
    print(json.dumps(found, indent=1))
    if not args.only:
        keep(args.half, found)


if __name__ == "__main__":
    main()
