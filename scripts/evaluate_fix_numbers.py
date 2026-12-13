"""Are the numbers Fix-it proposes the right ones, and does it keep quiet when the sources hold none (D-401)?

    python scripts/evaluate_fix_numbers.py --name now
    git show 2d2114b:src/truth_guardian/correct.py > runtime/tmp/old_correct.py
    python scripts/evaluate_fix_numbers.py --name before --correct runtime/tmp/old_correct.py

One number of a RAGTruth answer people marked as having no error is changed into another of its kind that no source holds, at
most 400 answers of each task. Fix-it is asked twice:
    whole  beside the answer's own sources, which hold the right number
    gone   beside the same sources without the sentences that hold it, so whatever is proposed is wrong
    notes  the numbers people marked as contradicting the source, against what the annotator wrote that the source says
The rule was chosen on one half of the training set's sources ("chosen on"); the other half and the dev set are the measure.
No neural model is run. Writes eval/results/fix_numbers_20261213.json.
"""

import argparse
import importlib.util
import json
import random
import zlib
from collections import Counter
from pathlib import Path

from evaluate_fixit import original_text, replacement_matches

from truth_guardian import correct
from truth_guardian.schema import HallucinationType, Sample, read_jsonl
from truth_guardian.symbolic import _numbers_in, normalize_number
from truth_guardian.text import split_sentences
from truth_guardian.values import Value, values

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "results" / "fix_numbers_20261213.json"
EACH = 400  # answers of each task
TRIES = 60


def forms(text: str) -> set[str]:
    return {f for v in values(text) for f in v.forms} | {f for m in _numbers_in(text) for f in normalize_number(m.group())}


def another(value: Value, known: set[str], rng: random.Random) -> str | None:
    for _ in range(TRIES):
        new = "".join(rng.choice("123456789") if c.isdigit() else c for c in value.text)
        if value.kind == "year":
            new = str(int(value.text) + rng.choice([-9, -7, -4, -3, 2, 3, 5, 8, 11]))
        if new != value.text and not forms(new) & known:
            return new
    return None


def changed(sample: Sample, rng: random.Random) -> tuple[str, int, Value] | None:
    """The answer with one of its numbers changed, where that is, and the number it was."""
    own = forms("\n".join(d.text for d in sample.documents))
    found = [
        (s, v) for s in split_sentences(sample.answer) if len(s.text.split()) >= 5 for v in values(s.text)
        if v.kind != "time" and v.forms & own and v.text.replace(",", "").replace(".", "").isdigit()
    ]
    if not found:
        return None
    sentence, value = rng.choice(found)
    wrong = another(value, own | forms(sample.question or ""), rng)
    at = sentence.start + value.start
    return wrong and (sample.answer[:at] + wrong + sample.answer[at + len(value.text) :], at, value)


def proposed(suggest, sample: Sample, at: int) -> str | None:
    sentence = next(s for s in split_sentences(sample.answer) if s.start <= at < s.end)
    return next((g.replacement for g in suggest(sample, sentence) if g.start <= at < g.end and g.kind == "number"), None)


def measure(suggest, name: str) -> dict:
    samples = [s for s in read_jsonl(ROOT / "data" / "processed" / f"{name}.jsonl") if s.meta.quality == "good"]
    rng, seen, counts = random.Random(8), Counter(), {}
    rng.shuffle(samples)

    def count(sample: Sample, way: str, replacement: str | None, right: bool) -> None:
        half = "dev" if name.endswith("dev") else "train, chosen on" if zlib.crc32(str(sample.meta.group_id).encode()) % 2 == 0 else "train, kept aside"
        row = counts.setdefault(half, {}).setdefault(way, Counter(asked=0, proposed_right=0, proposed_wrong=0))
        row["asked"] += 1
        if replacement is not None:
            row["proposed_right" if right else "proposed_wrong"] += 1

    for sample in samples:
        if sample.labels.response != "grounded" or sample.labels.spans or seen[sample.meta.task] >= EACH or not (edit := changed(sample, rng)):
            continue
        seen[sample.meta.task] += 1
        answer, at, value = edit
        left = [d.model_copy(update={"text": "\n".join(s.text for s in split_sentences(d.text) if not forms(s.text) & value.forms)}) for d in sample.documents]
        for way, documents in (("whole", sample.documents), ("gone", [d for d in left if d.text.strip()])):
            if documents:
                replacement = proposed(suggest, sample.model_copy(update={"answer": answer, "documents": documents}), at)
                count(sample, way, replacement, way == "whole" and replacement is not None and bool(forms(replacement) & value.forms))
    for sample in samples:
        for span in sample.labels.spans:
            original = original_text(span.note)
            if span.type != HallucinationType.CONTRADICTED or original is None:
                continue
            for sentence in split_sentences(sample.answer):
                if sentence.start < span.end and span.start < sentence.end:
                    for g in suggest(sample, sentence):
                        if g.kind == "number" and g.start < span.end and span.start < g.end:
                            count(sample, "notes", g.replacement, g.replacement is not None and replacement_matches(g.replacement, "number", original))
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", default="now", help="the name the figures are kept under")
    parser.add_argument("--correct", type=Path, help="another correct.py to measure, such as an earlier one")
    args = parser.parse_args()
    module = correct
    if args.correct:
        spec = importlib.util.spec_from_file_location("earlier_correct", args.correct)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    found = {half: ways for name in ("ragtruth_train", "ragtruth_dev") for half, ways in measure(module.suggest, name).items()}
    kept = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"script": "scripts/evaluate_fix_numbers.py", "data": "RAGTruth answers, one number changed; annotators' notes"}
    OUT.write_text(json.dumps({**kept, args.name: found}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(found, indent=1))


if __name__ == "__main__":
    main()
