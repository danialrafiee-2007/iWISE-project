"""TG6's second round, trained and measured on Majid's Kaggle GPUs (T4 x2); nothing on the team's PC.

The first run (kaggle_short_answer_parts.py, 2026-12-12) settled the code fix and showed what the model itself cannot
read, because round one's answers were always a bare gold answer: a right answer with a true detail beside it, an answer
to both parts of a question read for one part, and a detail whose number belongs to something else in the passage.

Training starts from TG6's own weights, at half its first rate, on SQuAD v1.1 train only. The question stays "does this
answer, by this passage, answer this question", and an answer with a wrong detail is now a wrong answer. New rows, most
in pairs that differ by the one wrong thing:
  extra         the gold answer and a piece of the passage (0); the same with the piece's number or name changed to
                another of the passage or to one it does not hold (1)
  both          the gold answer and another question's, of another type, a number beside words (0); of the same type, two
                years for one "when", or two other questions' answers (1)
  two           two questions asked as one: both answers (0); one alone, or one right and one wrong (1)
  open          "Tell me about X": a short sentence or clause of the passage (0); the same with a changed detail (1)
  sentence      the sentence or clause the gold answer stands in (0); with another answer in its place, with another
                number changed, or another sentence of the passage (1)
  wrong_extra   another question's answer and a true piece of the passage (1)
and round one's rows again (a sample), so that what it learned stays. Left out: every paragraph of the first run's
"choose" cases. Never read: SQuAD dev, XQuAD, HaluEval.

Two models, one per GPU: one epoch (e1) and two (e2). The choice of model and variant of the code fix was fixed before
the run: the lowest mean error on the first run's "choose" cases, among those that leave TG6's own task as it is (right
and wrong short answers within a point of today's; XQuAD's mean AUROC over five languages at most 0.005 lower and no
language more than 0.01; HaluEval QA at most 0.01 lower). Today's TG6 is a candidate too. Confirmed on cases that chose
nothing: "confirm" (SQuAD dev, first run), "fresh" (new SQuAD dev paragraphs), "written" (written one by one, in no
rule's form). The engine's readings of the first run's cases come from that run's output, added to this notebook.

    python kaggle_tg6_round_two.py          everything (on Kaggle, GPU T4 x2, internet on)
    python ... data | train GPU | report | verify   one step
Writes tg6_round_two.json, found_round_two.json and, when a new model is chosen, its folder p6/ to OUT.
"""

import array
import glob
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import kaggle_short_answer_parts as one

COMMIT = "09b1832"  # main, 2026-12-12 (D-389)
WORK, OUT, APP = one.WORK, Path(os.environ.get("TG6_ROUND_OUT", "/kaggle/working")), one.APP
INPUT = os.environ.get("TG6_INPUT", "/kaggle/input")
TRIAL = int(os.environ.get("TG6_TRIAL", 0))  # paragraphs, for a light look at the rows
OLD = APP / "models" / "p6"
JOBS = {"e1": 1, "e2": 2}
LR, MAX_LENGTH, BATCH_TOKENS, SCORE_TOKENS, SEED = 1e-5, 512, 8192, 24576, 0
NEW_ROWS, REPLAY_ROWS, MOST_WORDS = 170_000, 90_000, 16
LANGUAGES = ("en", "es", "ar", "ru", "zh")
FRESH, ENGINES = 100, 2  # new cases per kind; engine processes beside the two training ones
SAVE_EVERY, RESTARTS = 1000, 3  # steps between two saved states; how often a training that fell goes on from its last one
log, apart, NUMBER, NAME, NOT_NAMES, CUT = one.log, one.apart, one.NUMBER, one.NAME, one.NOT_NAMES, one.CUT
one.KINDS.update(written_right=0, written_wrong=1, written_two_right=0, written_two_wrong=1)


# ---- the training rows ----

FULL_NAME = re.compile(r"(?<=[a-z,] )[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})*")
_LEADS = re.compile(r"^(?:(?:and|but|or|nor|while|which|that|who|whose|where|when|as well as|such as|including)\s+)+", re.IGNORECASE)
_HANGS = re.compile(r"\b(?:a|an|the|of|in|on|at|to|by|for|from|with|and|or|but|as|is|are|was|were|has|have|had|be|that|which|who|its|his|her|their|than|into|between|under|over)$", re.IGNORECASE)


_FIRST = re.compile(r"^(?:In|On|At|By|With|From|After|Before|During|Since|Until|The|A|An|It|He|She|They|This|These|Its|His|Her|Their)\b")


def tidy(x):
    """A clause without the word that tied it to the one before; None when it breaks off in the middle."""
    x = _LEADS.sub("", x.strip(" .\"'")).strip(" .\"'")
    return x if re.search(r"\w", x) and not _HANGS.search(x) and x.count("(") == x.count(")") and x.count('"') % 2 == 0 else None


def pieces(text, split_sentences):
    """Short pieces of the passage, with or without a number: whole sentences, or what stands between commas and "and"."""
    out = []
    for s in split_sentences(text):
        plain = tidy(s.text)
        if plain and 3 <= len(plain.split()) <= 9 and plain[0].isupper():
            out.append((plain, True))
        out += [(_FIRST.sub(lambda m: m.group().lower(), y), False) for x in CUT.split(s.text) if (y := tidy(x)) and 2 <= len(y.split()) <= 7]
    return list(dict(reversed(out)).items())


def join(a, b, whole, rng):
    """How an answer and something beside it are written, as a function so that a pair is written alike."""
    up = lambda x: x[0].upper() + x[1:]
    if whole:
        return rng.choice((lambda x, y: f"{up(x)}. {up(y)}.", lambda x, y: f"{up(y)}. {up(x)}.", lambda x, y: f"{x}. {y}"))
    return rng.choice((lambda x, y: f"{x}, {y}", lambda x, y: f"{up(x)}, {y}.", lambda x, y: f"{x} ({y})", lambda x, y: f"{x}; {y}",
                       lambda x, y: f"{x} and {y}", lambda x, y: f"{y}, {x}", lambda x, y: f"{up(y)} and {x}."))


def form(number):
    plain = number.replace(",", "")
    return ("year" if len(plain) == 4 and "," not in number and plain.isdigit() else "decimal" if "." in plain else "whole")


def spoiled(piece, text, names, rng, keep=""):
    """The piece with one number or name changed, to another of the passage or to one it does not hold; None if it has none."""
    numbers = [m for m in NUMBER.finditer(piece) if m.group() not in keep]
    found = [m for m in FULL_NAME.finditer(piece) if m.group() not in NOT_NAMES and m.group() not in keep]
    if not numbers and not found:
        return None
    if numbers and (not found or rng.random() < 0.7):
        m = rng.choice(numbers)
        here = sorted({n.group() for n in NUMBER.finditer(text) if n.group() not in piece and form(n.group()) == form(m.group())})
        new = rng.choice(here) if here and rng.random() < 0.65 else one.another_number(m.group(), text, rng)
    else:
        m = rng.choice(found)
        long = len(m.group().split())
        here = sorted({n.group() for n in FULL_NAME.finditer(text) if apart(n.group(), piece) and len(n.group().split()) == long} - NOT_NAMES)
        new = rng.choice(here) if here and rng.random() < 0.65 else next((n for n in rng.sample(names, min(60, len(names))) if n not in text and len(n.split()) == long), None)
    return piece[: m.start()] + new + piece[m.end() :] if new else None


def standing(text, start, gold, split_sentences):
    """The clauses and the sentence the gold answer stands in, by its place in the passage."""
    out = []
    for s in split_sentences(text):
        if not (s.start <= start < s.end):
            continue
        body, at = text[s.start : s.end], start - s.start
        out.append(body.strip().rstrip("."))
        first = 0
        for m in [*CUT.finditer(body), None]:
            last = m.start() if m else len(body)
            if first <= at < last and at + len(gold) <= last:
                out.append(tidy(body[first:last]) or "")
            first = m.end() if m else last
    return [x for x in dict.fromkeys(out) if gold in x and len(x.split()) > len(gold.split()) and len(x.split()) <= 14]


def kind_of(answer):
    """What an answer is, as far as its form tells: a year, another number, or words."""
    m = NUMBER.search(answer)
    return form(m.group()) if m else "words"


OPEN = ("Tell me about {}.", "Tell me about {}", "What does the text say about {}?", "What do the sources say about {}?", "Give me a fact about {}.", "What can you tell me about {}?",
        "Say something about {}.", "Summarize the passage.")


def open_rows(text, title, names, split_sentences):
    """Two short statements of a passage after a prompt that asks nothing in particular."""
    rng = random.Random(f"tg6-open-v1:{hashlib.sha256(text.encode()).hexdigest()}")
    known, out = pieces(text, split_sentences), []
    rng.shuffle(known)
    for p, _ in sorted(known, key=lambda x: not x[1]):  # whole sentences first
        if len(p.split()) < 4 or not (wrong := spoiled(p, text, names, rng)):
            continue
        ask, end = rng.choice(OPEN).format(title.replace("_", " ")), rng.choice((".", ""))
        out += [("open", ask, f"{p[0].upper()}{p[1:]}{end}", 0), ("open", ask, f"{wrong[0].upper()}{wrong[1:]}{end}", 1)]
        if len(out) == 4:
            break
    return out


def new_rows(text, qas, names, split_sentences):
    """(kind, question, answer, label) for one passage's questions."""
    out, parts_of = [], pieces(text, split_sentences)
    short = lambda a: re.search(r"\w", a) and len(a.split()) <= 8
    for qid, question, gold, start, *_ in qas:
        rng = random.Random(f"tg6-round-two-v1:{qid}")
        gold = gold.strip().rstrip(".")
        if not short(gold):
            continue
        others = list(dict.fromkeys(o.strip().rstrip(".") for oid, _, o, *_ in qas if oid != qid and short(o) and apart(o.strip().rstrip("."), gold)))
        beside = [(p, w) for p, w in parts_of if apart(p, gold)]
        rng.shuffle(beside)
        put = lambda kind, answer, label: out.append((kind, question, answer, label))
        for p, whole in beside[:12]:
            wrong = spoiled(p, text, names, rng)
            if wrong:
                said = join(gold, p, whole, rng)
                put("extra", said(gold, p), 0)
                put("extra", said(gold, wrong), 1)
                break
        else:
            if beside:
                put("extra", join(gold, *beside[0], rng)(gold, beside[0][0]), 0)
        if others and rng.random() < 0.45:
            o = rng.choice(others)
            mine, its = kind_of(gold), kind_of(o)
            if (mine == "words") != (its == "words") or mine == its != "words":  # words beside words: their types are not told
                put("both", join(gold, o, False, rng)(*rng.sample((gold, o), 2)), int(mine == its))
            more = [x for x in others if apart(x, o)]
            if more:
                o2 = rng.choice(more)
                put("both", join(o, o2, False, rng)(o, o2), 1)
        second = [(q2, a2) for oid, q2, o2, *_ in qas if oid != qid and (a2 := o2.strip().rstrip(".")) in others and one.ASKS.match(q2)]
        if second and one.ASKS.match(question) and rng.random() < 0.6:
            q2, a2 = rng.choice(second)
            q1, q2 = question.strip().rstrip("? "), q2.strip().rstrip("? ")
            lower = q2[0].lower() + q2[1:]
            asked = rng.choice((f"{q1} and {lower}?", f"{q1} and {lower}?", f"{q1}, and {lower}?", f"{q1}? {q2}?"))
            pair = (gold, a2)
            said = rng.choice((f"{gold} and {a2}", f"{gold}, {a2}", f"{gold}; {a2}", f"{gold}. {a2[0].upper() + a2[1:]}.", f"{a2} and {gold}", f"{gold}, and {a2}."))
            out.append(("two", asked, said, 0))
            third = [x for x in others if apart(x, a2)]
            if third and rng.random() < 0.5:
                bad = rng.choice(third)
                out.append(("two", asked, rng.choice((f"{gold} and {bad}", f"{gold}, {bad}", f"{bad} and {a2}", f"{bad}; {a2}")), 1))
            else:
                out.append(("two", asked, rng.choice(pair), 1))
        stands = standing(text, start, gold, split_sentences)
        if stands:
            s = rng.choice(stands)
            put("sentence", s, 0)
            detail = spoiled(s, text, names, rng, keep=gold) if rng.random() < 0.5 else None
            if detail and gold in detail:
                put("sentence", detail, 1)
            elif others:
                same = [o for o in others if bool(NUMBER.search(o)) == bool(NUMBER.search(gold))] or others
                put("sentence", s.replace(gold, rng.choice(same), 1), 1)
            elif beside:
                put("sentence", beside[-1][0], 1)
        if others and beside and rng.random() < 0.35:
            o, (p, whole) = rng.choice(others), beside[-1]
            put("wrong_extra", join(o, p, whole, rng)(o, p), 1)
    return [r for r in out if len(r[2].split()) <= MOST_WORDS]


def round_one_rows(by_paragraph, held):
    """Round one's pairs, built as they were (branch train/p6-short-answers), without the held paragraphs."""
    everyone, out = [a for qs in by_paragraph.values() for _, _, a, *_ in qs], []
    for text, qs in by_paragraph.items():
        for qid, question, answer, *_ in qs if text not in held else ():
            rng = random.Random(f"p6-train-v1:{qid}")
            out.append((text, question, answer, 0))
            others = [o for oid, _, o, *_ in qs if oid != qid and o not in answer and answer not in o]
            if others:
                out.append((text, question, rng.choice(others), 1))
            if rng.random() < 0.3:
                while (a := rng.choice(everyone)) in text:
                    pass
                out.append((text, question, a, 1))
    return out


# ---- the data step, in the app's environment ----

def squad(split):
    import urllib.request

    import pyarrow.parquet as pq

    path = WORK / f"squad-{split}.parquet"
    if not path.exists():
        urllib.request.urlretrieve(f"{one.SQUAD}/{split}-00000-of-00001.parquet", path)
    return pq.read_table(path).to_pylist(), hashlib.sha256(path.read_bytes()).hexdigest()


def first_run(name):
    found = sorted(glob.glob(f"{INPUT}/**/{name}", recursive=True))
    if not found:
        raise SystemExit(f"{name} not found: add the output of the notebook truth-guardian-tg6-short-answer-parts to this one")
    return [json.loads(line) for p in found for line in open(p, encoding="utf-8")]


def readings_of(sample, questions, tokenizer, shortanswer):
    """What shortanswer.risk reads for the answer after each question: the passage's windows and the hypothesis."""
    sources = "\n".join(d.text for d in sample.documents if d.source != "question").strip()
    out = []
    for q in questions:
        hypothesis = f"{q.strip()}\n{shortanswer._CITATION.sub('', sample.answer).strip()}"
        out.append([[w, hypothesis] for w in shortanswer.passages(tokenizer, sources, hypothesis)])
    return out


def xquad_sets(raw, half, choosing, cases):
    """XQuAD's choosing half: D-232's 60 questions a language, every question, and two questions asked one after the other,
    with both answers or with one of them wrong."""
    for code in LANGUAGES:
        for i, c in enumerate(cases(raw, code, 60)):
            for label, kind in enumerate(("right", "wrong")):
                yield f"xquad/sample60/{code}", i, c["question"], c["source"], c[kind], label
        data = json.loads((raw / "xquad" / f"xquad.{code}.json").read_text(encoding="utf-8"))["data"]
        for number, article in enumerate(data):
            for paragraph in article["paragraphs"] if half(str(number)) == choosing else ():
                qas = [(qa["id"], qa["question"], qa["answers"][0]["text"]) for qa in paragraph["qas"] if qa["answers"]]
                for qid, question, right in qas:
                    others = [a for i, _, a in qas if i != qid and a not in right and right not in a]
                    if others:
                        wrong = random.Random(f"p6-all-v1:{code}:{qid}").choice(others)
                        yield f"xquad/all/{code}", qid, question, paragraph["context"], right, 0
                        yield f"xquad/all/{code}", qid, question, paragraph["context"], wrong, 1
                    rng = random.Random(f"tg6-two-v1:{qid}")
                    second = [(q, a) for i, q, a in qas if i != qid and a not in right and right not in a]
                    if second and rng.random() < 0.35:
                        q2, a2 = rng.choice(second)
                        third = [a for _, a in second if a not in a2 and a2 not in a]
                        if third:
                            yield f"xquad/two/{code}", qid, f"{question} {q2}", paragraph["context"], f"{right}, {a2}", 0
                            yield f"xquad/two/{code}", qid, f"{question} {q2}", paragraph["context"], f"{right}, {rng.choice(third)}", 1


def data():
    from transformers import AutoTokenizer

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
        if url.endswith("qa_data.json") or (dataset == "xquad" and url.endswith(".json")):
            download_data.fetch(dataset, url, sha)
    a = next(a for a in download_data.ARCHIVES if a["dataset"].startswith("nltk"))
    download_data.fetch_archive(a["dataset"], a["url"], a["sha256"], a["keep"], a.get("strip_top", True))

    first = first_run("cases.jsonl")
    held = {c["sources"][0] for c in first if c["set"] == "choose"}
    train, sha_train = squad("train")
    by_paragraph = defaultdict(list)
    for r in train:
        if r["answers"]["text"]:
            by_paragraph[r["context"]].append((r["id"], r["question"], r["answers"]["text"][0], r["answers"]["answer_start"][0], r["title"]))
    texts = list(by_paragraph)[: TRIAL or None]
    some = random.Random("tg6-names-v2").sample(list(by_paragraph), min(1500, len(by_paragraph)))
    names, single = (sorted({m.group() for t in some for m in pattern.finditer(t)} - NOT_NAMES) for pattern in (FULL_NAME, NAME))
    log(step="squad", paragraphs=len(by_paragraph), held=len(held), names=len(names))

    made = [(t, *r) for t in texts if t not in held for r in new_rows(t, by_paragraph[t], names, split_sentences)]
    made += [(t, *r) for t in texts if t not in held for r in open_rows(t, by_paragraph[t][0][4], names, split_sentences)]
    log(step="new rows", all=len(made), kinds=dict(Counter(f"{k}/{y}" for _, k, _, _, y in made)))
    groups = defaultdict(list)  # a question's rows stay together, so the pairs do
    for r in made:
        groups[(r[0], r[2])].append(r)
    order = list(groups)
    random.Random(SEED).shuffle(order)
    kept = []
    for key in order:
        if len(kept) >= NEW_ROWS:
            break
        kept += groups[key]
    before = round_one_rows(by_paragraph if not TRIAL else {t: by_paragraph[t] for t in texts}, held)
    again = random.Random(f"{SEED}:again").sample(before, min(REPLAY_ROWS, len(before)))
    rows = [{"premise": t, "hypothesis": f"{q}\n{a}", "label": y, "kind": k} for t, k, q, a, y in kept]
    rows += [{"premise": t, "hypothesis": f"{q}\n{a}", "label": y, "kind": "round_one"} for t, q, a, y in again]
    if any(r["premise"] in held for r in rows):
        raise RuntimeError("a held paragraph is among the training rows")
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "train.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    about = {"squad_train": {"revision": one.SQUAD.split("/resolve/")[1].split("/")[0], "sha256": sha_train}, "rows": len(rows), "wrong": sum(r["label"] for r in rows),
             "kinds": dict(sorted(Counter(f"{r['kind']}/{r['label']}" for r in rows).items())), "held_paragraphs": len(held)}
    log(step="training rows", **about)
    for k in ("extra", "both", "two", "open", "sentence", "wrong_extra"):
        for r in [r for r in rows if r["kind"] == k][:6]:
            print("ROW", k, r["label"], json.dumps(r["hypothesis"], ensure_ascii=False), flush=True)

    # cases for confirming only: new paragraphs of SQuAD dev, of the articles of XQuAD's choosing half, and the written ones
    dev, _ = squad("validation")
    english = json.loads((raw / "xquad" / "xquad.en.json").read_text(encoding="utf-8"))["data"]
    title_of = {r["context"].strip(): r["title"] for r in dev}
    allowed, kept_out = set(), set()
    for number, article in enumerate(english):
        titles = {title_of[p["context"].strip()] for p in article["paragraphs"] if p["context"].strip() in title_of}
        (allowed if half(str(number)) == HALF_OF_CHOOSING else kept_out).update(titles)
    used, paragraphs = {c["sources"][0] for c in first}, {}
    for r in dev:
        if r["title"] in allowed - kept_out and r["context"] not in used:
            p = paragraphs.setdefault(r["context"], {"key": hashlib.sha256(r["context"].encode()).hexdigest()[:16], "text": r["context"], "qas": []})
            p["qas"].append((r["question"], r["answers"]["text"][0]))
    fresh = one.made(list(paragraphs.values()), "fresh", FRESH, single, shortanswer, make_sample, split_sentences)
    log(step="fresh", paragraphs=len(paragraphs), **{k: len(v) for k, v in fresh.items()})
    later = [c for group in one.zip_longest(*fresh.values()) for c in group if c]
    for i, p in enumerate(json.loads((Path(__file__).resolve().parent / "tg6_written_cases.json").read_text(encoding="utf-8"))["passages"]):
        for j, ask in enumerate(p["asks"]):
            for k, (answer, ok) in enumerate(ask["a"]):
                kind = ("written_two" if ask.get("parts") else "written") + ("_right" if ok else "_wrong")
                later.append({"set": "written", "kind": kind, "bad": 1 - ok, "id": f"written/{i}/{j}/{k}", "question": ask["q"], "sources": [p["text"]], "answer": answer})
    (WORK / "later").mkdir(exist_ok=True)
    with (WORK / "later" / "cases.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(c, ensure_ascii=False) + "\n" for c in (later if not TRIAL else later[:TRIAL]))

    # everything TG6 reads, as windows: the app's tokenizer and its own cutting
    tokenizer, count = AutoTokenizer.from_pretrained(OLD), Counter()
    with (WORK / "reads.jsonl").open("w", encoding="utf-8") as f:
        def write(name, key, label, sample, questions):
            f.write(json.dumps({"set": name, "id": key, "label": label, "asked": readings_of(sample, questions, tokenizer, shortanswer)}, ensure_ascii=False) + "\n")
            count[name] += 1

        for c in first + later if not TRIAL else (first + later)[:TRIAL]:
            sample = make_sample(c["answer"], c["sources"], c["question"])
            asked = shortanswer.parts(c["question"])
            write("case", c["id"], c["bad"], sample, [c["question"], *(asked if len(asked) > 1 else [])])
        if not TRIAL:
            for name, i, question, source, answer, label in xquad_sets(raw, half, HALF_OF_CHOOSING, cases):
                write(name, f"{i}/{label}", label, make_sample(answer, [source], question), [question])
            for s in sample_groups(list(load_halueval(raw / "halueval", "qa")), 250, offset=500):  # its external dev, never the locked groups
                write("halueval_qa", s.id, int(s.labels.response == "hallucinated"), s, [s.question])
    some = [(r["premise"], r["hypothesis"]) for r in random.Random(SEED).sample(rows, min(60, len(rows)))]
    some += [tuple(json.loads(line)["asked"][0][0]) for line in list((WORK / "reads.jsonl").open(encoding="utf-8"))[:: max(1, sum(count.values()) // 100)]]
    ids = tokenizer([p for p, _ in some], [h for _, h in some], truncation="only_first", max_length=MAX_LENGTH)["input_ids"]
    (WORK / "check_ids.json").write_text(json.dumps([{"pair": p, "ids": i} for p, i in zip(some, ids)], ensure_ascii=False), encoding="utf-8")
    (WORK / "about.json").write_text(json.dumps({**about, "reads": dict(count)}, indent=1))
    log(step="reads", **count)


# ---- training and reading, one process per GPU (Kaggle's own Python) ----

def batches(lengths, budget, seed):
    rng = random.Random(seed)
    order = sorted(range(len(lengths)), key=lambda i: (lengths[i], rng.random()))
    out, current = [], []
    for i in order:  # rising lengths: the last one is the longest
        if current and lengths[i] * (len(current) + 1) > budget:
            out.append(current)
            current = []
        current.append(i)
    if current:
        out.append(current)
    rng.shuffle(out)
    return out


def train(gpu):
    import torch
    from safetensors.torch import load_file, save_file
    from tokenizers import Tokenizer
    from transformers import AutoModelForSequenceClassification, get_linear_schedule_with_warmup

    device, pad = "cuda" if torch.cuda.is_available() else "cpu", json.loads((OLD / "config.json").read_text())["pad_token_id"]
    tokenizer = Tokenizer.from_file(str(OLD / "tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.enable_truncation(MAX_LENGTH, strategy="only_first")

    def encode(pairs):  # in pieces: what the tokenizer returns is many times the ids
        return [array.array("i", e.ids) for i in range(0, len(pairs), 2000) for e in tokenizer.encode_batch([tuple(p) for p in pairs[i : i + 2000]])]

    check = json.loads((WORK / "check_ids.json").read_text(encoding="utf-8"))
    if [list(x) for x in encode([c["pair"] for c in check])] != [c["ids"] for c in check]:
        raise RuntimeError("the tokenizer does not read as the app's does")
    weights = load_file(OLD / "model.safetensors")
    reads = [json.loads(line) for line in (WORK / "reads.jsonl").open(encoding="utf-8")]
    flat = [(n, q, pair) for n, r in enumerate(reads) for q, windows in enumerate(r["asked"]) for pair in windows]
    flat_ids = encode([pair for _, _, pair in flat])

    def collate(ids):
        longest = max(map(len, ids))
        x = torch.full((len(ids), longest), pad, dtype=torch.long)
        mask = torch.zeros_like(x)
        for k, one_ids in enumerate(ids):
            x[k, : len(one_ids)] = torch.tensor(one_ids, dtype=torch.long)
            mask[k, : len(one_ids)] = 1
        return x.to(device), mask.to(device)

    def read_all(model, name):
        """TG6's number for every question and part: the lowest over the passage's windows, as shortanswer.risk reads it."""
        model.eval()
        lowest = [[1.0] * len(r["asked"]) for r in reads]
        with torch.no_grad():
            for idx in batches([len(x) for x in flat_ids], SCORE_TOKENS, "read"):
                x, mask = collate([flat_ids[i] for i in idx])
                with torch.autocast(device_type=device, dtype=torch.float16, enabled=device == "cuda"):
                    logits = model(input_ids=x, attention_mask=mask).logits
                for i, p in zip(idx, torch.softmax(logits.float(), dim=-1)[:, 1].cpu().tolist()):
                    n, q, _ = flat[i]
                    lowest[n][q] = min(lowest[n][q], p)
        with (OUT / f"readings-{name}.jsonl").open("w", encoding="utf-8") as f:
            f.writelines(json.dumps({"set": r["set"], "id": r["id"], "label": r["label"], "p": [round(p, 6) for p in v]}) + "\n" for r, v in zip(reads, lowest))
        log(step="read", model=name)

    fresh_model = lambda: AutoModelForSequenceClassification.from_pretrained(OLD).float().to(device)
    state = fresh_model().state_dict()
    if {k: v.shape for k, v in state.items() if k in weights} != {k: v.shape for k, v in weights.items()} or any(not torch.equal(state[k].cpu(), v.float()) for k, v in weights.items()):
        raise RuntimeError("the loaded model is not the file's")
    del state
    if gpu == 0 and not (OUT / "readings-today.jsonl").exists():
        read_all(fresh_model(), "today")
    rows = [json.loads(line) for line in (WORK / "train.jsonl").open(encoding="utf-8")]
    ids, labels = encode([(r["premise"], r["hypothesis"]) for r in rows]), [r["label"] for r in rows]
    log(step="encoded", gpu=gpu, rows=len(ids), mean_tokens=round(sum(map(len, ids)) / len(ids)))
    name = list(JOBS)[gpu]
    torch.manual_seed(SEED)
    model = fresh_model()
    plan = [b for e in range(JOBS[name]) for b in batches([len(x) for x in ids], BATCH_TOKENS, f"{SEED}:{e}")]
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01, fused=True)  # in place: the other ways ask for the embeddings' 736 MB again at every step
    scheduler = get_linear_schedule_with_warmup(optimizer, int(0.06 * len(plan)), max(1, len(plan)))
    scaler = torch.amp.GradScaler("cuda", enabled=device == "cuda")
    model.train()
    saved, done, losses = WORK / f"state-{name}.pt", 0, []

    def backward(idx):
        x, mask = collate([ids[i] for i in idx])
        with torch.autocast(device_type=device, dtype=torch.float16, enabled=device == "cuda"):
            logits = model(input_ids=x, attention_mask=mask).logits
        loss = torch.nn.functional.cross_entropy(logits.float(), torch.tensor([labels[i] for i in idx]).to(device))
        scaler.scale(loss).backward()
        return loss

    def memory():
        if device != "cuda":
            return {}
        return {"most_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1), "held_gb": round(torch.cuda.memory_reserved() / 2**30, 1)}

    if saved.exists():  # a training that fell goes on from here as if it had not
        last = torch.load(saved, map_location="cpu", weights_only=False)
        for part, key in ((model, "model"), (optimizer, "optimizer"), (scheduler, "scheduler"), (scaler, "scaler")):
            part.load_state_dict(last[key])
        done, losses = last["done"], last["losses"]
        torch.set_rng_state(last["rng"])
        if device == "cuda":
            torch.cuda.set_rng_state(last["gpu_rng"])
        del last
        log(step="goes on", model=name, after=done)
    else:  # the two heaviest batches first, so that too little memory shows now and not an hour later
        for idx in (max(plan, key=lambda b: (len(ids[b[-1]]), len(b))), max(plan, key=len)):
            backward(idx)
            optimizer.zero_grad(set_to_none=True)
        log(step="heaviest batches", model=name, **memory())
    started, before = time.time(), done
    for step, idx in enumerate(plan[done:], done + 1):
        loss = backward(idx)
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()
        optimizer.zero_grad(set_to_none=True)
        scheduler.step()
        losses.append(loss.item())
        if step in (20, 200) or step % 1000 == 0 or step == len(plan):
            recent = losses[-500:]
            if math.isnan(sum(recent)):
                raise RuntimeError("the loss is not a number")
            log(step="training", model=name, at=f"{step}/{len(plan)}", loss=round(sum(recent) / len(recent), 4), minutes_left=round((time.time() - started) / (step - before) * (len(plan) - step) / 60, 1), **memory())
        if (step % SAVE_EVERY == 0 or step == len(plan)) and shutil.disk_usage(WORK).free > 6 * 2**30:
            state = {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "scheduler": scheduler.state_dict(), "scaler": scaler.state_dict(), "done": step, "losses": losses[-500:],
                     "rng": torch.get_rng_state(), "gpu_rng": torch.cuda.get_rng_state() if device == "cuda" else None}
            torch.save(state, saved.with_suffix(".new"))
            os.replace(saved.with_suffix(".new"), saved)
            del state
    read_all(model, name)
    # only the weights are new: the names, the configuration and the tokenizer are today's, so the app loads it as it loads TG6
    folder, state = OUT / f"p6-{name}", model.state_dict()
    folder.mkdir(exist_ok=True)
    save_file({k: state[k].to(v.dtype).cpu().contiguous() for k, v in weights.items()}, folder / "model.safetensors", metadata={"format": "pt"})
    for f in OLD.iterdir():
        if f.name != "model.safetensors":
            shutil.copy2(f, folder / f.name)
    (WORK / f"trained-{name}.json").write_text(json.dumps({"epochs": JOBS[name], "steps": len(plan), "minutes": round((time.time() - started) / 60, 1), "last_loss": round(sum(losses[-500:]) / len(losses[-500:]), 4)}))


# ---- the choice and the report, in the app's environment ----

def report():
    from sklearn.metrics import roc_auc_score

    from truth_guardian import shortanswer

    rows = [r for name in ("rows-0.jsonl", "rows-1.jsonl", "rows-2.jsonl", "rows-3.jsonl") for r in first_run(name)]
    rows += [json.loads(line) for i in range(ENGINES) for line in (WORK / "later" / f"rows-{i}.jsonl").open(encoding="utf-8")]
    models = ["today", *(j for j in JOBS if (WORK / f"trained-{j}.json").exists())]
    read = {m: [json.loads(line) for line in (OUT / f"readings-{m}.jsonl").open(encoding="utf-8")] for m in models}
    case = {m: {r["id"]: r["p"] for r in v if r["set"] == "case"} for m, v in read.items()}
    far = max((abs(r["whole"] - case["today"][r["id"]][0]), r["id"]) for r in rows if r["routed"])
    log(step="today's TG6, the GPU against the app", largest_difference=round(far[0], 4), case=far[1])

    def own(m):  # TG6's own task, without the engine
        out = {}
        for name in sorted({r["set"] for r in read[m]} - {"case"}):
            mine = [(r["label"], r["p"][0]) for r in read[m] if r["set"] == name]
            right, wrong = [p for y, p in mine if not y], [p for y, p in mine if y]
            out[name] = {"answers": len(mine), "auroc": round(roc_auc_score(*zip(*mine)), 4), "right_flagged": round(sum(p > shortanswer.LINE for p in right) / len(right), 4),
                         "wrong_passed": round(sum(p <= shortanswer.LINE for p in wrong) / len(wrong), 4)}
        return out

    owns = {m: own(m) for m in models}
    variants = [("none", "engine", False)] + [(t, r, True) for t in one.TRIGGERS for r in one.RESPONSES if t != "none" or r == "engine"]
    table, by_set = {}, defaultdict(list)
    for r in rows:
        by_set[r["set"]].append(r)
    for m in models:
        for t, resp, p in variants:
            key = f"{m}/{t}/{resp}/{'parts' if p else 'whole'}"
            table[key] = {name: one.measured([{**r, "whole": case[m][r["id"]][0], "parts": case[m][r["id"]][1:]} if r["routed"] else r for r in group], t, resp, p) for name, group in by_set.items()}
    start, mean = table["today/none/engine/whole"], lambda m: sum(owns[m][f"xquad/all/{c}"]["auroc"] for c in LANGUAGES) / len(LANGUAGES)
    reasons = {}
    for m in models:
        lower = [c for c in LANGUAGES if owns[m][f"xquad/all/{c}"]["auroc"] < owns["today"][f"xquad/all/{c}"]["auroc"] - 0.01]
        reasons[m] = [*(f"XQuAD {c}" for c in lower), *(["XQuAD mean"] if mean(m) < mean("today") - 0.005 else []),
                      *(["HaluEval QA"] if owns[m]["halueval_qa"]["auroc"] < owns["today"]["halueval_qa"]["auroc"] - 0.01 else [])]
    safe = [k for k, v in table.items() if not reasons[k.split("/")[0]] and v["choose"]["right"]["shown_as_grounded"] >= start["choose"]["right"]["shown_as_grounded"] - 0.01
            and v["choose"]["wrong"]["shown_as_grounded"] <= start["choose"]["wrong"]["shown_as_grounded"] + 0.01]
    best = min(safe, key=lambda k: (table[k]["choose"]["error"], list(table).index(k)))

    def names_a_part(m):  # the share of two-part answers for which a part is named as left out
        out, kind_of = {}, {r["id"]: (r["set"], r["kind"], r["routed"]) for r in rows}
        for key, p in case[m].items():
            name, kind, routed = kind_of[key]
            if routed and len(p) > 1 and kind in ("half", "full", "two_wrong", "half_false", "written_two_right", "written_two_wrong"):
                out.setdefault(f"{name}/{kind}", []).append(p[0] > shortanswer.LINE and any(x <= shortanswer.LINE for x in p[1:]) and any(x > shortanswer.LINE for x in p[1:]))
        return {k: {"n": len(v), "named": round(sum(v) / len(v), 4)} for k, v in sorted(out.items())}

    line_up = {"today's app": "today/none/engine/whole", "the code fix alone": min((k for k in safe if k.startswith("today/")), key=lambda k: table[k]["choose"]["error"]), "chosen": best}
    out = {"commit": COMMIT, "data": json.loads((WORK / "about.json").read_text()), "trained": {m: json.loads((WORK / f"trained-{m}.json").read_text()) for m in models[1:]},
           "best": best, "left_out_for": reasons, "line_up": line_up, "cases": {k: len(v) for k, v in by_set.items()}, "routed": {k: sum(r["routed"] for r in v) for k, v in by_set.items()},
           "compared": {name: table[key] for name, key in line_up.items()}, "own_task": owns, "names_a_part": {m: names_a_part(m) for m in models}, "all": table}
    for name, key in line_up.items():
        for s, v in table[key].items():
            print("TABLE", json.dumps({"who": name, "key": key, "set": s, **{k: x if not isinstance(x, dict) else x["shown_as_grounded"] for k, x in v.items()}}), flush=True)
    for m in models:
        print("OWN", m, json.dumps({k: v["auroc"] for k, v in owns[m].items()}), flush=True)
        print("NAMES", m, json.dumps({k: v["named"] for k, v in out["names_a_part"][m].items()}), flush=True)
        ranked = sorted((k for k in table if k.startswith(f"{m}/")), key=lambda k: table[k]["choose"]["error"])[:5]
        print("RANKED", m, json.dumps({k: {s: table[k][s]["error"] for s in by_set} for k in ranked}), "left out for:", reasons[m], flush=True)
    print("BEST", best, flush=True)
    wrong = [r for r in by_set["written"] if (one.scored({**r, "whole": case[best.split("/")[0]][r["id"]][0], "parts": case[best.split("/")[0]][r["id"]][1:]} if r["routed"] else r, *best.split("/")[1:3], best.endswith("parts"))[0]
                                              < r["lines"]["response"]) == bool(r["bad"])]
    told = {c["id"]: c for c in map(json.loads, (WORK / "later" / "cases.jsonl").open(encoding="utf-8"))}
    for r in wrong:
        print("WRITTEN, still wrong", json.dumps({"bad": r["bad"], "question": told[r["id"]]["question"], "answer": told[r["id"]]["answer"], "tg6": case[best.split("/")[0]][r["id"]] if r["routed"] else None}, ensure_ascii=False), flush=True)
    for m in models[1:]:
        before, folder = json.loads((OLD / "p6_manifest.json").read_text()), OUT / f"p6-{m}"
        (folder / "p6_manifest.json").write_text(json.dumps({**before, "round_two": {
            "from": hashlib.sha256((OLD / "model.safetensors").read_bytes()).hexdigest()[:12], "epochs": JOBS[m], "lr": LR, "seed": SEED, "data": out["data"],
            "meaning": "label 1 = does not answer, or says something beside the answer that the passage does not", "script": "scripts/kaggle_tg6_round_two.py",
            "built": datetime.now(timezone.utc).isoformat(timespec="seconds")}}, indent=2) + "\n")
        out["trained"][m]["sha256"] = hashlib.sha256((folder / "model.safetensors").read_bytes()).hexdigest()
        print("MODEL", m, out["trained"][m]["sha256"], "chosen" if best.startswith(f"{m}/") else "", flush=True)
    (OUT / "tg6_round_two.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


def verify():
    """Today's app, the code fix alone and the chosen model in the app's own code, on the faults as they were found."""
    import functools

    from truth_guardian import pipeline, shortanswer

    told = json.loads((OUT / "tg6_round_two.json").read_text(encoding="utf-8"))["line_up"]
    apply, read, pick, lines = shortanswer.apply, shortanswer.read, one.load_engine(), defaultdict(dict)
    more = [("The bridge opened in 1998 and is 650 metres long.", one.BRIDGE, "How long is the bridge and who designed it?"), ("1998, and Helen Ward designed it", one.BRIDGE, one.TWO),
            ("It opened in 1998. Helen Ward designed it.", one.BRIDGE, one.TWO), ("Helen Ward, in 1998", one.BRIDGE_ONE, "Who designed the bridge?")]
    for who, key in told.items():
        model, trigger, response, how = key.split("/")
        shortanswer.FOLDER = OLD if model == "today" else OUT / f"p6-{model}"
        shortanswer._model.cache_clear()
        shortanswer.version.cache_clear()
        shortanswer.apply = functools.partial(apply, trigger=trigger, response=response)
        shortanswer.read = read if how == "parts" else lambda s: shortanswer.Reading(shortanswer.risk(s), [])
        for answer, sources, question in one.FOUND + more:
            sample = pipeline.make_sample(answer, sources, question)
            pipeline.forget()
            r = pipeline.analyze(sample, pick(sample), use_kind=False, use_detector=False)
            lines[(answer, question, len(sources))][who] = {"verdict": r.verdict, "risk": round(r.risk, 3), "claims": [[c.status, round(c.risk, 2)] for c in r.claims],
                                                            "tg6": r.short_answer.probability if r.short_answer else None, "unanswered": r.short_answer.unanswered if r.short_answer else []}
    out = [{"answer": a, "question": q, **v} for (a, q, _), v in lines.items()]
    for line in out:
        print("FOUND", json.dumps(line, ensure_ascii=False), flush=True)
    (OUT / "found_round_two.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


def watch(start, engines, pause=10):
    """Both trainings to their end beside the engines; one that falls is started again, also when nothing else runs."""
    trainers, again = [start(g) for g in range(len(JOBS))], [0] * len(JOBS)
    while True:
        codes = [p.poll() for p in trainers]
        for g, code in enumerate(codes):
            if code and again[g] < RESTARTS:
                again[g] += 1
                log(step="a training fell", gpu=g, code=code, time=again[g])
                trainers[g], codes[g] = start(g), None
        if all(codes):  # both failed for good: the engines' readings alone are of no use
            for p in engines:
                p.kill()
        if None not in codes and all(p.poll() is not None for p in engines):
            return trainers, again
        time.sleep(pause)


def everything():
    WORK.mkdir(parents=True, exist_ok=True)
    gpus = one.sh("nvidia-smi -L").strip().splitlines()
    log(step="start", cpus=os.cpu_count(), gpus=gpus, free_gb=round(shutil.disk_usage(WORK).free / 2**30))
    if len(gpus) < 2:
        raise SystemExit("two GPUs are needed: choose GPU T4 x2")
    first_run("cases.jsonl")
    one.sh(f"git clone -q {one.GITHUB} {APP}")
    one.sh(f"git checkout -q {COMMIT}", cwd=APP)
    one.sh(f"git apply --whitespace=nowarn {one.PATCH}", cwd=APP)
    log(step="code", head=one.sh("git rev-parse --short HEAD", cwd=APP).strip(), changed=one.sh("git diff --stat", cwd=APP).strip().splitlines()[-1:])
    one.sh("pip install -q uv")
    one.sh("uv sync --frozen --no-group media --python 3.13", cwd=APP)
    log(step="packages")
    fetch = f"from huggingface_hub import snapshot_download as d; d({one.HF_REPO!r}, revision={one.HF_REV!r}, local_dir='.', allow_patterns={[*one.MODELS, 'models/fusion-multilingual/*']!r})"
    subprocess.run(["uv", "run", "--no-sync", "python", "-c", fetch], cwd=APP, env={**os.environ, "HF_HOME": str(WORK / "hf-download"), "HF_HUB_DISABLE_PROGRESS_BARS": "1"}, check=True)
    log(step="models", files=sorted(p.parent.relative_to(APP / "models").as_posix() for p in (APP / "models").rglob("*.safetensors")))
    here = Path(__file__).resolve()
    env = {**os.environ, "TG6_APP": str(APP), "TG_PARALLEL_SIGNALS": "0", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "TOKENIZERS_PARALLELISM": "false",
           "HF_HOME": str(APP / "runtime" / "hf"), "PYTHONUNBUFFERED": "1", "CUDA_VISIBLE_DEVICES": ""}
    step = lambda script, *a: ["uv", "run", "--no-sync", "python", str(script), *map(str, a)]
    subprocess.run(step(here, "data"), cwd=APP, env=env, check=True)
    env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
    engines = [subprocess.Popen(step(here.parent / "kaggle_short_answer_parts.py", "shard", i, ENGINES), cwd=APP, env={**env, "TG6_OUT": str(WORK / "later")}) for i in range(ENGINES)]
    # expandable segments: batches of every length cut the GPU's memory into pieces, and after some thousand steps no piece held the embeddings
    start = lambda g: subprocess.Popen([sys.executable, str(here), "train", str(g)], env={**os.environ, "CUDA_VISIBLE_DEVICES": str(g), "PYTHONUNBUFFERED": "1", "TOKENIZERS_PARALLELISM": "true",
                                                                                           "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"})
    trainers, again = watch(start, engines)
    log(step="trained and read", trainers=[p.poll() for p in trainers], started_again=again, engines=[p.poll() for p in engines])
    if all(p.poll() for p in trainers) or any(p.poll() for p in engines):
        raise RuntimeError("a step failed")
    env.update({"OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"})
    subprocess.run(step(here, "report"), cwd=APP, env=env, check=True)
    subprocess.run(step(here, "verify"), cwd=APP, env=env, check=True)
    chosen = json.loads((OUT / "tg6_round_two.json").read_text(encoding="utf-8"))["best"].split("/")[0]
    if chosen != "today":  # D-232's own measure through the app, five languages, with the new model
        shutil.move(OLD, WORK / "p6-today")
        shutil.copytree(OUT / f"p6-{chosen}", OLD)
        subprocess.run(step(APP / "scripts" / "evaluate_short_answers_p6.py"), cwd=APP, env={**env, "PYTHONPATH": str(APP / "scripts")}, check=True)
        shutil.copy2(APP / "eval" / "results" / "short_answers_p6_dev.json", OUT / "short_answers_p6_dev.json")
    log(step="finished")


if __name__ == "__main__":
    what = sys.argv[1:] or ["everything"]
    {"everything": everything, "data": data, "train": lambda g: train(int(g)), "report": report, "verify": verify}[what[0]](*what[1:])
