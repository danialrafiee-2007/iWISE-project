"""TG6 between its two rounds: the mean of today's weights and the retrained ones, measured on Majid's Kaggle GPUs.

The second round (kaggle_tg6_round_two.py, 2026-12-12) mended what it was trained for and lost something else: right
answers that join two facts of the sources ("the author of that book also wrote under which name?") were refused more
often, because SQuAD holds no such question (HaluEval QA dev, right answers shown as right: 89.2% to 83.6%). Averaging
the weights of a model before and after its fine-tuning keeps much of both (WiSE-FT, Wortsman et al. 2022) and costs
nothing in the app: one model of the same size.

Fixed before the run: the shares of the retrained model (SHARES), the round's own guards, and one more, since the round
showed it was missing: through the app, HaluEval QA dev's right answers shown as right may not fall by more than 1 point.
Among what passes, the lowest mean error on the choosing cases wins. Then judged on cases no choice read: confirm, fresh
and written of the two runs, and 500 question groups of HaluEval QA after the locked ones (0-500) and the external dev
(500-750). No locked set is opened.

Runs in the session of kaggle_tg6_round_two.py (its app, its cases and its two models are used as they lie).
Output: mix/tg6_mix.json, mix/p6-<best>/, mix/found_round_two.json, mix/short_answers_p6_dev.json
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import kaggle_tg6_round_two as two

one, log = two.one, two.log
WORK, OUT, APP, OLD, LANGUAGES = two.WORK, two.OUT, two.APP, two.OLD, two.LANGUAGES
MIX = OUT / "mix"
SHARES = {"mix-e2-30": ("e2", 0.3), "mix-e2-50": ("e2", 0.5), "mix-e2-70": ("e2", 0.7), "mix-e1-50": ("e1", 0.5), "mix-e1-70": ("e1", 0.7)}
ENDS = ("today", "e1", "e2")
NEW_GROUPS, AFTER = 500, 750
SHOWN = "shown_as_grounded"
lines = lambda p: [json.loads(x) for x in Path(p).open(encoding="utf-8")]


def new_reads():
    """What TG6 reads for the short answers of 500 HaluEval QA groups that no run has read, as the app would ask."""
    from transformers import AutoTokenizer

    from truth_guardian import shortanswer
    from truth_guardian.data.halueval import load_halueval
    from truth_guardian.data.splits import sample_groups
    from truth_guardian.pipeline import make_sample

    tokenizer, out, seen = AutoTokenizer.from_pretrained(OLD), [], Counter()
    for s in sample_groups(list(load_halueval(APP / "data" / "raw" / "halueval", "qa")), NEW_GROUPS, offset=AFTER):
        sample, label = make_sample(s.answer, [d.text for d in s.documents if d.source != "question"], s.question), int(s.labels.response == "hallucinated")
        seen[label] += 1
        if shortanswer.applies(sample):
            asked = shortanswer.parts(s.question)
            out.append({"set": "halueval_new", "id": s.id, "label": label, "question": s.question, "answer": s.answer,
                        "asked": two.readings_of(sample, [s.question, *(asked if len(asked) > 1 else [])], tokenizer, shortanswer)})
    with (WORK / "reads_new.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    log(step="new HaluEval QA", answers=sum(seen.values()), wrong=seen[1], read_by_tg6=len(out), of_them_wrong=sum(r["label"] for r in out))


def weights_of(name, parts):
    """The model file's own tensors: today's, a retrained model's, or the mean of the two, in the file's float16."""
    if name in ENDS:
        return parts[name]
    end, share = SHARES[name]
    return {k: ((1 - share) * v.float() + share * parts[end][k].float()).to(v.dtype) if v.is_floating_point() else v for k, v in parts["today"].items()}


def all_parts():
    from safetensors.torch import load_file

    return {m: load_file((OLD if m == "today" else OUT / f"p6-{m}") / "model.safetensors") for m in ENDS}


def read(names):
    import torch
    from tokenizers import Tokenizer
    from transformers import AutoModelForSequenceClassification

    pad = json.loads((OLD / "config.json").read_text())["pad_token_id"]
    tokenizer = Tokenizer.from_file(str(OLD / "tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.enable_truncation(two.MAX_LENGTH, strategy="only_first")
    parts, model = all_parts(), AutoModelForSequenceClassification.from_pretrained(OLD).float().cuda().eval()
    new = lines(WORK / "reads_new.jsonl")
    for name in names:
        state = model.state_dict()
        for k, v in weights_of(name, parts).items():
            state[k].copy_(v)
        reads = new if name in ENDS else lines(WORK / "reads.jsonl") + new
        flat = [(n, q, tuple(pair)) for n, r in enumerate(reads) for q, windows in enumerate(r["asked"]) for pair in windows]
        ids = [e.ids for i in range(0, len(flat), 2000) for e in tokenizer.encode_batch([p for _, _, p in flat[i : i + 2000]])]
        lowest = [[1.0] * len(r["asked"]) for r in reads]
        for idx in two.batches([len(x) for x in ids], two.SCORE_TOKENS, "read"):
            longest = max(len(ids[i]) for i in idx)
            x = torch.full((len(idx), longest), pad, dtype=torch.long)
            mask = torch.zeros_like(x)
            for row, i in enumerate(idx):
                x[row, : len(ids[i])] = torch.tensor(ids[i])
                mask[row, : len(ids[i])] = 1
            with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16):
                logits = model(input_ids=x.cuda(), attention_mask=mask.cuda()).logits
            for i, p in zip(idx, torch.softmax(logits.float(), -1)[:, 1].tolist()):
                n, q, _ = flat[i]
                lowest[n][q] = min(lowest[n][q], p)
        with (MIX / f"readings-{name}.jsonl").open("w", encoding="utf-8") as f:
            f.writelines(json.dumps({"set": r["set"], "id": r["id"], "label": r["label"], "p": [round(p, 6) for p in v]}) + "\n" for r, v in zip(reads, lowest))
        log(step="read", model=name, answers=len(reads))


def save(name):
    """The chosen model as the app loads it: today's names, configuration and tokenizer, the new weights."""
    from safetensors.torch import save_file

    folder, (end, share) = MIX / f"p6-{name}", SHARES[name]
    folder.mkdir(exist_ok=True)
    save_file({k: v.contiguous() for k, v in weights_of(name, all_parts()).items()}, folder / "model.safetensors", metadata={"format": "pt"})
    for f in OLD.iterdir():
        if f.name != "model.safetensors":
            shutil.copy2(f, folder / f.name)
    digest = lambda p: hashlib.sha256((p / "model.safetensors").read_bytes()).hexdigest()
    (folder / "p6_manifest.json").write_text(json.dumps({**json.loads((OLD / "p6_manifest.json").read_text()), "round_two": {
        "made_of": {"today": {"sha256": digest(OLD), "share": round(1 - share, 2)}, end: {"sha256": digest(OUT / f"p6-{end}"), "share": share, "epochs": two.JOBS[end], "lr": two.LR, "seed": two.SEED}},
        "data": json.loads((WORK / "about.json").read_text()), "meaning": "label 1 = does not answer, or says something beside the answer that the passage does not",
        "scripts": ["scripts/kaggle_tg6_round_two.py", "scripts/kaggle_tg6_mix.py"], "built": datetime.now(timezone.utc).isoformat(timespec="seconds")}}, indent=2) + "\n")
    print("MODEL", name, digest(folder), (folder / "model.safetensors").stat().st_size, flush=True)


def report():
    from sklearn.metrics import roc_auc_score

    from truth_guardian import shortanswer

    first = [r for i in range(one.SHARDS) for r in two.first_run(f"rows-{i}.jsonl")]
    rows = first + [r for i in range(two.ENGINES) for r in lines(WORK / "later" / f"rows-{i}.jsonl")]
    told = {c["id"]: c for c in [*two.first_run("cases.jsonl"), *lines(WORK / "later" / "cases.jsonl")]}
    models = [*ENDS, *SHARES]
    read_ = {m: [*(lines(OUT / f"readings-{m}.jsonl") if m in ENDS else []), *lines(MIX / f"readings-{m}.jsonl")] for m in models}
    case = {m: {r["id"]: r["p"] for r in v if r["set"] == "case"} for m, v in read_.items()}
    by_set = defaultdict(list)
    for r in rows:
        by_set[r["set"]].append(r)

    auroc = {m: {s: round(roc_auc_score(*zip(*[(r["label"], r["p"][0]) for r in v if r["set"] == s])), 4) for s in sorted({r["set"] for r in v} - {"case"})} for m, v in read_.items()}
    put = lambda r, m: {**r, "whole": case[m][r["id"]][0], "parts": case[m][r["id"]][1:]} if r["routed"] else r
    variants = [("none", "engine", False)] + [(t, r, True) for t in one.TRIGGERS for r in one.RESPONSES if t != "none" or r == "engine"]
    table = {f"{m}/{t}/{a}/{'parts' if p else 'whole'}": {s: one.measured([put(r, m) for r in v], t, a, p) for s, v in by_set.items()} for m in models for t, a, p in variants}
    start, mean = table["today/none/engine/whole"], lambda m: sum(auroc[m][f"xquad/all/{c}"] for c in LANGUAGES) / len(LANGUAGES)
    reasons = {m: [*(f"XQuAD {c}" for c in LANGUAGES if auroc[m][f"xquad/all/{c}"] < auroc["today"][f"xquad/all/{c}"] - 0.01), *(["XQuAD mean"] if mean(m) < mean("today") - 0.005 else []),
                   *(["HaluEval QA, its own reading"] if auroc[m]["halueval_qa"] < auroc["today"]["halueval_qa"] - 0.01 else [])] for m in models}

    def refused(key):
        v, out = table[key], list(reasons[key.split("/")[0]])
        if v["choose"]["right"][SHOWN] < start["choose"]["right"][SHOWN] - 0.01:
            out.append("right answers")
        if v["choose"]["wrong"][SHOWN] > start["choose"]["wrong"][SHOWN] + 0.01:
            out.append("wrong answers")
        if v["halueval_qa"]["grounded"][SHOWN] < start["halueval_qa"]["grounded"][SHOWN] - 0.01:
            out.append("HaluEval QA right answers in the app")
        return out

    order = {k: i for i, k in enumerate(table)}
    by_error = lambda keys: min(keys, key=lambda k: (table[k]["choose"]["error"], order[k]))
    best = by_error([k for k in table if not refused(k)])
    of = {m: by_error([k for k in table if k.startswith(f"{m}/")]) for m in models}
    print("RULE choosing right >=", round(start["choose"]["right"][SHOWN] - 0.01, 4), "wrong <=", round(start["choose"]["wrong"][SHOWN] + 0.01, 4), "HaluEval right >=", round(start["halueval_qa"]["grounded"][SHOWN] - 0.01, 4), flush=True)
    for m in models:
        v = table[of[m]]
        print("MODEL", of[m], json.dumps({"choose": v["choose"]["error"], "right": v["choose"]["right"][SHOWN], "wrong": v["choose"]["wrong"][SHOWN], "halueval right": v["halueval_qa"]["grounded"][SHOWN],
                                          "halueval wrong": v["halueval_qa"]["hallucinated"][SHOWN], "halueval auroc": v["halueval_qa"]["auroc"], "own halueval": auroc[m]["halueval_qa"], "own xquad": round(mean(m), 4)}),
              "refused for:", refused(of[m]), flush=True)
    print("BEST", best, flush=True)

    # the judging: no choice above read these
    line_up = {"today's app": "today/none/engine/whole", "code fix": "today/all/floor/parts", "retrained": of["e2"], "best": best}
    for s in ("confirm", "fresh", "written", "xquad", "halueval_qa"):
        kinds = [k for k, v in start[s].items() if isinstance(v, dict)]
        for k in kinds:
            print(f"T {s:12}{k:20}{start[s][k]['n']:4}  ", *(f"{table[key][s][k][SHOWN]:.3f} " for key in line_up.values()), flush=True)
        print(f"T {s:12}{'mean error':24}  ", *(f"{table[key][s]['error']:.3f} " for key in line_up.values()), "| AUROC", *(f"{table[key][s]['auroc']:.4f}" for key in line_up.values()), flush=True)

    # TG6's word alone, on the app's scale: the engine's rules would add a few refusals to every model alike
    line = Counter(r["lines"]["response"] for r in by_set["halueval_qa"]).most_common(1)[0][0]
    shown = lambda p: shortanswer.on_scale(min(p), line) < line - one.BAND
    new = {m: {r["id"]: (r["label"], shown(r["p"])) for r in v if r["set"] == "halueval_new"} for m, v in read_.items()}
    unseen = {}
    for m, v in new.items():
        right, wrong = [k for k, (y, _) in v.items() if not y], [k for k, (y, _) in v.items() if y]
        unseen[m] = {"right": len(right), "right_shown": round(sum(v[k][1] for k in right) / len(right), 4), "wrong": len(wrong), "wrong_shown": round(sum(v[k][1] for k in wrong) / len(wrong), 4), "auroc": auroc[m]["halueval_new"],
                     "right_lost_against_today": sum(new["today"][k][1] and not v[k][1] for k in right), "right_won": sum(v[k][1] and not new["today"][k][1] for k in right)}
        print("UNSEEN HaluEval QA", m, json.dumps(unseen[m]), flush=True)

    def named(m):
        out, kind = {}, {r["id"]: (r["set"], r["kind"]) for r in rows if r["routed"]}
        for i, (s, k) in kind.items():
            p = case[m][i]
            if len(p) > 1 and k in ("half", "full", "two_wrong", "half_false", "written_two_right", "written_two_wrong"):
                out.setdefault(f"{s}/{k}", []).append(p[0] > shortanswer.LINE and any(x <= shortanswer.LINE for x in p[1:]) and any(x > shortanswer.LINE for x in p[1:]))
        return {k: round(sum(v) / len(v), 4) for k, v in sorted(out.items())}

    chosen = best.split("/")[0]
    for m in dict.fromkeys(("today", "e2", chosen)):
        print("NAMES an unanswered part", m, json.dumps(named(m)), flush=True)
        print("OWN", m, json.dumps(auroc[m]), flush=True)

    def good(r, key):
        m, trigger, response, how = key.split("/")
        return (one.scored(put(r, m), trigger, response, how == "parts")[0] < r["lines"]["response"] - one.BAND) != bool(r["bad"])

    counts = {s: {"answers": len(v), "wrong_ones": sum(r["bad"] for r in v), **{who: {"right": sum(good(r, k) for r in v), "wrong_shown_as_right": sum(bool(r["bad"]) and not good(r, k) for r in v)} for who, k in line_up.items()}} for s, v in by_set.items()}
    for s, v in counts.items():
        print("COUNT", s, json.dumps(v), flush=True)
    for r in by_set["written"]:
        if not good(r, best):
            print("WRITTEN, still wrong", "bad" if r["bad"] else "right", json.dumps([told[r["id"]]["question"], told[r["id"]]["answer"], case[chosen].get(r["id"])], ensure_ascii=False), flush=True)

    # what two of the engine's rules cost and bring here by themselves, for the work on those rules
    for rules in (("flip_confirmed",), ("shift_confirmed",)):
        others = (*(k for k in shortanswer.RULES if k not in rules), "sym_numbers_unmatched", "sym_entities_unmatched")
        fires = [r for r in first if any(f[k] for f in r["found"] for k in rules)]
        alone = [r for r in fires if not any(f[k] for f in r["found"] for k in others)]
        off = lambda r: {**r, "found": [{**f, **dict.fromkeys(rules, 0)} for f in r["found"]]}
        tally = lambda v: dict(Counter("wrong" if r["bad"] else "right" for r in v))
        print("ALONE", *rules, json.dumps({"fires": tally(fires), "alone": tally(alone), "kinds": dict(Counter(f"{r['set']}/{r['kind']}" for r in alone)),
                                           **{who: {"right_answers_it_fails": sum(not r["bad"] and good(off(r), k) and not good(r, k) for r in alone), "wrong_ones_it_catches": sum(bool(r["bad"]) and good(r, k) and not good(off(r), k) for r in alone)}
                                              for who, k in line_up.items() if who in ("code fix", "best")}}), flush=True)
    (MIX / "tg6_mix.json").write_text(json.dumps({"shares": SHARES, "best": best, "refused": {k: refused(k) for k in table}, "line_up": line_up, "counts": counts, "own_task": auroc, "unseen_halueval_qa": unseen,
                                                  "names_a_part": {m: named(m) for m in models}, "compared": {who: table[k] for who, k in line_up.items()}, "all": table}, indent=1, ensure_ascii=False), encoding="utf-8")
    (MIX / "tg6_round_two.json").write_text(json.dumps({"line_up": {who: k for who, k in line_up.items() if who != "retrained"}}), encoding="utf-8")  # what verify() reads


def verify():
    """The found faults and the app's own sample "sleep-trial" in the app's own code, with today's model and the chosen one."""
    from truth_guardian.web.examples import SHOWCASE

    two.OUT = MIX
    one.FOUND += [(e.answer, e.sources, e.question) for e in SHOWCASE if e.id == "sleep-trial"]
    two.verify()


def everything():
    here = Path(__file__).resolve()
    MIX.mkdir(exist_ok=True)
    env = {**os.environ, "TG6_APP": str(APP), "TG_PARALLEL_SIGNALS": "0", "TOKENIZERS_PARALLELISM": "false", "HF_HOME": str(APP / "runtime" / "hf"), "PYTHONUNBUFFERED": "1", "CUDA_VISIBLE_DEVICES": "",
           "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONPATH": f"{here.parent}:{APP / 'scripts'}"}
    in_app = lambda *a: subprocess.run(["uv", "run", "--no-sync", "python", *map(str, a)], cwd=APP, env=env, check=True)
    in_app(here, "new_reads")
    jobs = [["today", *list(SHARES)[0::2]], ["e1", "e2", *list(SHARES)[1::2]]]
    running = [subprocess.Popen([sys.executable, str(here), "read", *names], env={**os.environ, "CUDA_VISIBLE_DEVICES": str(g), "PYTHONUNBUFFERED": "1"}) for g, names in enumerate(jobs)]
    if any([p.wait() for p in running]):
        raise RuntimeError("a reading failed")
    in_app(here, "report")
    best = json.loads((MIX / "tg6_mix.json").read_text(encoding="utf-8"))["best"].split("/")[0]
    if best in SHARES:
        subprocess.run([sys.executable, str(here), "save", best], env={**os.environ, "CUDA_VISIBLE_DEVICES": ""}, check=True)
    in_app(here, "verify")
    if best in SHARES:  # D-232's own measure through the app, five languages, with the new model
        kept = WORK / "p6-today"
        shutil.move(OLD, kept)
        try:
            shutil.copytree(MIX / f"p6-{best}", OLD)
            in_app(APP / "scripts" / "evaluate_short_answers_p6.py")
            shutil.copy2(APP / "eval" / "results" / "short_answers_p6_dev.json", MIX / "short_answers_p6_dev.json")
        finally:
            shutil.rmtree(OLD, ignore_errors=True)
            shutil.move(kept, OLD)
    log(step="finished", minutes_here=round((time.time() - one.STARTED) / 60, 1))


if __name__ == "__main__":
    what = sys.argv[1:] or ["everything"]
    {"everything": everything, "new_reads": new_reads, "read": lambda *n: read(n), "save": save, "report": report, "verify": verify}[what[0]](*what[1:])
