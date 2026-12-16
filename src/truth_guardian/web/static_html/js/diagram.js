// Diagrams in the manner of a code map: groups as framed fields with a small name, boxes with a name and the file or the
// source under it, and lines with round corners that end in an arrow. Written for this project: no library, nothing fetched.
//
// TGDiagram.board({ w, h, groups, nodes, edges, marks, flip, label }) returns one diagram as HTML: the boxes are real HTML
//   (read aloud, focused, wrapped in any language), the lines an SVG behind them. `flip` mirrors it for a right-to-left page.
// TGDiagram.flow(card, check, onOpen) draws the check while it runs and leaves it standing when it is done (D-434): every step
//   the engine really takes is a box, the one at work is lit and the line into it flows, the ones done carry their time, and
//   each opens what it gave (js/output.js). Called again for each step, it only changes the boxes' states.
// TGDiagram.tools() and move(card, kept, base) are every diagram's: smaller, larger, the whole of it, the whole screen, dragging.
// TGDiagram.hourglass() is the large hourglass over it: an emerald metal body, peach metal sand.

(() => {
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const rtl = () => document.documentElement.dir === "rtl";
  const r1 = (x) => Math.round(x * 10) / 10;

  // A line through points, its corners rounded.
  function bend(points, round = 9) {
    const p = points.filter((a, i) => !i || Math.hypot(a[0] - points[i - 1][0], a[1] - points[i - 1][1]) > 0.5);
    const toward = (from, to) => {
      const l = Math.hypot(to[0] - from[0], to[1] - from[1]) || 1;
      const k = Math.min(round, l / 2) / l;
      return `${r1(from[0] + (to[0] - from[0]) * k)},${r1(from[1] + (to[1] - from[1]) * k)}`;
    };
    let d = `M${r1(p[0][0])},${r1(p[0][1])}`;
    for (let i = 1; i < p.length - 1; i++) d += `L${toward(p[i], p[i - 1])}Q${r1(p[i][0])},${r1(p[i][1])} ${toward(p[i], p[i + 1])}`;
    const end = p[p.length - 1];
    return `${d}L${r1(end[0])},${r1(end[1])}`;
  }
  function arrow(points) {
    const [x, y] = points[points.length - 1];
    const [a, b] = points[points.length - 2];
    const l = Math.hypot(x - a, y - b) || 1;
    const [ux, uy] = [(x - a) / l, (y - b) / l];
    return `M${r1(x)},${r1(y)}L${r1(x - ux * 8 - uy * 4)},${r1(y - uy * 8 + ux * 4)}L${r1(x - ux * 8 + uy * 4)},${r1(y - uy * 8 - ux * 4)}Z`;
  }

  function board({ w, h, groups = [], nodes = [], edges = [], marks = [], flip = false, label = "", cls = "" }) {
    const at = (x, wide = 0) => (flip ? w - x - wide : x);
    const lines = edges.map((e) => {
      const p = e.points.map(([x, y]) => [at(x), y]);
      return `<g class="tgd-edge ${e.cls || ""}" ${e.attrs || ""}${e.colour ? ` style="--line:${e.colour}"` : ""}><path class="tgd-line" d="${bend(p)}"${e.dash ? ` stroke-dasharray="${e.dash}"` : ""}/>${e.bare ? "" : `<path class="tgd-arrow" d="${arrow(p)}"/>`}</g>`;
    }).join("");
    const box = (n) => `left:${r1(at(n.x, n.w))}px;top:${r1(n.y)}px;width:${r1(n.w)}px;height:${r1(n.h)}px`;
    return `<div class="tgd-board ${cls}" style="width:${w}px;height:${h}px" role="group" aria-label="${esc(label)}">
      ${groups.map((g) => `<div class="tgd-group ${g.cls || ""}" style="${box(g)}"><span class="tgd-name" dir="auto">${esc(g.name)}</span></div>`).join("")}
      <svg class="tgd-lines" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">${lines}</svg>
      ${marks.map((m) => `<span class="tgd-mark" dir="auto" style="left:${r1(at(m.x))}px;top:${r1(m.y)}px">${esc(m.text)}</span>`).join("")}
      ${nodes.map((n) => `<div class="tgd-node ${n.cls || ""}" style="${box(n)}" ${n.attrs || ""}${n.tip ? ` title="${esc(n.tip)}"` : ""}>
        <span class="tgd-title" dir="auto">${esc(n.title)}</span>${n.sub || n.side ? `<span class="tgd-sub"><span class="tgd-file" dir="auto">${esc(n.sub || "")}</span><span class="tgd-side">${n.side || ""}</span></span>` : ""}</div>`).join("")}
    </div>`;
  }

  // ---- The check while it runs. The steps in the order the engine takes them (truth_guardian/pipeline.py), each with the
  // file it lives in; an answer in Persian or in another language goes its own, shorter way (analyze_persian, _multilingual).
  const FILES = {
    lexical: "signals.py", symbolic: "symbolic.py", dense: "signals.py", hhem: "models.py", p3: "models.py", p4: "models.py",
    polarity: "polarity.py", shifts: "shifts.py", flips: "flips.py", values: "values.py", calc: "calc.py", mismatch: "mismatch.py", nearly: "nearly.py",
    score: "fusion.py", detector: "detector.py", claims: "claims.py", checks: "completeness.py", verdict: "report.py",
    multilingual: "multicheck.py", persian: "persian.py", given: "report.py",
  };
  const WAY = ["lexical", "symbolic", "dense", "hhem", "p3", "p4", "polarity", "shifts", "flips", "values", "calc", "mismatch", "nearly", "score", "detector", "claims", "checks", "verdict"];
  const OTHERS = { multilingual: ["multilingual", "score", "claims", "verdict"], persian: ["persian", "verdict"] };
  const NW = 186, NH = 58, VG = 22, HG = 28, PAD = 14, HEAD = 32, LANE = 66, ROUND = 88; // px: a box, the space round it, a group's head, the space for the lines, a circle

  function plan(given) {
    const two = 2 * PAD + 2 * NW + HG;
    const X = [ROUND + LANE, ROUND + 2 * LANE + two, ROUND + 3 * LANE + 2 * two]; // the three large groups
    const row = (r) => HEAD + r * (NH + VG);
    const high = (rows) => HEAD + rows * NH + (rows - 1) * VG + PAD;
    const place = {};
    const put = (id, group, col, r) => { place[id] = { x: X[group] + PAD + col * (NW + HG), y: row(r), w: NW, h: NH }; };
    ["lexical", "symbolic", "dense"].forEach((s, i) => put(s, 0, 0, i));
    ["hhem", "p3", "p4"].forEach((s, i) => put(s, 0, 1, 2 - i)); // up again: the line turns round at the foot
    ["polarity", "shifts", "flips", "values"].forEach((s, i) => put(s, 1, 0, i));
    ["calc", "mismatch", "nearly"].forEach((s, i) => put(s, 1, 1, 3 - i * 1.5));
    ["score", "detector", "claims", "checks", "verdict", ...(given ? ["given"] : [])].forEach((s, i) => put(s, 2, 0, i));
    const low = row(4) - HEAD; // the other languages, beside the verdict
    ["multilingual", "persian"].forEach((s, i) => { place[s] = { x: X[0] + PAD + i * (NW + HG), y: row(4), w: NW, h: NH }; });
    const mid = (id) => place[id].y + NH / 2;
    const left = (id) => [place[id].x, mid(id)], right = (id) => [place[id].x + NW, mid(id)];
    const top = (id) => [place[id].x + NW / 2, place[id].y], foot = (id) => [place[id].x + NW / 2, place[id].y + NH];
    const sourcesY = mid("symbolic") + 30;
    const edges = [];
    const link = (from, to, points) => edges.push({ from, to, points });
    const enter = X[0] - LANE / 2;
    link("answer", "lexical", [[ROUND, mid("lexical")], left("lexical")]);
    link("sources", "lexical", [[ROUND, sourcesY], [enter, sourcesY], [enter, mid("lexical")], left("lexical")]);
    for (const [a, b] of [["lexical", "symbolic"], ["symbolic", "dense"], ["polarity", "shifts"], ["shifts", "flips"], ["flips", "values"], ["score", "detector"], ["detector", "claims"], ["claims", "checks"], ["checks", "verdict"], ...(given ? [["verdict", "given"]] : [])]) link(a, b, [foot(a), top(b)]);
    for (const [a, b] of [["hhem", "p3"], ["p3", "p4"], ["calc", "mismatch"], ["mismatch", "nearly"]]) link(a, b, [top(a), foot(b)]);
    for (const [a, b] of [["dense", "hhem"], ["p4", "polarity"], ["values", "calc"], ["nearly", "score"]]) link(a, b, [right(a), left(b)]);
    const under = row(4) + NH + 12, over = low - 18, below = high(4) + 12; // the ways round the boxes and the groups
    const last = X[2] - LANE / 2, first = X[1] - LANE / 2;
    link("sources", "multilingual", [[ROUND / 2, sourcesY + ROUND / 2], [ROUND / 2, mid("multilingual")], left("multilingual")]);
    link("sources", "persian", [[ROUND / 2, sourcesY + ROUND / 2], [ROUND / 2, under], [place.persian.x + NW / 2, under], foot("persian")]);
    link("multilingual", "score", [top("multilingual"), [place.multilingual.x + NW / 2, over], [first, over], [first, below], [last, below], [last, mid("score")], left("score")]);
    link("persian", "verdict", [right("persian"), left("verdict")]);
    const wide = X[2] + 2 * PAD + NW;
    return {
      w: wide, h: Math.max(high(given ? 6 : 5), under + 14) + 2, place, edges,
      rounds: { answer: [0, mid("lexical") - ROUND / 2], sources: [0, sourcesY - ROUND / 2] },
      groups: [["signals", X[0], 0, two, high(3), "g-mint"], ["rules", X[1], 0, two, high(4), "g-peach"], ["verdict", X[2], 0, 2 * PAD + NW, high(given ? 6 : 5), "g-pearl"],
        ["languages", X[0], low, two, HEAD + NH + 26, "g-sand"]],
      marks: [["reads", enter, mid("lexical") - 11], ["found", first, mid("lexical") - 11], ["risk", last, mid("lexical") - 11]],
    };
  }

  // Where the check is: which way it goes, what is done, at work, passed over (this answer did not need it) or yet to come.
  // more.plan: the steps the engine said it would take (an older one says none: then the usual way); more.done: the check is
  // over; more.outputs: what each step gave, with its own seconds (models that ran side by side are told one after another).
  function states(stages, more = {}) {
    const seen = new Map(stages.map((s, i) => [s.stage, i]));
    const now = more.done ? null : stages[stages.length - 1]?.stage;
    const asked = more.plan?.length ? more.plan : [...seen.keys()];
    const other = ["persian", "multilingual"].find((s) => asked.includes(s));
    const way = more.plan?.length ? more.plan : [...(other ? OTHERS[other] : WAY), ...(seen.has("given") ? ["given"] : [])];
    const reached = more.done ? way.length : Math.max(-1, ...way.map((s, i) => (seen.has(s) ? i : -1)));
    const of = (s) => {
      const i = way.indexOf(s);
      if (s === now) return "is-active";
      if (seen.has(s)) return "is-done";
      if (i < 0) return more.plan?.length || stages.length ? "is-off" : "is-next";
      return i < reached ? "is-passed" : "is-next";
    };
    const took = (s) => {
      const own = more.outputs?.[s]?.took;
      if (own != null) return own;
      const i = seen.get(s);
      if (i === undefined || (i + 1 >= stages.length && !more.done)) return null;
      return i + 1 < stages.length ? stages[i + 1].t - stages[i].t : more.seconds != null ? Math.max(0, more.seconds - stages[i].t) : null;
    };
    // TG1 among the signals (short sources: TG4 does not read them) is ahead of its box's place: the lines wait for the score.
    const early = way.indexOf("detector") >= 0 && way.indexOf("detector") < way.indexOf("score");
    const far = Math.max(-1, ...WAY.map((s, i) => (seen.has(s) && !(early && s === "detector") ? i : -1)));
    const line = ({ from, to }) => {
      const way_ = other ? { multilingual: ["sources>multilingual", "multilingual>score"], persian: ["sources>persian", "persian>verdict"] }[other] : null;
      const own = ["multilingual", "persian"];
      const key = `${from}>${to}`;
      const lit = to === now ? "is-live" : "is-done";
      if (own.includes(from) || own.includes(to)) return way_?.includes(key) && seen.has(to) ? lit : "";
      if (other === "persian" && to !== "given") return "";
      if (other === "multilingual" && to !== "given" && WAY.indexOf(from) < WAY.indexOf("score")) return "";
      return (to === "given" ? seen.has("given") : WAY.indexOf(to) <= far) ? lit : "";
    };
    return { of, took, line, way };
  }

  // ---- Every diagram's tools: smaller, larger, the whole of it, the whole screen; dragging it, and Ctrl + wheel. ----
  const icon = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const FIT = icon("M8 4H5a1 1 0 0 0-1 1v3M16 4h3a1 1 0 0 1 1 1v3M8 20H5a1 1 0 0 1-1-1v-3M16 20h3a1 1 0 0 0 1-1v-3M9 9h6v6H9z");
  const FULL = icon("M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7");
  const tools = () => {
    const tool = (act, key, face) => `<button type="button" class="tgd-btn" data-zoom="${act}" aria-label="${esc(tr(key))}" title="${esc(tr(key))}">${face}</button>`;
    return `<div class="tgd-tools" dir="ltr">${tool("out", "html.map.zoomOut", "−")}<span class="tgd-at mono" aria-live="polite">100%</span>${tool("in", "html.map.zoomIn", "+")}${tool("fit", "html.map.fit", FIT)}${tool("full", "html.map.full", FULL)}</div>`;
  };

  // card holds the tools and one .tgd-view with its .tgd-size and .tgd-board. kept is the caller's: how far it is enlarged and
  // where it stands, put back when the card is drawn again. base: the size it has until a person changes it.
  function move(card, kept = {}, base = () => 1) {
    const view = card.querySelector(".tgd-view"), size = card.querySelector(".tgd-size"), board = card.querySelector(".tgd-board"), at = card.querySelector(".tgd-at");
    const W = parseFloat(board.style.width), H = parseFloat(board.style.height); // as drawn: on a tab not shown it measures nothing
    const full = () => document.fullscreenElement === card;
    let z = 1, fitted = false;
    const draw = (to) => {
      z = to;
      board.style.transform = to === 1 ? "" : `scale(${to})`;
      size.style.width = `${Math.floor(W * to)}px`; size.style.height = `${Math.ceil(H * to)}px`;
      at.textContent = `${Math.round(to * 100)}%`;
    };
    const set = (next, px = view.clientWidth / 2, py = view.clientHeight / 2) => { // the point under the pointer stays where it is
      const to = Math.max(0.3, Math.min(2.5, next)), k = to / z, left = (view.scrollLeft + px) * k - px, top = (view.scrollTop + py) * k - py;
      draw(to);
      kept.z = to;
      fitted = kept.whole = false;
      view.scrollTo(left, top);
    };
    draw(kept.z ?? base());
    view.scrollTo(kept.left ?? (rtl() ? 1e6 : 0), kept.top ?? 0);
    view.addEventListener("scroll", () => { kept.left = view.scrollLeft; kept.top = view.scrollTop; }, { passive: true });
    // The whole of it in the room it has: its card's width and the height the page lets it have, or the whole screen.
    const room = () => Math.min(view.clientWidth / W, ((full() ? view.clientHeight : parseFloat(getComputedStyle(view).maxHeight) || Infinity) - 2) / H, full() ? 2 : base());
    const opens = () => (view.clientWidth < 700 ? Math.max(room(), base()) : room()); // a phone's whole screen keeps it readable
    let shown = view.clientWidth > 0;
    const watch = new ResizeObserver(() => { // it follows its card's width, and the screen's size, until a person chooses another
      const now = view.clientWidth > 0, came = now && !shown, { left, top } = kept;
      shown = now;
      if (!now) return; // its tab is not shown
      if (came) requestAnimationFrame(() => view.scrollTo(left ?? (rtl() ? 1e6 : 0), top ?? 0));
      if (full() ? fitted : kept.z === undefined) draw(full() ? opens() : base());
    });
    watch.observe(view);
    card.addEventListener("fullscreenchange", () => {
      fitted = full();
      if (full()) kept.before = kept.z; else kept.z = kept.before;
      draw(full() ? opens() : kept.z ?? base());
    });
    card.querySelector(".tgd-tools").addEventListener("click", (e) => {
      const act = e.target.closest("[data-zoom]")?.dataset.zoom;
      if (act === "in") set(z * 1.2);
      if (act === "out") set(z / 1.2);
      if (act === "fit") { // again: back to its full size
        const whole = room();
        if (kept.whole && Math.abs(z - whole) < 0.01) return set(1);
        set(whole);
        kept.whole = true;
        if (full()) fitted = true; else if (whole === base()) kept.z = undefined;
      }
      if (act === "full") { if (document.fullscreenElement) document.exitFullscreen(); else card.requestFullscreen?.().catch(() => {}); }
      return undefined;
    });
    view.addEventListener("wheel", (e) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      const v = view.getBoundingClientRect();
      set(z * Math.exp(-e.deltaY * 0.0016), e.clientX - v.left, e.clientY - v.top);
    }, { passive: false });
    let from = null, dragged = false;
    view.addEventListener("pointerdown", (e) => { dragged = false; if (e.button === 0 && e.pointerType === "mouse") from = { x: e.clientX, y: e.clientY, left: view.scrollLeft, top: view.scrollTop }; });
    view.addEventListener("pointermove", (e) => {
      if (!from) return;
      if (!(e.buttons & 1)) { from = null; view.classList.remove("held"); return; }
      const dx = e.clientX - from.x, dy = e.clientY - from.y;
      if (!dragged && Math.hypot(dx, dy) < 5) return;
      dragged = kept.moved = true;
      view.classList.add("held");
      view.scrollTo(from.left - dx, from.top - dy);
    });
    const drop = () => { from = null; view.classList.remove("held"); };
    view.addEventListener("pointerup", drop);
    view.addEventListener("pointerleave", drop);
    view.addEventListener("click", (e) => { if (dragged) { e.stopPropagation(); e.preventDefault(); dragged = false; } }, true); // the end of a drag is no click
    return () => watch.disconnect();
  }

  const num = (x) => new Intl.NumberFormat({ fa: "fa-IR", ar: "ar-u-nu-latn" }[window.TG?.lang] || window.TG?.lang || "en", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(x);
  const seconds = (s) => `${s < 0.05 ? "<" : ""}${tr("common.seconds", { s: num(Math.max(s, s < 0.05 ? 0.1 : 0)) })}`;

  // card: the place of the whole diagram, its head and its tools. check: { stages, queued, plan, outputs, done, seconds, kept }.
  // onOpen(step) is called when a person opens a box.
  function flow(card, check, onOpen) {
    const { stages } = check;
    const given = (check.plan || []).includes("given") || stages.some((s) => s.stage === "given"), shape = `${given}|${rtl()}|${window.TG?.lang}`;
    const el = card.querySelector(".ck-flow");
    if (el.dataset.shape !== shape) {
      const p = plan(given);
      const name = (s) => tr(`stage.${s}`);
      const opens = (s) => `data-out="${s}" role="button" tabindex="0" aria-haspopup="dialog"`;
      el.dataset.shape = shape;
      el.innerHTML = `<p class="rp-warn tgd-queued" hidden></p><p class="tgd-said" aria-live="polite"></p><div class="tgd-view tgd-pan" dir="ltr"><div class="tgd-size">${board({
        w: p.w, h: p.h, flip: rtl(), label: tr("html.out.title"), cls: "tgd-flow",
        groups: p.groups.map(([key, x, y, w, h, cls]) => ({ name: tr(`html.flow.${key}`), x, y, w, h, cls: `${cls} of-${key}` })),
        nodes: [
          ...Object.entries(p.rounds).map(([key, [x, y]]) => ({ x, y, w: ROUND, h: ROUND, cls: "tgd-round", title: tr(`html.flow.${key}`), attrs: opens(key) })),
          ...Object.entries(p.place).map(([s, at]) => ({ ...at, title: name(s), sub: FILES[s], tip: name(s), side: " ", cls: "is-next", attrs: `data-stage="${s}" ${opens(s)}` })),
        ],
        edges: p.edges.map((e) => ({ points: e.points, attrs: `data-from="${e.from}" data-to="${e.to}"` })),
        marks: p.marks.map(([key, x, y]) => ({ text: tr(`html.flow.${key}`), x, y })),
      })}</div></div>`;
      const view = el.querySelector(".tgd-view");
      const box = (e) => e.target.closest("[data-out]")?.dataset.out;
      view.addEventListener("click", (e) => { const s = box(e); if (s) onOpen?.(s); });
      view.addEventListener("keydown", (e) => { const s = box(e); if (s && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); onOpen?.(s); } });
      el._tgStop?.();
      // as wide as its card and no higher than its room; on a narrow screen it stays readable and scrolls sideways
      el._tgStop = move(card, (check.kept ||= {}), () => Math.max(0.62, Math.min(1.3, view.clientWidth / p.w, ((parseFloat(getComputedStyle(view).maxHeight) || 900) - 2) / p.h)));
    }
    const { of, took, line } = states(stages, check);
    for (const n of el.querySelectorAll("[data-stage]")) {
      const state = of(n.dataset.stage), s = took(n.dataset.stage);
      for (const c of ["is-next", "is-active", "is-done", "is-passed", "is-off"]) n.classList.toggle(c, c === state);
      n.toggleAttribute("aria-current", state === "is-active");
      const side = state === "is-done" ? `✓${s === null ? "" : ` ${seconds(s)}`}` : "";
      const at = n.querySelector(".tgd-side");
      if (at.textContent !== side) at.textContent = side;
    }
    // an answer in English needs nothing of the part for other languages, and the part says so (D-435)
    const languages = el.querySelector(".of-languages .tgd-name"), rests = ["multilingual", "persian"].every((s) => of(s) === "is-off");
    const named = tr(rests ? "html.flow.english" : "html.flow.languages");
    if (languages && languages.textContent !== named) languages.textContent = named;
    for (const e of el.querySelectorAll(".tgd-edge")) {
      const state = line({ from: e.dataset.from, to: e.dataset.to });
      for (const c of ["is-live", "is-done"]) e.classList.toggle(c, c === state);
    }
    const now = check.done ? null : stages[stages.length - 1]?.stage, said = el.querySelector(".tgd-said");
    const words = now ? tr(`stage.${now}`) : "";
    if (said.textContent !== words) said.textContent = words;
    const wait = el.querySelector(".tgd-queued");
    wait.hidden = !check.queued;
    if (check.queued && !wait.textContent) wait.textContent = tr("panels.waiting");
    const active = el.querySelector(".tgd-node.is-active"), view = el.querySelector(".tgd-view");
    // the part at work stays in sight on a narrow screen, until a person enlarges the diagram or drags it
    if (active && check.kept.z === undefined && !check.kept.moved && view.scrollWidth > view.clientWidth + 4 && view.dataset.at !== now) {
      view.dataset.at = now;
      const a = active.getBoundingClientRect(), v = view.getBoundingClientRect();
      view.scrollTo({ left: view.scrollLeft + a.left - v.left - (v.width - a.width) / 2, behavior: "smooth" });
    }
  }

  // ---- The hourglass: the lower half is the upper one turned round, so that after each turn it looks as it did before. ----
  const HALF = `
    <path class="hg-glass" fill="url(#hg-pane)" d="M30 25C30 52 55 60 55.500 75H64.500C65 60 90 52 90 25Z"/>
    <path class="hg-shine" d="M37 31C38 46 47 54 53 62"/>
    <rect class="hg-metal" x="18" y="11" width="84" height="15" rx="6" fill="url(#hg-cap)"/>
    <rect class="hg-metal" x="26" y="5" width="68" height="9" rx="4.500" fill="url(#hg-cap)"/>
    <rect x="22" y="13" width="76" height="2.200" rx="1.100" fill="#eafff6" opacity=".75"/>`;
  let turned = 0; // each hourglass has gradients of its own: those of one on a tab not shown would leave this one bare
  // --hg-at: it goes on from where it was when a page is drawn anew while it waits (the agent's, at each of its steps).
  const hourglass = () => { turned += 1; return glass().replace(/(id="|url\(#)(hg-\w+)/g, `$1$2-${turned}`).replace('class="hg"', `class="hg" style="--hg-at:${-Math.round(performance.now())}ms"`); };
  const glass = () => `<span class="hg" aria-hidden="true"><svg viewBox="0 0 120 150" focusable="false">
    <defs>
      <linearGradient id="hg-cap" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#06271d"/><stop offset=".12" stop-color="#1f6b52"/><stop offset=".26" stop-color="#8fdcc0"/><stop offset=".36" stop-color="#2a8264"/><stop offset=".5" stop-color="#0f4433"/><stop offset=".64" stop-color="#2a8264"/><stop offset=".74" stop-color="#8fdcc0"/><stop offset=".88" stop-color="#1f6b52"/><stop offset="1" stop-color="#06271d"/></linearGradient>
      <linearGradient id="hg-post" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#0a3325"/><stop offset=".5" stop-color="#b6f0da"/><stop offset="1" stop-color="#0a3325"/></linearGradient>
      <linearGradient id="hg-sand" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#9c5128"/><stop offset=".22" stop-color="#e79a6e"/><stop offset=".38" stop-color="#fff0e4"/><stop offset=".5" stop-color="#eba47c"/><stop offset=".62" stop-color="#fff0e4"/><stop offset=".78" stop-color="#e79a6e"/><stop offset="1" stop-color="#9c5128"/></linearGradient>
      <radialGradient id="hg-pane" cx=".5" cy=".5" r=".75"><stop offset="0" stop-color="#ffffff" stop-opacity=".72"/><stop offset="1" stop-color="#a9dcc9" stop-opacity=".5"/></radialGradient>
      <linearGradient id="hg-sheen" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".85"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <clipPath id="hg-in"><path d="M32.500 26C33 50 56.500 59 57 75H63C63.500 59 87 50 87.500 26Z"/></clipPath>
      <clipPath id="hg-body"><rect x="18" y="11" width="84" height="15" rx="6"/><rect x="26" y="5" width="68" height="9" rx="4.500"/><rect x="18" y="124" width="84" height="15" rx="6"/><rect x="26" y="136" width="68" height="9" rx="4.500"/><rect x="21" y="24" width="6" height="102"/><rect x="93" y="24" width="6" height="102"/></clipPath>
    </defs>
    <g class="hg-turn">
      <rect x="21" y="22" width="6" height="106" rx="3" fill="url(#hg-post)"/><rect x="93" y="22" width="6" height="106" rx="3" fill="url(#hg-post)"/>
      ${HALF}<g transform="rotate(180 60 75)">${HALF}</g>
      <g clip-path="url(#hg-in)"><g class="hg-top"><rect x="28" y="26" width="64" height="60" fill="url(#hg-sand)"/><ellipse cx="60" cy="26" rx="32" ry="3.400" fill="#ffe3d0"/></g></g>
      <g transform="rotate(180 60 75)" clip-path="url(#hg-in)"><g class="hg-low"><rect x="28" y="22" width="64" height="56" fill="url(#hg-sand)"/><ellipse class="hg-heap" cx="60" cy="77" rx="30" ry="6" fill="url(#hg-sand)"/></g></g>
      <g class="hg-fall"><path d="M60 73V123"/><circle cx="59" cy="76" r="1.300"/><circle cx="61.200" cy="76" r="1.100"/><circle cx="60" cy="76" r="1.500"/></g>
      <g clip-path="url(#hg-body)"><rect class="hg-sheen" x="-40" y="0" width="34" height="150" fill="url(#hg-sheen)"/></g>
    </g></svg></span>`;

  // ---- A check as a page holds it (js/check.js, js/fool.js), and its diagram's card, which stands until the next one (D-434) ----
  // plan, outputs: the steps the engine said it would take and what each one gave; done: it ended, and the diagram stays.
  const fresh = () => ({ running: false, queued: false, stages: [], plan: null, outputs: {}, done: false, seconds: null, kept: {}, error: null, abort: null });
  function hear(check, e, started) { // one event of the engine's stream
    if (e.type === "queued") check.queued = true;
    if (e.type === "plan") check.plan = e.steps;
    if (e.type === "output") check.outputs[e.stage] = { out: e.out, took: e.took };
    if (e.type === "stage") { check.queued = false; check.stages.push({ stage: e.stage, t: e.t ?? (performance.now() - started) / 1000 }); }
  }
  const cardHTML = (words) => `
    <div class="rp-card tgd-card ck-wait">
      <div class="ck-wait-head">${hourglass()}<span class="mono rp-small ck-wait-words">${esc(words)}</span></div>
      <div class="cm-top ck-flow-top"><div><h4>${esc(tr("html.out.title"))}</h4><p class="rp-small">${esc(tr("html.out.hint"))} ${esc(tr("html.map.move"))}</p></div>${tools()}</div>
      <div class="ck-flow"></div>
    </div>`;
  const drawn = new WeakMap(); // the check and the language each place was drawn for
  function stand(el, check, words) {
    const on = check.running || check.done, was = drawn.get(el);
    el.hidden = !on;
    if (!on) {
      drawn.delete(el);
      el.innerHTML = "";
    } else {
      if (was?.check !== check || was.lang !== window.TG?.lang) {
        drawn.set(el, { check, lang: window.TG?.lang });
        el.innerHTML = cardHTML(words);
      }
      const card = el.querySelector(".ck-wait");
      if (check.done) card.querySelector(".ck-wait-head")?.remove();
      flow(card, check, (step) => window.TGOutput.open(step, check));
    }
    window.TGOutput?.refresh(check); // an open window follows its check, and goes with it
  }

  window.TGDiagram = { fresh, hear, stand, board, flow, hourglass, bend, arrow, plan, states, tools, move, seconds, file: (s) => FILES[s], way: WAY, others: OTHERS };
})();
