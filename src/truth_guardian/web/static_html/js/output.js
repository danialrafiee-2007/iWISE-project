// What one step of a check gave (D-434): a box of the diagram (js/diagram.js) opens this window over the page, in the manner
// of the Architecture page's code window. It shows the step, what it does, where its input comes from and where its output
// goes, the output itself sentence by sentence, and under it the very values the engine passed on (steps.py). It closes with
// its X, Escape or a click beside it; the arrows at its foot go to the steps before and after.
//
// TGOutput.open(step, check), check: { stages, plan, outputs, done } of js/check.js; refresh(check) while the check goes on.
// TGOutput.show({ at, view, back }) opens the same window on the boxes of another diagram (the claim map, D-435): view(at)
// returns what it says of the box at, { title, role, desc, heads, from, to, gave, raw, back, next }; from and to are chips
// [[at, name]], back and next one such or none; back() finds the box to return to.

(() => {
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const t = (key, vars) => tr(`html.out.${key}`, vars);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[window.TG?.lang] || window.TG?.lang || "en";
  const int = (x) => new Intl.NumberFormat(loc()).format(x);
  const pct = (x) => (x == null ? "–" : new Intl.NumberFormat(loc(), { style: "percent", maximumFractionDigits: x > 0 && x < 0.01 ? 1 : 0 }).format(x));
  const quote = (x) => `“${esc(x)}”`;

  // Where each step's output goes: the engine's own hand-overs (pipeline.py), not the order the steps are drawn in.
  const SIGNALS = ["lexical", "symbolic", "dense", "hhem", "p3", "p4"], RULES = ["polarity", "shifts", "flips", "values", "calc", "mismatch", "nearly"];
  const READS = [...SIGNALS, ...RULES, "detector", "claims", "checks", "multilingual", "persian", "given"]; // these read the answer and the sources
  const TO = {
    lexical: ["score"], symbolic: ["score", "claims"], dense: ["score"], hhem: ["score"], p3: ["score"], p4: ["score", "verdict"],
    polarity: ["score", "claims"], shifts: ["score", "verdict"], flips: ["score", "verdict"], values: ["score", "claims"], calc: ["score", "claims"], mismatch: ["score", "claims"], nearly: ["verdict"],
    score: ["detector", "claims", "checks", "verdict"], detector: ["verdict"], claims: ["verdict"], checks: ["verdict"], verdict: ["report"], given: ["report"],
    multilingual: ["score"], persian: ["verdict"],
  };
  const ABOUT = {
    symbolic: "g_sym", dense: "e_enc", hhem: "g_hhem", p3: "g_p3", p4: "g_p4", polarity: "d_polar", shifts: "d_shift", flips: "d_flip", values: "d_values", calc: "d_calc", mismatch: "d_mismatch",
    score: "g_fus", detector: "g_detsig", claims: "g_exp", checks: "d_agree", verdict: "g_rep", multilingual: "g_multi", persian: "g_apers",
  };

  // The steps this check takes, as the engine told them; from an older engine, the ones it went through.
  const planOf = (check) => (check.plan?.length ? check.plan : check.stages.map((s) => s.stage));
  function goes(step, check) {
    const plan = planOf(check), next = plan.indexOf("detector") > plan.indexOf("score");
    if (step === "answer" || step === "sources") return plan.filter((s) => READS.includes(s) && (step === "sources" || s !== "given"));
    return (TO[step] || []).filter((s) => s === "report" || (plan.includes(s) && !(step === "score" && s === "detector" && !next)));
  }
  const comes = (step, check) => ["answer", "sources", ...planOf(check)].filter((s) => goes(s, check).includes(step));
  const nameOf = (s) => (s === "report" ? t("report") : s === "answer" || s === "sources" ? tr(`html.flow.${s}`) : tr(`stage.${s}`));

  // ---- The output, as a person reads it ----

  // A sentence with the words the step marked, [word, start, end] each, at their own places: the same word may stand in it
  // twice. The engine counts whole characters, so an emoji is one.
  function marked(text, words) {
    const chars = [...text], cut = (a, b) => esc(chars.slice(a, b).join(""));
    let at = 0, html = "";
    for (const [, a, b] of [...(words || [])].sort((x, y) => x[1] - y[1])) {
      if (b <= at) continue;
      html += `${cut(at, Math.max(a, at))}<mark class="out-mark">${cut(Math.max(a, at), b)}</mark>`;
      at = b;
    }
    return html + cut(at);
  }
  const bar = (x, bad) => `<span class="out-value"><span class="mono">${esc(pct(x))}</span><span class="bar ${bad ? "bad" : "ok"}"><span style="width:${Math.round(Math.max(0, Math.min(1, x ?? 0)) * 100)}%"></span></span></span>`;
  const none = () => `<span class="rp-small">${esc(t("nothing"))}</span>`;
  const proof = (text, key = "html.map.evidence") => (text ? `<p class="rp-small"><b>${esc(tr(key))}</b> <span dir="auto">${quote(text)}</span></p>` : "");
  const change = (a, b) => `<p class="out-change"><span dir="auto">${quote(a)} → ${quote(b)}</span></p>`;
  function finding(r) {
    const made = (r.formulas || []).map((f) => `<p class="rp-small">${esc(t("formulas", { f }))}</p>`).join("");
    if (!r.found) return made || none();
    return `<b class="out-found">${esc(t("found"))}</b>${r.from && r.to ? change(r.from, r.to) : ""}${proof(r.evidence)}${made}`;
  }
  const counted = (key, [n, missing]) => `<p class="${missing ? "out-missing" : "rp-small"}">${esc(t(key, { n: int(n), m: int(missing) }))}</p>`;
  const CELLS = { // the columns after the sentence: [head, cell]
    lexical: [["lexical", (r) => bar(r.value)]],
    dense: [["dense", (r) => bar(r.value)]],
    hhem: [["hhem", (r) => bar(r.value)]],
    p3: [["risk", (r) => bar(r.value)]], p4: [["risk", (r) => bar(r.value)]], detector: [["risk", (r) => bar(r.value)]],
    persian: [["risk", (r) => `${bar(r.value)}${r.found ? finding(r) : ""}`]],
    symbolic: [["out", (r) => `${counted("numbers", r.numbers)}${r.elsewhere ? `<p class="out-missing">${esc(t("elsewhere", { m: int(r.elsewhere) }))}</p>` : ""}${counted("names", r.names)}`]],
    multilingual: [["dense", (r) => bar(r.value)], ["supports", (r) => bar(r.supports)], ["contradicts", (r) => bar(r.contradicts)], ["out", (r) => counted("numbers", r.numbers)]],
    score: [["before", (r) => bar(r.before)], ["after", (r) => `${bar(r.value, r.flagged)}${r.flagged ? `<b class="out-found">${esc(t("flagged"))}</b>` : ""}`]],
    claims: [["out", (r) => `${r.flagged ? `<b class="out-found">${esc(t("flagged"))}</b>` : ""}${(r.fixes || []).map(([a, b]) => change(a, b)).join("")}${proof(r.closest, "html.out.closest")}`]],
    checks: [["share", (r) => (r.value == null ? "–" : `<span class="mono">${esc(r.value > 0 ? "+" : "")}${esc(pct(r.value))}</span>`)]],
    ...Object.fromEntries(RULES.map((s) => [s, [["out", finding]]])),
  };
  const list = (items, tag = "ul") => `<${tag} class="out-list">${items.map((x) => `<li dir="auto">${x}</li>`).join("")}</${tag}>`;

  function table(step, out, texts) {
    const cells = CELLS[step];
    if (!cells || !out.rows) return "";
    return `<div class="table-wrap"><table class="facts out-table"><thead><tr><th class="num">#</th><th>${esc(t("sentence"))}</th>${cells.map(([head]) => `<th>${esc(head === "out" ? tr("html.ag.out") : t(head))}</th>`).join("")}</tr></thead>
      <tbody>${out.rows.map((r, i) => `<tr><td class="num">${int(i + 1)}</td><td dir="auto" class="out-said">${marked(texts[i] ?? "", r.words)}</td>${cells.map(([, cell]) => `<td>${cell(r)}</td>`).join("")}</tr>`).join("")}
      ${out.answer ? `<tr class="out-whole"><td></td><td>${esc(t("whole"))}</td><td>${bar(out.answer.before)}</td><td>${bar(out.answer.value, out.answer.value >= out.lines.answer)}</td></tr>` : ""}</tbody></table></div>`;
  }

  function gaveHTML(step, out, check) {
    const texts = check.outputs.answer?.out?.sentences || [];
    if (step === "answer") return `${out.question ? `<p class="rp-small"><b>${esc(tr("html.map.task"))}</b> <span dir="auto">${esc(out.question)}</span></p>` : ""}${list(out.sentences.map(esc), "ol")}`;
    if (step === "sources") {
      return out.sources.length ? list(out.sources.map((s, i) => `<b>${esc(/^source\d+$/.test(s.name) ? tr("html.map.source", { i: int(i + 1) }) : s.name)}</b> <span class="rp-small">${esc(t("size", { n: int(s.sentences), m: int(s.words) }))}</span>`), "ol") : `<p class="rp-small">${esc(tr("blame.no_sources"))}</p>`;
    }
    if (step === "given") return out.pieces.length ? list(out.pieces.map((p) => `<b>${esc(tr(`given.${p.status}`))}</b> ${esc(p.text)}`)) : `<p class="rp-small">${esc(tr(out.as_source ? "given.asSource" : "html.out.nothing"))}</p>`;
    if (step === "verdict") {
      return `<p class="out-verdict"><b class="v-${esc(out.verdict)}">${esc(tr(`verdict.${out.verdict}`))}</b> ${out.grade ? `<span class="grade g${esc(out.grade)}">${esc(out.grade)}</span>` : ""}</p>
        <div class="out-risk">${bar(out.risk, out.verdict === "hallucinated")}<span class="rp-small">${esc(t("line", { a: pct(out.line) }))}</span></div>`;
    }
    const extra = step === "score" ? `<p class="rp-small">${esc(t("lines", { s: pct(out.lines.sentence), a: pct(out.lines.answer) }))}${out.short == null ? "" : ` ${esc(t("short", { p: pct(out.short) }))}`}</p>`
      : step === "checks" ? `<h5>${esc(tr("panels.omissions"))}</h5>${out.missing.length ? list(out.missing.map(esc)) : none()}
        <h5>${esc(tr("panels.conflicts"))}</h5>${out.conflicts.length ? list(out.conflicts.map(([a, b]) => `${quote(a)} ≠ ${quote(b)}`)) : none()}
        <h5>${esc(t("citationsTitle"))}</h5><p class="rp-small">${esc(t("citations", { n: int(out.citations[0]), m: int(out.citations[1]) }))}</p>` : "";
    return step === "checks" ? extra + table(step, out, texts) : table(step, out, texts) + extra;
  }

  // Why a step has nothing to show: it was not needed for this answer, it has not started, it is at work.
  function whyNot(step, check, state) {
    if (state === "is-active") return t("working");
    if (state === "is-next") return t("wait");
    if (state === "is-done") return t("lost");
    const plan = planOf(check), own = ["multilingual", "persian"];
    const why = own.includes(step) ? "off.other" : plan.some((s) => own.includes(s)) ? "off.language" : step === "p4" ? "off.p4" : step === "detector" ? "off.detector" : null;
    return `${t("off")}${why ? ` ${t(why)}` : ""}`;
  }

  // ---- The window ----
  const dialog = document.getElementById("out-dialog");
  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  let open_ = null; // { at, view, box, check, from, said }

  const stepsOf = (check) => ["answer", "sources", ...planOf(check)];
  const heads = (from = t("from"), to = t("to"), gave = t("gave")) => ({ from, to, gave });
  function stepView(step, check) {
    const { of, took } = window.TGDiagram.states(check.stages, check);
    const start = step === "answer" || step === "sources";
    const found = check.outputs[step], out = found?.out, state = start ? "is-done" : of(step), time = start ? null : took(step);
    const file = window.TGDiagram.file(step), about = start ? null : ABOUT[step] ? tr(`html.ag.${ABOUT[step]}`) : t(`about.${step}`);
    const chip = (s) => [s === "report" ? null : s, nameOf(s)];
    const way = stepsOf(check), i = way.indexOf(step);
    return {
      title: nameOf(step), desc: about, heads: heads(),
      role: [file ? `truth_guardian/${file}` : "", state === "is-done" && time != null ? t("took", { t: window.TGDiagram.seconds(time) }) : ""].filter(Boolean).join(" · "),
      from: start ? t("you") : comes(step, check).map(chip), to: goes(step, check).map(chip),
      gave: out && state !== "is-off" ? gaveHTML(step, out, check) : `<p class="rp-small">${esc(whyNot(step, check, state))}</p>`,
      raw: out, back: i > 0 ? chip(way[i - 1]) : null, next: i >= 0 && way[i + 1] ? chip(way[i + 1]) : null,
      said: [state, !!out, check.done],
    };
  }
  function draw() {
    const v = open_.view(open_.at);
    const said = JSON.stringify([open_.at, window.TG?.lang, v.said]);
    if (open_.said === said) return; // the same as it stands: what a person reads or marks in it is left alone
    open_.said = said;
    const q = (s) => dialog.querySelector(s);
    const chips = (names) => (typeof names === "string" ? esc(names) : names.map(([at, name]) => (at === null ? `<span class="out-chip still">${esc(name)}</span>` : `<button type="button" class="out-chip" data-step="${esc(at)}">${esc(name)}</button>`)).join("") || "–");
    q(".code-dialog-title").textContent = v.title;
    q(".code-dialog-role").textContent = v.role || "";
    q(".code-dialog-desc").textContent = v.desc || "";
    q(".code-dialog-desc").hidden = !v.desc;
    q(".code-io-h.in").textContent = v.heads.from;
    q(".code-io-h.out").textContent = v.heads.to;
    q(".code-dialog-h").textContent = v.heads.gave;
    q("[data-from]").innerHTML = chips(v.from);
    q("[data-to]").innerHTML = chips(v.to);
    q(".out-gave").innerHTML = v.gave;
    q(".out-raw").hidden = !v.raw;
    q(".out-raw code").textContent = v.raw ? JSON.stringify(v.raw, null, 2).replace(/\[\s+([^[\]{}]*?)\s+\]/g, (_, x) => `[${x.replace(/\s*\n\s*/g, " ")}]`) : "";
    for (const act of ["back", "next"]) {
      const b = q(`[data-go="${act}"]`);
      b.disabled = !v[act];
      b.dataset.step = v[act]?.[0] ?? "";
      b.querySelector("span").textContent = v[act]?.[1] ?? t(act);
    }
  }
  function turn(at) {
    open_.at = at;
    draw();
    dialog.querySelector(".code-dialog-body").scrollTop = 0;
    const mark = dialog.querySelector(".out-source .out-mark"); // a long source opens at what was found in it
    if (mark) mark.closest(".out-source").scrollTop = mark.offsetTop - 60;
  }
  function show({ at, view, back, check = null }) {
    if (!dialog) return;
    const held = document.activeElement;
    open_ = { at, view, box: back, check, from: held === document.body ? null : held }; // the report was drawn again: its box is found anew
    dialog.querySelector(".out-raw").open = false;
    turn(at);
    if (!dialog.open) { dialog.showModal(); turn(at); } // only a window that stands has places to scroll to
  }
  function open(step, check) {
    show({ at: step, check, view: (s) => stepView(s, check), back: () => [...document.querySelectorAll(`.ck-flow [data-out="${open_?.at}"]`)].find((b) => b.offsetParent) });
    window.TGLog?.log("check", "step opened", step);
  }
  function refresh(check) {
    if (!open_?.check || !dialog.open) return;
    if (open_.check === check) draw(); else close(); // another check began
  }
  function close() {
    if (!dialog?.open || dialog.classList.contains("closing")) return;
    // back to the box it was opened from, also when the diagram was drawn again meanwhile (another language)
    const back = open_?.from?.isConnected ? open_.from : open_?.box?.();
    const done = () => { dialog.close(); dialog.classList.remove("closing"); open_ = null; back?.isConnected && back.focus({ preventScroll: true }); };
    if (reduced) return done();
    dialog.classList.add("closing");
    setTimeout(done, 320);
  }
  if (dialog) {
    dialog.querySelector(".dialog-x").addEventListener("click", close);
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog) return close();
      const step = e.target.closest("[data-step]")?.dataset.step;
      if (step) turn(step);
      return undefined;
    });
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
    if (window.TG?.onLang) window.TG.onLang(() => { if (open_) draw(); });
  }

  window.TGOutput = { open, show, refresh, close, goes, comes, gaveHTML, whyNot, marked };
})();
