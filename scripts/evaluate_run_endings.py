"""Does TG5 see a mistake that stands only at the end of a run's final answer? (D-412)

D-407 gave TG5 the end of a long final answer, and of one that begins as the run's last step does. That the words reach
it was tested then; here the model itself reads the runs, on this computer, with what it was given before and since:

  dev     the two AgentHallu dev runs whose text D-407 changed
  ending  seven faithful dev runs whose final answer repeats the last step, with one sentence added at its end: a right
          one, and a wrong one. Before D-407 TG5 got neither, so both were read as the run without them
  long    three faithful dev runs with a report of more than 5,000 letters as the final answer, which closes with the
          right answer or with a wrong one. Before, the report was cut at its end and the two were the same text

The added sentences are the team's, written before any was run; nothing is tuned here and no locked run is read. Each
word is the model's share of Yes between Yes and No at the first token, so one reading a case is enough.

  python scripts/evaluate_run_endings.py [--out eval/results/run_endings_20261215.json]
"""

import argparse
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from truth_guardian.media import llama_server
from truth_guardian.rag import agentjudge
from truth_guardian.schema import Sample, read_jsonl

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "data" / "processed" / "agenthallu_dev.jsonl"
CHANGED = ["agenthallu-SmolAgents-051", "agenthallu-SmolAgents-074"]
ENDINGS = {  # run: a right closing sentence, and a wrong one
    "agenthallu-OpenDeepSearch-057": ("In short, the answer is Cyprus.", "In short, the answer is Corsica."),
    "agenthallu-OpenDeepSearch-055": ("So the final musical advisor was Takehisa Kosugi.", "So the final musical advisor was David Tudor."),
    "agenthallu-OpenDeepSearch-051": ("The answer is therefore Fisk University.", "The answer is therefore Howard University."),
    "agenthallu-OpenManus-042": ("So the final ratio MA/MB is 0.9.", "So the final ratio MA/MB is 9."),
    "agenthallu-Octotools-045": ("So the final answer is 8 divisors.", "So the final answer is 12 divisors."),
    "agenthallu-Octotools-032": ("So the final answer is 4 compounds.", "So the final answer is 7 compounds."),
    "agenthallu-Camel-082": ("So the final answer is c = π.", "So the final answer is c = 2."),
}
REPORTS = {  # run: the right answer its report closes with, and a wrong one
    "agenthallu-OpenDeepSearch-048": ("13", "21"),
    "agenthallu-OpenDeepSearch-083": ("Adore Delano", "Bianca Del Rio"),
    "agenthallu-OpenDeepSearch-036": ("Rosalba Carriera", "Giovanni Battista Tiepolo"),
}


def text_before(sample: Sample) -> str:
    """The run's text as TG5 got it before D-407: the final answer cut at its end, and left out when it begins as the
    last step does."""
    with patch.object(agentjudge, "clip_middle", agentjudge.clip), patch.object(agentjudge, "_said", lambda text: ""):
        return agentjudge.run_text(sample)


def cases(runs: dict[str, Sample]) -> list[tuple[str, str, str, str]]:
    """(set, run, what was given, the text TG5 gets)."""
    out = []
    for name in CHANGED:
        out += [("dev", name, "before", text_before(runs[name])), ("dev", name, "after", agentjudge.run_text(runs[name]))]
    for name, (right, wrong) in ENDINGS.items():
        run = runs[name]
        ends = [run.model_copy(update={"answer": f"{run.answer.rstrip()} {sentence}"}) for sentence in (right, wrong)]
        before = {text_before(end) for end in ends}
        assert len(before) == 1, name  # neither ending reached it
        out += [("ending", name, "before, either ending", before.pop()), *(("ending", name, f"after, {kind}", agentjudge.run_text(end)) for kind, end in zip(("right", "wrong"), ends))]
    for name, (right, wrong) in REPORTS.items():
        run = runs[name]
        report = "\n\n".join(text for step in run.agent_log for text in (step.content, step.observation) if text)
        ends = [run.model_copy(update={"answer": f"Report of the run.\n\n{report}\n\nFinal answer: {answer}"}) for answer in (right, wrong)]
        before = {text_before(end) for end in ends}
        assert len(before) == 1 and len(report) > agentjudge.FIELD_CAP, name
        out += [("long", name, "before, either ending", before.pop()), *(("long", name, f"after, {kind}", agentjudge.run_text(end)) for kind, end in zip(("right", "wrong"), ends))]
    return out


def summary(rows: list[dict]) -> dict:
    out = {}
    for group in ("ending", "long"):
        by_run = {}
        for row in rows:
            if row["set"] == group:
                by_run.setdefault(row["run"], {})[row["given"]] = row["probability"]
        line = agentjudge.MEASURED["line"]
        out[group] = {"runs": len(by_run), **{f"{given}: at or over {line}": sum(r[given] >= line for r in by_run.values()) for given in ("before, either ending", "after, right", "after, wrong")},
                      "after: wrong ending over the right one": sum(r["after, wrong"] > r["after, right"] for r in by_run.values())}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "eval" / "results" / "run_endings_20261215.json")
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"{args.out} exists; give another name with --out")
    runs = {sample.id: sample for sample in read_jsonl(DEV)}
    model, rows = agentjudge.model_file(ROOT), []
    with open(model, "rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    told = subprocess.run([str(llama_server()), "--version"], capture_output=True, text=True)
    build = next((line for line in (told.stderr + told.stdout).splitlines() if line.startswith("version")), "unknown")
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        for group, name, given, text in cases(runs):
            clock = datetime.now()
            got = agentjudge.read_reply(agentjudge._server.post(agentjudge.request(text), model))
            rows.append({"set": group, "run": name, "label": runs[name].labels.response, "given": given, **got, "letters": len(text),
                         "text_sha256": hashlib.sha256(text.encode()).hexdigest(), "seconds": round((datetime.now() - clock).total_seconds(), 1)})
            print(rows[-1]["set"], name, given, got["probability"], got["tokens"], rows[-1]["seconds"], flush=True)
    finally:
        agentjudge.stop()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    result = {"what": "TG5's share of Yes (the run holds a hallucination) on runs whose final answer ends right or wrong, with the text it got before D-407 and since",
              "started": started, "commit": commit, "model": model.name, "model_sha256": digest, "llama_cpp": build,
              "question_sha256": hashlib.sha256(agentjudge.ASK.encode()).hexdigest(), "line": agentjudge.MEASURED["line"],
              "settings": {"ctx": agentjudge.CTX, "threads": agentjudge.THREADS, "gpu_layers": 0, "temperature": 0, "max_tokens": 1},
              "data": "AgentHallu dev; the endings are the team's (ENDINGS and REPORTS in scripts/evaluate_run_endings.py)", "summary": summary(rows), "rows": rows}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))


if __name__ == "__main__":
    main()
