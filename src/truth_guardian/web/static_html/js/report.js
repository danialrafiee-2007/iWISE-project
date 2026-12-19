// The Guardian's report on one answer, laid out as on the previous site's "Check an answer" page (its ReportView and
// report panels): the answer with every claim coloured by its status, the chosen claim in detail (its evidence, the
// suggested action and fix, its cautions), the verdict card (grade, verdict, risk on its gauge with the decision or
// guarantee lines, the triage lane), who is to blame, sources that disagree, what was left out, which claims add most to
// the risk, the reliability dimensions and the warnings. The words are the previous site's
// (panels.*, verdict.*, status.*, action.*, lane.*, blame.*, dimension.*, stage.* in js/i18n.js).
// TGReport.render(element, answer, { compact }) fills an element; compact keeps the chat's bubble short. The full view
// puts the verdict and the small cards in one row over the answer (D-437), adds the claim map (js/claimmap.js, C1) and a
// claim's recomputed calculations (calc.py, D-225). The exact-word detector's suspect words (D-228) are underlined in
// the answer, apart from the claims' colours, which they do not change.

(() => {
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const has = (key) => tr(key) !== key;
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const lang = () => (window.TG ? window.TG.lang : "en");
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang();
  const num = (x, d = 2) => (x == null ? "–" : new Intl.NumberFormat(loc(), { minimumFractionDigits: d, maximumFractionDigits: d }).format(x));
  const pct = (x) => (x == null ? "–" : new Intl.NumberFormat(loc(), { style: "percent", maximumFractionDigits: 1 }).format(x));
  const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");
  const label = (family, key) => (has(`${family}.${key}`) ? tr(`${family}.${key}`) : key.replace(/_/g, " "));

  // The engine writes some of the report in English sentences: a claim's explanation and cautions, the warnings, who is
  // to blame, the reliability card's notes, the triage lane's reason (explain.py, report.py, diagnosis.py, card.py,
  // pipeline.py). Each is written here in the report's language (D-249), its numbers and quotes kept; a sentence not
  // in this list stays in English, marked as such.
  const KINDS = { "evident conflict": "evident_conflict", "subtle conflict": "subtle_conflict", "evident baseless information": "evident_baseless", "subtle baseless information": "subtle_baseless" };
  const SAID = [
    [/^the sources support this claim$/, "supports"],
    [/^the sources do not support this claim$/, "notSupported"],
    [/^no source was given, so only the question was read beside this claim$/, "alone"],
    [/^no source passage is about this claim$/, "noPassage"],
    [/^the closest source passage says otherwise$/, "otherwise"],
    [/^a number or date does not appear in the sources$/, "numberDate"],
    [/^a number, date or name does not appear in the sources$/, "numberName"],
    [/^a number, date or name differs from what the sources say$/, "numberDiffers"],
    [/^the sources have this number, but not where they speak of this$/, "numberElsewhere"],
    [/^the sources say otherwise$/, "sayOtherwise"],
    [/^the sources leave this attribute unspecified$/, "unspecified"],
    [/^it states the opposite of a source sentence it otherwise repeats$/, "opposite"],
    [/^it swaps who did what: (?<d>.*)$/s, "swaps"],
    [/^it claims more than the sources: (?<d>.*)$/s, "more"],
    [/^it puts a value of the sources on the wrong subject: the source it restates has (?<v>.*) here$/s, "valueHas"],
    [/^it puts a value of the sources on the wrong subject$/, "value"],
    [/^the calculation does not hold: (?<d>.*)$/s, "calc"],
    [/^it changes a detail of the source: (?<d>.*)$/s, "changes"],
    [/^the sources disagree: (?<a>.+?) says "(?<x>.*)", (?<b>.+?) says "(?<y>.*)"; the answer follows (?<c>.+)$/s, "disagree"],
    [/^cites document (?<a>.+), but the passage that matches this claim is in document (?<b>.+)$/, "cites"],
    [/^a source sentence it nearly repeats says otherwise: "(?<x>.*)"$/s, "nearly"],
    [/^the sources share almost no words with the answer; they may not be about this question$/, "noWords"],
    [/^the answer leaves out a condition stated in the sources: "(?<x>.*)"$/s, "leavesOut"],
    [/^no single claim is flagged; the answer's risk comes mostly from "(?<x>.*)" \(\+(?<v>[\d.]+)\)$/s, "spread"],
    [/^The sources barely address the question, so the model filled the gap: fix retrieval first\.$/, "dx.retrieval"],
    [/^The sources address the question, but the answer departs from them: the generator is at fault\.$/, "dx.generation"],
    [/^The answer matches the sources, but the sources barely address the question: check they are the right documents\.$/, "dx.weak_sources"],
    [/^The sources contradict each other on a fact the answer uses: the answer did not invent it, but which source is right must be checked\.$/, "dx.conflicting_sources"],
    [/^The sources address the question and the answer stays with them\.$/, "dx.none"],
    [/^No question was given, so retrieval quality cannot be judged\.$/, "dx.unknown"],
    [/^No source was given, so the answer was read beside its question alone: this does not show whether it is true\.$/, "dx.no_sources"],
    [/^probability that the answer contains no hallucination$/, "d.grounding"],
    [/^(?<a>\d+) of (?<b>\d+) claims are supported by the sources$/, "d.supported"],
    [/^not judged$/, "d.notJudged"],
    [/^(?<n>\d+) key source sentences not covered$/, "d.missing"],
    [/^needs a question$/, "d.needsQuestion"],
    [/^needs a source$/, "d.needsSource"],
    [/^(?<n>\d+) claims state more certainty or generality than the sources$/, "d.certainty"],
    [/^(?<n>\d+) claims rest on facts the sources disagree about$/, "d.agreement"],
    [/^(?<a>\d+) of (?<b>\d+) citations point to a passage that does not support the claim$/, "d.citations"],
    [/^no citations$/, "d.noCitations"],
    [/^the live guardian would have stopped the agent at step (?<n>\d+)$/, "d.stop"],
    [/^the live guardian would not have stopped the agent$/, "d.noStop"],
    [/^risk below (?<a>[\d.]+): at most (?<p>[\d.]+%) of such answers are hallucinated \((?<c>[\d.]+%) confidence\)$/, "t.pass"],
    [/^risk above (?<a>[\d.]+): at most (?<p>[\d.]+%) of grounded answers are blocked$/, "t.block"],
    [/^risk between the pass and block lines: a person should check it$/, "t.review"],
    [/^risk above this domain's alarm line (?<a>[\d.]+): at most (?<p>[\d.]+%) of its grounded answers are blocked$/, "t.domainBlock"],
    [/^domain profile (?<name>.+): answers go to review unless blocked$/, "t.domainReview"],
    [/^(?<data>.+) \((?<h>\d+) hallucinated, (?<g>\d+) grounded answers\)$/, "calibOn"],
    // A sentence in which an online answer names itself (rag/selfname.py, D-251).
    [/^it names another model as itself: (?<x>.+); the answer was written by (?<w>.+)$/s, "selfWrong"],
    [/^it names the model that wrote it: (?<w>.+)$/s, "selfRight"],
    // The detail after "it swaps who did what:", "it claims more than the sources:", "the calculation does not hold:",
    // "it changes a detail of the source:" (shifts.py, flips.py, calc.py, mismatch.py).
    [/^the source has (?<a>.+) acting on (?<b>.+), the answer the reverse$/s, "x.swap"],
    [/^the source says "(?<w>.*)", the answer "(?<x>.*)"$/s, "x.quantifier"],
    [/^the source hedges with "(?<h>.*)", the answer states it as fact$/s, "x.hedge"],
    [/^with "(?<r>.*)" for "(?<w>.*)" the sources support it$/s, "x.flip"],
    [/^(?<a>.+) to (?<b>.+) is a rise of (?<p>[\d.]+%)$/, "x.rise"],
    [/^(?<a>.+) to (?<b>.+) is a fall of (?<p>[\d.]+%)$/, "x.fall"],
    [/^"(?<x>.*)" where the source sentence it restates has "(?<w>.*)"$/s, "x.changed"],
    [/^"(?<x>.*)" and "(?<y>.*)" are exchanged: the source sentence it restates has them the other way round$/s, "x.exchanged"],
  ];
  // A number in a sentence, in the report's digits: 3, 0.43, 10% (a year keeps its four digits together). What the
  // sentence quotes (x, y, w, r) stays as written.
  const QUOTED = new Set(["x", "y", "w", "r"]);
  const figure = (v) => (/^\d+$/.test(v) ? new Intl.NumberFormat(loc(), { useGrouping: false }).format(Number(v))
    : /^\d*\.\d+$/.test(v) ? num(Number(v), v.split(".")[1].length)
    : /^\d+(\.\d+)?%$/.test(v) ? pct(parseFloat(v) / 100) : v);
  // { text, own }: own is false when the sentence is left in English.
  function said(sentence) {
    const text = String(sentence ?? "");
    if (lang() === "en") return { text, own: true };
    const kind = text.match(/^(.*) \((evident conflict|subtle conflict|evident baseless information|subtle baseless information)\)$/s);
    if (kind) {
      const base = said(kind[1]);
      return base.own ? { text: tr("html.sv.withKind", { x: base.text, k: tr(`html.sv.kind.${KINDS[kind[2]]}`) }), own: true } : { text, own: false };
    }
    for (const [pattern, key] of SAID) {
      const m = text.match(pattern);
      if (!m) continue;
      const vars = Object.fromEntries(Object.entries(m.groups || {}).map(([k, v]) => [k, k === "d" ? said(v).text : QUOTED.has(k) ? v : figure(v)]));
      return { text: tr(`html.sv.${key}`, vars), own: true };
    }
    return { text, own: false };
  }
  // The sentence as HTML, first letter raised, ending with the language's full stop when stop is set.
  // A reliability dimension's name: the engine names four with a space ("claims supported"), which the old site's
  // words lacked (D-249).
  const dimension = (name) => {
    const key = `html.sv.dim.${String(name).replace(/ /g, "_")}`;
    return has(key) ? tr(key) : label("dimension", name);
  };
  const sentenceHTML = (sentence, { upper = false, stop = false } = {}) => {
    const s = said(sentence);
    const text = `${upper ? cap(s.text) : s.text}${stop ? (lang() === "zh" ? "。" : ".") : ""}`;
    return s.own ? esc(text) : `<span lang="en" dir="ltr">${esc(text)}</span>`;
  };

  // The text from..to with the suspect words in it underlined (D-228: the exact-word detector's words on their own).
  function withSuspects(text, from, to, words) {
    let html = "";
    let at = from;
    for (const w of words) {
      const a = Math.max(w.start, at);
      const b = Math.min(w.end, to);
      if (b <= a) continue;
      html += `${esc(text.slice(at, a))}<span class="suspect" title="${esc(tr("html.r.suspectTip", { p: pct(w.probability) }))}">${esc(text.slice(a, b))}</span>`;
      at = b;
    }
    return html + esc(text.slice(at, to));
  }

  // The answer with each claim as a coloured, clickable stretch, and its suspect words underlined.
  function answerHTML(text, claims, selected, suspects = []) {
    const spans = claims.map((c, i) => ({ ...c, i })).filter((c) => c.end > c.start).sort((a, b) => a.start - b.start);
    const words = [...suspects].sort((a, b) => a.start - b.start);
    let html = "";
    let at = 0;
    for (const c of spans) {
      if (c.start < at) continue;
      html += withSuspects(text, at, c.start, words);
      html += `<button type="button" class="claim-mark ${c.status}${c.i === selected ? " on" : ""}" data-claim="${c.i}">${withSuspects(text, c.start, c.end, words)}</button>`;
      at = c.end;
    }
    return html + withSuspects(text, at, text.length, words);
  }

  function legend(suspects = []) {
    const key = suspects.length ? `<span class="legend-item suspect-key"><span class="suspect">abc</span>${esc(tr("html.r.suspect"))}</span>` : "";
    return `<div class="legend-row">${["supported", "contradicted", "unsupported", "insufficient_evidence", "contested"].map((s) => `<span class="legend-item ${s}"><span class="legend-dot"></span>${esc(label("status", s))}</span>`).join("")}${key}</div>`;
  }

  // Under the answer: how many suspect words there are and that they do not change the verdict.
  const suspectNote = (suspects = []) => (suspects.length ? `<p class="rp-small suspect-note">${esc(tr("html.r.suspectNote", { n: new Intl.NumberFormat(loc()).format(suspects.length) }))}</p>` : "");

  const sourceName = (doc, r) => (window.TGClaimMap ? window.TGClaimMap.sourceName(doc, r) : doc);
  // " · Source 2" after a word of the report; nothing when the source is not known.
  // With the page of a PDF the sentence stands on (D-396): "Source 1 · page 7".
  const placeName = (doc, pages, r) => [sourceName(doc, r), window.TGClaimMap?.pagesName(pages)].filter(Boolean).join(" · ");
  const fromSource = (evidence, r) => (evidence?.document_id ? ` · ${esc(placeName(evidence.document_id, evidence.pages, r))}` : "");

  // A language by its name in the page's language; a document by its name in the report and its file's.
  function languageName(code) {
    if (!code) return tr("left.unknown");
    try { return new Intl.DisplayNames([lang()], { type: "language" }).of(code); } catch { return code; }
  }
  const documentName = (d, r) => `\u2068${sourceName(d.document_id, r)}${d.origin ? ` · ${d.origin}` : ""}\u2069`;

  // The documents left out of the check, since it does not read their language beside the answer's (D-388).
  const leftOutHTML = (r) => (r.left_out || []).map((d) => `<p class="rp-warn">${esc(tr("left.out", { d: documentName(d, r), l: languageName(d.language) }))}</p>`).join("");

  // The light check (a language no full check reads): each sentence close to the sources or doubtful, and why.
  const REASON = { "a number is not in the documents": "html.full.r.number", "a day or month is not in the documents": "html.full.r.day", "no passage is close to this sentence": "html.full.r.far", "it names another model as itself": "html.full.r.self" };
  const CHECKED = ["en", "ar", "zh", "fr", "ru", "es"];
  function lightTitle(text) {
    const said = window.TG?.language?.(text);
    return said === "fa" ? "html.full.lightFa" : CHECKED.includes(said) ? "html.full.lightOther" : "html.full.light";
  }
  const lightList = (claims) => `<ul class="light-list">${claims.map((l) => `<li class="${l.status}"><span class="stance ${l.status === "close" ? "supports" : "contradicts"}">${esc(tr(l.status === "close" ? "html.full.close" : "html.full.doubtful"))}</span><span dir="auto">${esc(l.text)}</span>${l.reasons.length ? `<span class="rp-small">${l.reasons.map((r) => esc(REASON[r] ? tr(REASON[r]) : r)).join(" · ")}</span>` : ""}</li>`).join("")}</ul>`;
  // The whole report of an answer no check reads beside its sources (D-388): no verdict, each sentence beside them, and
  // the language told of the answer and of each document. Without a source there is nothing to doubt a sentence by (D-403).
  function lightReportHTML(text, light) {
    if (!light.left_out?.length) return `<div class="rp-card"><h4>${esc(tr("blame.no_sources"))}</h4><p>${esc(tr("html.full.lightAlone", { l: languageName(light.language) }))}</p></div>`;
    const told = (light.left_out || []).map((d) => `<li>${esc(documentName(d, light))} <span class="rp-small">${esc(languageName(d.language))}</span></li>`).join("");
    return `<div class="rp-card"><h4>${esc(tr(lightTitle(text)))}</h4>${lightList(light.claims || [])}
        <p class="rp-small">${esc(tr("left.answer", { l: languageName(light.language) }))}</p>
        ${told ? `<ul class="agent-cites">${told}</ul>` : ""}</div>${givenHTML(light)}`;
  }

  // What else the models read for the claim (D-387): open for a flagged claim, since the first sentence alone is often
  // not the one that decides it. With evidence given, whether it holds the sentence shown.
  function readHTML(c, r) {
    const more = c.more_evidence || [];
    const given = c.evidence?.given;
    return `${given == null ? "" : `<span class="rp-small rp-in-given">${esc(tr(given ? "panels.inGiven" : "panels.notInGiven"))}</span>`}
            ${more.length ? `<details class="rp-more"${c.status === "supported" ? "" : " open"}><summary>${esc(tr("panels.alsoRead"))}</summary>
              ${more.map((e) => `<p class="rp-small"><span dir="auto">${esc(e.text)}</span>${fromSource(e, r)}</p>`).join("")}</details>` : ""}`;
  }

  // With its question alone (D-403), nothing on a claim's card may speak of sources: the value to put in is the question's.
  const alone = (r) => r?.diagnosis?.blame === "no_sources";

  // D-470: why a verdict is not grounded, by each way report.py's verdict() reaches it: claims a source says otherwise
  // of; claims holding a number or a name that is in no source (D-387); claims only not confirmed by the sources (more of
  // them beside claims shown wrong); the sources disagreeing with each other; and, with no claim flagged, the risk close
  // to the decision line (uncertain) or the models' risk over the whole answer. Words only: the verdict and its risk
  // are the engine's, unchanged. Nothing is said without sources (panels.alone says it).
  function basis(r) {
    if (!r || r.verdict === "grounded" || alone(r)) return [];
    const claims = r.claims || [];
    const m = claims.length;
    const count = (test) => claims.filter(test).length;
    const value = (c) => c.type === "numeric_entity_mismatch" && c.status !== "contradicted";
    const wrong = count((c) => c.status === "contradicted");
    const values = count(value);
    const unconfirmed = count((c) => (c.status === "unsupported" || c.status === "insufficient_evidence") && !value(c));
    const contested = count((c) => c.status === "contested");
    const out = [];
    if (wrong) out.push({ kind: "wrong", n: wrong, m });
    if (values) out.push({ kind: "value", n: values, m });
    if (unconfirmed) out.push({ kind: wrong || values ? "more" : "unconfirmed", n: unconfirmed, m });
    if (contested) out.push({ kind: "contested", n: contested, m });
    if (!out.length) {
      out.push({ kind: r.verdict === "uncertain" ? "close" : "whole" });
      const top = riskiest(claims);
      if (top) out.push({ kind: "top", s: top.text.length > 160 ? `${top.text.slice(0, 157)}…` : top.text });
    }
    return out;
  }

  // D-470: what a Fix-it change is, by what the check said of the sentence it changed (the claim it lies in, in the
  // round before): a part a source says otherwise of ("wrong"), one the sources do not confirm ("left"), one taken out
  // only for the risk it added ("risk"), or words put in ("fixed"), with the source sentence they come from and whether
  // they stand word for word in what the check read there or in the texts given (the question, the sources).
  // D-471: with no claim flagged, the sentence that raises the risk most (its contribution, else its own risk), so a judge
  // sees where to look.
  function riskiest(claims) {
    const shown = claims.filter((c) => c.text);
    const by = (c) => (c.contribution != null ? [1, c.contribution] : [0, c.risk ?? 0]);
    return shown.reduce((best, c) => { const [x, y] = [by(c), best ? by(best) : null]; return !best || x[0] > y[0] || (x[0] === y[0] && x[1] > y[1]) ? c : best; }, null);
  }
  // D-471: an agent's final answer is checked against its tools' outputs; telling it to fix its retrieval misleads.
  const RETRIEVAL = /^The sources barely address the question, so the model filled the gap: fix retrieval first\.$/;
  const shownWarnings = (r, agent = false) => (r.warnings || []).filter((w) => !(agent && RETRIEVAL.test(w)));
  const flat = (s) => String(s ?? "").toLowerCase().replace(/\s+/g, " ").trim();
  function healWhy(change, claims, texts = []) {
    const claim = (claims || []).find((c) => c.start <= change.start && change.end <= c.end) || null;
    const source = claim?.evidence?.text || null;
    if (change.new) {
      const words = flat(change.new);
      const pool = [source, ...(claim?.more_evidence || []).map((e) => e?.text), ...texts].filter(Boolean).map(flat);
      return { kind: "fixed", source, verbatim: !words || pool.some((t) => t.includes(words)) };
    }
    if (claim?.status === "contradicted") return { kind: "wrong", source, verbatim: true };
    if (/^removed: it raised/.test(change.reason || "")) return { kind: "risk", source: null, verbatim: true };
    return { kind: "left", source: null, verbatim: true };
  }
  const actionText = (c, r) => (alone(r) && ["replace", "verify"].includes(c.action) ? tr(`html.sv.alone.${c.action}`) : label("action", c.action));

  function claimHTML(c, r) {
    if (!c) return "";
    const fixes = (c.fixes || []).filter((f) => f.replacement);
    return `
      <div class="rp-claim ${c.status}">
        <div class="rp-claim-head"><span class="pill ${c.status}">${esc(label("status", c.status))}</span>
          <span class="mono">${esc(tr("panels.claimRisk", { r: num(c.risk) }))}${c.contribution != null ? esc(tr("panels.adds", { v: `${c.contribution >= 0 ? "+" : ""}${num(c.contribution)}` })) : ""}</span></div>
        <p class="rp-text">${sentenceHTML(c.explanation, { upper: true, stop: true })}</p>
        <div class="rp-two">
          <div class="rp-well"><span class="rp-small">${esc(tr("panels.evidence"))}${fromSource(c.evidence, r)}</span>
            <span dir="auto">${c.evidence ? esc(c.evidence.text) : esc(tr(alone(r) ? "blame.no_sources" : "panels.noEvidence"))}</span>
            ${readHTML(c, r)}</div>
          <div class="rp-well"><span class="rp-small">${esc(tr("panels.suggested"))}</span><span>${esc(actionText(c, r))}</span>
            ${fixes.map((f) => `<span class="fix" dir="ltr">${esc(f.original)} → ${esc(f.replacement)}</span>`).join("")}</div>
        </div>
        ${(c.calculations || []).map((f) => `<p class="rp-small rp-calc" dir="ltr">∑ ${esc(tr("html.r.calc", { f }))}</p>`).join("")}
        ${(c.cautions || []).map((x) => `<p class="rp-warn">${sentenceHTML(x, { upper: true, stop: true })}</p>`).join("")}
      </div>`;
  }

  // The evidence given with the answer, beside the sources (D-387): each sentence with what was found of it, and the source
  // sentence where it says more than the quote or says it otherwise, with the other source's when the two disagree (D-403).
  // It never counts as a source beside others, and the card says so.
  const plainly = (text) => String(text).toLowerCase().replace(/[\s.,;:!?…'"“”‘’«»()[\]。，、；：！？؟،؛]+/g, "");
  const GIVEN_TONE = { quoted: "supported", supported: "supported", cut: "insufficient_evidence", contested: "contested", changed: "contradicted", absent: "unsupported", unread: "insufficient_evidence" };
  function givenHTML(r) {
    const g = r.given;
    if (!g) return "";
    const rows = (g.pieces || []).map((p) => `
            <li><span class="rp-claim-head"><span class="pill ${GIVEN_TONE[p.status]}">${esc(tr(`given.${p.status}`))}</span>${p.source ? `<span class="rp-small">${esc(placeName(p.source.document_id, p.source.pages, r))}</span>` : ""}</span>
              <p class="rp-text" dir="auto">${esc(p.text)}</p>
              ${p.source && (p.status !== "quoted" || plainly(p.source.text) !== plainly(p.text)) ? `<p class="rp-small">${esc(tr("given.says"))} <span dir="auto">${esc(p.source.text)}</span></p>` : ""}
              ${p.other ? `<p class="rp-small">${esc(tr("given.other"))} <span dir="auto">${esc(p.other.text)}</span>${fromSource(p.other, r)}</p>` : ""}</li>`).join("");
    return `<div class="rp-card rp-given"><h4>${esc(tr("given.title"))}</h4>
        <p class="${g.as_source ? "rp-warn" : "rp-small"}">${esc(tr(g.as_source ? "given.asSource" : "given.note"))}</p>
        ${rows ? `<ul>${rows}</ul>` : ""}
        ${g.left ? `<p class="rp-small">${esc(tr("given.left", { n: new Intl.NumberFormat(loc()).format(g.pieces.length) }))}</p>` : ""}</div>`;
  }

  // The box for that evidence, the same in Check an answer and Check an agent, and its text as the passages the server
  // takes: a line each, the lines past the tenth together.
  const PASSAGES = 10;
  const evidenceField = (id, value) => `
        <label class="field">${esc(tr("form.evidence"))} <span class="rp-small">${esc(tr("form.evidenceHelp"))}</span>
          <textarea id="${id}" class="ck-evidence" dir="auto" rows="3" maxlength="5000" placeholder="${esc(tr("form.evidencePlaceholder"))}">${esc(value)}</textarea>
        </label>`;
  function passages(text) {
    const lines = String(text || "").split(/\n+/).map((x) => x.trim()).filter(Boolean);
    return lines.length > PASSAGES ? [...lines.slice(0, PASSAGES - 1), lines.slice(PASSAGES - 1).join("\n")] : lines;
  }

  // A PDF whose pages are pictures (D-391): what the two forms say when its words were read by the offline text reader,
  // and, under a report, which of its sources were read so. A file is known by its name while the page is open.
  const scanned = new Set();
  const pageList = (pages) => {
    const runs = [];
    for (const p of pages) {
      const last = runs[runs.length - 1];
      if (last && p === last[last.length - 1] + 1) last[1] = p; else runs.push([p]);
    }
    const n = (x) => new Intl.NumberFormat(loc()).format(x);
    return new Intl.ListFormat(loc(), { type: "unit" }).format(runs.map((r) => r.map(n).join("–")));
  };
  function scanNote(name, scans) {
    scanned.delete(name);
    if (!scans) return "";
    const words = [];
    if (scans.read.length) { scanned.add(name); words.push(tr("form.scan.read", { name, pages: pageList(scans.read) })); }
    if (scans.unsure.length) words.push(tr("form.scan.unsure", { pages: pageList(scans.unsure) }));
    if (scans.unread.length) words.push(tr("form.scan.unread", { name, pages: pageList(scans.unread) }) + (scans.why ? ` (${scans.why})` : ""));
    return words.join(" ");
  }
  function scansHTML(names) {
    const list = [...new Set((names || []).filter(Boolean).map((n) => n.split(" · ")[0]))].filter((n) => scanned.has(n));
    return list.length ? `<p class="rp-warn">${esc(tr("form.scan.sources", { list: new Intl.ListFormat(loc(), { type: "unit" }).format(list) }))}</p>` : "";
  }

  // What became of each file or document given with the answer (D-388, the owner's word; on both check pages, D-392): read,
  // with how many of the answer's sentences rest on it, or left out for its language. A sentence that only
  // shares a word with the file does not rest on it (D-393). files: { name, at (its place among
  // the sources) }; the parts of one long file are told together.
  function filesHTML(r, files) {
    if (!r?.claims || !files?.length) return "";
    const told = new Map();
    for (const { name, at } of files) {
      const id = `source${at}`;
      const file = told.get(name) || { name, at, rests: 0, left: null };
      file.rests += r.claims.filter((c) => c.status === "supported" && c.evidence?.document_id === id && c.evidence.rests !== false).length;
      file.left = (r.left_out || []).find((d) => d.document_id === id) || file.left;
      told.set(name, file);
    }
    const n = (x) => new Intl.NumberFormat(loc()).format(x);
    return `<h5 class="agent-cites-h">${esc(tr("agent.given.title"))}</h5><ol class="agent-cites">${[...told.values()].map((f) => `<li><span class="mono">[${n(f.at)}]</span> <b dir="auto">${esc(f.name)}</b> <span>${esc(
      f.left ? tr("agent.given.left", { l: languageName(f.left.language) }) : tr(f.rests ? "agent.given.rests" : "agent.given.none", { n: n(f.rests) }))}</span></li>`).join("")}</ol>`;
  }

  // The team's model whose risk this is, by its TG name (D-278): TG6 for an answer of a few words, TG2 for a Persian
  // answer, TG_FUSION_MULTI for the other languages, else TG_FUSION, the heart of the verdict; with TG_PROFILES when a
  // domain profile set it.
  function riskModel(r) {
    const check = r.language && r.language.check;
    const model = r.short_answer ? "TG6" : check === "persian" ? "TG2" : check === "multilingual" ? "TG_FUSION_MULTI" : "TG_FUSION";
    return r.domain ? `${model} · TG_PROFILES` : model;
  }

  function verdictHTML(r) {
    const risk = r.domain?.calibrated_risk ?? r.risk;
    const marks = r.guarantee ? [["catch", r.guarantee.catch_threshold], ["alarm", r.guarantee.alarm_threshold]] : [["decision", r.domain?.decision ?? r.response_threshold]];
    const grade = r.card?.grade;
    const g = r.guarantee;
    return `
      <div class="rp-card rp-verdict ${r.verdict}">
        <div class="rp-verdict-head">
          ${grade ? `<span class="grade g${grade}" aria-label="${esc(tr("panels.grade", { g: grade }))}">${grade}</span>` : ""}
          <div><span class="rp-verdict-word">${esc(label("verdict", r.verdict))}</span>
            <span class="rp-small">${esc(tr("panels.riskModel", { r: num(risk) }))}</span>
            <span class="tg-badge" dir="ltr">${esc(riskModel(r))}</span></div>
        </div>
        <div class="gauge" role="meter" aria-valuemin="0" aria-valuemax="1" aria-valuenow="${risk}">
          <span class="gauge-fill" style="width:${(risk * 100).toFixed(1)}%"></span>
          ${marks.map(([n, x]) => `<span class="gauge-mark" style="inset-inline-start:${Math.min(99.5, x * 100).toFixed(1)}%" title="${esc(label("panels.mark", n))} ${num(x)}"></span>`).join("")}
        </div>
        <div class="gauge-scale mono"><span>0</span>${marks.map(([n, x]) => `<span>${esc(label("panels.mark", n))} ${num(x)}</span>`).join("")}<span>1</span></div>
        ${g ? `<p class="rp-small">${esc(g.flagged_with_alarm_guarantee ? tr("panels.alarm", { a: pct(g.alpha) }) : g.flagged_with_catch_guarantee ? tr("panels.catchAbove", { a: pct(g.alpha) }) : tr("panels.catchBelow", { a: pct(g.alpha) }))} ${esc(tr("panels.conformal", { on: said(g.calibrated_on).text }))}</p>` : ""}
        ${r.triage ? `<div class="rp-lane"><span class="pill lane-${r.triage.lane}">${esc(label("lane", r.triage.lane))}</span><span class="rp-small">${sentenceHTML(r.triage.reason)}</span></div>` : ""}
        ${alone(r) && !grade ? `<p class="rp-small">${esc(tr("panels.alone"))}</p>` : ""}
        ${basis(r).map((b) => `<p class="rp-small rp-basis ${b.kind}">${esc(tr(`panels.basis.${b.kind}`, { n: num(b.n ?? 0, 0), m: num(b.m ?? 0, 0), s: b.s ?? "" }))}</p>`).join("")}
      </div>`;
  }

  function sideHTML(r) {
    const parts = [];
    if (r.diagnosis) {
      parts.push(`<div class="rp-card"><h4>${esc(tr("panels.blame"))}</h4><strong>${esc(label("blame", r.diagnosis.blame))}</strong><p class="rp-small">${sentenceHTML(r.diagnosis.message)}</p>${r.diagnosis.relevance != null ? `<span class="mono rp-small">${esc(tr("panels.relevance", { r: num(r.diagnosis.relevance), t: num(0.43) }))}</span>` : ""}</div>`);
    }
    if (r.conflicts?.length) {
      parts.push(`<div class="rp-card"><h4>${esc(tr("panels.conflicts"))}</h4>${r.conflicts.map((c) => `<p class="rp-small"><b>${esc(c.first_value)}</b>${esc(tr("panels.conflictIn", { doc: placeName(c.first_document, c.first_pages, r), text: c.first }))}<br><b>${esc(c.second_value)}</b>${esc(tr("panels.conflictIn", { doc: placeName(c.second_document, c.second_pages, r), text: c.second }))}</p>`).join("")}</div>`);
    }
    const c = r.completeness || {}, unanswered = r.short_answer?.unanswered || [];  // the parts of the question TG6 found no answer to
    if (unanswered.length || c.missing?.length || c.omitted_caveats?.length) {
      parts.push(`<div class="rp-card"><h4>${esc(tr("panels.omissions"))}</h4>${unanswered.map((x) => `<p class="rp-warn">${esc(tr("panels.unanswered", { x }))}</p>`).join("")}${(c.omitted_caveats || []).map((x) => `<p class="rp-warn">${esc(tr("panels.dropped", { x }))}</p>`).join("")}${(c.missing || []).map((x) => `<p class="rp-small">${esc(tr("panels.quote", { x }))}</p>`).join("")}</div>`);
    }
    const shares = r.claims.map((cl) => ({ text: cl.text, v: cl.contribution })).filter((s) => s.v != null && s.v > 0.005).sort((a, b) => b.v - a.v).slice(0, 5);
    if (shares.length) {
      parts.push(`<div class="rp-card"><h4>${esc(tr("panels.shares"))}</h4>${shares.map((s) => `<div class="share"><div class="share-row"><span dir="auto">${esc(s.text)}</span><span class="mono">+${num(s.v)}</span></div><div class="bar"><span style="width:${((s.v / shares[0].v) * 100).toFixed(0)}%"></span></div></div>`).join("")}<span class="rp-small">${esc(tr("panels.sharesNote"))}</span></div>`);
    }
    return parts.join("");
  }

  // Which of the engine's stages read the answer: the text engine's checks, the multilingual check, or the Persian
  // check (D-230), which reads with its own detector and gives the verdict alone.
  // Under the claim, the cited answer and the checks, in the report's main column (D-434, the owner's word).
  function reliabilityHTML(r) {
    if (!r.card?.dimensions?.length) return "";
    return `<div class="rp-card"><h4>${esc(tr("panels.reliability"))}</h4>${r.card.dimensions.map((d) => {
        const tone = d.score == null ? "none" : d.score < 0.4 ? "bad" : d.score < 0.8 ? "warn" : "ok";
        return `<div class="share"><div class="share-row"><span>${esc(dimension(d.name))}</span><span class="mono">${num(d.score)}</span></div><div class="bar ${tone}"><span style="width:${((d.score ?? 0) * 100).toFixed(0)}%"></span></div><span class="rp-small">${d.note ? sentenceHTML(d.note) : ""}</span></div>`;
      }).join("")}</div>`;
  }

  // steps: the steps this check really took; a report opened from elsewhere does not tell them, so TG4 and TG1, which some
  // answers do not need, are left out there.
  function stagesHTML(r, { steps } = {}) {
    const own = r.language?.check === "persian" ? "persian" : r.language?.check === "multilingual" ? "multilingual" : null;
    const { way, others } = window.TGDiagram;
    const given = r.given?.pieces?.length ? ["given"] : [];
    const used = new Set(steps || [...(own ? others[own] : way.filter((s) => s !== "p4" && s !== "detector")), ...given]);
    const all = [...way, ...Object.keys(others), ...(used.has("given") ? ["given"] : [])].filter((s) => steps || own || used.has(s) || others[s]);
    return `<div class="stage-row">${all.map((s) => `<span class="stage-chip${used.has(s) ? " on" : ""}">${esc(label("stage", s))}</span>`).join("")}</div>`;
  }

  // lang: the report's language when it is not the page's (the question's, D-249); every redraw (a claim chosen, the
  // width changed) keeps it.
  // withMap: the compact view with the claim map and the report's warnings too, as Check an agent shows it (D-387).
  function render(el, a, { compact = false, withMap = false, lang: code = null, agent = false } = {}) {
    if (code && window.TG?.within) return window.TG.within(code, () => renderIn(el, a, compact, code, withMap, agent));
    return renderIn(el, a, compact, null, withMap, agent);
  }

  function renderIn(el, a, compact, code, withMap = false, agent = false) {
    const r = a.report;
    if (!r && a.light) {
      el.innerHTML = lightReportHTML(a.text, a.light);
      return;
    }
    if (!r) {
      el.innerHTML = `<p class="rp-text">${esc(a.text || "")}</p>${(a.notes || []).map((n) => `<p class="rp-small">${esc(n)}</p>`).join("")}`;
      return;
    }
    const first = r.claims.findIndex((c) => c.status !== "supported");
    let selected = first >= 0 ? first : 0;
    let mapWidth = 0; // the claim map is drawn at the width it gets, measured
    const map = () => (window.TGClaimMap ? window.TGClaimMap.html(r, selected, mapWidth) : "");
    const draw = () => (code && window.TG?.within ? window.TG.within(code, drawIn) : drawIn());
    const drawIn = () => {
      el.innerHTML = compact
        ? `${verdictHTML(r)}
           <div class="rp-card"><h4>${esc(tr("analyze.answerTitle"))}</h4>${legend(r.suspect_words)}<p class="rp-answer" dir="auto">${answerHTML(a.text, r.claims, selected, r.suspect_words)}</p>${suspectNote(r.suspect_words)}</div>
           ${withMap ? map() : ""}
           ${claimHTML(r.claims[selected], r)}
           ${leftOutHTML(r)}${scansHTML(a.names)}
           ${withMap ? shownWarnings(r, agent).map((w) => `<p class="rp-warn">${sentenceHTML(w)}</p>`).join("") : ""}
           ${givenHTML(r)}`
        : `<div class="rp-full">
             <div class="rp-row">${verdictHTML(r)}${sideHTML(r)}</div>
             <div class="rp-main">
               <div class="rp-card"><h4>${esc(tr("analyze.answerTitle"))}</h4>${legend(r.suspect_words)}<p class="rp-answer" dir="auto">${answerHTML(a.text, r.claims, selected, r.suspect_words)}</p>${suspectNote(r.suspect_words)}</div>
               ${map()}
               ${claimHTML(r.claims[selected], r)}
               ${givenHTML(r)}
               ${a.files?.length ? `<div class="rp-card">${filesHTML(r, a.files)}</div>` : ""}
               ${leftOutHTML(r)}${scansHTML(a.names)}
               ${(r.warnings || []).map((w) => `<p class="rp-warn">${sentenceHTML(w)}</p>`).join("")}
               ${r.cited_answer ? `<div class="rp-card"><p class="rp-text" dir="auto">${esc(r.cited_answer)}</p></div>` : ""}
               <div class="rp-card"><h4>${esc(tr("html.r.stages"))}</h4>${stagesHTML(r, a)}</div>
               ${reliabilityHTML(r)}
             </div>
           </div>`;
      el.querySelectorAll(".rp-answer [data-claim]").forEach((b) => b.addEventListener("click", () => {
        selected = Number(b.dataset.claim);
        draw();
      }));
      if (window.TGClaimMap) window.TGClaimMap.wire(el, (i) => {
        selected = i;
        draw();
      }, { report: r, texts: a.texts, files: a.files || [] });
    };
    const fit = () => {
      const w = window.TGClaimMap.width(el);
      if (w && Math.abs(w - mapWidth) > 16) {
        mapWidth = w;
        draw();
      }
    };
    draw();
    // Drawn again when the report's width changes: a window opened, a page resized.
    if ((!compact || withMap) && window.TGClaimMap && window.ResizeObserver) {
      el._tgMapWatch?.disconnect();
      let last = 0;
      el._tgMapWatch = new ResizeObserver(() => {
        if (!el.clientWidth || Math.abs(el.clientWidth - last) < 8) return;
        last = el.clientWidth;
        fit();
      });
      el._tgMapWatch.observe(el);
    }
  }

  window.TGReport = { render, claimHTML, evidenceField, passages, scanNote, filesHTML, languageName, lightTitle, lightList, basis, healWhy, shownWarnings };
})();
