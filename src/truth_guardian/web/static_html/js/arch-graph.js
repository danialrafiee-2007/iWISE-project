// The Architecture page's map of the code (D-206, D-257), after the AI Engine section of the owner's earlier project:
// upright as on a phone's screen, the Guardian's shield in the centre and its six parts around it (js/arch-data.js,
// TG_ARCH_PARTS), named by what the Guardian does, so they stay when the team's models become one Truth Guardian
// model. A part clicked comes forward with its modules and their functions; any of those opens a window over the page
// with what it does (in the page's language), its inputs and outputs and its whole real code (js/arch-src.js, D-208).
// The corner button opens the map that explains this map. In the site's colours: modules in deep green, functions in
// peach, on the emerald panel; a model the team trained (D-240) has a gold ring and its name in gold.

(() => {
  const stack = document.getElementById("arch-graphs");
  const DATA = window.TG_ARCH;
  if (!stack || !DATA) return;
  // SVG's namespace, read from an SVG element the page makes (the front end names no internet address).
  const probe = document.createElement("div");
  probe.innerHTML = "<svg></svg>";
  const SVGNS = probe.firstChild.namespaceURI;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const el = (tag, cls) => { const e = document.createElement(tag); if (cls) e.className = cls; return e; };
  const sv = (tag) => document.createElementNS(SVGNS, tag);
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Hub-to-leaf links, then the flow between modules.
  function buildLinks(nodes, flow) {
    const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
    const links = nodes.filter((n) => n.type === "leaf" && byId[n.group]).map((n) => [n.group, n.id]);
    for (const f of flow) if (byId[f[0]] && byId[f[1]]) links.push(f);
    return { byId, links };
  }

  // The real code of a node, as the build script read it from the source files; a module without a file of its own
  // says to open its functions.
  function codeOf(n) {
    const src = window.TG_SRC || {};
    if (n.src && src[n.src]) return src[n.src];
    return tr("html.ag.noCode");
  }

  // ---- The code in the window coloured as code editors colour it (D-242, after VS Code's Dark+ theme): keywords,
  // control words, strings, comments, numbers, functions, classes, constants and decorators, every line numbered.
  // Python for the brain's files, JavaScript for this script's own. One pass over the text, token by token. ----
  const words = (s) => new Set(s.split(" "));
  const LANGS = {
    py: {
      token: /(#[^\n]*)|((?:[rRbBuUfF]{1,2})?(?:"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'))|(@[A-Za-z_][\w.]*)|(\b(?:0[xX][\da-fA-F_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][-+]?\d+)?)\b)|([A-Za-z_]\w*)|(\s+)|([\s\S])/y,
      control: words("if elif else for while return yield import from as try except finally raise with break continue pass await async match case assert del global nonlocal"),
      keyword: words("def class lambda and or not in is None True False"),
      self: words("self cls"),
      types: words("int float str bool list dict set tuple bytes object type frozenset range len print isinstance min max sum any all zip enumerate sorted round abs open super next iter map filter Exception ValueError KeyError TypeError RuntimeError"),
      defines: words("def class"),
    },
    js: {
      token: /(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\[\s\S]|[^`\\])*`)|((?!))|(\b(?:0[xX][\da-fA-F]+|\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\b)|([A-Za-z_$][\w$]*)|(\s+)|([\s\S])/y,
      control: words("if else for while do return break continue switch case default try catch finally throw await import export from yield"),
      keyword: words("const let var function class extends new typeof instanceof in of this null undefined true false async void delete static get set"),
      self: words("window document"),
      types: words("Math Object Array Set Map Number String JSON Promise Date"),
      defines: words("function class new extends"),
    },
  };
  // A slash after these starts a regular expression in JavaScript; after a name, a number or a closing bracket it divides.
  const REGEX_AFTER = words("( , = : [ ! & | ? { } ; + - * % < > ~ ^ return typeof case do else in of new throw yield await delete void");
  const REGEX = /\/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n[])+\/[dgimsuy]*/y;

  function tokens(code, lang) {
    const L = LANGS[lang] || LANGS.py;
    const out = [];
    let i = 0, prev = "", prevWord = "";
    while (i < code.length) {
      if (lang === "js" && code[i] === "/" && !"/*".includes(code[i + 1]) && (prev === "" || REGEX_AFTER.has(prev))) {
        REGEX.lastIndex = i;
        const r = REGEX.exec(code);
        if (r) { out.push(["re", r[0]]); i += r[0].length; prev = "re"; continue; }
      }
      L.token.lastIndex = i;
      const m = L.token.exec(code);
      const [text, comment, string, decorator, number, word, space] = m;
      let kind = "";
      if (comment) kind = "com";
      else if (string) kind = "str";
      else if (decorator) kind = "dec";
      else if (number) kind = "num";
      else if (word) {
        if (L.defines.has(prevWord) && prev === prevWord) kind = prevWord === "def" || prevWord === "function" ? "fn" : "cls";
        else if (L.control.has(word)) kind = "ctrl";
        else if (L.keyword.has(word)) kind = "kw";
        else if (L.self.has(word)) kind = "self";
        else if (L.types.has(word)) kind = "cls";
        else if (code[i + word.length] === "(") kind = "fn";
        else if (/^[A-Z][A-Z0-9_]+$/.test(word)) kind = "const";
        else if (/^[A-Z]/.test(word)) kind = "cls";
        else kind = "var";
        prevWord = word;
      }
      out.push([kind, text]);
      if (!space) prev = word || (comment ? prev : text);
      i += text.length;
    }
    return out;
  }

  function colorize(code, lang) {
    const lines = [""];
    for (const [kind, text] of tokens(code, lang)) {
      text.split("\n").forEach((part, j) => {
        if (j) lines.push("");
        if (part) lines[lines.length - 1] += kind ? `<span class="tok-${kind}">${esc(part)}</span>` : esc(part);
      });
    }
    return lines.map((line) => `<span class="code-line">${line}</span>`).join("\n");
  }
  const langOf = (src) => (String(src || "").startsWith("js/") ? "js" : "py");

  // ---- The map (D-257): the Guardian's shield in the centre and its six parts around it on an upright oval, as on a
  // phone's screen, in the order an answer passes through them (js/arch-data.js, TG_ARCH_PARTS). A part clicked comes
  // forward: the map zooms into it and its modules open around it, their functions beyond them; any of those opens its
  // real code in the window over the page. The words of the map are in the map: its title, and under it the line of
  // the part or circle the pointer is on. In the site's colours: deep emerald, the shield's greens, peach for functions
  // and the flow, gold for a model the team trained. ----
  const PARTS = window.TG_ARCH_PARTS || [];
  const FLOW = window.TG_ARCH_FLOW || [];
  const NODES = {};
  for (const graph of Object.values(DATA)) for (const n of graph.nodes) if (!NODES[n.id]) NODES[n.id] = n;
  const leavesOf = (id) => Object.values(NODES).filter((n) => n.type === "leaf" && n.group === id);
  const modulesOf = (part) => part.modules.map((id) => NODES[id]).filter(Boolean);
  const modelsOf = (part) => [...new Set(modulesOf(part).flatMap((m) => [m.model, ...leavesOf(m.id).map((l) => l.model)]).filter(Boolean))].sort();
  const functionsOf = (part) => modulesOf(part).reduce((sum, m) => sum + leavesOf(m.id).length, 0);
  // Each part's sign, drawn in its circle (24 by 24, stroked).
  const ICONS = {
    input: "M12 4a3 3 0 013 3v4a3 3 0 01-6 0V7a3 3 0 013-3zM6 11a6 6 0 0012 0M12 17v3",
    evidence: "M5 4h10a3 3 0 013 3v13H8a3 3 0 01-3-3zM5 17a3 3 0 013-3h10M9 8h5",
    detect: "M11 4a7 7 0 110 14 7 7 0 010-14zM20 20l-4-4M8 11h6",
    verdict: "M12 4v16M6 7h12M6 7l-3 6a3 3 0 006 0zM18 7l-3 6a3 3 0 006 0zM8 20h8",
    online: "M12 3a9 9 0 110 18 9 9 0 010-18zM3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18",
    answers: "M5 5h14v10H10l-5 4z",
    meta: "M9 8l-4 4 4 4M15 8l4 4-4 4",
  };
  // The rail's shield (index.html) at a given size, centred on the point it is drawn at.
  function shield(size) {
    const k = size / 19;
    return `<g class="ag-shield" transform="translate(${-size / 2},${-size * 0.57}) scale(${k}) translate(-3,-1.5)">
      <path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3z" fill="url(#ag-shield-edge)" transform="translate(0.9 1.1)"/>
      <path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3z" fill="url(#ag-shield-face)" stroke="#d9ffe9" stroke-opacity="0.7" stroke-width="0.7" stroke-linejoin="round"/>
      <path d="M12 4.6l5.6 2.4" stroke="#ffffff" stroke-opacity="0.75" stroke-width="0.9" stroke-linecap="round"/>
      <path d="M8.5 12l2.5 2.5 4.5-5" fill="none" stroke="#06301b" stroke-opacity="0.55" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" transform="translate(0.35 0.5)"/>
      <path d="M8.5 12l2.5 2.5 4.5-5" fill="none" stroke="#f3fff8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    </g>`;
  }
  // Each part's own emblem (D-261), of the shield's family: a cut gem in the part's colour lit from the top left, with
  // a darker edge under it, a fine inner facet and a highlight, and the part's sign in white with its shadow, as the
  // shield carries its tick. light, mid and dark colour the face; edge and deep the gem's side.
  const EMBLEMS = {
    input: ["#b4fff0", "#2ec4b0", "#0b5a52", "#126b62", "#053330"],
    evidence: ["#ffe9b0", "#e2a63c", "#7a4e0c", "#8a5a12", "#3d2605"],
    detect: ["#d4ffe6", "#4fe39a", "#11643a", "#145c37", "#06301b"],
    verdict: ["#ffd9bf", "#e6986d", "#7a3a16", "#8a4a22", "#3d1a08"],
    online: ["#d6e8ff", "#5b9cf0", "#173c78", "#1f4a8a", "#0a1f42"],
    answers: ["#e8dcff", "#9a7ae6", "#3d2a7a", "#4a3590", "#1c1240"],
    meta: ["#f1f7f3", "#a9c4ba", "#2f4d45", "#3a5a52", "#142621"],
  };
  const EMBLEM_DEFS = Object.entries(EMBLEMS).map(([key, [light, mid, dark, edge, deep]]) =>
    `<linearGradient id="ag-em-${key}-face" x1="0.15" y1="0" x2="0.85" y2="1"><stop offset="0" stop-color="${light}"/><stop offset="0.45" stop-color="${mid}"/><stop offset="1" stop-color="${dark}"/></linearGradient>`
    + `<linearGradient id="ag-em-${key}-edge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${edge}"/><stop offset="1" stop-color="${deep}"/></linearGradient>`).join("");
  const GEM = "M12 1.6L21 6.8V17.2L12 22.4L3 17.2V6.8Z";
  function emblem(key, size) {
    const sign = ICONS[key] || "";
    return `<g transform="translate(${-size / 2},${-size / 2}) scale(${size / 24})">
      <path d="${GEM}" fill="url(#ag-em-${key}-edge)" transform="translate(0.8 1)"/>
      <path d="${GEM}" fill="url(#ag-em-${key}-face)" stroke="#ffffff" stroke-opacity="0.55" stroke-width="0.6" stroke-linejoin="round"/>
      <path d="M12 3.5L19.3 7.7V16.3L12 20.5L4.7 16.3V7.7Z" fill="none" stroke="#ffffff" stroke-opacity="0.16" stroke-width="0.5" stroke-linejoin="round"/>
      <path d="M4.6 7.3L12 3.1" stroke="#ffffff" stroke-opacity="0.75" stroke-width="0.9" stroke-linecap="round"/>
      <g transform="translate(6 6) scale(0.5)" fill="none" stroke-linecap="round" stroke-linejoin="round">
        <path d="${sign}" stroke="#04201a" stroke-opacity="0.5" stroke-width="3.6" transform="translate(0.6 0.9)"/>
        <path d="${sign}" stroke="#f6fffa" stroke-width="2.6"/>
      </g>
    </g>`;
  }
  // A name in at most two lines: the part before a colon, then the rest; else cut at the words.
  function lines(text, max) {
    const said = String(text);
    const named = said.match(/^(.+?)\s*[:：]\s*(.+)$/);
    if (named) return [named[1], named[2]];
    const words = said.split(" ");
    if (words.length === 1) return said.length > max ? [said.slice(0, max), said.slice(max)] : [said];
    const out = [""];
    for (const word of words) {
      const next = out[out.length - 1] ? `${out[out.length - 1]} ${word}` : word;
      if (next.length > max && out[out.length - 1] && out.length < 2) out.push(word);
      else out[out.length - 1] = next;
    }
    return out;
  }
  function label(cls, rows, x, y, anchor = "middle", gap = 14) {
    const t = sv("text");
    t.setAttribute("class", cls);
    t.setAttribute("text-anchor", anchor);
    rows.forEach((row, i) => {
      const span = sv("tspan");
      span.setAttribute("x", x);
      span.setAttribute("y", y + i * gap);
      span.textContent = row;
      t.appendChild(span);
    });
    return t;
  }
  const ease = (e) => (e < 0.5 ? 4 * e * e * e : 1 - Math.pow(-2 * e + 2, 3) / 2);
  function tween(ms, onFrame, onDone) {
    const start = performance.now();
    const step = (now) => {
      const e = Math.min(1, (now - start) / ms);
      onFrame(ease(e));
      if (e < 1) requestAnimationFrame(step);
      else onDone?.();
    };
    requestAnimationFrame(step);
  }

  function makeGraph(mount) {
    const box = el("div", "ag-graph ag-map");
    box.dir = "ltr";
    const svg = sv("svg");
    svg.setAttribute("class", "ag-svg");
    svg.setAttribute("role", "img");
    svg.innerHTML = `<defs>
      <linearGradient id="ag-shield-face" x1="0.15" y1="0" x2="0.85" y2="1"><stop offset="0" stop-color="#9dffc4"/><stop offset="0.45" stop-color="#2fb36a"/><stop offset="1" stop-color="#0f5a34"/></linearGradient>
      <linearGradient id="ag-shield-edge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#145c37"/><stop offset="1" stop-color="#06301b"/></linearGradient>
      <radialGradient id="ag-core-glow"><stop offset="0" stop-color="#39d98a" stop-opacity="0.42"/><stop offset="0.6" stop-color="#39d98a" stop-opacity="0.08"/><stop offset="1" stop-color="#39d98a" stop-opacity="0"/></radialGradient>
      <marker id="ag-arrow-map" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" class="ag-arrow flow"/></marker>
      ${EMBLEM_DEFS}
    </defs>`;
    let scene = sv("g");
    svg.appendChild(scene);
    const head = el("div", "ag-title");
    const backBtn = el("button", "ag-back");
    backBtn.type = "button";
    const metaBtn = el("button", "ag-meta");
    metaBtn.type = "button";
    const legend = el("div", "ag-legend");
    const lit = el("canvas", "ag-lit"); // the electricity on the lines (D-260)
    lit.setAttribute("aria-hidden", "true");
    box.append(svg, lit, head, backBtn, metaBtn, legend);
    mount.appendChild(box);
    // What the pointer is on is told in a soft panel beside the map, on its circle's side (D-259): the page's free
    // space left and right of the map's card holds it, so nothing is written over the map.
    const side = el("aside", "ag-side");
    side.setAttribute("aria-live", "polite");
    document.body.appendChild(side);

    let part = null, W = 0, H = 0, cx = 0, cy = 0, spots = [], links = [], hovered = null, selected = null, busy = false, started = false;
    const at = () => Object.fromEntries(spots.map((s) => [s.id, s]));

    function measure() {
      W = box.clientWidth || 540;
      H = box.clientHeight || 860;
      cx = W / 2;
      cy = H * (part ? 0.47 : W < 420 ? 0.43 : 0.45);
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      const ratio = Math.min(2, window.devicePixelRatio || 1);
      if (lit.width !== Math.round(W * ratio) || lit.height !== Math.round(H * ratio)) {
        lit.width = Math.round(W * ratio);
        lit.height = Math.round(H * ratio);
      }
      lit.getContext("2d")?.setTransform(ratio, 0, 0, ratio, 0, 0);
      // A narrow map (a short screen) keeps each part's name and count, and smaller words under it.
      box.classList.toggle("ag-small", W < 420);
      box.classList.toggle("ag-in-part", !!part);
    }
    // Circles keep their size on a large map and shrink with a narrow one.
    const fit = () => Math.max(0.72, Math.min(1, W / 540));
    function radius(s) {
      return { core: 46, part: 36, center: 48, module: 20, leaf: 7.5 }[s.kind] * (s.kind === "leaf" ? 1 : fit());
    }
    // n places spread evenly on an upright oval around the centre, the first at the top.
    function ring(count, rx, ry, start = -90) {
      return Array.from({ length: count }, (_, i) => {
        const a = ((start + (360 * i) / count) * Math.PI) / 180;
        return { x: cx + Math.cos(a) * rx, y: cy + Math.sin(a) * ry, a };
      });
    }
    // The scene shown: the whole map (the Guardian and its parts, the flow between them) or one part (its centre, its
    // modules around it and each module's functions beyond it, away from the centre).
    // The band the circles may take: under the title, over the legend at the bottom (as tall as they are in the page's
    // language), with room for the gold tags above a circle and the names under it.
    function band(above, below) {
      const top = head.offsetTop + head.offsetHeight + above;
      const bottom = legend.offsetTop - below;
      return { mid: (top + bottom) / 2, half: Math.max(40, (bottom - top) / 2) };
    }
    function layout() {
      spots = [];
      links = [];
      if (!part) {
        const r = radius({ kind: "part" });
        const { mid, half } = band(r + 26, r + (W < 420 ? 40 : 66));
        cy = mid;
        spots.push({ id: "core", kind: "core", node: NODES.g0, x: cx, y: cy });
        for (const p of PARTS.filter((q) => !q.hidden)) {
          const a = (p.angle * Math.PI) / 180;
          spots.push({ id: `part:${p.key}`, kind: "part", part: p, x: cx + Math.cos(a) * W * 0.33, y: cy + Math.sin(a) * (half / 0.87), a });
          links.push({ from: `part:${p.key}`, to: "core", kind: "spoke" });
        }
        for (const [s, t] of FLOW) links.push({ from: `part:${s}`, to: `part:${t}`, kind: "flow" });
        return;
      }
      const reach = radius({ kind: "module" }) + 58 * fit();
      const { mid, half } = band(reach + 14, reach + 22);
      cy = mid;
      spots.push({ id: "center", kind: "center", part, x: cx, y: cy });
      const modules = modulesOf(part);
      const places = ring(modules.length, W * 0.3, half);
      modules.forEach((m, i) => {
        const place = places[i];
        spots.push({ id: m.id, kind: "module", node: m, x: place.x, y: place.y, a: place.a });
        links.push({ from: "center", to: m.id, kind: "spoke" });
        const leaves = leavesOf(m.id);
        const spread = Math.min(0.5, 1.3 / Math.max(1, leaves.length));
        leaves.forEach((l, j) => {
          const b = place.a + (j - (leaves.length - 1) / 2) * spread;
          const d = 58 * fit();
          spots.push({ id: l.id, kind: "leaf", node: l, x: place.x + Math.cos(b) * d, y: place.y + Math.sin(b) * d, a: b });
          links.push({ from: m.id, to: l.id, kind: "leaf" });
        });
      });
    }
    // A line from circle to circle, bent a little to one side, ending at their edges.
    function curve(a, b, bend, gap) {
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d;
      const x1 = a.x + ux * radius(a), y1 = a.y + uy * radius(a), x2 = b.x - ux * (radius(b) + gap), y2 = b.y - uy * (radius(b) + gap);
      const mx = (x1 + x2) / 2 - uy * d * bend, my = (y1 + y2) / 2 + ux * d * bend;
      return `M${x1.toFixed(1)},${y1.toFixed(1)} Q${mx.toFixed(1)},${my.toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)}`;
    }
    function drawSpot(s) {
      const g = sv("g");
      const r = radius(s);
      g.setAttribute("transform", `translate(${s.x.toFixed(1)},${s.y.toFixed(1)})`);
      g.setAttribute("tabindex", "0");
      g.dataset.id = s.id;
      if (s.kind === "core") {
        g.setAttribute("class", "ag-spot ag-core");
        g.innerHTML = `<circle class="ag-core-halo" r="${r * 2.2}"/><circle class="ag-core-dash" r="${r + 14}"/><circle class="ag-core-ring" r="${r + 4}"/><circle class="ag-node core" r="${r}"/><g class="ag-emblem">${shield(r * 1.12)}</g>`;
        g.append(label("ag-core-name", ["Truth Guardian"], 0, r + 36), label("ag-core-sub", ["Engine.check()"], 0, r + 52));
      } else if (s.kind === "part" || s.kind === "center") {
        const models = modelsOf(s.part);
        g.setAttribute("class", `ag-spot ag-part${models.length ? " trained" : ""}${s.kind === "center" ? " centre" : ""}`);
        g.innerHTML = `<circle class="ag-node part${s.kind === "center" ? " center" : ""}" r="${r}"/><g class="ag-emblem">${emblem(s.part.key, r * 1.2)}</g>`;
        const [name, more] = lines(tr(`html.ag.part.${s.part.key}.t`), 18);
        const below = r + 18;
        const small = W < 420; // a narrow map: the name and the count only
        g.append(label("ag-part-name", [name], 0, below));
        if (!small) g.append(label("ag-part-note", lines(more || "", 26), 0, below + 15, "middle", 13));
        const rows = (more && !small ? lines(more, 26).length : 0) + 1;
        g.append(label("ag-part-count", [tr("html.ag.count", { m: modulesOf(s.part).length, f: functionsOf(s.part) })], 0, below + 4 + rows * 14));
        if (models.length) g.append(label("ag-tag", [models.join(" · ")], 0, -r - 9));
      } else if (s.kind === "module") {
        const m = s.node;
        g.setAttribute("class", `ag-spot ag-module${m.model ? " trained" : ""}`);
        g.innerHTML = `<circle class="ag-node hub${m.model ? " trained" : ""}" r="${r}"/>`;
        // Its name under it, or over it in the lower half where its functions go down; the capability first in the
        // Detection part, its file under it; kept inside the map.
        const skill = part?.skills ? tr(`html.ag.skill.${m.id}`) : "";
        const file = skill && W >= 480; // a narrow map names the capability only; the file is in the side panel
        const rows = file ? 2 : 1;
        const ly = Math.sin(s.a) < 0.25 ? r + 14 : -(r + 8) - (rows - 1) * 13;
        const half = Math.max((skill || m.title).length * 3.2, skill ? m.title.length * 2.9 : 0);
        const lx = Math.max(half + 6, Math.min(W - half - 6, s.x)) - s.x;
        g.append(label("ag-mod-name", [skill || m.title], lx, ly), ...(file ? [label("ag-mod-file", [m.title], lx, ly + 13)] : []));
      } else {
        const l = s.node;
        g.setAttribute("class", `ag-spot ag-leaf${l.model ? " trained" : ""}`);
        g.innerHTML = `<circle class="ag-node leaf${l.model ? " trained" : ""}" r="${r}"/>`;
        // Its name beyond it, away from its module; where that would leave the map, under it and inside the map.
        const ox = Math.cos(s.a), oy = Math.sin(s.a), wide = l.title.length * 5.8;
        let anchor = ox > 0.12 ? "start" : ox < -0.12 ? "end" : "middle";
        let lx = ox * (r + 5), ly = oy * (r + 6) + (oy > 0.3 ? 9 : oy < -0.3 ? -3 : 3);
        if (anchor === "end" && s.x + lx - wide < 6) { anchor = "start"; lx = 6 - s.x; ly = r + 12; }
        else if (anchor === "start" && s.x + lx + wide > W - 6) { anchor = "end"; lx = W - 6 - s.x; ly = r + 12; }
        else if (anchor === "middle") lx = Math.max(wide / 2 + 6, Math.min(W - wide / 2 - 6, s.x)) - s.x;
        g.append(label("ag-leaf-name", [l.title], lx, ly, anchor));
      }
      g.addEventListener("mouseenter", () => hover(s));
      if (s.kind === "core" || s.kind === "part" || s.kind === "center") {
        g.addEventListener("mouseenter", () => spin(g));
        g.addEventListener("click", () => spin(g));
        g.addEventListener("focus", () => spin(g));
      }
      g.addEventListener("mouseleave", () => hover(null));
      g.addEventListener("focus", () => hover(s));
      g.addEventListener("blur", () => hover(null));
      g.addEventListener("click", (e) => { e.stopPropagation(); select(s); });
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(s); } });
      return g;
    }
    // A model the team trained on Kaggle (D-240: P1 to P7, M1, M2) carries its name in gold beside its circle.
    function tags(layer) {
      for (const s of spots) {
        if ((s.kind !== "module" && s.kind !== "leaf") || !s.node.model) continue;
        const r = radius(s);
        const t = label("ag-tag", [s.node.model], s.x + r * 0.8 + 2, s.y - r * 0.8 - 2, "start");
        t.setAttribute("aria-hidden", "true");
        t.dataset.id = s.id;
        layer.appendChild(t);
      }
    }
    // The scene drawn: its lines, its circles with their names, the gold tags, and the electricity along the lines.
    function paint() {
      scene.textContent = "";
      const spot = at();
      const edgeLayer = sv("g"), nodeLayer = sv("g"), tagLayer = sv("g");
      scene.append(edgeLayer, nodeLayer, tagLayer);
      const paths = [];
      for (const l of links) {
        const a = spot[l.from], b = spot[l.to];
        if (!a || !b) continue;
        const path = sv("path");
        path.setAttribute("class", `ag-edge ${l.kind}`);
        path.setAttribute("d", curve(a, b, l.kind === "flow" ? 0.2 : 0.06, l.kind === "flow" ? 6 : 0));
        if (l.kind === "flow") path.setAttribute("marker-end", "url(#ag-arrow-map)");
        path.dataset.s = l.from;
        path.dataset.t = l.to;
        edgeLayer.appendChild(path);
        paths.push(path);
      }
      for (const s of spots) nodeLayer.appendChild(drawSpot(s));
      tags(tagLayer);
      applyClasses();
      waiting = paths.filter((p) => !p.classList.contains("leaf"));
      if (!busy) run(waiting); // while a part comes forward, its lines get their current when it has arrived
    }
    // ---- Electricity on the lines (D-260), as on the opening screen (js/intro.js) but finer: now and then a spark crawls
    // along a line, toward the Guardian and from part to part, a white-gold head with a short crackling trail that
    // strays a little from the line and changes every frame, now and then a small fork, a flash where it reaches the
    // circle, and a few embers; golden, sometimes a hotter orange-red. Painted on a canvas over the map, only the
    // sparks running at that moment; none when the person asked for less motion, none while the map zooms, and while
    // the pointer is on a circle only the lines joined to it carry current. ----
    const SPEED = 130; // px per second a spark crawls, slowly enough to follow by eye
    const TAIL = 64; // px of crackling trail behind its head
    const FLASH = 380; // ms a circle shines after its spark arrives
    const CRACKLE = 1.7; // px the arc strays from the line at most, near the head
    const PALETTES = {
      gold: { glow: "255, 158, 48", core: "255, 238, 205", arc: "255, 198, 112", head: "255, 251, 238" },
      ember: { glow: "255, 96, 36", core: "255, 218, 176", arc: "255, 146, 70", head: "255, 240, 214" },
    };
    const palette = () => (Math.random() < 0.35 ? PALETTES.ember : PALETTES.gold);
    let wires = [], embers = [], current = 0, lastTick = 0, waiting = [];
    // A line as the canvas reads it: points every 3 px along the drawn path, and the distance along it to each.
    function wireOf(path) {
      const length = path.getTotalLength();
      const n = Math.max(2, Math.ceil(length / 3));
      const points = [], along = [];
      for (let i = 0; i <= n; i++) {
        const pt = path.getPointAtLength((length * i) / n);
        points.push([pt.x, pt.y]);
        along.push((length * i) / n);
      }
      const now = performance.now();
      return { points, along, px: length, s: path.dataset.s, t: path.dataset.t, run: ((length + TAIL) / SPEED) * 1000,
        next: now + 300 + Math.random() * 2600, pal: palette() };
    }
    function pointAt(w, d) {
      const { points, along } = w;
      let i = 1;
      while (i < along.length - 1 && along[i] < d) i++;
      const span = along[i] - along[i - 1] || 1, k = Math.min(1, Math.max(0, (d - along[i - 1]) / span));
      return [points[i - 1][0] + (points[i][0] - points[i - 1][0]) * k, points[i - 1][1] + (points[i][1] - points[i - 1][1]) * k];
    }
    // Points every 4 px from a to b, each with the line's normal there and how near the head it is (0 to 1).
    function samplesOf(w, a, b) {
      const out = [], n = Math.max(2, Math.ceil((b - a) / 4));
      for (let i = 0; i <= n; i++) {
        const d = a + ((b - a) * i) / n;
        const [x, y] = pointAt(w, d), [x0, y0] = pointAt(w, Math.max(0, d - 1.5)), [x1, y1] = pointAt(w, Math.min(w.px, d + 1.5));
        const len = Math.hypot(x1 - x0, y1 - y0) || 1;
        out.push([x, y, -(y1 - y0) / len, (x1 - x0) / len, i / n]);
      }
      return out;
    }
    function trace(ctx, pts, stray) {
      ctx.beginPath();
      pts.forEach(([x, y, nx, ny, near], i) => {
        const off = i === 0 || i === pts.length - 1 ? 0 : (Math.random() * 2 - 1) * stray * (0.25 + 0.75 * near);
        if (i) ctx.lineTo(x + nx * off, y + ny * off);
        else ctx.moveTo(x + nx * off, y + ny * off);
      });
    }
    function glowAt(ctx, x, y, radius, light, pal) {
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      const glow = ctx.createRadialGradient(x, y, 0, x, y, radius);
      glow.addColorStop(0, `rgba(${pal.head}, ${(0.95 * light).toFixed(3)})`);
      glow.addColorStop(0.18, `rgba(${pal.arc}, ${(0.7 * light).toFixed(3)})`);
      glow.addColorStop(0.45, `rgba(${pal.glow}, ${(0.28 * light).toFixed(3)})`);
      glow.addColorStop(1, `rgba(${pal.glow}, 0)`);
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
    function throwEmbers(x, y, count) {
      for (let i = 0; i < count && embers.length < 160; i++) {
        const a = Math.random() * Math.PI * 2, v = 0.015 + Math.random() * 0.05;
        embers.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 0.008, life: 0, max: 300 + Math.random() * 420, size: 0.4 + Math.random() * 0.9, heat: Math.random() });
      }
    }
    // One spark at distance front along a line: the line lit behind it, two crackling arcs, now and then a fork, the head.
    function sparkOn(ctx, w, front, light) {
      if (front - TAIL >= w.px) return;
      const head = Math.min(front, w.px), tail = Math.max(0, front - TAIL);
      const [hx, hy] = pointAt(w, head), [tx, ty] = pointAt(w, tail);
      const fading = (alpha, rgb) => {
        const grad = ctx.createLinearGradient(tx, ty, hx, hy);
        grad.addColorStop(0, `rgba(${rgb}, 0)`);
        grad.addColorStop(0.65, `rgba(${rgb}, ${(alpha * 0.45 * light).toFixed(3)})`);
        grad.addColorStop(1, `rgba(${rgb}, ${(alpha * light).toFixed(3)})`);
        return grad;
      };
      const pts = samplesOf(w, tail, head);
      trace(ctx, pts, 0);
      ctx.strokeStyle = fading(0.14, w.pal.glow);
      ctx.lineWidth = 5;
      ctx.stroke();
      ctx.strokeStyle = fading(0.38, w.pal.glow);
      ctx.lineWidth = 2.2;
      ctx.stroke();
      trace(ctx, pts, CRACKLE);
      ctx.strokeStyle = fading(0.9, w.pal.core);
      ctx.lineWidth = 0.9;
      ctx.stroke();
      trace(ctx, pts, CRACKLE * 0.7);
      ctx.strokeStyle = fading(0.6, w.pal.arc);
      ctx.lineWidth = 0.6;
      ctx.stroke();
      if (Math.random() < 0.22 && pts.length > 4) {
        // a small fork jumping off the line near the head
        const [x, y, nx, ny] = pts[Math.floor(pts.length * (0.6 + Math.random() * 0.35))];
        const side = Math.random() < 0.5 ? -1 : 1;
        let px = x, py = y;
        ctx.beginPath();
        ctx.moveTo(px, py);
        for (let k = 0; k < 3; k++) {
          px += nx * side * (2.5 + Math.random() * 3) + (Math.random() * 2 - 1) * 2;
          py += ny * side * (2.5 + Math.random() * 3) + (Math.random() * 2 - 1) * 2;
          ctx.lineTo(px, py);
        }
        ctx.strokeStyle = `rgba(${w.pal.glow}, ${(0.6 * light).toFixed(3)})`;
        ctx.lineWidth = 0.7;
        ctx.stroke();
      }
      if (front < w.px) {
        glowAt(ctx, hx, hy, 8 + Math.random() * 4, light, w.pal);
        if (Math.random() < 0.5) throwEmbers(hx, hy, 1);
      }
    }
    function arrive(ctx, w, k, light) {
      // the circle it reaches flashes, throws a few embers, then dims (k from 1 to 0)
      const [x, y] = pointAt(w, w.px);
      if (k > 0.92) throwEmbers(x, y, 2);
      glowAt(ctx, x, y, 6 + 6 * k, light * k, w.pal);
    }
    function glowEmbers(ctx, dt) {
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      for (let i = embers.length - 1; i >= 0; i--) {
        const e = embers[i];
        e.life += dt;
        if (e.life > e.max) { embers.splice(i, 1); continue; }
        e.x += e.vx * dt;
        e.y += e.vy * dt;
        e.vx *= 0.985;
        e.vy = e.vy * 0.985 + 0.0001 * dt;
        const k = 1 - e.life / e.max;
        ctx.fillStyle = `rgba(255, ${Math.round(96 + 130 * e.heat * k)}, ${Math.round(28 + 70 * e.heat * k)}, ${(0.85 * k).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(e.x, e.y, e.size * (0.6 + 0.4 * k), 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
    function run(paths) {
      cancelAnimationFrame(current);
      embers = [];
      wires = reduced ? [] : paths.map(wireOf);
      const ctx = lit.getContext("2d");
      if (!ctx) return;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.clearRect(0, 0, W, H);
      if (!wires.length) return;
      lastTick = performance.now();
      const step = (now) => {
        if (!box.isConnected || page?.hidden) return;
        const dt = Math.min(50, now - lastTick);
        lastTick = now;
        ctx.clearRect(0, 0, W, H);
        if (!busy) {
          const focus = hovered || selected;
          for (const w of wires) {
            const since = now - w.next;
            if (since < 0) continue;
            if (since > w.run + FLASH) { w.next = now + 900 + Math.random() * 3400; w.pal = palette(); continue; }
            if (focus && w.s !== focus.id && w.t !== focus.id) continue;
            const front = (since / w.run) * (w.px + TAIL), light = 0.72 + Math.random() * 0.28;
            sparkOn(ctx, w, front, light);
            const reached = w.run * (w.px / (w.px + TAIL));
            if (since >= reached) arrive(ctx, w, Math.max(0, 1 - (since - reached) / FLASH), light);
          }
          glowEmbers(ctx, dt);
        }
        current = requestAnimationFrame(step);
      };
      current = requestAnimationFrame(step);
    }
    // The circle the pointer is on and those joined to it stay lit, the rest dim.
    function applyClasses() {
      const focus = hovered || selected;
      const near = new Set(focus ? [focus.id] : []);
      if (focus) for (const l of links) { if (l.from === focus.id) near.add(l.to); if (l.to === focus.id) near.add(l.from); }
      scene.querySelectorAll(".ag-spot, .ag-tag[data-id]").forEach((g) => {
        g.classList.toggle("hot", !!focus && g.dataset.id === focus.id);
        g.classList.toggle("dim", !!focus && !near.has(g.dataset.id));
      });
      scene.querySelectorAll(".ag-edge").forEach((p) => {
        const on = !!focus && (p.dataset.s === focus.id || p.dataset.t === focus.id);
        p.classList.toggle("hot", on);
        p.classList.toggle("dim", !!focus && !on);
      });
    }
    const roleOf = (n) => tr(n.type === "root" ? "html.ag.core" : n.type === "hub" ? "html.ag.module" : "html.ag.function");
    // The panel's words for what the pointer is on: what it is, its name, its file, what it does, and what a click does.
    function sideHTML(s) {
      const row = (cls, text, dir = "auto") => (text ? `<p class="${cls}" dir="${dir}">${esc(text)}</p>` : "");
      if (s.kind === "part" || s.kind === "center") {
        const p = s.part, models = modelsOf(p);
        return row("ag-side-role", tr("html.ag.count", { m: modulesOf(p).length, f: functionsOf(p) }))
          + `<h4 class="ag-side-title" dir="auto">${esc(tr(`html.ag.part.${p.key}.t`))}</h4>`
          + (s.kind === "center" ? row("ag-side-file", fileOf(p.src), "ltr") : "")
          + row("ag-side-text", tr(`html.ag.part.${p.key}.s`))
          + (models.length ? row("ag-side-gold", `${models.join(" · ")} · ${tr("html.ag.trained")}`) : "")
          + row("ag-side-hint", tr(s.kind === "part" ? "html.ag.side.open" : "html.ag.side.code"));
      }
      const n = s.node;
      const skill = s.kind === "module" && part?.skills ? tr(`html.ag.skill.${n.id}`) : "";
      const io = n.in || n.out
        ? `<p class="ag-side-io" dir="ltr"><b class="in">${esc(tr("html.ag.in"))}</b> ${esc((n.in || ["—"]).join(", "))}<br><b class="out">${esc(tr("html.ag.out"))}</b> ${esc((n.out || ["—"]).join(", "))}</p>`
        : "";
      return row("ag-side-role", roleOf(n) + (n.model ? ` · ${n.model}` : ""))
        + `<h4 class="ag-side-title" dir="auto">${esc(s.kind === "core" ? "Truth Guardian" : skill || n.title)}</h4>`
        + row("ag-side-file", n.src ? `${skill ? `${n.title} · ` : ""}${fileOf(n.src)}` : n.title, "ltr")
        + row("ag-side-text", tr(`html.ag.${n.id}`)) + io
        + (n.model ? row("ag-side-gold", `${n.model} · ${tr("html.ag.trained")}`) : "")
        + row("ag-side-hint", tr("html.ag.side.code"));
    }
    // Opens softly beside the map's card, on the side of the circle (the centre's on the right), level with it; where
    // the page has no room on either side, over the map's foot. It fades when the pointer leaves; the next circle
    // takes it over.
    let fading = 0;
    function tell(s) {
      clearTimeout(fading);
      if (!s || busy) { fading = setTimeout(() => side.classList.remove("on"), s ? 0 : 90); return; }
      side.innerHTML = sideHTML(s);
      side.dir = window.TG?.dir ? window.TG.dir(window.TG.lang) : "auto";
      const card = (box.closest(".ag-section") || box).getBoundingClientRect(), map = box.getBoundingClientRect();
      const width = 290, gap = 18;
      const room = { left: card.left - gap, right: window.innerWidth - card.right - gap };
      const other = { left: "right", right: "left" };
      let place = s.x < cx - 2 ? "left" : "right";
      if (room[place] < width + 8) place = room[other[place]] >= width + 8 ? other[place] : "inside";
      side.style.width = `${place === "inside" ? map.width - 24 : width}px`;
      const h = side.offsetHeight;
      const y = map.top + (s.y / H) * map.height;
      const top = place === "inside" ? map.bottom - h - 40 : Math.max(map.top, Math.min(map.bottom - h, y - h / 2));
      side.style.left = `${Math.round(place === "left" ? card.left - gap - width : place === "right" ? card.right + gap : map.left + 12)}px`;
      side.style.top = `${Math.round(top)}px`;
      side.dataset.side = place;
      side.classList.add("on");
    }
    window.addEventListener("scroll", () => tell(null), { passive: true });
    function hover(s) {
      hovered = s;
      tell(s);
      applyClasses();
    }
    // A part comes forward; a part's centre opens the code that runs that part (D-259); a module, a function or the
    // Guardian opens its code in the window over the page, and stays lit until the window closes.
    function select(s) {
      if (busy) return;
      tell(null);
      if (s.kind === "part") return zoomTo(s.part);
      const n = s.kind === "center"
        ? { id: "", type: "root", title: tr(`html.ag.part.${s.part.key}.t`), src: s.part.src, in: s.part.in, out: s.part.out, desc: tr(`html.ag.part.${s.part.key}.s`) }
        : s.node;
      selected = s;
      applyClasses();
      showNode(n, () => { selected = null; applyClasses(); });
    }
    // A part comes forward slowly (D-259): the map grows toward its circle and fades while the part grows out of that
    // circle to fill the map; back, the part shrinks into its circle as the map comes back around it.
    const ZOOM_IN = 1300, ZOOM_OUT = 1050, CLOSE = 2.8;
    // An emblem turns softly round its own upright axis, as a coin turns, when the pointer comes onto it or it is
    // clicked (D-261); once at a time.
    function spin(g) {
      const e = g.querySelector(".ag-emblem");
      if (!e || reduced || e.classList.contains("spin")) return;
      e.classList.add("spin");
      e.addEventListener("animationend", () => e.classList.remove("spin"), { once: true });
    }
    // The corner button's middle, where the map explaining itself grows from and goes back into.
    const corner = () => ({ x: metaBtn.offsetLeft + metaBtn.offsetWidth / 2, y: metaBtn.offsetTop + metaBtn.offsetHeight / 2 });
    function settle(old) {
      old.remove();
      scene.removeAttribute("transform");
      scene.removeAttribute("opacity");
      busy = false;
      run(waiting);
    }
    // The scene's point (ox, oy) drawn at (x, y), the scene z times its size.
    function move(g, x, y, ox, oy, z, opacity) {
      g.setAttribute("transform", `translate(${(x - ox * z).toFixed(1)},${(y - oy * z).toFixed(1)}) scale(${z.toFixed(4)})`);
      g.setAttribute("opacity", Math.max(0, Math.min(1, opacity)).toFixed(3));
    }
    function zoomTo(p) {
      if (busy || part === p) return;
      window.TGLog?.log("architecture", "part opened", p.key);
      hover(null);
      const from = !part && (spots.find((s) => s.part === p) || (p.hidden && !metaBtn.hidden ? corner() : null));
      if (reduced || !from) { part = p; return render(); }
      const close = p.hidden ? 1.5 : CLOSE; // toward the corner the map only grows a little as it fades
      busy = true;
      const old = scene;
      old.style.pointerEvents = "none";
      scene = sv("g");
      svg.appendChild(scene);
      part = p;
      render();
      const small = radius({ kind: "part" }) / Math.max(120, Math.min(W, H) * 0.42);
      tween(ZOOM_IN, (e) => {
        const x = from.x + (cx - from.x) * e, y = from.y + (cy - from.y) * e;
        move(old, x, y, from.x, from.y, 1 + (close - 1) * e, 1 - e * 1.35);
        move(scene, x, y, cx, cy, small + (1 - small) * e, e * 1.6);
      }, () => settle(old));
    }
    function back() {
      if (busy || !part) return;
      const was = part;
      hover(null);
      if (reduced) { part = null; return render(); }
      busy = true;
      const old = scene, partX = cx, partY = cy;
      old.style.pointerEvents = "none";
      scene = sv("g");
      svg.insertBefore(scene, old);
      part = null;
      render();
      const to = spots.find((s) => s.part === was) || (was.hidden ? corner() : { x: cx, y: cy });
      const close = was.hidden ? 1.5 : CLOSE;
      const small = radius({ kind: "part" }) / Math.max(120, Math.min(W, H) * 0.42);
      tween(ZOOM_OUT, (e) => {
        const f = 1 - e;
        move(old, partX + (to.x - partX) * e, partY + (to.y - partY) * e, partX, partY, 1 - (1 - small) * e, 1 - e * 1.5);
        move(scene, to.x + (cx - to.x) * f, to.y + (cy - to.y) * f, to.x, to.y, 1 + (close - 1) * f, e * 1.4);
      }, () => settle(old));
    }
    function openMeta() {
      const meta = PARTS.find((p) => p.key === "meta");
      if (meta) zoomTo(meta);
    }
    backBtn.addEventListener("click", back);
    metaBtn.addEventListener("click", openMeta);
    box.addEventListener("keydown", (e) => { if (e.key === "Escape" && part && !document.getElementById("code-dialog")?.open) { e.preventDefault(); back(); } });

    // The words of the map in the page's language: its title, the buttons and the legend.
    function words() {
      const title = part ? `html.ag.part.${part.key}.t` : "html.ag.map.t";
      head.innerHTML = `<b dir="auto">${esc(tr(title))}</b>`;
      // Back to the whole map: an arrow before a part's title (D-259), its name on hover.
      backBtn.hidden = !part;
      backBtn.title = tr("html.ag.back");
      backBtn.setAttribute("aria-label", tr("html.ag.back"));
      backBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>';
      // The map's own map: a small round button in the corner, its name on hover, so the title keeps its line.
      metaBtn.hidden = !!part;
      metaBtn.title = tr("html.ag.metaBtn");
      metaBtn.setAttribute("aria-label", tr("html.ag.metaBtn"));
      metaBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 8l-4 4 4 4M15 8l4 4-4 4"/></svg>';
      const trained = `<span><i class="ag-dot trained"></i>${esc(tr("html.ag.trained"))}</span>`;
      legend.innerHTML = part
        ? `<span><i class="ag-dot hub"></i>${esc(tr("html.ag.module"))}</span><span><i class="ag-dot leaf"></i>${esc(tr("html.ag.function"))}</span>${trained}<span class="ag-hint">${esc(tr("html.ag.hintPart"))}</span>`
        : `${trained}<span class="ag-hint">${esc(tr("html.ag.hintMap"))}</span>`;
      svg.setAttribute("aria-label", tr(title));
    }
    function render() {
      measure();
      words(); // first: the band the circles take is what the title and the legend leave
      layout();
      paint();
    }
    // As tall as the screen leaves under the banner, so the whole map shows when the page opens (D-258); its width
    // follows, upright. A narrow screen keeps the stylesheet's height and scrolls.
    function fitHeight() {
      if (window.innerWidth <= 900) { box.style.height = ""; return; }
      const top = box.getBoundingClientRect().top + window.scrollY;
      box.style.height = `${Math.round(Math.max(460, Math.min(980, window.innerHeight - top - 24)))}px`;
    }
    function start() {
      if (!box.isConnected || page?.hidden) return;
      fitHeight();
      if (!box.clientWidth) return; // not laid out yet: the size observer starts it
      started = true;
      render();
    }
    new ResizeObserver(() => { if (box.clientWidth && !busy) start(); }).observe(box);
    let sizing = 0;
    window.addEventListener("resize", () => { cancelAnimationFrame(sizing); sizing = requestAnimationFrame(() => { if (!busy) start(); }); });
    return { start, words: () => started && start(), show: (key) => { const p = PARTS.find((q) => q.key === key); if (p) zoomTo(p); else back(); }, box };
  }

  // The map starts when its page is first shown (its size is known only then); the tour opens its parts.
  let map = null;
  const page = stack.closest(".page");
  const begin = () => {
    if (page?.hidden) document.querySelectorAll(".ag-side.on").forEach((panel) => panel.classList.remove("on"));
    if (!page || page.hidden) return;
    requestAnimationFrame(() => { if (!map) map = makeGraph(stack); map.start(); });
  };
  if (page) new MutationObserver(begin).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  begin();
  if (window.TG) window.TG.onLang(() => map?.words());
  window.TGArchMap = { show: (key) => { if (!map) map = makeGraph(stack); map.start(); map.show(key); } };

  // ---- The window over the page (D-207, D-208): a graph node or a stage's function button opens it with the node's
  // role, what it does, its inputs and outputs and its whole code. While it is open the page behind it is locked (see
  // style.css): the wheel and the scroll bar move only what is in the window. ----
  const dialog = document.getElementById("code-dialog");
  const nodeBySrc = {};
  for (const graph of Object.values(DATA)) for (const n of graph.nodes) if (n.src && !nodeBySrc[n.src]) nodeBySrc[n.src] = n;
  let onClosed = null;
  function closeCode() {
    if (!dialog?.open || dialog.classList.contains("closing")) return;
    const done = () => { dialog.close(); dialog.classList.remove("closing"); onClosed?.(); onClosed = null; };
    if (reduced) return done();
    dialog.classList.add("closing");
    setTimeout(done, 320);
  }
  const fileOf = (src) => `src/truth_guardian/${src.split(":")[0]}`.replace("src/truth_guardian/js/", "src/truth_guardian/web/static_html/js/");
  const roleName = (n) => tr(n.type === "root" ? "html.ag.core" : n.type === "hub" ? "html.ag.module" : "html.ag.function");
  function showNode(n, closed) {
    if (!dialog) return;
    const q = (s) => dialog.querySelector(s);
    q(".code-dialog-title").textContent = n.title;
    q(".code-dialog-role").textContent = roleName(n) + (n.model ? ` · ${n.model} · ${tr("html.ag.trained")}` : "");
    q(".code-dialog-desc").textContent = n.desc || tr(`html.ag.${n.id}`);
    q(".code-io-h.in").textContent = tr("html.ag.in");
    q(".code-io-h.out").textContent = tr("html.ag.out");
    q("[data-in]").innerHTML = (n.in || ["—"]).map((x) => `<li>${esc(x)}</li>`).join("");
    q("[data-out]").innerHTML = (n.out || ["—"]).map((x) => `<li>${esc(x)}</li>`).join("");
    q(".code-dialog-io").hidden = false;
    q(".code-dialog-desc").hidden = false;
    q(".code-dialog-h").textContent = tr("html.ag.code");
    q(".ag-file").textContent = n.src ? fileOf(n.src) : "";
    q("code").innerHTML = colorize(codeOf(n), langOf(n.src));
    onClosed = closed || null;
    window.TGLog?.log("architecture", "code opened", n.src || n.title);
    if (!dialog.open) dialog.showModal();
    q(".code-dialog-body").scrollTop = 0;
    q(".ag-code").scrollTop = 0;
  }
  function openCode(key) {
    const known = nodeBySrc[key];
    if (known) return showNode(known);
    const name = key.split(":")[1];
    showNode({ id: "", type: "leaf", title: /^[A-Z]/.test(name) ? name : `${name}()`, src: key });
    dialog.querySelector(".code-dialog-desc").hidden = true;
    dialog.querySelector(".code-dialog-io").hidden = true;
  }
  if (dialog) {
    dialog.querySelector(".dialog-x").addEventListener("click", closeCode);
    dialog.addEventListener("click", (e) => { if (e.target === dialog) closeCode(); });
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); closeCode(); });
    // While the window is open the wheel moves only the window (D-242): anywhere over it, over its code too, or over
    // the dimmed page around it; the page behind stays where it was (style.css locks it) until the window closes with
    // its X, Escape or a click outside it. A sideways turn (or Shift) still moves a long code line sideways.
    const body = dialog.querySelector(".code-dialog-body");
    dialog.addEventListener("wheel", (e) => {
      if (!body || e.ctrlKey || e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
      e.preventDefault();
      const unit = e.deltaMode === 1 ? 18 : e.deltaMode === 2 ? body.clientHeight : 1;
      body.scrollTop += e.deltaY * unit;
    }, { passive: false });
  }
  document.querySelectorAll(".arch-fn[data-src]").forEach((b) => b.addEventListener("click", () => openCode(b.dataset.src)));
})();
