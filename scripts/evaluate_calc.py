"""The calculation verifier (calc.py, C2): how often it fires on natural answers, how often wrongly, and how well it
catches and fixes wrong calculations.

1. Natural answers (RAGTruth train for the settings, dev to report): every calculation statement found, how many are
   borne out, and every "wrong" finding with its sentence's gold label. A wrong finding on a sentence the annotators
   left clean is a false alarm; the bar is at most 0.5% of grounded answers (as for the rules of D-114).
2. Edits (the same answers): every verified calculation is rewritten with a wrong result (the right value moved by 10
   to 40%, away from rounding), and the verifier must call it wrong and give back the right value. These edits come
   from the verifier's own findings, so they measure its consistency and its fix, not what it misses.
3. Hand-written cases (eval/calc_cases.json): calculations written as answers to real-looking sources, right and wrong,
   in several phrasings, the honest test of recall and of false alarms on correct calculations.
Output: eval/results/calc_<split>.json
"""

import argparse
import json
import random
from collections import Counter
from pathlib import Path

from truth_guardian import calc
from truth_guardian.labels import sentence_labels
from truth_guardian.schema import Document, Labels, Meta, Sample, read_jsonl
from truth_guardian.text import Sentence, split_sentences

ROOT = Path(__file__).resolve().parents[1]
BAR = 0.005


def natural(samples: list[Sample]) -> tuple[dict, list[tuple[Sample, Sentence, calc.Finding]]]:
    stats, alarms, verified = Counter(), [], []
    grounded = [s for s in samples if s.labels and s.labels.response == "grounded"]
    alarmed_grounded = set()
    for s in samples:
        sentences = split_sentences(s.answer)
        if not sentences:
            continue
        labels = sentence_labels(s, sentences)
        for sent, y, check in zip(sentences, labels, calc.check_sample(s, sentences)):
            for f in check.findings:
                stats[f"{f.kind}:{'verified' if f.verified else 'wrong'}:label{y}"] += 1
                if f.verified:
                    verified.append((s, sent, f))
                elif y == 0:
                    alarms.append({"id": s.id, "sentence": sent.text, "stated": f.stated, "expected": f.expected, "detail": f.detail})
                    if s.labels and s.labels.response == "grounded":
                        alarmed_grounded.add(s.id)
    rate = len(alarmed_grounded) / max(len(grounded), 1)
    return {"answers": len(samples), "grounded": len(grounded), "counts": dict(sorted(stats.items())),
            "false_alarm_answers": len(alarmed_grounded), "false_alarm_rate": round(rate, 5), "within_bar": rate <= BAR,
            "false_alarms": alarms[:30]}, verified


def edits(verified: list[tuple[Sample, Sentence, calc.Finding]], seed: str) -> dict:
    rng = random.Random(seed)
    stats = Counter()
    examples = []
    for s, sent, f in verified:
        try:
            stated = float(f.stated.replace(",", ""))
        except ValueError:
            continue
        if f.kind == "years":
            wrong = stated + rng.choice([-2, -1, 1, 2]) if stated > 2 else stated + rng.choice([1, 2])
            text = str(int(wrong))
        else:
            factor = 1 + rng.choice([-1, 1]) * rng.uniform(0.1, 0.4)
            decimals = len(f.stated.split(".")[1]) if "." in f.stated else 0
            text = f"{stated * factor:.{decimals}f}"
            if text == f.stated:
                continue
        a, b = sent.start + f.span[0], sent.start + f.span[1]
        answer = s.answer[:a] + text + s.answer[b:]
        edited = s.model_copy(update={"answer": answer})
        sentences = split_sentences(answer)
        target = next((x for x in sentences if x.start <= a < x.end), None)
        if target is None:
            continue
        found = [g for g in calc.check_sample(edited, [target])[0].findings if g.span[0] == a - target.start]
        stats["edits"] += 1
        if found and not found[0].verified:
            stats["caught"] += 1
            if found[0].expected and abs(float(found[0].expected.replace(",", "")) - stated) <= 0.5 * 10 ** -(len(f.stated.split(".")[1]) if "." in f.stated else 0) + 1e-9:
                stats["fixed_exactly"] += 1
        if len(examples) < 10:
            examples.append({"edited": target.text, "found": [g._asdict() for g in found]})
    n = max(stats["edits"], 1)
    return {"edits": stats["edits"], "caught": round(stats["caught"] / n, 4), "fixed_exactly": round(stats["fixed_exactly"] / n, 4), "examples": examples}


def cases(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    stats, misses = Counter(), []
    for i, c in enumerate(data):
        sample = Sample(id=f"case-{i}", question=c.get("question"), documents=[Document(id=f"d{j}", text=t) for j, t in enumerate(c["sources"])],
                        answer=c["answer"], labels=Labels(response="grounded" if c["right"] else "hallucinated", spans=[]),
                        meta=Meta(dataset="calc_cases", task="qa", split="dev", group_id=f"case-{i}"))
        findings = [f for ch in calc.check_sample(sample, split_sentences(c["answer"])) for f in ch.findings]
        wrong = [f for f in findings if not f.verified]
        key = "right" if c["right"] else "wrong"
        stats[f"{key}:cases"] += 1
        if c["right"]:
            stats["right:false_alarm"] += bool(wrong)
            stats["right:verified"] += any(f.verified for f in findings)
            if wrong:
                misses.append({"case": i, "kind": "false alarm", "answer": c["answer"], "found": [f._asdict() for f in wrong]})
        else:
            stats["wrong:caught"] += bool(wrong)
            exact = bool(wrong) and c.get("expected") and wrong[0].expected.replace(",", "") == str(c["expected"]).replace(",", "")
            stats["wrong:fixed_exactly"] += bool(exact)
            if not wrong:
                misses.append({"case": i, "kind": "missed", "answer": c["answer"], "found": [f._asdict() for f in findings]})
    return {"counts": dict(sorted(stats.items())), "misses": misses}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["train", "dev"], default="dev")
    parser.add_argument("--data-root", type=Path, default=ROOT, help="the folder whose data/processed holds the RAGTruth files")
    args = parser.parse_args()
    samples = [s for s in read_jsonl(args.data_root / "data" / "processed" / f"ragtruth_{args.split}.jsonl") if s.meta.quality == "good"]
    report, verified = natural(samples)
    report["edits"] = edits(verified, f"calc-edits-v1:{args.split}")
    case_file = ROOT / "eval" / "calc_cases.json"
    report["cases"] = cases(case_file) if case_file.exists() else None
    out = ROOT / "eval" / "results" / f"calc_{args.split}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("answers", "grounded", "counts", "false_alarm_answers", "false_alarm_rate", "within_bar")}, indent=1))
    print(json.dumps({"edits": {k: report["edits"][k] for k in ("edits", "caught", "fixed_exactly")}, "cases": report["cases"]["counts"] if report["cases"] else None}, indent=1))


if __name__ == "__main__":
    main()
