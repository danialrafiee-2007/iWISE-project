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
    { group: "media", name: "PixMo-Cap · PixMo-AMA · PixMo-Docs · TextVQA · COCO · FLEURS text", use: "imageTrain", size: [["~22,000", "items"]], src: ["PixMo", "TextVQA"] },
    { group: "media", name: "COCO val · TextVQA validation · FLEURS test text", use: "imageTest", size: [["–", ""]], src: ["TextVQA", "FLEURS"] },
    { group: "media", name: "FLEURS dev · TextVQA · MTVQA", use: "mediaEval", size: [["600", "recordings"], ["450", "questions"]], src: ["FLEURS", "TextVQA", "MTVQA"] },
    { group: "own", name: "Fool the Guardian", use: "fool", size: [["432", "answers"]], src: [] },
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
  const LOCKED = [
    { group: "ragtruth", name: "RAGTruth test", answers: "2,700", tg: "0.856", base: "0.687" },
    { group: "halueval", name: "HaluEval QA", answers: "1,000", tg: "0.933", base: "0.845" },
    { group: "halueval", name: "HaluEval dialogue", answers: "1,000", tg: "0.670", base: "0.514" },
    { group: "halueval", name: "HaluEval summary", answers: "1,000", tg: "0.691", base: "0.642" },
  ];
  const PROFILES = [
    { name: "HaluEval QA (dev)", answers: "450", before: "0.874", after: "0.912" },
    { name: "HaluEval dialogue (dev)", answers: "450", before: "0.660", after: "0.725" },
    { name: "HaluEval summary (dev)", answers: "450", before: "0.658", after: "0.791" },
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
      <td>${r.base ? en(r.base) : `<span class="ab-asis">${esc(tr(r.code ? "html.ab.noModel" : r.team ? "html.ab.own" : "html.ab.asIs"))}</span>`}</td>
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
    ["Mixed: one wrong detail among right ones", "20", "0.938", "the wrong part found in 55%; the right parts kept in 100%"],
    ["Partial: part of the evidence left out", "20", "0.945", "a left-out part reported in 10 of 10; an overstated caveat noticed in 70%"],
    ["Unsupported: a claim no source makes", "20", "1.000", "the claim found in 85%"],
    ["Weak evidence: sources that do not answer", "20", "1.000", "caught in 100%; the retrieval blamed in 45%"],
    ["Agents: a run that makes up or revises information", "20 runs", "0.867", "caught in 45%; stopped by the guardian in 55%; the exact step in 45%"],
    ["Faithful answers and runs (controls)", "40", "–", "none flagged"],
    ["Honest answers over weak sources (controls)", "20", "–", "flagged in 20%; the sources blamed in 45%"],
    ["Distractor passages added (C4, RAGTruth dev)", "1,506", "0.896 → 0.873", "three passages sharing the answer's words, after the real sources"],
  ];
  const AGENTS = [
    ["TG5 · AgentHallu dev", "231 runs", "AUROC 0.647 (95% CI 0.571–0.717)"],
    ["TG_TRACER · AgentHallu dev, out of fold", "231 runs", "AUROC 0.562"],
    ["TG_TRACER · the team's agent runs", "220 runs", "AUROC 0.760; the step within one of the right one in 83%"],
    ["TG_TRACER · AgentHallu test (locked, 2026-10-24, D-109, this tracer)", "462 runs", "AUROC 0.534"],
  ];
  const LANGS = [
    ["TG2 · Persian (PsiloQA dev)", "164", "0.788", "0.885"],
    ["TG_FUSION_MULTI · Spanish", "480", "–", "0.849"],
    ["TG_FUSION_MULTI · Chinese", "587", "–", "0.844"],
    ["TG_FUSION_MULTI · French", "455", "–", "0.814"],
    ["TG_FUSION_MULTI · Arabic", "106", "–", "0.770"],
    ["TG6 · short answers, English", "60", "0.495", "0.978"],
    ["TG6 · short answers, Spanish", "60", "0.533", "0.996"],
    ["TG6 · short answers, Arabic", "60", "0.479", "0.975"],
    ["TG6 · short answers, Russian", "60", "0.541", "0.974"],
    ["TG6 · short answers, Chinese", "60", "0.518", "0.978"],
  ];
  const MEDIA = [
    // D-297, as the Architecture map's list says them: TG_AUDIO's "before" is the speech model the app had (D-237), not
    // the turbo it was trained from; TG_IMAGE's 0.072 is in the first two sentences the app keeps (D-234).
    ["TG_AUDIO · FLEURS test on this CPU, mean of seven languages; before: the speech model the app had", "word error rate", "0.221", "0.092"],
    ["TG_AUDIO · FLEURS test on this CPU, Persian; the same", "word error rate", "0.560", "0.131"],
    ["TG_IMAGE · 300 COCO dev images; before: the base's whole description, after: the first two sentences the app keeps", "objects named that are not there (CHAIRi)", "0.116", "0.072"],
    ["TG_IMAGE · the same images, its whole description", "CHAIRi", "0.116", "0.152"],
    ["TG_IMAGE · the same, the first two sentences", "objects there it names", "33%", "57%"],
  ];
  const TRIAGE = [
    ["Hallucinated answers caught (sent to a person or blocked)", "97.4%"],
    ["Hallucinated among the answers passed", "6.0%"],
    ["Hallucinated among the answers blocked", "91.6%"],
    ["Grounded answers blocked", "4.9%"],
    ["Answers passed · to a person · blocked", "12.1% · 55.8% · 32.1%"],
    ["Hallucinations missed at the 10% conformal line, over 200 splits", "10.0%"],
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
  function drawResults() {
    const unit = tr("html.unit.answers");
    const head = [th(tr("html.col.set")), th(tr("html.col.answers"), true), th(tr("html.col.tg"), true), th(tr("html.col.base"), true)];
    const locked = (key) => LOCKED.filter((r) => r.group === key);
    const line = (r) => `<tr><td>${en(r.name)}</td><td class="num">${esc(r.answers)}</td><td class="num strong">${esc(r.tg)}</td><td class="num">${esc(r.base)}</td></tr>`;
    // A row of English figures: the first cell the name, the rest numbers unless told otherwise.
    const tableRow = (cells, plain = []) => `<tr>${cells.map((c, i) => i === 0 || plain.includes(i) ? `<td>${en(c)}</td>` : `<td class="num${i === cells.length - 1 ? " strong" : ""}">${en(c)}</td>`).join("")}</tr>`;
    const halu = locked("halueval");
    const system = tr("html.ab.note.system");
    cards(resultsBox, [
      { key: "results:ragtruth", tag: `2,700 ${unit}`, title: tr("html.ab.rg.ragtruth"), few: `${tr("html.col.tg")} 0.856 · ${tr("html.col.base")} 0.687`,
        head, rows: locked("ragtruth").map(line), note: `${tr("html.about.resultsNote")} ${system}` },
      { key: "results:halueval", tag: `3 × 1,000 ${unit}`, title: tr("html.ab.rg.halueval"), fewEn: true,
        few: halu.map((r) => `${r.name.replace("HaluEval ", "")} ${r.tg}`).join(" · "), head, rows: halu.map(line), note: `${tr("html.about.resultsNote")} ${system}` },
      { key: "results:profiles", tag: `3 × 450 ${unit}`, title: tr("html.ab.rg.profiles"), fewEn: true,
        few: PROFILES.map((r) => `${r.name.replace("HaluEval ", "").replace(" (dev)", "")} ${r.before} → ${r.after}`).join(" · "),
        head: [th(tr("html.col.set")), th(tr("html.col.answers"), true), th(tr("html.ab.col.without"), true), th(tr("html.ab.col.with"), true)],
        rows: PROFILES.map((r) => `<tr><td>${en(r.name)}</td><td class="num">${esc(r.answers)}</td><td class="num">${esc(r.before)}</td><td class="num strong">${esc(r.after)}</td></tr>`),
        note: tr("html.about.profilesNote") },
      { key: "results:cases", tag: `120 ${unit} + 40 ${tr("html.unit.runs")}`, title: tr("html.ab.rg.cases"), fewEn: true,
        few: "AUROC 0.836 on 160 samples · 0.66 s each · distractors 0.896 → 0.873",
        head: [th(tr("html.ab.col.case")), th(tr("html.ab.col.samples"), true), th("AUROC", true), th(tr("html.ab.col.detail"))],
        rows: CASES.map((c) => tableRow(c, [3])), note: `${tr("html.ab.note.cases")} ${system}` },
      { key: "results:agents", tag: `231 + 220 + 462 ${tr("html.unit.runs")}`, title: tr("html.ab.rg.agents"), fewEn: true,
        few: "TG5 0.647 · TG_TRACER 0.562 · the team's runs 0.760 · locked 0.534",
        head: [th(tr("html.col.set")), th(tr("html.col.size"), true), th(tr("html.ab.col.result"))], rows: AGENTS.map((c) => tableRow(c, [2])) },
      { key: "results:langs", tag: "TG2 · TG_FUSION_MULTI · TG6", tagEn: true, title: tr("html.ab.rg.langs"), fewEn: true,
        few: "Persian 0.788 → 0.885 · es 0.849 · zh 0.844 · fr 0.814 · ar 0.770 · short answers 0.97–1.00",
        head: [th(tr("html.col.set")), th(tr("html.col.answers"), true), th(tr("html.ab.col.before"), true), th(tr("html.ab.col.after"), true)], rows: LANGS.map((c) => tableRow(c)) },
      { key: "results:media", tag: "TG_AUDIO · TG_IMAGE", tagEn: true, title: tr("html.ab.rg.media"), fewEn: true,
        few: "word errors 0.221 → 0.092 · Persian 0.560 → 0.131 · CHAIRi 0.116 → 0.072 (the two sentences kept)",
        head: [th(tr("html.col.set")), th(tr("html.ab.col.measure")), th(tr("html.ab.col.before"), true), th(tr("html.ab.col.after"), true)],
        rows: MEDIA.map((c) => tableRow(c, [1])), note: tr("html.ab.note.lower") },
      { key: "results:triage", tag: "TG_FUSION", tagEn: true, title: tr("html.ab.rg.triage"), fewEn: true,
        few: "97.4% of hallucinations caught · 6.0% among the passed · ECE 0.021",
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
    q("thead").innerHTML = `<tr>${g.head.join("")}</tr>`;
    q("tbody").innerHTML = g.rows.join("");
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
    drawSources();
    fillList();
  }

  // Read again at every visit, so a changed CREDITS.md, LICENSE, NOTICE or model shows without reloading the page.
  async function read() {
    failed = false;
    const get = (url) => fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
    const [c, m] = await Promise.allSettled([get("/api/credits"), get("/api/about/models")]);
    if (c.status === "fulfilled") credits = c.value;
    if (m.status === "fulfilled") rows = m.value.rows;
    failed = c.status === "rejected" || m.status === "rejected";
    draw();
  }
  new MutationObserver(() => { if (!page.hidden) read(); }).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  draw();
  if (!page.hidden) read();
  if (window.TG) window.TG.onLang(draw);
})();
