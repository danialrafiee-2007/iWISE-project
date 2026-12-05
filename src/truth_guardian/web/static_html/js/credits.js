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
  // Every group starts closed under its title and count (D-280: the About page's tab stays short), opens with a click and
  // stays as the person left it while the page is drawn again.
  const open = new Set();
  let credits = null, rows = null, failed = false;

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
    body.innerHTML = credits.groups.map((g) => {
      const uses = g.rows.some((r) => r.use);
      const head = `<th>${esc(tr("html.cr.col.name"))}</th><th>${esc(tr("html.cr.col.licence"))}</th>${uses ? `<th>${esc(tr("html.cr.col.use"))}</th>` : ""}`;
      const lines = g.rows.map((r) => `<tr>
        <td>${r.url ? link(r.url, r.name) : en(r.name)}${r.where ? `<small class="cr-where">${en(r.where)}</small>` : ""}</td>
        <td>${en(r.licence || "–")}</td>${uses ? `<td>${r.use ? en(r.use) : "–"}</td>` : ""}</tr>`).join("");
      return `<details class="cr-group" data-group="${esc(g.key)}"${open.has(g.key) ? " open" : ""}>
        <summary><span class="cr-group-title">${esc(known(`html.cr.g.${g.key}`, g.title))}</span><span class="cr-count">${g.rows.length}</span></summary>
        <div class="table-wrap"><table class="facts cr-table"><thead><tr>${head}</tr></thead><tbody>${lines}</tbody></table></div>
      </details>`;
    }).join("");
    const parts = [`${esc(tr("html.cr.ai"))} ${link(credits.ai_usage, "docs/AI_USAGE.md")}`];
    if (credits.licence) parts.push(`${esc(tr("html.cr.licence"))} ${en(credits.licence.summary)}`);
    foot.innerHTML = parts.map((p) => `<span>${p}</span>`).join("");
  }

  function draw() { drawModels(); drawCredits(); }

  body.addEventListener("toggle", (e) => {
    const group = e.target.closest?.(".cr-group");
    if (group) (group.open ? open.add(group.dataset.group) : open.delete(group.dataset.group));
  }, true);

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
