// The claim map (C1): every claim of an answer, the evidence it rests on and the source that evidence comes from, drawn as a
// code map is (js/diagram.js, D-433): three framed groups of boxes joined by lines with round corners, each in the colour of
// the claim's verdict. Every box is a button (D-435): clicking it (or Enter on it) opens the window of js/output.js on it: a
// claim with its verdict, evidence and fix, a piece of evidence at its place in its source, or the whole source with what the
// answer rests on marked; the claim is chosen in the report too. Under the pointer a box's lines and what they lead to stand
// out. A claim whose calculation was recomputed and
// holds carries a "∑" mark, one with a suggested fix a "→" mark. Pages read right to left (Persian, Arabic) mirror the
// groups. The map can be enlarged, dragged, fitted to its window and shown on the whole screen. Nothing is fetched.
// TGClaimMap.html(report, selected, width) returns the card, drawn at that width in pixels so its words keep their size
// (a narrow card scrolls sideways); TGClaimMap.width(element) is the width the card has in the page;
// TGClaimMap.wire(element, onSelect, { report, texts, files }) makes its boxes, its buttons and its dragging work; texts: what each
// source says, by its name in the report (a page without them shows the sentences found alone); files: [{ name, at }].

(() => {
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[window.TG?.lang] || window.TG?.lang || "en";
  const num = (x) => new Intl.NumberFormat(loc()).format(x);
  const percent = (x) => new Intl.NumberFormat(loc(), { style: "percent", maximumFractionDigits: 0 }).format(x);
  const rtl = () => ["fa", "ar"].includes(window.TG ? window.TG.lang : "en");
  const COLOURS = { supported: "#2f9a72", contradicted: "#d23c3c", unsupported: "#c98a12", insufficient_evidence: "#8f8a6a", contested: "#7a5fc0" };
  const DASH = { unsupported: "6 4", insufficient_evidence: "2 4", contested: "8 3 2 3" };
  const TONE = { supported: "tone-good", contradicted: "tone-bad", unsupported: "tone-warn", insufficient_evidence: "tone-dim", contested: "tone-odd" };
  // Drawn at the width it is shown at, so its words keep their size: between MIN_W (narrower cards scroll sideways) and
  // MAX_W; three groups with GAP between them for the lines. A box is BOX high, in rows ROW apart, in a group with PAD round
  // its boxes and HEAD for its name.
  const MIN_W = 720;
  const MAX_W = 1560;
  const GAP = 84;
  const ROW = 62;
  const BOX = 50;
  const PAD = 12;
  const HEAD = 32;

  // The three columns from the report: claims in answer order, each distinct evidence text once, each source once.
  function layout(report) {
    const claims = report.claims.map((c, i) => ({ ...c, i }));
    const evidence = [];
    const sources = [];
    const evIndex = new Map();
    const srcIndex = new Map();
    const links = [];
    for (const c of claims) {
      const text = c.evidence?.text;
      if (!text) continue;
      if (!evIndex.has(text)) {
        const doc = c.evidence.document_id || "";
        if (!srcIndex.has(doc)) {
          srcIndex.set(doc, sources.length);
          sources.push({ doc });
        }
        evIndex.set(text, evidence.length);
        evidence.push({ text, pages: c.evidence.pages, source: srcIndex.get(doc), claims: [] });
      }
      const e = evIndex.get(text);
      evidence[e].claims.push(c.i);
      links.push({ claim: c.i, evidence: e, status: c.status });
    }
    return { claims, evidence, sources, links };
  }

  // A source by name (D-387): a document, a step's tool output, the question, or a passage of the evidence given with the
  // answer when that stood in for the sources. An agent's "step1" read "Source 1" before, and the report showed its id.
  function sourceName(doc, report) {
    if (!doc) return tr("html.map.unknown");
    if (doc === "task") return tr("html.map.task");
    const lang = window.TG ? window.TG.lang : "en";
    const [, kind, n] = String(doc).match(/^(.*?)(\d+)$/) || [];
    if (!n) return doc;
    const i = new Intl.NumberFormat({ fa: "fa-IR", ar: "ar-u-nu-latn" }[lang] || lang, { useGrouping: false }).format(Number(n));
    return tr(kind === "step" ? "html.map.step" : kind === "source" && report?.given?.as_source ? "html.map.given" : "html.map.source", { i });
  }

  // The pages of a PDF a sentence stands on (truth_guardian/pages.py, D-396): "page 7", or "pages 2, 5"; nothing for text
  // that has no pages. A line printed on many pages names the first ones.
  function pagesName(pages) {
    if (!pages?.length) return "";
    const lang = window.TG ? window.TG.lang : "en";
    const i = new Intl.NumberFormat({ fa: "fa-IR", ar: "ar-u-nu-latn" }[lang] || lang, { useGrouping: false });
    if (pages.length === 1) return tr("ask.page", { n: i.format(pages[0]) });
    return tr("ask.pages", { list: pages.slice(0, 3).map((p) => i.format(p)).join(["fa", "ar"].includes(lang) ? "\u060c " : lang === "zh" ? "\u3001" : ", ") + (pages.length > 3 ? "\u2026" : "") });
  }

  // What a source box read from a PDF sends with its text: where the pages begin and, when the person changed the text,
  // the text as it was read. kept: { text, pages: { starts, text } or null } for each box sent; none when no box has pages.
  const sourcePages = (kept) => (kept.some((s) => s.pages)
    ? { source_pages: kept.map((s) => (s.pages ? { starts: s.pages.starts, ...(s.pages.text === s.text ? {} : { text: s.pages.text }) } : null)) } : {});

  // The lines between two groups: each target has its own lane in the space between them, so lines to the same box join and
  // the others keep apart. Going down, a higher box takes the outer lane, going up the inner one: then they never cross.
  function route(links, x1, x2) {
    const to = new Map();
    for (const l of links) to.set(l.to, [...(to.get(l.to) || []), l]);
    const down = [], up = [];
    for (const [y2, group] of [...to].sort((a, b) => a[0] - b[0])) {
      const mean = group.reduce((n, l) => n + l.from, 0) / group.length;
      if (group.some((l) => Math.abs(l.from - y2) > 1)) (mean <= y2 ? down : up).push(y2);
    }
    const lane = new Map();
    const spread = (list) => list.forEach((y2, i) => lane.set(y2, (x1 + x2) / 2 + (i - (list.length - 1) / 2) * Math.min(11, (x2 - x1 - 44) / Math.max(1, list.length - 1))));
    spread(down.reverse());
    spread(up);
    return links.map((l) => (Math.abs(l.from - l.to) <= 1 ? [[x1, l.from], [x2, l.to]] : [[x1, l.from], [lane.get(l.to), l.from], [lane.get(l.to), l.to], [x2, l.to]]));
  }

  function html(report, selected, width) {
    if (!report || !report.claims?.length || !window.TGDiagram) return "";
    const { claims, evidence, sources, links } = layout(report);
    const W = Math.round(Math.max(MIN_W, Math.min(MAX_W, width || 860)));
    const inner = W - 2 * GAP - 6 * PAD;
    const wide = Math.floor(inner * 0.385);
    const cols = [wide, wide, inner - 2 * wide];
    const x = [PAD, 3 * PAD + wide + GAP, 5 * PAD + 2 * wide + 2 * GAP];
    const tall = (n) => HEAD + Math.max(1, n) * ROW - (ROW - BOX) + PAD;
    const height = Math.max(tall(claims.length), tall(evidence.length), tall(sources.length));
    const counts = [claims.length, evidence.length, sources.length];
    const top = (col) => (height - tall(counts[col])) / 2;
    const y = (col, i) => top(col) + HEAD + i * ROW;
    const mid = (col, i) => y(col, i) + BOX / 2;
    const groups = [["html.map.claims", "g-mint"], ["html.map.evidence", "g-pearl"], ["html.map.sources", "g-peach"]]
      .map(([k, cls], col) => ({ name: tr(k), cls, x: x[col] - PAD, y: top(col), w: cols[col] + 2 * PAD, h: tall(counts[col]) }));
    const edges = [];
    route(links.map((l) => ({ from: mid(0, l.claim), to: mid(1, l.evidence) })), x[0] + cols[0], x[1]).forEach((points, i) => {
      const l = links[i];
      edges.push({ points, colour: COLOURS[l.status] || "#557063", dash: DASH[l.status], cls: `cm-edge${l.claim === selected ? " on" : ""}`, attrs: `data-of="${l.claim}" data-ev="${l.evidence}"` });
    });
    if (evidence.length) route(evidence.map((e, i) => ({ from: mid(1, i), to: mid(2, e.source) })), x[1] + cols[1], x[2]).forEach((points, i) => {
      const on = evidence[i].claims.includes(selected);
      edges.push({ points, colour: "#7f9a8d", cls: `cm-edge src${on ? " on" : ""}`, attrs: `data-ev="${i}" data-src="${evidence[i].source}"` });
    });
    edges.sort((a, b) => a.cls.includes(" on") - b.cls.includes(" on")); // the chosen claim's line lies on top
    const nodes = [];
    for (const c of claims) {
      const calc = (c.calculations || []).length;
      const tags = [calc ? "∑" : "", (c.fixes || []).some((f) => f.replacement) ? "→" : ""].filter(Boolean);
      const said = tr(`status.${c.status}`), risk = percent(c.risk);
      nodes.push({
        x: x[0], y: y(0, c.i), w: cols[0], h: BOX, title: c.text, sub: said, side: `${tags.map((t) => `<b class="cm-tag">${t}</b>`).join("")}${risk}`,
        cls: `cm-node cm-claim ${TONE[c.status] || "tone-dim"}${c.i === selected ? " on" : ""}`,
        attrs: `role="button" tabindex="0" aria-haspopup="dialog" data-box="claim-${c.i}" data-claim="${c.i}" aria-label="${esc(`${said}: ${c.text}`)}"${c.i === selected ? ' aria-current="true"' : ""}`,
      });
    }
    evidence.forEach((e, i) => {
      const name = [sourceName(sources[e.source].doc, report), pagesName(e.pages)].filter(Boolean).join(" · ");
      nodes.push({ x: x[1], y: y(1, i), w: cols[1], h: BOX, title: e.text, sub: name, cls: `cm-node cm-ev${e.claims.includes(selected) ? " near" : ""}`, attrs: `data-box="evidence-${i}" data-ev="${i}" role="button" tabindex="0" aria-haspopup="dialog"` });
    });
    sources.forEach((s, i) => {
      const name = sourceName(s.doc, report), n = evidence.filter((e) => e.source === i).length;
      nodes.push({ x: x[2], y: y(2, i), w: cols[2], h: BOX, title: name, sub: s.doc && s.doc !== name ? s.doc : "", side: `×${num(n)}`, cls: `cm-node cm-src${evidence.some((e) => e.source === i && e.claims.includes(selected)) ? " near" : ""}`, attrs: `data-box="source-${i}" data-src="${i}" role="button" tabindex="0" aria-haspopup="dialog"` });
    });
    const none = evidence.length ? "" : `<p class="rp-small cm-none">${esc(tr(report.diagnosis?.blame === "no_sources" ? "blame.no_sources" : "html.map.none"))}</p>`;
    const marks = evidence.length ? [{ text: tr("html.map.rests"), x: x[0] + cols[0] + PAD + GAP / 2, y: top(0) + 16 }, { text: tr("html.map.from"), x: x[1] + cols[1] + PAD + GAP / 2, y: top(0) + 16 }] : [];
    return `
      <div class="rp-card tgd-card claim-map">
        <div class="cm-top">
          <div><h4>${esc(tr("html.map.title"))}</h4><p class="rp-small">${esc(tr("html.map.hint"))} ${esc(tr("html.map.move"))}</p></div>
          ${window.TGDiagram.tools()}
        </div>${none}
        <div class="tgd-view tgd-pan cm-scroll" dir="ltr"><div class="tgd-size" style="width:${W}px;height:${height}px">${window.TGDiagram.board({ w: W, h: height, groups, nodes, edges, marks, flip: rtl(), label: tr("html.map.title") })}</div></div>
      </div>`;
  }

  // The width the map is shown at inside el (its card's inner width), to draw it again at that width.
  function width(el) {
    const view = el.querySelector(".claim-map .cm-scroll");
    return view && !document.fullscreenElement ? Math.floor(view.clientWidth) : 0;
  }

  // Enlarging, dragging and the whole screen are every diagram's (js/diagram.js). How far the map is enlarged and where it
  // stands is kept while the same report is drawn again (another claim chosen).
  function move(el) {
    const card = el.querySelector(".claim-map");
    const same = `${card.querySelectorAll(".cm-claim").length}|${card.querySelector(".cm-claim .tgd-title").textContent}`;
    if (el._tgMap?.same !== same) el._tgMap = { same };
    window.TGDiagram.move(card, el._tgMap);
  }

  // What belongs to the box under the pointer or the focus stands out: its lines, what they lead to, the claims that use it.
  function trace(el) {
    const board = el.querySelector(".claim-map .tgd-board");
    const show = (node) => {
      board.classList.toggle("tracing", !!node);
      for (const hot of board.querySelectorAll(".hot")) hot.classList.remove("hot");
      if (!node) return;
      const { claim, ev, src } = node.dataset, lines = [...board.querySelectorAll(".cm-edge")];
      const evs = new Set(src !== undefined ? lines.filter((l) => l.dataset.src === src).map((l) => l.dataset.ev)
        : ev !== undefined ? [ev] : lines.filter((l) => l.dataset.of === claim).map((l) => l.dataset.ev));
      node.classList.add("hot");
      for (const l of lines) {
        if (!evs.has(l.dataset.ev) || (l.dataset.of !== undefined && node.matches(".cm-claim") && l.dataset.of !== claim)) continue;
        l.classList.add("hot");
        if (l.dataset.of !== undefined) board.querySelector(`.cm-claim[data-claim="${l.dataset.of}"]`)?.classList.add("hot");
        if (l.dataset.src !== undefined) board.querySelector(`.cm-src[data-src="${l.dataset.src}"]`)?.classList.add("hot");
        board.querySelector(`.cm-ev[data-ev="${l.dataset.ev}"]`)?.classList.add("hot");
      }
    };
    board.addEventListener("pointerover", (e) => show(e.target.closest(".cm-node")));
    board.addEventListener("pointerleave", () => show(null));
    board.addEventListener("focusin", (e) => { if (e.target.matches(":focus-visible")) show(e.target.closest(".cm-node")); });
    board.addEventListener("focusout", () => show(null));
  }

  // ---- What a box opens (D-435) ----
  // Where a sentence stands in its source, whatever the breaks between its words; null where the source has it otherwise
  // (a business's facts are sent as JSON and read as lines).
  function placeOf(text, said) {
    const words = String(said).trim().split(/\s+/).filter(Boolean).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    const found = words.length ? new RegExp(words.join("\\s+")).exec(text) : null;
    return found && [found.index, found.index + found[0].length];
  }
  // The source with those sentences marked; about: only the words round the first one, this many letters to each side.
  function sourceHTML(text, sentences, about = 0) {
    const places = sentences.map((s) => placeOf(text, s)).filter(Boolean).sort((a, b) => a[0] - b[0]);
    if (about && !places.length) return "";
    const word = (i, step) => { while (i > 0 && i < text.length && /\S/.test(text[i - (step < 0 ? 1 : 0)])) i += step; return i; };
    const from = about ? word(Math.max(0, places[0][0] - about), -1) : 0, to = about ? word(Math.min(text.length, places[0][1] + about), 1) : text.length;
    let at = from, html = from ? "… " : "";
    for (const [a, b] of places) {
      if (b <= at || a >= to) continue;
      html += `${esc(text.slice(at, Math.max(a, at)))}<mark class="out-mark good">${esc(text.slice(Math.max(a, at), b))}</mark>`;
      at = b;
    }
    return `<div class="out-source" dir="auto" tabindex="0">${html}${esc(text.slice(at, to))}${to < text.length ? " …" : ""}</div>`;
  }

  function boxView(at, { report, texts = {}, files = [] }) {
    const { claims, evidence, sources, links } = layout(report);
    const [kind, n] = [at.split("-")[0], Number(at.split("-")[1])];
    const name = { claim: (i) => tr("html.map.claimNo", { i: num(i + 1) }), evidence: (i) => tr("html.map.proofNo", { i: num(i + 1) }), source: (i) => sourceName(sources[i].doc, report) };
    const all = { claim: claims, evidence, source: sources }[kind];
    const chip = (k) => (i) => [`${k}-${i}`, name[k](i)];
    const heads = (from, to, gave) => ({ from: tr(`html.map.${from}`), to: tr(`html.map.${to}`), gave: tr(gave) });
    const quote = (text) => `<blockquote class="out-quote" dir="auto">${esc(text)}</blockquote>`;
    const view = { title: name[kind](n), back: n > 0 ? chip(kind)(n - 1) : null, next: n + 1 < all.length ? chip(kind)(n + 1) : null };
    if (kind === "claim") {
      const c = claims[n], of = links.filter((l) => l.claim === n).map((l) => l.evidence);
      return { ...view, role: `${tr(`status.${c.status}`)} · ${percent(c.risk)}`, heads: heads("rests", "from", "html.map.claimHead"), from: of.map(chip("evidence")), to: of.map((e) => chip("source")(evidence[e].source)), gave: quote(c.text) + (window.TGReport?.claimHTML(c, report) || "") };
    }
    if (kind === "evidence") {
      const e = evidence[n], text = texts[sources[e.source].doc];
      const place = text ? sourceHTML(text, [e.text], 420) : "";
      return { ...view, role: [name.source(e.source), pagesName(e.pages)].filter(Boolean).join(" · "), heads: heads("from", "claims", place ? "html.map.place" : "html.map.evidence"), from: [chip("source")(e.source)], to: e.claims.map(chip("claim")), gave: place || quote(e.text) };
    }
    const doc = sources[n].doc, own = evidence.map((e, i) => i).filter((i) => evidence[i].source === n), text = texts[doc];
    return { ...view, role: files.find((f) => `source${f.at}` === doc)?.name || (/^source\d+$/.test(doc) || doc === view.title ? "" : doc), heads: heads("evidence", "claims", text ? "html.map.whole" : "html.map.evidence"), from: own.map(chip("evidence")), to: [...new Set(own.flatMap((i) => evidence[i].claims))].sort((a, b) => a - b).map(chip("claim")), gave: text ? sourceHTML(text, own.map((i) => evidence[i].text)) : own.map((i) => quote(evidence[i].text)).join("") };
  }

  function wire(el, onSelect, of) {
    if (!el.querySelector(".claim-map")) return;
    move(el);
    trace(el);
    el.querySelectorAll(".claim-map [data-box]").forEach((n) => {
      const pick = () => {
        const at = n.dataset.box;
        // the claim is chosen in the report too; not on the whole screen, which drawing the map again would end
        if (n.dataset.claim !== undefined && !document.fullscreenElement) onSelect(Number(n.dataset.claim));
        window.TGOutput?.show({ at, view: (x) => boxView(x, of), back: () => el.querySelector(`.claim-map [data-box="${at}"]`) });
      };
      n.addEventListener("click", pick);
      n.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          pick();
        }
      });
    });
  }

  window.TGClaimMap = { html, wire, layout, boxView, width, sourceName, pagesName, sourcePages };
})();
