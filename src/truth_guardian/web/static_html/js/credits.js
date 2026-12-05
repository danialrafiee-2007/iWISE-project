// The About page's models and its sources and licences (D-276), read from the project's own files each time the page
// opens: /api/about/models (the models web/lineup.py runs here, with NOTICE's words for the team's own) and /api/credits
// (docs/CREDITS.md's tables, LICENSE's opening, where the AI tools used are listed). Names, links, licences and what
// each is used for stay in English, as their makers and CREDITS.md write them; headings and column names follow the
// page's language.

(() => {
  const page = document.querySelector('.page[data-page="about"]');
  const body = document.getElementById("credits-body");
  const foot = document.getElementById("credits-foot");
  const models = document.getElementById("about-models-body");
  if (!page || !body || !models) return;
  const tr = (key) => (window.TG ? window.TG.t(key) : key);
  const known = (key, fallback) => { const text = tr(key); return text === key ? fallback : text; };
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const en = (s) => `<span lang="en" dir="ltr">${esc(s)}</span>`;
  const link = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" lang="en" dir="ltr">${esc(text)}</a>`;
  // Each group is a card, as How it works draws its stages (D-284): its name, how many it lists and its first names; a
  // click opens its whole list, with each one's link, licence and use, in a window like the code map's (D-207).
  const dialog = document.getElementById("cr-dialog");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const trn = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  let credits = null, rows = null, failed = false, shown = null;

  function drawModels() {
    if (!rows) {
      models.innerHTML = `<tr><td colspan="5" class="cr-wait">${esc(failed ? tr("html.cr.error") : "…")}</td></tr>`;
      return;
    }
    // A model not trained by the team that came for a reason the page tells (TG5's offline reader, D-273) says why first.
    // A row that is here but not usable says why in its note (TG_PROFILES fitted for an earlier TG_FUSION, D-278).
    const improved = (r) => `${r.why ? `<span class="ab-why">${esc(tr(`html.ab.${r.why}why`))}</span>` : ""}${r.improved ? en(r.improved) : r.why ? "" : "–"}`;
    models.innerHTML = rows.map((r) => `<tr class="${r.team ? "ab-team" : "ab-used"}${r.present ? "" : " ab-absent"}">
      <td>${esc(known(`html.role.${r.role}`, r.role))}</td>
      <td>${en(r.model)}${r.team ? ` <span class="own">${esc(tr("html.ownModel"))}</span>` : ""}${r.note ? `<small class="ab-note">${en(r.note)}</small>` : ""}${r.present || r.note ? "" : `<small class="ab-missing">${esc(tr("html.ab.missing"))}</small>`}</td>
      <td>${r.base ? en(r.base) : `<span class="ab-asis">${esc(tr(r.team ? "html.ab.own" : "html.ab.asIs"))}</span>`}</td>
      <td>${improved(r)}</td>
      <td class="ab-lic">${r.licence ? en(r.licence) : r.team ? "–" : `<span class="ab-asis">${esc(tr("html.ab.makers"))}</span>`}</td></tr>`).join("");
  }

  function drawCredits() {
    if (!credits) {
      body.innerHTML = `<p class="section-note cr-wait">${esc(failed ? tr("html.cr.error") : "…")}</p>`;
      foot.innerHTML = "";
      return;
    }
    const title = (g) => known(`html.cr.g.${g.key}`, g.title);
    // A card names the group's first few by their short names, the words before any bracket or comma.
    const short = (name) => { const cut = String(name).split(/\s[(\[]|,\s/)[0].trim(); return cut.length > 34 ? `${cut.slice(0, 33)}…` : cut; };
    const first = (g) => g.rows.slice(0, 4).map((r) => short(r.name)).join(" · ") + (g.rows.length > 4 ? " …" : "");
    body.innerHTML = `<ul class="stages cr-cards">${credits.groups.map((g) => `<li class="stage opens" data-cr="${esc(g.key)}" tabindex="0" role="button" aria-haspopup="dialog">
        <span class="stage-no">${esc(trn("html.cr.items", { n: g.rows.length }))}</span>
        <strong>${esc(title(g))}</strong>
        <span class="cr-names" lang="en" dir="ltr">${esc(first(g))}</span>
        <span class="stage-more">${esc(tr("html.cr.open"))}</span></li>`).join("")}</ul>`;
    body.querySelectorAll("[data-cr]").forEach((card) => {
      const run = () => openGroup(card.dataset.cr);
      card.addEventListener("click", run);
      card.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); run(); } });
    });
    fillGroup();
    const parts = [`${esc(tr("html.cr.ai"))} ${link(credits.ai_usage, "docs/AI_USAGE.md")}`];
    if (credits.licence) parts.push(`${esc(tr("html.cr.licence"))} ${en(credits.licence.summary)}`);
    foot.innerHTML = parts.map((p) => `<span>${p}</span>`).join("");
  }

  // A group's window: its name, how many it lists, and its table (each name a link to its maker's page where it has one).
  function fillGroup() {
    if (!dialog || !shown || !credits) return;
    const g = credits.groups.find((x) => x.key === shown);
    if (!g) return;
    const uses = g.rows.some((r) => r.use);
    dialog.querySelector(".ch-dialog-tag").textContent = trn("html.cr.items", { n: g.rows.length });
    dialog.querySelector(".code-dialog-title").textContent = known(`html.cr.g.${g.key}`, g.title);
    dialog.querySelector("thead").innerHTML = `<tr><th>${esc(tr("html.cr.col.name"))}</th><th>${esc(tr("html.cr.col.licence"))}</th>${uses ? `<th>${esc(tr("html.cr.col.use"))}</th>` : ""}</tr>`;
    dialog.querySelector("tbody").innerHTML = g.rows.map((r) => `<tr>
        <td>${r.url ? link(r.url, r.name) : en(r.name)}${r.where ? `<small class="cr-where">${en(r.where)}</small>` : ""}</td>
        <td>${en(r.licence || "–")}</td>${uses ? `<td>${r.use ? en(r.use) : "–"}</td>` : ""}</tr>`).join("");
  }
  function openGroup(key) {
    if (!dialog) return;
    shown = key;
    fillGroup();
    window.TGLog?.log("about", "sources opened", key);
    dialog.showModal();
    dialog.querySelector(".code-dialog-body").scrollTop = 0;
  }
  // Closing fades it out softly first, as the code window does (its X, Escape or a click outside it).
  function closeGroup() {
    if (!dialog?.open || dialog.classList.contains("closing")) return;
    const done = () => { dialog.close(); dialog.classList.remove("closing"); };
    if (reduced) return done();
    dialog.classList.add("closing");
    setTimeout(done, 320);
  }
  if (dialog) {
    dialog.querySelector(".dialog-x").addEventListener("click", closeGroup);
    dialog.addEventListener("click", (e) => { if (e.target === dialog) closeGroup(); });
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); closeGroup(); });
  }

  function draw() { drawModels(); drawCredits(); }

  // Read again at every visit, so a changed CREDITS.md, LICENSE, NOTICE or model shows without reloading the page.
  async function read() {
    failed = false;
    const get = (url) => fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
    const [c, m] = await Promise.allSettled([get("/api/credits"), get("/api/about/models")]);
    if (c.status === "fulfilled") credits = c.value;
    if (m.status === "fulfilled") rows = m.value.rows;
    failed = c.status === "rejected" || m.status === "rejected";
    draw();
  }
  new MutationObserver(() => { if (!page.hidden) read(); }).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  draw();
  if (!page.hidden) read();
  if (window.TG) window.TG.onLang(draw);
})();
