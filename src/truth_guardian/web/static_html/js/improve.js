// The Improvement page (D-358): the improvement loop and the knowledge's life, read from /api/improve (rag/improve.py)
// each time the page opens, in the Team page's colours. Two parts:
// 1. What the questions show: the questions nothing answered, the answers the Guardian flagged, those only an online
//    model answered (each group of questions alike once, with how often it was asked and what to do), what was kept
//    from online, and the documents that contradicted an answer the check found grounded.
// 2. The knowledge's life: each document's state, the files waiting to be tried again or reviewed, and the versions.
// On the computer the site runs on every list is shown with its buttons; anywhere else the server sends the counts
// alone and the page says so. A button changes nothing before it is pressed, and what cannot be undone asks first.

(() => {
  const page = document.querySelector('.page[data-page="improve"]');
  if (!page) return;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const note = document.getElementById("improve-note");
  const questions = document.getElementById("improve-questions");
  const files = document.getElementById("improve-files");
  let data = null;
  let loading = false;

  const when = (at) => esc(String(at || "").replace("T", " ").slice(0, 16));
  const chip = (text, kind = "") => `<span class="imp-chip${kind ? ` imp-chip-${kind}` : ""}">${esc(text)}</span>`;
  const button = (action, key, main = false, extra = "") =>
    `<button type="button" class="imp-btn${main ? " imp-btn-main" : ""}" data-act="${action}" ${extra}>${esc(tr(key))}</button>`;

  function say(text) {
    note.hidden = !text;
    note.textContent = text || "";
  }

  // One card: its strip with the title and the count, the hint, then its items or "Nothing here."
  function card(list, count, items, foot = "") {
    const shown = data.owner ? (items.length ? `<ul class="imp-list">${items.join("")}</ul>` : `<p class="imp-empty">${esc(tr("html.improve.empty"))}</p>`) : "";
    return `<article class="card imp-card" data-list="${list}">
      <header class="imp-head"><h3 class="imp-title">${esc(tr(`html.improve.${list}.t`))}</h3><span class="imp-count">${count}</span></header>
      <p class="imp-hint">${esc(tr(`html.improve.${list}.h`))}</p>${shown}${foot}</article>`;
  }

  function group(kind, g) {
    const meta = [chip(tr("html.improve.times", { n: g.count }), "mint"), ...g.languages.map((code) => chip(code)), `<span class="imp-when">${when(g.last)}</span>`];
    if (kind === "flagged" && g.risk != null) meta.splice(1, 0, chip(tr("html.improve.risk", { n: Math.round(g.risk * 100) / 100 }), "peach"));
    const sources = g.sources.length ? `<p class="imp-sub">${esc(tr("html.improve.sources", { s: g.sources.join(" · ") }))}</p>` : "";
    return `<li class="imp-item" data-ids="${g.ids.join(",")}"><p class="imp-q" dir="auto">${esc(g.question)}</p>${sources}
      <p class="imp-meta">${meta.join("")}</p>
      <div class="imp-actions">${button("add", "html.improve.add", true)}${button("forget", "html.improve.forget")}</div></li>`;
  }

  function drawQuestions() {
    const parts = ["unanswered", "flagged", "online"].map((kind) => {
      const part = data.questions[kind];
      const foot = part.answered ? `<p class="imp-foot">${esc(tr("html.improve.answered", { n: part.answered }))}</p>` : "";
      return card(kind, part.count, part.groups.map((g) => group(kind, g)), foot);
    });
    parts.push(card("learned", data.learned.count, data.learned.items.map((item) =>
      `<li class="imp-item" data-learned="${item.id}"><p class="imp-q" dir="auto">${esc(item.question)}</p>
        <p class="imp-meta">${item.seed ? chip(tr("html.improve.seed"), "mint") : ""}${item.language ? chip(item.language) : ""}<span class="imp-when">${when(item.added_at)}</span></p>
        <div class="imp-actions">${button("learned", "html.improve.forget")}</div></li>`)));
    parts.push(card("disagree", data.disagree.count, data.disagree.items.map((item) =>
      `<li class="imp-item" ${item.document_id && item.collection === "mine" ? `data-document="${item.document_id}"` : ""}>
        <p class="imp-q" dir="auto">${esc(item.title)}</p><p class="imp-sub" dir="auto">${esc(item.question)}</p>
        <p class="imp-meta">${chip(tr("html.improve.contradicted", { n: item.count }), "peach")}<span class="imp-when">${when(item.at)}</span></p>
        ${item.document_id && item.collection === "mine" ? `<div class="imp-actions">${button("remove", "html.improve.remove")}</div>` : ""}</li>`)));
    questions.innerHTML = parts.join("");
  }

  function drawFiles() {
    const f = data.files;
    const stateKey = { ready: "html.improve.ready", doubts: "html.improve.doubts", empty: "html.improve.none" };
    const stateChip = { ready: "mint", doubts: "peach", empty: "red" };
    const counts = `<p class="imp-foot">${esc(tr("html.improve.collections", { p: f.collections.project, l: f.collections.learned }))}</p>`;
    const states = `<p class="imp-meta imp-states">${["ready", "doubts", "empty"].map((s) => chip(`${tr(stateKey[s])}: ${f.states[s]}`, stateChip[s])).join("")}</p>`;
    const parts = [card("state", f.count, f.items.map((item) => {
      const meta = [chip(tr(stateKey[item.state]), stateChip[item.state]), chip(tr("html.improve.passages", { n: item.passages }))];
      if (item.reviewed) meta.push(chip(tr("html.improve.reviewed"), "mint"));
      if (item.versions > 1) meta.push(chip(tr("html.improve.version", { n: item.version, m: item.versions })));
      if (item.reader) meta.push(chip(item.reader));
      meta.push(`<span class="imp-when">${when(item.added_at)}</span>`);
      const doubts = item.concerns.length ? `<p class="imp-sub" dir="auto">${item.concerns.map(esc).join("<br>")}</p>` : "";
      return `<li class="imp-item" data-document="${item.id}"><p class="imp-q" dir="auto">${esc(item.name)}</p>${doubts}<p class="imp-meta">${meta.join("")}</p>
        ${item.state === "ready" ? "" : `<div class="imp-actions">${button("remove", "html.improve.remove")}</div>`}</li>`;
    }), states + counts)];
    const waiting = [
      ...data.waiting.retry.map((item) => `<li class="imp-item" data-retry="${esc(item.id)}"><p class="imp-q" dir="auto">${esc(item.name)}</p>
        <p class="imp-sub" dir="auto">${esc(item.reason)}</p>
        <p class="imp-meta">${chip(tr("html.improve.tries", { n: item.tries }), "peach")}<span class="imp-when">${when(item.at)}</span></p>
        <div class="imp-actions">${button("retry", "html.improve.retry", true)}${button("drop", "html.improve.drop")}</div></li>`),
      ...data.waiting.drafts.map((item) => `<li class="imp-item"><p class="imp-q" dir="auto">${esc(item.name)}</p>
        <p class="imp-meta">${chip(tr("html.improve.review"), "mint")}</p></li>`),
    ];
    parts.push(card("waiting", data.waiting.count, waiting));
    parts.push(card("versions", f.versions.count, f.versions.items.map((v) => `<li class="imp-item"><p class="imp-q" dir="auto">${esc(v.name)}</p>
      <ol class="imp-versions">${v.versions.map((one) => `<li data-document="${one.id}">${chip(tr("html.improve.version", { n: one.version, m: v.versions.length }), one.latest ? "mint" : "")}
        ${chip(tr(one.latest ? "html.improve.latest" : "html.improve.older"), one.latest ? "mint" : "peach")}${chip(tr("html.improve.passages", { n: one.passages }))}
        <span class="imp-when">${when(one.added_at)}</span>${one.latest ? "" : button("remove", "html.improve.remove")}</li>`).join("")}</ol></li>`)));
    files.innerHTML = parts.join("");
  }

  function draw() {
    if (!data) return;
    say(data.owner ? "" : tr("html.improve.private"));
    drawQuestions();
    drawFiles();
  }

  async function load() {
    if (loading) return;
    loading = true;
    if (!data) say(tr("html.improve.loading"));
    try {
      const res = await fetch("/api/improve", { cache: "no-store" });
      if (!res.ok) throw new Error(`${res.status}`);
      data = await res.json();
      draw();
    } catch (e) {
      say(tr("html.improve.failed", { e: e.message }));
    } finally {
      loading = false;
    }
  }

  // A file added again is streamed (/api/improve/retry): the last line says whether it went in.
  async function streamed(url) {
    const res = await fetch(url, { method: "POST" });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `${res.status}`);
    const lines = (await res.text()).split("\n").filter(Boolean).map((line) => JSON.parse(line));
    const error = lines.find((event) => event.type === "error");
    if (error) throw new Error(error.message);
  }

  async function act(btn) {
    const item = btn.closest("[data-ids], [data-learned], [data-document], [data-retry]");
    const what = btn.dataset.act;
    if (what === "add") {
      // To the home page's file button, which adds the file to the documents (chat.js); opened within this click.
      window.TGLog?.log("improve", "add a document", "");
      document.getElementById("chat-file")?.click();
      if (window.TG?.go) window.TG.go("/");
      return;
    }
    const ask = { forget: "html.improve.sure.forget", remove: "html.improve.sure.remove", learned: "html.improve.sure.learned", drop: "html.improve.sure.drop" }[what];
    if (ask && !window.confirm(tr(ask))) return;
    const label = btn.textContent;
    btn.disabled = true;
    btn.textContent = tr("html.improve.working");
    try {
      if (what === "forget") {
        for (const id of item.dataset.ids.split(",")) await fetch(`/api/memory/${encodeURIComponent(id)}`, { method: "DELETE" });
      } else if (what === "learned") {
        await fetch(`/api/learned/${encodeURIComponent(item.dataset.learned)}`, { method: "DELETE" });
      } else if (what === "remove") {
        await fetch(`/api/library/documents/${encodeURIComponent(item.dataset.document)}`, { method: "DELETE" });
      } else if (what === "drop") {
        await fetch(`/api/improve/retry/${encodeURIComponent(item.dataset.retry)}`, { method: "DELETE" });
      } else if (what === "retry") {
        await streamed(`/api/improve/retry/${encodeURIComponent(item.dataset.retry)}`);
      }
      window.TGLog?.log("improve", what, "");
      say("");
    } catch (e) {
      say(tr("html.improve.failed", { e: e.message }));
    } finally {
      btn.disabled = false;
      btn.textContent = label;
      await load();
    }
  }

  page.addEventListener("click", (e) => {
    const btn = e.target.closest(".imp-btn");
    if (btn && !btn.disabled) act(btn);
  });

  // The page reads the report each time it is shown (pages.js shows it by taking its hidden away).
  new MutationObserver(() => { if (!page.hidden) load(); }).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  if (!page.hidden) load();
  if (window.TG) window.TG.onLang(draw);
})();
