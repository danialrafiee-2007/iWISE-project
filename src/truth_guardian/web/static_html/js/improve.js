// The Improvement page (D-358): the improvement loop and the knowledge's life, read from /api/improve (rag/improve.py)
// each time the page opens, in the Team page's colours. Two parts:
// 1. What the questions show: the questions nothing answered, the answers the Guardian flagged, those only an online
//    model answered (each group of questions alike once, with how often it was asked and what to do), what was kept
//    from online, and the documents that contradicted an answer the check found grounded.
// 2. The knowledge's life: each document's state, the files waiting to be tried again or reviewed, and the versions.
// On the computer the site runs on every list is shown with its buttons; anywhere else the server sends the counts
// alone and the page says so. A button changes nothing before it is pressed, and what cannot be undone asks first.
// D-359: each part is a tab (index.html), and in each tab its lists stand in a side rail of their own, the main rail's
// dark glass made wide enough for each list's name and count; one list shows at a time, opened from the rail's side.

(() => {
  const page = document.querySelector('.page[data-page="improve"]');
  if (!page) return;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const note = document.getElementById("improve-note");
  const questions = document.getElementById("improve-questions");
  const files = document.getElementById("improve-files");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let data = null;
  let loading = false;
  // The list each tab shows, kept while the page is open (a reload of the report or a new language keeps it).
  const chosen = { questions: "unanswered", files: "state" };

  // Each list's icon in the side rail, drawn as the main rail's (24 x 24, its stroke).
  const ICONS = {
    unanswered: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.4a2.5 2.5 0 014.8.9c0 1.7-2.4 2.1-2.4 3.7"/><path d="M12 17.3h.01"/>',
    flagged: '<path d="M5.5 21V4"/><path d="M5.5 4.5h11.5l-2.2 4.2 2.2 4.3H5.5"/>',
    online: '<path d="M7.2 18.5h9.6a4 4 0 00.7-7.94 6 6 0 00-11.4-1.3A4.6 4.6 0 007.2 18.5z"/>',
    learned: '<path d="M6.5 3.5h11v17l-5.5-3.6-5.5 3.6z"/><path d="M12 7.5v5.2M9.6 10.4l2.4 2.4 2.4-2.4"/>',
    disagree: '<path d="M14 3.5H7.5a2 2 0 00-2 2v13a2 2 0 002 2h9a2 2 0 002-2V8z"/><path d="M14 3.5V8h4.5"/><path d="M12 11v4M12 17.6h.01"/>',
    state: '<path d="M14 3.5H7.5a2 2 0 00-2 2v13a2 2 0 002 2h9a2 2 0 002-2V8z"/><path d="M14 3.5V8h4.5"/><path d="M9.2 14.2l2 2 3.8-3.9"/>',
    waiting: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    versions: '<path d="M12 3.5l8.5 4.6L12 12.7 3.5 8.1z"/><path d="M3.5 12.2l8.5 4.6 8.5-4.6"/><path d="M3.5 16.2l8.5 4.6 8.5-4.6"/>',
  };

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
    return { list, count, html: `<article class="card imp-card" data-list="${list}" id="imp-card-${list}" role="tabpanel" aria-labelledby="imp-rb-${list}">
      <header class="imp-head"><h3 class="imp-title">${esc(tr(`html.improve.${list}.t`))}</h3><span class="imp-count">${count}</span></header>
      <p class="imp-hint">${esc(tr(`html.improve.${list}.h`))}</p>${shown}${foot}</article>` };
  }

  // A tab's side rail and the list it opens (D-359): the rail's buttons, a lens of glass under the one chosen, and
  // beside them the chosen list alone.
  function part(box, tab, cards) {
    if (!cards.some((c) => c.list === chosen[tab])) chosen[tab] = cards[0].list;
    const name = tr(`html.improve.${tab}`);
    const buttons = cards.map((c) => {
      const on = c.list === chosen[tab];
      return `<button type="button" class="imp-rail-btn" role="tab" id="imp-rb-${c.list}" data-list="${c.list}" aria-controls="imp-card-${c.list}"
        aria-selected="${on}" tabindex="${on ? 0 : -1}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"
        stroke-linejoin="round" aria-hidden="true">${ICONS[c.list]}</svg><span class="imp-rail-name">${esc(tr(`html.improve.${c.list}.t`))}</span><span class="imp-rail-count">${c.count}</span></button>`;
    });
    box.innerHTML = `<div class="imp-rail" role="tablist" aria-orientation="vertical" aria-label="${esc(name)}" data-tab="${tab}">
      <span class="imp-rail-lens" aria-hidden="true"></span>${buttons.join("")}</div>
      <div class="imp-view">${cards.map((c) => c.html.replace("<article ", c.list === chosen[tab] ? "<article " : "<article hidden ")).join("")}</div>`;
    const rail = box.querySelector(".imp-rail");
    lens(rail, false);
    new ResizeObserver(() => lens(rail, false)).observe(rail);
  }

  // The lens goes to the chosen button turning over on itself like a card, as the tabs' glass pill does (js/ui.js):
  // seen edge-on halfway, it turns toward where it goes, taking the new button's size, eased in and out with no
  // overshoot, longer the further it goes. The rail stands up, so the lens turns over top to bottom (round its
  // width); lying across on a narrow screen, it turns side to side as the tabs' does. Placed at once when the rail is
  // drawn, shown again or resized, and when motion is to be less.
  const lensAt = new WeakMap(); // rail -> the button the lens sits on
  function lens(rail, glide) {
    const glass = rail.querySelector(".imp-rail-lens");
    const on = rail.querySelector('.imp-rail-btn[aria-selected="true"]');
    if (!glass || !on || !on.offsetWidth) return;
    const box = (b) => ({ x: b.offsetLeft, y: b.offsetTop, w: b.offsetWidth, h: b.offsetHeight });
    const to = box(on);
    const was = lensAt.get(rail);
    const from = was && was.isConnected && was !== on ? box(was) : null;
    lensAt.set(rail, on);
    Object.assign(glass.style, { left: `${to.x}px`, top: `${to.y}px`, width: `${to.w}px`, height: `${to.h}px` });
    glass.classList.add("on");
    if (!glide || !from || reduced.matches) return;
    const all = [...rail.querySelectorAll(".imp-rail-btn")];
    const steps = Math.abs(all.indexOf(on) - all.indexOf(was));
    const dx = from.x + from.w / 2 - (to.x + to.w / 2), dy = from.y + from.h / 2 - (to.y + to.h / 2);
    const sx = from.w / to.w, sy = from.h / to.h;
    const across = getComputedStyle(rail).flexDirection === "row";
    const turn = across ? (dx > 0 ? 180 : -180) : (dy < 0 ? 180 : -180); // toward where it goes
    const axis = across ? "rotateY" : "rotateX";
    // Its light is at its top, so its back would land upside down: edge-on halfway, where it is a thin line, it goes on
    // turning the same way from the other side (+90 is -90 seen edge-on) and lands face up, with nothing jumping.
    const mid = `translate(${dx / 2}px, ${dy / 2}px) scale(${(sx + 1) / 2}, ${(sy + 1) / 2})`;
    glass.getAnimations().filter((a) => a.id === "turn").forEach((a) => a.cancel());
    const anim = glass.animate([
      { transform: `perspective(700px) translate(${dx}px, ${dy}px) scale(${sx}, ${sy}) ${axis}(0deg)`, offset: 0 },
      { transform: `perspective(700px) ${mid} ${axis}(${turn / 2}deg)`, offset: 0.5 },
      { transform: `perspective(700px) ${mid} ${axis}(${-turn / 2}deg)`, offset: 0.5 },
      { transform: `perspective(700px) translate(0px, 0px) scale(1, 1) ${axis}(0deg)`, offset: 1 },
    ], { duration: Math.min(820, 520 + (steps - 1) * 70), easing: "cubic-bezier(0.4, 0, 0.2, 1)" });
    anim.id = "turn";
  }

  // A list chosen in the rail opens beside it, coming in from the rail's side.
  function open(btn, focus = false) {
    const rail = btn.closest(".imp-rail");
    const tab = rail.dataset.tab;
    if (focus) btn.focus({ preventScroll: true });
    if (chosen[tab] === btn.dataset.list && btn.getAttribute("aria-selected") === "true") return;
    chosen[tab] = btn.dataset.list;
    rail.querySelectorAll(".imp-rail-btn").forEach((b) => {
      const on = b === btn;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    const view = rail.parentElement.querySelector(".imp-view");
    view.querySelectorAll(".imp-card").forEach((c) => {
      const on = c.dataset.list === btn.dataset.list;
      c.hidden = !on;
      c.classList.remove("imp-in");
      if (on && !reduced.matches) {
        void c.offsetWidth;
        c.classList.add("imp-in");
      }
    });
    lens(rail, true);
    // On a narrow screen the rail lies across and scrolls: the list chosen comes into view in it.
    if (rail.scrollWidth > rail.clientWidth) btn.scrollIntoView({ block: "nearest", inline: "nearest", behavior: reduced.matches ? "auto" : "smooth" });
    window.TGLog?.log("improve", "open", btn.dataset.list);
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
    part(questions, "questions", parts);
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
    part(files, "files", parts);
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
    const list = e.target.closest(".imp-rail-btn");
    if (list) return open(list);
    const btn = e.target.closest(".imp-btn");
    if (btn && !btn.disabled) act(btn);
  });
  // The rail by keyboard, as a row of tabs: the arrows go to the next or the previous list, Home and End to the ends.
  page.addEventListener("keydown", (e) => {
    const btn = e.target.closest(".imp-rail-btn");
    if (!btn) return;
    const all = [...btn.closest(".imp-rail").querySelectorAll(".imp-rail-btn")];
    const at = all.indexOf(btn);
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    const to = step ? all[(at + step + all.length) % all.length] : e.key === "Home" ? all[0] : e.key === "End" ? all[all.length - 1] : null;
    if (!to) return;
    e.preventDefault();
    open(to, true);
  });

  // The page reads the report each time it is shown (pages.js shows it by taking its hidden away).
  new MutationObserver(() => { if (!page.hidden) load(); }).observe(page, { attributes: true, attributeFilter: ["hidden"] });
  if (!page.hidden) load();
  if (window.TG) window.TG.onLang(draw);
})();
