"""Training examples from the chat's conversation on this computer, for the next training round on Kaggle (D-252).

The app trains nothing itself: this computer has no GPU and every training runs on Kaggle (the owner's rule,
2026-11-27). What it keeps of the conversation (rag/memory.py) becomes examples here, in the form P6 learned from
(training/p6-short-answers): question, source (the passage), answer, label (1 = hallucinated). Only answers the full
check judged are used: grounded with a source that supports it, or hallucinated with one that contradicts it; never the
person's own words as the source, and never an answer under the light check.

    .venv/Scripts/python.exe scripts/chat_training_set.py            -> runtime/chat-training/chat_cases.jsonl
    .venv/Scripts/python.exe scripts/chat_training_set.py --out D:/somewhere

The file holds what people asked on this computer: it stays here (scripts/build_portable.py leaves the folder out) and
goes to Kaggle only as a private dataset, when the owner decides.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from truth_guardian.rag.memory import FOLDER, Memory, training_examples  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "runtime" / "chat-training", help="the folder to write chat_cases.jsonl in")
    args = parser.parse_args(argv)
    path = ROOT / FOLDER / "memory.sqlite"
    if not path.is_file():
        print(f"no conversation is kept on this computer yet ({path})")
        return 1
    memory = Memory(path, lambda texts, kind: [])  # only read: nothing is embedded
    try:
        examples = training_examples(memory)
    finally:
        memory.close()
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / "chat_cases.jsonl"
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for example in examples:
            f.write(json.dumps(example, ensure_ascii=False) + "\n")
    counts = Counter((e["lang"] or "?", e["label"]) for e in examples)
    print(f"{len(examples)} examples written to {out}")
    for (lang, label), n in sorted(counts.items()):
        print(f"  {lang}: {n} {'hallucinated' if label else 'grounded'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
