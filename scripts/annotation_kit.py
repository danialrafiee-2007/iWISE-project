"""Human evaluation kit: two team members judge the Guardian's word on the same sentences without talking; agreement is
Cohen's kappa.

  export  checks RAGTruth dev answers with the whole Guardian as the site runs it, takes sentences it flagged and
          sentences it passed, and writes them, the same for both, to eval/annotation/claims_A.csv and claims_B.csv, with
          the empty columns to fill; and data/annotation/form.html, the same sentences beside their sources with buttons,
          which keeps the answers in the browser and gives the filled file. The form holds whole sources, so it stays on
          this computer (data/ is not in git)
  score   reads both files: kappa for each question, how many flags and passes the two people call right, and what they
          do not agree on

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
FORM = ROOT / "data" / "annotation" / "form.html"
DATA = ROOT / "data" / "processed" / "ragtruth_dev.jsonl"
QUESTIONS = {"verdict_right": ("yes", "no", "unsure"), "type_right": ("yes", "no", "na"), "explanation_helpful": ("1", "2", "3", "4", "5")}
FIELDS = ["claim_id", "task", "claim", "verdict", "marked_words", "type", "explanation", "evidence", "fix", *QUESTIONS, "notes"]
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


def export(flagged: int, passed: int, seed: int) -> None:
    from truth_guardian.web.engine import Engine

    if any(row[q].strip() for name in ("claims_A.csv", "claims_B.csv") if (OUT / name).exists() for row in read(name).values() for q in QUESTIONS if q in row):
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
    OUT.mkdir(parents=True, exist_ok=True)
    for annotator in ("A", "B"):
        with (OUT / f"claims_{annotator}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows({**row, **dict.fromkeys(QUESTIONS, ""), "notes": ""} for row in selected)
    FORM.parent.mkdir(parents=True, exist_ok=True)
    FORM.write_text(form(selected, picked), encoding="utf-8", newline="\n")
    print(f"{len(selected)} sentences ({sum(r['verdict'] != 'passed' for r in selected)} flagged) of {len(picked)} answers checked with {engine.version}")


def form(selected: list[dict], samples: dict[str, Sample]) -> str:
    """The form as one page that needs no server and no internet."""
    items = []
    for row in selected:
        sample = samples[row["claim_id"].split("#")[0]]
        items.append({**row, "question": sample.question or "", "sources": [d.text for d in sample.documents], "answer": sample.answer})
    data = json.dumps({"items": items, "fields": FIELDS, "questions": QUESTIONS}, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.replace("__TITLE__", html.escape("Truth Guardian: is the Guardian right?")).replace("__DATA__", data)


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
textarea{width:100%;box-sizing:border-box;font:inherit;min-height:52px}.fa{direction:rtl;unicode-bidi:isolate;color:#4b6557;font-size:14px}
@media(max-width:900px){main{grid-template-columns:1fr}}
</style></head><body>
<header><b id="who"></b><span id="place"></span><button id="back">Back</button><button id="next">Next</button><button id="save">Save my file</button><span id="said" role="status"></span></header>
<main><section><h2>The sentence of the AI answer</h2><div id="claim"></div><div id="told"></div><div id="asked"></div>
<h2>Notes (optional)</h2><textarea id="notes" aria-label="Notes"></textarea></section>
<section><h2>The question</h2><div id="question"></div><h2>The sources, with the sentence the Guardian shows marked</h2><div class="source" id="source" tabindex="0"></div></section></main>
<script type="application/json" id="data">__DATA__</script>
<script>
const { items, fields, questions } = JSON.parse(document.getElementById("data").textContent);
const el = (id) => document.getElementById(id), esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const person = new URLSearchParams(location.search).get("person") || (confirm("Are you person A? (OK: A, Cancel: B)\nشما نفر A هستید؟") ? "A" : "B");
const key = `tg-annotation-${person}-${items.map((i) => i.claim_id).join().length}-${items[0].claim_id}`, kept = JSON.parse(localStorage.getItem(key) || "{}");
const ASK = {
  verdict_right: ["Judged only by the sources, is the Guardian's word on this sentence right?", "فقط بر پایهٔ منابع، حرف نگهبان دربارهٔ این جمله درست است؟"],
  type_right: ["Do the verdict and the type name the fault rightly? (na: the sentence has no fault)", "نوع ایراد درست گفته شده است؟ (اگر جمله ایرادی ندارد: na)"],
  explanation_helpful: ["Would the explanation and the source sentence help a person see the fault and mend it? (1: useless, 5: fully clear)", "توضیح و جملهٔ منبع چقدر کمک می‌کند؟ (۱: هیچ، ۵: کاملا روشن)"],
};
let at = Math.max(0, items.findIndex((i) => !done(i)));
function needed(item) { return item.verdict === "passed" ? ["verdict_right"] : Object.keys(questions); }
function done(item) { return needed(item).every((q) => kept[item.claim_id]?.[q]); }
function markIn(text, words, cls) { let out = esc(text); for (const w of words.filter(Boolean)) out = out.split(esc(w)).join(`<mark class="${cls}">${esc(w)}</mark>`); return out; }
function draw() {
  const item = items[at], own = kept[item.claim_id] || {};
  el("who").textContent = `Person ${person}`; el("place").textContent = `${at + 1} of ${items.length} · ${items.filter(done).length} answered`;
  el("claim").innerHTML = markIn(item.claim, item.marked_words.split(" | "), "bad");
  el("told").innerHTML = item.verdict === "passed" ? "<h2>The Guardian says</h2>No fault: the sources bear it out." :
    `<h2>The Guardian says</h2><b>${esc(item.verdict.replace(/_/g, " "))}</b>${item.type ? ` · ${esc(item.type.replace(/_/g, " "))}` : ""}<br>${esc(item.explanation)}${item.fix ? `<br>Suggested: ${esc(item.fix)}` : ""}`;
  el("asked").innerHTML = needed(item).map((q) => `<h2>${esc(ASK[q][0])}</h2><div class="fa" lang="fa">${esc(ASK[q][1])}</div><div class="row">${questions[q].map((v) => `<button data-q="${q}" data-v="${v}" aria-pressed="${own[q] === v}">${v}</button>`).join("")}</div>`).join("");
  el("question").textContent = item.question; el("notes").value = own.notes || "";
  el("source").innerHTML = item.sources.map((s) => markIn(s, [item.evidence], "")).join("<hr>");
  el("source").querySelector("mark")?.scrollIntoView({ block: "center" }); scrollTo(0, 0);
  el("back").disabled = at === 0; el("next").disabled = at === items.length - 1;
}
function keep(part) { const id = items[at].claim_id; kept[id] = { ...kept[id], ...part }; localStorage.setItem(key, JSON.stringify(kept)); }
el("asked").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { keep({ [b.dataset.q]: b.dataset.v }); draw(); } });
el("notes").addEventListener("input", (e) => keep({ notes: e.target.value }));
el("back").onclick = () => { at -= 1; draw(); }; el("next").onclick = () => { at += 1; draw(); };
el("save").onclick = () => {
  const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = items.map((i) => fields.map((f) => cell(f in questions || f === "notes" ? kept[i.claim_id]?.[f] || (f in questions && !needed(i).includes(f) && done(i) ? "na" : "") : i[f])).join(","));
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + [fields.join(","), ...lines].join("\r\n") + "\r\n"], { type: "text/csv" }));
  a.download = `claims_${person}.csv`; a.click(); const left = items.length - items.filter(done).length;
  el("said").textContent = left ? `Saved; ${left} sentences have no answer yet.` : "Saved: every sentence is answered.";
};
draw();
</script></body></html>
"""


def read(name: str) -> dict[str, dict]:
    with (OUT / name).open(encoding="utf-8-sig", newline="") as f:
        return {r["claim_id"]: r for r in csv.DictReader(f)}


def score(a: dict[str, dict], b: dict[str, dict]) -> list[str]:
    """What the two filled files say, one line each."""
    said = lambda rows, i, q: rows[i][q].strip().lower()
    ids = [i for i in a if i in b and said(a, i, "verdict_right") and said(b, i, "verdict_right")]
    lines = [f"{len(ids)} of {len(a)} sentences answered by both people"]
    for q in QUESTIONS:
        both = [i for i in ids if (q == "verdict_right" or a[i]["verdict"] != "passed") and said(a, i, q) and said(b, i, q)]
        x, y = [said(a, i, q) for i in both], [said(b, i, q) for i in both]
        # One answer given by both all along leaves kappa undefined: the share alone is told.
        kappa = f", Cohen's kappa {cohen_kappa_score(x, y, weights='quadratic' if q == 'explanation_helpful' else None):.2f}" if len({*x, *y}) > 1 else ""
        lines.append(f"{q}: the same answer on {sum(p == r for p, r in zip(x, y))} of {len(both)}{kappa}")
    for kind, name in ((True, "flagged"), (False, "passed")):
        agreed = [i for i in ids if (a[i]["verdict"] != "passed") == kind and said(a, i, "verdict_right") == said(b, i, "verdict_right") != "unsure"]
        lines.append(f"{name}: both call the Guardian right on {sum(said(a, i, 'verdict_right') == 'yes' for i in agreed)} of the {len(agreed)} they agree on")
    apart = [i for i in ids if said(a, i, "verdict_right") != said(b, i, "verdict_right")]
    return [*lines, "to talk over: " + (", ".join(apart) or "none")]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export")
    e.add_argument("--flagged", type=int, default=40)
    e.add_argument("--passed", type=int, default=20)
    e.add_argument("--seed", type=int, default=0)
    sub.add_parser("score")
    args = parser.parse_args()
    if args.command == "export":
        export(args.flagged, args.passed, args.seed)
    else:
        print("\n".join(score(read("claims_A.csv"), read("claims_B.csv"))))


if __name__ == "__main__":
    main()
