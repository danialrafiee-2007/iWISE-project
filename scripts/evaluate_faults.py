"""Four faults of the check, before and after they were mended (D-407), through the app's own engine.

    python scripts/evaluate_faults.py build --to cases.jsonl.xz          (needs data/raw and data/processed)
    python scripts/evaluate_faults.py run --cases cases.jsonl.xz --to after.jsonl [--sets heal] [--part 0/2] [--hours 10]
    python scripts/evaluate_faults.py tell --before before.jsonl --after after.jsonl

The cases are made by code, always the same ones, none of them seen while the rules were written:
    units  a sentence of Wikipedia (PsiloQA's passages, English and Persian) with a length, weight, time ... : as it stands,
           with the quantity rightly in another unit, and wrongly (ten times too much or too little, or the unit alone changed)
    signs  sentences with a number under or over zero, in frames written for this: the sign left out or put in, the same
           sign written another way, the fall said in words
    heal   a right answer (RAGTruth dev, marked right by people; XQuAD; PsiloQA) with a name or a number changed, beside its
           sources (the right one is there) and beside the sources without the sentences that hold it, so that whatever is
           put in is wrong. The whole healing is run.
    kept   every development answer (RAGTruth, HaluEval, the perturbed ones, agent runs): the ones the new rules touch first,
           and all the others, which must come out the same
"run" knows nothing of before and after: the code on PYTHONPATH is measured. The rows hold no text of a data set.
"""

import argparse
import json
import lzma
import random
import re
import sys
import time
import zlib
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "results" / "faults_20261214.json"
EACH = {"units": {"en": 80, "fa": 60}, "heal": {"ragtruth": 45, "xquad": 45, "fa": 35}}
FA = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")
# from a unit: to, how many of them make one, as it is written after the number
TO = {
    "en": {"m": ("kilometres", 1e-3), "metres": ("kilometres", 1e-3), "meters": ("kilometers", 1e-3), "km": ("m", 1e3), "kilometres": ("metres", 1e3), "kilometers": ("meters", 1e3),
           "cm": ("mm", 10), "mm": ("cm", 0.1), "kg": ("grams", 1e3), "g": ("kg", 1e-3), "tonnes": ("kg", 1e3), "minutes": ("hours", 1 / 60), "hours": ("minutes", 60), "days": ("hours", 24),
           "weeks": ("days", 7), "years": ("months", 12), "months": ("years", 1 / 12), "seconds": ("minutes", 1 / 60), "hectares": ("square kilometres", 0.01), "feet": ("metres", 0.3048), "miles": ("kilometres", 1.609344)},
    "fa": {"متر": ("کیلومتر", 1e-3), "متری": ("کیلومتری", 1e-3), "کیلومتر": ("متر", 1e3), "کیلومتری": ("متری", 1e3), "سانتی‌متر": ("میلی‌متر", 10), "سانتیمتر": ("میلی‌متر", 10), "میلی‌متر": ("سانتی‌متر", 0.1), "میلیمتر": ("سانتیمتر", 0.1),
           "کیلوگرم": ("گرم", 1e3), "گرم": ("کیلوگرم", 1e-3), "دقیقه": ("ساعت", 1 / 60), "ساعت": ("دقیقه", 60), "روز": ("ساعت", 24), "هفته": ("روز", 7), "ماه": ("سال", 1 / 12)},
}
PLACES = {"en": ["Halden", "Vesla", "Marlow", "Tarn", "Orsk", "Lindby", "Brevik", "Colton"], "fa": ["سراب", "اهر", "بروجن", "خلخال", "زنجان", "اقلید", "فریمان", "بناب"]}
# {x}: the number with its sign; {w}: without; a frame with "down" says the fall in words
FRAMES = {
    "en": [
        {"say": "The average January temperature in {p} is {x} °C.", "down": "The average January temperature in {p} is {w} °C below zero."},
        {"say": "The vaccine is stored in {p} at {x} degrees Celsius.", "down": "The vaccine is stored in {p} at {w} degrees Celsius below zero."},
        {"say": "Return on the {p} fund was {x} percent in the third quarter.", "down": "The {p} fund lost {w} percent in the third quarter."},
        {"say": "The operating margin of the {p} mill was {x}% last year.", "down": None},
        {"say": "Economic growth in {p} was {x}% in the spring.", "down": "The economy of {p} shrank by {w}% in the spring."},
        {"say": "Net migration in {p} stood at {x} people for the whole year.", "down": None},
        {"say": "The real interest rate in {p} stood at {x}% in May.", "down": None},
        {"say": "The station at {p} measured {x} degrees Fahrenheit at dawn.", "down": "The station at {p} measured {w} degrees Fahrenheit below zero at dawn."},
        {"say": "The terminal at {p} read {x} volts during the second test.", "down": None},
        {"say": "The {p} club finished the season with a goal balance of {x}.", "down": None},
        {"say": "The salt lake near {p} lies at an elevation of {x} metres.", "down": "The salt lake near {p} lies {w} metres below sea level."},
        {"say": "The {p} branch reported a net result of {x} million euros.", "down": "The {p} branch reported a net loss of {w} million euros."},
        {"say": "The share price of {p} Foods moved {x}% on Friday.", "down": "The share price of {p} Foods fell {w}% on Friday."},
        {"say": "The correlation found at {p} between the two scores was {x}.", "down": None},
    ],
    "fa": [
        {"say": "میانگین دمای دی‌ماه در {p} {x} درجهٔ سانتی‌گراد است.", "down": "میانگین دمای دی‌ماه در {p} {w} درجه زیر صفر است."},
        {"say": "بازده صندوق {p} در فصل سوم {x} درصد بود.", "down": "صندوق {p} در فصل سوم {w} درصد زیان داد."},
        {"say": "رشد اقتصادی {p} در بهار {x} درصد گزارش شد.", "down": "اقتصاد {p} در بهار {w} درصد کاهش یافت."},
        {"say": "دمای انبار واکسن در {p} روی {x} درجه تنظیم شده است.", "down": "دمای انبار واکسن در {p} روی {w} درجه زیر صفر تنظیم شده است."},
        {"say": "حاشیهٔ سود کارخانهٔ {p} در سال گذشته {x} درصد بود.", "down": None},
        {"say": "ارتفاع دریاچهٔ نمک نزدیک {p} {x} متر اعلام شده است.", "down": None},
        {"say": "تفاضل گل تیم {p} در پایان فصل {x} بود.", "down": None},
        {"say": "نرخ بهرهٔ واقعی در {p} در اردیبهشت {x} درصد بود.", "down": None},
    ],
}


def half(group: str) -> str:
    """The cases of the first half may be looked at; the second is only counted."""
    return "first" if zlib.crc32(group.encode()) % 2 == 0 else "second"


def sample(name: str, group: str, answer: str, sources: list[str], question: str | None = None) -> dict:
    return {"id": name, "question": question, "documents": [{"id": f"source{i}", "text": t} for i, t in enumerate(sources, 1)], "answer": answer,
            "meta": {"dataset": "faults", "task": "qa", "split": "dev", "group_id": group}}


# --- build ----------------------------------------------------------------------------------------------------------


def passages() -> dict[str, list[tuple[str, str]]]:
    import pyarrow.parquet as pq

    found: dict[str, dict[str, str]] = {"en": {}, "fa": {}}
    for row in pq.read_table(ROOT / "data/raw/psiloqa/train-00000-of-00001.parquet", columns=["lang", "wiki_title", "wiki_passage"]).to_pylist():
        if row["lang"] in found and len(row["wiki_passage"]) < 4_000:
            found[row["lang"]].setdefault(row["wiki_title"], row["wiki_passage"].replace("\ufeff", ""))
    return {lang: sorted(titles.items()) for lang, titles in found.items()}


def written(value: float, lang: str) -> str | None:
    """A value with at most four figures after the point, or None when it has more."""
    if abs(value - round(value, 4)) > 1e-9 * max(1, abs(value)) or not 0.001 <= value < 1e7:
        return None
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text.translate(FA) if lang == "fa" else text


def units(found: dict, rng: random.Random) -> list[dict]:
    from truth_guardian.text import split_sentences

    out = []
    for lang, texts in found.items():
        pattern = re.compile(rf"(?<![\w.,٫٬/–-])(\d{{1,4}}(?:[.٫]\d+)?) ({'|'.join(sorted(map(re.escape, TO[lang]), key=len, reverse=True))})(?![\w²³/\u200c]| (?:square|cubic|per|مربع|مکعب|در ساعت|بر)\b)")
        texts, taken = rng.sample(texts, len(texts)), 0
        for title, passage in texts:
            for s in split_sentences(passage):
                places = list(pattern.finditer(s.text))
                if taken == EACH["units"][lang] or len(places) != 1 or not 40 <= len(s.text) <= 260 or passage.count(s.text) != 1 or "\n" in s.text.strip():
                    continue
                m = places[0]
                unit, per = TO[lang][m[2]]
                number = float(m[1].translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789.")))
                rough = m[2] in ("feet", "miles")
                value = round(number * per, 1 if number * per < 100 else 0) if rough else number * per
                right = written(value, lang)
                if right is None or number in (0, 1) or 1900 <= number <= 2100:
                    continue
                other = rng.choice(("ten", "tenth", "unit"))
                wrong = written(value * {"ten": 10, "tenth": 0.1}.get(other, 1), lang) if other != "unit" else m[1]
                if wrong is None or wrong == right:
                    wrong = m[1]
                put = lambda n, u: s.text[: m.start()] + f"{n} {u}" + s.text[m.end() :]
                group = f"units:{lang}:{title}"
                for kind, answer in (("as it stands", s.text), ("right", put(right, unit)), ("wrong", put(wrong, unit))):
                    out.append({"set": "units", "language": lang, "kind": kind, "wrong": kind == "wrong", "sample": sample(f"units-{lang}-{taken}-{kind.split()[0]}", group, answer.strip(), [passage])})
                taken += 1
                break
    return out


def signs(found: dict, rng: random.Random) -> list[dict]:
    from truth_guardian.text import split_sentences

    out = []
    for lang, frames in FRAMES.items():
        others = [s.text for _, passage in rng.sample(found[lang], 400) for s in split_sentences(passage)[:1] if 40 < len(s.text) < 200 and "\n" not in s.text]
        signed = (lambda n: f"-{n}", lambda n: f"−{n}", lambda n: f"minus {n}") if lang == "en" else (lambda n: f"منفی {n}", lambda n: f"-{n}", lambda n: f"−{n}")
        for i, frame in enumerate(frames):
            for turn in range(3 if lang == "en" else 4):
                place = rng.choice(PLACES[lang])
                n = rng.choice([str(rng.randint(2, 40)), f"{rng.randint(1, 9)}.{rng.randint(1, 9)}"])
                n = n.translate(FA) if lang == "fa" else n
                say = lambda x: frame["say"].format(p=place, x=x)
                under, way, another = turn % 2 == 0, signed[turn % 3], signed[(turn + 1) % 3]
                source = say(way(n) if under else n)
                beside = [rng.choice(others), source, rng.choice(others)]
                answers = [("as it stands", source), ("other sign", say(n if under else way(n)))]
                if under:
                    answers.append(("written another way", say(another(n))))
                    if frame["down"]:
                        answers.append(("said in words", frame["down"].format(p=place, w=n)))
                for kind, answer in answers:
                    out.append({"set": "signs", "language": lang, "kind": kind, "wrong": kind == "other sign", "sample": sample(f"signs-{lang}-{i}-{turn}-{kind.replace(' ', '-')}", f"signs:{lang}:{i}", answer, [" ".join(beside)])})
    return out


def pair(name: str, lang: str, origin: str, group: str, answer: str, start: int, end: int, new: str, sources: list[str], question: str | None) -> list[dict]:
    """One changed answer beside its sources, and beside them without the sentences that hold the right word."""
    from truth_guardian.text import split_sentences

    old = answer[start:end]
    key = old if any(c.isdigit() for c in old) else old.split()[-1]
    gone = [" ".join(s.text for s in split_sentences(t) if key not in s.text) for t in sources]
    gone = [t for t in gone if t.strip()]
    changed = answer[:start] + new + answer[end:]
    rows = [("whole", sources)] + ([("gone", gone)] if sum(map(len, gone)) > 80 else [])
    return [{"set": "heal", "language": lang, "kind": kind, "origin": origin, "wrong": True, "right": old, "put": new, "sample": sample(f"heal-{name}-{kind}", group, changed, docs, question)} for kind, docs in rows]


def heals(found: dict, rng: random.Random) -> list[dict]:
    from truth_guardian.schema import read_jsonl
    from truth_guardian.symbolic import _ner
    from truth_guardian.text import split_sentences

    labels, out = ("PERSON", "ORG", "GPE", "LOC", "DATE", "CARDINAL", "FAC"), []
    other = lambda text: "".join(rng.choice("123456789") if c.isdigit() else c for c in text)

    def english(origin: str, items: list[tuple[str, str, list[str], str | None]]) -> None:
        named = [(item, [e for e in _ner()(item[1]).ents if e.label_ in labels and any(e.text in t for t in item[2]) and len(e.text) > 2]) for item in items]
        pool: dict[str, set[str]] = defaultdict(set)
        for _, ents in named:
            for e in ents:
                pool[e.label_].add(e.text)
        taken = 0
        for (group, answer, sources, question), ents in named:
            if taken == EACH["heal"][origin] or not ents:
                continue
            e, everything = rng.choice(ents), " ".join(sources)
            new = other(e.text) if any(c.isdigit() for c in e.text) else next((n for n in rng.sample(sorted(pool[e.label_]), min(60, len(pool[e.label_]))) if n not in everything and not any(c.isdigit() for c in n)), None)
            if new is None or new in everything:
                continue
            out.extend(pair(f"{origin}-{taken}", "en", origin, group, answer, e.start_char, e.end_char, new, sources, question))
            taken += 1

    dev = [s for s in read_jsonl(ROOT / "data/processed/ragtruth_dev.jsonl") if s.labels.response == "grounded" and len(s.answer) < 900 and sum(len(d.text) for d in s.documents) < 6_000 and s.meta.task != "data2text"]
    english("ragtruth", [(s.meta.group_id, s.answer, [d.text for d in s.documents], s.question) for s in rng.sample(dev, min(len(dev), 300))])
    quad = []
    for article in json.loads((ROOT / "data/raw/xquad/xquad.en.json").read_text(encoding="utf-8"))["data"]:
        for paragraph in article["paragraphs"]:
            sentences = [s.text for s in split_sentences(paragraph["context"]) if 50 < len(s.text) < 300]
            if len(sentences) >= 3:
                quad.append((f"xquad:{paragraph['context'][:60]}", rng.choice(sentences), [paragraph["context"]], None))
    english("xquad", rng.sample(quad, len(quad)))
    taken = 0
    for title, passage in rng.sample(found["fa"], len(found["fa"])):
        sentences = [s.text for s in split_sentences(passage) if 40 < len(s.text) < 260]
        numbers = [(s, m) for s in sentences for m in re.finditer(r"(?<![\w٫٬.,])[۰-۹]{2,4}(?![\w٫٬.,])", s)]
        if taken == EACH["heal"]["fa"] or len(sentences) < 3 or not numbers:
            continue
        s, m = rng.choice(numbers)
        new = "".join(rng.choice("۱۲۳۴۵۶۷۸۹") for _ in m.group())
        if new in passage:
            continue
        out.extend(pair(f"fa-{taken}", "fa", "fa", f"fa:{title}", s.strip(), m.start() - (len(s) - len(s.lstrip())), m.end() - (len(s) - len(s.lstrip())), new, [passage], None))
        taken += 1
    return out


def kept(rng: random.Random) -> list[dict]:
    """Every development answer, whole: those the new rules touch at all, then the others, shuffled."""
    from truth_guardian.mismatch import _index, _singular, other_sign
    from truth_guardian.quantities import beside
    from truth_guardian.schema import read_jsonl
    from truth_guardian.text import split_sentences

    touched, others, read = [], [], Counter()
    for name in ("ragtruth_dev", "xdev_halueval_qa", "xdev_halueval_dialogue", "xdev_halueval_summary", "perturb_dev", "tg_agent_dev", "agenthallu_dev"):
        for s in read_jsonl(ROOT / "data" / "processed" / f"{name}.jsonl"):
            read[name] += 1
            sources, bm25 = _index(tuple(d.text for d in s.documents if d.source != "question"))
            hit = bool(beside(s).written) or bool(sources) and any(other_sign(x.text, sources, bm25.scores(_singular(x.text))).confirmed for x in split_sentences(s.answer) if any(c.isdigit() for c in x.text))
            row = {"set": "kept", "language": "en", "kind": "touched" if hit else "not touched", "origin": name, "wrong": s.labels.response == "hallucinated", "sample": json.loads(s.model_dump_json(exclude_none=True))}
            (touched if hit else others).append(row)
    print(json.dumps({"read": read, "touched": Counter(r["origin"] for r in touched)}), flush=True)
    return touched + rng.sample(others, len(others))


def build(to: Path) -> None:
    rng, found = random.Random("faults"), passages()
    rows = [*units(found, rng), *signs(found, rng), *heals(found, rng), *kept(rng)]
    for r in rows:
        r["half"] = half(r["sample"]["meta"]["group_id"])
    to.write_bytes(lzma.compress("\n".join(json.dumps(r, ensure_ascii=False) for r in rows).encode("utf-8"), preset=9))
    print(len(rows), "cases,", to.stat().st_size // 1024, "KB;", Counter((r["set"], r["language"], r["kind"]) for r in rows))


# --- run ------------------------------------------------------------------------------------------------------------


def cases(path: Path) -> list[dict]:
    data = path.read_bytes()
    data = lzma.decompress(data) if data[:6] == b"\xfd7zXZ\x00" else data  # Kaggle may have unpacked it
    return [json.loads(line) for line in data.decode("utf-8").split("\n") if line]


def healed(row: dict, healing) -> dict:
    """What the healing put in, and whether it is the right word."""
    new = [c for changes in healing.changes for c in changes if c.new]
    right = row["right"] in healing.answer
    put = [c for c in new if c.reason.startswith("replaced")]
    return {"after": healing.reports[-1].verdict, "risk_after": round(healing.reports[-1].risk, 4), "put_in": len(put), "whole_sentence": sum("sentence" in c.reason for c in put),
            "right_back": right, "wrong_left": row["put"] in healing.answer, "rounds": len(healing.changes), "removed": sum(not c.new for changes in healing.changes for c in changes)}


def run(path: Path, to: Path, part: str, sets: list[str] | None, hours: float) -> None:
    """Each case through the engine; what is already in the file is not asked again, and it ends when the hours are over."""
    from truth_guardian.schema import Sample
    from truth_guardian.web.engine import Engine

    k, n = map(int, part.split("/"))
    rows, until = [r for i, r in enumerate(cases(path)) if i % n == k and (not sets or r["set"] in sets)], time.time() + hours * 3600
    done = {json.loads(line)["id"] for line in to.read_text(encoding="utf-8").splitlines()} if to.exists() else set()
    engine = Engine(ROOT, readers=False)
    engine.load()
    with open(to, "a", encoding="utf-8") as f:
        for i, row in enumerate(rows):
            s = Sample.model_validate(row["sample"])
            if s.id in done:
                continue
            if time.time() > until:
                print("the hours are over", flush=True)
                break
            started = time.time()
            told = {"id": s.id, **{key: row.get(key) for key in ("set", "language", "kind", "origin", "wrong", "half")}}
            try:
                if row["set"] == "heal":
                    healing = engine.heal(s)
                    report = healing.reports[0]
                    told |= healed(row, healing)
                else:
                    report = engine.analyze(s)
                told |= {"verdict": report.verdict, "risk": round(report.risk, 4), "flagged": sum(c.status not in ("supported", "contested") for c in report.claims)}
            except Exception as e:  # counted, never dropped
                told |= {"verdict": "failed", "error": f"{type(e).__name__}: {e}"[:200]}
            f.write(json.dumps(told | {"seconds": round(time.time() - started, 1)}, ensure_ascii=False) + "\n")
            f.flush()
            if i % 50 == 0:
                print(f"{i}/{len(rows)} {s.id} {told['verdict']} {time.time() - started:.1f}s", flush=True)
    print("over", flush=True)


# --- tell -----------------------------------------------------------------------------------------------------------


def told(rows: list[dict]) -> dict:
    """Per set, language and kind: how many come out right. A wrong answer is right when it is not called grounded, a right one when it is."""
    out: dict = {}
    for which in ("first", "second", "both"):
        mine = [r for r in rows if which in (r["half"], "both")]
        found: dict[str, list[dict]] = defaultdict(list)
        for r in mine:
            found[" | ".join(x for x in (r["set"], r["language"], r.get("origin"), r["kind"]) if x)].append(r)
        table = {}
        for name, group in sorted(found.items()):
            line = {"cases": len(group), "failed": sum(r["verdict"] == "failed" for r in group)}
            if name.startswith("heal"):
                line |= {"put in": sum(r.get("put_in", 0) > 0 for r in group), "right word back": sum(bool(r.get("right_back")) for r in group),
                         "something wrong put in": sum(r.get("put_in", 0) > 0 and not r.get("right_back") for r in group),
                         "and called grounded": sum(r.get("put_in", 0) > 0 and not r.get("right_back") and r.get("after") == "grounded" for r in group)}
            else:
                line |= {"as it should be": sum((r["verdict"] != "grounded") == r["wrong"] for r in group), "called hallucinated": sum(r["verdict"] == "hallucinated" for r in group)}
            table[name] = line
        out[which] = table
    return out


def tell(before: Path, after: Path) -> None:
    read = lambda p: {r["id"]: r for r in map(json.loads, p.read_text(encoding="utf-8").splitlines())}
    old, new = read(before), read(after)
    both = sorted(old.keys() & new.keys())
    print(json.dumps({"before": len(old), "after": len(new), "in both": len(both)}))
    b, a = told([old[i] for i in both]), told([new[i] for i in both])
    for name in a["both"]:
        print(f"{name:34}", *(f"{key}: {b['both'][name][key]} -> {value}" if key != "cases" else f"{value} cases" for key, value in a["both"][name].items()), sep="  ")
    moved = [i for i in both if old[i]["set"] == "kept" and old[i]["kind"] == "not touched" and (old[i]["verdict"], old[i].get("risk")) != (new[i]["verdict"], new[i].get("risk"))]
    print("not touched, yet told otherwise:", moved)
    columns = ["id", "set", "language", "kind", "origin", "wrong", "half", "verdict", "risk", "after", "risk_after", "put_in", "whole_sentence", "right_back"]
    result = {"about": " ".join(__doc__.split("\n\n")[0].split()), "measured": "2026-12-14", "before": b, "after": a, "not_touched_yet_told_otherwise": moved, "columns": columns,
              "rows": {"before": [[old[i].get(c) for c in columns] for i in both], "after": [[new[i].get(c) for c in columns] for i in both]}}
    OUT.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n["), encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("do", choices=("build", "run", "tell"))
    for name in ("--cases", "--to", "--before", "--after"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--part", default="0/1")
    parser.add_argument("--sets", nargs="*", help="these sets alone")
    parser.add_argument("--hours", type=float, default=24)
    given = parser.parse_args()
    if given.do == "build":
        build(given.to)
    elif given.do == "run":
        run(given.cases, given.to, given.part, given.sets, given.hours)
    else:
        tell(given.before, given.after)


if __name__ == "__main__":
    sys.exit(main())
