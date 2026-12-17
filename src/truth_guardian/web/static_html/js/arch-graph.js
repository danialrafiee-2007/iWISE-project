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
  // The stage of the About page's How it works told beside the map (D-282), and the side of the map its card holds.
  let guideNow = null, guideSide = null;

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
    if (n.code) return n.code; // a row of what runs (D-265) with no file of its own: its functions' code, one after another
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
  const GUARDIAN = new Set(["input", "evidence", "detect", "verdict"]); // the parts Engine.check itself calls (D-290)
  const NODES = {};
  for (const graph of Object.values(DATA)) for (const n of graph.nodes) if (!NODES[n.id]) NODES[n.id] = n;
  const leavesOf = (id) => Object.values(NODES).filter((n) => n.type === "leaf" && n.group === id);
  const modulesOf = (part) => part.modules.map((id) => NODES[id]).filter(Boolean);
  const modelsOf = (part) => [...new Set(modulesOf(part).flatMap((m) => [m.model, ...leavesOf(m.id).map((l) => l.model)]).filter(Boolean))].sort();
  const functionsOf = (part) => modulesOf(part).reduce((sum, m) => sum + leavesOf(m.id).length, 0);
  // What a model was built from and its score on data it never saw (D-266), as what runs in each part says it
  // (TG_ARCH_CHAIN's made): the map's panel and the code window show it beside the model's name too.
  // A row's words may be one line or several (D-305: every figure the About page gives, each on its model's or module's
  // row); the panel and the code window read them as one, the list as lines.
  const madeLines = (made) => (Array.isArray(made) ? made : made ? [made] : []);
  const MADE = Object.fromEntries(Object.values(window.TG_ARCH_CHAIN || {}).flat().filter((row) => row.made).map((row) => [row.node, madeLines(row.made).join(" · ")]));
  // D-295: a function that runs a model of its own (TG_WORDS_LITE, TG_CALC, TG_PROFILES, TG_LIAR, TG_CLAIMMAP) or one used
  // as it is (spaCy) carries its own words; a function calling a model of a module (TG1 in signals.py) takes that model's.
  const MADE_OF = {};
  for (const row of Object.values(window.TG_ARCH_CHAIN || {}).flat()) if (row.tag && row.made && !MADE_OF[row.tag]) MADE_OF[row.tag] = madeLines(row.made).join(" · ");
  for (const n of Object.values(NODES)) if (!MADE[n.id] && (n.made || MADE_OF[n.model])) MADE[n.id] = n.made || MADE_OF[n.model];
  // What a module is and the name it is known by, one for the map and the list (D-270): trained by the team on Kaggle,
  // a free online service, a model used as it is, or the team's own code; and its model's name where it has one.
  const ROWS = Object.values(window.TG_ARCH_CHAIN || {}).flat();
  const KIND = Object.fromEntries(ROWS.map((row) => [row.node, row.kind || "code"]));
  const NAME = Object.fromEntries(ROWS.filter((row) => row.name).map((row) => [row.node, row.name]));
  const KIND_WORDS = { online: "html.arch.online", used: "html.ag.ch.used", code: "html.ag.ch.code" };
  // Each part's colour, as the banner's key tells them (D-264): Online blue, a part with a model the team trained gold,
  // the rest green. Its ring, the light under its circles at the pointer, and inside it every circle's, are of it.
  const toneOf = (part) => (part.key === "online" ? "blue" : modelsOf(part).length ? "gold" : "green");
  // The light that rises from under a circle at the pointer: a soft glow and a ring going out from its edge.
  const glowOf = (r) => `<circle class="ag-halo" r="${(r * 2.1).toFixed(1)}"/><circle class="ag-ripple" r="${r.toFixed(1)}"/>`;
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
  // D-447: the map in the site's metal (css/metal.css, only while the metal is drawn): each circle a disc of dark emerald
  // steel lit from the top left, in a rim of its part's metal with a groove inside it; a module of emerald, a function of
  // copper. Gradients drawn once: nothing here moves, so the map costs no more in a frame than before.
  const RIMS = {
    green: ["#effff8", "#7fdcae", "#1f6b52", "#c4f3df", "#2a7d5e", "#0b3a2b"],
    gold: ["#fffaf0", "#f0cd86", "#9a6a12", "#ffe7b0", "#b07a1c", "#5e3d06"],
    blue: ["#ffffff", "#c3daf7", "#4b6f9e", "#e3efff", "#5b80b4", "#29446a"],
    silver: ["#ffffff", "#d3e3dc", "#4a6b60", "#f1f8f5", "#7a988d", "#2c4239"],
  };
  const stops = (colors, at) => colors.map((c, i) => `<stop offset="${at[i]}" stop-color="${c}"/>`).join("");
  const METAL_DEFS = Object.entries(RIMS).map(([key, c]) => `<linearGradient id="ag-rim-${key}" x1="0.15" y1="0" x2="0.85" y2="1">${stops(c, [0, 0.2, 0.46, 0.62, 0.8, 1])}</linearGradient>`).join("")
    + `<radialGradient id="ag-metal-face" cx="0.36" cy="0.24" r="0.85">${stops(["#3d8a70", "#18493c", "#0b2a23", "#051915"], [0, 0.34, 0.72, 1])}</radialGradient>`
    + `<linearGradient id="ag-metal-groove" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000000" stop-opacity="0.55"/><stop offset="0.5" stop-color="#000000" stop-opacity="0.08"/><stop offset="1" stop-color="#c9ffe0" stop-opacity="0.45"/></linearGradient>`
    + `<radialGradient id="ag-metal-module" cx="0.34" cy="0.26" r="0.8">${stops(["#e6fff4", "#8af5be", "#2fb36a", "#156b43", "#0a3d26"], [0, 0.16, 0.45, 0.78, 1])}</radialGradient>`
    + `<radialGradient id="ag-metal-leaf" cx="0.34" cy="0.26" r="0.8">${stops(["#fff6ee", "#ffe0bf", "#e8a060", "#a95a26", "#6e3412"], [0, 0.16, 0.45, 0.78, 1])}</radialGradient>`;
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
  // ---- Every circle's icon by what it does (D-263): a small set of signs, 24 by 24, stroked, as the parts' signs are;
  // a module's in white on its green, a function's in dark brown on its peach. ----
  const GLYPHS = {
    module: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5",
    fn: "M15 4c-3 0-4 2-4 5v9c0 2-1 3-3 3M8 10h7",
    pulse: "M3 12h4l2-5 4 10 2-5h6",
    globe: "M12 3a9 9 0 110 18 9 9 0 010-18zM3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18",
    route: "M6 20V10a4 4 0 014-4h8M15 3l3 3-3 3",
    calendar: "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5",
    person: "M12 11a4 4 0 100-8 4 4 0 000 8zM4 21c1-4 4-6 8-6s7 2 8 6",
    mic: "M12 4a3 3 0 013 3v4a3 3 0 01-6 0V7a3 3 0 013-3zM6 11a6 6 0 0012 0M12 17v3",
    wave: "M3 12h2M7 8v8M11 5v14M15 8v8M19 11v2",
    scan: "M4 8V5h3M17 5h3v3M20 16v3h-3M7 19H4v-3M7 10h10M7 14h7",
    eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6z",
    server: "M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01",
    search: "M11 4a7 7 0 110 14 7 7 0 010-14zM20 20l-4-4",
    merge: "M6 4v5c0 3 6 3 6 6v5M18 4v5c0 3-6 3-6 6",
    books: "M4 4h4v16H4zM10 4h4v16h-4zM16 5l4 1-3 14-4-1",
    text: "M4 6h16M4 10h16M4 14h10M4 18h7",
    scissors: "M6 9a3 3 0 100-6 3 3 0 000 6zM6 21a3 3 0 100-6 3 3 0 000 6zM8.5 7.5L20 18M8.5 16.5L20 6",
    dots: "M5 5h.01M12 5h.01M19 5h.01M5 12h.01M12 12h.01M19 12h.01M5 19h.01M12 19h.01M19 19h.01",
    anchor: "M12 8a2 2 0 100-4 2 2 0 000 4zM12 8v13M5 14a7 7 0 0014 0M9 11h6",
    link: "M10 14a4 4 0 006 0l3-3a4 4 0 00-6-6l-1 1M14 10a4 4 0 00-6 0l-3 3a4 4 0 006 6l1-1",
    marker: "M4 20h16M6 15l8-8 3 3-8 8H6v-3z",
    alert: "M12 3l10 18H2zM12 10v5M12 18h.01",
    document: "M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7",
    equals: "M5 9h14M5 15h14",
    persian: "M14 9a2 2 0 104 0 2 2 0 00-4 0M18 9c0 5-3 8-8 8H4M8 5h.01",
    rows: "M4 6h16M4 12h16M4 18h16",
    windows: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    short: "M5 12h8M17 8v8",
    gauge: "M4 16a8 8 0 0116 0M12 16l4-5M8 20h8",
    checklist: "M4 6l2 2 3-3M11 7h9M4 13l2 2 3-3M11 14h9M11 20h9",
    tag: "M3 12V4h8l10 10-8 8zM7 8h.01",
    scales: "M12 4v16M5 7h14M5 7l-3 6a3 3 0 006 0zM19 7l-3 6a3 3 0 006 0zM8 20h8",
    clock: "M12 3a9 9 0 110 18 9 9 0 010-18zM12 7v5l3 2",
    shield: "M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3zM9 12l2 2 4-4",
    sliders: "M4 7h10M18 7h2M4 17h4M12 17h8M14 5v4M8 15v4",
    split: "M4 12h8M12 12l7-6M12 12l7 6",
    ruler: "M3 17L17 3l4 4L7 21zM7 13l2 2M10 10l2 2M13 7l2 2",
    calculator: "M6 3h12v18H6zM9 7h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01",
    hash: "M9 4L7 20M17 4l-2 16M4 9h16M3 15h16",
    plusminus: "M12 4v8M8 8h8M8 18h8",
    swap: "M7 7h12l-3-3M17 17H5l3 3",
    flip: "M12 4v16M8 8l-4 4 4 4M16 8l4 4-4 4",
    quote: "M7 7h4v4c0 3-2 5-4 6M15 7h4v4c0 3-2 5-4 6",
    bolt: "M13 3L5 14h6l-1 7 8-11h-6l1-7z",
    handshake: "M3 12l4 4 8-8M11 16l1 1 8-8",
    letters: "M3 17l3-9 3 9M4 14h4M13 8v9M13 8h3a2 2 0 010 4h-3M13 12h4a2.5 2.5 0 010 5h-4",
    steps: "M4 19l4-6 4 3 4-8 4 4",
    list: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
    flow: "M4 5h5v4H4zM15 15h5v4h-5zM9 7h3a2 2 0 012 2v6a2 2 0 002 2",
    chart: "M5 20v-8M10 20V5M15 20v-5M19 20H3",
    report: "M6 3h12v18H6zM9 8h6M9 12h6M9 16h4",
    bulb: "M9 18h6M10 21h4M12 3a6 6 0 00-3 11v2h6v-2a6 6 0 00-3-11z",
    heal: "M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z",
    traffic: "M8 2h8v20H8zM12 6h.01M12 12h.01M12 18h.01",
    compass: "M12 3a9 9 0 110 18 9 9 0 010-18zM15 9l-2 4-4 2 2-4z",
    target: "M12 3a9 9 0 110 18 9 9 0 010-18zM12 7a5 5 0 110 10 5 5 0 010-10zM12 11a1 1 0 110 2 1 1 0 010-2z",
    wrench: "M15 4a4 4 0 00-4 5l-7 7 4 4 7-7a4 4 0 005-4l-2 2-3-1-1-3z",
    star: "M12 3l2.6 5.6 6 .6-4.5 4 1.3 6L12 16l-5.4 3.2 1.3-6-4.5-4 6-.6z",
    flask: "M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3M7 15h10",
    bug: "M8 8a4 4 0 018 0v6a4 4 0 01-8 0zM4 12h4M16 12h4M5 7l3 2M19 7l-3 2M5 18l3-2M19 18l-3-2",
    mask: "M3 8c3-2 6-2 9 0 3-2 6-2 9 0 0 6-3 9-6 9-2 0-3-2-3-3 0 1-1 3-3 3-3 0-6-3-6-9zM7 11h2M15 11h2",
    cloud: "M7 18a4 4 0 010-8 6 6 0 0111 2 3 3 0 011 6z",
    cap: "M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5",
    wiki: "M3 6l3 12 3-8 3 8 3-12M17 6l2 12 2-6",
    barcode: "M5 6v12M8 6v12M11 6v12M15 6v12M19 6v12",
    ear: "M8 9a4 4 0 118 0c0 3-3 4-3 7a3 3 0 01-6 0M11 9a1 1 0 112 0",
    idcard: "M3 6h18v12H3zM9 10a2 2 0 100 4 2 2 0 000-4zM14 10h4M14 14h4",
    chat: "M5 5h14v10H10l-5 4z",
    chatcheck: "M5 5h14v10H10l-5 4zM9 10l2 2 4-4",
    sun: "M12 8a4 4 0 110 8 4 4 0 010-8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2",
    pen: "M4 20l4-1 11-11-3-3L5 16zM14 6l3 3",
    repeat: "M17 2l3 3-3 3M4 11V9a4 4 0 014-4h12M7 22l-3-3 3-3M20 13v2a4 4 0 01-4 4H4",
    robot: "M5 9h14v10H5zM12 5v4M9 13h.01M15 13h.01M9 16h6M12 4h.01",
    history: "M3 12a9 9 0 103-6.7M3 4v4h4M12 7v5l3 2",
    refresh: "M20 11a8 8 0 10-2.3 5.7M20 4v7h-7",
    bookmark: "M6 3h12v18l-6-4-6 4z",
    code: "M9 8l-4 4 4 4M15 8l4 4-4 4",
    database: "M4 6c0-2 16-2 16 0v12c0 2-16 2-16 0zM4 6c0 2 16 2 16 0M4 12c0 2 16 2 16 0",
    palette: "M12 3a9 9 0 100 18c1 0 2-1 1-2-1-2 0-3 2-3h3a3 3 0 003-3c0-6-4-10-9-10zM7 12h.01M9 8h.01M14 7h.01",
    grid: "M4 4h16v16H4zM4 12h16M12 4v16",
    circle: "M12 3a9 9 0 110 18 9 9 0 010-18zM12 12h9",
    brush: "M4 20c2 0 4-1 4-3a2 2 0 10-4 0M9 15L20 4",
    pointer: "M5 3l14 7-6 2-2 6z",
    zoom: "M11 4a7 7 0 110 14 7 7 0 010-14zM20 20l-4-4M11 8v6M8 11h6",
    back: "M19 12H5M11 6l-6 6 6 6",
  };
  // Which sign each circle carries, by what it does; any other takes the module's or the function's sign.
  const ICON_OF = {
    m0: "pulse", g_lang: "globe", g_detect: "globe", g_route: "route", i_dates: "calendar", i_names: "person",
    m_sp: "mic", m_tr: "wave", m_dec: "wave", m_ocr: "scan", m_rt: "text", m_sw: "scan", m_bs: "zoom", m_pages: "document", m_scan: "scan",
    m_vis: "eye", m_desc: "eye", m_srv: "server",
    g_ret: "search", g_rrf: "merge", g_bm25: "text", a_lib: "books", a_library: "books", a_fuse: "merge", e_words: "text",
    a_chunks: "scissors", a_pass: "scissors", m_ml: "globe", m_rank: "search", m_judge: "scales",
    e_enc: "anchor", e_evid: "anchor", e_encode: "dots", e_premises: "link",
    t_p1: "marker", t_p1det: "marker", t_p1sus: "alert", t_p4: "document", t_p4reads: "search", t_p4tok: "text", t_p4suit: "checklist",
    t_p4words: "marker", t_p3: "equals", t_p3risk: "gauge", t_p3sig: "equals", t_p2: "persian", t_p2rows: "rows",
    t_p2win: "windows", t_p6: "short", t_p6app: "checklist", t_p6risk: "gauge", t_p6on: "ruler",
    t_p7: "tag", t_p7kinds: "tag", t_p7near: "search", t_p7suit: "checklist", t_p7label: "tag",
    d_p5: "robot", d_judge: "scales", d_stale: "clock", g_sig: "sliders", g_hhem: "shield", g_detsig: "marker",
    g_p3: "equals", g_p4: "document", d_nli: "split", d_nlim: "split", d_nlirows: "rows", d_hhemm: "shield", d_hhemsc: "gauge", d_rules: "ruler", d_calc: "calculator", d_values: "hash", d_mismatch: "swap", d_units: "ruler",
    d_polar: "plusminus", d_shift: "swap", d_flip: "flip", d_agree: "handshake", d_cite: "quote", d_omit: "checklist",
    d_conf: "bolt", g_sym: "letters", g_check: "checklist", g_unm: "alert", g_elsewhere: "search", g_multi: "globe", g_msig: "sliders",
    g_mnli: "split", g_trace: "steps", g_beside: "search", g_tr: "steps", g_live: "shield", t0: "list",
    g_fus: "merge", g_ens: "merge", g_platt: "gauge", g_whole: "text", g_pipe: "flow", g_an: "flow", g_contrib: "chart",
    g_apers: "persian", g_rep: "report", g_build: "report", g_conf: "gauge", g_exp: "bulb", g_expl: "bulb",
    g_split: "scissors", g_heal: "heal", g_healf: "heal", g_attr: "link", g_same: "equals", v_triage: "traffic", v_policy: "traffic",
    v_domain: "compass", v_help: "wrench", v_diag: "target", v_fix: "wrench", v_card: "star", v_test: "flask",
    v_perturb: "bug", v_liar: "mask",
    a_free: "cloud", a_af: "cloud", a_genf: "pen", a_src: "link", a_wiki: "wiki", a_wd: "barcode", a_tav: "search",
    a_wb: "chart", o_scholar: "cap", a_lab: "tag", a_st: "tag", a_je: "scales", a_sec: "eye", a_look: "eye",
    a_hear: "ear", a_agree: "handshake", a_seen: "eye", a_cs: "eye", a_fi: "search", o_self: "idcard", o_check: "idcard",
    a0: "chat", a_gen: "pen", a_local: "pen", a_rep: "repeat", a_check: "chatcheck", a_cw: "chatcheck", a_light: "sun",
    a_agent: "robot", a_run: "robot", a_parts: "document", a_asks: "grid", e_pages: "document", a_calc: "calculator", r_mem: "history", r_context: "history", r_said: "person",
    r_recall: "refresh", r_online: "cloud", r_again: "refresh", r_learn: "bookmark", r_keep: "bookmark", r_againl: "bookmark",
    x0: "code", x_data: "database", x_links: "link", x_code: "code", x_colors: "palette", x_sim: "grid", x_tick: "grid",
    x_rest: "circle", x_rad: "circle", x_draw: "brush", x_paint: "brush", x_tags: "tag", x_classes: "sun", x_act: "pointer",
    x_select: "pointer", x_hover: "pointer", x_drag: "zoom", x_zoom: "zoom", x_wheel: "back", x_meta: "code",
    i_sent: "scissors", a_docs: "document", a_media: "wave", t_p1lite: "marker", g_feat: "sliders", v_claimmap: "link", // D-290
    a_both: "handshake", a_askb: "chat", a_attach: "document", i_group: "rows", i_gread: "list", i_gmatch: "link", i_gstore: "database", i_gscore: "checklist", a_query: "cloud", a_docsrc: "books", a_comp: "scales",
    a_models: "list", e_ency: "wiki", e_wiki: "wiki", e_look: "search", e_near: "anchor", o_asks: "idcard",
    o_record: "idcard", a_me: "idcard", // D-347
  };
  // A circle's sign at a size, centred, with its shadow, as the shield's tick has.
  function sign(id, kind, size) {
    const d = GLYPHS[ICON_OF[id]] || GLYPHS[kind === "leaf" ? "fn" : "module"];
    return `<g class="ag-sign ${kind}" transform="translate(${-size / 2},${-size / 2}) scale(${size / 24})" fill="none" stroke-linecap="round" stroke-linejoin="round">
      <path class="ag-sign-shade" d="${d}" transform="translate(0.7 0.9)"/><path class="ag-sign-line" d="${d}"/></g>`;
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

  // ---- The current on the lines (D-260), one for the map and for what runs in each part under it (D-270): now and
  // then a spark crawls along a line from one circle or box to the next, a bright head with a short crackling trail
  // that strays a little from the line and changes every frame, now and then a small fork, a flash where it reaches
  // the circle or box, and a few embers; in the part's colour (gold, sometimes a hotter orange-red; green; blue). A
  // function's line carries a smaller spark that goes out to it and comes back, turn by turn. Under the pointer only
  // the lines of what it is on carry current, a little sooner and half again as fast. None with less motion asked for.
  const SPEED = 130; // px per second a spark crawls, slowly enough to follow by eye
  const TAIL = 64; // px of crackling trail behind its head
  const FLASH = 380; // ms a circle or box shines after its spark arrives
  const CRACKLE = 1.7; // px the arc strays from the line at most, near the head
  const SPARKS = {
    gold: [{ glow: "255, 158, 48", core: "255, 238, 205", arc: "255, 198, 112", head: "255, 251, 238" },
      { glow: "255, 96, 36", core: "255, 218, 176", arc: "255, 146, 70", head: "255, 240, 214" }],
    green: [{ glow: "57, 217, 138", core: "225, 255, 238", arc: "157, 255, 196", head: "245, 255, 249" },
      { glow: "40, 255, 160", core: "230, 255, 242", arc: "130, 255, 190", head: "248, 255, 251" }],
    blue: [{ glow: "90, 160, 255", core: "230, 242, 255", arc: "160, 205, 255", head: "245, 250, 255" },
      { glow: "70, 200, 255", core: "225, 248, 255", arc: "150, 225, 255", head: "245, 252, 255" }],
  };
  const sparkPalette = (tone) => { const set = SPARKS[tone] || SPARKS.gold; return Math.random() < 0.35 ? set[1] : set[0]; };
  // A line as the canvas reads it: points every 3 px along the drawn path, and the distance along it to each.
  function wireOf(path, extra) {
    const length = path.getTotalLength(), n = Math.max(2, Math.ceil(length / 3)), points = [], along = [];
    for (let i = 0; i <= n; i++) {
      const pt = path.getPointAtLength((length * i) / n);
      points.push([pt.x, pt.y]);
      along.push((length * i) / n);
    }
    const small = !!extra.small, ys = points.map((pt) => pt[1]);
    return { ...extra, small, points, along, out: points, back: [...points].reverse(), px: length, tail: small ? 26 : TAIL,
      size: small ? 0.6 : 1, speed: small ? 95 : SPEED, top: Math.min(...ys), bottom: Math.max(...ys), front: -1, arrived: 0,
      pal: sparkPalette(extra.tone), next: performance.now() + (small ? 600 + Math.random() * 5200 : 300 + Math.random() * 2600) };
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
  function throwEmbers(embers, x, y, count, pal) {
    for (let i = 0; i < count && embers.length < 160; i++) {
      const a = Math.random() * Math.PI * 2, v = 0.015 + Math.random() * 0.05;
      embers.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 0.008, life: 0, max: 300 + Math.random() * 420, size: 0.4 + Math.random() * 0.9, heat: Math.random(), pal });
    }
  }
  // One spark at distance front along a line: the line lit behind it, two crackling arcs, now and then a fork, the head.
  function sparkOn(ctx, w, front, light, embers) {
    if (front - w.tail >= w.px) return;
    const head = Math.min(front, w.px), tail = Math.max(0, front - w.tail);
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
    ctx.lineWidth = 5 * w.size;
    ctx.stroke();
    ctx.strokeStyle = fading(0.38, w.pal.glow);
    ctx.lineWidth = 2.2 * w.size;
    ctx.stroke();
    trace(ctx, pts, CRACKLE * w.size);
    ctx.strokeStyle = fading(0.9, w.pal.core);
    ctx.lineWidth = Math.max(0.6, 0.9 * w.size);
    ctx.stroke();
    trace(ctx, pts, CRACKLE * 0.7 * w.size);
    ctx.strokeStyle = fading(0.6, w.pal.arc);
    ctx.lineWidth = Math.max(0.45, 0.6 * w.size);
    ctx.stroke();
    if (!w.small && Math.random() < 0.22 && pts.length > 4) {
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
      glowAt(ctx, hx, hy, (8 + Math.random() * 4) * w.size, light, w.pal);
      if (Math.random() < (w.small ? 0.2 : 0.5)) throwEmbers(embers, hx, hy, 1, w.pal);
    }
  }
  function arrive(ctx, w, k, light, embers) {
    // the circle or box it reaches flashes, throws a few embers, then dims (k from 1 to 0)
    const [x, y] = pointAt(w, w.px);
    if (k > 0.92) throwEmbers(embers, x, y, w.small ? 1 : 2, w.pal);
    glowAt(ctx, x, y, (6 + 6 * k) * w.size, light * k, w.pal);
  }
  function glowEmbers(ctx, dt, embers) {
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
      const k = 1 - e.life / e.max, a = e.pal.glow.split(",").map(Number), b = e.pal.head.split(",").map(Number), t = e.heat * k;
      ctx.fillStyle = `rgba(${a.map((v, j) => Math.round(v + (b[j] - v) * t * 0.6)).join(", ")}, ${(0.85 * k).toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(e.x, e.y, e.size * (0.6 + 0.4 * k), 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }
  // One frame for a set of lines: each waits for its turn, crawls, enters what it reaches and rests. on(w): true when
  // the pointer is on what the line belongs to, null when it is on something else (the line then runs unseen), else
  // false; seen(w): whether the line is where the canvas is drawn.
  function currentFrame(ctx, wires, embers, now, dt, on, seen) {
    for (const w of wires) {
      const hot = on(w);
      if (w.front < 0) {
        if (now < w.next) continue;
        w.front = 0;
        w.arrived = 0;
        w.pal = sparkPalette(w.tone);
      }
      w.front += (dt / 1000) * w.speed * (hot ? 1.5 : 1);
      if (!w.arrived && w.front >= w.px) w.arrived = now;
      if (w.arrived && w.front >= w.px + w.tail && now - w.arrived > FLASH) {
        w.front = -1;
        w.next = now + (hot ? 400 + Math.random() * 900 : w.small ? 1400 + Math.random() * 4600 : 900 + Math.random() * 3400);
        if (w.small || w.both) w.points = w.points === w.out ? w.back : w.out; // there, then back
        continue;
      }
      if (hot === null || (seen && !seen(w))) continue;
      const light = 0.72 + Math.random() * 0.28;
      sparkOn(ctx, w, w.front, light, embers);
      if (w.arrived) arrive(ctx, w, Math.max(0, 1 - (now - w.arrived) / FLASH), light, embers);
    }
    glowEmbers(ctx, dt, embers);
  }
  // ---- Scrolling stays smooth (D-271): while the page scrolls, the current holds its last frame and the map's slow
  // turn, its breath and the rings of light pause (the page's class ag-scrolling); a map or a list out of sight draws
  // nothing and its turns pause (its class ag-unseen). ----
  // D-312: on every page (the title's shine and the banner's band too, style.css), and from the wheel's or finger's
  // first move, before the page has moved a step.
  let scrolling = 0;
  const scrolled = () => {
    if (!scrolling) document.documentElement.classList.add("ag-scrolling");
    clearTimeout(scrolling);
    scrolling = setTimeout(() => { scrolling = 0; document.documentElement.classList.remove("ag-scrolling"); }, 160);
  };
  for (const type of ["scroll", "wheel", "touchmove"]) window.addEventListener(type, scrolled, { passive: true });
  function watchSight(el, on) {
    if (!el || !("IntersectionObserver" in window)) return on(true);
    new IntersectionObserver((entries) => {
      const seen = entries[entries.length - 1].isIntersecting;
      el.classList.toggle("ag-unseen", !seen);
      on(seen);
    }).observe(el);
  }
  // Under the pointer, the lines of what it is on get their current soon.
  function hurry(wires, on) {
    const now = performance.now();
    for (const w of wires) if (on(w) && w.front < 0 && w.next > now + 400) w.next = now + Math.random() * 400;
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
      ${METAL_DEFS}
      <radialGradient id="ag-node-module" cx="0.35" cy="0.3" r="0.75"><stop offset="0" stop-color="#8af5be"/><stop offset="0.55" stop-color="#2fb36a"/><stop offset="1" stop-color="#156b43"/></radialGradient>
      <radialGradient id="ag-node-leaf" cx="0.35" cy="0.3" r="0.75"><stop offset="0" stop-color="#ffe0bf"/><stop offset="0.55" stop-color="#e8a060"/><stop offset="1" stop-color="#a95a26"/></radialGradient>
      ${[["green", "#39d98a"], ["gold", "#ffc46e"], ["blue", "#78b2ff"]].map(([tone, c]) => `<radialGradient id="ag-halo-${tone}"><stop offset="0.4" stop-color="${c}" stop-opacity="0.62"/><stop offset="0.68" stop-color="${c}" stop-opacity="0.2"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></radialGradient>`).join("")}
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
    let guided = new Set(); // the modules of the About page's stage, lit in gold (D-282)
    const at = () => Object.fromEntries(spots.map((s) => [s.id, s]));

    function measure() {
      W = box.clientWidth || 540;
      H = box.clientHeight || 860;
      cx = W / 2;
      cy = H * (part ? 0.47 : W < 420 ? 0.43 : 0.45);
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      const ratio = Math.min(2, window.TG?.sharp?.() || window.devicePixelRatio || 1);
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
      return { core: 46, part: 36, center: 48, module: 21, leaf: 11 }[s.kind] * (s.kind === "leaf" ? 1 : fit());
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
      const reach = radius({ kind: "module" }) + 70 * fit();
      const { mid, half } = band(reach + 14, reach + 22);
      cy = mid;
      spots.push({ id: "center", kind: "center", part, x: cx, y: cy });
      const modules = modulesOf(part);
      // A crowded part spreads wider (D-262) and turns half a step (D-266), so no name stands alone at the top or the
      // bottom with its neighbours' names closing in on it.
      const places = ring(modules.length, W * (modules.length > 9 ? 0.36 : 0.3), half, modules.length > 12 ? -90 + 180 / modules.length : -90);
      modules.forEach((m, i) => {
        const place = places[i];
        spots.push({ id: m.id, kind: "module", node: m, x: place.x, y: place.y, a: place.a });
        links.push({ from: "center", to: m.id, kind: "spoke" });
        const leaves = leavesOf(m.id);
        const spread = Math.min(0.62, 1.9 / Math.max(1, leaves.length));
        leaves.forEach((l, j) => {
          const b = place.a + (j - (leaves.length - 1) / 2) * spread;
          const d = (58 + 6 * Math.max(0, leaves.length - 3)) * fit(); // many functions fan out further, side by side
          spots.push({ id: l.id, kind: "leaf", node: l, x: place.x + Math.cos(b) * d, y: place.y + Math.sin(b) * d, a: b });
          links.push({ from: m.id, to: l.id, kind: "leaf" });
        });
      });
    }
    // A line from circle to circle, bent a little to one side, ending at their edges.
    function bow(a, b, bend, gap) {
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d;
      const x1 = a.x + ux * radius(a), y1 = a.y + uy * radius(a), x2 = b.x - ux * (radius(b) + gap), y2 = b.y - uy * (radius(b) + gap);
      return [x1, y1, (x1 + x2) / 2 - uy * d * bend, (y1 + y2) / 2 + ux * d * bend, x2, y2];
    }
    function curve(a, b, bend, gap) {
      const [x1, y1, mx, my, x2, y2] = bow(a, b, bend, gap);
      return `M${x1.toFixed(1)},${y1.toFixed(1)} Q${mx.toFixed(1)},${my.toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)}`;
    }
    // How a flow between two parts should bow (D-290): of a few bends either side, the one whose line crosses the fewest
    // words (each part's name, note, count and TG names, the Guardian's name) and circles, near the usual 0.2; the way
    // back between the same two parts takes the same bend, which puts it on the other side.
    function bendOf(l, a, b, boxes, rings, placed) {
      const back = placed[`${l.to}>${l.from}`];
      if (back !== undefined) return back;
      let best = 0.2, least = Infinity;
      for (const k of [0.2, -0.2, 0.28, -0.28, 0.13, -0.13, 0.38, -0.38, 0.5, -0.5]) {
        const [x1, y1, mx, my, x2, y2] = bow(a, b, k, 6);
        let cost = Math.abs(Math.abs(k) - 0.2);
        for (let t = 0.06; t < 0.95; t += 0.03) {
          const u = 1 - t, x = u * u * x1 + 2 * u * t * mx + t * t * x2, y = u * u * y1 + 2 * u * t * my + t * t * y2;
          if (x < 4 || x > W - 4 || y < 4 || y > H - 4) cost += 4;
          for (const [l0, t0, r0, b0] of boxes) if (x > l0 && x < r0 && y > t0 && y < b0) cost += 1;
          for (const [cx0, cy0, r] of rings) if (Math.hypot(x - cx0, y - cy0) < r) cost += 4;
        }
        if (cost < least - 0.001) { least = cost; best = k; }
      }
      return (placed[`${l.from}>${l.to}`] = best);
    }
    function drawSpot(s) {
      const g = sv("g");
      const r = radius(s);
      g.setAttribute("transform", `translate(${s.x.toFixed(1)},${s.y.toFixed(1)})`);
      g.setAttribute("tabindex", "0");
      g.dataset.id = s.id;
      if (s.kind === "core") {
        g.setAttribute("class", "ag-spot ag-core");
        g.innerHTML = `<circle class="ag-core-halo" r="${r * 2.2}"/><circle class="ag-core-dash" r="${r + 14}"/><circle class="ag-core-ring" r="${r + 4}"/><circle class="ag-node core" r="${r}"/><circle class="ag-groove" fill="none" r="${(r - 4.5).toFixed(1)}"/><g class="ag-emblem">${shield(r * 1.12)}</g>`;
        g.append(label("ag-core-name", ["Truth Guardian"], 0, r + 36), label("ag-core-sub", ["Engine.check()"], 0, r + 52));
      } else if (s.kind === "part" || s.kind === "center") {
        const models = modelsOf(s.part);
        g.setAttribute("class", `ag-spot ag-part tone-${toneOf(s.part)}${models.length ? " trained" : ""}${s.kind === "center" ? " centre" : ""}`);
        g.innerHTML = `${glowOf(r)}<circle class="ag-node part${s.kind === "center" ? " center" : ""}" r="${r}"/><circle class="ag-groove" fill="none" r="${(r - 4.5).toFixed(1)}"/><g class="ag-emblem">${emblem(s.part.key, r * 1.2)}</g>`;
        const [name, more] = lines(tr(`html.ag.part.${s.part.key}.t`), 18);
        const below = r + 18;
        const small = W < 420; // a narrow map: the name and the count only
        g.append(label("ag-part-name", [name], 0, below));
        if (!small) g.append(label("ag-part-note", lines(more || "", 26), 0, below + 15, "middle", 13));
        const rows = (more && !small ? lines(more, 26).length : 0) + 1;
        g.append(label("ag-part-count", [tr("html.ag.count", { m: modulesOf(s.part).length, f: functionsOf(s.part) })], 0, below + 4 + rows * 14));
        // Its TG names in rows of a few, stacked up from the circle (D-290: Detection holds eleven).
        if (models.length) {
          const rows = models.reduce((all, n) => {
            const last = all[all.length - 1];
            if (last && `${last} · ${n}`.length <= 34) all[all.length - 1] = `${last} · ${n}`;
            else all.push(n);
            return all;
          }, []);
          g.append(label("ag-tag", rows, 0, -r - 9 - (rows.length - 1) * 13, "middle", 13));
        }
      } else if (s.kind === "module") {
        const m = s.node;
        const kind = m.model || KIND[m.id] === "trained" ? "trained" : KIND[m.id] || "code";
        g.setAttribute("class", `ag-spot ag-module kind-${kind}${kind === "trained" ? " trained" : ""}`);
        g.innerHTML = `${glowOf(r)}<circle class="ag-node hub kind-${kind}${kind === "trained" ? " trained" : ""}" r="${r}"/>${sign(m.id, "module", r * 1.05)}`;
        // Its name toward the centre, along the line from the centre to it (D-263), so the names follow the oval and
        // its functions keep the outer side: under it at the top, over it at the bottom, beside it on the sides. The
        // capability first in the Detection part, its file under it when the map is wide and the part not crowded;
        // the file is in the side panel anyway.
        const skill = part?.skills ? tr(`html.ag.skill.${m.id}`) : "";
        const file = skill && W >= 480 && modulesOf(part).length <= 9;
        const ix = -Math.cos(s.a), iy = -Math.sin(s.a);
        const anchor = ix > 0.35 ? "start" : ix < -0.35 ? "end" : "middle";
        const lx = Math.sign(ix) * (r + 7); // beside the circle, clear of it, whatever the slant
        const ly = anchor === "middle" ? (iy > 0 ? r + 14 : -(r + 8) - (file ? 13 : 0)) : iy * (r * 0.6) + (file ? -2 : 4);
        const half = anchor === "middle" ? Math.max((skill || m.title).length * 3.2, file ? m.title.length * 2.9 : 0) : 0;
        const x = anchor === "middle" ? Math.max(half + 6, Math.min(W - half - 6, s.x)) - s.x : lx;
        g.append(label("ag-mod-name", [skill || m.title], x, ly, anchor), ...(file ? [label("ag-mod-file", [m.title], x, ly + 13, anchor)] : []));
      } else {
        const l = s.node;
        g.setAttribute("class", `ag-spot ag-leaf${l.model ? " trained" : ""}`);
        // Its sign only: its name, what it does and its file are in the side panel (D-263).
        g.innerHTML = `${glowOf(r)}<circle class="ag-node leaf${l.model ? " trained" : ""}" r="${r}"/>${sign(l.id, "leaf", r * 1.25)}`;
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
    // Module names that would meet, as at the top and the bottom of a crowded part, are moved apart up and down, a
    // few pixels at a time, measured as drawn (D-263).
    function apart(layer) {
      const items = [...layer.querySelectorAll(".ag-module")].map((g) => {
        const name = g.querySelector(".ag-mod-name");
        if (!name) return null;
        const [x, y] = (g.getAttribute("transform").match(/-?[\d.]+/g) || [0, 0]).map(Number);
        const box = name.getBBox();
        return { texts: g.querySelectorAll(".ag-mod-name, .ag-mod-file"), x: x + box.x, y: y + box.y, w: box.width, h: box.height, dy: 0 };
      }).filter((item) => item && item.w);
      for (let round = 0; round < 40; round++) {
        let moved = false;
        for (let i = 0; i < items.length; i++) {
          for (let j = i + 1; j < items.length; j++) {
            const a = items[i], b = items[j];
            const across = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
            const ay = a.y + a.dy, by = b.y + b.dy;
            const down = Math.min(ay + a.h, by + b.h) - Math.max(ay, by);
            if (across > 2 && down > 0) {
              const push = (down + 2) / 2;
              a.dy += ay <= by ? -push : push;
              b.dy += ay <= by ? push : -push;
              moved = true;
            }
          }
        }
        if (!moved) break;
      }
      for (const item of items) {
        if (!item.dy) continue;
        item.texts.forEach((text) => text.querySelectorAll("tspan").forEach((span) => span.setAttribute("y", (Number(span.getAttribute("y")) + item.dy).toFixed(1))));
      }
    }
    // A model the team trained on Kaggle (D-240) carries its TG name (D-278) in gold beside its circle.
    function tags(layer) {
      for (const s of spots) {
        if (s.kind !== "module" || !s.node.model) continue; // a function's model is in its gold ring and its panel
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
      // Inside a part every circle's light is the part's colour (D-264); on the whole map each part has its own.
      scene.setAttribute("class", part ? `ag-scene tone-${toneOf(part)}` : "ag-scene");
      const spot = at();
      const edgeLayer = sv("g"), nodeLayer = sv("g"), tagLayer = sv("g");
      scene.append(edgeLayer, nodeLayer, tagLayer);
      const paths = [];
      // The circles and their words first (under the lines in the drawing, which comes after): where they stand decides
      // how each flow bows past them (D-290).
      const boxes = [], rings = [], placed = {};
      for (const s of spots) {
        const g = drawSpot(s);
        nodeLayer.appendChild(g);
        if (part) continue;
        for (const t of g.querySelectorAll(".ag-tag, .ag-part-name, .ag-part-note, .ag-part-count, .ag-core-name, .ag-core-sub")) {
          const b = t.getBBox();
          if (b.width) boxes.push([s.x + b.x - 3, s.y + b.y - 2, s.x + b.x + b.width + 3, s.y + b.y + b.height + 2]);
        }
        rings.push([s.x, s.y, radius(s) + (s.kind === "core" ? 16 : 4)]);
      }
      for (const l of links) {
        const a = spot[l.from], b = spot[l.to];
        if (!a || !b) continue;
        const path = sv("path");
        path.setAttribute("class", `ag-edge ${l.kind}`);
        path.setAttribute("d", curve(a, b, l.kind === "flow" ? bendOf(l, a, b, boxes, rings, placed) : 0.06, l.kind === "flow" ? 6 : 0));
        if (l.kind === "flow") path.setAttribute("marker-end", "url(#ag-arrow-map)");
        path.dataset.s = l.from;
        path.dataset.t = l.to;
        path.dataset.tone = part ? toneOf(part) : toneOf((a.part || b.part || PARTS[0])); // a spoke or a flow: its part's
        edgeLayer.appendChild(path);
        paths.push(path);
      }
      if (part) apart(nodeLayer);
      tags(tagLayer);
      applyClasses();
      waiting = paths;
      if (!busy) run(waiting); // while a part comes forward, its lines get their current when it has arrived
    }
    // ---- Electricity on the lines (D-260): the current above (D-270), painted on a canvas over the map, only the sparks
    // running at that moment; none when the person asked for less motion, none while the map zooms, and while the
    // pointer is on a circle only the lines joined to it carry current. ----
    let wires = [], embers = [], current = 0, lastTick = 0, waiting = [], inSight = true;
    watchSight(box, (seen) => { inSight = seen; });
    function run(paths) {
      cancelAnimationFrame(current);
      embers = [];
      // On the whole map (D-290) the Guardian's own four parts are called by Engine.check and answer it, so their line to
      // the centre carries current both ways, in turn; Online and Answers only hand their answer to it to be checked.
      const asked = (path) => !part && path.classList.contains("spoke") && GUARDIAN.has((path.dataset.s || "").replace("part:", ""));
      wires = reduced ? [] : paths.map((path) => wireOf(path, { small: path.classList.contains("leaf"), both: asked(path), tone: path.dataset.tone, s: path.dataset.s, t: path.dataset.t }));
      const ctx = lit.getContext("2d");
      if (!ctx) return;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.clearRect(0, 0, W, H);
      if (!wires.length) return;
      lastTick = performance.now();
      const step = (now) => {
        if (!box.isConnected || page?.hidden) return;
        current = requestAnimationFrame(step);
        if (scrolling || !inSight) { lastTick = now; return; } // the page scrolls, or the map is out of sight: the last frame holds
        const dt = Math.min(50, now - lastTick);
        lastTick = now;
        ctx.clearRect(0, 0, W, H);
        if (!busy) {
          const focus = hovered || selected;
          currentFrame(ctx, wires, embers, now, dt, (w) => (!focus ? false : w.s === focus.id || w.t === focus.id ? true : null));
        }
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
        g.classList.toggle("guide", guided.has(g.dataset.id));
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
        + `<h4 class="ag-side-title" dir="auto">${esc(s.kind === "core" ? "Truth Guardian" : skill || NAME[n.id] || n.title)}</h4>`
        + row("ag-side-file", n.src ? `${skill || NAME[n.id] ? `${n.title} · ` : ""}${fileOf(n.src)}` : n.title, "ltr")
        + row("ag-side-text", tr(`html.ag.${n.id}`)) + io
        + (n.model || KIND[n.id] === "trained" ? row("ag-side-gold", `${n.model ? `${n.model} · ` : ""}${tr("html.ag.trained")}`) : "")
        + (s.kind === "module" && KIND_WORDS[KIND[n.id] || "code"] ? row(`ag-side-kind kind-${KIND[n.id] || "code"}`, tr(KIND_WORDS[KIND[n.id] || "code"])) : "")
        + row("ag-side-made", MADE[n.id] || "", "ltr")
        + row("ag-side-hint", tr("html.ag.side.code"));
    }
    // Opens softly beside the map's card, on the side of the circle (the centre's on the right), level with it. It is
    // 290px wide and narrows to 220px to stay beside the map where the page's free space is narrower (D-303: with the
    // About page's card on one side, the other side's room was a little short of 290px and the panel fell over the
    // map). Where neither side has room: over the About page's card when it is beside the map, so the map stays clear;
    // without it, inside the map in its half away from the circle, narrower, so the circle and its lines stay seen. It
    // fades when the pointer leaves; the next circle takes it over.
    let fading = 0;
    function tell(s) {
      clearTimeout(fading);
      if (!s || busy) { fading = setTimeout(() => side.classList.remove("on"), s ? 0 : 90); return; }
      side.innerHTML = sideHTML(s);
      side.dir = window.TG?.dir ? window.TG.dir(window.TG.lang) : "auto";
      const card = (box.closest(".ag-section") || box).getBoundingClientRect(), map = box.getBoundingClientRect();
      const gap = 18;
      // The panel keeps clear of the rail (D-290), on the left in English and on the right in Persian and Arabic.
      const rail = document.querySelector(".rail")?.getBoundingClientRect();
      const railLeft = !rail || rail.left < window.innerWidth / 2;
      const room = {
        left: card.left - gap - (rail && railLeft ? rail.right + 8 : 0),
        right: (rail && !railLeft ? rail.left - 8 : window.innerWidth) - card.right - gap,
      };
      const fits = (p) => room[p] >= 228;
      const other = { left: "right", right: "left" };
      let place = s.x < cx - 2 ? "left" : "right";
      if (place === guideSide) place = other[place]; // the About page's stage card holds that side (D-282)
      if (!fits(place)) place = other[place] !== guideSide && fits(other[place]) ? other[place] : guideSide ? "guide" : "inside";
      const guide = place === "guide" ? document.querySelector(".ag-guide")?.getBoundingClientRect() : null;
      const width = guide ? guide.width : place === "inside" ? Math.min(map.width - 24, 420) : Math.max(220, Math.min(290, room[place] - 8));
      side.style.width = `${Math.round(width)}px`;
      const h = side.offsetHeight;
      const y = map.top + (s.y / H) * map.height;
      // Level with the circle, within the map's height and the window; a panel taller than the map's part in the window
      // rises above the map's top rather than past the window's foot.
      const level = (lo, hi) => (hi - h < lo ? Math.max(8, hi - h) : Math.max(lo, Math.min(hi - h, y - h / 2)));
      const low = Math.max(map.top, 8), high = Math.min(map.bottom, window.innerHeight - 8);
      const below = s.y < H / 2; // inside: the half of the map away from the circle
      const top = place === "inside" ? (below ? high - h - 40 : low + 56) : level(low, high);
      const left = place === "left" ? card.left - gap - width
        : place === "right" ? card.right + gap
        : guide ? guide.left
        : s.x < cx ? map.right - 12 - width : map.left + 12;
      side.style.left = `${Math.round(left)}px`;
      side.style.top = `${Math.round(top)}px`;
      side.dataset.side = guide ? guideSide : place;
      side.classList.add("on");
    }
    window.addEventListener("scroll", () => tell(null), { passive: true });
    function hover(s) {
      hovered = s;
      tell(s);
      applyClasses();
      if (s) hurry(wires, (w) => w.s === s.id || w.t === s.id);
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
      // A part asked for while the map was still moving (the tour's Next, clicked quickly) is opened now (D-317).
      if (asked !== undefined) { const key = asked; asked = undefined; ask(key); }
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
        ? `<span><i class="ag-dot hub"></i>${esc(tr("html.ag.module"))}</span><span><i class="ag-dot leaf"></i>${esc(tr("html.ag.function"))}</span>${trained}`
          + `<span><i class="ag-dot hub kind-online"></i>${esc(tr("html.arch.online"))}</span><span><i class="ag-dot hub kind-used"></i>${esc(tr("html.ag.ch.used"))}</span>`
          + `<span class="ag-hint">${esc(tr("html.ag.hintPart"))}</span>`
        : `${trained}<span class="ag-hint">${esc(tr("html.ag.hintMap"))}</span>`;
      svg.setAttribute("aria-label", tr(title));
    }
    function render() {
      measure();
      words(); // first: the band the circles take is what the title and the legend leave
      layout();
      paint();
      partShown(part); // the About page's stage card closes when its part leaves the map (D-282)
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
    // Show a part (or the whole map for none). While the map is moving the last one asked for waits, rather than being
    // dropped, and opens when the move ends (D-317).
    let asked;
    function ask(key) {
      if (busy) { asked = key; return; }
      const p = PARTS.find((q) => q.key === key);
      if (p) zoomTo(p); else back();
    }
    return {
      start, words: () => started && start(), show: ask, box,
      guide: (ids) => { guided = new Set(ids || []); applyClasses(); },
    };
  }

  // The map starts when its page is first shown (its size is known only then); the tour opens its parts.
  let map = null;
  const page = stack.closest(".page");
  const begin = () => {
    if (page?.hidden) document.querySelectorAll(".ag-side.on").forEach((panel) => panel.classList.remove("on"));
    if (page?.hidden) closeGuide();
    if (!page || page.hidden) return;
    requestAnimationFrame(() => {
      if (!map) map = makeGraph(stack);
      map.start();
      if (!chainBox?.firstChild) drawChain(); // what runs in each part, once the map's emblems are on the page (D-265)
      else { chain.lines(); paths?.lines(); }
    });
  };
  if (page) new MutationObserver(begin).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  begin();
  if (window.TG) window.TG.onLang(() => { map?.words(); if (guideNow) fillGuide(); });
  window.TGArchMap = { show: (key) => { if (!map) map = makeGraph(stack); map.start(); map.show(key); } };

  // ---- From the About page (D-282): a stage of How it works, or a card of The challenge, opens its part of this map
  // (or the whole map) with the circles that do it lit in gold, and a card beside the map tells it in more words than
  // the map's own, each lit module a button that opens its real code. The card sits in the free space on the map's
  // starting side (its left in English, its right in Persian and Arabic), above the map where that space is too
  // narrow, and closes with its X, with its way back to the About page, when its part leaves the map or when the page
  // changes. What opens it says what to tell (js/about.js): { part (a part's key, or null for the whole map), mods (the
  // circles lit: modules, or "part:<key>" on the whole map), from, title, text and hint (functions, read again when the
  // language changes), back: { label, tab } }. ----
  const guideBox = el("aside", "ag-guide");
  guideBox.hidden = true;
  guideBox.setAttribute("aria-live", "polite");
  const guideBeside = stack.closest(".ag-section");
  guideBeside?.before(guideBox);
  if (guideBeside) new ResizeObserver(() => requestAnimationFrame(placeGuide)).observe(guideBeside); // the map's card changed size
  const X_SIGN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const BACK_SIGN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>';
  // A module's name as the map shows it: its capability in the Detection part, else its name in the list, else its file.
  const known = (key) => { const text = tr(key); return text === key ? "" : text; };
  const modName = (id) => known(`html.ag.skill.${id}`) || NAME[id] || NODES[id]?.title || id;
  function fillGuide() {
    const g = guideNow;
    const mods = g.mods.filter((id) => NODES[id]);
    guideBox.innerHTML = `<button type="button" class="ag-guide-x" aria-label="${esc(tr("team.close"))}" title="${esc(tr("team.close"))}">${X_SIGN}</button>`
      + `<p class="ag-guide-from">${esc(g.from())}</p>`
      + `<h3 class="ag-guide-title">${esc(g.title())}</h3>`
      + `<p class="ag-guide-text">${esc(g.text())}</p>`
      + `<p class="ag-guide-hint">${esc(g.hint ? g.hint() : tr("html.gd.hint"))}</p>`
      + (mods.length ? `<div class="ag-guide-mods">${mods.map((id) => {
        const name = modName(id), file = NODES[id].title;
        return `<button type="button" class="ag-guide-mod" data-id="${id}"><span dir="auto">${esc(name)}</span>${name === file ? "" : `<small dir="ltr">${esc(file)}</small>`}</button>`;
      }).join("")}</div>` : "")
      + `<button type="button" class="ag-guide-back">${BACK_SIGN}<span>${esc(g.back.label())}</span></button>`;
    guideBox.dir = window.TG?.dir ? window.TG.dir(window.TG.lang) : "auto";
    guideBox.querySelector(".ag-guide-x").addEventListener("click", closeGuide);
    guideBox.querySelector(".ag-guide-back").addEventListener("click", () => {
      const tab = g.back.tab;
      closeGuide();
      Promise.resolve(window.TG?.go?.("/about")).then(() => window.TG?.openTab?.(tab));
    });
    guideBox.querySelectorAll(".ag-guide-mod").forEach((b) => b.addEventListener("click", () => {
      const n = NODES[b.dataset.id];
      showNode({ ...n, title: NAME[n.id] || n.title });
    }));
    placeGuide();
  }
  // Beside the map where the page leaves room for it, else above the map, as wide as the map's card.
  function placeGuide() {
    if (!guideNow || page?.hidden) return;
    const sec = stack.closest(".ag-section");
    if (!sec || !page) return;
    const s = sec.getBoundingClientRect(), p = page.getBoundingClientRect();
    const rtl = getComputedStyle(page).direction === "rtl";
    const width = Math.min(320, Math.round((rtl ? p.right - s.right : s.left - p.left) - 20));
    const beside = width >= 220 && window.innerWidth > 900;
    guideBox.classList.toggle("flow", !beside);
    guideSide = beside ? (rtl ? "right" : "left") : null;
    guideBox.style.width = beside ? `${width}px` : "";
    guideBox.style.top = beside ? `${Math.round(s.top - p.top)}px` : "";
    guideBox.style.left = beside ? `${Math.round(rtl ? s.right - p.left + 20 : s.left - p.left - 20 - width)}px` : "";
    guideBox.style.maxHeight = beside ? `${Math.round(s.height)}px` : ""; // as tall as the map at most; longer words scroll in it
  }
  function openGuide(spec) {
    window.TGLog?.log("architecture", "from About", spec.part || "map");
    window.TGArchMap.show(spec.part || null); // first: the map's part changes, which closes an earlier card
    guideNow = { ...spec, part: spec.part || null, mods: spec.mods || [] };
    map.guide(guideNow.mods);
    fillGuide();
    guideBox.hidden = false;
    requestAnimationFrame(() => { placeGuide(); guideBox.classList.add("on"); });
    // Above the map (a narrower page) the card takes the map's room: the map measures its height again under it, and
    // the page comes up to the card so the card and the lit map show together.
    if (guideBox.classList.contains("flow")) {
      requestAnimationFrame(() => {
        map.start();
        guideBox.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
      });
    }
  }
  function closeGuide() {
    if (!guideNow) return;
    guideNow = null;
    guideSide = null;
    map?.guide([]);
    guideBox.classList.remove("on");
    setTimeout(() => { if (!guideNow) guideBox.hidden = true; }, reduced ? 0 : 300);
  }
  function partShown(p) {
    if (guideNow && (p?.key || null) !== guideNow.part) closeGuide();
  }
  window.addEventListener("resize", () => requestAnimationFrame(placeGuide));
  window.TGArchMap.guide = openGuide;

  // ---- The window over the page (D-207, D-208): a graph node or a stage's function button opens it with the node's
  // role, what it does, its inputs and outputs and its whole code. While it is open the page behind it is locked (see
  // style.css): the wheel and the scroll bar move only what is in the window. ----
  const dialog = document.getElementById("code-dialog");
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
    q(".code-dialog-title").textContent = NAME[n.id] && n.title === NODES[n.id]?.title ? NAME[n.id] : n.title;
    q(".code-dialog-role").textContent = roleName(n) + (n.model ? ` · ${n.model} · ${tr("html.ag.trained")}` : "");
    let made = q(".code-dialog-made");
    if (!made) {
      made = document.createElement("p");
      made.className = "code-dialog-made";
      made.dir = "ltr";
      q(".code-dialog-role").after(made);
    }
    made.textContent = MADE[n.id] || "";
    made.hidden = !made.textContent;
    q(".code-dialog-desc").textContent = n.desc || tr(`html.ag.${n.id}`);
    q(".code-io-h.in").textContent = tr("html.ag.in");
    q(".code-io-h.out").textContent = tr("html.ag.out");
    q("[data-in]").innerHTML = (n.in || ["—"]).map((x) => `<li>${esc(x)}</li>`).join("");
    q("[data-out]").innerHTML = (n.out || ["—"]).map((x) => `<li>${esc(x)}</li>`).join("");
    q(".code-dialog-io").hidden = false;
    q(".code-dialog-desc").hidden = false;
    q(".code-dialog-h").textContent = tr("html.ag.code");
    // A module with no file of its own (the sources' agreement, the online sources...) shows its functions' code, one
    // after another, each under its file's name (D-270), from the map as from the list.
    const parts = n.src || n.code ? [] : leavesOf(n.id).filter((l) => l.src);
    const src = n.src || parts[0]?.src;
    const note = langOf(src) === "js" ? "//" : "#";
    q(".ag-file").textContent = parts.length ? [...new Set(parts.map((l) => fileOf(l.src)))].join(" · ") : src ? fileOf(src) : "";
    q("code").innerHTML = colorize(parts.length ? parts.map((l) => `${note} ${fileOf(l.src)}\n${codeOf(l)}`).join("\n\n") : codeOf(n), langOf(src));
    onClosed = closed || null;
    window.TGLog?.log("architecture", "code opened", n.src || n.title);
    if (!dialog.open) dialog.showModal();
    q(".code-dialog-body").scrollTop = 0;
    q(".ag-code").scrollTop = 0;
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

  // ---- What runs in each part (D-265, D-266), under the map as the Guardian's report draws its chain of claims,
  // evidence and sources (js/arch-data.js, TG_ARCH_CHAIN): each part of the map in its colour; every module it holds
  // (gold when the team trained its model on Kaggle, blue a free online service, grey a model used as it is, light the
  // team's own code); the module's functions as the map draws them (peach circles with their signs, their words at the
  // pointer); and what the module takes and gives, with what a model was built from and its score. Electricity runs
  // along each row, from its part through the module and its functions to what it gives, in the part's colour. Drawn as
  // the diagrams of Model performance (js/diagram.js, D-439): framed fields with their name, plates with the file under the
  // name, lines with round corners that end in an arrow, each row across the whole width. Under
  // the pointer, or while a box's code is open, the row (or the whole part) is excited: its current runs faster and
  // denser, and light in the part's colour rises from the box, as on the map. A click opens the code; a part's map sign
  // opens it on the map. ----
  const chainBox = document.getElementById("arch-chain");
  const CHAIN = window.TG_ARCH_CHAIN || {};
  const MAP_SIGN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="3.6" r="1.6"/><circle cx="20" cy="15.5" r="1.6"/><circle cx="4" cy="15.5" r="1.6"/><path d="M12 5.2v3.6M18.6 14.6l-3.7-1.4M5.4 14.6l3.7-1.4"/></svg>';
  const chainParts = () => PARTS.filter((p) => CHAIN[p.key]) // the map's seventh part, behind its corner button, too (D-306)
    .map((p) => ({ part: p, rows: CHAIN[p.key].filter((row) => NODES[row.node]) }));
  const rowName = (row) => row.name || NODES[row.node].title;
  const ioOf = (n) => `<span class="ch-in">${esc((n.in || ["—"]).join(", "))}</span><span class="ch-to" aria-hidden="true">→</span><span class="ch-gives">${esc((n.out || ["—"]).join(", "))}</span>`;
  const listOf = (words) => esc((words || ["—"]).join(", "));
  // D-307: a row shows only what its module takes and gives; what a model was built from and its scores (the About
  // page's figures, D-305) open beside it at the pointer or the keyboard (tellRow), and stay in the code window and
  // the map's panel. A small sign on the row says they are there; a screen reader reads them where they stand.
  let rowLines = {};
  function chainRow(row, i) {
    const n = NODES[row.node], kind = row.kind || "code", at = `grid-row: ${i + 2}`; // the first line is the fields' names
    // A model a function of the module runs, and no module holds (D-295), is named on the row beside the module's own,
    // with its words under the module's: the list then holds every model the map does.
    const own = leavesOf(n.id).filter((l) => l.model && l.made);
    const tag = [row.tag, ...own.map((l) => l.model)].filter(Boolean).map((t) => `<span class="ch-tag">${esc(t)}</span>`).join("");
    const fns = leavesOf(n.id).map((l) => `<button type="button" class="ch-fn" data-fn="${l.id}" aria-label="${esc(l.title)}">`
      + `<svg viewBox="-13 -13 26 26" aria-hidden="true"><circle class="ag-node leaf${l.model ? " trained" : ""}" r="11"/>${sign(l.id, "leaf", 13.75)}</svg></button>`).join("");
    const lines = [...madeLines(row.made).map((line) => ({ line, gold: kind === "trained" })),
      ...own.map((l) => ({ line: `${l.model}: ${l.made}`, gold: true }))];
    rowLines[row.node] = { name: rowName(row), tag, kind, lines };
    return `<button type="button" class="ch-item kind-${kind}" data-id="${row.node}" style="${at}">`
      + `<span class="ch-name" dir="ltr">${tag}<b>${esc(rowName(row))}</b></span><small class="ch-file" dir="ltr">${esc((n.src || "").split(":")[0])}</small></button>`
      + `<div class="ch-fns" data-id="${row.node}" style="${at}">${fns}</div>`
      + `<div class="ch-take" data-id="${row.node}" dir="ltr" style="${at}"><span>${listOf(n.in)}</span></div>`
      + `<div class="ch-out kind-${kind}" data-id="${row.node}" dir="ltr" style="${at}"><span class="ch-gives">${listOf(n.out)}</span>`
      + (lines.length ? `<span class="ch-info" aria-hidden="true">i</span><span class="sr-only">${esc(lines.map((l) => l.line).join("; "))}</span>` : "")
      + "</div>";
  }
  // What the boxes' metals say, and the fields' names: the list's and the paths'.
  const KINDS = () => [["trained", tr("html.ag.trained")], ["online", tr("html.arch.online")], ["used", tr("html.ag.ch.used")], ["code", tr("html.ag.ch.code")]]
    .map(([kind, words]) => `<span><i class="ch-key kind-${kind}"></i>${esc(words)}</span>`).join("");
  function fieldNames() {
    const [both, note] = tr("html.ag.ch.gives").split(" · "), [takes, gives] = both.split(/ [→←] /); // "Takes → gives · built from and score"
    return { takes, gives, note };
  }
  const named = (words, side = "") => `<span class="ch-field-name" dir="auto" aria-hidden="true">${esc(words)}</span>${side}`;
  function drawChain() {
    if (!chainBox) return;
    rowLines = {};
    const legend = KINDS() + `<span><i class="ch-key fn"></i>${esc(tr("html.ag.function"))}</span>`;
    const { takes, gives, note } = fieldNames();
    const field = (cls, n, name) => `<div class="ch-field ${cls}" style="grid-row: 1 / span ${n + 1}">${name}</div>`;
    chainBox.innerHTML = `<p class="ch-hint" dir="auto">${esc(tr("html.ag.ch.hint"))}</p><div class="ch-legend">${legend}</div>`
      + chainParts().map(({ part: p, rows }) => `<div class="ch-group tone-${toneOf(p)}" data-part="${p.key}" data-tone="${toneOf(p)}">`
        + field("of-runs", rows.length, named(tr("html.ag.ch.runs"))) + `<span class="ch-mark" dir="auto" aria-hidden="true">${esc(tr("html.ag.ch.fns"))}</span>`
        + field("of-takes", rows.length, named(takes)) + field("of-gives", rows.length, named(gives, `<span class="ch-field-note" dir="auto" aria-hidden="true">${esc(note)}</span>`))
        + `<div class="ch-field of-part" style="grid-row: 1 / span ${rows.length + 1}">${named(tr("html.ag.ch.part"))}<div class="ch-part">`
        + `<button type="button" class="ch-part-open"><svg class="ch-emblem" viewBox="-17 -17 34 34" aria-hidden="true">${emblem(p.key, 30)}</svg>`
        + `<b dir="auto">${esc(tr(`html.ag.part.${p.key}.t`))}</b></button>`
        + `<button type="button" class="ch-map" title="${esc(tr("html.ag.ch.map"))}" aria-label="${esc(tr("html.ag.ch.map"))}">${MAP_SIGN}</button></div></div>`
        + rows.map((row, i) => chainRow(row, i)).join("") + "</div>").join("")
      + '<svg class="ch-lines" aria-hidden="true"></svg><canvas class="ch-lit" aria-hidden="true"></canvas><div class="ch-tip" hidden></div>';
    wireChain();
    requestAnimationFrame(chain.lines);
  }
  // A panel of boxes joined by lines: the list, and the paths under it (D-441). The links are drawn under the boxes from
  // where they stand on the page, either way, left to right or right to left: lay() says them, each a line of current
  // with round corners, some ending in an arrow. D-310: the lines and their current are measured from the box the svg
  // itself fills (the panel's padding box, inside its 6 px border), and drawn one to one in it; the canvas stands at the
  // same corner. Measured before from the panel's outer edge into a svg 12 px smaller, the lines shrank to 99% while the
  // sparks did not, so down the list the sparks ran beside their lines, over the green (16 px at its end at 1600 by 900,
  // more on a longer list). D-312: a frame that finds the panel another size than its lines were measured at measures
  // them again first. The list could change size (22 px wider and 39 px taller at 1600 by 900) without its resize being
  // seen, and the sparks then ran on the old lines, 20 to 40 px off at the list's end, while the svg stretched the old
  // lines to fit.
  function wired(panel, lay) {
    let wires = [], size = null, frame = 0, embers = [], excited = null, picked = null, inSight = false;
    const area = () => panel.querySelector(".ch-lines")?.getBoundingClientRect() || panel.getBoundingClientRect();
    function lines() {
      const svg = panel.querySelector(".ch-lines");
      wires = [];
      size = null;
      if (!svg || !panel.offsetWidth || getComputedStyle(svg).display === "none") return run(); // a narrow screen stacks the boxes
      const base = area();
      size = { w: base.width, h: base.height };
      const at = (e) => { const r = e.getBoundingClientRect(), l = r.left - base.left, t = r.top - base.top; return { l, r: l + r.width, t, b: t + r.height, x: l + r.width / 2, y: t + r.height / 2 }; };
      let drawn = "";
      const line = (key, id, tone, small, points, ends) => {
        drawn += `<path class="ch-link tone-${tone}" data-part="${key}" data-id="${id}" data-tone="${tone}" data-small="${small}" d="${window.TGDiagram.bend(points)}"/>`
          + (ends ? `<path class="ch-arrow tone-${tone}" data-part="${key}" data-id="${id}" d="${window.TGDiagram.arrow(points)}"/>` : "");
      };
      svg.setAttribute("viewBox", `0 0 ${base.width} ${base.height}`); // the svg's own size: one to one
      lay(at, line);
      svg.innerHTML = drawn;
      wires = [...svg.querySelectorAll(".ch-link")].filter((path) => path.getTotalLength() >= 14)
        .map((path) => wireOf(path, { small: path.dataset.small === "1", tone: path.dataset.tone, key: path.dataset.part, id: path.dataset.id }));
      run();
    }
    // ---- The current is the map's (D-270, above), in the part's colour; the canvas covers only the part of the panel
    // on the screen and draws nothing while the panel is out of sight. At the pointer, or while a box's code is open,
    // only its row's lines (or all its part's) carry current, a little sooner and half again as fast. ----
    const matches = (sel, w) => !!sel && sel.key === w.key && (!sel.id || sel.id === w.id);
    const hot = (w) => (!excited && !picked ? false : matches(excited, w) || matches(picked, w) ? true : null);
    function run() {
      cancelAnimationFrame(frame);
      embers = [];
      const canvas = panel.querySelector(".ch-lit");
      const ctx = canvas?.getContext("2d");
      if (!ctx) return;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (reduced || !wires.length) return;
      let last = performance.now();
      const step = (now) => {
        if (!canvas.isConnected || page?.hidden) return;
        frame = requestAnimationFrame(step);
        if (scrolling || !inSight) { last = now; return; } // the page scrolls, or the panel is out of sight: the last frame holds
        const dt = Math.min(50, now - last);
        last = now;
        const base = area();
        if (size && (Math.abs(base.width - size.w) > 0.5 || Math.abs(base.height - size.h) > 0.5)) return lines();
        const top = Math.max(0, -base.top), bottom = Math.min(base.height, window.innerHeight - base.top);
        if (bottom <= top) return;
        const ratio = Math.min(2, window.TG?.sharp?.() || window.devicePixelRatio || 1), w = Math.ceil(base.width), h = Math.ceil(bottom - top);
        if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
          canvas.width = Math.round(w * ratio);
          canvas.height = Math.round(h * ratio);
        }
        canvas.style.top = `${top.toFixed(0)}px`;
        canvas.style.width = `${w}px`;
        canvas.style.height = `${h}px`;
        ctx.setTransform(ratio, 0, 0, ratio, 0, -Math.round(top) * ratio);
        ctx.clearRect(0, Math.round(top), w, h);
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        currentFrame(ctx, wires, embers, now, dt, hot, (wire) => wire.bottom >= top - 20 && wire.top <= bottom + 20);
      };
      frame = requestAnimationFrame(step);
    }
    // The pointer on a part (or on a path's step) excites all its rows; on a module, a function or a result, that row.
    // Its boxes light up in the part's colour and their current comes soon, a little quicker.
    function light(on) {
      excited = on;
      panel.querySelectorAll(".ch-group .on").forEach((e) => e.classList.remove("on"));
      const svg = panel.querySelector(".ch-lines");
      svg.querySelectorAll(".on").forEach((e) => e.classList.remove("on"));
      for (const sel of [excited, picked]) {
        if (!sel) continue;
        const group = panel.querySelector(`.ch-group[data-part="${sel.key}"]`);
        group?.querySelectorAll(sel.id ? ".pa-no, .pa-when" : ".ch-part, .pa-no, .pa-when, .pa-go").forEach((e) => e.classList.add("on"));
        group?.querySelectorAll(sel.id ? `[data-id="${sel.id}"]` : ".ch-item, .ch-fns, .ch-take, .ch-out").forEach((e) => e.classList.add("on"));
        svg.querySelectorAll(`[data-part="${sel.key}"]${sel.id ? `[data-id="${sel.id}"]` : ""}`).forEach((e) => e.classList.add("on"));
        hurry(wires, (w) => matches(sel, w));
      }
      svg.append(...svg.querySelectorAll(".on")); // a lit line lies over the others of its trunk
    }
    const pick = (sel) => { picked = sel; light(excited); };
    const over = (e, sel) => { for (const come of ["mouseenter", "focus"]) e.addEventListener(come, () => light(sel)); for (const leave of ["mouseleave", "blur"]) e.addEventListener(leave, () => light(null)); };
    watchSight(panel, (seen) => { inSight = seen; });
    new ResizeObserver(() => requestAnimationFrame(lines)).observe(panel);
    document.fonts?.ready.then(() => requestAnimationFrame(lines)); // the boxes' words in their own fonts (D-310)
    return { lines, light, pick, over };
  }
  const ends = (a, b) => (a.l < b.l ? [a.r, b.l] : [a.l, b.r]);
  // The list's: a part to each of its modules, by one trunk between the two fields, and from a module to its first
  // function, from function to function, from the last to what it takes and from there to what it gives, each a short
  // straight stretch between two boxes; an arrow ends at a module and at what it gives.
  const chain = chainBox && wired(chainBox, (at, line) => {
    for (const group of chainBox.querySelectorAll(".ch-group")) {
      const pb = at(group.querySelector(".ch-part")), tone = group.dataset.tone, key = group.dataset.part;
      const [a, b] = ends(at(group.querySelector(".of-part")), at(group.querySelector(".of-runs"))), trunk = (a + b) / 2;
      for (const item of group.querySelectorAll(".ch-item")) {
        const id = item.dataset.id, ib = at(item);
        const [x1, x2] = ends(pb, ib);
        line(key, id, tone, 0, [[x1, pb.y], [trunk, pb.y], [trunk, ib.y], [x2, ib.y]], true);
        const stops = [item, ...group.querySelectorAll(`.ch-fns[data-id="${id}"] .ch-fn`), ...["take", "out"].map((k) => group.querySelector(`.ch-${k}[data-id="${id}"]`))].map(at);
        for (let k = 0; k + 1 < stops.length; k++) {
          const [a, b] = ends(stops[k], stops[k + 1]);
          if (Math.abs(b - a) >= 2) line(key, id, tone, 1, [[a, ib.y], [b, ib.y]], k + 2 === stops.length);
        }
      }
    }
  });
  // Where a box of words at the pointer may stand: inside its panel's border, from which it is placed (D-307).
  const tipArea = (panel = chainBox) => {
    const r = panel.getBoundingClientRect();
    return { left: r.left + panel.clientLeft, top: r.top + panel.clientTop, width: panel.clientWidth, height: panel.clientHeight };
  };
  // A function's words at the pointer, under its circle: its name, its file, what it does and what it takes and gives.
  function tellFn(button, l) {
    const tip = chainBox.querySelector(".ch-tip");
    if (!tip) return;
    if (!l) { tip.hidden = true; return; }
    tip.innerHTML = `<b dir="ltr">${esc(l.title)}</b><small dir="ltr">${esc(l.src ? fileOf(l.src) : "")}</small>`
      + `<p dir="auto">${esc(tr(`html.ag.${l.id}`))}</p><p class="ch-io" dir="ltr">${ioOf(l)}</p>`
      + (MADE[l.id] ? `<p class="ch-made${l.model ? " gold" : ""}" dir="ltr">${esc(l.model ? `${l.model} · ${MADE[l.id]}` : MADE[l.id])}</p>` : "");
    tip.classList.remove("wide");
    tip.hidden = false;
    // Under the circle, or over it when the list ends below (D-307): the list keeps its paint inside it (D-271), so a
    // box past its edge was cut off at the last rows.
    const base = tipArea(), r = button.getBoundingClientRect(), h = tip.offsetHeight;
    const x = Math.max(8, Math.min(base.width - tip.offsetWidth - 8, r.left - base.left + r.width / 2 - tip.offsetWidth / 2));
    const below = r.bottom - base.top + 8;
    tip.style.left = `${x.toFixed(0)}px`;
    tip.style.top = `${(below + h <= base.height - 8 ? below : Math.max(8, r.top - base.top - h - 8)).toFixed(0)}px`;
  }
  // D-307: a row's figures at the pointer or the keyboard, in a wider box under what the row gives (over it when the
  // list ends below), from its start on the reading side; the list keeps its paint inside it (D-271), so the box does too.
  function tellRow(id) {
    const tip = chainBox.querySelector(".ch-tip"), info = id && rowLines[id];
    if (!tip) return;
    if (!info || !info.lines.length) { tip.hidden = true; return; }
    const out = chainBox.querySelector(`.ch-out[data-id="${id}"]`);
    tip.innerHTML = `<b class="ch-tip-head" dir="ltr">${info.tag}<span>${esc(info.name)}</span></b>`
      + info.lines.map((l) => `<p class="ch-made${l.gold ? " gold" : info.kind === "online" ? " blue" : ""}" dir="ltr">${esc(l.line)}</p>`).join("");
    tip.classList.add("wide");
    tip.hidden = false;
    const base = tipArea(), r = out.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    const rtl = getComputedStyle(chainBox).direction === "rtl";
    const x = Math.max(8, Math.min(base.width - w - 8, (rtl ? r.right - w : r.left) - base.left));
    const below = r.bottom - base.top + 8;
    tip.style.left = `${x.toFixed(0)}px`;
    tip.style.top = `${(below + h <= base.height - 8 ? below : Math.max(8, r.top - base.top - h - 8)).toFixed(0)}px`;
  }
  function wireChain() {
    const { pick, over, light } = chain;
    const opened = () => pick(null);
    for (const group of chainBox.querySelectorAll(".ch-group")) {
      const key = group.dataset.part, p = PARTS.find((q) => q.key === key);
      const open = group.querySelector(".ch-part-open");
      over(open, { key });
      open.addEventListener("click", () => {
        pick({ key });
        showNode({ id: "", type: "root", title: tr(`html.ag.part.${key}.t`), src: p.src, in: p.in, out: p.out, desc: tr(`html.ag.part.${key}.s`) }, opened);
      });
      group.querySelector(".ch-map").addEventListener("click", () => {
        stack.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
        window.TGArchMap.show(key);
      });
      for (const item of group.querySelectorAll(".ch-item")) {
        const row = CHAIN[key].find((r) => r.node === item.dataset.id), n = NODES[row.node], sel = { key, id: row.node };
        for (const box of [item, ...["take", "out"].map((k) => group.querySelector(`.ch-${k}[data-id="${row.node}"]`))]) {
          over(box, sel);
          for (const come of ["mouseenter", "focus"]) box.addEventListener(come, () => tellRow(row.node));
          for (const leave of ["mouseleave", "blur"]) box.addEventListener(leave, () => tellRow(null));
        }
        item.addEventListener("click", () => tellRow(null));
        // The code window as the map opens it (D-270): the module's words, inputs and outputs, and its code (a module
        // with no file of its own, such as the sources' agreement, its functions' code one after another).
        item.addEventListener("click", () => {
          pick(sel);
          showNode({ ...n, title: rowName(row) }, opened);
        });
        for (const fn of group.querySelectorAll(`.ch-fns[data-id="${row.node}"] .ch-fn`)) {
          const l = NODES[fn.dataset.fn];
          fn.addEventListener("mouseenter", () => { light(sel); fn.classList.add("lit"); tellFn(fn, l); });
          fn.addEventListener("focus", () => { light(sel); fn.classList.add("lit"); tellFn(fn, l); });
          for (const leave of ["mouseleave", "blur"]) fn.addEventListener(leave, () => { light(null); fn.classList.remove("lit"); tellFn(fn, null); });
          fn.addEventListener("click", () => { tellFn(fn, null); pick(sel); showNode(l, opened); });
        }
      }
    }
  }
  if (chainBox && window.TG) window.TG.onLang(drawChain);

  // ---- How each input goes through the project (D-306): under the list, the steps an input takes, in the order the
  // code runs them (js/arch-data.js, TG_ARCH_PATHS), each step the map's own nodes with their part, file, words, what
  // they take and give and the model they run; a step that runs only in some cases says when; at the end, what the
  // person is shown. Then the ways between the parts (TG_ARCH_FLOW), each with the code that passes it on. A box
  // opens its real code, as on the map. ----
  const pathsBox = document.getElementById("arch-paths");
  const PATHS = window.TG_ARCH_PATHS || [];
  const FLOWS = window.TG_ARCH_FLOWS || {};
  const partOf = (id) => PARTS.find((q) => q.modules.includes(id) || q.modules.includes(NODES[id]?.group));
  const kindOf = (n) => (n.model ? "trained" : KIND[n.id] && KIND[n.id] !== "code" ? KIND[n.id] : partOf(n.id)?.key === "online" ? "online" : "code");
  let pathShown = PATHS[0]?.key;
  // D-441: drawn as the list above and the diagrams of Model performance. What comes in is a plate at the top; from it one
  // line goes down through the steps' numbers to what the person is shown, at the foot. From a step's number a line goes
  // on, through its "when" where it has one, to each of its nodes by a trunk with round corners, and from a node to what
  // it takes and what it gives, in three fields over the whole path. A step that hands the input to another path is a
  // button across the three. A node's plate says its model's TG tag, its name and its file, with its part's emblem; what
  // it does opens at the pointer or the keyboard (tellPath), a screen reader reads it on the box, a click opens its code.
  // The pointer lights a node's row, or a whole step from its number, in the node's part's colour. A part's short name is
  // its title before the colon.
  const partShort = (key) => tr(`html.ag.part.${key}.t`).split(/[:：]/)[0].trim();
  const EMBLEM = (key) => `<svg class="pa-emblem" viewBox="-17 -17 34 34" aria-hidden="true">${emblem(key, 30)}</svg>`;
  function pathNode(id, i) {
    const n = NODES[id], part = partOf(id), kind = n && kindOf(n);
    if (!n || !part) return "";
    const of = `tone-${toneOf(part)}" data-id="${id}"`, at = `style="grid-row: ${i + 1}"`;
    return `<button type="button" class="pa-node ch-item kind-${kind} ${of} data-tone="${toneOf(part)}" ${at}>${EMBLEM(part.key)}`
      + `<span class="ch-name" dir="ltr">${n.model ? `<span class="ch-tag">${esc(n.model)}</span>` : ""}<b>${esc(NAME[id] || n.title)}</b></span>`
      + `<small class="ch-file" dir="ltr">${esc((n.src || "").split(":")[0])}</small>`
      + `<span class="sr-only">${esc(`${tr(`html.ag.part.${part.key}.t`)}. ${tr(`html.ag.${id}`)}`)}</span></button>`
      + `<div class="ch-take ${of} dir="ltr" ${at}><span>${listOf(n.in)}</span></div>`
      + `<div class="ch-out ${of} dir="ltr" ${at}><span class="ch-gives">${listOf(n.out)}</span></div>`;
  }
  // The words of a node at the pointer: its part, in its colour, and what it does; under the box, or over it when the
  // section ends below, from the box's start on the reading side, inside the section's border (it keeps its paint).
  function tellPath(button) {
    const tip = pathsBox.querySelector(".pa-tip"), n = button && NODES[button.dataset.id], part = n && partOf(n.id);
    if (!tip) return;
    if (!part) { tip.hidden = true; return; }
    tip.innerHTML = `<b class="pa-tip-part tone-${toneOf(part)}" dir="auto">${EMBLEM(part.key)}${esc(tr(`html.ag.part.${part.key}.t`))}</b>`
      + `<p dir="auto">${esc(tr(`html.ag.${n.id}`))}</p>`;
    tip.hidden = false;
    const base = tipArea(pathsBox);
    const r = button.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    const rtl = getComputedStyle(pathsBox).direction === "rtl";
    const x = Math.max(8, Math.min(base.width - w - 8, (rtl ? r.right - w : r.left) - base.left));
    const below = r.bottom - base.top + 6;
    tip.style.left = `${x.toFixed(0)}px`;
    tip.style.top = `${(below + h <= base.height - 8 ? below : Math.max(8, r.top - base.top - h - 6)).toFixed(0)}px`;
  }
  const paths = pathsBox && wired(pathsBox, (at, line) => {
    const runs = at(pathsBox.querySelector(".of-runs"));
    let above = at(pathsBox.querySelector(".pa-in"));
    for (const step of pathsBox.querySelectorAll(".pa-step")) {
      const key = step.dataset.part, no = at(step.querySelector(".pa-no")), side = no.l < runs.l ? -1 : 1;
      line(key, "", "green", 0, [[no.x, above.b], [no.x, no.t]], true);
      above = no;
      const trunk = side < 0 ? runs.l - 20 : runs.r + 20; // beside the field of what runs
      for (const item of step.querySelectorAll(".ch-item, .pa-go")) {
        const id = item.dataset.id || "", tone = item.dataset.tone || "green", ib = at(item), [x1, x2] = ends(no, ib);
        line(key, id, tone, 0, [[x1, no.y], [trunk, no.y], [trunk, ib.y], [x2, ib.y]], true);
        const stops = id ? [item, ...["take", "out"].map((k) => step.querySelector(`.ch-${k}[data-id="${id}"]`))].map(at) : [];
        for (let k = 0; k + 1 < stops.length; k++) {
          const [a, b] = ends(stops[k], stops[k + 1]);
          line(key, id, tone, 1, [[a, ib.y], [b, ib.y]], k === 1);
        }
      }
    }
    line("shown", "", "green", 0, [[above.x, above.b], [above.x, at(pathsBox.querySelector(".pa-shown").parentElement).t]], true);
    for (const flow of pathsBox.querySelectorAll(".pa-flow")) {
      const [from, code, to] = [".pa-from", ".pa-code", ".pa-to"].map((s) => at(flow.querySelector(s)));
      for (const [a, b, last] of [[from, code, false], [code, to, true]]) {
        const [x1, x2] = ends(a, b);
        line(flow.dataset.part, "", flow.dataset.tone, 1, [[x1, from.y], [x2, from.y]], last);
      }
    }
  });
  function drawPaths() {
    if (!pathsBox || !PATHS.length) return;
    const path = PATHS.find((x) => x.key === pathShown) || PATHS[0];
    const { takes, gives } = fieldNames();
    const steps = path.steps.map((s, i) => {
      const nodes = (s.nodes || []).filter((id) => NODES[id] && partOf(id)), rows = `style="grid-row: 1 / span ${nodes.length || 1}"`;
      return `<li class="ch-group pa-step${s.path ? " pa-handoff" : ""}" data-part="${i + 1}"><span class="pa-no" ${rows}>${i + 1}</span>`
        + (s.when ? `<span class="pa-when" dir="auto" ${rows}>${esc(tr(`html.ag.paths.when.${s.when}`))}</span>` : "")
        + (s.path ? `<button type="button" class="pa-go" data-path="${s.path}">${esc(tr("html.ag.paths.then", { t: tr(`html.ag.paths.${s.path}.t`) }))}</button>` : nodes.map(pathNode).join(""))
        + "</li>";
    }).join("");
    const flows = (window.TG_ARCH_FLOW || []).map(([from, to]) => {
      const code = FLOWS[`${from}_${to}`] || {}, n = code.by && NODES[code.by], tone = toneOf(PARTS.find((q) => q.key === to));
      const end = (key, cls) => `<span class="pa-end ${cls}">${EMBLEM(key)}<b>${esc(partShort(key))}</b></span>`;
      return `<li class="ch-group pa-flow tone-${tone}" data-part="${from}_${to}" data-tone="${tone}">${end(from, "ch-take pa-from")}`
        + (n ? `<button type="button" class="pa-code ch-item kind-${kindOf(n)}" data-flow="${code.by}" dir="ltr">${esc(n.src)}</button>` : `<span class="pa-code ch-take" dir="ltr">${esc(code.file || "")}</span>`)
        + end(to, "ch-out pa-to") + `<span class="pa-flow-text" dir="auto">${esc(tr(`html.ag.flows.${from}_${to}`))}</span></li>`;
    }).join("");
    const legend = PARTS.map((p) => `<span class="pa-end tone-${toneOf(p)}">${EMBLEM(p.key)}${esc(partShort(p.key))}</span>`).join("");
    const label = (key) => `<b class="ch-field-name" dir="auto">${esc(tr(key).replace(/\s*[:：]\s*$/, ""))}</b>`;
    pathsBox.innerHTML = `<p class="ch-hint" dir="auto">${esc(tr("html.ag.paths.hint"))}</p><div class="pa-legend">${legend}</div><div class="ch-legend">${KINDS()}</div>`
      + `<div class="pa-tabs" role="tablist">${PATHS.map((x) => `<button type="button" class="pa-tab" role="tab" data-path="${x.key}" aria-selected="${x.key === path.key}">${esc(tr(`html.ag.paths.${x.key}.t`))}</button>`).join("")}</div>`
      + `<div class="pa-path" role="tabpanel"><div class="ch-field pa-edge">${label("html.ag.paths.inLabel")}<p class="pa-in"><span dir="auto">${esc(tr(`html.ag.paths.${path.key}.in`))}</span><code dir="ltr">${esc(path.api)}</code></p></div>`
      + `<div class="pa-board"><div class="pa-fields" aria-hidden="true">${[["of-runs", tr("html.ag.ch.runs")], ["of-takes", takes], ["of-gives", gives]].map(([cls, words]) => `<div class="ch-field ${cls}">${named(words)}</div>`).join("")}</div>`
      + `<ol class="pa-steps">${steps}</ol></div>`
      + `<div class="ch-field pa-edge">${label("html.ag.paths.shownLabel")}<p class="pa-shown"><span dir="auto">${esc(tr(`html.ag.paths.${path.key}.shown`))}</span></p></div></div>`
      + `<h3 class="pa-h" dir="auto">${esc(tr("html.ag.flows.title"))}</h3><p class="ch-hint" dir="auto">${esc(tr("html.ag.flows.hint"))}</p>`
      + `<ul class="pa-flows">${flows}</ul><svg class="ch-lines" aria-hidden="true"></svg><canvas class="ch-lit" aria-hidden="true"></canvas><div class="ch-tip pa-tip" hidden></div>`;
    wirePaths();
    requestAnimationFrame(paths.lines);
  }
  function wirePaths() {
    const { pick, over, light } = paths;
    light(null);
    pick(null); // what was lit has gone with the path that was shown
    const open = (n, sel) => { pick(sel); showNode({ ...n, title: NAME[n.id] || n.title }, () => pick(null)); };
    for (const step of pathsBox.querySelectorAll(".pa-step")) {
      const key = step.dataset.part;
      step.querySelectorAll(".pa-no, .pa-when, .pa-go").forEach((e) => over(e, { key }));
      for (const item of step.querySelectorAll(".pa-node")) {
        const id = item.dataset.id, sel = { key, id };
        for (const box of step.querySelectorAll(`[data-id="${id}"]`)) {
          over(box, sel);
          for (const come of ["mouseenter", "focus"]) box.addEventListener(come, () => tellPath(box));
          for (const leave of ["mouseleave", "blur"]) box.addEventListener(leave, () => tellPath(null));
        }
        item.addEventListener("click", () => { tellPath(null); open(NODES[id], sel); });
      }
    }
    for (const flow of pathsBox.querySelectorAll(".pa-flow")) {
      const sel = { key: flow.dataset.part }, code = flow.querySelector(".pa-code[data-flow]");
      over(flow, sel);
      if (!code) continue;
      over(code, sel);
      code.addEventListener("mouseleave", () => light(sel)); // still over its flow
      code.addEventListener("click", () => open(NODES[code.dataset.flow], sel));
    }
    pathsBox.querySelectorAll(".pa-tab, .pa-go").forEach((b) => b.addEventListener("click", () => {
      pathShown = b.dataset.path;
      drawPaths();
      window.TGLog?.log("architecture", "input path shown", pathShown);
      pathsBox.querySelector(".pa-tab[aria-selected=\"true\"]")?.focus({ preventScroll: true });
    }));
  }
  if (pathsBox) {
    drawPaths();
    if (window.TG) window.TG.onLang(drawPaths);
  }
})();
