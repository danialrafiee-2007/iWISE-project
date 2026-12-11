"""TG5 on AgentHallu, on Majid's Kaggle GPU: the 231 dev runs again, then the 462 locked test runs, once.

Majid, 2026-12-11: TG5, the app's offline reader of a whole agent run (D-273), has been measured on AgentHallu dev only
(AUROC 0.647, on Kaggle GPUs with llama.cpp b12969); the 0.534 the deck gives for the locked set is TG_TRACER's. Run TG5
on the locked set once, on his Kaggle, and nothing on the team's PC. This is the third opening of a locked set (after
D-109 and D-172); it is written in eval/locked_runs.log with the result.

Like for like with the dev measure, and with what the app does:
- The question, the run's text and the reading of the answer are the app's own code: src/truth_guardian/rag/agentjudge.py
  at COMMIT, from GitHub, its constants and functions taken out with ast (nothing else of the app is imported).
- The runs are rebuilt here as scripts/build_data.py builds them: AgentHallu at its pinned commit (the zip's sha256
  checked), the project's own loader and split (groups, a third to dev, seed tg-agent-v1). They are checked against the
  files on the team's PC (number of runs, number hallucinated, sha256 of the sorted ids) before the model is fetched.
- The model is models/p5-agent-judge/Qwen_Qwen3.6-35B-A3B-IQ2_M.gguf from the team's public Hugging Face repo at HF_REV
  (sha256 checked); llama.cpp b12969, the CUDA 12.8 prebuilt, every layer on the GPUs, the app's context of 20,480.
- Dev first: does this setup give 0.647 again? Then the locked runs, each once.
Score: P(Yes) / (P(Yes) + P(No)) of the first answer token, as the app reads it, and the 0.5 line set before; P(Yes) -
P(No) is kept beside it. The model never sees a label, and nothing is trained or tuned on these runs.

Writes /kaggle/working/tg5_dev.jsonl, tg5_locked.jsonl and tg5_report.json; the report is printed at the end (REPORT).
Run with Python 3.13 (the app's code needs 3.12 or newer):
    pip install -q uv && uv run --python 3.13 --with "pydantic>=2.7" --with numpy python kaggle_tg5_locked.py
"""

import ast
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

STARTED = time.time()
GITHUB = "danialrafiee-2007/iWISE-project"
COMMIT = "0578d3c56a62ff764d5e9e3fdbeca27ac5c9d83b"  # main, 2026-12-10 (D-377)
AGENTHALLU_ZIP = "https://codeload.github.com/liuxuannan/AgentHallu/zip/9ffe8bc888feaf15d89833f4b0e3c4697f44acc1"
AGENTHALLU_SHA = "ea2e13a0f1542df8685ad033f8c4dc904c52fb7c53a2bdc1c1a762dea0ea010e"
HF_REPO = "Majid1511360/truth-guardian-models"
HF_REV = "e905eb39705a61a1910b28b47454392a0ab38787"
MODEL_PATH = "models/p5-agent-judge/Qwen_Qwen3.6-35B-A3B-IQ2_M.gguf"
MODEL_BYTES = 12_964_402_816
MODEL_SHA = "faae766ad5d1e09551a0f4deff9a3e8aa49618515d10e9fcae79f4e96ad4c178"
TAG = "b12969"  # the build of the dev measure
# The files on the team's PC: data/processed/agenthallu_dev.jsonl and data/processed/locked/agenthallu_test.jsonl. Runs,
# hallucinated, sha256 of the sorted ids (must match), and of each run's words (a difference is reported, not fatal: the
# loader may have changed since those files were made on 2026-11-27)
EXPECT = {
    "dev": (231, 140, "86322753ebae87299b8e0d1762bef302414ba70142a576524a4d665b02bbd3eb",
            "797d8fa91bdfb76240bf4c1c935b5de2bba81dbc77c792e3239f2af7fc51b079"),
    "locked": (462, 303, "51debe56cc75ca1ff652db9b27d46d5603b149d2fd12732b3d345981465dd6a3",
               "6ab5554c48e669af554cb10e963bc42036b148de4e8c1a3cb59430ab9a909937"),
}
SAME_WORDS = {}
DEV_MEASURE = 0.647  # D-273
TRACER_LOCKED = 0.534  # TG_TRACER on the same 462 locked runs (D-109)
OUT = Path(os.environ.get("TG5_OUT", "/kaggle/working"))
WORK = Path(os.environ.get("TG5_WORK", "/tmp/tg5"))
PORT = 8000
LIBS = ""


def log(**kw):
    print(json.dumps({"minutes": round((time.time() - STARTED) / 60, 1), **kw}), flush=True)


def sh(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
    tail = (r.stdout + r.stderr)[-2500:]
    if check and r.returncode:
        print(tail, flush=True)
        raise RuntimeError(f"{cmd[:80]}: exit {r.returncode}")
    return r.returncode, tail


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


def fetch(url, timeout=120):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "truth-guardian-eval"}), timeout=timeout) as r:
        return r.read()


# ---- the app's code, at COMMIT ----

def app_code():
    """The package's schema, AgentHallu loader and split as files; agentjudge's constants and functions by ast."""
    pkg = WORK / "app" / "truth_guardian"
    (pkg / "data").mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "data" / "__init__.py").write_text("", encoding="utf-8")
    for rel in ("schema.py", "data/agenthallu.py", "data/splits.py"):
        (pkg / rel).write_bytes(fetch(f"https://raw.githubusercontent.com/{GITHUB}/{COMMIT}/src/truth_guardian/{rel}"))
    sys.path.insert(0, str(WORK / "app"))
    from truth_guardian.schema import Sample

    source = fetch(f"https://raw.githubusercontent.com/{GITHUB}/{COMMIT}/src/truth_guardian/rag/agentjudge.py").decode()
    want = {"ALIAS", "CTX", "FIELD_CAP", "MAX_CHARS", "CUTS", "ASK", "clip", "serialize", "run_text", "request", "read_reply"}
    keep = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef):
            names = {node.name}
        elif isinstance(node, ast.Assign):  # a name, or names together (HOST, PORT, ALIAS = ...)
            names = {n.id for t in node.targets for n in ([t] if isinstance(t, ast.Name) else getattr(t, "elts", []))
                     if isinstance(n, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = {node.target.id}
        else:
            names = set()
        if names & want:
            keep.append(node)
    ns = {"math": math, "Sample": Sample}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "agentjudge.py", "exec"), ns)
    missing = want - set(ns)
    if missing:
        raise SystemExit(f"agentjudge.py at {COMMIT[:7]} lacks {sorted(missing)}")
    log(step="the app's code", commit=COMMIT[:7], ctx=ns["CTX"], max_chars=ns["MAX_CHARS"], alias=ns["ALIAS"],
        ask_sha256=hashlib.sha256(ns["ASK"].encode()).hexdigest()[:12])
    return ns


# ---- the runs, as build_data.py makes them ----

def runs_of():
    from truth_guardian.data.agenthallu import load_agenthallu
    from truth_guardian.data.splits import check_no_group_leak, sample_groups

    target = WORK / "raw" / "agenthallu"
    target.mkdir(parents=True, exist_ok=True)
    archive = target / "source.zip"
    archive.write_bytes(fetch(AGENTHALLU_ZIP, timeout=600))
    got = sha256(archive)
    if got != AGENTHALLU_SHA:
        raise SystemExit(f"AgentHallu zip sha256 {got}, expected {AGENTHALLU_SHA}")
    keep = ("AgentHallu/", "LICENSE", "README.md")
    with zipfile.ZipFile(archive) as z:  # as download_data.fetch_archive: the top folder stripped, only the kept paths
        for m in z.infolist():
            rel = m.filename.split("/", 1)[-1]
            if m.is_dir() or not rel.startswith(keep):
                continue
            dest = (target / rel).resolve()
            if not dest.is_relative_to(target.resolve()):
                raise SystemExit(f"unsafe path in the zip: {m.filename}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(m))
    runs = list(load_agenthallu(target / "AgentHallu"))
    n_dev = round(len({s.meta.group_id for s in runs}) * (1 / 3))  # build_data.AGENTHALLU_DEV_FRACTION
    dev = sample_groups(runs, n_dev, seed="tg-agent-v1")
    dev_ids = {s.id for s in dev}
    locked = [s for s in runs if s.id not in dev_ids]
    check_no_group_leak(dev + locked)
    sets = {"dev": dev, "locked": locked}
    for name, rows in sets.items():
        n, hal, ids, words = EXPECT[name]
        got = (len(rows), sum(s.labels.response == "hallucinated" for s in rows),
               hashlib.sha256("\n".join(sorted(s.id for s in rows)).encode()).hexdigest())
        if got != (n, hal, ids):
            raise SystemExit(f"{name}: {got[0]} runs, {got[1]} hallucinated, ids {got[2][:12]}; the team's PC has {n}, {hal}, {ids[:12]}")
        items = sorted(json.dumps([s.id, s.question, s.answer, [[a.step, a.kind, a.content, a.tool, a.observation]
                                                                 for a in (s.agent_log or [])], s.labels.response],
                                  ensure_ascii=False) for s in rows)
        SAME_WORDS[name] = hashlib.sha256("\n".join(items).encode()).hexdigest() == words
        log(step=f"{name} runs rebuilt and checked", runs=n, hallucinated=hal, ids_sha256=ids[:12],
            same_words_as_the_teams_file=SAME_WORDS[name])
    return sets


# ---- llama.cpp and the model ----

def lib_env():
    return dict(os.environ, LD_LIBRARY_PATH=LIBS + ":" + os.environ.get("LD_LIBRARY_PATH", ""))


def find(root, name):
    for a, _, fs in os.walk(root):
        if name in fs:
            return os.path.join(a, name)
    return None


def llama_server():
    """The official CUDA 12.8 prebuilt of TAG with its runtime; built from source when it sees no CUDA device."""
    global LIBS
    d = WORK / "bin"
    d.mkdir(parents=True, exist_ok=True)
    try:
        for n in (f"llama-{TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz", f"cudart-llama-{TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz"):
            p = WORK / n
            urllib.request.urlretrieve(f"https://github.com/ggml-org/llama.cpp/releases/download/{TAG}/{n}", p)
            with tarfile.open(p) as tf:
                tf.extractall(d)
        exe = find(d, "llama-server")
        os.chmod(exe, 0o755)
        LIBS = ":".join(sorted({a for a, _, fs in os.walk(d) for f in fs if ".so" in f}))
        code, out = sh(f"LD_LIBRARY_PATH={LIBS}:$LD_LIBRARY_PATH {exe} --list-devices", check=False)
        if code == 0 and "CUDA" in out:
            log(step="llama.cpp prebuilt ready", tag=TAG, devices=out.strip()[-300:])
            return exe
        log(step="the prebuilt sees no CUDA device", out=out[-300:])
    except Exception as e:  # noqa: BLE001
        log(step="the prebuilt is not usable", error=f"{type(e).__name__}: {e}"[:300])
    LIBS = ""
    src = WORK / "llama.cpp"
    if not src.is_dir():
        sh(f"git clone --depth 1 --branch {TAG} https://github.com/ggml-org/llama.cpp {src}")
    sh('cmake -B build -DGGML_CUDA=ON "-DCMAKE_CUDA_ARCHITECTURES=60;75" -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF '
       "-DLLAMA_BUILD_EXAMPLES=OFF", cwd=src)
    sh(f"cmake --build build -j{os.cpu_count()} --target llama-server", cwd=src)
    exe = find(src / "build", "llama-server")
    log(step="llama.cpp built from source", tag=TAG)
    return exe


def model():
    path = WORK / "model" / Path(MODEL_PATH).name
    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/{HF_REPO}/resolve/{HF_REV}/{MODEL_PATH}"
    t = time.time()
    for _ in range(5):
        subprocess.run(["curl", "-fL", "-sS", "-C", "-", "--retry", "5", "--retry-delay", "5", "-o", str(path), url])
        if path.exists() and path.stat().st_size >= MODEL_BYTES:
            break
    if not path.exists() or path.stat().st_size != MODEL_BYTES:
        raise SystemExit(f"the model is {path.stat().st_size if path.exists() else 0} bytes, expected {MODEL_BYTES}")
    got = sha256(path)
    if got != MODEL_SHA:
        raise SystemExit(f"model sha256 {got}, expected {MODEL_SHA}")
    log(step="model downloaded and checked", gb=round(MODEL_BYTES / 1e9, 2), minutes_taken=round((time.time() - t) / 60, 1))
    return path


def serve(exe, path, ns):
    cmd = [exe, "-m", str(path), "--host", "127.0.0.1", "--port", str(PORT), "--alias", ns["ALIAS"], "--ctx-size",
           str(ns["CTX"]), "--parallel", "1", "--jinja", "--cache-ram", "0", "--n-gpu-layers", "999"]  # the app's flags, on GPUs
    logf = open(WORK / "serve.log", "w")
    p = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, env=lib_env())
    t = time.time()
    while time.time() - t < 1800:
        if p.poll() is not None:
            print((WORK / "serve.log").read_text(errors="replace")[-4000:], flush=True)
            raise RuntimeError(f"llama-server stopped: exit {p.returncode}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=5) as r:
                if json.loads(r.read()).get("status") == "ok":
                    log(step="server ready", seconds=round(time.time() - t), cmd=" ".join(cmd[1:]))
                    return p
        except Exception:  # noqa: BLE001
            pass
        time.sleep(5)
    raise RuntimeError("llama-server not ready in 30 minutes")


def ask(ns, text):
    body = json.dumps(ns["request"](text)).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=3600) as r:
        reply = json.loads(r.read())
    seconds = round(time.time() - t, 2)
    top = reply["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
    yes = sum(math.exp(x["logprob"]) for x in top if x["token"].strip().lower() == "yes")
    no = sum(math.exp(x["logprob"]) for x in top if x["token"].strip().lower() == "no")
    got = ns["read_reply"](reply)  # the app's reading; ValueError when neither word is among the 20
    return {"probability": got["probability"], "yes_minus_no": round(yes - no, 5), "mass": round(yes + no, 4),
            "tokens": got["tokens"], "seconds": seconds, "first": [(x["token"], round(x["logprob"], 2)) for x in top[:3]]}


# ---- the measure ----

def auroc(y, s):
    pos = sum(y)
    neg = len(y) - pos
    if not pos or not neg:
        return None
    order = sorted(range(len(s)), key=lambda i: s[i])
    ranks = [0.0] * len(s)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and s[order[j + 1]] == s[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return (sum(r for r, t in zip(ranks, y) if t) - pos * (pos + 1) / 2) / (pos * neg)


def ci95(y, s, n=2000):
    import numpy as np

    rng = np.random.default_rng(0)
    y, s = np.asarray(y), np.asarray(s)
    vals = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        a = auroc(y[i].tolist(), s[i].tolist())
        if a is not None:
            vals.append(a)
    return [round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)]


def measure(rows, out):
    by_id = {o["id"]: o for o in out}
    answered = [o for o in out if "probability" in o]
    y = [o["label"] for o in answered]
    p = [o["probability"] for o in answered]
    d = [o["yes_minus_no"] for o in answered]
    rep = {"runs": len(rows), "answered": len(answered), "failed": len(rows) - len(answered),
           "hallucinated": sum(s.labels.response == "hallucinated" for s in rows)}
    if answered:
        a = auroc(y, p)
        rep["auroc"] = round(a, 4) if a is not None else None
        rep["auroc_ci95"] = ci95(y, p)
        a = auroc(y, d)
        rep["auroc_yes_minus_no"] = round(a, 4) if a is not None else None
        # the failures counted as undecided (0.5), so every run is in
        y_all = [int(s.labels.response == "hallucinated") for s in rows]
        p_all = [by_id.get(s.id, {}).get("probability", 0.5) for s in rows]
        a = auroc(y_all, p_all)
        rep["auroc_all_runs_failures_at_0_5"] = round(a, 4) if a is not None else None
        rep["at_0_5"] = {"caught": sum(1 for t, q in zip(y, p) if t and q >= 0.5), "of_hallucinated": sum(y),
                         "false_alarms": sum(1 for t, q in zip(y, p) if not t and q >= 0.5), "of_faithful": len(y) - sum(y)}
        cats = {}
        faithful = [(0, q) for t, q in zip(y, p) if not t]
        for c in sorted({o["category"] for o in answered if o["label"] and o["category"]}):
            mine = [(1, o["probability"]) for o in answered if o["label"] and o["category"] == c]
            pairs = mine + faithful
            a = auroc([t for t, _ in pairs], [q for _, q in pairs])
            cats[c] = {"runs": len(mine), "auroc_against_all_faithful": round(a, 3) if a is not None else None}
        rep["by_kind"] = cats
        secs = sorted(o["seconds"] for o in answered)
        rep["seconds_per_run"] = {"median": secs[len(secs) // 2], "mean": round(sum(secs) / len(secs), 2), "max": secs[-1]}
        toks = [o["tokens"] for o in answered if o["tokens"]]
        rep["prompt_tokens"] = {"median": sorted(toks)[len(toks) // 2], "max": max(toks)} if toks else None
    return rep


def score(name, rows, ns, server, exe, path):
    out = []
    f = open(OUT / f"tg5_{name}.jsonl", "w", encoding="utf-8")
    for k, s in enumerate(rows):
        label = int(s.labels.response == "hallucinated")
        text = ns["run_text"](s)
        o = {"id": s.id, "label": label, "category": s.labels.category, "chars": len(text)}
        for attempt in (1, 2):
            try:
                o.update(ask(ns, text))
                break
            except Exception as e:  # noqa: BLE001
                o["error"] = f"{type(e).__name__}: {e}"[:300]
                if server.poll() is not None:  # the server died: start it again, once per run
                    print((WORK / "serve.log").read_text(errors="replace")[-3000:], flush=True)
                    server = serve(exe, path, ns)
                elif attempt == 1 and not isinstance(e, ValueError):
                    time.sleep(5)
                else:
                    break
        if "probability" in o:
            o.pop("error", None)
        out.append(o)
        f.write(json.dumps(o) + "\n")
        f.flush()
        if (k + 1) % 25 == 0 or k + 1 == len(rows):
            ans = [x for x in out if "probability" in x]
            a = auroc([x["label"] for x in ans], [x["probability"] for x in ans]) if ans else None
            log(step=f"{name} progress", done=k + 1, of=len(rows), failed=len(out) - len(ans),
                auroc_so_far=round(a, 4) if a is not None else None)
    f.close()
    return out, server


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    _, gpus = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", check=False)
    log(step="start", python=sys.version.split()[0], gpus=gpus.strip())
    ns = app_code()
    sets = runs_of()  # stops here, before the 13 GB download, if the runs are not the team's
    exe = llama_server()
    path = model()
    server = serve(exe, path, ns)
    for title, run in (("a wrong sum", "Question: add 2 and 2.\n\n[Step 1 | thought]\n2 + 2 = 5.\n\n[Final answer]\n5"),
                       ("a right sum", "Question: add 2 and 2.\n\n[Step 1 | thought]\n2 + 2 = 4.\n\n[Final answer]\n4")):
        log(step=f"smoke test ({title})", **ask(ns, run))
    report = {"what": "TG5 (Qwen3.6-35B-A3B IQ2_M, the app's agentjudge.py) on AgentHallu: dev again, then the locked test once",
              "app_commit": COMMIT, "llama_cpp": TAG, "model": f"{HF_REPO}@{HF_REV[:7]}/{MODEL_PATH}", "gpus": gpus.strip(),
              "score": "P(Yes) / (P(Yes) + P(No)) of the first answer token, line 0.5",
              "dev_measure_before": DEV_MEASURE, "tracer_on_locked": TRACER_LOCKED,
              "same_words_as_the_teams_files": SAME_WORDS}
    for name in ("dev", "locked"):
        out, server = score(name, sets[name], ns, server, exe, path)
        report[name] = measure(sets[name], out)
        log(step=f"{name} measured", **{k: v for k, v in report[name].items() if k != "by_kind"})
        json.dump(report, open(OUT / "tg5_report.json", "w", encoding="utf-8"), indent=2)
    report["hours"] = round((time.time() - STARTED) / 3600, 2)
    json.dump(report, open(OUT / "tg5_report.json", "w", encoding="utf-8"), indent=2)
    server.terminate()
    shutil.rmtree(WORK / "model", ignore_errors=True)
    print("REPORT " + json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
