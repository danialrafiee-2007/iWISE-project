// The models' progress from the first day to the last training (D-247), on the About page's first tab (D-311), laid out
// as a market's trading screen (D-313, after CoinMarketCap and Binance): a ticker of the model chosen (its latest value,
// its growth from its first measure, its first and best values, how many measures, its last decision row), its chart
// (an area under its line, a candle per measure from the value before it to the value it gave, green better, red worse,
// grey a first measure, its first value dotted across, its latest in a pill on the scale on the right, its target
// dashed) over a pane of how many models were measured each day, and beside it the list of every model with its latest
// value and growth, a click choosing the one charted. "Growth %" draws every model's growth on one scale to compare
// them. The pointer (or the arrow keys) gives a line down and across, the value at the pointer on the scale, the day
// under the plot, and the day's measures; the chart is as tall as the window leaves, so it shows with no scrolling.
// Read from /api/progress (web/progress.py) when the tab opens and every 30 seconds while it is shown. Only measured
// values: nothing is drawn between two measures but the line that joins them.

(() => {
  const body = document.getElementById("progress-body");
  const live = document.getElementById("pg-live");
  const lastBox = document.getElementById("pg-last");
  const panel = document.getElementById("panel-progress");
  if (!body || !panel) return;
  // The About page opens on this tab (D-337), so the tab can be chosen while its page is hidden: the chart is read and
  // drawn when both are shown, the page as well as the tab.
  const page = panel.closest(".page") || panel;
  const visible = () => !panel.hidden && !page.hidden; // not "shown": paint() has its own
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const lang = () => (window.TG ? window.TG.lang : "en");
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang();
  const num = (x, digits = 3) => (x == null ? "–" : new Intl.NumberFormat(loc(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(x));
  const pct = (x, digits = 1) => new Intl.NumberFormat(loc(), { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(Math.abs(x));
  const signed = (x, digits = 1) => `${x > 0.00005 ? "+" : x < -0.00005 ? "−" : ""}${pct(x, digits)}`;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const day = (iso) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
  // With its hour where the date has one; a day with no hour (a model fitted on a day, D-309) is told with its year only.
  const dateText = (iso, time = false) => new Intl.DateTimeFormat(loc(), time && iso.length > 10
    ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }
    : time ? { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }
    : { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(time && iso.length > 10 ? iso : day(iso)));
  const dayText = (t, year = false) => dateText(new Date(t).toISOString().slice(0, 10), year);
  const REFRESH = 30000;
  const UP = "#16c784", DOWN = "#ea3943", FLAT = "#8fa39b", GOLD = "#f0b90b";
  // Each model's colour in "Growth %", light on the dark plot.
  const COLORS = ["#5fe3a1", "#7fb2ff", "#ffb27a", "#c9a2ff", "#ff8fb8", "#5fd6e3", "#ffd27a", "#a8e07a", "#ff7a6e", "#9aa8ff",
    "#e0a37a", "#7ee0b0", "#d29cf0", "#ffa65c", "#56c8d6", "#e8c56a", "#ff9ab0", "#8fc0ff", "#c2e07a", "#f0a07a", "#6fd1a8", "#b8b4ff", "#ffc2a0"];
  const RIGHT = 70, VOL = 54, AXIS = 24, TOP = 14, LEFT = 10; // the scale, the measures' pane, the days, the margins
  let data = null, raw = "", readAt = null, timer = 0;
  let pick = "guardian", mode = "value", look = "candles", fresh = true;
  let geo = null, at = -1; // the drawn chart, for the pointer; the day shown

  const value = (m) => (m.before == null ? num(m.after) : `${num(m.before)} → ${num(m.after)}`);
  const alsoHTML = (s) => (s.also || []).map((a) => `${esc(tr(a.part))} <span dir="ltr">${esc(value(a))}</span>`).join(" · ");
  function kind(line, s) {
    if (line.status === "below_target") return "short";
    if (s.before == null || s.after === s.before) return "first";
    return (s.after > s.before) === (line.better !== "lower") ? "up" : "down";
  }
  const colourOf = (k) => (k === "up" ? UP : k === "down" ? DOWN : k === "short" ? GOLD : FLAT);
  // A value's growth on its line: its change from the line's first measure as a share of it, in the line's good direction.
  const baseOf = (line) => line.steps[0].before ?? line.steps[0].after;
  function growth(line, v) {
    const from = baseOf(line);
    if (v == null || !from) return 0;
    const g = (v - from) / Math.abs(from);
    return line.better === "lower" ? -g : g;
  }
  const grows = (line) => line.steps.length > 1 || line.steps[0].before != null;
  const lines = () => data.lines.filter((l) => l.steps.length);
  const chosen = () => lines().find((l) => l.id === pick) || lines()[0];
  const best = (line) => line.steps.map((s) => s.after).reduce((a, b) => ((line.better === "lower" ? b < a : b > a) ? b : a));
  // A scale's ticks: a round step that gives five to seven lines.
  function ticks(lo, hi) {
    const rough = (hi - lo) / 6.5, mag = 10 ** Math.floor(Math.log10(rough)), step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= rough);
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return { out, step };
  }

  // ---- The screen: the ticker, the chart and the list ----
  function draw() {
    if (!data) return;
    const keep = body.querySelector(".pg-market")?.scrollTop || 0; // the list stays where it was over a redraw (D-336)
    const line = chosen();
    if (lastBox) lastBox.innerHTML = lastLines();
    const last = line.steps[line.steps.length - 1], g = growth(line, last.after), k = grows(line) ? (g > 0 ? "up" : g < 0 ? "down" : "first") : "first";
    const seg = (name, now, options) => `<div class="pg-seg" role="group">${options.map(([v, key]) => `<button type="button" data-${name}="${v}" aria-pressed="${now === v}">${esc(tr(key))}</button>`).join("")}</div>`;
    body.innerHTML = `<div class="pg-term">
      <div class="pg-ticker">
        <div class="pg-sym" title="${esc(tr(line.role))}"><b dir="ltr">${esc(line.tag)}</b><span dir="ltr">${esc(line.name)}</span><small>${esc(tr(line.metric))}</small></div>
        <div class="pg-price ${k}" dir="ltr">${num(last.after)}</div>
        <div class="pg-chg ${k}" dir="ltr">${grows(line) ? esc(signed(g)) : esc(tr("html.pg.first"))}</div>
        <dl class="pg-stats">
          <div><dt>${esc(tr("html.pg.first"))}</dt><dd dir="ltr">${num(baseOf(line))}</dd></div>
          <div><dt>${esc(tr("html.pg.best"))}</dt><dd dir="ltr">${num(best(line))}</dd></div>
          <div><dt>${esc(tr("html.pg.count"))}</dt><dd>${new Intl.NumberFormat(loc()).format(line.steps.length)}</dd></div>
          <div><dt>${esc(tr("html.pg.lastStep"))}</dt><dd><span dir="ltr">${esc(last.d || last.version || "")}</span> · ${esc(dateText(last.date))}</dd></div>
        </dl>
        <div class="pg-tools">${seg("mode", mode, [["value", "html.pg.mode.value"], ["growth", "html.pg.mode.growth"]])}${seg("look", look, [["candles", "html.pg.view.candles"], ["line", "html.pg.view.line"]])}</div>
      </div>
      <div class="pg-main">
        <div class="pg-canvas" dir="ltr"><svg role="img" aria-label="${esc(tr("html.pg.chart"))}"></svg><div class="pg-ohlc"></div><div class="pg-tip" hidden></div></div>
        <div class="pg-market" role="listbox" aria-label="${esc(tr("html.pg.list"))}">
          <div class="pg-market-head" aria-hidden="true"><span>${esc(tr("html.pg.list"))}</span><span>${esc(tr("html.pg.col.last"))}</span><span>${esc(tr("html.pg.col.growth"))}</span></div>
          ${lines().map((l) => {
            const s = l.steps[l.steps.length - 1], gg = growth(l, s.after), kk = grows(l) ? (gg > 0 ? "up" : gg < 0 ? "down" : "first") : "first";
            return `<button type="button" class="pg-coin" role="option" data-id="${esc(l.id)}" aria-selected="${l.id === line.id}" title="${esc(tr(l.role))}">`
              + `<span class="pg-coin-name"><b dir="ltr">${esc(l.tag)}</b><span dir="ltr">${esc(l.name)}</span></span>`
              + `<span class="pg-coin-last" dir="ltr">${num(s.after)}</span><span class="pg-coin-chg ${kk}" dir="ltr">${grows(l) ? esc(signed(gg)) : "—"}</span></button>`;
          }).join("")}
        </div>
      </div></div>`;
    paint();
    stamp();
    const market = body.querySelector(".pg-market");
    if (market) market.scrollTop = keep;
  }
  // A model chosen in the list moves up softly to the list's top, under its head, so it stays in sight (D-336): drawn
  // again, the list used to start from its top and a model chosen low in it fell out of sight.
  function lift() {
    const market = body.querySelector(".pg-market"), coin = market?.querySelector('.pg-coin[aria-selected="true"]');
    if (!coin) return;
    const head = market.querySelector(".pg-market-head")?.offsetHeight || 0;
    const top = market.scrollTop + coin.getBoundingClientRect().top - market.getBoundingClientRect().top - head;
    market.scrollTo({ top: Math.max(0, top), behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }

  // The chart, drawn at the canvas's own size so its lines and words stay crisp; as tall as the window leaves under it.
  function paint() {
    const canvas = body.querySelector(".pg-canvas"), svg = canvas?.querySelector("svg");
    if (!svg || !data || !visible()) return;
    const top = canvas.getBoundingClientRect().top + window.scrollY;
    const height = Math.round(Math.max(230, Math.min(470, window.innerHeight - top - 22)));
    canvas.style.height = `${height}px`;
    const market = body.querySelector(".pg-market");
    if (market) market.style.setProperty("--pg-h", `${height}px`);
    const W = Math.round(canvas.clientWidth), H = height;
    if (W < 50) return;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("width", W);
    svg.setAttribute("height", H);
    const line = chosen(), all = lines();
    // The days across: the chosen model's own, from a little before its first measure to today, as an asset's whole
    // range; in "Growth %" the project's, from its first day.
    const own = line.steps.map((s) => day(s.date)), lastDay = Math.max(Date.now(), ...all.flatMap((l) => l.steps.map((s) => day(s.date))));
    const room = Math.max(3 * 864e5, (lastDay - Math.min(...own)) * 0.08);
    const start = mode === "value" ? Math.min(...own) - room : day(data.start), end = lastDay + (mode === "value" ? room / 2 : 2 * 864e5);
    const week = (end - start) / 864e5 > 24 ? 7 : (end - start) / 864e5 > 10 ? 3 : 1; // the days named under the plot
    const plotR = W - RIGHT, priceB = H - AXIS - VOL - 6, volT = priceB + 6, volB = H - AXIS;
    const X = (t) => LEFT + ((t - start) / (end - start)) * (plotR - LEFT - 8);
    const crisp = (v) => Math.round(v) + 0.5;
    // What the price pane shows: the chosen model's values, or every model's growth.
    const shown = mode === "value" ? [line] : all.filter((l) => grows(l) || l.id === line.id);
    const val = (l, v) => (mode === "value" ? v : growth(l, v));
    const series = shown.map((l) => {
      let last = null;
      const candles = l.steps.map((s, j) => {
        const open = s.before != null ? val(l, s.before) : j ? last : val(l, s.after);
        const close = val(l, s.after);
        last = close;
        return { line: l, s, t: day(s.date), open, close, kind: kind(l, s) };
      });
      return { line: l, colour: mode === "value" ? null : COLORS[data.lines.indexOf(l) % COLORS.length], candles, on: l.id === line.id };
    });
    const values = series.flatMap((x) => x.candles.flatMap((c) => [c.open, c.close]));
    const target = mode === "value" ? [...line.steps].reverse().find((s) => s.target != null)?.target : null; // the latest
    if (target != null) values.push(target);
    if (mode === "growth") values.push(0);
    let lo = Math.min(...values), hi = Math.max(...values);
    const pad = Math.max((hi - lo) * 0.12, mode === "value" ? Math.abs(hi) * 0.02 || 0.01 : 0.04);
    lo -= pad; hi += pad;
    const scale = ticks(lo, hi);
    const Y = (v) => TOP + (1 - (v - lo) / (hi - lo)) * (priceB - TOP);
    const label = (v) => (mode === "value" ? num(v, scale.step < 0.01 ? 3 : 2) : signed(v, scale.step < 0.05 ? 1 : 0));
    let out = "";
    // The grid: the scale's lines and words on the right, a faint line a week, the days under the plot.
    out += scale.out.map((v) => `<line class="pg-grid" x1="${LEFT}" x2="${plotR}" y1="${crisp(Y(v))}" y2="${crisp(Y(v))}"/><text class="pg-yl" x="${plotR + 8}" y="${(Y(v) + 4).toFixed(1)}">${esc(label(v))}</text>`).join("");
    for (let t = Math.ceil(start / 864e5) * 864e5; t <= end; t += week * 864e5) {
      out += `<line class="pg-grid v" x1="${crisp(X(t))}" x2="${crisp(X(t))}" y1="${TOP}" y2="${volB}"/><text class="pg-xl day" x="${X(t).toFixed(1)}" y="${H - 8}" text-anchor="middle">${esc(dayText(t))}</text>`;
    }
    out += `<line class="pg-sep" x1="${LEFT}" x2="${W}" y1="${crisp(volT - 3)}" y2="${crisp(volT - 3)}"/><line class="pg-sep" x1="${crisp(plotR)}" x2="${crisp(plotR)}" y1="0" y2="${H}"/>`;
    const now = X(Date.now());
    out += `<line class="pg-today" x1="${crisp(now)}" x2="${crisp(now)}" y1="${TOP}" y2="${volB}"/><text class="pg-xl today" x="${(now - 4).toFixed(1)}" y="${TOP + 10}" text-anchor="end">${esc(tr("html.pg.today"))}</text>`;
    // The first value dotted across (the market's opening price), the target dashed, in value mode; 0% in "Growth %".
    if (mode === "value") {
      const y0 = Y(baseOf(line));
      out += `<line class="pg-open" x1="${LEFT}" x2="${plotR}" y1="${crisp(y0)}" y2="${crisp(y0)}"/>`;
      if (target != null) out += `<line class="pg-target" x1="${LEFT}" x2="${plotR}" y1="${crisp(Y(target))}" y2="${crisp(Y(target))}"/><text class="pg-yl gold" x="${LEFT + 4}" y="${(Y(target) - 5).toFixed(1)}">${esc(tr("html.pg.target", { v: num(target) }))}</text>`;
    } else {
      out += `<line class="pg-open" x1="${LEFT}" x2="${plotR}" y1="${crisp(Y(0))}" y2="${crisp(Y(0))}"/>`;
    }
    // The measures' pane: how many models were measured each day, the chosen model's days in its candles' colours.
    const counts = new Map();
    for (const l of all) for (const s of l.steps) counts.set(day(s.date), (counts.get(day(s.date)) || 0) + 1);
    const perDay = (plotR - LEFT) / ((end - start) / 864e5); // a day's width, for the bars' and the candles'
    const most = Math.max(1, ...counts.values()), bw = Math.max(4, Math.min(14, perDay * 0.55));
    const mine = new Map(line.steps.map((s) => [day(s.date), kind(line, s)]));
    for (const [t, n] of counts) {
      if (t < start || t > end) continue;
      const h = Math.max(2, (n / most) * (VOL - 8)), k = mine.get(t);
      out += `<rect class="pg-vol${k ? ` mine ${k}` : ""}" x="${(X(t) - bw / 2).toFixed(1)}" y="${(volB - h).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5"/>`;
    }
    out += `<text class="pg-xl vol" x="${LEFT + 4}" y="${volT + 10}">${esc(tr("html.pg.vol"))} · ${new Intl.NumberFormat(loc()).format(most)}</text>`;
    // The lines: the chosen one over an area that fades to the foot, the others thin in "Growth %".
    const cw = Math.max(7, Math.min(18, perDay * 0.7));
    const sideBy = new Map();
    for (const x of series) for (const c of x.candles) sideBy.set(c.t, [...(sideBy.get(c.t) || []), c]);
    for (const x of series) for (const c of x.candles) c.x = X(c.t);
    const ordered = [...series].sort((a, b) => a.on - b.on);
    for (const x of ordered) {
      const pts = x.candles.map((c) => [c.x, Y(c.close)]);
      if (x.candles[0].open !== x.candles[0].close) pts.unshift([x.candles[0].x - 0.01, Y(x.candles[0].open)]);
      const d = pts.map(([px, py], i) => `${i ? "L" : "M"}${px.toFixed(1)},${py.toFixed(1)}`).join(" ");
      const up = growth(x.line, x.line.steps[x.line.steps.length - 1].after) >= 0;
      const tone = x.colour || (up ? UP : DOWN);
      if (x.on) {
        const fade = `pg-fade-${String(x.line.id).replace(/\W/g, "")}`;
        out += `<defs><linearGradient id="${fade}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${tone}" stop-opacity="0.32"/><stop offset="1" stop-color="${tone}" stop-opacity="0"/></linearGradient></defs>`;
        const area = `${d} L${pts[pts.length - 1][0].toFixed(1)},${priceB} L${pts[0][0].toFixed(1)},${priceB} Z`;
        out += `<path class="pg-area${fresh ? " enter" : ""}" d="${area}" fill="url(#${fade})"/><path class="pg-glow" d="${d}" stroke="${tone}"/>`;
      }
      out += `<path class="pg-line${x.on ? " on" : ""}${fresh && x.on ? " enter" : ""}" d="${d}" stroke="${tone}" pathLength="1"/>`;
      if (look === "line" || !x.on) {
        out += x.candles.map((c) => `<circle class="pg-pt${x.on ? " on" : ""}" cx="${c.x.toFixed(1)}" cy="${Y(c.close).toFixed(1)}" r="${x.on ? 3.5 : 2.2}" fill="${tone}" data-t="${c.t}"/>`).join("");
      }
    }
    const mark = series.find((x) => x.on);
    if (look === "candles" && mark) {
      out += mark.candles.map((c, i) => {
        const y1 = Y(Math.max(c.open, c.close)), y2 = Y(Math.min(c.open, c.close)), h = Math.max(2.5, y2 - y1), tone = colourOf(c.kind);
        return `<g class="pg-candle ${c.kind}${fresh ? " enter" : ""}" data-t="${c.t}" style="--i:${i}"><line x1="${c.x.toFixed(1)}" x2="${c.x.toFixed(1)}" y1="${(y1 - 5).toFixed(1)}" y2="${(y1 + h + 5).toFixed(1)}" stroke="${tone}"/>`
          + `<rect x="${(c.x - cw / 2).toFixed(1)}" y="${y1.toFixed(1)}" width="${cw.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${tone}"/></g>`;
      }).join("");
    }
    // The chosen model's latest value in a pill on the scale, with a dotted line to it.
    if (mark) {
      const c = mark.candles[mark.candles.length - 1], y = Y(c.close);
      const tone = mode === "growth" ? mark.colour : colourOf(grows(line) ? (growth(line, c.s.after) >= 0 ? "up" : "down") : "first");
      out += `<line class="pg-lastline" x1="${c.x.toFixed(1)}" x2="${plotR}" y1="${crisp(y)}" y2="${crisp(y)}" stroke="${tone}"/>`
        + `<rect class="pg-tag" x="${plotR + 2}" y="${(y - 10).toFixed(1)}" width="${RIGHT - 4}" height="20" rx="4" fill="${tone}"/>`
        + `<text class="pg-tag-text" x="${plotR + RIGHT / 2}" y="${(y + 4).toFixed(1)}" text-anchor="middle">${esc(label(c.close))}</text>`;
    }
    // The pointer's lines and pills, and the surface that takes the pointer.
    out += `<g class="pg-cross"><line class="pg-cx" y1="${TOP}" y2="${volB}"/><line class="pg-cy" x1="${LEFT}" x2="${plotR}"/>`
      + `<rect class="pg-pill" x="${plotR + 2}" width="${RIGHT - 4}" height="20" rx="4"/><text class="pg-pill-text" x="${plotR + RIGHT / 2}" text-anchor="middle"></text>`
      + `<rect class="pg-pill" y="${H - AXIS + 2}" height="20" rx="4"/><text class="pg-pill-text" y="${H - AXIS + 16}" text-anchor="middle"></text></g>`
      + `<rect class="pg-touch" x="${LEFT}" y="${TOP}" width="${plotR - LEFT}" height="${volB - TOP}" tabindex="0" aria-label="${esc(tr("html.pg.pick"))}"/>`;
    svg.innerHTML = out;
    // A day's name that would be cut by the plot's edge is left out, its line kept (the first day's was cut in half).
    for (const name of svg.querySelectorAll("text.pg-xl.day")) {
      const box = name.getBBox();
      if (box.x < 0 || box.x + box.width > plotR) name.remove();
    }
    fresh = false;
    const days = mode === "value" ? line.steps.map((s) => day(s.date)) : [...sideBy.keys()];
    geo = { X, Y, lo, hi, priceB, volB, plotR, line, label, days: [...new Set(days)].sort((a, b) => a - b), sideBy };
    legend(-1);
  }

  // The legend at the top left, as the markets' "open, close, change": the chosen model's measure at the pointer, or its
  // latest when the pointer is away.
  function legend(index) {
    const box = body.querySelector(".pg-ohlc");
    if (!box || !geo) return;
    const line = geo.line, t = index >= 0 ? geo.days[index] : null;
    const s = t == null ? line.steps[line.steps.length - 1] : line.steps.find((x) => day(x.date) === t);
    if (!s) return;
    const k = kind(line, s), own = s.before ? ((s.after - s.before) / Math.abs(s.before)) * (line.better === "lower" ? -1 : 1) : null;
    box.innerHTML = `<b dir="ltr">${esc(line.tag)}</b><span>${esc(dateText(s.date))} · <span dir="ltr">${esc(s.d || s.version || "")}</span></span>`
      + `${s.before != null ? `<span>${esc(tr("html.pg.before"))} <i dir="ltr">${num(s.before)}</i></span>` : ""}<span>${esc(tr("html.pg.after"))} <i dir="ltr" class="${k}">${num(s.after)}</i></span>`
      + `${own != null ? `<span>${esc(tr("html.pg.change"))} <i dir="ltr" class="${k}">${esc(signed(own))}</i></span>` : ""}`
      + `${grows(line) ? `<span>${esc(tr("html.pg.growth"))} <i dir="ltr">${esc(signed(growth(line, s.after)))}</i></span>` : ""}`;
  }

  function lastLines() {
    const steps = data.lines.flatMap((l) => l.steps);
    const newest = steps.reduce((a, s) => (!a || s.date > a.date ? s : a), null);
    const parts = [];
    if (data.last) parts.push(tr("html.pg.lastTrain", { m: data.last.model, d: dateText(data.last.date, true) }));
    if (newest) parts.push(tr("html.pg.lastMeasure", { d: dateText(newest.date), row: newest.d || newest.version || "" }));
    return parts.map((p) => `<span>${esc(p)}</span>`).join("");
  }
  function stamp() {
    if (live && readAt) live.innerHTML = `<span class="pg-pulse" aria-hidden="true"></span>${esc(tr("html.pg.live", { t: new Intl.DateTimeFormat(loc(), { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(readAt) }))}`;
  }

  // Read again; a change redraws the screen and lights the live sign for a moment.
  async function read() {
    try {
      const response = await fetch("/api/progress", { cache: "no-store" });
      if (!response.ok) throw new Error(response.status);
      const text = await response.text();
      readAt = new Date();
      if (text !== raw) {
        const again = raw !== "";
        raw = text;
        data = JSON.parse(text);
        draw();
        if (again && live) { live.classList.remove("flash"); void live.offsetWidth; live.classList.add("flash"); }
      } else stamp();
    } catch {
      if (!data) body.innerHTML = `<p class="section-note">${esc(tr("html.pg.error"))}</p>`;
    }
  }
  function schedule() {
    clearTimeout(timer);
    if (!visible() || document.hidden) return;
    timer = setTimeout(async () => { await read(); schedule(); }, REFRESH);
  }
  const watch = new MutationObserver(() => {
    if (visible()) { fresh = true; if (data) requestAnimationFrame(paint); read(); schedule(); } else clearTimeout(timer);
  });
  watch.observe(panel, { attributes: true, attributeFilter: ["hidden"] });
  if (page !== panel) watch.observe(page, { attributes: true, attributeFilter: ["hidden"] });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && visible()) { read(); schedule(); } });
  if (visible()) { read(); schedule(); }
  if (window.TG) window.TG.onLang(draw);
  let sizing = 0;
  window.addEventListener("resize", () => { cancelAnimationFrame(sizing); sizing = requestAnimationFrame(paint); });

  // ---- The ticker's switches and the list ----
  body.addEventListener("click", (e) => {
    const coin = e.target.closest?.(".pg-coin"), m = e.target.closest?.("[data-mode]"), v = e.target.closest?.("[data-look]");
    if (coin) { pick = coin.dataset.id; fresh = true; draw(); lift(); body.querySelector(`.pg-coin[data-id="${CSS.escape(pick)}"]`)?.focus({ preventScroll: true }); }
    else if (m) { mode = m.dataset.mode; fresh = true; draw(); body.querySelector(`[data-mode="${mode}"]`)?.focus({ preventScroll: true }); }
    else if (v) { look = v.dataset.look; draw(); body.querySelector(`[data-look="${look}"]`)?.focus({ preventScroll: true }); }
  });
  body.addEventListener("keydown", (e) => {
    const coin = e.target.closest?.(".pg-coin");
    if (coin && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault();
      const all = [...body.querySelectorAll(".pg-coin")], i = all.indexOf(coin) + (e.key === "ArrowDown" ? 1 : -1);
      all[Math.max(0, Math.min(all.length - 1, i))]?.click();
    }
  });

  // ---- The pointer on the chart ----
  function point(index, y) {
    const svg = body.querySelector(".pg-canvas svg"), tip = body.querySelector(".pg-tip");
    if (!geo || !svg || !tip || !geo.days.length) return;
    at = Math.max(0, Math.min(geo.days.length - 1, index));
    const t = geo.days[at], x = geo.X(t);
    const mineThen = geo.line.steps.find((s) => day(s.date) === t);
    const yy = Math.max(TOP, Math.min(geo.priceB, y ?? geo.Y(mode === "value" && mineThen ? mineThen.after : (geo.lo + geo.hi) / 2)));
    const v = geo.lo + (1 - (yy - TOP) / (geo.priceB - TOP)) * (geo.hi - geo.lo);
    const cross = svg.querySelector(".pg-cross");
    cross.classList.add("on");
    const cx = cross.querySelector(".pg-cx"), cy = cross.querySelector(".pg-cy");
    cx.setAttribute("x1", Math.round(x) + 0.5); cx.setAttribute("x2", Math.round(x) + 0.5);
    cy.setAttribute("y1", Math.round(yy) + 0.5); cy.setAttribute("y2", Math.round(yy) + 0.5);
    const [pill, dayPill] = cross.querySelectorAll(".pg-pill"), [pillText, dayLabel] = cross.querySelectorAll(".pg-pill-text");
    pill.setAttribute("y", yy - 10); pillText.setAttribute("y", yy + 4); pillText.textContent = geo.label(v);
    const words = dayText(t, true), wide = words.length * 6.6 + 18;
    dayLabel.textContent = words; dayLabel.setAttribute("x", x);
    dayPill.setAttribute("x", Math.max(2, Math.min(geo.plotR - wide, x - wide / 2))); dayPill.setAttribute("width", wide);
    svg.querySelectorAll(".pg-candle, .pg-pt").forEach((c) => c.classList.toggle("lit", +c.dataset.t === t));
    legend(mineThen ? geo.days.indexOf(t) : -1);
    // The box: every model measured that day in "Growth %"; the chosen one's measure in "Value".
    const here = (geo.sideBy.get(t) || []).filter((c) => mode === "growth" || c.line === geo.line);
    tip.innerHTML = `<p class="pg-tip-day">${esc(words)}</p>${here.map((c) => {
      const line = c.line, s = c.s, k = kind(line, s);
      const own = s.before ? Math.abs((s.after - s.before) / s.before) : 0;
      const dot = mode === "growth" ? COLORS[data.lines.indexOf(line) % COLORS.length] : colourOf(k);
      return `<div class="pg-tip-row"><i style="background:${dot}"></i><div><b dir="ltr">${esc(line.tag)} · ${esc(line.name)}</b>`
        + `<span><span dir="ltr">${esc(value(s))}</span>${s.before == null ? "" : ` <em class="${k}">${esc(tr(k === "down" ? "html.pg.worse" : "html.pg.better", { p: pct(own) }))}</em>`}</span>`
        + `<span class="pg-tip-small"><span dir="ltr">${esc(s.d || s.version || "")}</span>${s.with ? ` · ${esc(tr("html.pg.with", { m: s.with }))}` : ""}${grows(line) ? ` · ${esc(tr("html.pg.growth"))} <span dir="ltr">${esc(signed(growth(line, s.after)))}</span>` : ""}</span>`
        + `${s.also?.length ? `<span class="pg-tip-small">${alsoHTML(s)}</span>` : ""}${s.note ? `<span class="pg-tip-small">${esc(tr(s.note))}</span>` : ""}</div></div>`;
    }).join("")}`;
    tip.hidden = !here.length;
    const box = body.querySelector(".pg-canvas").getBoundingClientRect(), r = svg.getBoundingClientRect();
    const px = r.left - box.left + x, py = r.top - box.top + yy;
    const left = px + 16 + tip.offsetWidth > geo.plotR ? px - 16 - tip.offsetWidth : px + 16;
    tip.style.left = `${Math.max(4, left)}px`;
    tip.style.top = `${Math.max(34, Math.min(box.height - tip.offsetHeight - 30, py - tip.offsetHeight / 2))}px`;
  }
  function away() {
    body.querySelector(".pg-cross")?.classList.remove("on");
    const tip = body.querySelector(".pg-tip");
    if (tip) tip.hidden = true;
    body.querySelectorAll(".pg-candle.lit, .pg-pt.lit").forEach((c) => c.classList.remove("lit"));
    legend(-1);
    at = -1;
  }
  const nearest = (x) => geo.days.reduce((b, t, i) => (Math.abs(geo.X(t) - x) < Math.abs(geo.X(geo.days[b]) - x) ? i : b), 0);
  // One redraw of the pointer's lines a frame, however fast the pointer moves.
  let moving = 0, lastMove = null;
  body.addEventListener("pointermove", (e) => {
    if (!e.target.classList?.contains("pg-touch") || !geo) return;
    lastMove = e;
    if (moving) return;
    moving = requestAnimationFrame(() => {
      moving = 0;
      const r = lastMove.target.ownerSVGElement.getBoundingClientRect();
      point(nearest(lastMove.clientX - r.left), lastMove.clientY - r.top);
    });
  });
  body.addEventListener("pointerout", (e) => { if (e.target.classList?.contains("pg-touch")) { cancelAnimationFrame(moving); moving = 0; away(); } });
  body.addEventListener("focusin", (e) => { if (e.target.classList?.contains("pg-touch") && geo) point(at < 0 ? geo.days.length - 1 : at); });
  body.addEventListener("focusout", (e) => { if (e.target.classList?.contains("pg-touch")) away(); });
  body.addEventListener("keydown", (e) => {
    if (!e.target.classList?.contains("pg-touch") || !geo) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); point((at < 0 ? geo.days.length - 1 : at) + (e.key === "ArrowRight" ? 1 : -1)); }
    else if (e.key === "Escape") away();
  });
})();
