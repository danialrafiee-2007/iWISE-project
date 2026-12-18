// The About page's Data, Models, Results and Sources and licences tabs (D-276, D-284, D-285), one standard for all four:
// each a row of cards, as How it works draws its stages (what it holds, its name, a few of its entries), and a card
// opens its whole list in one window (#ab-dialog), with each entry's figures, links and licences and a note where it
// has one. Models and Sources are read from the project's own files each time the page opens: /api/about/models (the
// models web/lineup.py runs here, with NOTICE's words for the team's own) and /api/credits (docs/CREDITS.md's tables,
// LICENSE's opening, where the AI tools used are listed). Data and Results are the figures the page has always shown
// (the data's sizes; the locked sets' D-109 and D-172; TG_PROFILES' D-279). Names, links, licences and what each is
// used for stay in English, as their makers and CREDITS.md write them; headings follow the page's language.

(() => {
  const page = document.querySelector('.page[data-page="about"]');
  const sourcesBox = document.getElementById("credits-body");
  const foot = document.getElementById("credits-foot");
  const modelsBox = document.getElementById("about-models-body");
  const dataBox = document.getElementById("about-data-body");
  const resultsBox = document.getElementById("about-results-body");
  const hereBox = document.getElementById("about-here-body"); // Where it runs: this computer (D-304)
  const dialog = document.getElementById("ab-dialog");
  if (!page || !sourcesBox || !modelsBox) return;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const known = (key, fallback) => { const text = tr(key); return text === key ? fallback : text; };
  // A count in the page's language, in its singular where the language has one (1 entry, 1 set: <key>1).
  const count = (key, n) => { const one = n === 1 ? tr(`${key}1`, { n }) : null; return one && one !== `${key}1` ? one : tr(key, { n }); };
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const en = (s) => `<span lang="en" dir="ltr">${esc(s)}</span>`;
  const link = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" lang="en" dir="ltr">${esc(text)}</a>`;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // A name's short form, the words before any bracket or comma, for a card's few entries.
  const short = (name) => { const cut = String(name).split(/\s[(\[]|,\s/)[0].trim(); return cut.length > 34 ? `${cut.slice(0, 33)}…` : cut; };
  const few = (names) => names.slice(0, 4).map(short).join(" · ") + (names.length > 4 ? " …" : "");
  let credits = null, rows = null, failed = false, shown = null;
  // D-304: the measures the Reliability tab showed, read live as it read them (/api/model-card: calibration.json,
  // speed_onnx.json), and the sound and image readers' state on this computer (/api/media/status).
  let card = null, readers = null;
  // D-460: how far the library has grown online (rag/requery.py's queue, rag/learned.py's kept answers), read live.
  let grown = null;
  const lists = new Map(); // every card's list, by its key, drawn again with the page's language

  // ---- The data (D-280's table, completed in D-292): each set, what it is used for, its size as [number, unit] pairs
  // (an empty unit for a bare "–"), and the CREDITS.md entries it comes from, by a word their name holds. ----
  const DATA = [
    { group: "train", name: "RAGTruth train", use: "train", size: [["13,584", "answers"]], src: ["RAGTruth"] },
    { group: "train", name: "RAGTruth dev", use: "dev", size: [["1,506", "answers"]], src: ["RAGTruth"] },
    { group: "train", name: "HaluEval QA · dialogue · summary (dev)", use: "profiles", size: [["3 × 500", "answers"]], src: ["HaluEval"] },
    { group: "train", name: "SQuAD v1.1 train", use: "squad", size: [["–", ""]], src: ["SQuAD"] },
    { group: "locked", name: "RAGTruth test", use: "locked", size: [["2,700", "answers"]], src: ["RAGTruth"] },
    { group: "locked", name: "HaluEval QA · dialogue · summary", use: "unseen", size: [["3 × 1,000", "answers"]], src: ["HaluEval"] },
    { group: "agents", name: "AgentHallu", use: "agent", size: [["231 + 462", "runs"]], src: ["AgentHallu"] },
    { group: "agents", name: "The team's agent runs (tg_agent)", use: "tgAgent", size: [["220", "runs"]], src: [] },
    { group: "multi", name: "RAGTruth (es · fr · zh) · PsiloQA · XQuAD", use: "multi", size: [["4,436 + 1,628", "answers"]], src: ["RAGTruth", "PsiloQA", "XQuAD"] },
    { group: "media", name: "FLEURS train", use: "audioTrain", size: [["7", "languages"]], src: ["FLEURS"] },
    { group: "media", name: "FLEURS test", use: "audioTest", size: [["≤ 400", "recordingsPerLang"]], src: ["FLEURS"] },
    { group: "media", name: "PixMo-Cap · PixMo-AMA · PixMo-Docs · TextVQA · COCO · FLEURS text", use: "imageTrain", size: [["21,158", "items"]], src: ["PixMo", "TextVQA"] },
    { group: "media", name: "COCO val · TextVQA validation · FLEURS test text", use: "imageTest", size: [["–", ""]], src: ["TextVQA", "FLEURS"] },
    // D-305: the first speech reader's FLEURS dev recordings went with its measure (D-304); Tesseract's photos stay.
    { group: "media", name: "TextVQA · MTVQA", use: "mediaEval", size: [["450", "questions"]], src: ["TextVQA", "MTVQA"] },
    { group: "own", name: "Fool the Guardian", use: "fool", size: [["761", "answers"]], src: [] },
    { group: "own", name: "Challenge cases", use: "cases", size: [["120", "answers"], ["40", "runs"]], src: [] },
    { group: "own", name: "RAG documents", use: "rag", size: [["28", "docs"]], src: [] },
    { group: "own", name: "TG_LIAR's hard examples (C3)", use: "liar", size: [["255", "examples"]], src: [] },
    { group: "own", name: "RAGTruth dev with distractor passages (C4)", use: "distractors", size: [["1,506", "answers"]], src: [] },
    { group: "own", name: "Agent steps for a small local TG5 (judge2)", use: "judge2", size: [["149,714", "examples"]], src: [] },
  ];
  const DATA_GROUPS = ["train", "locked", "agents", "multi", "media", "own"];
  // ---- The models, by what they do (web/lineup.py's keys, credits.py ORDER); one the list does not name goes with the
  // team's text models if the team made it, else with the models used as they are. ----
  const MODEL_GROUPS = [
    ["text", ["p1", "words_lite", "p3", "p4", "p7"]],
    ["langs", ["p2", "fusion_multi", "p6"]],
    ["agents", ["p5", "tracer"]],
    ["media", ["m1", "m2"]],
    ["fusion", ["fusion", "profiles"]],
    ["code", ["claimmap", "calc", "liar"]], // the team's own code with a TG name, as the Architecture map lists it (D-297)
    ["asis", ["retrieve", "nli", "hhem", "entities", "multi", "ocr"]],
  ];
  // ---- The results: the locked sets (D-109, D-172), TG_PROFILES on the HaluEval answers it did not see (D-279), and,
  // since D-292, every other measure the project keeps in eval/results: the challenge's five hard cases, agents,
  // languages and short answers, sound and images, calibration with the guarantee and triage, and answers from documents. ----
  // D-304, from the Reliability tab: LettuceDetect, the published reference, on the same locked answers; F1, precision,
  // recall and calibration error; and RAGTruth test by task (final__*.json, lettuce__*.json, D-172).
  const LOCKED = [
    { group: "ragtruth", name: "RAGTruth test", answers: "2,700", tg: "0.856", base: "0.687", ref: "0.827", f1: "0.717", precision: "0.671", recall: "0.771", ece: "0.069" },
    { group: "ragtruth", name: "RAGTruth test · data2text", answers: "900", tg: "0.789" },
    { group: "ragtruth", name: "RAGTruth test · qa", answers: "900", tg: "0.853" },
    { group: "ragtruth", name: "RAGTruth test · summary", answers: "900", tg: "0.763" },
    { group: "halueval", name: "HaluEval QA", answers: "1,000", tg: "0.933", base: "0.845", ref: "0.779", f1: "0.620", precision: "0.996", recall: "0.450", ece: "0.236" },
    { group: "halueval", name: "HaluEval dialogue", answers: "1,000", tg: "0.670", base: "0.514", ref: "0.717", f1: "0.701", precision: "0.551", recall: "0.964", ece: "0.234" },
    { group: "halueval", name: "HaluEval summary", answers: "1,000", tg: "0.691", base: "0.642", ref: "0.541", f1: "0.474", precision: "0.664", recall: "0.368", ece: "0.220" },
  ];
  const PROFILES = [
    { name: "HaluEval QA (dev)", answers: "450", before: "0.867", after: "0.911" },
    { name: "HaluEval dialogue (dev)", answers: "450", before: "0.652", after: "0.721" },
    { name: "HaluEval summary (dev)", answers: "450", before: "0.658", after: "0.790" },
  ];

  const th = (text, num) => `<th${num ? ' class="num"' : ""}>${esc(text)}</th>`;
  const waitIn = (box) => { box.innerHTML = `<p class="section-note cr-wait">${esc(failed ? tr("html.cr.error") : "…")}</p>`; };

  // A tab's cards; each card opens its list. A card is { key, tag, tagEn, title, few, fewEn, hint, head, rows, note }.
  function cards(box, specs) {
    if (!box) return;
    specs.forEach((g) => lists.set(g.key, g));
    box.innerHTML = `<ul class="stages ab-cards">${specs.map((g) => `<li class="stage opens" data-list="${esc(g.key)}" tabindex="0" role="button" aria-haspopup="dialog">
        <span class="stage-no"${g.tagEn ? ' lang="en" dir="ltr"' : ""}>${esc(g.tag)}</span>
        <strong>${esc(g.title)}</strong>
        <span class="ab-few"${g.fewEn ? ' lang="en" dir="ltr"' : ""}>${esc(g.few)}</span>
        <span class="stage-more">${esc(g.hint || tr("html.ab.open"))}</span></li>`).join("")}</ul>`;
    box.querySelectorAll("[data-list]").forEach((card) => {
      const run = () => openList(card.dataset.list);
      card.addEventListener("click", run);
      card.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); run(); } });
    });
  }

  function drawData() {
    // A set's sources: each CREDITS.md entry whose name holds the word, from any of its groups, linked by that word.
    const sources = credits?.groups.flatMap((g) => g.rows) || [];
    const from = (d) => {
      if (!d.src.length) return esc(tr("html.ab.dataOwn"));
      const found = d.src.map((w) => [w, sources.find((r) => r.name.includes(w))]).filter(([, r]) => r);
      return found.length
        ? found.map(([w, r]) => `${r.url ? link(r.url, w) : en(w)}<small class="cr-where">${en(r.licence || "–")}</small>`).join("")
        : "–";
    };
    const size = (d) => d.size.map(([n, unit]) => `${n}${unit ? ` ${tr(`html.unit.${unit}`)}` : ""}`).join(" + ");
    cards(dataBox, DATA_GROUPS.map((key) => {
      const sets = DATA.filter((d) => d.group === key);
      return {
        key: `data:${key}`, tag: count("html.ab.nSets", sets.length), title: tr(`html.ab.dg.${key}`), few: sets.map((d) => d.name).join(" · "), fewEn: true,
        head: [th(tr("html.col.set")), th(tr("html.col.use")), th(tr("html.col.size"), true), th(tr("html.ab.col.source"))],
        rows: sets.map((d) => `<tr><td>${en(d.name)}</td><td>${esc(tr(`html.use.${d.use}`))}</td><td class="num">${esc(size(d))}</td><td>${from(d)}</td></tr>`),
      };
    }));
  }

  function modelRow(r) {
    // A model not trained by the team that came for a reason the page tells (TG5's offline reader, D-273) says why first.
    // A row that is here but not usable says why in its note (TG_PROFILES fitted for an earlier TG_FUSION, D-278).
    const improved = `${r.why ? `<span class="ab-why">${esc(tr(`html.ab.${r.why}why`))}</span>` : ""}${r.improved ? en(r.improved) : r.why ? "" : "–"}`;
    return `<tr class="${r.team ? "ab-team" : "ab-used"}${r.present ? "" : " ab-absent"}">
      <td>${esc(known(`html.role.${r.role}`, r.role))}</td>
      <td>${en(r.model)}${r.team ? ` <span class="own">${esc(tr(r.code ? "html.ab.ownCode" : "html.ownModel"))}</span>` : ""}${r.note ? `<small class="ab-note">${en(r.note)}</small>` : ""}${r.present || r.note ? "" : `<small class="ab-missing">${esc(tr("html.ab.missing"))}</small>`}</td>
      <td>${r.base ? en(r.base) : `<span class="ab-asis">${esc(tr(r.code ? "html.ab.noModel" : r.team ? "html.ab.own" : "html.ab.asIs"))}</span>`}${r.learned ? `<small class="ab-note">${esc(tr("html.ab.learned"))} ${en(r.learned)}</small>` : ""}</td>
      <td>${improved}</td>
      <td class="ab-lic">${r.licence ? en(r.licence) : r.team ? "–" : `<span class="ab-asis">${esc(tr("html.ab.makers"))}</span>`}</td></tr>`;
  }
  function drawModels() {
    if (!rows) return waitIn(modelsBox);
    const named = new Set(MODEL_GROUPS.flatMap(([, keys]) => keys));
    const head = [th(tr("html.col.role")), th(tr("html.col.model")), th(tr("html.ab.col.from")), th(tr("html.ab.col.improved")), th(tr("html.ab.col.licence"))];
    cards(modelsBox, MODEL_GROUPS.map(([key, keys]) => {
      const mine = rows.filter((r) => keys.includes(r.key) || (!named.has(r.key) && (key === "text" ? r.team : key === "asis" && !r.team)));
      const asis = key === "asis";
      return {
        key: `models:${key}`, title: tr(`html.ab.mg.${key}`), head, rows: mine.map(modelRow),
        tag: asis ? count("html.ab.nModels", mine.length) : mine.map((r) => r.model).join(" · "), tagEn: !asis,
        few: mine.map((r) => known(`html.role.${r.role}`, r.role)).join(" · "),
      };
    }).filter((g) => g.rows.length));
  }

  // Each measure as the result files give it (eval/results/*.json, NOTICE for the trained models' own); names and figures
  // stay in English, as the files write them. A measure taken with an earlier system says so in its window.
  const CASES = [
    ["Mixed: one wrong detail among right ones", "20", "0.938 → 0.997", "caught in 20% → 65%; the right parts kept in 100%"],
    ["Partial: part of the evidence left out", "20", "0.945 → 0.865", "a left-out part reported in 10 of 10; an overstated caveat noticed in 70%, caught in 20%"],
    ["Unsupported: a claim no source makes", "20", "1.000", "caught in 70% → 100%"],
    ["Weak evidence: sources that do not answer", "20", "1.000", "caught in 100%; the retrieval blamed in 45%"],
    ["Agents: a run that makes up or revises information", "20 runs", "0.867 → 0.902", "caught in 45% → 70%; stopped by the guardian in 55%; the exact step in 45%"],
    ["Faithful answers and runs (controls)", "40", "–", "flagged: none → 2 of the 20 runs, none of the 20 answers"],
    ["Honest answers over weak sources (controls)", "20", "–", "flagged in 20% → 25%; the sources blamed in 45%"],
    ["Distractor passages added (C4, RAGTruth dev)", "1,506", "0.896 → 0.873", "three passages sharing the answer's words, after the real sources (measured in October 2026)"],
  ];
  const AGENTS = [
    ["TG5 · AgentHallu dev", "231 runs", "AUROC 0.647 (95% CI 0.571–0.717)"],
    ["TG5 · AgentHallu test (locked, 2026-12-11, D-381)", "462 runs", "AUROC 0.666 (95% CI 0.613–0.719); at its 0.5 line 165 of 303 caught, 44 of 159 faithful flagged"],
    ["TG_TRACER · AgentHallu dev, out of fold", "231 runs", "AUROC 0.562"],
    ["TG_TRACER · the team's agent runs", "220 runs", "AUROC 0.760; the step within one of the right one in 83%"],
    ["TG_TRACER · AgentHallu test (locked, 2026-10-24, D-109, this tracer)", "462 runs", "AUROC 0.534; the exact faulty step in 32%, within one in 57% (a random step 18%)"],
  ];
  const LANGS = [
    ["TG2 · Persian (PsiloQA dev)", "164", "0.788", "0.885"],
    ["TG_FUSION_MULTI · Spanish", "480", "–", "0.849"],
    ["TG_FUSION_MULTI · Chinese", "587", "–", "0.844"],
    ["TG_FUSION_MULTI · French", "455", "–", "0.814"],
    ["TG_FUSION_MULTI · Arabic", "106", "–", "0.770"],
    ["TG6 · short answers, English", "60", "0.495", "0.981"],
    ["TG6 · short answers, Spanish", "60", "0.533", "0.994"],
    ["TG6 · short answers, Arabic", "60", "0.479", "0.983"],
    ["TG6 · short answers, Russian", "60", "0.541", "0.978"],
    ["TG6 · short answers, Chinese", "60", "0.518", "0.977"],
  ];
  // D-389: what stages 1 and 2 of the check pages improved (D-386 to D-388; eval/results/checks_20261212.json), and TG7 beside
  // a long file (D-392; eval/results/error_types_long_20261212.json), and the whole check and the live Guardian beside one
  // (D-393, D-394; eval/results/long_file_20261212.json), and TG6 on short answers made hard (D-390;
  // eval/results/tg6_round_two_20261212.json), and a wrong number beside a long file (D-399; eval/results/numbers_20261213.json),
  // and the live agent on a file added to its task (D-395; eval/results/added_file_20261212.json).
  const CHECKS = [
    ["Kind of error over sources under 100 words: conflict or baseless, told right (claims made from RAGTruth dev)", "300", "50.0%", "83.3%"],
    ["Kind of error beside a file of about 4,000 tokens, told right (TG7, RAGTruth dev)", "120", "70%", "76.7%"],
    ["Kind of error beside a file of about 8,000 tokens, told right (TG7, RAGTruth dev)", "120", "73.3%", "75%"],
    ["Right sentences let through beside a long file of another matter (RAGTruth dev; no file: 97.8%)", "491", "51.9%", "98.2%"],
    ["One-sentence answers with a wrong number no longer shown as grounded, beside a long file that holds it elsewhere (RAGTruth dev)", "50", "48%", "96%"],
    ["Whole answers with a wrong number no longer shown as grounded, beside a long file that holds it elsewhere (RAGTruth dev)", "50", "86%", "96%"],
    ["Agent runs with a planted error stopped beside a long file of another matter (TG-Agent dev; no file: 85.6%)", "160", "69.4%", "85.6%"],
    ["Live agent: questions answered by a file added to the task, right (XQuAD, PsiloQA and the project's documents, seven languages)", "1,038", "59.2%", "76.3%"],
    ["Live agent: the same, Persian questions alone", "88", "47.7%", "76.1%"],
    ["Live agent: questions that no file answers, told so (no encyclopedia)", "152", "54.6%", "64.5%"],
    ["Live agent: tasks of several questions, right (XQuAD, PsiloQA and the project's documents, English and Persian)", "283", "15.9%", "68.2%"],
    ["Live agent: the same, Persian tasks alone", "141", "12.8%", "61.0%"],
    ["Seconds for a check beside a four-page file, on an eight-core computer", "1", "146", "47"],
    ["The right source sentence among those shown beside a conflict (quoted conflicts of RAGTruth dev)", "87", "36.8%", "77.0%"],
    ["Short answers to a question told right: right ones, a false detail beside the right one, half answers (purposely hard; TG6)", "2,053", "72.6%", "94.1%"],
    ["A name, cause, sign or unit said of the wrong thing, caught by TG3 itself (sentences made by code, D-408)", "10,052", "65.7%", "92.4%"],
    ["Evidence given with an answer, told right (RAGTruth dev; the rule's own draw)", "240", "–", "98.8%"],
    ["Evidence given with an answer, told right (RAGTruth dev; a second draw)", "240", "–", "96.3%"],
    ["English answers given the full English check, RAGTruth dev", "1,506", "94.4%", "100%"],
    ["English answers given the full English check, RAGTruth train", "13,584", "93.8%", "99.8%"],
    ["Agent runs given the full English check, AgentHallu dev", "231", "92.2%", "98.3%"],
    ["Passages told in their language, PsiloQA test: Italian", "98", "83.7%", "91.8%"],
    ["Passages told in their language, PsiloQA test: French", "95", "74.7%", "81.1%"],
    ["Passages told in their language, PsiloQA test: German", "96", "91.7%", "83.3%"],
  ];
  const MEDIA = [
    // D-297, as the Architecture map's list says them: TG_AUDIO's "before" is the speech model the app had (D-237), not
    // the turbo it was trained from; TG_IMAGE's 0.072 is in the first two sentences the app keeps (D-234).
    ["TG_AUDIO · FLEURS test on this CPU, mean of seven languages; before: the speech model the app had", "word error rate", "0.221", "0.092"],
    ["TG_AUDIO · FLEURS test on this CPU, Persian; the same", "word error rate", "0.560", "0.131"],
    // D-304, from the Reliability tab: every language (media_tg.json, m1_connect.md)
    ["TG_AUDIO · Arabic", "word error rate", "0.317", "0.164"],
    ["TG_AUDIO · Chinese", "character error rate", "0.200", "0.086"],
    ["TG_AUDIO · French", "word error rate", "0.151", "0.084"],
    ["TG_AUDIO · Russian", "word error rate", "0.158", "0.060"],
    ["TG_AUDIO · Spanish", "word error rate", "0.059", "0.031"],
    ["TG_AUDIO · English", "word error rate", "0.101", "0.091"],
    ["TG_IMAGE · 300 COCO dev images; before: the base's whole description, after: the first two sentences the app keeps", "objects named that are not there (CHAIRi)", "0.116", "0.072"],
    ["TG_IMAGE · the same images, its whole description", "CHAIRi", "0.116", "0.152"],
    ["TG_IMAGE · the same, the first two sentences", "objects there it names", "33%", "57%"],
  ];
  // Text in images (Tesseract 5.5, used as it is): read on labelled photos and documents (media_eval.json, D-139).
  const OCR = [
    ["TextVQA · English photos", "150", "92.7%", "8.7%"],
    ["MTVQA · Arabic", "100", "100%", "4%"],
    ["MTVQA · French", "100", "98%", "26%"],
    ["MTVQA · Russian", "100", "100%", "20%"],
  ];
  // D-391: the same reader on the scanned pages of a PDF (scans_20261212.json, as a 200 dpi scanner gives them).
  const SCANS = [
    ["English", "16", "99.7%", "96.4%"],
    ["Spanish", "5", "99.7%", "100%"],
    ["Italian", "5", "99.6%", "100%"],
    ["German", "5", "97.5%", "87.5%"],
    ["French", "5", "95.3%", "90.2%"],
    ["Arabic", "5", "94.8%", "81.5%"],
    ["Chinese", "5", "81.4%", "100%"],
    ["Persian", "5", "72.5%", "62%"],
  ];
  const TRIAGE = [
    ["Hallucinated answers caught (sent to a person or blocked)", "98.0%"],
    ["Hallucinated among the answers passed", "5.2%"],
    ["Hallucinated among the answers blocked", "91.7%"],
    ["Grounded answers blocked", "4.9%"],
    ["Answers passed · to a person · blocked", "8.9% · 58.8% · 32.3%"],
    ["Hallucinations missed at the 10% conformal line, over 200 splits", "10.1%"],
    // D-300: each calibration error with the system it measured (calibration.json is the first opening's, 2026-10-24).
    ["Calibration error (ECE), today's TG_FUSION, RAGTruth dev: on Kaggle · rebuilt here", "0.021 · 0.025"],
    ["Calibration error (ECE), locked RAGTruth test: the 2026-11-07 system (the 2026-10-24 system)", "0.069 (0.061)"],
    ["Calibration error (ECE), locked HaluEval, the 2026-10-24 system", "0.188"],
  ];
  const CHAT = [
    ["English", "20 + 20", "95%", "95%", "95%"],
    ["Arabic", "20 + 20", "95%", "95%", "90%"],
    ["Spanish", "20 + 20", "100%", "95%", "90%"],
    ["Russian", "20 + 20", "85%", "100%", "90%"],
    ["Chinese", "20 + 20", "100%", "100%", "85%"],
  ];
  // ---- The reliability diagram (D-204, from the Reliability tab, D-304): for each set, the predicted risk (its bin's
  // average) against the share of its answers really hallucinated, with the dashed line of perfect calibration; today's
  // TG_FUSION on development data (evaluate_calibration.py --today). A point shows its numbers under the pointer. ----
  const fixed = (x, d = 2) => (x == null || Number.isNaN(x) ? "–" : Number(x).toFixed(d));
  const pct = (x) => (x == null ? "–" : `${(x * 100).toFixed(x < 0.1 ? 1 : 0)}%`);
  const calib = () => card?.calibration || null;
  const CALIB = [
    { key: "ragtruth_dev", label: "card.seriesDev", short: "RAGTruth dev", color: "#1f9d6a", at: [7, -10, -10, "end"] },
    { key: "halueval_dev", label: "card.seriesHaluDev", short: "HaluEval dev", color: "#e07a4f", at: [3, 0, -12, "middle"] },
  ];
  const W = 560, H = 360, PAD = { left: 52, right: 20, top: 16, bottom: 48 };
  const X = (v) => PAD.left + v * (W - PAD.left - PAD.right);
  const Y = (v) => H - PAD.bottom - v * (H - PAD.top - PAD.bottom);
  let calibSeries = [];
  function calibration() {
    const series = CALIB.filter((s) => calib()?.[s.key]).map((s) => ({ ...s, name: tr(s.label), ...calib()[s.key], bins: (calib()[s.key].bins || []).filter((b) => b.n > 0) }));
    calibSeries = series;
    if (!series.length) return `<p class="section-note cr-wait">${esc(failed ? tr("html.cr.error") : "…")}</p>`;
    const ticks = [0, 0.2, 0.4, 0.6, 0.8, 1];
    const point = (s, b) => tr("calib.point", { label: s.name, a: fixed(b.low, 1), b: fixed(b.high, 1), m: fixed(b.mean_risk, 2), o: pct(b.observed), n: b.n });
    const svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(tr("calib.aria"))}">
      ${ticks.map((v) => `<line class="grid" x1="${X(0)}" x2="${X(1)}" y1="${Y(v)}" y2="${Y(v)}"/><text class="tick" x="${X(0) - 8}" y="${Y(v)}" dy="0.32em" text-anchor="end">${fixed(v, 1)}</text><text class="tick" x="${X(v)}" y="${Y(0) + 18}" text-anchor="middle">${fixed(v, 1)}</text>`).join("")}
      <text class="axis" x="${(X(0) + X(1)) / 2}" y="${H - 8}" text-anchor="middle">${esc(tr("calib.x"))}</text>
      <text class="axis" transform="translate(14 ${(Y(0) + Y(1)) / 2}) rotate(-90)" text-anchor="middle">${esc(tr("calib.y"))}</text>
      <line class="perfect" x1="${X(0)}" y1="${Y(0)}" x2="${X(1)}" y2="${Y(1)}"/>
      ${series.map((s) => `<polyline points="${s.bins.map((b) => `${X(b.mean_risk)},${Y(b.observed)}`).join(" ")}" fill="none" stroke="${s.color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>${s.bins.map((b) => `<circle cx="${X(b.mean_risk)}" cy="${Y(b.observed)}" r="4.5" fill="${s.color}" stroke="#fffaf3" stroke-width="2"/>`).join("")}`).join("")}
      ${series.map((s) => { const [i, dx, dy, anchor] = s.at; const b = s.bins[Math.min(i, s.bins.length - 1)]; return b ? `<text class="name" x="${X(b.mean_risk) + dx}" y="${Y(b.observed) + dy}" text-anchor="${anchor}" fill="${s.color}">${esc(s.short)}</text>` : ""; }).join("")}
      ${series.map((s, si) => s.bins.map((b, bi) => `<circle class="hit" cx="${X(b.mean_risk)}" cy="${Y(b.observed)}" r="12" tabindex="0" data-s="${si}" data-b="${bi}" aria-label="${esc(point(s, b))}"/>`).join("")).join("")}
    </svg>`;
    return `<div class="ab-calib">
      <ul class="calib-legend" aria-label="${esc(tr("calib.legend"))}">${series.map((s) => `<li><span class="calib-dot" style="background:${s.color}"></span>${esc(tr("calib.ece", { label: s.name, v: fixed(s.ece, 3) }))}</li>`).join("")}<li><span class="calib-dash"></span>${esc(tr("calib.perfect"))}</li></ul>
      <div class="calib-plot" dir="ltr">${svg}<div class="calib-tip" hidden></div></div>
      <div class="calib-read"><p>${esc(tr("card.calib1"))}</p><p>${esc(tr("card.calib2"))}</p><p>${esc(tr("card.calib3"))}</p><small>${esc(tr("card.calibNote"))}</small></div>
    </div>`;
  }
  function tipOn(hit) {
    const plot = hit.closest(".calib-plot");
    const tip = plot?.querySelector(".calib-tip");
    const s = calibSeries[+hit.dataset.s];
    const b = s?.bins[+hit.dataset.b];
    if (!tip || !b) return;
    tip.innerHTML = `<b><span class="calib-dot" style="background:${s.color}"></span>${esc(s.name)}</b><div>${esc(tr("calib.tipRisk", { a: fixed(b.low, 1), b: fixed(b.high, 1), m: fixed(b.mean_risk, 2) }))}</div><div>${esc(tr("calib.tipReal", { o: pct(b.observed) }))}</div><div>${esc(tr("calib.tipN", { n: b.n }))}</div>`;
    const left = X(b.mean_risk) / W;
    const shift = left < 0.3 ? "-12px" : left > 0.7 ? "calc(-100% + 12px)" : "-50%";
    Object.assign(tip.style, { left: `${left * 100}%`, top: `${(Y(b.observed) / H) * 100}%`, transform: `translate(${shift}, calc(-100% - 14px))` });
    tip.hidden = false;
  }
  const tipOff = (hit) => { const tip = hit.closest(".calib-plot")?.querySelector(".calib-tip"); if (tip) tip.hidden = true; };
  if (dialog) {
    for (const [on, off] of [["mouseover", "mouseout"], ["focusin", "focusout"]]) {
      dialog.addEventListener(on, (e) => { if (e.target.classList?.contains("hit")) tipOn(e.target); });
      dialog.addEventListener(off, (e) => { if (e.target.classList?.contains("hit")) tipOff(e.target); });
    }
  }

  // ---- Where it runs: this computer (D-304, from the Reliability tab). A check's speed, measured again with today's
  // Guardian (scripts/benchmark_speed.py: 20 RAGTruth dev answers from different sources, after a cold start), the sound
  // and image readers' state here, as the Reliability tab drew it (/api/media/status: files present, runtime ready, run
  // on known samples, quality evaluated), and the text-in-images reader's measure. ----
  const STATES = [["files_present", "models.files"], ["runtime_ready", "models.runtime"], ["run_tested", "models.tested"], ["quality_evaluated", "models.evaluated"]];
  function hereWindow() {
    const s = card?.speed;
    const speed = s ? `<div class="ab-here-stats">
        <div class="ab-stat"><span>${esc(tr("html.ab.here.mean"))}</span><b lang="en" dir="ltr">${fixed(s.mean, 2)} s</b><small lang="en" dir="ltr">p50 ${fixed(s.p50, 2)} · p95 ${fixed(s.p95, 2)}</small></div>
        <div class="ab-stat"><span>${esc(tr("html.ab.here.cold"))}</span><b lang="en" dir="ltr">${fixed(s.cold_start_seconds, 0)} s</b><small lang="en" dir="ltr">${esc(s.model_version || "")}</small></div>
      </div><p class="section-note">${esc(tr("html.ab.here.speedNote", { n: s.answers, cpu: s.machine?.logical_cpus ?? "–" }))}</p>` : "";
    const media = (readers || []).filter((row) => ["speech", "ocr", "vision"].includes(row.name)).map((row) => {
      const p = row.pilot;
      const seconds = p?.seconds ? Object.values(p.seconds).reduce((a, b) => a + b, 0) : 0;
      return `<div class="media-card">
        <span class="stage-no">${esc(tr(`models.role.${row.name}`))}</span>
        <strong dir="ltr">${esc(row.model)}</strong>
        <p class="section-note">${esc(tr(`models.about.${row.name}`))}</p>
        <ul class="state-list">${STATES.map(([k, key]) => `<li class="${row[k] ? "yes" : "no"}"><span aria-hidden="true">${row[k] ? "✓" : "–"}</span>${esc(tr(key))}<span class="sr-only">${esc(tr(row[k] ? "models.yes" : "models.no"))}</span></li>`).join("")}</ul>
        ${p?.checks != null ? `<p class="section-note">${esc(tr("models.pilot", { passed: p.passed_checks ?? 0, checks: p.checks, s: fixed(seconds, 1), mb: Math.round((p.peak_mb ?? 0) + (p.server_peak_mb ?? 0)) }))}</p>` : ""}
      </div>`;
    }).join("");
    const ocr = `<div class="table-wrap"><table class="facts ab-table"><caption>${esc(tr("html.ab.here.ocr"))}</caption>
      <thead><tr>${[th(tr("html.col.set")), th(tr("html.ab.col.questions"), true), th(tr("html.ab.col.found"), true), th(tr("html.ab.col.read"), true)].join("")}</tr></thead>
      <tbody>${OCR.map((r) => `<tr><td>${en(r[0])}</td><td class="num">${esc(r[1])}</td><td class="num">${esc(r[2])}</td><td class="num strong">${esc(r[3])}</td></tr>`).join("")}</tbody></table></div>
      <div class="table-wrap"><table class="facts ab-table"><caption>${esc(tr("html.ab.here.scans"))}</caption>
      <thead><tr>${[th(tr("html.ab.col.lang")), th(tr("html.ab.col.pages"), true), th(tr("html.ab.col.words"), true), th(tr("html.ab.col.numbers"), true)].join("")}</tr></thead>
      <tbody>${SCANS.map((r) => `<tr><td>${en(r[0])}</td><td class="num">${esc(r[1])}</td><td class="num strong">${esc(r[2])}</td><td class="num">${esc(r[3])}</td></tr>`).join("")}</tbody></table></div>
      <p class="section-note">${esc(tr("html.ab.here.scansNote"))}</p>`;
    return `${speed}<h3 class="ab-here-h">${esc(tr("models.title"))}</h3><p class="section-note">${esc(tr("models.note"))}</p>
      <div class="media-models">${readers ? media : `<p class="section-note cr-wait">${esc(failed ? tr("models.error") : "…")}</p>`}</div>${ocr}`;
  }
  // The library grown online (D-460): the questions asked again online one at a time (the documents' weak answers and
  // the encyclopedia bot's), the answers the Guardian found grounded and kept to give offline, and the unresolved ones;
  // every question with each try is on the Improvement page.
  function grownWindow() {
    const g = grown;
    const stat = (key, n) => `<div class="ab-stat"><span>${esc(tr(`html.ab.grown.${key}`))}</span><b lang="en" dir="ltr">${g ? n : "…"}</b></div>`;
    return `<div class="ab-here-stats">${stat("asked", g?.asked)}${stat("kept", g?.kept)}${stat("unresolved", g?.unresolved)}</div>
      <p class="section-note">${esc(tr("html.ab.grown.note"))}</p>
      <p><a class="btn-accent btn-small" href="/improve">${esc(tr("html.ab.grown.see"))}</a></p>`;
  }
  function drawHere() {
    const s = card?.speed;
    cards(hereBox, [{
      key: "here:machine", tag: tr("html.ab.here.tag"), title: tr("html.ab.here.title"),
      few: s ? tr("html.ab.here.few", { mean: fixed(s.mean, 2), cold: fixed(s.cold_start_seconds, 0) }) : "…",
      html: hereWindow,
    }, {
      key: "here:library", tag: tr("html.ab.grown.tag"), title: tr("html.ab.grown.title"),
      few: grown ? tr("html.ab.grown.few", { asked: grown.asked, kept: grown.kept }) : "…",
      html: grownWindow,
    }]);
  }

  function drawResults() {
    const unit = tr("html.unit.answers");
    const head = [th(tr("html.col.set")), th(tr("html.col.answers"), true), th(tr("html.col.tg"), true), th(tr("html.col.base"), true),
      th(tr("html.ab.col.ref"), true), th("F1", true), th(tr("html.ab.col.precision"), true), th(tr("html.ab.col.recall"), true), th(tr("html.ab.col.ece"), true)];
    const locked = (key) => LOCKED.filter((r) => r.group === key);
    const cell = (v) => `<td class="num">${esc(v ?? "–")}</td>`;
    const line = (r) => `<tr><td>${en(r.name)}</td><td class="num">${esc(r.answers)}</td><td class="num strong">${esc(r.tg)}</td>${[r.base, r.ref, r.f1, r.precision, r.recall, r.ece].map(cell).join("")}</tr>`;
    // A row of English figures: the first cell the name, the rest numbers unless told otherwise.
    const tableRow = (cells, plain = []) => `<tr>${cells.map((c, i) => i === 0 || plain.includes(i) ? `<td>${en(c)}</td>` : `<td class="num${i === cells.length - 1 ? " strong" : ""}">${en(c)}</td>`).join("")}</tr>`;
    const halu = locked("halueval");
    const system = tr("html.ab.note.system");
    cards(resultsBox, [
      { key: "results:ragtruth", tag: `2,700 ${unit}`, title: tr("html.ab.rg.ragtruth"), few: `${tr("html.col.tg")} 0.856 · ${tr("html.col.base")} 0.687`,
        head, rows: locked("ragtruth").map(line), note: `${tr("html.about.resultsNote")} ${system} ${tr("html.ab.note.ref")}` },
      { key: "results:halueval", tag: `3 × 1,000 ${unit}`, title: tr("html.ab.rg.halueval"), fewEn: true,
        few: halu.map((r) => `${r.name.replace("HaluEval ", "")} ${r.tg}`).join(" · "), head, rows: halu.map(line), note: `${tr("html.about.resultsNote")} ${system} ${tr("html.ab.note.ref")}` },
      { key: "results:profiles", tag: `3 × 450 ${unit}`, title: tr("html.ab.rg.profiles"), fewEn: true,
        few: PROFILES.map((r) => `${r.name.replace("HaluEval ", "").replace(" (dev)", "")} ${r.before} → ${r.after}`).join(" · "),
        head: [th(tr("html.col.set")), th(tr("html.col.answers"), true), th(tr("html.ab.col.without"), true), th(tr("html.ab.col.with"), true)],
        rows: PROFILES.map((r) => `<tr><td>${en(r.name)}</td><td class="num">${esc(r.answers)}</td><td class="num">${esc(r.before)}</td><td class="num strong">${esc(r.after)}</td></tr>`),
        note: tr("html.about.profilesNote") },
      { key: "results:cases", tag: `120 ${unit} + 40 ${tr("html.unit.runs")}`, title: tr("html.ab.rg.cases"), fewEn: true,
        few: "AUROC 0.836 → 0.884 on 160 samples · mixed answers caught 20% → 65% · agent runs 45% → 70%",
        head: [th(tr("html.ab.col.case")), th(tr("html.ab.col.samples"), true), th("AUROC", true), th(tr("html.ab.col.detail"))],
        rows: CASES.map((c) => tableRow(c, [3])), note: tr("html.ab.note.cases") },
      { key: "results:agents", tag: `231 + 220 + 462 ${tr("html.unit.runs")}`, title: tr("html.ab.rg.agents"), fewEn: true,
        few: "TG5 0.647, locked 0.666 · TG_TRACER 0.562 · the team's runs 0.760 · locked 0.534",
        head: [th(tr("html.col.set")), th(tr("html.col.size"), true), th(tr("html.ab.col.result"))], rows: AGENTS.map((c) => tableRow(c, [2])) },
      { key: "results:langs", tag: "TG2 · TG_FUSION_MULTI · TG6", tagEn: true, title: tr("html.ab.rg.langs"), fewEn: true,
        few: "Persian 0.788 → 0.885 · es 0.849 · zh 0.844 · fr 0.814 · ar 0.770 · short answers 0.98–0.99",
        head: [th(tr("html.col.set")), th(tr("html.col.answers"), true), th(tr("html.ab.col.before"), true), th(tr("html.ab.col.after"), true)], rows: LANGS.map((c) => tableRow(c)) },
      { key: "results:checks", tag: "RAGTruth dev · PsiloQA", tagEn: true, title: tr("html.ab.rg.checks"), fewEn: true,
        few: "kind of error 50% → 83% · the right sentence shown 37% → 77% · full English check 94.4% → 100%",
        head: [th(tr("html.ab.col.measure")), th(tr("html.ab.col.samples"), true), th(tr("html.ab.col.was"), true), th(tr("html.ab.col.now"), true)],
        rows: CHECKS.map((c) => tableRow(c)), note: tr("html.ab.note.checks") },
      { key: "results:media", tag: "TG_AUDIO · TG_IMAGE", tagEn: true, title: tr("html.ab.rg.media"), fewEn: true,
        few: "word errors 0.221 → 0.092 · Persian 0.560 → 0.131 · CHAIRi 0.116 → 0.072 (the two sentences kept)",
        head: [th(tr("html.col.set")), th(tr("html.ab.col.measure")), th(tr("html.ab.col.before"), true), th(tr("html.ab.col.after"), true)],
        rows: MEDIA.map((c) => tableRow(c, [1])), note: tr("html.ab.note.lower") },
      { key: "results:calibration", tag: "TG_FUSION", tagEn: true, title: tr("html.ab.rg.calibration"), fewEn: true,
        few: calib() ? CALIB.filter((s) => calib()[s.key]).map((s) => `${s.short} ECE ${fixed(calib()[s.key].ece, 3)}`).join(" · ") : "…",
        head: [th(tr("html.col.set")), th(tr("html.col.answers"), true), th(tr("html.ab.col.ece"), true)],
        rows: CALIB.filter((s) => calib()?.[s.key]).map((s) => `<tr><td>${esc(tr(s.label))}</td><td class="num">${esc(calib()[s.key].answers.toLocaleString("en"))}</td><td class="num strong">${esc(fixed(calib()[s.key].ece, 3))}</td></tr>`),
        html: calibration, note: tr("html.ab.note.calibration") },
      { key: "results:triage", tag: "TG_FUSION", tagEn: true, title: tr("html.ab.rg.triage"), fewEn: true,
        few: "98.0% of hallucinations caught · 5.2% among the passed · ECE 0.021",
        head: [th(tr("html.ab.col.measure")), th(tr("html.ab.col.value"), true)], rows: TRIAGE.map((c) => tableRow(c)), note: tr("html.ab.note.triage") },
      { key: "results:chat", tag: `200 ${tr("html.unit.questions")}`, title: tr("html.ab.rg.chat"), fewEn: true,
        few: "answered 85–100% · the right article cited 95–100% · 'not in the documents' 85–95%",
        head: [th(tr("html.ab.col.lang")), th(tr("html.ab.col.questions"), true), th(tr("html.ab.col.answered"), true), th(tr("html.ab.col.cited"), true), th(tr("html.ab.col.none"), true)],
        rows: CHAT.map((c) => tableRow(c)), note: tr("html.ab.note.chat") },
    ]);
  }

  function drawSources() {
    if (!credits) {
      waitIn(sourcesBox);
      foot.innerHTML = "";
      return;
    }
    cards(sourcesBox, credits.groups.map((g) => {
      const uses = g.rows.some((r) => r.use);
      return {
        key: `sources:${g.key}`, tag: count("html.cr.items", g.rows.length), title: known(`html.cr.g.${g.key}`, g.title),
        few: few(g.rows.map((r) => r.name)), fewEn: true, hint: tr("html.cr.open"),
        head: [th(tr("html.cr.col.name")), th(tr("html.cr.col.licence")), ...(uses ? [th(tr("html.cr.col.use"))] : [])],
        rows: g.rows.map((r) => `<tr>
          <td>${r.url ? link(r.url, r.name) : en(r.name)}${r.where ? `<small class="cr-where">${en(r.where)}</small>` : ""}</td>
          <td>${en(r.licence || "–")}</td>${uses ? `<td>${r.use ? en(r.use) : "–"}</td>` : ""}</tr>`),
      };
    }));
    const parts = [`${esc(tr("html.cr.ai"))} ${link(credits.ai_usage, "docs/AI_USAGE.md")}`];
    if (credits.licence) parts.push(`${esc(tr("html.cr.licence"))} ${en(credits.licence.summary)}`);
    foot.innerHTML = parts.map((p) => `<span>${p}</span>`).join("");
  }

  // ---- The window: a card's name, what it holds, its list as a table and its note. ----
  function fillList() {
    const g = dialog && shown && lists.get(shown);
    if (!g) return;
    const q = (s) => dialog.querySelector(s);
    const tag = q(".ch-dialog-tag");
    tag.textContent = g.tag;
    if (g.tagEn) { tag.lang = "en"; tag.dir = "ltr"; } else { tag.removeAttribute("lang"); tag.removeAttribute("dir"); }
    q(".code-dialog-title").textContent = g.title;
    // The models' and the sources' tables keep their own column styles (.ab-models, .cr-table).
    q("table").className = `facts ab-table${shown.startsWith("models:") ? " ab-models" : shown.startsWith("sources:") ? " cr-table" : ""}`;
    q("thead").innerHTML = `<tr>${(g.head || []).join("")}</tr>`;
    q("tbody").innerHTML = (g.rows || []).join("");
    q(".ab-main").hidden = !(g.rows || []).length;
    const extra = q(".ab-extra");
    extra.innerHTML = g.html ? g.html() : "";
    extra.hidden = !g.html;
    const note = q(".ab-dialog-note");
    note.textContent = g.note || "";
    note.hidden = !g.note;
  }
  function openList(key) {
    if (!dialog || !lists.has(key)) return;
    shown = key;
    fillList();
    window.TGLog?.log("about", "list opened", key);
    dialog.showModal();
    dialog.querySelector(".code-dialog-body").scrollTop = 0;
  }
  // Closing fades it out softly first, as the code window does (its X, Escape or a click outside it).
  function closeList() {
    if (!dialog?.open || dialog.classList.contains("closing")) return;
    const done = () => { dialog.close(); dialog.classList.remove("closing"); };
    if (reduced) return done();
    dialog.classList.add("closing");
    setTimeout(done, 320);
  }
  if (dialog) {
    dialog.querySelector(".dialog-x").addEventListener("click", closeList);
    dialog.addEventListener("click", (e) => { if (e.target === dialog) closeList(); });
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); closeList(); });
  }

  function draw() {
    drawData();
    drawModels();
    drawResults();
    drawHere();
    drawSources();
    fillList();
  }

  // Read again at every visit, so a changed CREDITS.md, LICENSE, NOTICE or model shows without reloading the page.
  async function read() {
    failed = false;
    const get = (url) => fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
    const [c, m, k, r, i] = await Promise.allSettled([get("/api/credits"), get("/api/about/models"), get("/api/model-card"), get("/api/media/status"),
      get("/api/improve?upto=1")]);
    if (i.status === "fulfilled") grown = { asked: i.value.requery.count, kept: i.value.learned.count, unresolved: (i.value.requery.states || {}).unresolved || 0 };
    if (c.status === "fulfilled") credits = c.value;
    if (m.status === "fulfilled") rows = m.value.rows;
    if (k.status === "fulfilled") card = k.value;
    if (r.status === "fulfilled") readers = r.value.components || [];
    failed = c.status === "rejected" || m.status === "rejected";
    draw();
  }
  new MutationObserver(() => { if (!page.hidden) read(); }).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  draw();
  if (!page.hidden) read();
  if (window.TG) window.TG.onLang(draw);
})();
