"""Run scripts/evaluate_agent_tasks.py and scripts/evaluate_challenge_cases.py on Kaggle's two T4 GPUs (D-404).

The notebook Kaggle/truth-guardian-agent-tasks.ipynb (private) writes this file, kaggle_added_file.py (D-395, whose programs,
downloads and writers it uses) and the files under CHANGED, then runs it. The code is GitHub's at COMMIT with the app's locked
packages; the writer, the Guardian's models and the encyclopedia come from the project's public Hugging Face store at HF_REV.
WORKERS agents run side by side, each with a llama-server of its own on a GPU; every answer is checked by one of two whole
Guardians on the processor, as the app checks it (the app's one Guardian is too slow for so many, and more do not fit in
Kaggle's 30 GB). What is found, answered and judged is the app's; the seconds are not.

Then the five harder cases the competition names (benchmark/challenge_cases.json, TG-Bench) go through the same Guardian.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import kaggle_added_file as k

COMMIT = "3da6eda"
CHANGED = {"evaluate_agent_tasks.py": "scripts", "agent_steps.json": "eval", "agent.py": k.RAG, "answer.py": k.RAG, "questions.py": k.RAG, "sums.py": k.RAG, "tracer.py": "src/truth_guardian", "text.py": "src/truth_guardian"}
HF_REV = "11262df4b92f4ac31637c9c8551bf199122a2e30"
MODELS = [f"models/{name}/*" for name in ("fusion", "fusion-multilingual", "tracer", "profiles", "onnx", "detector", "p3", "p4", "p6", "p7")]
MODELS += ["runtime/hf/*", "runtime/multimodal/MODEL_MANIFEST.json", "runtime/multimodal/mdeberta-v3-base-mnli-xnli/*"]
GUARDIANS = [8300, 8301]
JOBS = [
    ("trial", ["--only", "1", "--half", "first"]),
    ("first half", ["--half", "first"]),
    ("second half", ["--half", "second"]),
    ("first half, encyclopedia", ["--half", "first", "--encyclopedia"]),
]


def models(python: str) -> None:
    code = f"from huggingface_hub import snapshot_download as d; d({k.HF_REPO!r}, revision={HF_REV!r}, local_dir='.', allow_patterns={MODELS!r})"
    k.sh([python, "-c", code], cwd=k.APP, env=dict(os.environ, HF_HOME=str(k.WORK / "hf-download"), HF_HUB_DISABLE_PROGRESS_BARS="1"))
    k.log(step="the Guardian's models ready", folders=sorted({p.parent.relative_to(k.APP / "models").as_posix() for p in (k.APP / "models").rglob("*") if p.is_file()}))


def environment(threads: int) -> dict:
    return dict(os.environ, PYTHONPATH="src:scripts", OMP_NUM_THREADS=str(threads), MKL_NUM_THREADS=str(threads), TG_PARALLEL_SIGNALS="0", TOKENIZERS_PARALLELISM="false",
                HF_HOME=str(k.APP / "runtime/hf"), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUNBUFFERED="1")


def guardians(python: str) -> list[subprocess.Popen]:
    """Two whole Guardians, each on its port; one after the other, for loading takes more memory than staying loaded."""
    up = []
    for port in GUARDIANS:
        path = k.WORK / f"guardian-{port}.log"
        with open(path, "w") as f:
            up.append(subprocess.Popen([python, k.SCRIPT, "--serve", str(port)], cwd=k.APP, env=environment(2), stdout=f, stderr=subprocess.STDOUT))
        until = time.time() + 1200
        while "serving" not in (said := path.read_text(errors="replace")):
            if up[-1].poll() is not None or time.time() > until:
                raise SystemExit(f"the Guardian on {port} is not up:\n{said[-3000:]}")
            time.sleep(1)
        k.log(step="a Guardian is ready", port=port, free_gb=k.free_memory(), seconds=round(time.time() - until + 1200))
    print(said, flush=True)  # which models it loaded, one line each
    return up


def cases(python: str) -> None:
    with open(k.WORK / "cases.log", "w") as f:
        ended = subprocess.run([python, "scripts/evaluate_challenge_cases.py"], cwd=k.APP, env=environment(4), stdout=f, stderr=subprocess.STDOUT).returncode
    print((k.WORK / "cases.log").read_text(errors="replace")[-6000:], flush=True)
    if ended == 0:
        shutil.copy(k.APP / "eval/results/challenge_cases.json", k.OUT.parent / "challenge_cases.json")
    k.log(step="the challenge cases are over", code=ended)


def settle() -> None:
    """kaggle_added_file's names, for these runs."""
    k.COMMIT, k.CHANGED, k.HF_REV, k.JOBS, k.WORKERS = COMMIT, CHANGED, HF_REV, JOBS, int(os.environ.get("TG_WORKERS", "4"))
    k.SCRIPT, k.OPTIONS = "scripts/evaluate_agent_tasks.py", ["--guardians", *map(str, GUARDIANS)]
    k.OUT = Path("/kaggle/working/agent_steps.json")


def main() -> None:
    settle()
    k.PARTS.mkdir(parents=True, exist_ok=True)
    python = k.project()
    exe, its = k.programs()
    k.data(python)
    k.store()
    models(python)
    print(k.sh([python, k.SCRIPT, "--folder", str(k.WORK / "shelf"), "--shelf-only"], cwd=k.APP, env=environment(4)), flush=True)
    for n in range(k.WORKERS):
        shutil.copytree(k.WORK / "shelf", k.WORK / f"shelf-{n}")
    writers, up = k.Writers(exe, its, k.WORKERS), []
    try:
        writers.start()
        up = guardians(python)
        k.log(step="writers and Guardians ready", workers=k.WORKERS, free_gb=k.free_memory())
        k.run(python, JOBS[:1], 60, writers)
        tried = k.rows_of("trial")
        for r in tried:
            print(json.dumps({key: r[key] for key in ("language", "kind", "task", "gold", "text", "status", "outcome", "verdict", "found", "tools", "turns", "seconds", "error")}, ensure_ascii=False)[:600])
        k.log(step="trial over", done=k.told({"trial": tried}), free_gb=k.free_memory(), minutes_to_come=round(sum(r["seconds"] for r in tried) / len(tried) * 438 / k.WORKERS / 60))
        k.must_go_well({"trial": tried * 10})  # ten tasks: more than one failure is too many
        if k.run(python, JOBS[1:], 300, writers):
            k.log(step="over", done=k.told(k.keep()), writers_stopped=writers.stopped)
    finally:
        writers.stop()
        for process in up:
            process.terminate()
            process.wait()
    cases(python)


if __name__ == "__main__":
    sys.exit(main())
