// The models' progress from the first day to the last training (D-247), on the About page's first tab (D-311): a chart
// of each model's growth from its first measure, counted in its better direction (a lower error is growth), with a
// candle per measure (from the value before it to the value it gave: green better, red worse, grey a first measure) and
// the model's line between its measures, the scale on the right as in a market chart; under it a chip per model shows
// or hides its line and gives its latest value and growth. The pointer on the chart (or the arrow keys) gives the day,
// a line across at the pointer with its growth on the scale, and every model measured that day with its value before
// and after. Read from /api/progress (web/progress.py) when the tab opens and again every 30 seconds while it is shown,
// so a new model version or a newly recorded step appears without reloading the page. Only measured values: nothing
// is drawn between two measures but the line that joins them.

(() => {
  const body = document.getElementById("progress-body");
  const live = document.getElementById("pg-live");
  const panel = document.getElementById("panel-progress");
  if (!body || !panel) return;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const lang = () => (window.TG ? window.TG.lang : "en");
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang();
  const num = (x, digits = 3) => (x == null ? "–" : new Intl.NumberFormat(loc(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(x));
  const pct = (x, digits = 0) => new Intl.NumberFormat(loc(), { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(Math.abs(x));
  const signed = (x, digits = 0) => `${x > 0.00005 ? "+" : x < -0.00005 ? "−" : ""}${pct(x, digits)}`;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const day = (iso) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
  // With its hour where the date has one; a day with no hour (a model fitted on a day, D-309) is told with its year only.
  const dateText = (iso, time = false) => new Intl.DateTimeFormat(loc(), time && iso.length > 10
    ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }
    : time ? { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }
    : { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(time && iso.length > 10 ? iso : day(iso)));
  const REFRESH = 30000;
  // Each model's colour, light on the chart's dark emerald: its line, its chip's dot and its candles' rim.
  const COLORS = ["#5fe3a1", "#7fb2ff", "#ffb27a", "#c9a2ff", "#ff8fb8", "#5fd6e3", "#ffd27a", "#a8e07a", "#ff7a6e", "#9aa8ff",
    "#e0a37a", "#7ee0b0", "#d29cf0", "#ffa65c", "#56c8d6", "#e8c56a", "#ff9ab0", "#8fc0ff", "#c2e07a", "#f0a07a"];
  const W = 1000, H = 440, L = 14, R = 86, T = 24, B = 34; // the scale stands in the right margin, the days under the plot
  let data = null, raw = "", readAt = null, timer = 0;
  let hidden = null; // the lines the reader hid; at first those with only a first measure, which have no growth to draw
  let view = null; // the drawn chart: its scales and its measures by day, for the pointer

  // The other measures taken with a step (a language, a domain) and what changed at it, as the history tells them (D-309).
  const value = (m) => (m.before == null ? num(m.after) : `${num(m.before)} → ${num(m.after)}`);
  const alsoHTML = (s) => (s.also || []).map((a) => `${esc(tr(a.part))} <span dir="ltr">${esc(value(a))}</span>`).join(" · ");

  // A step is better, worse or the first measure, by its line's direction; a line that missed its target says so.
  function kind(line, s) {
    if (line.status === "below_target") return "short";
    if (s.before == null) return "first";
    if (s.after === s.before) return "same";
    return (s.after > s.before) === (line.better !== "lower") ? "up" : "down";
  }
  // A value's growth on its line: its change from the line's first measure as a share of it, in the line's good direction.
  const baseOf = (line) => line.steps[0].before ?? line.steps[0].after;
  function growth(line, v) {
    const from = baseOf(line);
    if (v == null || !from) return 0;
    const g = (v - from) / Math.abs(from);
    return line.better === "lower" ? -g : g;
  }
  const grows = (line) => line.steps.length > 1 || line.steps[0].before != null;

  // ---- The chart: the days across, the growth up, the scale on the right ----
  function chart() {
    const lines = data.lines.filter((l) => l.steps.length);
    if (!hidden) hidden = new Set(lines.filter((l) => !grows(l)).map((l) => l.id));
    const colour = Object.fromEntries(data.lines.map((l, i) => [l.id, COLORS[i % COLORS.length]]));
    const shown = lines.filter((l) => !hidden.has(l.id));
    const start = day(data.start), end = Math.max(Date.now(), ...lines.flatMap((l) => l.steps.map((s) => day(s.date)))) + 2 * 864e5;
    const X = (t) => L + ((t - start) / (end - start)) * (W - L - R);
    // Each measure as a candle: it opens at the growth before it and closes at the growth it gave.
    const series = shown.map((line) => {
      let last = 0;
      const candles = line.steps.map((s, j) => {
        const open = s.before != null ? growth(line, s.before) : j ? last : 0;
        const close = growth(line, s.after);
        last = close;
        return { line, s, j, t: day(s.date), open, close, kind: kind(line, s) };
      });
      return { line, colour: colour[line.id], candles };
    });
    // Several models measured on one day stand side by side, a candle's width apart.
    const byDay = new Map();
    for (const c of series.flatMap((x) => x.candles)) byDay.set(c.t, [...(byDay.get(c.t) || []), c]);
    for (const group of byDay.values()) group.forEach((c, k) => { c.x = X(c.t) + (k - (group.length - 1) / 2) * 9; });
    const values = series.flatMap((x) => x.candles.flatMap((c) => [c.open, c.close])).concat(0);
    let lo = Math.min(...values), hi = Math.max(...values);
    const span = Math.max(hi - lo, 0.1);
    const step = [0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1].find((v) => span / v <= 6) || 1;
    lo = Math.floor((lo - span * 0.04) / step) * step;
    hi = Math.ceil((hi + span * 0.04) / step) * step;
    const Y = (g) => T + (1 - (g - lo) / (hi - lo)) * (H - T - B);
    const ticks = [];
    for (let g = lo; g <= hi + 1e-9; g += step) ticks.push(Math.round(g * 1000) / 1000);
    const grid = ticks.map((g) => `<line class="pg-grid${g === 0 ? " zero" : ""}" x1="${L}" x2="${W - R}" y1="${Y(g)}" y2="${Y(g)}"/>`
      + `<text class="pg-axis" x="${W - R + 10}" y="${Y(g) + 4}">${esc(signed(g))}</text>`).join("");
    const weeks = [];
    for (let t = start; t <= end; t += 7 * 864e5) weeks.push(t);
    const days = weeks.map((t) => `<line class="pg-week" x1="${X(t)}" x2="${X(t)}" y1="${T}" y2="${H - B}"/><text class="pg-axis" x="${X(t)}" y="${H - 12}" text-anchor="middle">${esc(dateText(new Date(t).toISOString()))}</text>`).join("");
    const now = X(Date.now());
    const lineSVG = series.map((x) => {
      const d = x.candles.map((c, i) => `${i ? "L" : "M"}${c.x.toFixed(1)},${Y(c.close).toFixed(1)}`).join(" ");
      const bodies = x.candles.map((c) => {
        const top = Y(Math.max(c.open, c.close)), height = Math.max(2.5, Math.abs(Y(c.open) - Y(c.close)));
        return `<rect class="pg-candle ${c.kind}" x="${(c.x - 3.5).toFixed(1)}" y="${top.toFixed(1)}" width="7" height="${height.toFixed(1)}" rx="1.5" data-t="${c.t}"/>`;
      }).join("");
      return `<g class="pg-series" data-id="${esc(x.line.id)}" style="--c:${x.colour}"><path class="pg-line" d="${d}"/>${bodies}</g>`;
    }).join("");
    view = { X, Y, lo, hi, start, end, series, days: [...byDay.keys()].sort((a, b) => a - b), byDay };
    return `<figure class="chart-box pg-chart"><figcaption class="chart-title">${esc(tr("html.pg.chart"))}</figcaption>
      <ul class="pg-legend">${["up", "down", "first"].map((k) => `<li><span class="pg-key ${k}"></span>${esc(tr(`html.pg.key.${k}`))}</li>`).join("")}</ul>
      <div class="pg-stage" dir="ltr"><div class="pg-plot"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(tr("html.pg.chart"))}">${days}${grid}
        <line class="pg-now" x1="${now}" x2="${now}" y1="${T - 6}" y2="${H - B}"/><text class="pg-axis now" x="${now}" y="${T - 10}" text-anchor="middle">${esc(tr("html.pg.today"))}</text>
        ${lineSVG}
        <g class="pg-cross"><line class="pg-cross-x" y1="${T}" y2="${H - B}"/><line class="pg-cross-y" x1="${L}" x2="${W - R}"/>
          <rect class="pg-pill" x="${W - R + 2}" width="${R - 4}" height="20" rx="4"/><text class="pg-pill-text" x="${W - R + 10}"></text>
          <rect class="pg-pill" y="${H - B + 4}" height="20" rx="4"/><text class="pg-pill-text day" y="${H - B + 18}" text-anchor="middle"></text></g>
        <rect class="pg-touch" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" tabindex="0" aria-label="${esc(tr("html.pg.pick"))}"/></svg></div>
        <div class="pg-tip" hidden></div></div>
      <div class="pg-chips" role="group" aria-label="${esc(tr("html.pg.pick"))}">${lines.map((line) => {
        const last = line.steps[line.steps.length - 1], g = growth(line, last.after);
        return `<button type="button" class="pg-chip" data-id="${esc(line.id)}" aria-pressed="${!hidden.has(line.id)}" style="--c:${colour[line.id]}" title="${esc(tr(line.role))}">`
          + `<i aria-hidden="true"></i><b dir="ltr">${esc(line.tag)}</b><span dir="ltr">${esc(line.name)}</span>`
          + `<em dir="ltr">${num(last.after)}${grows(line) ? ` · ${esc(signed(g))}` : ""}</em></button>`;
      }).join("")}</div>
      <p class="pg-hint">${esc(tr("html.pg.pick"))}</p></figure>`;
  }

  function lastLines() {
    const steps = data.lines.flatMap((l) => l.steps);
    const newest = steps.reduce((a, s) => (!a || s.date > a.date ? s : a), null);
    const parts = [];
    if (data.last) parts.push(tr("html.pg.lastTrain", { m: data.last.model, d: dateText(data.last.date, true) }));
    if (newest) parts.push(tr("html.pg.lastMeasure", { d: dateText(newest.date), row: newest.d || newest.version || "" }));
    return parts.map((p) => `<span>${esc(p)}</span>`).join("");
  }

  function draw() {
    if (!data) return;
    body.innerHTML = `<div class="pg-last">${lastLines()}</div>${chart()}`;
    stamp();
  }
  function stamp() {
    if (live && readAt) live.innerHTML = `<span class="pg-pulse" aria-hidden="true"></span>${esc(tr("html.pg.live", { t: new Intl.DateTimeFormat(loc(), { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(readAt) }))}`;
  }

  // Read again; a change redraws the page and lights the live sign for a moment.
  async function read() {
    try {
      const response = await fetch("/api/progress", { cache: "no-store" });
      if (!response.ok) throw new Error(response.status);
      const text = await response.text();
      readAt = new Date();
      if (text !== raw) {
        const fresh = raw !== "";
        raw = text;
        data = JSON.parse(text);
        draw();
        if (fresh && live) { live.classList.remove("flash"); void live.offsetWidth; live.classList.add("flash"); }
      } else stamp();
    } catch {
      if (!data) body.innerHTML = `<p class="section-note">${esc(tr("html.pg.error"))}</p>`;
    }
  }
  function schedule() {
    clearTimeout(timer);
    if (panel.hidden || document.hidden) return;
    timer = setTimeout(async () => { await read(); schedule(); }, REFRESH);
  }
  new MutationObserver(() => { if (!panel.hidden) { read(); schedule(); } else clearTimeout(timer); }).observe(panel, { attributes: true, attributeFilter: ["hidden"] });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !panel.hidden) { read(); schedule(); } });
  if (!panel.hidden) { read(); schedule(); }
  if (window.TG) window.TG.onLang(draw);

  // ---- The pointer on the chart: the nearest day with a measure, a line down and across, the growth at the pointer on
  // the scale, the day under the plot, and every model measured that day ----
  let at = -1; // the day shown, as its index in view.days
  function point(index, y) {
    const svg = body.querySelector(".pg-plot svg"), cross = svg?.querySelector(".pg-cross"), tip = body.querySelector(".pg-tip");
    if (!view || !cross || !tip || !view.days.length) return;
    at = Math.max(0, Math.min(view.days.length - 1, index));
    const t = view.days[at], x = view.X(t);
    const yy = Math.max(T, Math.min(H - B, y ?? view.Y(0)));
    const g = view.lo + (1 - (yy - T) / (H - T - B)) * (view.hi - view.lo);
    cross.classList.add("on");
    cross.querySelector(".pg-cross-x").setAttribute("x1", x);
    cross.querySelector(".pg-cross-x").setAttribute("x2", x);
    const across = cross.querySelector(".pg-cross-y");
    across.setAttribute("y1", yy);
    across.setAttribute("y2", yy);
    const [scale, under] = cross.querySelectorAll(".pg-pill"), [scaleText, dayText] = cross.querySelectorAll(".pg-pill-text");
    scale.setAttribute("y", yy - 10);
    scaleText.setAttribute("y", yy + 4);
    scaleText.textContent = signed(g, 2);
    const label = dateText(new Date(t).toISOString().slice(0, 10), true);
    dayText.textContent = label;
    dayText.setAttribute("x", x);
    const wide = label.length * 6.6 + 16;
    under.setAttribute("x", Math.max(L, Math.min(W - R - wide, x - wide / 2)));
    under.setAttribute("width", wide);
    svg.querySelectorAll(".pg-candle").forEach((c) => c.classList.toggle("lit", +c.dataset.t === t));
    const rows = (view.byDay.get(t) || []).map((c) => {
      const line = c.line, s = c.s, colour = view.series.find((x) => x.line === line)?.colour;
      // The step's own change, from the value before it.
      const own = s.before ? Math.abs((s.after - s.before) / s.before) : 0;
      const change = s.before == null ? "" : ` <span class="pg-${kind(line, s)}">${esc(tr(kind(line, s) === "down" ? "html.pg.worse" : "html.pg.better", { p: pct(own, 1) }))}</span>`;
      return `<div class="pg-tip-row"><i style="--c:${colour}"></i><div><b dir="ltr">${esc(line.tag)} · ${esc(line.name)}</b>`
        + `<span>${esc(tr(line.metric))}: <span dir="ltr">${esc(value(s))}</span>${change}</span>`
        + `<span class="pg-tip-small">${esc(s.d || s.version || "")}${s.with ? ` · ${esc(tr("html.pg.with", { m: s.with }))}` : ""}${grows(line) ? ` · <span dir="ltr">${esc(signed(c.close, 1))}</span>` : ""}</span>`
        + `${s.also?.length ? `<span class="pg-tip-small">${alsoHTML(s)}</span>` : ""}${s.note ? `<span class="pg-tip-small">${esc(tr(s.note))}</span>` : ""}`
        + `${s.target != null ? `<span class="pg-tip-small">${esc(tr("html.pg.target", { v: num(s.target) }))}</span>` : ""}</div></div>`;
    }).join("");
    tip.innerHTML = `<p class="pg-tip-day">${esc(label)}</p>${rows}`;
    tip.hidden = false;
    const stage = tip.parentElement.getBoundingClientRect(), box = svg.getBoundingClientRect();
    const px = box.left - stage.left + (x / W) * box.width, py = box.top - stage.top + (yy / H) * box.height;
    const left = px + 18 + tip.offsetWidth > stage.width ? px - 18 - tip.offsetWidth : px + 18;
    tip.style.left = `${Math.max(4, left)}px`;
    // Level with the pointer, within the plot where it fits; a taller box runs on below it, over the chips.
    tip.style.top = `${Math.max(4, Math.min(stage.height - tip.offsetHeight - 4, py - tip.offsetHeight / 2))}px`;
  }
  function away() {
    const cross = body.querySelector(".pg-cross"), tip = body.querySelector(".pg-tip");
    cross?.classList.remove("on");
    if (tip) tip.hidden = true;
    body.querySelectorAll(".pg-candle.lit").forEach((c) => c.classList.remove("lit"));
    at = -1;
  }
  const inPlot = (e) => {
    const svg = e.target.closest?.(".pg-plot svg");
    if (!svg) return null;
    const r = svg.getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * W, y: ((e.clientY - r.top) / r.height) * H };
  };
  const nearest = (x) => view.days.reduce((best, t, i) => (Math.abs(view.X(t) - x) < Math.abs(view.X(view.days[best]) - x) ? i : best), 0);
  body.addEventListener("pointermove", (e) => {
    if (!e.target.classList?.contains("pg-touch") || !view) return;
    const p = inPlot(e);
    if (p) point(nearest(p.x), p.y);
  });
  body.addEventListener("pointerout", (e) => { if (e.target.classList?.contains("pg-touch") && !e.relatedTarget?.closest?.(".pg-tip")) away(); });
  body.addEventListener("focusin", (e) => { if (e.target.classList?.contains("pg-touch")) point(at < 0 ? view.days.length - 1 : at); });
  body.addEventListener("focusout", (e) => { if (e.target.classList?.contains("pg-touch")) away(); });
  body.addEventListener("keydown", (e) => {
    if (!e.target.classList?.contains("pg-touch") || !view) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      point((at < 0 ? view.days.length - 1 : at) + (e.key === "ArrowRight" ? 1 : -1));
    } else if (e.key === "Escape") away();
  });

  // ---- The chips under the chart: a click shows or hides a model's line (one stays shown); the pointer on a chip
  // brings its line forward ----
  body.addEventListener("click", (e) => {
    const chip = e.target.closest?.(".pg-chip");
    if (!chip || !hidden) return;
    const id = chip.dataset.id;
    if (hidden.has(id)) hidden.delete(id);
    else if (data.lines.filter((l) => l.steps.length && !hidden.has(l.id)).length > 1) hidden.add(id);
    draw();
    body.querySelector(`.pg-chip[data-id="${CSS.escape(id)}"]`)?.focus();
  });
  const forward = (id) => body.querySelectorAll(".pg-series").forEach((g) => {
    g.classList.toggle("on", !!id && g.dataset.id === id);
    g.classList.toggle("dim", !!id && g.dataset.id !== id);
  });
  body.addEventListener("pointerover", (e) => { const chip = e.target.closest?.(".pg-chip"); if (chip) forward(chip.dataset.id); });
  body.addEventListener("pointerout", (e) => { if (e.target.closest?.(".pg-chip") && !e.relatedTarget?.closest?.(".pg-chip")) forward(null); });
  body.addEventListener("focusin", (e) => { const chip = e.target.closest?.(".pg-chip"); if (chip) forward(chip.dataset.id); });
  body.addEventListener("focusout", (e) => { if (e.target.closest?.(".pg-chip")) forward(null); });
})();
