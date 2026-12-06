"""The Guardian's reports on a fixed set of answers, saved once and compared after a change that must not alter them
(D-322: the speed steps). Each answer goes to the running app's /api/analyze; a report is compared whole, every field.

The set covers each way a check can go: the 14 ready-made examples (with the dialogue profile where theirs), RAGTruth
dev answers flagged and grounded (long sources, where TG4 reads), HaluEval QA answers (a few words: TG6; short sources:
no TG4, so TG1's words are the suspect words), HaluEval dialogue and summary (with their profiles), a Spanish and a
Persian answer (the multilingual and the Persian checks). Development data only, never a locked set.

    python scripts/report_snapshot.py save before.json
    python scripts/report_snapshot.py compare before.json [--url http://127.0.0.1:8765]
"""

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

OTHER_LANGUAGES = [
    {"name": "spanish", "question": "¿Cuándo se abrió el museo?", "sources": ["El museo se abrió en 1950 y es el edificio más antiguo de la ciudad. Recibe unos 20.000 visitantes al año."],
     "answer": "El museo se abrió en 1962 y es el edificio más antiguo de la ciudad. Recibe unos 20.000 visitantes al año.", "task": "qa"},
    {"name": "persian", "question": "موزه کی باز شد؟", "sources": ["این موزه در سال ۱۳۲۹ باز شد و قدیمی‌ترین ساختمان شهر است. هر سال حدود ۲۰ هزار نفر از آن دیدن می‌کنند."],
     "answer": "این موزه در سال ۱۳۴۱ باز شد و قدیمی‌ترین ساختمان شهر است. هر سال حدود ۲۰ هزار نفر از آن دیدن می‌کنند.", "task": "qa"},
]


def answers() -> list[dict]:
    store = ExampleStore(ROOT)
    out = []

    def add(name, e):
        task = e.task if e.task in ("qa", "summary", "data2text") else "other"
        out.append({"name": name, "question": e.question, "sources": e.sources, "answer": e.answer, "task": task, "profile": e.profile})

    for e in store.examples.values():
        add(f"example:{e.id}", e)
    picked = {}
    want = {("ragtruth", "hallucinated"): 8, ("ragtruth", "grounded"): 8, ("halueval-qa", "hallucinated"): 4, ("halueval-qa", "grounded"): 3,
            ("halueval-dialogue", "hallucinated"): 2, ("halueval-dialogue", "grounded"): 2, ("halueval-summary", "hallucinated"): 2, ("halueval-summary", "grounded"): 2}
    for e in store.queue():
        key = (e.queue, e.gold)
        if picked.get(key, 0) < want.get(key, 0):
            picked[key] = picked.get(key, 0) + 1
            add(f"queue:{e.id}", e)
    out += OTHER_LANGUAGES
    return out


def report(url: str, item: dict) -> dict:
    body = {k: item[k] for k in ("question", "sources", "answer", "task") if item.get(k) is not None}
    if item.get("profile"):
        body["profile"] = item["profile"]
    req = urllib.request.Request(f"{url}/api/analyze", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        for line in r:
            event = json.loads(line)
            if event.get("type") == "result":
                return {"report": event["report"], "seconds": event.get("seconds")}
            if event.get("type") == "error":
                return {"error": event.get("message")}
    return {"error": "no result"}


def differences(a, b, path="") -> list[str]:
    if type(a) is not type(b):
        return [f"{path}: {a!r} != {b!r}"]
    if isinstance(a, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += differences(a.get(k), b.get(k), f"{path}.{k}") if k in a and k in b else [f"{path}.{k}: only on one side"]
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{path}: {len(a)} items != {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}[{i}]")]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["save", "compare"])
    parser.add_argument("file")
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    items = answers()
    taken = {}
    for i, item in enumerate(items, 1):
        t = time.perf_counter()
        taken[item["name"]] = report(url, item)
        print(f"{i:2d}/{len(items)} {item['name'][:48]:48s} {time.perf_counter() - t:5.1f}s {taken[item['name']].get('error', '')}", flush=True)
    path = Path(args.file)
    if args.mode == "save":
        path.write_text(json.dumps(taken, ensure_ascii=False), encoding="utf-8")
        print(f"saved {len(taken)} reports to {path}")
        return
    before = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for name, now in taken.items():
        found = differences(before[name].get("report"), now.get("report")) if "report" in before.get(name, {}) else ["no report before"]
        if found:
            changed += 1
            print(f"DIFFERENT {name}: {len(found)} fields, first: {found[:3]}")
    speed = [(before[n].get("seconds") or 0, taken[n].get("seconds") or 0) for n in taken if n in before]
    print(f"{len(taken) - changed} of {len(taken)} reports identical; seconds before {sum(a for a, _ in speed):.1f}, now {sum(b for _, b in speed):.1f}")
    sys.exit(1 if changed else 0)


if __name__ == "__main__":
    main()
