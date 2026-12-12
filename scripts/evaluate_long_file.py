"""What a long file beside an answer's own source does to the check (D-393), through the app's own engine.

A person adds a file of several pages to an answer or to an agent's run; the agent's page puts it before the tools' outputs.
P4 reads 4,096 tokens, and the sources beyond them were cut off the end, so behind a long file it read none of the text the
answer rests on. Now, of sources longer than it can hold, it reads the sentences closest to the answer's (signals.p4_reads).

RAGTruth dev's question-answering and summary answers (never trained on), one per source, the own source after a file made
of other news articles (at least FILE_TOKENS of P4's tokens). Each answer is checked three times: alone, beside the file as
it was cut before, and as it is read now. The answers that set P4_READS (--choose: P4 alone, 1,024 against 2,048 tokens) are
not the ones reported. The kind of error (P7) changes no verdict and is left out to save time.

The live Guardian (--guardian, D-394) is replayed over TG-Agent dev's 220 runs beside such a file, another for every task:
with a number known when it stands anywhere in the file, as before, and only beside the step's own words, as now; and once
more with the tools' outputs moved into the middle of the file, where the Guardian has to find them.

All write eval/results/long_file_20261212.json. Only P4 is timed: the three ways of the whole engine share what the other
models keep of the same texts, so their seconds would not be comparable.

    python scripts/evaluate_long_file.py --choose   P4 alone, on the choosing half
    python scripts/evaluate_long_file.py            the whole engine, on the other half
    python scripts/evaluate_long_file.py --guardian the live Guardian, on the agent runs
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np

from truth_guardian import guardian, models, pipeline, signals, tracer
from truth_guardian.pipeline import make_sample
from truth_guardian.schema import Sample
from truth_guardian.text import split_sentences
from truth_guardian.web.engine import ROOT, Engine

DEV = ROOT / "data" / "processed" / "ragtruth_dev.jsonl"
FILE_TOKENS, OWN_TOKENS = 4_500, 1_500
RUNS = ROOT / "data" / "processed" / "tg_agent_dev.jsonl"
SIZE = {"choose": 40, "report": 60}
OUT = ROOT / "eval" / "results" / "long_file_20261212.json"
ABOUT = {"script": "scripts/evaluate_long_file.py", "data": "RAGTruth dev, question answering and summaries, one answer per source",
         "file": f"other news articles, at least {FILE_TOKENS} of P4's tokens, before the answer's own source", "p4_reads": signals.P4_READS}


def keep(**found) -> None:
    before = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    OUT.write_text(json.dumps({**ABOUT, **{k: before[k] for k in ("p4_alone", "summary", "supported_sentences_told_to_rest_on_the_unrelated_file", "answers", "guardian") if k in before}, **found}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def answers(half: str) -> list[tuple[Sample, str]]:
    """(the answer, its file) of one half of the sources, the order and the files drawn once."""
    rows = [Sample.model_validate_json(line) for line in DEV.open(encoding="utf-8")]
    rows = [r for r in rows if r.meta.task in ("qa", "summary")]
    rng = random.Random(393)
    groups = sorted({r.meta.group_id for r in rows})
    rng.shuffle(groups)
    mine = set(groups[::2] if half == "choose" else groups[1::2])
    rng.shuffle(rows)
    news = [r for r in rows if r.meta.task == "summary" and r.meta.group_id in mine]
    picked, seen = [], set()
    for r in rows:
        own = "\n".join(d.text for d in r.documents)
        if r.meta.group_id not in mine or r.meta.group_id in seen or models.p4_sizes([own])[0] > OWN_TOKENS:
            continue
        seen.add(r.meta.group_id)
        file, used = "", {r.meta.group_id}
        for other in rng.sample(news, len(news)):
            if other.meta.group_id not in used:
                used.add(other.meta.group_id)
                file += ("\n\n" if file else "") + other.documents[0].text
                if models.p4_sizes([file])[0] >= FILE_TOKENS:
                    break
        picked.append((r, file))
        if len(picked) == SIZE[half]:
            break
    return picked


def watch() -> None:
    news = sorted({r.documents[0].text for r in (Sample.model_validate_json(line) for line in DEV.open(encoding="utf-8")) if r.meta.task == "summary"})
    runs = [Sample.model_validate_json(line) for line in RUNS.open(encoding="utf-8")]
    files = {}
    for question in sorted({r.question for r in runs}):
        file = ""
        for text in random.Random(f"394 {question}").sample(news, len(news)):
            file += ("\n\n" if file else "") + text
            if models.p4_sizes([file])[0] >= FILE_TOKENS:
                break
        files[question] = file

    def moved(r: Sample) -> tuple[list[str], list[dict]]:
        """The file with the tools' outputs in its middle, and the run without them; a failed call keeps its error."""
        file, steps, held = files[r.question], [], []
        for s in r.agent_log:
            if s.observation and not tracer.TOOL_ERROR.search(s.observation):
                held.append(s.observation)
                s = s.model_copy(update={"observation": "Opened the document."})
            steps.append(s.model_dump(exclude_none=True))
        cut = file.find("\n", len(file) // 2)
        return [file[:cut] + "\n" + "\n".join(held) + "\n" + file[cut:]], steps

    def same(r: Sample, documents: list[str]) -> tuple[list[str], list[dict]]:
        return documents, [s.model_dump(exclude_none=True) for s in r.agent_log]

    now, whole = tracer.beside, lambda given, text, question: given
    ways = {"alone": (now, lambda r: same(r, [])), "with_file_before": (whole, lambda r: same(r, [files[r.question]])), "with_file_now": (now, lambda r: same(r, [files[r.question]])),
            "outputs_nowhere": (now, lambda r: ([], moved(r)[1])), "outputs_held_in_the_file_before": (whole, moved), "outputs_held_in_the_file_now": (now, moved)}
    found = {}
    for way, (beside, build) in ways.items():
        tracer.beside = beside
        tally = dict.fromkeys(("wrong_runs", "wrong_stopped", "stopped_at_the_faulty_step", "faithful_runs", "faithful_stopped"), 0)
        for r in runs:
            documents, steps = build(r)
            stop = next((a.step for a in guardian.replay(make_sample(r.answer, documents, r.question, steps)) if a.level == "stop"), None)
            kind = "wrong" if r.labels.response == "hallucinated" else "faithful"
            tally[f"{kind}_runs"] += 1
            tally[f"{kind}_stopped"] += stop is not None
            tally["stopped_at_the_faulty_step"] += kind == "wrong" and stop is not None and stop == r.labels.responsible_step
        found[way] = tally
        print(way, tally, flush=True)
    keep(guardian={"data": "TG-Agent dev, 220 runs, strict policy; a file of other news articles for every task", "near_sentences": tracer.NEAR, "shared_words": tracer.SHARED, **found})


def wrong(r: Sample) -> list[int]:
    spans = r.labels.spans if r.labels else []
    return [int(any(s.start < x.end and x.start < s.end for s in spans)) for x in split_sentences(r.answer)]


def told(y: np.ndarray, flagged: np.ndarray) -> dict:
    return {"right_sentences": int((y == 0).sum()), "right_flagged": int((flagged & (y == 0)).sum()),
            "wrong_sentences": int((y == 1).sum()), "wrong_caught": int((flagged & (y == 1)).sum())}


def choose() -> None:
    from sklearn.metrics import roc_auc_score

    picked = answers("choose")
    y = np.concatenate([wrong(r) for r, _ in picked])
    rows = []
    for reads in (None, 1_024, 2_048):
        scores, started = [], time.time()
        for r, file in picked:
            sample = make_sample(r.answer, [file, *(d.text for d in r.documents)], r.question)
            sentences = split_sentences(r.answer)
            if reads is None:
                tokens = models.p4_tokens(signals.p4_premise(sample), r.answer)
                scores += [max((p for a, b, p in tokens if a < s.end and s.start < b), default=0.0) for s in sentences]
            else:
                signals.P4_READS = reads
                scores += [row["p4_risk"] for row in signals.p4(sample, sentences)]
        p = np.array(scores)
        rows.append({"reads": reads or "cut at the limit", "auroc": round(float(roc_auc_score(y, p)), 3), **told(y, p >= 0.5), "seconds_each": round((time.time() - started) / len(picked), 1)})
        print(json.dumps(rows[-1]), flush=True)
    keep(p4_alone={"answers": len(picked), "ways": rows})


def report() -> None:
    engine = Engine(ROOT, readers=False)
    engine.load()
    now, cut = signals.p4_reads, lambda sample, sentences, encode=None: signals.p4_premise(sample)
    ways = {"alone": (False, now), "with_file_before": (True, cut), "with_file_now": (True, now)}
    rows = []
    for n, (r, file) in enumerate(answers("report"), 1):
        own = [d.text for d in r.documents]
        row = {"id": r.id, "wrong": wrong(r)}
        for way, (beside, reads) in ways.items():
            signals.p4_reads = reads
            sample = make_sample(r.answer, [file, *own] if beside else own, r.question)
            chosen = engine._english(sample)
            found = pipeline.analyze(sample, chosen["model"], use_kind=False, calibration=chosen["calibration"], triage_policy=chosen["triage"])
            rests = [c for c in found.claims if beside and c.status == "supported" and c.evidence and c.evidence.document_id == "source1"]
            row[way] = {"verdict": found.verdict, "risk": round(found.risk, 4), "flagged": [c.status != "supported" for c in found.claims],
                        "on_the_file_before": len(rests), "on_the_file_now": sum(c.evidence.rests is not False for c in rests)}
        rows.append(row)
        print(n, r.id, {w: (row[w]["verdict"], sum(row[w]["flagged"])) for w in ways}, flush=True)
    y = np.concatenate([row["wrong"] for row in rows])
    faithful = [not any(row["wrong"]) for row in rows]
    summary = {way: {**told(y, np.concatenate([row[way]["flagged"] for row in rows])),
                     "faithful_answers": sum(faithful), "faithful_called_hallucinated": sum(f and row[way]["verdict"] == "hallucinated" for f, row in zip(faithful, rows)),
                     "hallucinated_answers": len(rows) - sum(faithful), "hallucinated_called_grounded": sum(not f and row[way]["verdict"] == "grounded" for f, row in zip(faithful, rows))} for way in ways}
    rests = {k: sum(row["with_file_now"][k] for row in rows) for k in ("on_the_file_before", "on_the_file_now")}
    keep(summary=summary, supported_sentences_told_to_rest_on_the_unrelated_file=rests, answers=rows)
    print(json.dumps({**summary, "rests": rests}, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--choose", action="store_true", help="P4 alone with 1,024 and 2,048 tokens, on the choosing half")
    parser.add_argument("--guardian", action="store_true", help="the live Guardian over TG-Agent dev's runs")
    args = parser.parse_args()
    choose() if args.choose else watch() if args.guardian else report()
