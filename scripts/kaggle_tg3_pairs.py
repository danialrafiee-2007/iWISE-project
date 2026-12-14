"""Truth Guardian training, TG3 (P3) round three, here on the CPU: the new pairs, and every pair to be scored (D-408).

TG3 lets through a right value said of the wrong thing ("the bridge was designed by" the tunnel's engineer), a wrong
cause ("cancelled because the singer was ill"), a changed sign and a wrongly converted unit. The pairs are made by code
from passages no measure of the project uses: whole articles of the app's offline encyclopedia, taken at random, the
sources of RAGTruth's training answers and PsiloQA's English passages, without those scripts/evaluate_faults.py takes
its cases from. Every wrong sentence has its right one beside it, with the same evidence, so that the evidence alone
tells nothing.
    borrowed  a name, place, date or number of one sentence put in the place of another sentence's, both in the evidence
    cause     the reason given for something replaced by the reason another sentence gives
    sign      a number under zero said over it, or the other way round, in frames of their own
    unit      a quantity converted wrongly; the right conversion beside the evidence as the app writes it ("0.65 km (650 m)")
Writes runtime/tmp/tg3/: new_train-NN.jsonl.gz, new_dev.jsonl.gz (10 % of the groups, never trained on), a line a pair:
{id, group, kind, premise, right, wrong} (and premise_right where it differs), and app_dev.jsonl.gz (the evidence and sentence
TG3 reads for each HaluEval development answer, as the app picks them). Each file fits the browser's 10 MB upload limit.
"""

import argparse
import gzip
import json
import random
import re
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "runtime" / "tmp" / "tg3"
MOST = {"borrowed": 70_000, "cause": 14_000, "sign": 3_000, "unit": 6_000}  # pairs of a right sentence and a wrong one
ARTICLES, PART = 30_000, 24_000
LABELS = ("PERSON", "ORG", "GPE", "LOC", "NORP", "FAC", "DATE", "CARDINAL", "MONEY", "PERCENT", "QUANTITY", "TIME", "ORDINAL", "EVENT", "WORK_OF_ART")
CAUSE = re.compile(r"\b(because of|because|due to|as a result of|owing to|thanks to|caused by|resulting from|in order to|in response to|following)\s+([^,.;:()\n]{12,110})(?=[,.;])", re.I)
NAMES = ["Rowan", "Selby", "Torvik", "Almere", "Kestrel", "Dunmore", "Ostrava", "Bexley", "Fenwick", "Larkin", "Merrow", "Quill"]
SIGNS = [
    ("Overnight the thermometer in {p} showed {x} °C.", "Overnight it was {w} °C below zero in {p}."),
    ("The lake at {p} had a surface temperature of {x} degrees in March.", None),
    ("{p} Holdings posted a profit margin of {x}% for the year.", None),
    ("Output at the {p} plant changed by {x}% compared with 2023.", "Output at the {p} plant fell by {w}% compared with 2023."),
    ("The fund managed by {p} returned {x}% in October.", "The fund managed by {p} lost {w}% in October."),
    ("Prices in {p} rose by {x} percent in the year to June.", None),
    ("The account of the {p} society stood at {x} euros at the end of May.", "The account of the {p} society was overdrawn by {w} euros at the end of May."),
    ("Consumer confidence in {p} was measured at {x} points.", None),
    ("The {p} team's net rating this season is {x}.", None),
    ("The sample from {p} had a freezing point of {x} degrees Celsius.", "The sample from {p} froze at {w} degrees Celsius below zero."),
    ("The annual balance of the {p} glacier was {x} metres.", "The {p} glacier lost {w} metres over the year."),
    ("Population growth in {p} was {x}% last year.", "The population of {p} shrank by {w}% last year."),
]


def articles(project: Path) -> list[tuple[str, str]]:
    """ARTICLES whole articles of the encyclopedia at random, as the app reads their prose; kept in out/ once read. Where
    out/ holds articles.txt, the names of those read once, the very same ones are taken (Kaggle)."""
    import urllib.parse
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor

    from truth_guardian.rag.encyclopedia import FILES, Encyclopedia, text_of

    kept = OUT / "articles.jsonl"
    if not kept.exists():
        files = tuple(f for f in FILES if (project / "runtime/encyclopedia" / f).exists())
        one = Encyclopedia(project / "runtime/encyclopedia", next((project / "runtime/kiwix").glob("kiwix-serve*")), files)
        names = (OUT / "articles.txt").read_text(encoding="utf-8").split("\n") if (OUT / "articles.txt").exists() else None
        one.start()
        try:
            whole = min(one.books, key=lambda b: "mini" in json.dumps(b))  # the file that keeps whole articles

            def read(n: int) -> tuple[str, str] | None:
                try:
                    page = f"{whole['content']}/{urllib.parse.quote(names[n].replace(' ', '_'))}" if names else f"/random?content={whole['content'].rsplit('/', 1)[-1]}"
                    with urllib.request.urlopen(one.base + page, timeout=30) as reply:
                        return urllib.parse.unquote(urllib.parse.urlsplit(reply.geturl()).path.rsplit("/", 1)[-1]).replace("_", " "), text_of(reply.read().decode("utf-8", "replace"))
                except (OSError, ValueError):
                    return None

            with ThreadPoolExecutor(6) as pool:
                found = dict(p for p in pool.map(read, range(len(names) if names else ARTICLES)) if p and len(p[1]) > 1_200)
        finally:
            one.close()
        kept.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in found.items()), encoding="utf-8", newline="\n")
    return [tuple(json.loads(line)) for line in open(kept, encoding="utf-8")]


def passages(project: Path) -> list[tuple[str, str]]:
    import pyarrow.parquet as pq

    sys.path += [str(project / "scripts")]
    import evaluate_faults

    taken = {r["sample"]["meta"]["group_id"].split(":")[-1] for r in evaluate_faults.cases(project / "runtime/tmp/five/cases.jsonl.xz") if r["set"] in ("units", "heal")}
    found = {}
    for line in open(project / "data/processed/ragtruth_train.jsonl", encoding="utf-8"):
        s = json.loads(line)
        if s["meta"]["task"] != "data2text":
            for d in s["documents"]:
                if d.get("source") != "question" and len(d["text"]) > 250:
                    found.setdefault(d["text"], "rag:" + s["meta"]["group_id"])
    for row in pq.read_table(project / "data/raw/psiloqa/train-00000-of-00001.parquet", columns=["lang", "wiki_title", "wiki_passage"]).to_pylist():
        if row["lang"] == "en" and row["wiki_title"] not in taken and 300 < len(row["wiki_passage"]) < 6_000:
            found.setdefault(row["wiki_passage"].replace("\ufeff", ""), "wiki:" + row["wiki_title"])
    for title, text in articles(project):  # an article in stretches of some 4,000 letters, three at most
        if title not in taken:
            for at in range(0, min(len(text), 12_000), 4_000):
                found.setdefault(text[at : at + 4_000], "encyclopedia:" + title)
    print(Counter(group.split(":")[0] for group in found.values()), flush=True)
    return [(group, text) for text, group in found.items()]


def evidence(sentences: list[str], must: list[int], rng: random.Random) -> str:
    """Up to five sentences in their order, these among them, as premises() gives TG3."""
    others = [i for i in range(len(sentences)) if i not in must]
    chosen = sorted({*must, *rng.sample(others, min(len(others), 5 - len(set(must))))})
    return " ".join(sentences[i] for i in chosen)


def build(project: Path) -> list[dict]:
    from truth_guardian.quantities import beside, read, same
    from truth_guardian.schema import Document, Sample
    from truth_guardian.symbolic import _ner
    from truth_guardian.text import split_sentences

    rng, rows, count = random.Random("round three"), [], Counter()
    texts = passages(project)
    rng.shuffle(texts)
    print(len(texts), "passages", flush=True)

    def both(kind: str, group: str, premise: str, right: str, wrong: str) -> None:
        count[kind] += 1
        rows.append({"id": f"{kind}-{count[kind]}", "group": group, "kind": kind, "premise": premise, "right": " ".join(right.split()), "wrong": " ".join(wrong.split())})

    per = {"to": {"km": ("m", 1e3), "kilometres": ("metres", 1e3), "kilometers": ("meters", 1e3), "m": ("km", 1e-3), "metres": ("kilometres", 1e-3), "meters": ("kilometers", 1e-3), "kg": ("g", 1e3), "minutes": ("hours", 1 / 60),
                  "hours": ("minutes", 60), "days": ("hours", 24), "weeks": ("days", 7), "years": ("months", 12), "cm": ("mm", 10), "mm": ("cm", 0.1), "miles": ("kilometres", 1.609344), "feet": ("metres", 0.3048)}}["to"]
    unit = re.compile(rf"(?<![\w.,/–-])(\d{{1,4}}(?:\.\d+)?) ({'|'.join(sorted(per, key=len, reverse=True))})(?![\w²³/]| (?:square|cubic|per)\b)")
    reasons: list[tuple[str, str]] = []
    for group, text in texts:
        sentences = [s.text.strip() for s in split_sentences(text) if 35 < len(s.text.strip()) < 330 and "\n" not in s.text.strip()]
        if len(sentences) < 3:
            continue
        if count["cause"] < MOST["cause"]:
            for i, s in enumerate(sentences):
                m = CAUSE.search(s)
                if m and reasons:
                    fits = [r for word, r in reasons[-400:] if word == m[1].lower() and r.lower() not in text.lower()]
                    inside = [n[2].strip() for j, t in enumerate(sentences) if j != i and (n := CAUSE.search(t)) and n[1].lower() == m[1].lower()]
                    other = inside[0] if inside else rng.choice(fits) if fits else None
                    if other and other != m[2].strip():
                        both("cause", group, evidence(sentences, [i], rng), s, s[: m.start(2)] + other + s[m.end(2) :])
            reasons += [(m[1].lower(), m[2].strip()) for s in sentences if (m := CAUSE.search(s))]
        if count["unit"] < MOST["unit"]:
            for i, s in enumerate(sentences):
                m = unit.search(s)
                if not m or 1900 <= float(m[1]) <= 2100 or float(m[1]) in (0, 1):
                    continue
                name, much = per[m[2]]
                value = float(m[1]) * much
                say = lambda v: f"{v:.4f}".rstrip("0").rstrip(".") if v < 1e7 and abs(v - round(v, 4)) < 1e-9 * max(1, v) else None
                value = round(value, 1) if m[2] in ("miles", "feet") else value
                right, wrong = say(value), rng.choice([say(value * 10), say(value * 0.1), m[1], say(round(value * rng.choice((1.5, 0.6, 2, 0.4)), 1))])
                if not right or not wrong or right == wrong:
                    continue
                put = lambda n: s[: m.start()] + f"{n} {name}" + s[m.end() :]
                premise = evidence(sentences, [i], rng)
                mended = beside(Sample(id="x", documents=[Document(id="d", text=premise)], answer=put(right), meta=dict(dataset="t", task="qa", split="train", group_id="x")))
                if not mended.written or same(read(put(wrong))[0], read(put(right))[0]):
                    continue
                both("unit", group, premise, put(right), put(wrong))
                rows[-1]["premise_right"] = mended.sample.documents[0].text
                break
        if count["borrowed"] < MOST["borrowed"]:
            ents = [[(e.text, e.label_, e.start_char, e.end_char) for e in doc.ents if e.label_ in LABELS] for doc in _ner().pipe(sentences[:14])]
            at = defaultdict(list)
            for i, found in enumerate(ents):
                for e in found:
                    at[e[1]].append((i, e))
            pairs = [(i, e, j, f) for group_ in at.values() for i, e in group_ for j, f in group_ if i != j and e[0].lower() not in sentences[j].lower() and f[0].lower() not in sentences[i].lower() and not ({*e[0].lower().split()} & {*f[0].lower().split()} - {"the", "of", "and"})]
            rng.shuffle(pairs)
            used = set()
            for i, e, j, f in pairs:
                if len(used) == 3:
                    break
                if i in used:
                    continue
                used.add(i)
                both("borrowed", group, evidence(sentences, [i, j], rng), sentences[i], sentences[i][: e[2]] + f[0] + sentences[i][e[3] :])
        if all(count[k] >= MOST[k] for k in ("borrowed", "cause", "unit")):
            break
    plain = [s.text for _, text in texts[:600] for s in split_sentences(text)[:2] if 40 < len(s.text) < 200 and "\n" not in s.text]
    while count["sign"] < MOST["sign"]:
        frame = rng.randrange(len(SIGNS))
        say, down = SIGNS[frame]
        place, n = rng.choice(NAMES), rng.choice([str(rng.randint(2, 60)), f"{rng.randint(1, 15)}.{rng.randint(1, 9)}"])
        ways = [f"-{n}", f"−{n}", f"minus {n}"]
        under = rng.random() < 0.6
        x = rng.choice(ways) if under else n
        source = say.format(p=place, x=x)
        right = rng.choice([say.format(p=place, x=rng.choice(ways)), down.format(p=place, w=n)] if under and down else [say.format(p=place, x=rng.choice(ways) if under else n)])
        wrong = say.format(p=place, x=n if under else rng.choice(ways))
        around = [rng.choice(plain), source, *rng.sample(plain, 2)]
        both("sign", f"sign:{frame}", " ".join(around), right, wrong)
    return rows


def app_dev(project: Path) -> list[dict]:
    """What TG3 reads for HaluEval's development answers, with the stored score's order."""
    from truth_guardian.schema import read_jsonl
    from truth_guardian.signals import premises
    from truth_guardian.text import split_sentences

    rows = []
    for name in ("xdev_halueval_qa", "xdev_halueval_dialogue", "xdev_halueval_summary"):
        for s in read_jsonl(project / "data/processed" / f"{name}.jsonl"):
            sentences = split_sentences(s.answer)
            rows += [{"id": f"{s.id}#{i}", "set": name, "premise": p, "hypothesis": x.text} for i, (p, x) in enumerate(zip(premises(s, sentences), sentences))]
    return rows


def write(name: str, rows: list[dict]) -> None:
    with gzip.open(OUT / name, "wt", encoding="utf-8", newline="\n", compresslevel=9) as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    print(name, len(rows), (OUT / name).stat().st_size // 1024, "KB", Counter(r.get("kind", r.get("set")) for r in rows), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", type=Path, required=True, help="the project's folder, with its data")
    project = parser.parse_args().project.resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = build(project)
    aside = lambda r: zlib.crc32(r["group"].encode()) % 100 < 10 if not r["group"].startswith("sign:") else r["group"] in ("sign:4", "sign:9")
    train = [r for r in rows if not aside(r)]
    random.Random(2).shuffle(train)
    for old in OUT.glob("new_train*"):
        old.unlink()
    for n, at in enumerate(range(0, len(train), PART)):
        write(f"new_train-{n:02d}.jsonl.gz", train[at : at + PART])
    write("new_dev.jsonl.gz", [r for r in rows if aside(r)])
    rng = random.Random(1)
    for r in rng.sample([r for r in rows if r["kind"] == "cause"], 6):
        print("cause |", r["wrong"][:200], "|| right:", r["right"][:200])
    write("app_dev.jsonl.gz", app_dev(project))


if __name__ == "__main__":
    sys.exit(main())
