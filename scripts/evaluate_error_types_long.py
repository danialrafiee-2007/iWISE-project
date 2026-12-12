"""How much of long sources P7 reads (D-392): the kind of error (conflict or baseless) told right, and the seconds a claim,
when P7 reads the question and the sources whole (as before, cut at 4,096 tokens) and when it reads only the source
sentences closest to the claim that fit in a limit (errortype.nearest).

On RAGTruth's sentences with a labelled error. "long" are the answers whose own sources pass the limit; "file" is the same
sentences with their sources put inside a file of other answers' sources, at a random place, so the file holds about
4,000 or 8,000 tokens (what a person's own document of several pages holds). The limit is chosen on RAGTruth train, then
measured once on dev. Writes eval/results/error_types_long_20261212.json.

    python scripts/evaluate_error_types_long.py train 120
    python scripts/evaluate_error_types_long.py dev 200
"""

import json
import random
import sys
import time
from pathlib import Path

from truth_guardian import errortype
from truth_guardian.labels import sentence_types
from truth_guardian.schema import Document, read_jsonl
from truth_guardian.text import split_sentences

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "results" / "error_types_long_20261212.json"
WHOLE = 10**9
LIMITS = {"train": [512, 1024, 1536], "dev": [errortype.READS]}


def scores(gold: list[bool], said: list[bool], seconds: float) -> dict:
    f1 = lambda want: 2 * sum(g == s == want for g, s in zip(gold, said)) / max(1, sum(g == want for g in gold) + sum(s == want for s in said))
    return {"sentences": len(gold), "conflicts": sum(gold), "right": round(sum(g == s for g, s in zip(gold, said)) / len(gold), 4),
            "macro_f1": round((f1(True) + f1(False)) / 2, 4), "seconds_a_claim": round(seconds / len(gold), 2)}


def main() -> int:
    split, n = sys.argv[1], int(sys.argv[2])
    rng = random.Random(392)
    size = lambda text: len(errortype._model()[0](text)["input_ids"])
    samples = list(read_jsonl(ROOT / "data" / "processed" / f"ragtruth_{split}.jsonl"))
    rng.shuffle(samples)
    wrong = []
    for s in samples:
        sentences = split_sentences(s.answer)
        found = [(x.start, x.end, t.value == "contradicted") for x, t in zip(sentences, sentence_types(s, sentences)) if t is not None]
        if found and errortype.suits(s):
            wrong.append((s, rng.choice(found)))
    others = [d.text for s in samples[:2000] for d in s.documents]

    def in_a_file(sample, tokens):
        own = "\n".join(d.text for d in sample.documents)
        added, held = [], size(own)
        while held < tokens:
            text = rng.choice(others)
            if text not in own:
                added.append(text)
                held += size(text)
        added.insert(rng.randint(0, len(added)), own)
        return sample.model_copy(update={"documents": [Document(id="source1", text="\n".join(added))]})

    tests = {}
    for limit in LIMITS[split]:
        tests[f"long, over {limit}"] = ([x for x in wrong if size(errortype.premise(x[0])) > limit][:n], [limit])
    picked = wrong[:n]
    tests["file of 4,000"] = ([(in_a_file(s, 4000), x) for s, x in picked], LIMITS[split])
    tests["file of 8,000"] = ([(in_a_file(s, 8000), x) for s, x in picked], LIMITS[split])
    result = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"p7": errortype.version(), "seed": 392}
    for name, (pairs, limits) in tests.items():
        gold = [x[2] for _, x in pairs]
        row = {"tokens": round(sum(size(errortype.premise(s)) for s, _ in pairs) / len(pairs))}
        for limit in [WHOLE, *limits]:
            errortype._probabilities.cache_clear()
            started = time.perf_counter()
            said = [errortype.conflict(errortype.kinds(s, [(a, b)], limit)[0]) for s, (a, b, _) in pairs]
            row["whole" if limit == WHOLE else str(limit)] = scores(gold, said, time.perf_counter() - started)
            print(split, name, "whole" if limit == WHOLE else limit, row["whole" if limit == WHOLE else str(limit)], flush=True)
        result.setdefault(split, {})[name] = row
        OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
