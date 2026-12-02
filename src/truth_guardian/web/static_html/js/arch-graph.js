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
    </defs>`;
    const scene = sv("g");
    svg.appendChild(scene);
    const head = el("div", "ag-title");
    const backBtn = el("button", "ag-back");
    backBtn.type = "button";
    const metaBtn = el("button", "ag-meta");
    metaBtn.type = "button";
    const caption = el("p", "ag-caption");
    caption.dir = "auto";
    caption.setAttribute("aria-live", "polite");
    const tip = el("div", "ag-tip");
    tip.hidden = true;
    const legend = el("div", "ag-legend");
    box.append(svg, head, backBtn, metaBtn, caption, tip, legend);
    mount.appendChild(box);

    let part = null, W = 0, H = 0, cx = 0, cy = 0, spots = [], links = [], hovered = null, selected = null, frame = 0, busy = false, started = false;
    const at = () => Object.fromEntries(spots.map((s) => [s.id, s]));

    function measure() {
      W = box.clientWidth || 540;
      H = box.clientHeight || 860;
      cx = W / 2;
      cy = H * (part ? 0.46 : 0.43);
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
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
    function layout() {
      spots = [];
      links = [];
      if (!part) {
        spots.push({ id: "core", kind: "core", node: NODES.g0, x: cx, y: cy });
        for (const p of PARTS.filter((q) => !q.hidden)) {
          const a = (p.angle * Math.PI) / 180;
          spots.push({ id: `part:${p.key}`, kind: "part", part: p, x: cx + Math.cos(a) * W * 0.33, y: cy + Math.sin(a) * H * 0.29, a });
          links.push({ from: `part:${p.key}`, to: "core", kind: "spoke" });
        }
        for (const [s, t] of FLOW) links.push({ from: `part:${s}`, to: `part:${t}`, kind: "flow" });
        return;
      }
      spots.push({ id: "center", kind: "center", part, x: cx, y: cy });
      const modules = modulesOf(part);
      const places = ring(modules.length, W * 0.3, H * 0.29);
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
      const icon = (key, size) => `<path class="ag-part-icon" d="${ICONS[key] || ""}" transform="translate(${-size / 2},${-size / 2}) scale(${size / 24})"/>`;
      if (s.kind === "core") {
        g.setAttribute("class", "ag-spot ag-core");
        g.innerHTML = `<circle class="ag-core-halo" r="${r * 2.2}"/><circle class="ag-core-dash" r="${r + 14}"/><circle class="ag-core-ring" r="${r + 4}"/><circle class="ag-node core" r="${r}"/>${shield(r * 1.12)}`;
        g.append(label("ag-core-name", ["Truth Guardian"], 0, r + 36), label("ag-core-sub", ["Engine.check()"], 0, r + 52));
      } else if (s.kind === "part" || s.kind === "center") {
        const models = modelsOf(s.part);
        g.setAttribute("class", `ag-spot ag-part${models.length ? " trained" : ""}${s.kind === "center" ? " centre" : ""}`);
        g.innerHTML = `<circle class="ag-node part${s.kind === "center" ? " center" : ""}" r="${r}"/>${icon(s.part.key, r * 0.62)}`;
        g.append(label("ag-part-num", [String(modulesOf(s.part).length)], 0, r * 0.62));
        const [name, more] = lines(tr(`html.ag.part.${s.part.key}.t`), 18);
        const below = r + 18;
        g.append(label("ag-part-name", [name], 0, below), label("ag-part-note", lines(more || "", 26), 0, below + 15, "middle", 13));
        const rows = (more ? lines(more, 26).length : 0) + 1;
        g.append(label("ag-part-count", [tr("html.ag.count", { m: modulesOf(s.part).length, f: functionsOf(s.part) })], 0, below + 4 + rows * 14));
        if (models.length) g.append(label("ag-tag", [models.join(" · ")], 0, -r - 9));
      } else if (s.kind === "module") {
        const m = s.node;
        g.setAttribute("class", `ag-spot ag-module${m.model ? " trained" : ""}`);
        g.innerHTML = `<circle class="ag-node hub${m.model ? " trained" : ""}" r="${r}"/>`;
        // Its name under it, or over it in the lower half where its functions go down; the capability first in the
        // Detection part, its file under it; kept inside the map.
        const skill = part?.skills ? tr(`html.ag.skill.${m.id}`) : "";
        const rows = skill ? 2 : 1;
        const ly = Math.sin(s.a) < 0.25 ? r + 14 : -(r + 8) - (rows - 1) * 13;
        const half = Math.max((skill || m.title).length * 3.2, skill ? m.title.length * 2.9 : 0);
        const lx = Math.max(half + 6, Math.min(W - half - 6, s.x)) - s.x;
        g.append(label("ag-mod-name", [skill || m.title], lx, ly), ...(skill ? [label("ag-mod-file", [m.title], lx, ly + 13)] : []));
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
    // The scene drawn: its lines, its circles with their names, the gold tags, and the flow running along the lines.
    function paint() {
      cancelAnimationFrame(frame);
      scene.textContent = "";
      const spot = at();
      const edgeLayer = sv("g"), dotLayer = sv("g"), nodeLayer = sv("g"), tagLayer = sv("g");
      scene.append(edgeLayer, dotLayer, nodeLayer, tagLayer);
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
      run(paths.filter((p) => !p.classList.contains("leaf")), dotLayer);
    }
    // Small lights running along the lines toward the Guardian, and along the flow from part to part; none when the
    // person asked for less motion, and they stop while the page is hidden.
    function run(paths, layer) {
      if (reduced) return;
      const dots = [];
      for (const p of paths) {
        const flow = p.classList.contains("flow");
        const length = p.getTotalLength();
        for (let i = 0; i < (flow ? 2 : 1); i++) {
          const c = sv("circle");
          c.setAttribute("class", `ag-run${flow ? " flow" : ""}`);
          c.setAttribute("r", flow ? 2.6 : 1.8);
          layer.appendChild(c);
          dots.push({ c, p, length, t: i / 2 + Math.random() * 0.3, speed: (flow ? 0.2 : 0.14) * (200 / Math.max(120, length)) });
        }
      }
      let last = performance.now();
      const step = (now) => {
        if (!box.isConnected || page?.hidden) return;
        const dt = Math.min(0.05, (now - last) / 1000);
        last = now;
        for (const d of dots) {
          d.t = (d.t + dt * d.speed) % 1;
          const pt = d.p.getPointAtLength(d.t * d.length);
          d.c.setAttribute("cx", pt.x.toFixed(1));
          d.c.setAttribute("cy", pt.y.toFixed(1));
          d.c.setAttribute("opacity", Math.sin(d.t * Math.PI).toFixed(2));
        }
        frame = requestAnimationFrame(step);
      };
      frame = requestAnimationFrame(step);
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
    // The line under the map says what the pointer is on: a part's line, or what a module or function does.
    const lineOf = (s) => (!s ? tr(part ? `html.ag.part.${part.key}.s` : "html.ag.map.s")
      : s.kind === "part" || s.kind === "center" ? tr(`html.ag.part.${s.part.key}.s`) : tr(`html.ag.${s.node.id}`));
    const roleOf = (n) => tr(n.type === "root" ? "html.ag.core" : n.type === "hub" ? "html.ag.module" : "html.ag.function");
    function hover(s) {
      hovered = s;
      caption.textContent = lineOf(s);
      if (s && (s.kind === "module" || s.kind === "leaf" || s.kind === "core")) {
        const n = s.node;
        tip.innerHTML = `${esc(n.title)}<small>${esc(roleOf(n) + (n.model ? ` · ${n.model}` : ""))}</small>`;
        tip.style.left = `${(s.x / W) * 100}%`;
        tip.style.top = `${((s.y - radius(s)) / H) * 100}%`;
        tip.hidden = false;
      } else tip.hidden = true;
      applyClasses();
    }
    // A part comes forward; the centre of a part goes back to the whole map; a module, a function or the Guardian
    // opens its code in the window over the page, and stays lit until the window closes.
    function select(s) {
      if (busy) return;
      if (s.kind === "part") return zoomTo(s.part);
      if (s.kind === "center") return back();
      const n = s.node;
      selected = s;
      applyClasses();
      showNode(n, () => { selected = null; applyClasses(); });
    }
    function zoomTo(p) {
      if (busy || part === p) return;
      if (part) { part = p; return render(); }
      const spot = spots.find((s) => s.part === p);
      window.TGLog?.log("architecture", "part opened", p.key);
      hover(null);
      if (reduced || !spot) { part = p; return render(); }
      busy = true;
      const k = 2.6;
      tween(420, (e) => {
        const z = 1 + (k - 1) * e;
        scene.setAttribute("transform", `translate(${((cx - spot.x * k) * e).toFixed(1)},${((cy - spot.y * k) * e).toFixed(1)}) scale(${z.toFixed(3)})`);
        scene.setAttribute("opacity", (1 - e).toFixed(2));
      }, () => {
        part = p;
        render();
        tween(340, (e) => {
          const z = 0.82 + 0.18 * e;
          scene.setAttribute("transform", `translate(${(cx * (1 - z)).toFixed(1)},${(cy * (1 - z)).toFixed(1)}) scale(${z.toFixed(3)})`);
          scene.setAttribute("opacity", e.toFixed(2));
        }, () => { scene.removeAttribute("transform"); scene.removeAttribute("opacity"); busy = false; });
      });
    }
    function back() {
      if (busy || !part) return;
      const was = part;
      hover(null);
      if (reduced) { part = null; return render(); }
      busy = true;
      tween(240, (e) => {
        const z = 1 - 0.18 * e;
        scene.setAttribute("transform", `translate(${(cx * (1 - z)).toFixed(1)},${(cy * (1 - z)).toFixed(1)}) scale(${z.toFixed(3)})`);
        scene.setAttribute("opacity", (1 - e).toFixed(2));
      }, () => {
        part = null;
        render();
        const spot = spots.find((s) => s.part === was) || { x: cx, y: cy };
        const k = 2.6;
        tween(400, (e) => {
          const f = 1 - e, z = 1 + (k - 1) * f;
          scene.setAttribute("transform", `translate(${((cx - spot.x * k) * f).toFixed(1)},${((cy - spot.y * k) * f).toFixed(1)}) scale(${z.toFixed(3)})`);
          scene.setAttribute("opacity", e.toFixed(2));
        }, () => { scene.removeAttribute("transform"); scene.removeAttribute("opacity"); busy = false; });
      });
    }
    function openMeta() {
      const meta = PARTS.find((p) => p.key === "meta");
      if (meta) zoomTo(meta);
    }
    backBtn.addEventListener("click", back);
    metaBtn.addEventListener("click", openMeta);
    box.addEventListener("keydown", (e) => { if (e.key === "Escape" && part && !document.getElementById("code-dialog")?.open) { e.preventDefault(); back(); } });

    // The words of the map in the page's language: its title, the line under it, the buttons and the legend.
    function words() {
      const title = part ? `html.ag.part.${part.key}.t` : "html.ag.map.t";
      head.innerHTML = `<b dir="auto">${esc(tr(title))}</b>`;
      caption.textContent = lineOf(hovered);
      backBtn.hidden = !part;
      backBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg><span>${esc(tr("html.ag.back"))}</span>`;
      metaBtn.hidden = !!part;
      metaBtn.textContent = tr("html.ag.metaBtn");
      const trained = `<span><i class="ag-dot trained"></i>${esc(tr("html.ag.trained"))}</span>`;
      legend.innerHTML = part
        ? `<span><i class="ag-dot hub"></i>${esc(tr("html.ag.module"))}</span><span><i class="ag-dot leaf"></i>${esc(tr("html.ag.function"))}</span>${trained}<span class="ag-hint">${esc(tr("html.ag.hintPart"))}</span>`
        : `${trained}<span class="ag-hint">${esc(tr("html.ag.hintMap"))}</span>`;
      svg.setAttribute("aria-label", tr(title));
    }
    function render() {
      measure();
      layout();
      paint();
      words();
    }
    function start() {
      if (!box.clientWidth) return; // not laid out yet: the size observer starts it
      started = true;
      render();
    }
    new ResizeObserver(() => { if (box.clientWidth && !busy) start(); }).observe(box);
    return { start, words: () => started && render(), show: (key) => { const p = PARTS.find((q) => q.key === key); if (p) zoomTo(p); else back(); }, box };
  }

  // The map starts when its page is first shown (its size is known only then); the tour opens its parts.
  let map = null;
  const page = stack.closest(".page");
  const begin = () => {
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
    q(".code-dialog-desc").textContent = tr(`html.ag.${n.id}`);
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
