"""Run scripts/evaluate_added_file.py on Kaggle's two T4 GPUs (D-395): the live agent before and after the change.

The notebook Kaggle/truth-guardian-added-file.ipynb (private) writes this file and those of CHANGED under NEW, then runs it. It takes
the project from GitHub at COMMIT with the app's own locked packages, the writer TG_IMAGE (M2), E5 and the offline
encyclopedia from the project's public Hugging Face store at HF_REV, XQuAD and PsiloQA from their own sources (sizes or
SHA-256 checked), and nothing else: no file, name or address of a person. WORKERS agents run side by side, each with a
llama-server of its own started with the app's flags (4,096 tokens, one slot), on a GPU in place of the processor. So what is
read is the app's, and what is answered is the app's before its check of the finished answer; the seconds are not: those are
measured on the owner's computer. One flag is not the app's:
--cache-ram 0. By itself llama-server keeps up to 8 GB of old prompts in the computer's memory to save time; eight of them at
once filled Kaggle's 30 GB, the system stopped them one after another, and version 1 of the notebook (13 December) was cancelled
for it. memory() measures that at the start. A server that stops is now started again and its task done again, and the run ends
by itself when too many runs fail. Version 2 got an older system image from Kaggle (Ubuntu 22.04's C library), on which
llama.cpp's build does not open; the writer then starts with Ubuntu 24.04's own system libraries (UBUNTU), beside the machine's.
Version 3 gave eval/results/added_file_20261212.json, with the project at e2d869b and the files as they were before the last
mends (D-395 says which of the tasks read other parts since).

Three versions of the same 1,363 tasks, with the encyclopedia as the page has it:
    after        the changed agent, given the file
    before       the agent as it was at COMMIT, given the file
    page before  the same, not given the file when a task is written: what the page did (1,348: the 15 with no task are as "before")
then, without the encyclopedia, the questions no file answers: the right reply there is that the documents do not say.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

GITHUB, COMMIT = "danialrafiee-2007/iWISE-project", "c415d4e"  # D-402, the last before the change
HF_REPO, HF_REV = "Majid1511360/truth-guardian-models", "e905eb39705a61a1910b28b47454392a0ab38787"
TAG = "b12969"
KIWIX = "https://download.kiwix.org/release/kiwix-tools/kiwix-tools_linux-x86_64-3.8.1.tar.gz"
KIWIX_MD5 = "ab0e372a814fde612ed79fd2a0b82d5a"  # kiwix.org publishes no other sum beside it
UBUNTU = {  # Ubuntu 24.04's C and C++ libraries, from its release archive, for a machine with older ones: SHA-256 as its index lists
    "glibc/libc6_2.39-0ubuntu8": "af36c7ac770770fe3d3c10e85d6bc538e76e57570ba7db7d397fb9f654783ef3",
    "gcc-14/libstdc++6_14-20240412-0ubuntu1": "4863e880d6ee538e4734c430c5579c1ac933b88a42c25bc9980d0f148c54b21e",
    "gcc-14/libgcc-s1_14-20240412-0ubuntu1": "a39efdcaa2245f026dc3254ce14fcff255fc430a17064632b6ba7c5da974a912",
    "gcc-14/libgomp1_14-20240412-0ubuntu1": "cc2ca1193d2c11d7383bdb03dd333cc621d128237b82dafeb8d7f2bd8302f3dd",
}
M2 = "models/m2/Qwen3VL-2B-Instruct-TG-M2-lm_vision-Q4_K_M.gguf"
STORE = {  # path in the store and in the project: SHA-256, or None where the store keeps the file in git itself
    M2: "fd7b9f709e4f6e4704e7a2e3176515a037bf56e2e9ef742b983573f2f6c31364",
    "runtime/encyclopedia/wikipedia_en_top_nopic_2026-09.zim": "8369b95b6b2179051b56ebed0d43fd3646020d03367eb03d7fc34d84090c501b",
    "runtime/encyclopedia/wikipedia_en_all_mini_2026-09.zim": "350d8956ee3d7abe2839c464c3a983f93d6934a16c7f04b10715b49439dfd349",
    "runtime/multimodal/multilingual-e5-small/model.safetensors": "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477",
    "runtime/multimodal/multilingual-e5-small/sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
    "runtime/multimodal/multilingual-e5-small/tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    **{f"runtime/multimodal/multilingual-e5-small/{name}": None for name in ("config.json", "modules.json", "sentence_bert_config.json", "special_tokens_map.json", "tokenizer_config.json", "1_Pooling/config.json", "README.md")},
}
NEW = Path("/kaggle/working/new")
RAG = "src/truth_guardian/rag"
CHANGED = {"agent.py": RAG, "answer.py": RAG, "chunks.py": RAG, "library.py": RAG, "evaluate_added_file.py": "scripts"}  # the files under NEW and their folders
OUT = Path("/kaggle/working/added_file.json")
WORK, APP = Path("/tmp/added"), Path("/tmp/added/app")
PARTS = WORK / "parts"
WORKERS = int(os.environ.get("TG_WORKERS", "6"))
FIRST_PORT = 8100
HOURS = 11.2  # Kaggle stops a run at 12 hours; before that this one stops by itself and keeps what it has measured
MOST_FAILED, OF_AT_LEAST = 0.10, 40  # more than this share of so many runs: something is wrong with the run, not the agent
SCRIPT, OPTIONS = "scripts/evaluate_added_file.py", []  # what each worker runs, and what every job is given
OLD = WORK / "old_agent.py"
BEFORE, OLD_PAGE = ["--agent", str(OLD)], ["--agent", str(OLD), "--task-alone"]
JOBS = [
    ("trial after", ["--encyclopedia", "--only", "1"]),
    ("trial before", ["--encyclopedia", "--only", "1", *BEFORE]),
    ("after", ["--encyclopedia"]),
    ("before", ["--encyclopedia", *BEFORE]),
    ("page before", ["--encyclopedia", *OLD_PAGE]),
    ("after, no encyclopedia", ["--kinds", "in no file"]),
    ("before, no encyclopedia", ["--kinds", "in no file", *BEFORE]),
    ("page before, no encyclopedia", ["--kinds", "in no file", *OLD_PAGE]),
]
START = time.time()


def log(**fields) -> None:
    print(json.dumps({"minute": round((time.time() - START) / 60, 1), **fields}, ensure_ascii=False), flush=True)


def sh(command: list[str], **options) -> str:
    done = subprocess.run(command, capture_output=True, text=True, **options)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)[:200]}\n{(done.stdout + done.stderr)[-3000:]}")
    return done.stdout


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 22):
            h.update(block)
    return h.hexdigest()


def project() -> str:
    """The code at COMMIT with its locked packages, the changed files over it, and the agent as it was beside them."""
    sh(["git", "clone", "-q", f"https://github.com/{GITHUB}.git", str(APP)])
    sh(["git", "checkout", "-q", COMMIT], cwd=APP)
    shutil.copy(APP / "src/truth_guardian/rag/agent.py", OLD)
    for name, where in CHANGED.items():
        shutil.copy(NEW / name, APP / where / name)
    sh([sys.executable, "-m", "pip", "install", "-q", "uv"])
    environment = dict(os.environ, UV_CACHE_DIR=str(WORK / "uv"), UV_LINK_MODE="copy")
    sh(["uv", "sync", "--frozen", "--no-default-groups", "--group", "dev", "--python", "3.13"], cwd=APP, env=environment)
    sh(["uv", "pip", "install", "-q", "pillow==13.0.0"], cwd=APP, env=environment)
    log(step="project and packages ready", commit=COMMIT, changed=sh(["git", "diff", "--stat"], cwd=APP).strip().splitlines()[-1])
    return str(APP / ".venv/bin/python")


def data(python: str) -> None:
    code = """
import download_data as d
for dataset, url, sha in d.FILES:
    if dataset == "xquad" or url.endswith("/train-00000-of-00001.parquet"):
        d.fetch(dataset, url, sha)
for a in d.ARCHIVES:
    if a["dataset"].startswith("nltk_data"):
        d.fetch_archive(a["dataset"], a["url"], a["sha256"], a["keep"], a.get("strip_top", True))
"""
    print(sh([python, "-c", code], cwd=APP, env=dict(os.environ, PYTHONPATH="src:scripts")), flush=True)


def store() -> None:
    """The models and the encyclopedia, side by side; each checked."""
    failed = []

    def get(path: str, expected: str | None) -> None:
        target = APP / path
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{HF_REPO}/resolve/{HF_REV}/{path}"
        for _ in range(5):
            if subprocess.run(["curl", "-fL", "-sS", "-C", "-", "--retry", "5", "--retry-delay", "5", "-o", str(target), url]).returncode == 0:
                break
        if not target.is_file() or (expected and sha256(target) != expected):
            failed.append(path)

    threads = [threading.Thread(target=get, args=item) for item in STORE.items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if failed:
        raise SystemExit(f"not fetched whole: {failed}")
    log(step="models and encyclopedia ready", gb=round(sum((APP / p).stat().st_size for p in STORE) / 1e9, 1), free_gb=round(shutil.disk_usage("/tmp").free / 1e9))


def opened(exe: Path, devices, own) -> list[str]:
    """How the writer is started: by itself, or with libraries of its own where the machine's are too old for it."""
    command = [str(exe)]
    said = devices(command)
    if "GLIBC" in said:
        command = own(exe)
        log(step="the machine's system libraries are too old for the writer; it gets its own", said=said.strip().splitlines()[0][-120:])
        said = devices(command)
    if "CUDA" not in said:
        raise SystemExit(f"llama.cpp sees no GPU: {said[-800:]}")
    return command


def own_libraries(exe: Path, others: str) -> list[str]:
    """The writer through Ubuntu 24.04's loader, with that system's C and C++ libraries before the machine's. The loader lies
    beside the writer, for llama.cpp looks for its GPU part in the folder of the program that runs."""
    folder = WORK / "ubuntu"
    for name, expected in UBUNTU.items():
        package = WORK / f"{Path(name).name}.deb"
        sh(["curl", "-fL", "-sS", "--retry", "5", "-o", str(package), f"http://archive.ubuntu.com/ubuntu/pool/main/g/{name}_amd64.deb"])
        if sha256(package) != expected:
            raise SystemExit(f"{package.name} is not the file Ubuntu lists")
        sh(["dpkg-deb", "-x", str(package), str(folder)])
    libraries = next(p.parent for p in folder.rglob("libc.so.6"))
    loader = exe.parent / "ld-linux-x86-64.so.2"
    shutil.copy(libraries / loader.name, loader)
    loader.chmod(0o755)
    places = sorted({str(p.parent) for p in folder.rglob("lib*.so.*")})
    return [str(loader), "--library-path", ":".join([*places, others]), str(exe)]


def programs() -> tuple[list[str], dict]:
    """kiwix-serve in the project, and llama.cpp's CUDA build with its libraries."""
    archive = WORK / "kiwix.tar.gz"
    sh(["curl", "-fL", "-sS", "--retry", "5", "-o", str(archive), KIWIX])
    if hashlib.md5(archive.read_bytes()).hexdigest() != KIWIX_MD5:
        raise SystemExit("kiwix-tools is not the file kiwix.org lists")
    with tarfile.open(archive) as tf:
        tf.extractall(WORK / "kiwix", filter="data")
    serve = APP / "runtime/kiwix/kiwix-serve"
    serve.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(next((WORK / "kiwix").rglob("kiwix-serve")), serve)
    serve.chmod(0o755)
    folder = WORK / "llama"
    for name in (f"llama-{TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz", f"cudart-llama-{TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz"):
        sh(["curl", "-fL", "-sS", "--retry", "5", "-o", str(WORK / name), f"https://github.com/ggml-org/llama.cpp/releases/download/{TAG}/{name}"])
        with tarfile.open(WORK / name) as tf:
            tf.extractall(folder, filter="data")
    exe = next(folder.rglob("llama-server"))
    exe.chmod(0o755)
    libraries = ":".join(sorted({str(p.parent) for p in folder.rglob("*.so*")}))
    environment = dict(os.environ, LD_LIBRARY_PATH=libraries + ":" + os.environ.get("LD_LIBRARY_PATH", ""))

    def devices(command: list[str]) -> str:
        done = subprocess.run([*command, "--list-devices"], capture_output=True, text=True, env=environment)
        return done.stdout + done.stderr

    command = opened(exe, devices, lambda exe: own_libraries(exe, environment["LD_LIBRARY_PATH"]))
    log(step="programs ready", llama=TAG, kiwix=sh([str(serve), "--version"]).splitlines()[0])
    return command, environment


def command_of(exe: list[str], n: int) -> list[str]:
    """The app's flags (media/vision.py), and no old prompts kept in the computer's memory."""
    return [*exe, "-m", str(APP / M2), "--host", "127.0.0.1", "--port", str(FIRST_PORT + n), "--alias", "vision", "--ctx-size", "4096", "--threads", "1", "--n-gpu-layers", "999", "--parallel", "1", "--cache-ram", "0"]


def healthy(n: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{FIRST_PORT + n}/health", timeout=10) as r:
            return json.load(r).get("status") == "ok"
    except (OSError, ValueError):
        return False


def last_lines(n: int) -> str:
    return (WORK / f"writer-{n}.log").read_text(errors="replace")[-1200:]


class Writers:
    """One llama-server to a worker, in turn on the two GPUs; one that stops is told and started again."""

    def __init__(self, exe: list[str], environment: dict | None, count: int):
        self.exe, self.environment, self.up, self.stopped, self.over = exe, environment, [None] * count, 0, False

    def _launch(self, n: int) -> None:
        environment = dict(self.environment or os.environ, CUDA_VISIBLE_DEVICES=str(n % 2))
        with open(WORK / f"writer-{n}.log", "w") as f:
            self.up[n] = subprocess.Popen(command_of(self.exe, n), stdout=f, stderr=subprocess.STDOUT, env=environment)

    def start(self) -> None:
        for n in range(len(self.up)):
            self._launch(n)
        until = time.time() + 900
        for n, process in enumerate(self.up):
            while not healthy(n):
                if process.poll() is not None or time.time() > until:
                    raise SystemExit(f"writer {n} is not up:\n{last_lines(n)}")
                time.sleep(0.5)
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self) -> None:
        while not self.over:
            for n, process in enumerate(self.up):
                if process.poll() is not None and not self.over:
                    self.stopped += 1
                    log(step="a writer stopped", writer=n, code=process.returncode, free_gb=free_memory(), last_lines=last_lines(n))
                    self._launch(n)
            time.sleep(1)

    def stop(self) -> None:
        self.over = True
        for process in self.up:
            if process:
                process.terminate()


def free_memory() -> float | None:
    """GB of the computer's memory a program can still have."""
    try:
        return round(int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) / 1e6, 1)
    except OSError:
        return None


def memory(exe: list[str], environment: dict) -> None:
    """What broke version 1: the memory of one server after 0, 10, 20 and 30 prompts, as the app starts it and as here."""
    words = (APP / "README.md").read_text(encoding="utf-8").split()
    for name, left_out in (("as the app starts it", 2), ("with --cache-ram 0", 0)):
        command = command_of(exe, 0)
        with open(WORK / "writer-0.log", "w") as f:
            process = subprocess.Popen(command[: len(command) - left_out], stdout=f, stderr=subprocess.STDOUT, env=dict(environment, CUDA_VISIBLE_DEVICES="0"))
        used = lambda: round(int(re.search(r"RssAnon:\s+(\d+)", Path(f"/proc/{process.pid}/status").read_text())[1]) / 1e6, 2)
        try:
            until = time.time() + 300
            while not healthy(0):
                if process.poll() is not None or time.time() > until:
                    raise SystemExit(f"the first writer is not up:\n{last_lines(0)}")
                time.sleep(0.5)
            gb, tokens = [used()], 0
            for i in range(30):
                body = {"model": "vision", "max_tokens": 1, "messages": [{"role": "user", "content": f"{i} " + " ".join(words[i * 60 : i * 60 + 1600])[:7500]}]}
                request = urllib.request.Request(f"http://127.0.0.1:{FIRST_PORT}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=300) as r:
                    tokens = json.load(r)["usage"]["prompt_tokens"]
                if i % 10 == 9:
                    gb.append(used())
            log(step="memory of one writer", started=name, gb_after_0_10_20_30_prompts=gb, tokens_of_a_prompt=tokens)
        except (OSError, ValueError, KeyError, TypeError) as e:  # it only explains; the runs do not need it
            log(step="memory of one writer not measured", started=name, error=f"{type(e).__name__}: {e}")
        finally:
            process.terminate()
            process.wait()


def work(python: str, n: int, jobs: list, broken: list, children: dict) -> None:
    environment = dict(os.environ, PYTHONPATH="src:scripts", OMP_NUM_THREADS="1", TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="1")
    for name, options in jobs:
        command = [python, SCRIPT, "--name", name, "--folder", str(WORK / f"shelf-{n}"), "--part", f"{n}/{WORKERS}", "--server", f"http://127.0.0.1:{FIRST_PORT + n}", "--out", str(PARTS / f"{name}.{n}.json"), *OPTIONS, *options]
        with open(WORK / f"worker-{n}.log", "a") as f:
            children[n] = subprocess.Popen(command, cwd=APP, env=environment, stdout=f, stderr=subprocess.STDOUT)
            if children[n].wait():
                broken.append((name, n, (WORK / f"worker-{n}.log").read_text(errors="replace")[-2500:]))
                return


def rows_of(name: str) -> list[dict]:
    rows = []
    for path in PARTS.glob(f"{name}.*.json"):
        try:
            rows += json.loads(path.read_text(encoding="utf-8"))[name]["rows"]
        except ValueError:  # being written
            pass
    return sorted(rows, key=lambda r: r["n"])


def keep() -> dict[str, list[dict]]:
    """What has been measured so far, in the notebook's output."""
    kept = {name: rows for name, _ in JOBS if not name.startswith("trial") and (rows := rows_of(name))}
    OUT.write_text(json.dumps({name: {"rows": rows} for name, rows in kept.items()}, indent=1, ensure_ascii=False), encoding="utf-8")
    return kept


def must_go_well(measured: dict[str, list[dict]]) -> None:
    for name, rows in measured.items():
        failed = sum(r["status"] == "failed" for r in rows)
        if len(rows) >= OF_AT_LEAST and failed > MOST_FAILED * len(rows):
            raise SystemExit(f"{name}: {failed} of {len(rows)} runs failed: " + json.dumps(sorted({str(r.get("error"))[:200] for r in rows if r["status"] == "failed"})))


def told(measured: dict[str, list[dict]]) -> dict:
    """For the log: how many runs of each, how many failed, how many were done again, and the seconds of a run in the middle."""
    return {name: {"runs": len(rows), "failed": sum(r["status"] == "failed" for r in rows), "again": sum(r["again"] for r in rows), "median_seconds": sorted(r["seconds"] for r in rows)[len(rows) // 2]} for name, rows in measured.items()}


def run(python: str, jobs: list, every: int, writers: Writers) -> bool:
    """The jobs on all workers. False when the time was over first."""
    broken, children = [], {}
    threads = [threading.Thread(target=work, args=(python, n, jobs, broken, children), daemon=True) for n in range(WORKERS)]
    for t in threads:
        t.start()
    since = time.time()
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(2)
            if broken:
                raise SystemExit("\n\n".join(f"{name}, worker {n}:\n{tail}" for name, n, tail in broken[:3]))
            if time.time() - START > HOURS * 3600:
                log(step="the time is over", done=told(keep()))
                return False
            if time.time() - since >= every:
                measured = keep()
                log(done=told(measured), writers_stopped=writers.stopped, free_gb=free_memory())
                must_go_well(measured)
                since = time.time()
        return True
    finally:
        keep()
        for child in children.values():
            if child.poll() is None:
                child.terminate()


def main() -> None:
    PARTS.mkdir(parents=True, exist_ok=True)
    python = project()
    exe, environment = programs()  # first: whether the writer opens here is known before the large downloads
    data(python)
    store()
    memory(exe, environment)
    writers = Writers(exe, environment, WORKERS)
    writers.start()
    log(step="writers ready", workers=WORKERS, gpus=sh(["nvidia-smi", "--query-gpu=name,memory.used", "--format=csv,noheader"]).strip().splitlines(), free_gb=free_memory())
    print(sh([python, "scripts/evaluate_added_file.py", "--name", "shelf", "--folder", str(WORK / "shelf"), "--shelf-only"], cwd=APP, env=dict(os.environ, PYTHONPATH="src:scripts")), flush=True)
    for n in range(WORKERS):
        shutil.copytree(WORK / "shelf", WORK / f"shelf-{n}")
    log(step="shelf ready")
    began = time.time()
    try:
        run(python, JOBS[:2], 60, writers)
        tried = {name: rows_of(name) for name in ("trial after", "trial before")}
        for r in [r for rows in tried.values() for r in rows]:
            print(json.dumps({k: r[k] for k in ("language", "kind", "task", "gold", "text", "status", "error", "right", "seen", "parts", "fell_back", "turns", "seconds")}, ensure_ascii=False)[:420])
        seconds = [r["seconds"] for rows in tried.values() for r in rows]
        log(step="trial over", done=told(tried), writers_stopped=writers.stopped, free_gb=free_memory(), minutes=round((time.time() - began) / 60, 1),
            minutes_to_come=round(sum(seconds) / len(seconds) * (3 * 1363 + 3 * 152) / WORKERS / 60))
        must_go_well(tried)
        if run(python, JOBS[2:], 300, writers):
            log(step="over", done=told(keep()), writers_stopped=writers.stopped)
    finally:
        writers.stop()


if __name__ == "__main__":
    main()
