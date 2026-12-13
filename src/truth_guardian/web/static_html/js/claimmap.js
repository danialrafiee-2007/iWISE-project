// The claim map (C1): every claim of an answer, the evidence it rests on and the source that evidence comes from, as
// three columns joined by lines coloured by the claim's verdict. A claim is a button: clicking it (or Enter on it)
// opens it in the report below, as the coloured words of the answer do. A claim whose calculation was recomputed and
// holds carries a "∑" mark, one with a suggested fix a "→" mark. Pages read right to left (Persian, Arabic) mirror
// the columns. Plain SVG drawn from the report alone: no library, nothing fetched.
// TGClaimMap.html(report, selected, width) returns the card, drawn at that width in pixels so its words keep their size
// (a narrow card scrolls sideways); TGClaimMap.width(element) is the width the card has in the page;
// TGClaimMap.wire(element, onSelect) makes its claims clickable.

(() => {
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const rtl = () => ["fa", "ar"].includes(window.TG ? window.TG.lang : "en");
  const COLOURS = { supported: "#2f9a72", contradicted: "#d23c3c", unsupported: "#c98a12", insufficient_evidence: "#8f8a6a", contested: "#7a5fc0" };
  const DASH = { unsupported: "6 4", insufficient_evidence: "2 4" };
  const RTL_TEXT = /[֐-ࣿיִ-﷿ﹰ-﻿]/;
  // Drawn at the width it is shown at, so its words keep their size: between MIN_W (narrower cards scroll sideways)
  // and MAX_W; three columns with GAP between them for the lines.
  const MIN_W = 540;
  const MAX_W = 1100;
  const GAP = 56;
  const ROW = 50;
  const BOX = 38;
  const TOP = 36;

  const cut = (text, n) => {
    const t = String(text || "").replace(/\s+/g, " ").trim();
    return t.length > n ? `${t.slice(0, n - 1)}…` : t;
  };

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
        evidence.push({ text, source: srcIndex.get(doc), claims: [] });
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

  function html(report, selected, width) {
    if (!report || !report.claims?.length) return "";
    const { claims, evidence, sources, links } = layout(report);
    const rows = Math.max(claims.length, evidence.length, sources.length, 1);
    const height = TOP + rows * ROW + 8;
    const flip = rtl();
    const W = Math.round(Math.max(MIN_W, Math.min(MAX_W, width || 760)));
    // Claims and evidence get 37% of the width each, the sources (short names) the rest; PAD keeps the outer boxes'
    // borders inside the picture, and a box holds about one character per 8.4 pixels (bold included).
    const PAD = 2;
    const wide = Math.floor((W - 2 * PAD - 2 * GAP) * 0.37);
    const COLS = [wide, wide, W - 2 * PAD - 2 * GAP - 2 * wide];
    const fit = (w) => Math.max(8, Math.floor((w - 28) / 8.4));
    const chars = fit(wide);
    const before = (col) => PAD + COLS.slice(0, col).reduce((a, b) => a + b, 0) + col * GAP;
    const x = (col) => (flip ? W - before(col) - COLS[col] : before(col));
    const y = (row, count) => TOP + row * ROW + ((rows - count) * ROW) / 2;
    const heads = [["html.map.claims", 0], ["html.map.evidence", 1], ["html.map.sources", 2]]
      .map(([k, col]) => `<text class="cm-head" x="${x(col) + COLS[col] / 2}" y="18" text-anchor="middle">${esc(tr(k))}</text>`).join("");
    const edge = (x1, y1, x2, y2, colour, dash, width, cls) => {
      const mid = (x1 + x2) / 2;
      return `<path class="${cls}" d="M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}" fill="none" stroke="${colour}" stroke-width="${width}"${dash ? ` stroke-dasharray="${dash}"` : ""}/>`;
    };
    const right = (col) => (flip ? x(col) : x(col) + COLS[col]);
    const left = (col) => (flip ? x(col) + COLS[col] : x(col));
    // A box's words sit at its right edge on a right-to-left page, at its left edge otherwise. Each text gets its own
    // direction (Persian or Arabic letters in it, or not), and SVG's "start" is the right side of a right-to-left text.
    const placed = (text, w) => {
      const own = RTL_TEXT.test(text);
      return `x="${flip ? w - 12 : 12}" text-anchor="${flip === own ? "start" : "end"}" direction="${own ? "rtl" : "ltr"}"`;
    };
    let paths = "";
    for (const l of links) {
      const on = l.claim === selected;
      paths += edge(right(0), y(l.claim, claims.length) + BOX / 2, left(1), y(l.evidence, evidence.length) + BOX / 2,
        COLOURS[l.status] || "#557063", DASH[l.status], on ? 3.2 : 1.6, on ? "cm-edge on" : "cm-edge");
    }
    evidence.forEach((e, i) => {
      paths += edge(right(1), y(i, evidence.length) + BOX / 2, left(2), y(e.source, sources.length) + BOX / 2, "#9aa89f", "", 1.2, "cm-edge src");
    });
    const node = (col, row, count, label, title, colour, extra = "", attrs = "", marks = "") => `
      <g class="cm-node ${extra}" ${attrs} transform="translate(${x(col)},${y(row, count)})">
        <title>${esc(title)}</title>
        <rect width="${COLS[col]}" height="${BOX}" rx="10" fill="${colour}22" stroke="${colour}" stroke-width="${extra.includes("on") ? 2.6 : 1.4}"/>
        <text ${placed(label, COLS[col])} y="${BOX / 2 + 5}">${esc(label)}</text>
        ${marks}
      </g>`;
    const claimNodes = claims.map((c) => {
      const colour = COLOURS[c.status] || "#557063";
      const calc = (c.calculations || []).length;
      const fix = (c.fixes || []).some((f) => f.replacement);
      const tags = [calc ? "∑" : "", fix ? "→" : ""].filter(Boolean);
      const marks = tags.map((t, k) => `<text class="cm-tag" x="${flip ? 12 + k * 16 : COLS[0] - 12 - k * 16}" y="${BOX / 2 + 5}" text-anchor="middle" fill="${colour}">${t}</text>`).join("");
      const title = `${c.text}\n${tr(`status.${c.status}`)} · ${Math.round(c.risk * 100)}%${calc ? `\n${c.calculations.map((f) => tr("html.r.calc", { f })).join("\n")}` : ""}`;
      return node(0, c.i, claims.length, cut(c.text, chars - 3 * tags.length), title, colour, `cm-claim${c.i === selected ? " on" : ""}`,
        `role="button" tabindex="0" data-claim="${c.i}" aria-label="${esc(`${tr(`status.${c.status}`)}: ${c.text}`)}"`, marks);
    }).join("");
    const evNodes = evidence.map((e, i) => node(1, i, evidence.length, cut(e.text, chars), e.text, "#557063", "cm-ev", `data-claim="${e.claims[0]}" role="button" tabindex="-1"`)).join("");
    const srcNodes = sources.map((s, i) => node(2, i, sources.length, cut(sourceName(s.doc, report), fit(COLS[2]) + 2), sourceName(s.doc, report), "#173f2b", "cm-src")).join("");
    const none = !evidence.length ? `<text class="cm-head" x="${x(1) + COLS[1] / 2}" y="${TOP + 24}" text-anchor="middle">${esc(tr(report.diagnosis?.blame === "no_sources" ? "blame.no_sources" : "html.map.none"))}</text>` : "";
    return `
      <div class="rp-card claim-map">
        <h4>${esc(tr("html.map.title"))}</h4>
        <p class="rp-small">${esc(tr("html.map.hint"))}</p>
        <div class="cm-scroll"><svg width="${W}" height="${height}" viewBox="0 0 ${W} ${height}" role="group" aria-label="${esc(tr("html.map.title"))}">
          ${heads}${paths}${claimNodes}${evNodes}${srcNodes}${none}
        </svg></div>
      </div>`;
  }

  // The width the map is shown at inside el (its card's inner width), to draw it again at that width.
  function width(el) {
    return el.querySelector(".claim-map .cm-scroll")?.clientWidth || 0;
  }

  function wire(el, onSelect) {
    el.querySelectorAll(".claim-map [data-claim]").forEach((n) => {
      const pick = () => onSelect(Number(n.dataset.claim));
      n.addEventListener("click", pick);
      n.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          pick();
        }
      });
    });
  }

  window.TGClaimMap = { html, wire, layout, width, sourceName, pagesName, sourcePages };
})();
