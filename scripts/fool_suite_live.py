"""Fool the Guardian's suite checked by today's Guardian, as the game checks a trick (D-321).

The suite (data/processed/perturb_dev.jsonl, development data, never trained on) holds 60 grounded answers left as
they are and 701 copies with one lie slipped in by one of the twenty tricks (perturb.py; 372 of the first eight, 329
of the twelve of D-337), each with the exact words changed. Every one is
sent to the running app's /api/analyze with its own sources and question, and scored as /api/fool/check scores a
try: caught when the answer's risk reaches its line, placed when a claim over the changed words is not supported, and
cautioned when such a claim carries a caution. An answer left as it is that the Guardian flags is a false alarm.

Each answer's result is kept as it comes (eval/results/fool_suite_rows.jsonl), so a stopped run goes on where it was.
Output: eval/results/fool_suite_today.json, which the page's cards read (web/metrics.py). No locked set is read.

    python scripts/fool_suite_live.py [--url http://127.0.0.1:8765]
"""

import argparse
import json
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path

from sklearn.metrics import roc_auc_score

from truth_guardian.perturb import KINDS
from truth_guardian.schema import read_jsonl

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "data" / "processed" / "perturb_dev.jsonl"
ROWS = ROOT / "eval" / "results" / "fool_suite_rows.jsonl"
OUT = ROOT / "eval" / "results" / "fool_suite_today.json"


def ready(url: str, wait: float = 900) -> dict:
    end = time.monotonic() + wait
    while True:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=10) as r:
                info = json.loads(r.read())
            if info.get("state") == "ready":
                return info
        except OSError:
            pass
        if time.monotonic() > end:
            raise SystemExit(f"the app at {url} was not ready in {wait:.0f}s")
        time.sleep(3)


def check(url: str, s) -> dict:
    task = s.meta.task if s.meta.task in ("qa", "summary", "data2text") else "other"
    body = {"answer": s.answer, "sources": [d.text for d in s.documents if d.source != "question"], "question": s.question, "task": task}
    req = urllib.request.Request(f"{url}/api/analyze", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=600)
    except urllib.error.HTTPError as e:
        # An answer the app does not read at all (422: its routing, e.g. a Yelp record's street names taken for another
        # language than the answer's) is no try the game could score: it is kept as refused and left out of the figures.
        if e.code == 422:
            return {"refused": json.loads(e.read() or b"{}").get("detail")}
        raise
    with r:
        for line in r:
            event = json.loads(line)
            if event.get("type") == "result":
                return event
            if event.get("type") == "error":
                raise RuntimeError(event.get("message"))
    raise RuntimeError("no result")


def scored(s, result: dict) -> dict:
    report = result["report"]
    kind = s.id.split("-")[1]
    row = {"id": s.id, "kind": kind, "risk": report["risk"], "line": report["response_threshold"], "seconds": result.get("seconds"),
           "caught": report["risk"] >= report["response_threshold"], "model_version": report.get("model_version")}
    if kind == "control":
        row["cautioned"] = any(c.get("cautions") for c in report["claims"])
        return row
    span = s.labels.spans[0]
    start, end = span.start, max(span.end, span.start + 1)
    hit = [c for c in report["claims"] if c["start"] < end and start < c["end"]]
    row["located"] = any(c["status"] != "supported" for c in hit)
    row["cautioned"] = any(c.get("cautions") for c in hit)
    row["original"] = (span.note or "").removeprefix("Original: ")
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    url = parser.parse_args().url.rstrip("/")
    info = ready(url)
    suite = list(read_jsonl(SUITE))
    done = {}
    # A row is today's when one of this app's models checked it: an answer the app sends to its multilingual or its
    # short-sources model carries that model's version (D-337), and was checked again at every run before.
    models = {info.get(k) for k in ("model_version", "multilingual_version", "short_sources_model_version", "persian_version")} - {None}
    if ROWS.exists():
        for line in ROWS.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("model_version") in models:
                done[row["id"]] = row
    print(f"the app is ready: {info.get('model_version')}; {len(done)} of {len(suite)} already checked", flush=True)
    with ROWS.open("a", encoding="utf-8", newline="\n") as f:
        for i, s in enumerate(suite, 1):
            if s.id in done:
                continue
            result = check(url, s)
            row = scored(s, result) if "refused" not in result else {
                "id": s.id, "kind": s.id.split("-")[1], "refused": result["refused"], "model_version": info.get("model_version")}
            done[s.id] = row
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            if i % 20 == 0:
                print(f"{len(done)}/{len(suite)}", flush=True)
    refused = [done[s.id] for s in suite if done[s.id].get("refused")]
    rows = [done[s.id] for s in suite if not done[s.id].get("refused")]
    controls = [r for r in rows if r["kind"] == "control"]
    control_risks = [r["risk"] for r in controls]
    by = defaultdict(list)
    for r in rows:
        if r["kind"] != "control":
            by[r["kind"]].append(r)

    def tally(items: list[dict]) -> dict:
        risks = [r["risk"] for r in items]
        return {"n": len(items), "detected": sum(r["caught"] for r in items) / len(items), "located": sum(r["located"] for r in items) / len(items),
                "cautioned": sum(r["cautioned"] for r in items) / len(items),
                "auroc_vs_controls": float(roc_auc_score([1] * len(risks) + [0] * len(control_risks), risks + control_risks))}

    out = {
        "how": "each answer of the suite checked by the running app (/api/analyze), scored as /api/fool/check scores a try",
        "model_version": info.get("model_version"), "measured": date.today().isoformat(), "answers": len(rows), "edits": len(rows) - len(controls),
        "controls": len(controls),
        "refused": {r["id"]: (r["refused"] or {}).get("code") if isinstance(r["refused"], dict) else r["refused"] for r in refused},
        "control_false_alarm_rate": sum(r["caught"] for r in controls) / len(controls),
        "control_caution_rate": sum(r["cautioned"] for r in controls) / len(controls),
        "mean_seconds": sum(r["seconds"] or 0 for r in rows) / len(rows),
        "by_edit": {k: tally(by[k]) for k in KINDS if by[k]},
        # Five name edits of the suite replaced a common word the name finder took for a name ("polish", "scan"); the trick
        # no longer does (D-321). The name trick's figures without them:
        "entity_names_only": tally([r for r in by["entity"] if r["original"][:1].isupper()]) if by["entity"] else None,
    }
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"controls flagged {out['control_false_alarm_rate']:.2f}, cautioned {out['control_caution_rate']:.2f}; mean {out['mean_seconds']:.1f}s"
          f"; {len(refused)} not read by the app: {', '.join(out['refused']) or 'none'}")
    for k, m in out["by_edit"].items():
        print(f"  {k:11s} n={m['n']:3d}  caught {m['detected']:.2f}  placed {m['located']:.2f}  cautioned {m['cautioned']:.2f}  AUROC {m['auroc_vs_controls']:.3f}")
    if out["entity_names_only"]:
        m = out["entity_names_only"]
        print(f"  entity (names only) n={m['n']}  caught {m['detected']:.2f}  placed {m['located']:.2f}")
    print(f"saved {OUT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
