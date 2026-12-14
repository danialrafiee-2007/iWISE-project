"""Run scripts/evaluate_faults.py on Kaggle, before and after (D-407). No GPU: the Guardian runs on the processor, as in the app.

The notebook (Kaggle/truth-guardian-four-faults*.ipynb, private) writes this file, kaggle_added_file.py and
kaggle_agent_tasks.py (D-395, D-404, whose downloads it uses) and the files under CHANGED, then runs it with PART in the
environment. Three copies of the project stand side by side: "before" (GitHub's at COMMIT), "after" (the changed files over
it), and "names" (after, but Fix-it proposes names as before), which runs the healings alone. Before and after are asked the
same cases at the same time, one whole Guardian each, so a run that ends early has still measured both on the same answers.
The cases are in the private dataset beside the notebook (cases*: evaluate_faults.py build).
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import kaggle_added_file as k
import kaggle_agent_tasks as guardian

COMMIT = "daf89a8"
BRAIN = "src/truth_guardian"
CHANGED = {name: BRAIN for name in ("correct.py", "heal.py", "mismatch.py", "multicheck.py", "pipeline.py", "quantities.py", "subject.py", "symbolic.py")}
CHANGED |= {"agentjudge.py": f"{BRAIN}/rag", "evaluate_faults.py": "scripts"}
PART, HOURS = os.environ.get("PART", "0/1"), 11.0
OUT = Path("/kaggle/working")


def copies() -> dict[str, Path]:
    """Three trees; the models, the packages and the hub's store are the first one's, linked."""
    trees = {"after": k.APP}
    for name in ("before", "names"):
        trees[name] = k.WORK / name
        shutil.copytree(k.APP, trees[name], symlinks=True, ignore=shutil.ignore_patterns(".venv", "models", "runtime", "data", ".git"))
        for big in ("models", "runtime", "data"):
            if (k.APP / big).exists():
                (trees[name] / big).symlink_to(k.APP / big)
    for path in CHANGED.items():
        file = f"{path[1]}/{path[0]}"
        old = subprocess.run(["git", "show", f"{COMMIT}:{file}"], cwd=k.APP, capture_output=True)
        if file == "scripts/evaluate_faults.py":
            continue
        if old.returncode:
            (trees["before"] / file).unlink()
        else:
            (trees["before"] / file).write_bytes(old.stdout)
        if path[0] == "correct.py":
            (trees["names"] / file).write_bytes(old.stdout)
    return trees


def ask(python: str, trees: dict[str, Path], names: list[str], options: list[str]) -> None:
    """The trees named, side by side; each writes its own rows, and goes on from them."""
    left = HOURS - (time.time() - k.START) / 3600
    running = {}
    for name in names:
        with open(k.WORK / f"{name}.log", "a") as f:
            command = [python, "scripts/evaluate_faults.py", "run", "--cases", str(k.WORK / "cases"), "--to", str(OUT / f"{name}.jsonl"), "--part", PART, "--hours", f"{left:.2f}", *options]
            running[name] = subprocess.Popen(command, cwd=trees[name], env=guardian.environment(4 // len(names)), stdout=f, stderr=subprocess.STDOUT)
    while any(p.poll() is None for p in running.values()):
        time.sleep(300)
        k.log(asking=options, rows={n: sum(1 for _ in open(OUT / f"{n}.jsonl")) if (OUT / f"{n}.jsonl").exists() else 0 for n in names}, free_gb=k.free_memory())
    for name, p in running.items():
        print(name, "ended", p.returncode, (k.WORK / f"{name}.log").read_text(errors="replace")[-1200:], flush=True)
        if p.returncode:
            raise SystemExit(f"{name} failed")


def main() -> None:
    k.COMMIT, k.CHANGED = COMMIT, CHANGED
    k.PARTS.mkdir(parents=True, exist_ok=True)
    python = k.project()
    k.data(python)
    guardian.models(python)
    trees = copies()
    shutil.copy(next(p for p in glob.glob("/kaggle/input/**/cases*", recursive=True) if Path(p).is_file()), k.WORK / "cases")
    ask(python, trees, ["before", "after"], ["--sets", "units", "signs", "heal"])
    ask(python, trees, ["names"], ["--sets", "heal"])
    tell = lambda: print(k.sh([python, "scripts/evaluate_faults.py", "tell", "--before", str(OUT / "before.jsonl"), "--after", str(OUT / "after.jsonl")], cwd=k.APP, env=guardian.environment(2)), flush=True)
    tell()
    ask(python, trees, ["before", "after"], ["--sets", "kept"])
    tell()
    shutil.copy(k.APP / "eval/results/faults_20261213.json", OUT / "faults.json")
    failed = [json.loads(line)["error"] for line in open(OUT / "after.jsonl") if '"failed"' in line]
    k.log(step="over", failed=len(failed), first=failed[:3])


if __name__ == "__main__":
    sys.exit(main())
