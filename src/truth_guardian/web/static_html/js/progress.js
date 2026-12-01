// The models' progress from the first day to the last training (D-247), on Model performance's Progress tab: a timeline
// of every measured step, one row per model, and a card per model from its first measure to its latest. Read from
// /api/progress (web/progress.py) when the tab opens and again every 30 seconds while it is shown, so a new model
// version or a newly recorded step appears without reloading the page. Only measured values: nothing is drawn between
// two measures but the line that joins them on a model's row.

(() => {
  const body = document.getElementById("progress-body");
  const live = document.getElementById("pg-live");
  const panel = document.getElementById("panel-progress");
  if (!body || !panel) return;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const lang = () => (window.TG ? window.TG.lang : "en");
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang();
  const num = (x, digits = 3) => (x == null ? "–" : new Intl.NumberFormat(loc(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(x));
  const pct = (x) => new Intl.NumberFormat(loc(), { style: "percent", maximumFractionDigits: 0 }).format(Math.abs(x));
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const day = (iso) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
  const dateText = (iso, time = false) => new Intl.DateTimeFormat(loc(), time
    ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }
    : { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(time ? iso : day(iso)));
  const REFRESH = 30000;
  let data = null, raw = "", readAt = null, timer = 0;

  // A step is better, worse or the first measure, by its line's direction; a line that missed its target says so.
  function kind(line, s) {
    if (line.status === "below_target") return "short";
    if (s.before == null) return "first";
    if (s.after === s.before) return "same";
    return (s.after > s.before) === (line.better !== "lower") ? "up" : "down";
  }
  // The change from the first measure to the latest, as a share of the first, counted in the line's good direction.
  function gain(line) {
    const first = line.steps[0], last = line.steps[line.steps.length - 1];
    const from = first.before ?? first.after;
    if (from == null || !from || first === last && first.before == null) return null;
    const g = (last.after - from) / Math.abs(from);
    return line.better === "lower" ? -g : g;
  }

  // ---- The timeline: days from the project's first to today across, one row per model, a dot per measure ----
  function timeline() {
    const lines = data.lines.filter((l) => l.steps.length);
    const start = day(data.start), end = Math.max(Date.now(), ...lines.flatMap((l) => l.steps.map((s) => day(s.date)))) + 2 * 864e5;
    const W = 960, LEFT = 200, RIGHT = 24, TOP = 26, ROW = 30, H = TOP + lines.length * ROW + 40;
    const X = (t) => LEFT + ((t - start) / (end - start)) * (W - LEFT - RIGHT);
    const weeks = [];
    for (let t = start; t <= end; t += 7 * 864e5) weeks.push(t);
    const grid = weeks.map((t) => `<line class="pg-week" x1="${X(t)}" x2="${X(t)}" y1="${TOP - 6}" y2="${H - 34}"/><text class="pg-axis" x="${X(t)}" y="${H - 16}" text-anchor="middle">${esc(dateText(new Date(t).toISOString()))}</text>`).join("");
    const now = X(Date.now());
    const rows = lines.map((line, i) => {
      const y = TOP + i * ROW + ROW / 2;
      const xs = line.steps.map((s) => X(day(s.date)));
      const dots = line.steps.map((s, j) => `<circle class="pg-dot ${kind(line, s)}" cx="${xs[j]}" cy="${y}" r="6" tabindex="0" data-l="${data.lines.indexOf(line)}" data-s="${j}"/>`).join("");
      return `<g class="pg-row"><rect class="pg-band" x="0" y="${y - ROW / 2}" width="${W}" height="${ROW}" rx="8"/>
        <text class="pg-label" x="12" y="${y + 4}"><tspan class="pg-label-tag">${esc(line.tag)}</tspan><tspan dx="8">${esc(line.name)}</tspan></text>
        ${xs.length > 1 ? `<line class="pg-track" x1="${xs[0]}" x2="${xs[xs.length - 1]}" y1="${y}" y2="${y}"/>` : ""}${dots}</g>`;
    }).join("");
    return `<figure class="chart-box pg-timeline"><figcaption class="chart-title">${esc(tr("html.pg.timeline"))}</figcaption>
      <ul class="pg-legend">${["up", "down", "first", "short"].map((k) => `<li><span class="pg-key ${k}"></span>${esc(tr(`html.pg.key.${k}`))}</li>`).join("")}</ul>
      <div class="pg-plot" dir="ltr"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(tr("html.pg.timeline"))}">${grid}
        <line class="pg-now" x1="${now}" x2="${now}" y1="${TOP - 8}" y2="${H - 34}"/><text class="pg-axis now" x="${now}" y="14" text-anchor="middle">${esc(tr("html.pg.today"))}</text>
        ${rows}</svg><div class="pg-tip" hidden></div></div></figure>`;
  }

  // A small line of a model's measures in order, its target dashed when it has one.
  function spark(line) {
    const values = [line.steps[0].before, ...line.steps.map((s) => s.after)].filter((v) => v != null);
    const target = line.steps.find((s) => s.target != null)?.target;
    const all = target == null ? values : [...values, target];
    const lo = Math.min(...all), hi = Math.max(...all), W = 120, H = 34;
    const Y = (v) => (hi === lo ? H / 2 : 4 + (1 - (v - lo) / (hi - lo)) * (H - 8));
    const X = (i) => (values.length === 1 ? W / 2 : 4 + (i / (values.length - 1)) * (W - 8));
    const pts = values.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ");
    return `<svg class="pg-spark" viewBox="0 0 ${W} ${H}" aria-hidden="true">${target == null ? "" : `<line class="pg-target" x1="0" x2="${W}" y1="${Y(target)}" y2="${Y(target)}"/>`}
      <polyline points="${pts}"/>${values.map((v, i) => `<circle cx="${X(i)}" cy="${Y(v)}" r="2.6"/>`).join("")}</svg>`;
  }

  function cards() {
    return `<div class="pg-cards">${data.lines.filter((l) => l.steps.length).map((line) => {
      const first = line.steps[0], last = line.steps[line.steps.length - 1];
      const from = first.before ?? (line.steps.length > 1 ? first.after : null);
      const g = gain(line);
      const status = line.status === "below_target" ? "short" : "ok";
      const target = last.target != null ? `<span class="pg-from">${esc(tr("html.pg.target", { v: num(last.target) }))}</span>` : "";
      const change = g == null ? "" : `<span class="pg-gain ${g >= 0 ? "up" : "down"}">${esc(tr(g >= 0 ? "html.pg.better" : "html.pg.worse", { p: pct(g) }))}</span>`;
      const installed = line.model && data.built?.[line.model] ? `<span>${esc(tr("html.pg.built", { d: dateText(data.built[line.model], true) }))}</span>` : "";
      return `<article class="pg-card ${status}">
        <header><span class="pg-tag" dir="ltr">${esc(line.tag)}</span><b dir="ltr">${esc(line.name)}</b><span class="pg-status ${status}">${esc(tr(status === "ok" ? "html.pg.accepted" : "html.pg.below"))}</span></header>
        <p class="pg-role">${esc(tr(line.role))}</p>
        <div class="pg-value"><span class="pg-big">${num(last.after)}</span>${from != null ? `<span class="pg-from">${esc(tr("html.pg.from", { v: num(from) }))}</span>` : ""}${target}${change}</div>
        ${spark(line)}
        <p class="pg-metric">${esc(tr(line.metric))}</p>
        <p class="pg-rows">${line.steps.map((s) => `<span dir="ltr">${esc(s.d || s.version || "")}</span> ${esc(dateText(s.date))}`).join(" · ")}${installed ? " · " + installed : ""}</p>
      </article>`;
    }).join("")}</div>`;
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
    body.innerHTML = `<div class="pg-last">${lastLines()}</div>${timeline()}${cards()}`;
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

  // A dot names its model, its decision row, its day and its measure before and after, under the pointer or the keyboard.
  function tipOn(dot) {
    const plot = dot.closest(".pg-plot"), tip = plot?.querySelector(".pg-tip");
    const line = data?.lines[+dot.dataset.l], s = line?.steps[+dot.dataset.s];
    if (!tip || !s) return;
    const value = s.before == null ? num(s.after) : `${num(s.before)} → ${num(s.after)}`;
    tip.innerHTML = `<b>${esc(line.tag)} · ${esc(line.name)}</b><div>${esc(s.d || "")}${s.with ? ` · ${esc(tr("html.pg.with", { m: s.with }))}` : ""} · ${esc(dateText(s.date))}</div><div>${esc(tr(line.metric))}: <span dir="ltr">${esc(value)}</span></div>${s.target != null ? `<div>${esc(tr("html.pg.target", { v: num(s.target) }))}</div>` : ""}`;
    const box = plot.getBoundingClientRect(), r = dot.getBoundingClientRect();
    tip.hidden = false;
    tip.style.left = `${Math.min(box.width - tip.offsetWidth - 4, Math.max(4, r.left - box.left - tip.offsetWidth / 2))}px`;
    tip.style.top = `${r.top - box.top - tip.offsetHeight - 10}px`;
  }
  const tipOff = (dot) => { const tip = dot.closest(".pg-plot")?.querySelector(".pg-tip"); if (tip) tip.hidden = true; };
  body.addEventListener("pointerover", (e) => { if (e.target.classList?.contains("pg-dot")) tipOn(e.target); });
  body.addEventListener("pointerout", (e) => { if (e.target.classList?.contains("pg-dot")) tipOff(e.target); });
  body.addEventListener("focusin", (e) => { if (e.target.classList?.contains("pg-dot")) tipOn(e.target); });
  body.addEventListener("focusout", (e) => { if (e.target.classList?.contains("pg-dot")) tipOff(e.target); });
})();
