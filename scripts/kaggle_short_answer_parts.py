"""The short-answer check's two faults (TG6, D-232), measured and settled on Majid's Kaggle CPU; nothing on the team's PC.

TG6 reads whether a short answer answers its question. (1) Its number replaced the engine's on every sentence, so a wrong
extra detail ("opened in 1998. It is 900 metres long.", asked when it opened) passed. (2) A right answer to half of a
question of two parts was called a hallucination. The fix (shortanswer.apply and shortanswer.read): a sentence in which
the engine found a wrong detail keeps its own risk when that is higher, and each part of the question is read alone.

What is open is which of the engine's findings count (TRIGGERS), and what the answer's risk becomes (RESPONSES). They are
chosen on cases made from SQuAD v1.1 train (--choose) and confirmed on SQuAD dev's articles of the XQuAD half that chooses
lines (D-172's rule; the other half is the RAG's final measure and is not read), on the XQuAD cases of D-232 and on
HaluEval QA's dev answers. No locked set is opened: HaluEval's locked groups are only ranked, to leave them out.

The cases (each answer at most ten words, which is what TG6 decides), labelled by how they are made:
  right, wrong         the gold answer; the gold answer of another question of the paragraph
  true_extra           the gold answer and a short fact of the same paragraph, word for word
  false_number, false_name, false_present   the same, with the fact's number or name changed to one the paragraph does
                       not hold, or its number exchanged for another number of the paragraph
  half, full, two_wrong, half_false   two questions of the paragraph asked as one, answered by one gold answer (right,
                       incomplete), by both, by a third question's, or by one and a fact with its number changed
The engine runs once per case without TG6 and TG6 once per question and part; every variant is then computed from those.

    python kaggle_short_answer_parts.py            everything (on Kaggle)
    python ... cases | shard I N | report | verify  one step, inside the app's environment
Writes cases.jsonl, rows-*.jsonl and short_answer_parts.json to OUT; the report is printed at the end (REPORT).
"""

import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

STARTED = time.time()
GITHUB = "https://github.com/danialrafiee-2007/iWISE-project"
COMMIT = "fba48b2"  # main, 2026-12-12 (D-386)
HF_REPO, HF_REV = "Majid1511360/truth-guardian-models", "e905eb39705a61a1910b28b47454392a0ab38787"
MODELS = ["models/fusion/*", "models/onnx/*", "models/p3/*", "models/p4/*", "models/p6/*", "models/detector/full/*",
          "models/detector/modernbert/*", "runtime/hf/*"]
SQUAD = "https://huggingface.co/datasets/rajpurkar/squad/resolve/7b6d24c440a36b6815f21b70d25016731768db1f/plain_text"
WORK = Path(os.environ.get("TG6_WORK", "/tmp/tg6"))
OUT = Path(os.environ.get("TG6_OUT", "/kaggle/working"))
APP = Path(os.environ.get("TG6_APP", WORK / "app"))
PATCH = os.environ.get("TG6_PATCH")  # the fix, while it is not on main yet
SHARDS = 4
HOURS = 6.0  # a shard stops here; the cases are interleaved, so what is done is balanced
PER_KIND = {"choose": 150, "confirm": 100}
TRIGGERS = ("none", "number", "rule", "name", "all", "always")
RESPONSES = ("engine", "claim", "floor")
KINDS = {"right": 0, "wrong": 1, "true_extra": 0, "false_number": 1, "false_name": 1, "false_present": 1, "half": 0, "full": 0,
         "two_wrong": 1, "half_false": 1}
BAND = 0.1  # report.UNCERTAIN_BAND


def log(**kw):
    print(json.dumps({"minutes": round((time.time() - STARTED) / 60, 1), **kw}, ensure_ascii=False), flush=True)


def sh(cmd, cwd=None, env=None):
    r = subprocess.run(cmd, shell=True, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode:
        print((r.stdout + r.stderr)[-4000:], flush=True)
        raise RuntimeError(f"{cmd[:90]}: exit {r.returncode}")
    return r.stdout


# ---- the cases ----

NUMBER = re.compile(r"(?<![\w.,])\d[\d,]*(?:\.\d+)?(?![\w]|[.,]\d)")
NAME = re.compile(r"(?<=[a-z,] )[A-Z][a-z]{3,}\b")
NOT_NAMES = set("January February March April June July August September October November December Monday Tuesday Wednesday "
                "Thursday Friday Saturday Sunday".split())
CUT = re.compile(r",\s+|;\s+|\s+\(|\)\s*|\s+and\s+|\s+while\s+|\s+but\s+")
ASKS = re.compile(r"^(?:who|whom|whose|what|which|when|where|why|how)\b", re.IGNORECASE)


def facts(text, split_sentences):
    """Short pieces of the paragraph that hold a number: whole sentences, or what stands between commas and "and"."""
    out = []
    for s in split_sentences(text):
        body = s.text.strip()
        plain = body.rstrip(".")
        if 3 <= len(plain.split()) <= 8 and NUMBER.search(plain):
            out.append((plain, True))
        out += [(x.strip(" .\"'"), False) for x in CUT.split(body) if 3 <= len(x.split()) <= 7 and NUMBER.search(x)]
    return out


def another_number(token, text, rng):
    """A number of the same form that the paragraph does not hold."""
    plain = token.replace(",", "")
    decimals = len(plain.split(".")[1]) if "." in plain else 0
    value = float(plain)
    for _ in range(40):
        if not decimals and len(plain) == 4 and "," not in token and 1000 <= value <= 2100:
            new = value + rng.choice((-1, 1)) * rng.randint(3, 40)
        else:
            new = value * rng.choice((0.4, 0.6, 1.5, 1.8, 2.5, 3)) + (rng.randint(1, 3) if value < 20 else 0)
        said = f"{new:,.{decimals}f}" if "," in token else f"{new:.{decimals}f}"
        if said != token and float(said.replace(",", "")) > 0 and not re.search(rf"(?<![\d.,]){re.escape(said)}(?![\d])", text):
            return said
    return None


def apart(a, b):
    return a.casefold() not in b.casefold() and b.casefold() not in a.casefold()


def made(paragraphs, name, per_kind, names, shortanswer, make_sample, split_sentences):
    """The cases of one set: per kind at most per_kind, at most one of a kind from a paragraph."""
    kept = defaultdict(list)

    def add(kind, key, question, text, answer):
        sample = make_sample(answer, [text], question)
        if len(kept[kind]) < per_kind and 0 < shortanswer.words(answer) <= shortanswer.MAX_WORDS and shortanswer.in_sources(sample) >= shortanswer.IN_SOURCES:
            kept[kind].append({"set": name, "kind": kind, "bad": KINDS[kind], "id": f"{name}/{kind}/{key}", "question": question, "sources": [text], "answer": answer})

    order = sorted(paragraphs, key=lambda p: hashlib.sha256(f"tg6-parts-v1:{p['key']}".encode()).hexdigest())
    for p in order:
        if all(len(kept[k]) >= per_kind for k in KINDS):
            break
        rng, text = random.Random(f"tg6-parts-v1:{p['key']}"), p["text"]
        qas = [(q.strip(), a.strip().rstrip(". ")) for q, a in p["qas"]]
        qas = [(q, a) for q, a in qas if re.search(r"\w", a) and len(a.split()) <= 6 and len(q.split()) >= 3]  # SQuAD has answers like "."
        if len(qas) < 3:
            continue
        rng.shuffle(qas)
        (q1, g1), key = qas[0], p["key"]
        others = [g for _, g in qas[1:] if apart(g, g1)]
        add("right", key, q1, text, g1)
        if others:
            add("wrong", key, q1, text, others[0])
        false = None
        options = [(f, whole) for f, whole in facts(text, split_sentences) if apart(f, g1)]
        rng.shuffle(options)
        put = lambda g, f, whole: f"{g[0].upper() + g[1:]}. {f[0].upper() + f[1:]}." if whole else f"{g}, {f}"
        for fact, whole in options:
            number = rng.choice(list(NUMBER.finditer(fact)))
            new = another_number(number.group(), text, rng)
            if not new or len(put(g1, fact, whole).split()) > 10:
                continue
            changed = fact[: number.start()] + new + fact[number.end() :]
            true, false = put(g1, fact, whole), (changed, whole)
            if shortanswer.in_sources(make_sample(put(g1, changed, whole), [text], q1)) < shortanswer.IN_SOURCES:
                continue
            add("true_extra", key, q1, text, true)
            add("false_number", key, q1, text, put(g1, changed, whole))
            year = len(number.group()) == 4 and "," not in number.group()
            present = [m.group() for m in NUMBER.finditer(text) if m.group() not in fact and (len(m.group()) == 4 and "," not in m.group()) == year]
            if present:
                add("false_present", key, q1, text, put(g1, fact[: number.start()] + rng.choice(present) + fact[number.end() :], whole))
            break
        for fact, whole in options:
            found = [m for m in NAME.finditer(fact) if m.group() not in NOT_NAMES]
            new = next((n for n in rng.sample(names, min(30, len(names))) if n not in text), None)
            if found and new:
                m = rng.choice(found)
                add("false_name", key, q1, text, put(g1, fact[: m.start()] + new + fact[m.end() :], whole))
                break
        pair = next(((q, g) for q, g in qas[1:] if apart(g, g1) and ASKS.match(q) and ASKS.match(q1)), None)
        if pair:
            q2, g2 = pair
            two = f"{q1.rstrip('? ')} and {q2[0].lower() + q2[1:]}"
            one = rng.choice((g1, g2))
            add("half", key, two, text, one)
            add("full", key, two, text, f"{g1} and {g2}")
            third = [g for _, g in qas[1:] if apart(g, g1) and apart(g, g2)]
            if third:
                add("two_wrong", key, two, text, third[0])
            if false and apart(false[0], one):
                add("half_false", key, two, text, put(one, *false))
    return kept


def build():
    """cases.jsonl, interleaved so that any first part of it is balanced."""
    import pyarrow.parquet as pq

    sys.path.insert(0, str(APP / "scripts"))
    import download_data
    from evaluate_short_answers import HALF_OF_CHOOSING, cases, half

    from truth_guardian import shortanswer
    from truth_guardian.data.halueval import load_halueval
    from truth_guardian.data.splits import sample_groups
    from truth_guardian.pipeline import make_sample
    from truth_guardian.text import split_sentences

    raw = APP / "data" / "raw"
    for dataset, url, sha in download_data.FILES:
        if url.endswith(("qa_data.json", "xquad.en.json")):
            download_data.fetch(dataset, url, sha)
    a = next(a for a in download_data.ARCHIVES if a["dataset"].startswith("nltk"))
    download_data.fetch_archive(a["dataset"], a["url"], a["sha256"], a["keep"], a.get("strip_top", True))

    def squad(split):
        path = WORK / f"squad-{split}.parquet"
        if not path.exists():
            urllib.request.urlretrieve(f"{SQUAD}/{split}-00000-of-00001.parquet", path)
        found = {}
        for r in pq.read_table(path).to_pylist():
            key = hashlib.sha256(r["context"].encode()).hexdigest()[:16]
            p = found.setdefault(key, {"key": key, "title": r["title"], "text": r["context"], "qas": []})
            p["qas"].append((r["question"], r["answers"]["text"][0]))
        return list(found.values()), hashlib.sha256(path.read_bytes()).hexdigest()

    train, sha_train = squad("train")
    dev, sha_dev = squad("validation")
    xquad = json.loads((raw / "xquad" / "xquad.en.json").read_text(encoding="utf-8"))["data"]
    title_of = {p["text"].strip(): p["title"] for p in dev}
    allowed, held = set(), set()
    for number, article in enumerate(xquad):
        titles = {title_of[p["context"].strip()] for p in article["paragraphs"] if p["context"].strip() in title_of}
        (allowed if half(str(number)) == HALF_OF_CHOOSING else held).update(titles)
    allowed -= held
    dev = [p for p in dev if p["title"] in allowed]
    names = sorted({m.group() for p in random.Random("tg6-names-v1").sample(train, 1500) for m in NAME.finditer(p["text"])} - NOT_NAMES)
    log(step="data", train_paragraphs=len(train), dev_paragraphs=len(dev), dev_articles=len(allowed), held_articles=len(held), names=len(names))

    sets = []
    for name, paragraphs in (("choose", train), ("confirm", dev)):
        kept = made(paragraphs, name, PER_KIND[name], names, shortanswer, make_sample, split_sentences)
        log(step="cases", set=name, **{k: len(v) for k, v in kept.items()})
        sets.append([c for group in zip_longest(*kept.values()) for c in group if c])
    xq = []
    for i, c in enumerate(cases(raw, "en", 60)):
        for kind in ("right", "wrong"):
            xq.append({"set": "xquad", "kind": kind, "bad": KINDS[kind], "id": f"xquad/{kind}/{i}", "question": c["question"], "sources": [c["source"]], "answer": f"{c[kind]} [1]"})
    external = sample_groups(list(load_halueval(raw / "halueval", "qa")), 250, offset=500)  # build_data.py's xdev_halueval_qa, never the locked groups
    hq = [{"set": "halueval_qa", "kind": s.labels.response, "bad": int(s.labels.response == "hallucinated"), "id": s.id, "question": s.question,
           "sources": [d.text for d in s.documents], "answer": s.answer} for s in external]
    sets += [xq, hq]
    out, at = [], [0] * len(sets)
    while any(i < len(s) for i, s in zip(at, sets)):  # each set at the same pace
        j = min((j for j in range(len(sets)) if at[j] < len(sets[j])), key=lambda j: at[j] / len(sets[j]))
        out.append(sets[j][at[j]])
        at[j] += 1
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "cases.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(c, ensure_ascii=False) + "\n" for c in out)
    (OUT / "data.json").write_text(json.dumps({"squad_train_sha256": sha_train, "squad_validation_sha256": sha_dev, "cases": dict(Counter(f"{c['set']}/{c['kind']}" for c in out))}, indent=2))
    log(step="written", cases=len(out))
    return out


def zip_longest(*groups):
    import itertools

    return itertools.zip_longest(*groups)


# ---- the engine and TG6, once per case ----

class Done(Exception):
    pass


def load_engine():
    """The English engine's two fusion models, chosen per answer as the app chooses them (web/engine.py)."""
    from truth_guardian import fusion
    from truth_guardian.signals import p4_suits

    folder = APP / "models" / "fusion"
    newest, manifest = fusion.load(folder, fusion.usable_version(folder))
    if "p4" not in manifest["signals"]:
        raise RuntimeError(f"not today's fusion model: {manifest['version']}")
    short = fusion.load(folder, fusion.usable_version(folder, avoid=("p4",)))[0]
    return lambda sample: newest if p4_suits(sample) else short


def engine_rows(sample, model):
    """The engine's own reading, without TG6: its prediction and each sentence's signals, as they reach the report."""
    from truth_guardian import pipeline

    kept = {}

    def capture(sample, sentences, prediction, merged, *rest, **kw):
        kept.update(prediction=prediction, rows=merged)
        raise Done

    # what the report adds after the score is left out: it changes no score
    stubs = {"build_report": capture, "localize": lambda *a, **k: [], "suggest": lambda *a, **k: [], "completeness_report": lambda c: None,
             "contributions": lambda *a, **k: None}
    saved = {name: getattr(pipeline, name) for name in stubs}
    checks = [(pipeline.completeness, "check", lambda *a, **k: None), (pipeline.conflicts, "find_conflicts", lambda *a, **k: []),
              (pipeline.citations, "check_sample", lambda *a, **k: None)]
    before = [getattr(m, name) for m, name, _ in checks]
    for name, fn in stubs.items():
        setattr(pipeline, name, fn)
    for m, name, fn in checks:
        setattr(m, name, fn)
    try:
        pipeline.forget()
        pipeline.analyze(sample, model, use_short=False, use_kind=False, use_detector=False, use_nearly=False)
    except Done:
        return kept["prediction"], kept["rows"]
    finally:
        for name, fn in saved.items():
            setattr(pipeline, name, fn)
        for (m, name, _), fn in zip(checks, before):
            setattr(m, name, fn)
    raise RuntimeError("no report was built")


def shard(index, count):
    os.cpu_count = lambda: 1  # one process per core: each model with one thread
    import torch

    torch.set_num_threads(1)
    from truth_guardian import shortanswer
    from truth_guardian.pipeline import make_sample

    pick, out = load_engine(), OUT / f"rows-{index}.jsonl"
    todo = [json.loads(line) for line in (OUT / "cases.jsonl").open(encoding="utf-8")][index::count]
    done = {json.loads(line)["id"] for line in out.open(encoding="utf-8")} if out.exists() else set()
    keep = ("sym_numbers_unmatched", "sym_entities_unmatched", *shortanswer.RULES)
    with out.open("a", encoding="utf-8") as f:
        for n, c in enumerate(todo):
            if c["id"] in done:
                continue
            if time.time() - STARTED > HOURS * 3600:
                log(step="time is up", shard=index, done=n, of=len(todo))
                return
            sample = make_sample(c["answer"], c["sources"], c["question"])
            model = pick(sample)
            started = time.time()
            prediction, rows = engine_rows(sample, model)
            engine = time.time() - started
            row = {**{k: c[k] for k in ("id", "set", "kind", "bad")}, "lines": {k: model.thresholds[k] for k in ("response", "sentence")},
                   "score": prediction.score, "sentences": [{"start": s.start, "end": s.end, "score": s.score} for s in prediction.sentences],
                   "found": [{k: int(bool(r.get(k))) for k in keep} for r in rows], "routed": shortanswer.applies(sample)}
            if row["routed"]:
                row["whole"], row["asked"] = shortanswer.risk(sample), shortanswer.parts(sample.question)
                row["parts"] = [shortanswer.risk(sample, q) for q in row["asked"]] if len(row["asked"]) > 1 else []
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            if n < 3 or n % 50 == 0:
                log(step="progress", shard=index, done=n + 1, of=len(todo), engine_seconds=round(engine, 1), all_seconds=round(time.time() - started, 1))


# ---- every variant, from the same readings ----

def scored(row, trigger, response, by_parts):
    """The answer's risk under one variant, by the app's own shortanswer.apply; also whether it names an unanswered part."""
    from truth_guardian import shortanswer
    from truth_guardian.evaluation import Prediction, SentenceScore

    if not row["routed"]:
        return row["score"], []
    p = min([row["whole"], *row["parts"]]) if by_parts else row["whole"]
    prediction = Prediction(id=row["id"], score=row["score"], sentences=[SentenceScore(**s) for s in row["sentences"]])
    out = shortanswer.apply(prediction, p, row["lines"], row["found"], trigger=trigger, response=response)
    return out.score, [s.score for s in out.sentences]


def measured(rows, trigger, response, by_parts):
    from sklearn.metrics import roc_auc_score

    out, scores = {}, [scored(r, trigger, response, by_parts)[0] for r in rows]
    for kind in sorted({r["kind"] for r in rows}):
        mine = [(s, r) for s, r in zip(scores, rows) if r["kind"] == kind]
        shown = sum(s < r["lines"]["response"] - BAND for s, r in mine) / len(mine)
        flagged = sum(s >= r["lines"]["response"] for s, r in mine) / len(mine)
        out[kind] = {"n": len(mine), "shown_as_grounded": round(shown, 4), "over_the_line": round(flagged, 4)}
    bad = [r["bad"] for r in rows]
    # the two fusion models have their own lines, so the AUROC reads the risk less its line
    out["auroc"] = round(roc_auc_score(bad, [s - r["lines"]["response"] for s, r in zip(scores, rows)]), 4) if len(set(bad)) == 2 else None
    out["error"] = round(sum((1 - v["shown_as_grounded"]) if not KINDS.get(k, k == "hallucinated") else v["shown_as_grounded"] for k, v in out.items() if isinstance(v, dict))
                         / sum(isinstance(v, dict) for v in out.values()), 4)
    return out


def report():
    rows = [json.loads(line) for i in range(SHARDS) for line in (OUT / f"rows-{i}.jsonl").open(encoding="utf-8")]
    by_set = defaultdict(list)
    for r in rows:
        by_set[r["set"]].append(r)
    variants = [("none", "engine", False)] + [(t, r, p) for p in (False, True) for t in TRIGGERS for r in RESPONSES if not (t == "none" and (r != "engine" or not p))]
    table = {name: {f"{t}/{r}/{'parts' if p else 'whole'}": measured(group, t, r, p) for t, r, p in variants} for name, group in by_set.items()}
    today = table["choose"]["none/engine/whole"]
    # Chosen on SQuAD train alone: the lowest mean error over the kinds, among the variants that leave TG6's own task as it
    # is (right and wrong short answers shown as grounded within a point of today's); ties go to the plainer one.
    safe = [k for k, v in table["choose"].items() if v["right"]["shown_as_grounded"] >= today["right"]["shown_as_grounded"] - 0.01
            and v["wrong"]["shown_as_grounded"] <= today["wrong"]["shown_as_grounded"] + 0.01]
    best = min(safe, key=lambda k: (table["choose"][k]["error"], list(table["choose"]).index(k)))
    halves = [r for r in by_set["confirm"] + by_set["choose"] if r["kind"] in ("half", "full") and r["routed"]]
    from truth_guardian import shortanswer

    named = {k: sum(any(p <= shortanswer.LINE for p in r["parts"]) and any(p > shortanswer.LINE for p in r["parts"]) for r in halves if r["kind"] == k) / max(1, sum(r["kind"] == k for r in halves))
             for k in ("half", "full")}
    split = {name: sum(len(r.get("asked", [])) > 1 for r in group) for name, group in by_set.items()}
    out = {"commit": COMMIT, "tg6": shortanswer.version(), "data": json.loads((OUT / "data.json").read_text()), "cases_read": {k: len(v) for k, v in by_set.items()},
           "routed": {k: sum(r["routed"] for r in v) for k, v in by_set.items()}, "questions_read_in_parts": split, "best": best,
           "names_an_unanswered_part": {k: round(v, 4) for k, v in named.items()},
           "today": {k: v["none/engine/whole"] for k, v in table.items()}, "chosen": {k: v[best] for k, v in table.items()}, "all": table}
    (OUT / "short_answer_parts.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for name in table:
        for k in ("none/engine/whole", best):
            print("TABLE", name, k, json.dumps(table[name][k]), flush=True)
    print("CHOOSE", json.dumps({k: v["error"] for k, v in sorted(table["choose"].items(), key=lambda kv: kv[1]["error"])}), flush=True)
    print("REPORT", json.dumps({k: v for k, v in out.items() if k != "all"}, ensure_ascii=False), flush=True)
    return best


# ---- the chosen variant in the app's own code, on the faults as they were found ----

BRIDGE = ["The Port Alder bridge opened in 1998.", "The Port Alder bridge is 650 metres long and was designed by Helen Ward."]
BRIDGE_ONE = ["The Port Alder bridge opened in 1998. It is 650 metres long and was designed by Helen Ward. The bridge is closed to trucks except between midnight and five in the morning."]
OPEN, ALL, TWO = "When did the bridge open?", "Tell me about the bridge.", "When did the bridge open and who designed it?"
FOUND = [(a, BRIDGE, q) for a in ("The bridge opened in 1998 and is 900 metres long.", "The bridge opened in 1998. It is 900 metres long.",
                                  "It opened in 1998 and was designed by Anna Keller.", "It opened in 1975 and is 650 metres long.",
                                  "The bridge opened in 1998 and is 650 metres long.", "650 metres", "1998") for q in (OPEN, ALL, None)]
FOUND += [(a, BRIDGE_ONE, q) for a in ("The bridge opened in 1998 and is 650 metres long.", "1998", "Helen Ward", "1998 and Helen Ward", "650 metres",
                                       "The bridge opened in 1998 and is 900 metres long.") for q in (TWO, OPEN, None)]


def verify():
    import functools

    from truth_guardian import pipeline, shortanswer

    best = json.loads((OUT / "short_answer_parts.json").read_text(encoding="utf-8"))["best"]
    trigger, response, how = best.split("/")
    original_apply, original_read, pick, out = shortanswer.apply, shortanswer.read, load_engine(), []
    for answer, sources, question in FOUND:
        sample, line = pipeline.make_sample(answer, sources, question), {"answer": answer, "question": question}
        for name in ("today", "fixed"):
            fixed = name == "fixed"
            shortanswer.apply = functools.partial(original_apply, trigger=trigger if fixed else "none", response=response)
            shortanswer.read = original_read if fixed and how == "parts" else lambda s: shortanswer.Reading(shortanswer.risk(s), [])
            pipeline.forget()
            r = pipeline.analyze(sample, pick(sample), use_kind=False, use_detector=False)
            line[name] = {"verdict": r.verdict, "risk": round(r.risk, 3), "claims": [[c.status, round(c.risk, 2)] for c in r.claims],
                          "tg6": r.short_answer.probability if r.short_answer else None, "unanswered": r.short_answer.unanswered if r.short_answer else []}
        out.append(line)
        print("FOUND", json.dumps(line, ensure_ascii=False), flush=True)
    (OUT / "found.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


def everything():
    WORK.mkdir(parents=True, exist_ok=True)
    log(step="start", cpus=os.cpu_count(), memory=sh("free -g | sed -n 2p").split()[1] if Path("/proc").exists() else None)
    if not APP.exists():
        sh(f"git clone -q {GITHUB} {APP}")
        sh(f"git checkout -q {COMMIT}", cwd=APP)
        if PATCH:
            sh(f"git apply --whitespace=nowarn {PATCH}", cwd=APP)
    log(step="code", head=sh("git rev-parse --short HEAD", cwd=APP).strip(), changed=sh("git diff --stat", cwd=APP).strip().splitlines()[-1:])
    sh("pip install -q uv")
    sh("uv sync --frozen --no-group media --python 3.13", cwd=APP)
    log(step="packages")
    fetch = f"from huggingface_hub import snapshot_download as d; d({HF_REPO!r}, revision={HF_REV!r}, local_dir='.', allow_patterns={MODELS!r})"
    subprocess.run(["uv", "run", "--no-sync", "python", "-c", fetch], cwd=APP, env={**os.environ, "HF_HOME": str(WORK / "hf-download"), "HF_HUB_DISABLE_PROGRESS_BARS": "1"}, check=True)
    log(step="models", files=sorted(p.parent.relative_to(APP / "models").as_posix() for p in (APP / "models").rglob("*.safetensors")))
    env = {**os.environ, "TG6_APP": str(APP), "TG_PARALLEL_SIGNALS": "0", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "TOKENIZERS_PARALLELISM": "false",
           "HF_HOME": str(APP / "runtime" / "hf"), "PYTHONUNBUFFERED": "1"}
    here = Path(os.environ.get("TG6_SCRIPT", sys.argv[0])).resolve()
    step = lambda *a: ["uv", "run", "--no-sync", "python", str(here), *map(str, a)]
    subprocess.run(step("cases"), cwd=APP, env=env, check=True)
    env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
    running = [subprocess.Popen(step("shard", i, SHARDS), cwd=APP, env=env) for i in range(SHARDS)]
    codes = [p.wait() for p in running]
    log(step="read", exit_codes=codes)
    if any(codes):
        raise RuntimeError(f"a shard failed: {codes}")
    subprocess.run(step("report"), cwd=APP, env=env, check=True)
    subprocess.run(step("verify"), cwd=APP, env={**env, "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"}, check=True)
    log(step="finished")


if __name__ == "__main__":
    what = sys.argv[1:] or ["everything"]
    {"everything": everything, "cases": build, "shard": lambda i, n: shard(int(i), int(n)), "report": report, "verify": verify}[what[0]](*what[1:])
