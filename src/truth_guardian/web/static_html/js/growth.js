// About's Progress tab, under How the models got better (D-461): every list of the Improvement page as candles of an
// hour each (the count it held when the hour began, the count when it ended; green when it grew), the last 48 hours,
// read from /api/improve/growth (rag/improve.py's growth) when the tab is shown and every 30 seconds while it is. It
// opens on the questions asked again online (the documents' weak answers and the encyclopedia bot's questions); the
// list beside the chart chooses another, as on the chart above, and its button opens every question on /improve.

(() => {
  const body = document.getElementById("growth-body");
  const panel = document.getElementById("panel-progress");
  if (!body || !panel) return;
  const page = panel.closest(".page") || panel;
  const visible = () => !panel.hidden && !page.hidden;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const LISTS = ["requery", "unanswered", "flagged", "online", "learned", "disagree", "state", "waiting", "versions"];
  const SPAN = 48; // hours drawn; what came before is the first candle's opening
  let data = null, timer = null, busy = false;
  let chosen = "requery";

  // The hours from the first any list has (at most SPAN before the last) to the last, as "YYYY-MM-DD HH".
  function hours() {
    const keys = [...new Set(LISTS.flatMap((l) => Object.keys(data[l] || {})))].sort();
    if (!keys.length) return [];
    const at = (k) => Date.parse(`${k.replace(" ", "T")}:00:00Z`);
    const last = at(keys[keys.length - 1]), first = Math.max(at(keys[0]), last - (SPAN - 1) * 3600e3);
    const out = [];
    for (let t = first; t <= last; t += 3600e3) out.push(new Date(t).toISOString().slice(0, 13).replace("T", " "));
    return out;
  }
  // A list's candles over those hours: its count when each began and when each ended.
  function series(list, hrs) {
    const per = data[list] || {};
    let total = Object.entries(per).filter(([k]) => k < hrs[0]).reduce((a, [, n]) => a + n, 0);
    return hrs.map((h) => { const open = total; total += per[h] || 0; return { h, open, close: total }; });
  }

  function chart(c, W) {
    const H = 380, L = 10, R = 54, T = 16, B = 28, w = (W - L - R) / c.length;
    const hi = Math.max(1, c[c.length - 1].close) * 1.08, lo = Math.max(0, c[0].open * 0.92);
    const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo || 1));
    const x = (i) => L + w * i + w / 2;
    const grid = [0, 0.5, 1].map((f) => lo + (hi - lo) * f).map((v) => `<line class="pg-grid" x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/>`
      + `<text class="pg-yl" x="${W - R + 6}" y="${(y(v) + 4).toFixed(1)}">${Math.round(v)}</text>`).join("");
    // An hour's label every 90 pixels or so, its day written when the day changes.
    const step = Math.max(1, Math.ceil(c.length / Math.max(1, Math.floor((W - L - R) / 90))));
    let shownDay = "";
    const labels = c.map((k, i) => {
      if (i % step) return "";
      const dayOf = k.h.slice(5, 10), text = dayOf === shownDay ? `${k.h.slice(11)}:00` : `${dayOf} ${k.h.slice(11)}:00`;
      shownDay = dayOf;
      return `<text class="pg-xl" x="${x(i).toFixed(1)}" y="${H - 9}" text-anchor="${i ? "middle" : "start"}" lang="en" dir="ltr">${esc(text)}</text>`;
    }).join("");
    const line = c.map((k, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(k.close).toFixed(1)}`).join("");
    const candles = c.map((k, i) => {
      const up = k.close > k.open, top = y(k.close), height = Math.max(2, y(k.open) - top);
      return `<rect x="${(x(i) - Math.max(1, w * 0.3)).toFixed(1)}" y="${(up ? top : top - 1).toFixed(1)}" width="${Math.max(2, w * 0.6).toFixed(1)}" height="${height.toFixed(1)}" rx="1"`
        + ` fill="${up ? "#16c784" : "#8a9d96"}"><title>${esc(k.h)}:00 · ${k.open} → ${k.close}</title></rect>`;
    }).join("");
    return `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(tr(`html.improve.${chosen}.t`))}">${grid}`
      + `<path d="${line}" fill="none" stroke="#16c784" stroke-opacity="0.45" stroke-width="1.5"/>${candles}${labels}</svg>`;
  }

  function draw() {
    if (!data) return;
    const hrs = hours();
    if (!hrs.length) { body.innerHTML = `<p class="section-note">${esc(tr("html.growth.empty"))}</p>`; return; }
    const keep = body.querySelector(".pg-market")?.scrollTop || 0;
    const c = series(chosen, hrs), end = c[c.length - 1], gained = end.close - end.open;
    body.innerHTML = `<div class="pg-term">
      <div class="pg-ticker"><div class="pg-sym"><b>LIVE</b><span>${esc(tr(`html.improve.${chosen}.t`))}</span><small>${esc(tr("html.growth.lead"))}</small></div>
        <span class="pg-price up" lang="en" dir="ltr">${end.close}</span><span class="pg-chg ${gained ? "up" : "first"}">${esc(tr("html.growth.hour", { n: gained }))}</span></div>
      <div class="pg-main"><div class="pg-canvas"></div>
        <div class="pg-market" role="listbox" aria-label="${esc(tr("html.ab.grown.title"))}">
          <div class="pg-market-head" aria-hidden="true"><span>${esc(tr("html.ab.grown.title"))}</span><span>${esc(tr("html.pg.col.last"))}</span><span>${esc(tr("html.pg.col.growth"))}</span></div>
          ${LISTS.map((l) => {
            const s = series(l, hrs), e = s[s.length - 1];
            return `<button type="button" class="pg-coin" role="option" data-list="${l}" aria-selected="${l === chosen}"><span class="pg-coin-name"><span>${esc(tr(`html.improve.${l}.t`))}</span></span>`
              + `<span class="pg-coin-last" lang="en" dir="ltr">${e.close}</span><span class="pg-coin-chg ${e.close > e.open ? "up" : "first"}" lang="en" dir="ltr">+${e.close - e.open}</span></button>`;
          }).join("")}
        </div></div></div>
      <p class="section-note growth-note">${esc(tr("html.ab.grown.note"))}</p>
      <p><a class="btn-accent btn-small" href="/improve">${esc(tr("html.ab.grown.see"))}</a></p>`;
    // the chart as wide as its place turned out, so its words are not stretched
    const canvas = body.querySelector(".pg-canvas");
    canvas.innerHTML = chart(c, Math.max(320, canvas.clientWidth));
    const market = body.querySelector(".pg-market");
    if (market) market.scrollTop = keep;
  }

  async function read() {
    if (busy || !visible()) return;
    busy = true;
    try {
      const res = await fetch("/api/improve/growth", { cache: "no-store" });
      if (res.ok) { data = await res.json(); draw(); }
    } catch (e) {
      // the chart keeps its last reading until the next one
    } finally {
      busy = false;
    }
  }
  function tick() {
    clearInterval(timer);
    timer = null;
    if (!visible()) return;
    read();
    timer = setInterval(read, 30000);
  }

  body.addEventListener("click", (e) => {
    const coin = e.target.closest(".pg-coin[data-list]");
    if (!coin) return;
    chosen = coin.dataset.list;
    draw();
  });
  new MutationObserver(tick).observe(panel, { attributes: true, attributeFilter: ["hidden"] });
  new MutationObserver(tick).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  window.addEventListener("resize", () => { if (visible()) draw(); });
  tick();
  if (window.TG) window.TG.onLang(draw);
})();
