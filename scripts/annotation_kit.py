"""Human evaluation kit: two team members judge the same sentences without talking; agreement is Cohen's kappa.

Each person first reads a sentence and its sources and says whether the sources back it, before the Guardian's word is
shown (D-417): a person who sees the verdict first leans towards it. Only then come the Guardian's verdict, the words it
marks and the source sentence it shows, with two questions on them.

  export   checks RAGTruth dev answers with the whole Guardian as the site runs it, takes sentences it flagged and
           sentences it passed, and writes them through `write`
  rebuild  writes the files again from the sentences already in eval/annotation/claims_A.csv, without the Guardian, while
           no answer is in them (D-417 made the forms of D-414 this way)
  score    reads both filled files: kappa for each question, how often each person and both find the Guardian right, how
           both and the Guardian match RAGTruth's own labels, and what the two do not agree on

`write` puts the same sentences in eval/annotation/claims_A.csv and claims_B.csv, with the empty columns to fill, and in
data/annotation/form_A.html and form_B.html, one page for each person that needs no server and no internet: it keeps the
answers in the browser and gives the filled file. The pages hold whole sources, so they are not in git (data/ is not).

See docs/ANNOTATION_GUIDE.md for what each answer means.
"""

import argparse
import csv
import html
import json
import random
from pathlib import Path

from sklearn.metrics import cohen_kappa_score

from truth_guardian.schema import Sample, read_jsonl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "annotation"
FORMS = ROOT / "data" / "annotation"
DATA = ROOT / "data" / "processed" / "ragtruth_dev.jsonl"
PEOPLE = ("A", "B")
QUESTIONS = {
    "sources_back": ("yes", "partly", "no", "unsure"),
    "type_right": ("yes", "no", "na"),
    "explanation_helpful": ("1", "2", "3", "4", "5"),
}
BASE = ["claim_id", "task", "claim", "verdict", "marked_words", "type", "explanation", "evidence", "fix"]
FIELDS = [*BASE, *QUESTIONS, "notes"]
PER_ANSWER = 2  # sentences of each kind taken from one answer, so that no long answer fills the form


def rows_of(sample: Sample, report) -> list[dict]:
    """One row for each sentence of a checked answer; a contested one, where the sources disagree, is left out."""
    return [
        {
            "claim_id": f"{sample.id}#{i}",
            "task": sample.meta.task,
            "claim": c.text,
            "verdict": "passed" if c.status == "supported" else c.status,
            "marked_words": " | ".join(sample.answer[a:b] for a, b in c.spans),
            "type": c.type.value if c.type else "",
            "explanation": c.explanation if c.status != "supported" else "",
            "evidence": c.evidence.text if c.evidence else "",
            "fix": "; ".join(f"{f.original} -> {f.replacement}" for f in c.fixes if f.replacement),
        }
        for i, c in enumerate(report.claims)
        if c.status != "contested"
    ]


def chosen(checked: dict[str, list[dict]], flagged: int, passed: int, rng: random.Random) -> list[dict]:
    """`flagged` and `passed` sentences at random, at most PER_ANSWER of each kind from an answer, in a mixed order."""
    out = []
    for wanted, keep in ((flagged, lambda row: row["verdict"] != "passed"), (passed, lambda row: row["verdict"] == "passed")):
        pool = []
        for rows in checked.values():
            own = [row for row in rows if keep(row)]
            pool += rng.sample(own, min(PER_ANSWER, len(own)))
        out += rng.sample(pool, min(wanted, len(pool)))
    rng.shuffle(out)
    return out


def enough(checked: dict[str, list[dict]], flagged: int, passed: int) -> bool:
    """Whether the answers checked so far hold the sentences the form needs."""
    count = lambda keep: sum(min(PER_ANSWER, sum(keep(row) for row in rows)) for rows in checked.values())
    return count(lambda row: row["verdict"] != "passed") >= flagged and count(lambda row: row["verdict"] == "passed") >= passed


def filled(rows) -> bool:
    """Whether any answer or note is in these rows, under today's questions or those of an older form."""
    return any(value and value.strip() for row in rows for name, value in row.items() if name not in BASE)


def answered_files() -> bool:
    return any(filled(read(f"claims_{p}.csv").values()) for p in PEOPLE if (OUT / f"claims_{p}.csv").exists())


def samples_of(ids: set[str]) -> dict[str, Sample]:
    return {s.id: s for s in read_jsonl(DATA) if s.id in ids}


def export(flagged: int, passed: int, seed: int) -> None:
    from truth_guardian.web.engine import Engine

    if answered_files():
        raise SystemExit("a form is already being filled: take claims_A.csv and claims_B.csv away first")
    rng, by_task = random.Random(seed), {}
    for sample in read_jsonl(DATA):
        by_task.setdefault(sample.meta.task, []).append(sample)
    # One answer of each task in turn, in a random order, until the form has its sentences.
    order = [s for turn in zip(*(rng.sample(samples, min(map(len, by_task.values()))) for samples in by_task.values())) for s in turn]
    engine = Engine(ROOT, readers=False)
    engine.load()
    checked, picked = {}, {}
    for sample in order:
        if enough(checked, flagged, passed):
            break
        picked[sample.id] = sample
        checked[sample.id] = rows_of(sample, engine.analyze(sample))
        print(len(checked), sample.id, flush=True)
    selected = chosen(checked, flagged, passed, rng)
    write(selected, picked)
    print(f"{len(selected)} sentences ({sum(r['verdict'] != 'passed' for r in selected)} flagged) of {len(picked)} answers checked with {engine.version}")


def rebuild(samples: dict[str, Sample] | None = None) -> None:
    """The files again from the sentences already chosen, while nobody has answered."""
    if answered_files():
        raise SystemExit("a form is already being filled: its answers would be lost")
    selected = [{name: row.get(name) or "" for name in BASE} for row in read("claims_A.csv").values()]
    write(selected, samples or samples_of({row["claim_id"].split("#")[0] for row in selected}))
    print(f"{len(selected)} sentences ({sum(r['verdict'] != 'passed' for r in selected)} flagged) written again")


def write(selected: list[dict], samples: dict[str, Sample]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for person in PEOPLE:
        with (OUT / f"claims_{person}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows({**{name: row.get(name, "") for name in BASE}, **dict.fromkeys(QUESTIONS, ""), "notes": ""} for row in selected)
    FORMS.mkdir(parents=True, exist_ok=True)
    (FORMS / "form.html").unlink(missing_ok=True)  # D-414's one form for both, which asked who was filling it
    for person in PEOPLE:
        (FORMS / f"form_{person}.html").write_text(form(selected, samples, person), encoding="utf-8", newline="\n")


def form(selected: list[dict], samples: dict[str, Sample], person: str) -> str:
    """One person's form as one page that needs no server and no internet."""
    items = []
    for row in selected:
        sample = samples[row["claim_id"].split("#")[0]]
        items.append({**row, "question": sample.question or "", "sources": [d.text for d in sample.documents], "answer": sample.answer})
    data = json.dumps({"items": items, "fields": FIELDS, "questions": QUESTIONS, "person": person}, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.replace("__TITLE__", html.escape(f"Truth Guardian: is the Guardian right? (person {person})")).replace("__DATA__", data)


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__</title>
<style>
body{font:16px/1.55 system-ui,"Segoe UI",sans-serif;margin:0;background:#f3f7f4;color:#1c2b23}
main{max-width:1500px;margin:auto;padding:16px 20px;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px}
header{position:sticky;top:0;background:#e2efe7;padding:10px 20px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;border-bottom:1px solid #bcd3c5}
section{background:#fff;border:1px solid #cfded5;border-radius:12px;padding:16px}
.source{max-height:72vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
mark{background:#ffe08a}.bad{background:#ffc9c4}
h2{font-size:15px;margin:14px 0 4px;color:#3b5a49}h2:first-child{margin-top:0}
.row{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 10px}
button{font:inherit;padding:7px 14px;border:1px solid #8fb3a0;border-radius:9px;background:#fff;color:inherit;cursor:pointer}
button[aria-pressed=true]{background:#1f7a4d;color:#fff;border-color:#1f7a4d}button:focus-visible{outline:3px solid #f0a34a}
button:disabled{cursor:default}button:disabled:not([aria-pressed=true]){opacity:.55}
.wait{background:#f6f1e3;border:1px solid #e3d6ad;border-radius:9px;padding:8px 12px;margin:10px 0}
textarea{width:100%;box-sizing:border-box;font:inherit;min-height:52px}.fa{direction:rtl;unicode-bidi:isolate;color:#4b6557;font-size:14px}
@media(max-width:900px){main{grid-template-columns:1fr}}
</style></head><body>
<header><b id="who"></b><span id="place"></span><button id="back">Back</button><button id="next">Next</button><button id="save">Save my file</button><span id="said" role="status"></span></header>
<main><section><h2>The sentence of the AI answer</h2><div id="claim"></div><div id="told"></div><div id="asked"></div>
<h2>Notes (optional)</h2><textarea id="notes" aria-label="Notes"></textarea></section>
<section><h2>The question</h2><div id="question"></div><h2 id="sourcesHead"></h2><div class="source" id="source" tabindex="0"></div></section></main>
<script type="application/json" id="data">__DATA__</script>
<script>
const { items, fields, questions, person } = JSON.parse(document.getElementById("data").textContent);
const el = (id) => document.getElementById(id), esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const key = `tg-annotation2-${person}-${items.length}-${items[0].claim_id}`, kept = JSON.parse(localStorage.getItem(key) || "{}");
const ASK = {
  sources_back: ["Judged only by the sources, not by what you know of the world: do they back this sentence?", "فقط بر پایهٔ منابع، نه دانستهٔ خودتان: منابع این جمله را تأیید می‌کنند؟"],
  type_right: ["Do the verdict and the type name the fault rightly? (na: the sentence has no fault)", "نوع ایراد درست گفته شده است؟ (اگر جمله ایرادی ندارد: na)"],
  explanation_helpful: ["Would the explanation and the source sentence help a person see the fault and mend it? (1: useless, 5: fully clear)", "توضیح و جملهٔ منبع چقدر کمک می‌کند؟ (۱: هیچ، ۵: کاملا روشن)"],
};
const FA = { yes: "بله", partly: "بخشی", no: "نه", unsure: "مطمئن نیستم" };
let at = Math.max(0, items.findIndex((i) => !done(i)));
function needed(item) { return item.verdict === "passed" ? ["sources_back"] : Object.keys(questions); }
function done(item) { return needed(item).every((q) => kept[item.claim_id]?.[q]); }
function markIn(text, words, cls) { let out = esc(text); for (const w of words.filter(Boolean)) out = out.split(esc(w)).join(`<mark class="${cls}">${esc(w)}</mark>`); return out; }
function draw() {
  // Until the person has said whether the sources back the sentence, nothing of the Guardian's is shown (D-417).
  const item = items[at], own = kept[item.claim_id] || {}, blind = !own.sources_back;
  el("who").textContent = `Person ${person}`; el("place").textContent = `${at + 1} of ${items.length} · ${items.filter(done).length} answered`;
  el("claim").innerHTML = blind ? esc(item.claim) : markIn(item.claim, item.marked_words.split(" | "), "bad");
  el("told").innerHTML = blind ? `<div class="wait">The Guardian's word opens after your first answer, which then stays as given.<div class="fa" lang="fa">حرف نگهبان بعد از جواب اول شما باز می‌شود و آن جواب دیگر عوض نمی‌شود.</div></div>` :
    item.verdict === "passed" ? "<h2>The Guardian says</h2>No fault: the sources bear it out." :
    `<h2>The Guardian says</h2><b>${esc(item.verdict.replace(/_/g, " "))}</b>${item.type && item.type !== item.verdict ? ` · ${esc(item.type.replace(/_/g, " "))}` : ""}<br>${esc(item.explanation)}${item.fix ? `<br>Suggested: ${esc(item.fix)}` : ""}`;
  el("asked").innerHTML = needed(item).filter((q) => !blind || q === "sources_back").map((q) => `<h2>${esc(ASK[q][0])}</h2><div class="fa" lang="fa">${esc(ASK[q][1])}</div><div class="row">${questions[q].map((v) =>
    `<button data-q="${q}" data-v="${v}" aria-pressed="${own[q] === v}"${q === "sources_back" && !blind ? " disabled" : ""}>${esc(v)}${FA[v] && q === "sources_back" ? ` · ${FA[v]}` : ""}</button>`).join("")}</div>`).join("");
  el("question").textContent = item.question; el("notes").value = own.notes || "";
  el("sourcesHead").textContent = blind ? "The sources" : "The sources, with the sentence the Guardian shows marked";
  el("source").innerHTML = item.sources.map((s) => blind ? esc(s) : markIn(s, [item.evidence], "")).join("<hr>");
  const mark = blind ? null : el("source").querySelector("mark");
  if (mark) mark.scrollIntoView({ block: "center" }); else el("source").scrollTop = 0;
  scrollTo(0, 0); el("back").disabled = at === 0; el("next").disabled = at === items.length - 1;
}
function keep(part) { const id = items[at].claim_id; kept[id] = { ...kept[id], ...part }; localStorage.setItem(key, JSON.stringify(kept)); }
el("asked").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b && !b.disabled) { keep({ [b.dataset.q]: b.dataset.v }); draw(); } });
el("notes").addEventListener("input", (e) => keep({ notes: e.target.value }));
el("back").onclick = () => { at -= 1; draw(); }; el("next").onclick = () => { at += 1; draw(); };
el("save").onclick = () => {
  const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = items.map((i) => fields.map((f) => cell(f in questions || f === "notes" ? kept[i.claim_id]?.[f] || (f in questions && !needed(i).includes(f) && done(i) ? "na" : "") : i[f])).join(","));
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["﻿" + [fields.join(","), ...lines].join("\r\n") + "\r\n"], { type: "text/csv" }));
  a.download = `claims_${person}.csv`; a.click(); const left = items.length - items.filter(done).length;
  el("said").textContent = left ? `Saved; ${left} sentences have no answer yet.` : "Saved: every sentence is answered.";
};
draw();
</script></body></html>
"""


def read(name: str) -> dict[str, dict]:
    with (OUT / name).open(encoding="utf-8-sig", newline="") as f:
        return {r["claim_id"]: r for r in csv.DictReader(f)}


def gold_of(rows, samples: dict[str, Sample]) -> dict[str, str]:
    """RAGTruth's own label of each sentence: "no" when one of its marked spans falls in the sentence, else "yes"."""
    out = {}
    for row in rows:
        sample = samples.get(row["claim_id"].split("#")[0])
        start = sample.answer.find(row["claim"]) if sample and sample.labels else -1
        if start < 0:
            continue
        end = start + len(row["claim"])
        out[row["claim_id"]] = "no" if any(span.start < end and span.end > start for span in sample.labels.spans) else "yes"
    return out


def right(row: dict, answer: str) -> bool | None:
    """Whether the Guardian is right by a person's reading of the sources: a flag when they do not (or only partly) back
    the sentence, a pass when they do. None when the person is unsure or has not answered."""
    if answer in ("", "unsure"):
        return None
    return (answer == "yes") == (row["verdict"] == "passed")


def score(a: dict[str, dict], b: dict[str, dict], gold: dict[str, str] | None = None) -> list[str]:
    """What the two filled files say, one line each."""
    said = lambda rows, i, q: (rows[i].get(q) or "").strip().lower()
    judged = lambda rows, i: right(rows[i], said(rows, i, "sources_back"))
    ids = [i for i in a if i in b and said(a, i, "sources_back") and said(b, i, "sources_back")]
    lines = [f"{len(ids)} of {len(a)} sentences answered by both people"]
    for q in QUESTIONS:
        both = [i for i in ids if (q == "sources_back" or a[i]["verdict"] != "passed") and said(a, i, q) and said(b, i, q)]
        x, y = [said(a, i, q) for i in both], [said(b, i, q) for i in both]
        # One answer given by both all along leaves kappa undefined: the share alone is told.
        kappa = f", Cohen's kappa {cohen_kappa_score(x, y, weights='quadratic' if q == 'explanation_helpful' else None):.2f}" if len({*x, *y}) > 1 else ""
        lines.append(f"{q}: the same answer on {sum(p == r for p, r in zip(x, y))} of {len(both)}{kappa}")
    for person, rows in zip(PEOPLE, (a, b)):
        sure = [i for i in rows if judged(rows, i) is not None]
        flagged, passed = [i for i in sure if rows[i]["verdict"] != "passed"], [i for i in sure if rows[i]["verdict"] == "passed"]
        lines.append(f"person {person}: the Guardian is right on {sum(judged(rows, i) for i in flagged)} of {len(flagged)} flagged and {sum(judged(rows, i) for i in passed)} of {len(passed)} passed")
    for kind, name in ((True, "flagged"), (False, "passed")):
        agreed = [i for i in ids if (a[i]["verdict"] != "passed") == kind and judged(a, i) is not None and judged(a, i) == judged(b, i)]
        lines.append(f"{name}: both call the Guardian right on {sum(judged(a, i) for i in agreed)} of the {len(agreed)} they agree on")
    if gold:
        known = [i for i in a if i in gold]
        part = [f"the Guardian matches them on {sum((a[i]['verdict'] == 'passed') == (gold[i] == 'yes') for i in known)} of {len(known)}"]
        for person, rows in zip(PEOPLE, (a, b)):
            sure = [i for i in known if i in rows and said(rows, i, "sources_back") not in ("", "unsure")]
            part.append(f"person {person} on {sum((said(rows, i, 'sources_back') == 'yes') == (gold[i] == 'yes') for i in sure)} of {len(sure)}")
        lines.append("RAGTruth's labels: " + "; ".join(part))
    apart = [i for i in ids if said(a, i, "sources_back") != said(b, i, "sources_back")]
    return [*lines, "to talk over: " + (", ".join(apart) or "none")]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export")
    e.add_argument("--flagged", type=int, default=40)
    e.add_argument("--passed", type=int, default=20)
    e.add_argument("--seed", type=int, default=0)
    sub.add_parser("rebuild")
    sub.add_parser("score")
    args = parser.parse_args()
    if args.command == "export":
        export(args.flagged, args.passed, args.seed)
    elif args.command == "rebuild":
        rebuild()
    else:
        a, b = read("claims_A.csv"), read("claims_B.csv")
        gold = gold_of(a.values(), samples_of({i.split("#")[0] for i in a}))
        print("\n".join(score(a, b, gold)))


if __name__ == "__main__":
    main()
