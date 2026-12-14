"""The names Fix-it proposes (D-407): right, wrong or none, on RAGTruth's answers marked grounded by people.

    python scripts/evaluate_fix_names.py ragtruth_dev 0 300

One name of each answer is changed into another answer's name of its kind that the sources do not have. Fix-it is asked
beside the whole sources (the right name is there) and beside the sources without every sentence that holds it ("gone":
whatever is proposed is wrong). No neural model of the Guardian runs. The code on PYTHONPATH is measured: the code of the
commit before gives "before". Arguments: the data set, the half of it (0 or 1, by source group), how many answers.
"""

import json
import random
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from truth_guardian import correct
from truth_guardian.schema import read_jsonl
from truth_guardian.symbolic import EvidenceIndex, _ner
from truth_guardian.text import split_sentences

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"
KINDS = ("PERSON", "ORG", "GPE", "LOC", "NORP", "FAC")


def main(dataset: str, half: int, each: int) -> dict:
    answers = [s for s in read_jsonl(DATA / f"{dataset}.jsonl") if s.labels.response == "grounded" and zlib.crc32(s.meta.group_id.encode()) % 2 == half]
    rng = random.Random("names")
    rng.shuffle(answers)
    answers = answers[: each * 3]
    names = {s.id: [e for e in _ner()(s.answer).ents if e.label_ in KINDS] for s in answers}
    pool = defaultdict(set)
    for found in names.values():
        for e in found:
            pool[e.label_].add(e.text)
    pool = {kind: sorted(texts) for kind, texts in pool.items()}
    count, done = defaultdict(Counter), 0
    for s in answers:
        source = " ".join(d.text for d in s.documents)
        index = EvidenceIndex(source)
        held = [e for e in names[s.id] if e.text in source and len(e.text) > 3]
        if not held:
            continue
        e = rng.choice(held)
        others = [n for n in rng.sample(pool[e.label_], min(40, len(pool[e.label_]))) if index.entity_known(n, e.label_) is False and n not in source]
        if not others:
            continue
        new, last = others[0], e.text.split()[-1]
        answer = s.answer[: e.start_char] + new + s.answer[e.end_char :]
        gone = [d.model_copy(update={"text": " ".join(x.text for x in split_sentences(d.text) if last not in x.text) or "-"}) for d in s.documents]
        done += 1
        sentence = next(x for x in split_sentences(answer) if x.start <= e.start_char < x.end)
        for kind, documents in (("whole", s.documents), ("gone", gone)):
            found = [g for g in correct.suggest(s.model_copy(update={"answer": answer, "documents": documents}), sentence)
                     if g.start < e.start_char + len(new) and g.end > e.start_char and g.replacement]
            right = kind == "whole" and found and (last in found[0].replacement or found[0].replacement in e.text)
            count[kind]["none" if not found else "right" if right else "wrong"] += 1
        if done >= each:
            break
    return {kind: dict(c) for kind, c in count.items()}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))))
