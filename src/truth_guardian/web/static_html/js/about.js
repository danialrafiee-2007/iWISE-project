// The About page's cards that open (D-282, D-284: one standard, the class "opens"). A card of The challenge opens its
// window over the page, the window the code
// map opens its boxes in (D-207): what it does, told in the page's language; its numbers and files as code, in English
// as the code and the models' cards write them; and where in the app to see it. A stage of How it works opens its part
// of the architecture map, the modules that do it lit in gold, with a card beside the map telling the stage in more
// words than the map's own (js/arch-graph.js).

(() => {
  const page = document.querySelector('.page[data-page="about"]');
  if (!page) return;
  const dialog = document.getElementById("ch-dialog");
  const tr = (key) => (window.TG ? window.TG.t(key) : key);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wait = (ms) => new Promise((done) => setTimeout(done, reduced ? 0 : ms));

  // Each card's facts (a name, then what it says, measured on data the models did not learn from) and where to see it:
  // "try" a tab of Model performance, "chat" the home page's chat, "runs" this page's Where it runs, "map" its place on
  // the architecture map (ON_MAP below). Since D-297 a model's facts are the Architecture map's list's (TG_ARCH_CHAIN,
  // js/arch-data.js, D-295), the project's main reference: its base, its data, its measure and the locked one, if any.
  const CARDS = {
    d1: {
      facts: [
        ["TG_FUSION", "logistic regression + gradient boosting over the signals, the team's own"],
        ["risk", "calibrated (Platt) → reads as a probability, with conformal lines"],
        ["TG_PROFILES", "fitted for today's TG_FUSION on 50 labelled HaluEval dev answers a domain → on the 450 it did not see: QA 0.867 → 0.911 · dialogue 0.652 → 0.721 · summary 0.658 → 0.790"],
        ["RAGTruth dev", "today's TG_FUSION: AUROC 0.884 → 0.906 with TG3 and TG4 on Kaggle (95% CI 0.888–0.922) · 0.904 for the copy the app runs, rebuilt here"],
        ["RAGTruth test", "AUROC 0.856 · best baseline 0.687 (locked; the system of 2026-11-07, before TG3 and TG4, D-172; first opening 0.859)"],
        ["HaluEval", "QA 0.933 · dialogue 0.670 · summary 0.691 (locked; the same system)"],
        ["several samples", "up to 100 together, each with its own sources alone (JSONL, or one after the other) → judged right, precision, recall and F1 only where the right answers are given"],
        ["code", "fusion.py · adapt.py · conformal.py · pipeline.py · triage.py · web/groups.py"],
      ],
      go: [["try", "tab-report"], ["map"]],
    },
    d2: {
      facts: [
        ["TG1", "ModernBERT-base on RAGTruth train → exact words, cross-fitted span F1 0.406 (TG_WORDS_LITE) → 0.581"],
        ["TG_WORDS_LITE", "all-MiniLM-L6-v2 → the first exact-word detector, used when TG1 is missing (span F1 0.406)"],
        ["TG4", "ModernBERT-base, the whole answer → suspect words, span F1 0.511 → 0.603; TG_FUSION 0.884 → 0.906 with it"],
        ["TG7", "from TG4 → conflict or not, 830 flagged dev sentences: accuracy 0.682 (the rules) → 0.948, macro F1 0.405 → 0.940"],
        ["short sources", "under 100 words, which TG7 does not read: the team's own rule, conflict or baseless told right for 0.500 → 0.833 of 300 claims made from RAGTruth dev (D-387)"],
        ["long files", "TG7 reads the source sentences closest to each claim, 1,024 tokens of them → beside a file of 4,000 tokens the kind told right for 70% → 76.7% of 120 sentences of RAGTruth dev; a check beside a four-page file 146 s → 47 s (D-392)"],
        ["data", "trained on RAGTruth train, measured on RAGTruth dev"],
        ["code", "detector.py · signals.py · errortype.py · explain.py"],
      ],
      go: [["try", "tab-report"], ["map"]],
    },
    d3: {
      facts: [
        ["evidence", "BM25 + meaning, fused by rank → the top 5 passages per sentence"],
        ["TG_CLAIMMAP", "the team's own code (C1): each claim → its evidence → its source, in the full report"],
        ["each source", "supports · contradicts · unrelated"],
        ["shown", "the closest source sentence and the next two → the right one among them for 37% → 77% of 87 quoted conflicts (RAGTruth dev, D-387)"],
        ["evidence given", "each sentence: word for word · with words left out · in other words · in dispute between the sources · different · in no source → 237 of 240 right before the second and the fourth were told apart (D-403), 231 of 240 on a second draw (RAGTruth dev); never a source beside the sources"],
        ["scanned PDF", "its pages read offline by Tesseract 5.5 → words read right 99.7% in English, 72.5% in Persian (51 pages of known text in eight languages, D-391)"],
        ["code", "evidence.py · retrieval.py · claims.py · report.py · js/claimmap.js"],
      ],
      go: [["try", "tab-report"], ["map"]],
    },
    d4: {
      facts: [
        ["live guardian", "each step of the run checked as it happens"],
        ["TG_TRACER", "the team's own → the step where it went wrong · AUROC out of fold 0.562 · the team's runs 0.760, the step within one in 83% · locked AgentHallu test 0.534 (D-109)"],
        ["TG5", "Qwen3.6-35B-A3B IQ2_M as it is, offline (llama.cpp) → AUROC 0.647 (95% CI 0.571–0.717) · locked AgentHallu test 0.666 (95% CI 0.613–0.719, D-381)"],
        ["below its line", "TG5 under 50% is no proof: 138 of the 253 locked test runs there held a hallucination, and the page says so (D-392)"],
        ["documents", "those the agent was given are read with its run: known from its first step, and its final answer is checked against them (D-386)"],
        ["data", "all 231 AgentHallu dev runs; the 462 locked test runs once (D-381)"],
        ["code", "tracer.py · rag/agentjudge.py"],
      ],
      go: [["try", "tab-agent"], ["map"]],
    },
    d5: {
      facts: [
        ["TG2", "mDeBERTa-v3-base on RAGTruth and PsiloQA train → Persian AUROC 0.788 → 0.885 (PsiloQA dev, 164 answers)"],
        ["TG_FUSION_MULTI", "dev AUROC es 0.849 (480) · zh 0.844 (587) · fr 0.814 (455) · ar 0.770 (106)"],
        ["TG6", "mDeBERTa-v3-base-mnli-xnli on SQuAD v1.1 → short answers, XQuAD cases: English 0.495 → 0.981, four other languages 0.977 to 0.994"],
        ["TG6, hard answers", "a false detail beside the right one, half answers: 2,053 purposely hard ones, 73% → 94% told right (D-390)"],
        ["languages", "en · fa · ar · zh · fr · ru · es"],
        ["telling them", "RAGTruth dev's 1,506 English answers given the full English check: 94.4% → 100% (D-388)"],
        ["left out", "a document in a language the check does not read beside the answer, named in the report; with nothing left to read, a light check and no verdict"],
        ["code", "multicheck.py · shortanswer.py · language.py"],
      ],
      go: [["try", "tab-report"], ["map"]],
    },
    m1: {
      facts: [
        ["TG_AUDIO", "Whisper large-v3-turbo, its decoder trained by the team on FLEURS train (7 languages)"],
        ["word errors", "FLEURS test on this CPU: 0.221 (the speech model the app had before) → 0.092 (mean of 7) · Persian 0.560 → 0.131"],
        ["local", "the recording becomes text on this computer"],
        ["online", "a free online model transcribes it again when connected"],
        ["Guardian", "the two readings compared sentence by sentence"],
        ["code", "media/speech.py · rag/second.py"],
      ],
      go: [["chat"], ["map"]],
    },
    m2: {
      facts: [
        ["TG_IMAGE", "Qwen3-VL-2B-Instruct, LoRA by the team on PixMo-Cap, PixMo-AMA, PixMo-Docs, TextVQA, COCO and FLEURS"],
        ["CHAIRi", "300 COCO dev images, objects named that are not there: 0.116 (the base, whole description) → 0.072 (the first two sentences the app keeps; 0.152 whole) · objects named 33% → 57%"],
        ["OCR", "the text written in the picture"],
        ["online", "a free online model describes it again when connected"],
        ["licence", "non-commercial research and teaching only"],
        ["code", "media/vision.py · media/ocr.py · rag/second.py"],
      ],
      go: [["chat"], ["map"]],
    },
    m3: {
      facts: [
        ["heal", "flagged sentences rewritten from the answer's own sources"],
        ["TG_CALC", "the team's own code (C2): every calculation recomputed, the right number put in · 14 of 15 wrong ones caught and fixed · no false alarm on 828 grounded RAGTruth dev answers"],
        ["again", "the fixed answer goes through the whole check again"],
        ["code", "heal.py · calc.py · correct.py"],
      ],
      go: [["try", "tab-report"], ["map"]],
    },
    m4: {
      facts: [
        ["Fool the Guardian", "you slip a lie into an answer, by one of 20 tricks or your own edit, and the Guardian has to catch it · suite: 761 answers (701 with one lie, 60 left as they were), 759 measured through the running app on 2026-12-07"],
        ["TG_LIAR", "the team's own code (C3): the local model (today TG_IMAGE) told to slip in one subtle lie · 2026-11-27: the Guardian caught 39 of 107, 17 in the right place · 255 hard examples for TG3"],
        ["score", "the duel's, for both sides, from 0 for 0 each time the app starts"],
        ["code", "liar.py · perturb.py · js/fool.js"],
      ],
      go: [["try", "tab-fool"], ["map"]],
    },
    m5: {
      facts: [
        ["text check", "processor only · no graphics card · no internet"],
        ["models", "inside the project folder · the heaviest through ONNX Runtime"],
        ["cache", "repeated sentences answered from a cache → a few seconds"],
        ["privacy", "no answer, document or source leaves the computer"],
        ["sound · images", "the online mode: a second reading when connected"],
      ],
      go: [["try", "tab-report"], ["map"]], // D-287: the check itself, offline, where a judge can try it
    },
    // D-292: the project's work beyond the challenge the page did not name: the chat that answers from documents, what
    // shows how the engine is made, and the judges' one-file install.
    m6: {
      facts: [
        ["library", "documents, recordings and pictures, cut into passages (rag/library.py)"],
        ["answer", "the Guardian's own, written by TG_IMAGE on this computer from the passages and the offline encyclopedia"],
        ["online", "asked at the same time: a free model, checked against the pages it named, sources found online, the documents and the encyclopedia"],
        ["check", "the whole Guardian on both answers, then each sentence of one against the other; the chat shows the online one"],
        ["name", "asked its name, it answers from its own record (Truth Guardian)"],
        ["measured", "documents alone, before both were asked: 200 questions, 5 languages: answered 85–100%, 'not in the documents' said 85–95%"],
        ["agent", "283 tasks of several questions, English and Persian: 16% → 68% right · 1,038 questions answered by an added file: 59% → 76% right"],
        ["code", "rag/library.py · rag/answer.py · rag/both.py · rag/free.py · rag/encyclopedia.py · rag/selfname.py · rag/agent.py · rag/questions.py · rag/sums.py · js/chat.js"],
      ],
      go: [["chat"], ["map"]],
    },
    m7: {
      facts: [
        ["map", "every part, module and function of the engine, each opening its real code (js/arch-src.js)"],
        ["progress", "every measured step of the models since 2026-10-21 (eval/results/progress.json)"],
        ["tour", "the site and its brain, step by step, in seven languages"],
        ["log", "what the page and the engine did, live"],
        ["decisions", "every decision and its reason: docs/DECISIONS.md"],
        ["AI use", "every AI contribution and the member who verified it: docs/AI_USAGE.md"],
      ],
      go: [["see", "tab-progress"], ["map"]],
    },
    m8: {
      facts: [
        ["file", "Get-Truth-Guardian.bat, from the README and the GitHub Release"],
        ["download", "the package in parts, each checked by its SHA-256"],
        ["install", "unpacked, the parts freed, a desktop shortcut made"],
        ["start", "TruthGuardian.bat opens the site"],
        ["after", "offline; the online mode only when connected"],
      ],
      go: [["runs"]],
    },
  };

  const SIGNS = {
    map: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="3.6" r="1.6"/><circle cx="20" cy="15.5" r="1.6"/><circle cx="4" cy="15.5" r="1.6"/><path d="M12 5.2v3.6M18.6 14.6l-3.7-1.4M5.4 14.6l3.7-1.4"/></svg>',
    try: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3z"/><path d="M8.5 12l2.5 2.5 4.5-5"/></svg>',
    chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a7.5 7.5 0 01-11.2 6.5L4 20l1.5-4.6A7.5 7.5 0 1120 12z"/></svg>',
    runs: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9.5 9.5h5v5h-5zM9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/></svg>',
  };
  SIGNS.see = SIGNS.try;
  const LABELS = { map: "html.chx.goMap", try: "html.chx.goTry", see: "html.chx.goSee", chat: "html.chx.goChat", runs: "html.chx.goRuns" };

  // A fact's words coloured as the code window colours code: TG names as classes, numbers, arrows and what is in
  // brackets as a note.
  const paint = (text) => esc(text).replace(
    /(\([^)]*\))|(→)|\b(TG(?:\d|_[A-Z_]+))\b|((?<=^|[\s(])\d+(?:\.\d+)?(?=$|[\s),·]))/g,
    (m, note, arrow, tg, num) => note ? `<span class="tok-com">${note}</span>` : arrow ? `<span class="tok-kw">${arrow}</span>`
      : tg ? `<span class="tok-cls">${tg}</span>` : `<span class="tok-num">${num}</span>`);

  let shown = null;
  function fill() {
    if (!dialog || !shown) return;
    const card = CARDS[shown], tile = page.querySelector(`[data-ch="${shown}"]`);
    const q = (s) => dialog.querySelector(s);
    dialog.classList.toggle("gold", shown.startsWith("m"));
    q(".ch-dialog-tag").textContent = tile?.querySelector(".stage-no")?.textContent || "";
    q(".code-dialog-title").textContent = tr(`html.ch.${shown}.t`);
    q(".ch-dialog-text").textContent = tr(`html.chx.${shown}`);
    q(".ch-dialog-h").textContent = tr("html.chx.facts");
    const width = Math.max(...card.facts.map(([name]) => name.length)) + 2;
    q(".ch-facts code").innerHTML = card.facts
      .map(([name, text]) => `<span class="code-line"><span class="tok-fn">${esc(name.padEnd(width))}</span>${paint(text)}</span>`).join("\n");
    const go = q(".ch-dialog-go");
    go.innerHTML = card.go.map(([kind, target], i) => `<button type="button" class="${i ? "btn-ghost" : "btn-accent"} ch-go" data-go="${kind}" data-target="${target ?? ""}">${SIGNS[kind]}<span>${esc(tr(LABELS[kind]))}</span></button>`).join("");
    go.querySelectorAll(".ch-go").forEach((b) => b.addEventListener("click", () => leave(b.dataset.go, b.dataset.target || null)));
  }

  function open(id) {
    if (!dialog || !CARDS[id]) return;
    shown = id;
    fill();
    window.TGLog?.log("about", "card opened", id);
    dialog.showModal();
    dialog.querySelector(".code-dialog-body").scrollTop = 0;
  }
  // Closing fades it out softly first, as the code window does (its X, Escape or a click outside it).
  function close(then) {
    if (!dialog?.open || dialog.classList.contains("closing")) { then?.(); return; }
    const done = () => { dialog.close(); dialog.classList.remove("closing"); then?.(); };
    if (reduced) return done();
    dialog.classList.add("closing");
    setTimeout(done, 320);
  }
  // A button of the window: the window closes, then the place it names opens.
  function leave(kind, target) {
    const id = shown, tag = page.querySelector(`[data-ch="${id}"] .stage-no`)?.textContent || "";
    close(async () => {
      if (kind === "runs") return window.TG?.openTab?.("tab-ab-runs");
      if (kind === "try" || kind === "see") {
        // A tab of this page (Progress, D-311) opens here; the others are Model performance's.
        if (!page.contains(document.getElementById(target))) await window.TG?.go?.("/models");
        window.TG?.openTab?.(target);
        // From Offline and private (D-287): the check's offline label lights once, so the judge sees where it is said.
        if (id === "m5") setTimeout(() => { const chip = document.getElementById("check-offline"); chip?.classList.remove("flash"); void chip?.offsetWidth; chip?.classList.add("flash"); }, reduced ? 0 : 500);
        return;
      }
      if (kind === "chat") {
        await window.TG?.go?.("/");
        await wait(450);
        document.getElementById("chat")?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
        return document.getElementById("chat-input")?.focus({ preventScroll: true });
      }
      await window.TG?.go?.("/architecture");
      await wait(900);
      showOnMap(id, tag);
    });
  }

  // Where each card is on the architecture map: its part (null: the whole map) and the circles lit there, with a card
  // beside the map telling, in the page's language, how those circles do what the card says (as a stage of How it works
  // does, js/arch-graph.js).
  const ON_MAP = {
    d1: ["verdict", ["g_pipe", "g_fus", "g_rep", "v_triage"]],
    d2: ["detect", ["t_p1", "t_p4", "t_p7"]],
    d3: ["evidence", ["e_enc", "g_ret"]],
    d4: ["detect", ["g_trace", "d_p5"]],
    d5: ["detect", ["t_p2", "g_multi", "t_p6"]],
    m1: ["input", ["m_sp"]],
    m2: ["input", ["m_ocr", "m_vis"]],
    m3: ["verdict", ["g_heal", "v_help"]],
    m4: ["verdict", ["v_test"]],
    m5: [null, ["part:input", "part:evidence", "part:detect", "part:verdict", "part:answers"]],
    m6: ["answers", ["a_both", "a_gen", "a_check", "a_agent", "r_mem"]],
    m7: [null, []],
  };
  function showOnMap(id, tag) {
    const [part, mods] = ON_MAP[id];
    window.TGArchMap?.guide?.({
      part, mods,
      from: () => `${tr("html.gd.fromCh")} · ${tag}`,
      title: () => tr(`html.ch.${id}.t`),
      text: () => tr(`html.gd.${id}`),
      hint: id === "m7" ? () => tr("html.gd.hintMap") : part ? null : () => tr("html.gd.hintParts"),
      back: { label: () => tr("html.gd.backCh"), tab: "tab-ab-challenge" },
    });
  }

  // How it works: each stage, its part of the architecture map and the modules that do it.
  const STAGES = {
    1: ["evidence", ["e_enc", "g_ret"]],
    2: ["detect", ["g_sym", "g_sig", "d_hhemm", "t_p1", "t_p3", "t_p4", "t_p2", "t_p6"]],
    3: ["verdict", ["g_fus"]],
    4: ["detect", ["d_nlim", "d_rules", "d_agree"]],
    5: ["verdict", ["g_rep", "g_exp", "g_heal", "v_triage", "v_help"]],
    // Besides a text answer (D-292): an agent's run, and a recording or a picture.
    6: ["detect", ["g_trace", "d_p5"]],
    7: ["input", ["m_sp", "m_ocr", "m_vis"]],
  };
  async function toMap(n) {
    const [part, mods] = STAGES[n] || [];
    if (!part) return;
    window.TGLog?.log("about", "stage to the map", n);
    await window.TG?.go?.("/architecture");
    await wait(900);
    window.TGArchMap?.guide?.({
      part, mods,
      from: () => `${tr("html.gd.from")} · 0${n} · ${tr(`about.s${n}.label`)}`,
      title: () => tr(`about.s${n}.title`),
      text: () => tr(`html.gd.s${n}`),
      back: { label: () => tr("html.gd.back"), tab: "tab-ab-engine" },
    });
  }

  // Where it runs (D-284): each mode opens its place on the architecture map with a card telling it, as a stage does: the
  // text check's five offline parts on the whole map, the online mode's blue part with what it does there.
  const RUNS = {
    offline: [null, ["part:input", "part:evidence", "part:detect", "part:verdict", "part:answers"], "t", () => tr("html.gd.hintParts")],
    online: ["online", ["a_sec", "a_free", "a_src", "a_lab"], "o", null],
  };
  async function runsToMap(mode) {
    const [part, mods, k, hint] = RUNS[mode] || [];
    if (!k) return;
    window.TGLog?.log("about", "mode to the map", mode);
    await window.TG?.go?.("/architecture");
    await wait(900);
    window.TGArchMap?.guide?.({
      part, mods, hint,
      from: () => `${tr("html.gd.fromRuns")} · ${tr(`html.runs.${k}.tag`)}`,
      title: () => tr(`html.runs.${k}.t`),
      text: () => tr(`html.gd.${mode}`),
      back: { label: () => tr("html.gd.backRuns"), tab: "tab-ab-runs" },
    });
  }

  // A card opens with a click, Enter or Space.
  const activate = (tile, run) => {
    tile.addEventListener("click", run);
    tile.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); run(); } });
  };
  page.querySelectorAll("[data-ch]").forEach((tile) => activate(tile, () => open(tile.dataset.ch)));
  page.querySelectorAll("[data-stage]").forEach((tile) => activate(tile, () => toMap(tile.dataset.stage)));
  page.querySelectorAll("[data-run]").forEach((tile) => activate(tile, () => runsToMap(tile.dataset.run)));
  if (dialog) {
    dialog.querySelector(".dialog-x").addEventListener("click", () => close());
    dialog.addEventListener("click", (e) => { if (e.target === dialog) close(); });
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
    if (window.TG) window.TG.onLang(fill);
  }
})();
