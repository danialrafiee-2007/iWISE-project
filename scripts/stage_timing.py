"""Where a check's time goes: each stage of the Guardian's check, timed on the same 20 RAGTruth dev answers as
scripts/benchmark_speed.py (one per source group, after the first, which only warms up), through the running app.

The app's /api/analyze streams the name of each stage as it starts with the seconds since the check began; a stage's
time is the gap to the next one, the last one's the gap to the end. Running through the app, it times the check the
person gets (the engine's routing, its fusion model for short sources, its guarantee and triage) without loading a
second copy of the models, which this computer's memory does not hold beside the app. No locked set is read.

    python scripts/stage_timing.py [--url http://127.0.0.1:8765]

Output: eval/results/stage_timing.json (per answer and per stage: mean, median, share of the total).
"""

import argparse
import json
import statistics
import time
import urllib.request
from pathlib import Path

from truth_guardian.schema import read_jsonl

ROOT = Path(__file__).resolve().parents[1]
ANSWERS = 20


def chosen(skip: int = 0) -> list:
    """The first answer of each source group, after skipping some groups: the app keeps its models' outputs for texts
    it has seen (models.py), so a second run on the same answers times a repeat, not a fresh check."""
    seen, out = set(), []
    for s in read_jsonl(ROOT / "data/processed/ragtruth_dev.jsonl"):
        if s.meta.group_id not in seen:
            seen.add(s.meta.group_id)
            out.append(s)
        if len(out) > skip + ANSWERS:
            break
    return out[skip:]


def timed(url: str, sample) -> dict:
    body = {"answer": sample.answer, "sources": [d.text for d in sample.documents], "question": sample.question,
            "task": sample.meta.task if sample.meta.task in ("qa", "summary", "data2text") else "other"}
    request = urllib.request.Request(f"{url}/api/analyze", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
    stages, result, started = [], None, time.perf_counter()
    with urllib.request.urlopen(request, timeout=600) as response:
        for line in response:
            event = json.loads(line)
            if event.get("type") == "stage":
                stages.append((event["stage"], float(event["t"])))
            elif event.get("type") == "result":
                result = event
            elif event.get("type") == "error":
                raise RuntimeError(event)
    wall = time.perf_counter() - started
    total = float(result["data"]["seconds"]) if result and "data" in result else float(result.get("seconds", wall)) if result else wall
    times = {}
    for k, (name, t) in enumerate(stages):
        end = stages[k + 1][1] if k + 1 < len(stages) else total
        times[name] = times.get(name, 0.0) + max(0.0, end - t)
    first = stages[0][1] if stages else total
    if first > 0:
        times = {"before the first stage": first, **times}
    report = (result or {}).get("data", result or {}).get("report", {})
    return {"id": sample.id, "seconds": total, "wall": wall, "sentences": len(report.get("sentences") or report.get("claims") or []),
            "words": len(sample.answer.split()), "source_words": sum(len(d.text.split()) for d in sample.documents),
            "verdict": report.get("verdict"), "risk": report.get("risk"), "stages": times}


def ready(url: str, wait: float = 600) -> dict:
    """The app's health once its models are loaded (it may still be starting)."""
    end = time.monotonic() + wait
    while True:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=10) as response:
                info = json.loads(response.read())
            if info.get("state") == "ready":
                return info
        except OSError:
            pass
        if time.monotonic() > end:
            raise SystemExit(f"the app at {url} was not ready in {wait:.0f}s")
        time.sleep(3)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--skip", type=int, default=0, help="source groups to skip (answers the app has not seen yet)")
    parser.add_argument("--out", default="stage_timing.json")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    info = ready(url)
    print(f"the app is ready: model {info.get('model_version')}", flush=True)
    samples = chosen(args.skip)
    timed(url, samples[0])  # the first only warms up, as in benchmark_speed.py
    rows = []
    for s in samples[1 : ANSWERS + 1]:
        rows.append(timed(url, s))
        print(f"{s.id}: {rows[-1]['seconds']:.2f}s  " + "  ".join(f"{k} {v:.2f}" for k, v in rows[-1]["stages"].items()), flush=True)
    names = []
    for r in rows:
        names += [n for n in r["stages"] if n not in names]
    total = sum(r["seconds"] for r in rows)
    per_stage = {n: {"mean": statistics.mean(r["stages"].get(n, 0.0) for r in rows),
                     "median": statistics.median(r["stages"].get(n, 0.0) for r in rows),
                     "share": sum(r["stages"].get(n, 0.0) for r in rows) / total} for n in names}
    out = {"url": url, "skip": args.skip, "answers": len(rows), "seconds": {"mean": total / len(rows), "median": statistics.median(r["seconds"] for r in rows),
           "max": max(r["seconds"] for r in rows)}, "per_stage": per_stage, "rows": rows}
    path = ROOT / "eval" / "results" / args.out
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"mean {out['seconds']['mean']:.2f}s, median {out['seconds']['median']:.2f}s; by share of the time:")
    for n, v in sorted(per_stage.items(), key=lambda kv: -kv[1]["share"]):
        print(f"  {n:24s} {v['share'] * 100:5.1f}%   mean {v['mean']:.2f}s   median {v['median']:.2f}s")
    print(f"saved {path.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
