"""Truth Guardian training, TG3 (P3) round three, on Kaggle's two T4 GPUs (D-408).

Starts from TG3's shipped weights (the project's public Hugging Face store at HF_REV) and trains them on the new pairs
(scripts/kaggle_tg3_pairs.py) mixed with old train pairs, two ways (RUNS; the project took "gentle", the "firm" run was
cut off before its end). Then each trained model is averaged with the shipped one, weight by weight (0.25, 0.5, 0.75 of
the new), and every model scores the same pairs: RAGTruth dev's sentences and the flip suite (pairs), the new kinds kept
aside (new_dev) and HaluEval's development answers as the app reads them (app_dev). Nothing here is trained on a dev
row. Which model is better is told afterwards on the project's computer, through the frozen TG_FUSION.

Writes into /kaggle/working: scores.json.gz (each pair's score under each model), <run>/model.safetensors, report.json.
Inputs: the private datasets truth-guardian-p3-pairs and truth-guardian-tg3-round-three.
"""

import glob
import gzip
import json
import math
import os
import random
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

INPUT, OUT = os.environ.get("TG_INPUT", "/kaggle/input"), Path(os.environ.get("TG_OUT", "/kaggle/working"))
TRIAL = bool(os.environ.get("TG_TRIAL"))
HF_REPO, HF_REV = "Majid1511360/truth-guardian-models", "11262df4b92f4ac31637c9c8551bf199122a2e30"
ALL = {  # new, old: the share of each kind of pair
    "gentle": {"lr": 5e-6, "new": 0.4, "old": 1.0, "epochs": 1},
    "firm": {"lr": 1e-5, "new": 1.0, "old": 1.0, "epochs": 1},
    "broad": {"lr": 5e-6, "new": 1.0, "old": 1.0, "epochs": 1},
    "brief": {"lr": 1e-5, "new": 0.4, "old": 1.0, "epochs": 1},
}
RUNS = {name: ALL[name] for name in os.environ.get("TG_RUNS", "gentle firm").split()}
MIXES = (0.25, 0.5, 0.75, 1.0)
MAX_LENGTH, BATCH, EVAL_BATCH, SEED = 320, 32, 128, 0
STARTED = time.time()


def log(**fields) -> None:
    print(json.dumps({"minute": round((time.time() - STARTED) / 60, 1), **fields}), flush=True)


def read(pattern: str) -> list[dict]:
    rows = []
    for path in sorted(glob.glob(f"{INPUT}/**/{pattern}", recursive=True)):
        with open(path, "rb") as f:
            packed = f.read(2) == b"\x1f\x8b"
        with gzip.open(path, "rt", encoding="utf-8") if packed else open(path, encoding="utf-8") as f:
            rows += [json.loads(line) for line in f if line.strip()]
    if not rows:
        raise SystemExit(f"{pattern} is not among the inputs")
    return rows


def opened(pairs: list[dict], **fields) -> list[dict]:
    """A right sentence and a wrong one, each with its evidence."""
    out = []
    for r in pairs:
        out.append({"id": f"{r['id']}-0", "group": r["group"], "kind": f"{r['kind']}, right", "label": 0, "premise": r.get("premise_right") or r["premise"], "hypothesis": r["right"], **fields})
        out.append({"id": f"{r['id']}-1", "group": r["group"], "kind": r["kind"], "label": 1, "premise": r["premise"], "hypothesis": r["wrong"], **fields})
    return out


def encode(tokenizer, rows, device):
    enc = tokenizer([r["premise"] for r in rows], [r["hypothesis"] for r in rows], truncation="only_first", max_length=MAX_LENGTH, padding=True, return_tensors="pt")
    return {k: v.to(device) for k, v in enc.items()}


def score(model, tokenizer, rows, device) -> list[float]:
    import torch

    model.eval()
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]["premise"]) + len(rows[i]["hypothesis"]))
    out = [0.0] * len(rows)
    with torch.no_grad():
        for i in range(0, len(order), EVAL_BATCH):
            at = order[i : i + EVAL_BATCH]
            with torch.autocast(device_type=device, dtype=torch.float16, enabled=device == "cuda"):
                logits = model(**encode(tokenizer, [rows[j] for j in at], device)).logits
            for j, p in zip(at, torch.softmax(logits.float(), dim=-1)[:, 1].tolist()):
                out[j] = round(p, 5)
    return out


def one(name: str, base: str) -> None:
    """Train one run, and score it and its averages with the shipped weights."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    device = "cuda" if torch.cuda.is_available() else "cpu"
    run = RUNS[name]
    random.seed(SEED), torch.manual_seed(SEED)
    pairs, new = read("pairs*.jsonl*"), read("new_train*.jsonl*")
    new = opened(new[: int(len(new) * run["new"])])
    old = [r for r in pairs if r["split"] == "train"]
    asked = [r for r in pairs if r["split"] == "eval"] + opened(read("new_dev*.jsonl*"), set="new_dev") + read("app_dev*.jsonl*")
    random.Random(SEED).shuffle(old)
    fit = new + old[: int(len(old) * run["old"])]
    if TRIAL:
        fit, asked = fit[:8], asked[:8] + asked[-8:]
    random.Random(SEED + 1).shuffle(fit)
    tokenizer = AutoTokenizer.from_pretrained(base)
    load = lambda: AutoModelForSequenceClassification.from_pretrained(base).float().to(device)
    model = load()
    shipped = {k: v.detach().clone().cpu() for k, v in model.state_dict().items()}
    steps = run["epochs"] * math.ceil(len(fit) / BATCH)
    optimizer = torch.optim.AdamW(model.parameters(), lr=run["lr"], weight_decay=0.01)
    scheduler = get_linear_schedule_with_warmup(optimizer, int(0.06 * steps), steps)
    scaler = torch.amp.GradScaler(device, enabled=device == "cuda")
    model.train()
    step, losses = 0, []
    halt = OUT / f"{name}-halfway.safetensors"  # the weights every 1,000 steps: a session that was cut goes on from them, with Adam's averages begun again
    start = 0
    if halt.exists():
        from safetensors import safe_open

        with safe_open(halt, "pt") as f:
            start = int(f.metadata()["step"])
            model.load_state_dict({k: f.get_tensor(k).float() if shipped[k].is_floating_point() else f.get_tensor(k) for k in shipped})
        for _ in range(start):
            scheduler.step()
        step = start
    log(run=name, train=len(fit), new=len(new), steps=steps, asked=len(asked), start=start)
    for epoch in range(run["epochs"]):
        for i in range(0, len(fit), BATCH):
            if epoch * math.ceil(len(fit) / BATCH) + i // BATCH < start:
                continue
            rows = fit[i : i + BATCH]
            with torch.autocast(device_type=device, dtype=torch.float16, enabled=device == "cuda"):
                loss = torch.nn.functional.cross_entropy(model(**encode(tokenizer, rows, device)).logits.float(), torch.tensor([r["label"] for r in rows], device=device))
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad(set_to_none=True)
            scheduler.step()
            step += 1
            losses.append(loss.item())
            if step % 200 == 0 or step == steps:
                log(run=name, step=f"{step}/{steps}", loss=round(sum(losses[-200:]) / len(losses[-200:]), 4))
            if step % (2 if TRIAL else 1000) == 0 and step < steps:
                from safetensors.torch import save_file

                part = halt.with_suffix(".part")
                save_file({k: (v.half() if v.is_floating_point() else v).detach().cpu().contiguous() for k, v in model.state_dict().items()}, part, metadata={"step": str(step)})
                part.replace(halt)
    (OUT / name).mkdir(parents=True, exist_ok=True)
    trained = {k: v.detach().clone().cpu() for k, v in model.state_dict().items()}
    model.save_pretrained(OUT / name)
    tokenizer.save_pretrained(OUT / name)
    (OUT / name / "p3_manifest.json").write_text(json.dumps({"round_three_from": f"{HF_REPO}@{HF_REV}", **run, "train_rows": len(fit), "new_rows": len(new), "max_length": MAX_LENGTH, "batch": BATCH, "seed": SEED, "label_1": "not supported by the evidence"}, indent=2))
    found = {}
    for share in ((0.0,) if name == next(iter(RUNS)) else ()) + MIXES:
        model.load_state_dict({k: (1 - share) * shipped[k] + share * trained[k] if shipped[k].is_floating_point() else shipped[k] for k in shipped})
        found["shipped" if share == 0 else f"{name} {share}"] = score(model, tokenizer, asked, device)
        log(run=name, scored=share)
    (OUT / f"{name}.json").write_text(json.dumps({"rows": [[r["id"], r["set"], r.get("kind"), r.get("label"), r.get("group")] for r in asked], "scores": found}))


def auroc(rows: list[tuple[int, float]]) -> float | None:
    from sklearn.metrics import roc_auc_score

    y = [a for a, _ in rows]
    return round(float(roc_auc_score(y, [b for _, b in rows])), 4) if 0 < sum(y) < len(y) else None


def main() -> None:
    if len(sys.argv) == 3:
        return one(sys.argv[1], sys.argv[2])
    base = os.environ.get("TG_BASE")
    if not base:
        from huggingface_hub import snapshot_download

        base = str(Path(snapshot_download(HF_REPO, revision=HF_REV, allow_patterns=["models/p3/*"], local_dir="/tmp/shipped")) / "models/p3")
    gpus = subprocess.run("nvidia-smi -L | grep -c GPU", shell=True, capture_output=True, text=True).stdout.strip()
    at_once = max(1, int(gpus)) if gpus.isdigit() else 1
    log(gpus=gpus, runs=list(RUNS))
    left = [name for name in RUNS if not (OUT / f"{name}.json").exists()]  # a session that was cut goes on with the runs not yet done
    for first in range(0, len(left), at_once):  # each on a GPU of its own; with one GPU, one after the other
        running = [
            subprocess.Popen([sys.executable, "-u", __file__, name, base], env=dict(os.environ, CUDA_VISIBLE_DEVICES=str(i), TOKENIZERS_PARALLELISM="false"))
            for i, name in enumerate(left[first : first + at_once])
        ]
        if any([p.wait() for p in running]):
            raise SystemExit("a run failed")
    rows, scores = None, {}
    for name in RUNS:
        part = json.loads((OUT / f"{name}.json").read_text())
        rows = rows or part["rows"]
        assert rows == part["rows"]
        scores |= part["scores"]
        (OUT / f"{name}.json").unlink()
    with gzip.open(OUT / "scores.json.gz", "wt") as f:
        json.dump({"rows": rows, "scores": scores}, f)
    report = defaultdict(dict)
    for model, s in scores.items():
        for what in ("ragtruth_dev", "suite", "new_dev"):
            mine = [(r[3], v, r[2]) for r, v in zip(rows, s) if r[1] == what]
            report[model][what] = auroc([m[:2] for m in mine])
            report[model][f"{what}, right ones over 0.5"] = round(sum(v >= 0.5 for y, v, _ in mine if not y) / max(1, sum(not y for y, _, _ in mine)), 3)
            if what != "suite":
                for kind in sorted({k for y, _, k in mine if y}):
                    report[model][f"{what}: {kind}, caught at 0.5"] = round(sum(v >= 0.5 for y, v, k in mine if y and k == kind) / sum(1 for y, _, k in mine if y and k == kind), 3)
    (OUT / "report.json").write_text(json.dumps(report, indent=1))
    for line in report["shipped"]:
        print(f"{line:52}", *(report[m][line] for m in report), flush=True)
    print("models:", *report, sep=" | ")
    log(step="over")


if __name__ == "__main__":
    main()
