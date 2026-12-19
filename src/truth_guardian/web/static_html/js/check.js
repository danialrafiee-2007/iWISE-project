// Check an answer, as on the previous site's page of the same name (pages/Analyze.tsx, components/InputForm.tsx,
// components/report/HealRounds.tsx): try a ready-made example from the deck, or give your own question, sources (typed
// or read from files) and the AI answer; the check is streamed with each stage of the engine as it passes; then the
// Guardian's report in full (js/report.js), downloadable, and "Heal this answer": its fixes applied round by round, each
// round checked again, with what changed and why and the risk after each round.
// "Truth Guardian check" under the chat brings the chat's last answer here with its report (TGCheck.showChat).
// Several samples are checked together by js/group.js (D-400): while a group is open, this form gives its next sample.
// Server: /api/examples, /api/examples/{id}, /api/health, /api/documents, /api/analyze, /api/heal, /api/model-card.

(() => {
  const root = document.getElementById("check-tab");
  if (!root) return;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const has = (key) => tr(key) !== key;
  const tp = (key, n, vars) => tr(n === 1 && has(`${key}.one`) ? `${key}.one` : `${key}.other`, { n: int(n), ...vars });
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const lang = () => (window.TG ? window.TG.lang : "en");
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang();
  const num = (x, d = 2) => (x == null ? "–" : new Intl.NumberFormat(loc(), { minimumFractionDigits: d, maximumFractionDigits: d }).format(x));
  const int = (x) => new Intl.NumberFormat(loc()).format(x);
  const pct = (x) => (x == null ? "–" : new Intl.NumberFormat(loc(), { style: "percent", maximumFractionDigits: 0 }).format(x));
  const label = (family, key) => (has(`${family}.${key}`) ? tr(`${family}.${key}`) : String(key).replace(/_/g, " "));
  const MAX_SOURCES = 10;
  const MAX_FILE_BYTES = 10_000_000;
  const ACCEPT = ".pdf,.docx,.txt,.md,.markdown,.html,.htm,.csv,.json,.jsonl,.log";
  const LONG_SOURCES = 60_000;
  // A colour for each example's card and the light behind it: the Team cards' greens and peaches in turn (D-343).
  const GLOW = ["#76baa8", "#e6986d", "#3f7d68", "#d9b49a", "#9fe0c9", "#f2b08b"];
  const exampleTitle = (e) => (has(`example.${e.id}.title`) ? tr(`example.${e.id}.title`) : e.title);
  const exampleAbout = (e) => (has(`example.${e.id}.about`) ? tr(`example.${e.id}.about`) : e.about);

  // D-339: no kind of task nor domain profile is asked: the server tells the kind from the texts and gives an example its
  // own profile; an example's task and profile stay with it while it is edited.
  const blank = () => ({ question: "", sources: [""], names: [null], pages: [null], answer: "", evidence: "", task: "", profile: "", exampleId: null });
  // Something to check the answer against: a source, the question, or the evidence given with it (D-387).
  const canCheck = () => !!(input.answer.trim() && (input.sources.some((s) => s.trim()) || input.question.trim() || input.evidence.trim()));
  let examples = [];
  // D-318: the cards are the ready-made examples and the first questions of the queue (about 2,200 development answers
  // people labelled, /api/examples/queue); "New questions" puts the next twenty of the queue on the cards, round to its
  // beginning at its end. A card's question is on it; the annotators' label shows beside the report.
  const QUEUE_FIRST = 6;
  const QUEUE_PAGE = 20;
  let deck = [];
  let queue = { total: 0, from: 0, shown: 0 };
  let input = blank();
  let example = null; // the picked example in full (its annotators' verdict is shown with the report)
  let view = null; // { report, seconds, input, gold, chat }: the last check's, or the chat's; none while a check runs
  let ready = false;
  let version = null; // the models' version, as /api/health tells it
  let card = null;
  const inGroup = () => !!window.TGGroup?.active(); // js/group.js, loaded after this file
  const working = () => check.running || heal.running || !!window.TGGroup?.running();
  // A sample of a group may come without a source: the group then finds one among its files.
  const canAdd = () => canCheck() || !!(inGroup() && input.answer.trim() && window.TGGroup.finds());
  const none = () => window.TGDiagram.fresh();
  let check = none();
  let heal = { running: false, queued: false, checks: 0, result: null, error: null, abort: null, round: 0 };
  let note = null; // { text, bad } after files are read
  let reading = false;
  let picking = 0;

  // ---- The server's streamed answers: each line an event; "result" ends it. ----
  async function stream(url, body, onEvent, signal) {
    const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
    if (!res.ok || !res.body) {
      let detail = `HTTP ${res.status}`;
      try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
      throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      let at;
      while ((at = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, at).trim();
        buffer = buffer.slice(at + 1);
        if (!line) continue;
        const event = JSON.parse(line);
        if (event.type === "error") throw new Error(event.message);
        if (event.type === "result") return event;
        onEvent(event);
      }
      if (done) throw new Error("the connection closed before the result arrived");
    }
  }

  // pages[i]: where the pages of the PDF box i was read from begin, with the text as it was read (D-396).
  function body(value) {
    const evidence = window.TGReport ? window.TGReport.passages(value.evidence) : [];
    const given = evidence.length ? { evidence } : {};
    if (value.exampleId) return { example_id: value.exampleId, ...given };
    const kept = value.sources.map((s, i) => ({ text: s.trim(), name: value.names[i] ? value.names[i].split(" · ")[0] : null, pages: value.pages[i] })).filter((s) => s.text);
    return {
      question: value.question.trim() || null,
      sources: kept.map((s) => s.text),
      source_names: kept.map((s) => s.name),
      ...(window.TGClaimMap ? window.TGClaimMap.sourcePages(kept) : {}),
      answer: value.answer,
      ...given,
      ...(value.task ? { task: value.task } : {}),
      profile: value.profile || null,
    };
  }

  // The files among the sources of a check, each at its place among the sources sent (the empty boxes are not sent).
  const filesOf = (value) => value.sources.map((text, i) => ({ text, name: value.names[i] })).filter((s) => s.text.trim())
    .map((s, i) => ({ name: s.name?.split(" · ")[0], at: i + 1 })).filter((s) => s.name);

  // What each source of a report says, by the name the report gives it, for the claim map's windows (D-435): the sources
  // sent, or the evidence given when it stood in for them, and the question.
  function textsOf({ input: value, report }) {
    const said = report?.given?.as_source ? window.TGReport?.passages(value.evidence) || [] : value.sources.map((s) => s.trim()).filter(Boolean);
    return { ...Object.fromEntries(said.map((text, i) => [`source${i + 1}`, text])), task: value.question };
  }

  function stopHeal() {
    heal.abort?.abort();
    heal = { running: false, queued: false, checks: 0, result: null, error: null, abort: null, round: 0 };
  }

  // A new check clears the last report at once (D-351): only its own steps show until its report comes.
  async function run(value, gold = null) {
    stopHeal();
    check.abort?.abort();
    const controller = new AbortController();
    view = null;
    check = { ...none(), running: true, abort: controller };
    draw();
    root.querySelector(".ck-results")?.scrollIntoView({ behavior: "smooth", block: "start" });
    try {
      const started = performance.now();
      const result = await stream("/api/analyze", body(value), (e) => {
        window.TGDiagram.hear(check, e, started);
        drawProgress();
      }, controller.signal);
      check.seconds = result.seconds ?? (performance.now() - started) / 1000;
      check.done = check.stages.length > 0;
      view = { report: result.report, light: result.light, seconds: check.seconds, input: { ...value, sources: [...value.sources], names: [...value.names], pages: [...value.pages] }, gold, chat: null, how: { task: result.task, profile: result.profile } };
    } catch (e) {
      if (controller.signal.aborted) return;
      check = { ...none(), running: true, error: e.message, abort: controller };
    } finally {
      if (check.abort === controller) { check.running = false; check.abort = null; draw(); window.TGGroup?.refresh(); }
    }
  }

  async function startHeal() {
    if (!view) return;
    heal.abort?.abort();
    const controller = new AbortController();
    heal = { running: true, queued: false, checks: 0, result: null, error: null, abort: controller, round: 0 };
    draw();
    try {
      const result = await stream("/api/heal", body(view.input), (e) => {
        if (e.type === "queued") heal.queued = true;
        if (e.type === "check") { heal.queued = false; heal.checks += 1; }
        drawHealing();
      }, controller.signal);
      heal.result = result;
      heal.round = result.rounds.length - 1;
    } catch (e) {
      if (controller.signal.aborted) return;
      heal.error = e.message;
    } finally {
      if (heal.abort === controller) { heal.running = false; heal.abort = null; draw(); window.TGGroup?.refresh(); }
    }
  }

  // Only the latest click counts: an earlier example that answers late is ignored and its check cancelled.
  // A card is checked by the models every time it is picked (D-351): no report is kept from an earlier check.
  // The files added before it stay, beside its own sources, and are checked with it (D-392, the owner's rule of D-388);
  // it is then no longer the ready-made example alone, so its annotators' label is not shown.
  async function pick(id) {
    const turn = ++picking;
    try {
      const res = await fetch(`/api/examples/${encodeURIComponent(id)}`);
      const { example: e } = await res.json();
      if (turn !== picking) return;
      const task = ["qa", "summary", "data2text"].includes(e.task) ? e.task : "other";
      const files = input.sources.map((text, i) => ({ text, name: input.names[i], pages: input.pages[i] })).filter((s) => s.name && s.text.trim());
      const own = e.sources.length || files.length ? [...e.sources] : [""];
      const kept = files.slice(0, MAX_SOURCES - own.length);
      input = {
        question: e.question ?? "", sources: [...own, ...kept.map((s) => s.text)], names: [...own.map(() => null), ...kept.map((s) => s.name)],
        pages: [...own.map(() => null), ...kept.map((s) => s.pages)],
        answer: e.answer, evidence: "", task, profile: e.profile ?? "", exampleId: kept.length ? null : e.id,
      };
      if (!files.length) note = null;
      else if (kept.length < files.length) {
        const names = [...new Set(files.map((s) => s.name.split(" · ")[0]))].join(", ");
        note = { text: tr("form.added", { list: tr("form.partial", { placed: int(kept.length), n: int(files.length), name: names, max: int(MAX_SOURCES) }) }), bad: true };
      }
      example = e;
      if (inGroup()) {
        draw();
      } else if (ready) {
        await run(input, input.exampleId ? e : null);
      } else {
        stopHeal();
        view = null;
        draw();
      }
    } catch (err) {
      console.error(err);
    }
  }

  // ---- Files into sources: /api/documents/read reads a PDF (a scan page by page, D-391), Word, HTML or text file into parts. ----
  async function base64(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = "";
    for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(binary);
  }

  function place(parts, labels, starts = []) {
    let placed = 0;
    for (let k = 0; k < parts.length; k++) {
      const pages = starts[k] ? { starts: starts[k], text: parts[k] } : null;
      const empty = input.sources.findIndex((s) => !s.trim());
      if (empty >= 0) { input.sources[empty] = parts[k]; input.names[empty] = labels[k]; input.pages[empty] = pages; }
      else if (input.sources.length < MAX_SOURCES) { input.sources.push(parts[k]); input.names.push(labels[k]); input.pages.push(pages); }
      else break;
      placed++;
    }
    input.exampleId = null;
    return placed;
  }

  async function addFiles(files) {
    if (!files.length) return;
    if (window.TGGroup && (await window.TGGroup.take(files))) return; // a file of samples opens a group (D-400)
    reading = true;
    note = null;
    draw();
    const done = [];
    const scans = [];
    let short = false;
    try {
      for (const file of files) {
        if (file.size > MAX_FILE_BYTES) { note = { text: tr("form.tooBig", { name: file.name, mb: num(file.size / 1e6, 1) }), bad: true }; continue; }
        let read;
        try {
          read = await stream("/api/documents/read", { name: file.name, data: await base64(file) }, (e) => {
            const button = root.querySelector('label[for="ck-files"]');
            if (button && e.stage === "scan") button.textContent = tr("form.scan.progress", { n: int(Math.min(e.done + 1, e.total)), m: int(e.total) });
          });
        } catch (e) {
          note = { text: tr("form.fileError", { name: file.name, error: e.message }), bad: true };
          continue;
        }
        const n = read.parts.length;
        const labels = read.parts.map((_, k) => (n > 1 ? `${file.name} · ${k + 1}/${n}` : file.name));
        const placed = place(read.parts, labels, read.starts);
        const size = `${read.pages ? tp("form.pages", read.pages) : ""}${tr("form.chars", { n: int(read.chars) })}`;
        done.push(placed === n ? tp("form.addedAs", n, { name: file.name, size }) : tr("form.partial", { placed: int(placed), n: int(n), name: file.name, max: int(MAX_SOURCES) }));
        scans.push(window.TGReport?.scanNote(file.name, read.scans) || "");
        if (placed < n) { short = true; break; }
      }
      if (done.length) note = { text: [tr("form.added", { list: done.reduce((a, b) => tr("form.list", { a, b })) }), ...scans].filter(Boolean).join(" "), bad: short };
    } finally {
      reading = false;
      draw();
    }
  }

  // ---- Drawing ----
  // The ready-made examples as a ring of cards in 3D (js/deck.js, D-219), each card in its own colour; it waits while
  // a check runs or a report is shown.
  function drawDeck() {
    const el = root.querySelector("#ck-deck");
    if (!el || !window.TGDeck) return;
    const asked = document.activeElement?.id === "ck-q-more";
    const n = deck.length;
    // A ready-made example: its name, its question and what it tries; a question of the queue: the question itself
    // (a dialogue's last turn, a business's name, an article's opening), its set and that the label comes after.
    const kicker = (e) => [has(`task.${e.task}`) ? tr(`task.${e.task}`) : "", e.queue ? e.origin : ""].filter(Boolean).join(" · ");
    const text = (e) => e.queue
      ? `<span class="ex-title ex-q" dir="auto">${esc(e.title)}</span><span class="ex-about" dir="auto">${esc(tr(`html.q.about.${e.queue}`))}</span>`
      : `<span class="ex-title" dir="auto">${esc(exampleTitle(e))}</span>${e.question ? `<span class="ex-ask" dir="auto">${esc(e.question)}</span>` : ""}`
        + `<span class="ex-about${e.question ? " short" : ""}" dir="auto">${esc(exampleAbout(e))}</span>`;
    window.TGDeck.examples(el, {
      label: tr("examples.button"),
      head: tr("analyze.try"),
      ...queueHTML(),
      browse: tr("deck.browse"),
      cta: tr("examples.cta"),
      prev: tr("html.deck.prev"),
      next: tr("html.deck.next"),
      credit: (p) => tr("html.deck.credit", { by: p.by, licence: p.licence }),
      paused: () => check.running || heal.running || !!view,
      onOpen: (i) => pick(deck[i].id),
      cards: deck.map((e, i) => ({
        key: e.id,
        label: tr("deck.item", { label: e.queue ? e.title : exampleTitle(e), i: int(i + 1), n: int(n) }),
        title: e.queue ? e.title : exampleTitle(e),
        glow: GLOW[i % GLOW.length],
        picture: window.TGPictures?.of(e.id), // a free picture of what the question is about (js/pictures.js, D-433)
        html: `
          <span class="ex-chip" dir="ltr">${esc(new Intl.NumberFormat(loc(), { minimumIntegerDigits: 2 }).format(i + 1))}</span>
          <span class="ex-text">
            ${kicker(e) ? `<span class="ex-kicker">${esc(kicker(e))}</span>` : ""}
            ${text(e)}
          </span>`,
      })),
    });
    const more = root.querySelector("#ck-q-more");
    more?.addEventListener("click", moreQuestions);
    if (asked) more?.focus({ preventScroll: true });
  }

  // Beside the cards' arrows, inside their frame (D-435): which questions of the queue are on them, and the button that
  // brings the next twenty.
  function queueHTML() {
    if (!queue.total) return {};
    const last = queue.from + queue.shown;
    const count = tr("html.q.count", { a: int(queue.from + 1), b: int(last > queue.total ? last - queue.total : last), n: int(queue.total) });
    return {
      before: `<span class="rp-small ck-q-count" id="ck-q-count">${esc(count)}</span>`,
      after: `<button type="button" class="btn-ghost ck-q-more" id="ck-q-more" title="${esc(tr("html.q.moreHint", { k: int(QUEUE_PAGE) }))}">${esc(tr("html.q.more"))}</button>`,
    };
  }

  async function questions(start, count) {
    const res = await fetch(`/api/examples/queue?start=${start}&count=${count}`);
    const q = await res.json();
    queue = { total: q.total, from: q.start, shown: q.items.length };
    return q.items;
  }

  async function moreQuestions() {
    if (!queue.total) return;
    const next = queue.from + queue.shown;
    try {
      deck = await questions(next >= queue.total ? 0 : next, QUEUE_PAGE);
      drawDeck();
      window.TGLog?.log("check", "new questions on the cards", `${queue.from + 1}-${queue.from + queue.shown} of ${queue.total}`);
    } catch (err) {
      console.error(err);
    }
  }

  // D-339: an empty box under the last filled one, while there is room, is how a source is added by hand; files come
  // with the one button beside it or by a drop.
  function room() {
    if (input.sources.length < MAX_SOURCES && input.sources[input.sources.length - 1].trim()) { input.sources.push(""); input.names.push(null); input.pages.push(null); }
  }

  const resetHTML = () => `<button type="button" class="btn-ghost ck-reset" data-act="reset" title="${esc(tr("agent.resetTitle"))}">${esc(tr("agent.reset"))}</button>`;

  function formHTML() {
    room();
    const busy = working();
    const total = input.sources.reduce((n, s) => n + s.length, 0);
    return `
      <form class="ck-form" id="ck-form" novalidate>
        <label class="field">${esc(tr("form.question"))} <span class="rp-small">${esc(tr("form.questionHint"))}</span>
          <input id="ck-question" dir="auto" maxlength="1000" value="${esc(input.question)}" placeholder="${esc(tr("form.questionPlaceholder"))}">
        </label>
        <fieldset class="ck-sources" id="ck-sources">
          <legend class="field">${esc(tr("form.sources"))}</legend>
          ${input.sources.map((s, i) => `
            <div class="ck-source">
              <span class="ck-n mono" aria-hidden="true">[${int(i + 1)}]</span>
              <div class="field">
                ${input.names[i] ? `<span class="rp-small mono" dir="auto">${esc(tr("form.from", { name: input.names[i] }))}</span>` : ""}
                <textarea data-source="${i}" dir="auto" rows="3" maxlength="20000" aria-label="${esc(tr("form.source", { i: int(i + 1) }))}" placeholder="${esc(tr("form.sourcePlaceholder"))}">${esc(s)}</textarea>
              </div>
              ${input.sources.length > 1 && (s.trim() || i < input.sources.length - 1) ? `<button type="button" class="ck-remove" data-remove="${i}" aria-label="${esc(tr("form.remove", { i: int(i + 1) }))}">×</button>` : ""}
            </div>`).join("")}
          <div class="chips ck-indent">
            <input type="file" id="ck-files" multiple accept="${ACCEPT}" hidden>
            <label for="ck-files" class="chip file-btn${reading ? " off" : ""}">${esc(reading ? tr("form.reading") : tr("form.addFiles"))}</label>
            <span class="rp-small">${esc(tr("form.fileTypes"))} ${esc(tr("html.group.types"))} <a href="/samples/truth-guardian-samples.jsonl" download>${esc(tr("html.group.example"))}</a></span>
          </div>
          ${note ? `<p class="rp-small ck-indent${note.bad ? " bad" : ""}" role="status">${esc(note.text)}</p>` : ""}
          ${total > LONG_SOURCES ? `<p class="rp-small ck-indent">${esc(tr("form.long", { n: int(total) }))}</p>` : ""}
        </fieldset>
        <label class="field">${esc(tr("form.answer"))}
          <textarea id="ck-answer" dir="auto" rows="5" maxlength="5000" placeholder="${esc(tr("form.answerPlaceholder"))}">${esc(input.answer)}</textarea>
        </label>
        ${window.TGReport ? window.TGReport.evidenceField("ck-evidence", input.evidence) : ""}
        <div class="ck-foot">
          ${inGroup() ? `${resetHTML()}<button type="submit" class="btn-primary ck-submit" ${!canAdd() || busy || window.TGGroup.full() ? "disabled" : ""}>${esc(tr("html.group.add"))}</button>` : `
          <button type="button" class="btn-ghost ck-next" data-act="next" title="${esc(tr("html.group.nextHint"))}" ${!canCheck() || busy ? "disabled" : ""}>${esc(tr("html.group.next"))}</button>
          ${resetHTML()}
          <button type="submit" class="btn-primary ck-submit" ${!canCheck() || busy || !ready ? "disabled" : ""}>${esc(ready ? tr("analyze.submit") : tr("common.loadingModels"))}</button>`}
        </div>
        <span class="rp-small">${esc(inGroup() ? tr(window.TGGroup.finds() ? "html.group.formHint" : "html.group.formAlone") : tr("form.hint"))}</span>
      </form>`;
  }

  // While a check runs: the large hourglass, and under it the check itself as a diagram whose boxes light up one after
  // another (js/diagram.js, D-433). When it is over the hourglass goes and the diagram stays where it is, the report under
  // it: each box opens what its step gave and where that went (js/output.js, D-434).
  function goldHTML() {
    const g = view.gold;
    if (!g?.gold) return "";
    const n = g.gold_spans?.length || 0;
    // D-318: whether the Guardian's verdict is the annotators' (an uncertain verdict says so on its own).
    const v = view.report?.verdict;
    const agree = v === "uncertain" ? "unsure" : v === g.gold ? "agree" : "disagree";
    return `<p class="rp-small ck-gold">${esc(tr("analyze.goldPre"))}<b>${esc(label("verdict", g.gold))}</b>${n ? esc(tp("analyze.goldSpans", n)) : ""}${esc(tr("analyze.goldPost"))}`
      + `${v ? ` <span class="ck-agree ${agree}">${esc(tr(`html.q.${agree}`))}</span>` : ""}</p>`;
  }

  // The previous answer with one round's changes shown inline: removed text struck through, new text marked. D-470: a
  // part a source says otherwise of is struck in red, one only not confirmed or taken out for its risk in grey, and
  // words put in that are not word for word in the sources are underlined for the person's own eyes.
  const healWhy = (c, claims, texts) => (window.TGReport?.healWhy ? window.TGReport.healWhy(c, claims, texts) : { kind: c.new ? "fixed" : "wrong", source: null, verbatim: true });
  const givenTexts = () => (view?.input ? [view.input.question, ...(view.input.sources || [])].filter(Boolean) : []);
  function diffHTML(before, changes, claims = []) {
    let html = "";
    let at = 0;
    const texts = givenTexts();
    for (const c of [...changes].sort((a, b) => a.start - b.start)) {
      const w = healWhy(c, claims, texts);
      if (c.start > at) html += esc(before.slice(at, c.start));
      if (c.original) html += `<del class="${w.kind === "wrong" || w.kind === "fixed" ? "ck-wrong" : "ck-left"}" title="${esc(c.reason)}">${esc(c.original)}</del>`;
      if (c.new) html += `<ins class="${w.verbatim ? "" : "ck-unsure"}" title="${esc(c.reason)}">${esc(c.new)}</ins>`;
      at = Math.max(at, c.end);
    }
    return html + esc(before.slice(at));
  }

  function riskHTML(r) {
    const risk = r.domain?.calibrated_risk ?? r.risk;
    return `<div class="gauge"><span class="gauge-fill" style="width:${(risk * 100).toFixed(1)}%"></span></div>`;
  }

  // Words from a source that were put into the answer may be a wrong word the source says of something else, and the check
  // passes them too: such an answer is not called grounded, it asks for the person's own eyes (D-413).
  const toLook = (round) => round.put_in && round.report.verdict === "grounded";

  function healHTML() {
    const res = heal.result;
    const rounds = res.rounds;
    const i = heal.round;
    const shown = rounds[i];
    const before = i > 0 ? rounds[i - 1].answer : null;
    const turns = rounds.length > 1; // the sources gave no fix: no round to turn to, and no healed answer to copy (D-436)
    const note = toLook(shown) ? "heal.lookWhy" : shown.report.verdict !== "grounded" ? "heal.stopped" : null;
    const measured = card?.healing?.hallucinated;
    return `
      <div class="ck-heal">
        <div class="ck-heal-head">
          <h3 class="section-title small">${esc(tr("heal.title"))}</h3>
          <p class="section-text">${esc(tr("heal.lead"))}</p>
        </div>
        <div class="ck-bar">
          ${turns ? `<div class="chips" role="tablist" aria-label="${esc(tr("heal.rounds"))}">${rounds.map((_, k) => `<button type="button" class="chip" role="tab" data-round="${k}" aria-selected="${k === i}" aria-pressed="${k === i}">${esc(k === 0 ? tr("heal.original") : tr("heal.round", { i: int(k) }))}</button>`).join("")}</div>` : ""}
          <div class="chips">
            ${turns ? `<button type="button" class="btn-ghost" data-act="copy">${esc(tr("heal.copy"))}</button>` : ""}
            <button type="button" class="btn-ghost" data-act="heal-json">${esc(tr("common.download"))}</button>
          </div>
        </div>
        <div class="rp-grid">
          <div class="rp-main">
            <div class="rp-card"><h4>${esc(i === 0 ? tr("heal.originalAnswer") : tp("heal.roundTitle", shown.changes.length, { i: int(i) }))}</h4>
              ${i === 0 || !before ? `<div id="ck-heal-answer"></div>${!turns && note ? `<p class="rp-warn">${esc(tr(note))}</p>` : ""}` : `<p class="rp-answer ck-diff" dir="auto">${diffHTML(before, shown.changes, rounds[i - 1].report?.claims || [])}</p>`}
            </div>
            ${i > 0 ? `<div class="rp-card"><h4>${esc(tr("heal.why"))}</h4><ul class="ck-why">${shown.changes.map((c) => { const w = healWhy(c, rounds[i - 1].report?.claims || [], givenTexts()); return `<li><span class="mono" dir="auto">${esc(c.new ? `“${c.original}” → “${c.new}”` : `− “${c.original.length > 120 ? `${c.original.slice(0, 117)}…` : c.original}”`)}</span><span class="rp-small" dir="auto">${esc(c.reason ? c.reason[0].toUpperCase() + c.reason.slice(1) : "")}.</span>
                <span class="ck-kind ${w.kind}">${esc(tr(`heal.kind.${w.kind}`))}</span>${w.source && w.kind === "fixed" && w.source.trim() !== c.new.trim() ? `<span class="rp-small ck-from" dir="auto">${esc(tr("heal.sourceSays", { s: w.source }))}</span>` : ""}${w.verbatim ? "" : `<span class="rp-warn">${esc(tr("heal.notVerbatim"))}</span>`}</li>`; }).join("")}</ul></div>` : ""}
            ${i === rounds.length - 1 && i > 0 ? `<div class="rp-card"><h4>${esc(tr("heal.healed"))}</h4><p class="rp-answer" dir="auto">${esc(res.answer)}</p>${note ? `<p class="rp-warn">${esc(tr(note))}</p>` : ""}</div>` : ""}
          </div>
          <aside class="rp-side">
            <div class="rp-card"><h4>${esc(tr("heal.riskRounds"))}</h4>
              <ol class="ck-rounds">${rounds.map((r, k) => `
                <li><${turns ? `button type="button" data-round="${k}"` : "div"} class="ck-round${k === i ? " on" : ""}">
                  <span class="ck-round-row"><span>${esc(k === 0 ? tr("heal.original") : tr("heal.round", { i: int(k) }))}</span>
                    <span class="ck-round-verdict">${r.report.card?.grade && !toLook(r) ? `<span class="grade g${r.report.card.grade}">${r.report.card.grade}</span>` : ""}<span>${toLook(r) ? `<b class="v-uncertain">${esc(tr("heal.look"))}</b>` : `<b class="v-${r.report.verdict}">${esc(label("verdict", r.report.verdict))}</b>`}<span class="mono rp-small">${esc(tr("heal.risk", { r: num(r.report.risk) }))}</span></span></span></span>
                  ${riskHTML(r.report)}
                </${turns ? "button" : "div"}></li>`).join("")}</ol>
            </div>
            ${measured ? `<div class="rp-card"><h4>${esc(tr("heal.measuredTitle"))}</h4><p class="rp-small">${esc(tr("heal.measured", { n: int(measured.n), a: pct(measured.grounded_after_among_flagged), b: pct(measured.edit_recall), c: pct(measured.edit_precision) }))}</p></div>` : ""}
          </aside>
        </div>
      </div>`;
  }

  function healingHTML() {
    return `<div class="rp-card" id="ck-healing"><h4>${esc(tr("heal.healing"))}</h4>
      <p class="rp-small" aria-live="polite">${esc(heal.queued ? tr("panels.waiting") : heal.checks <= 1 ? tr("heal.checkingOriginal") : tr("heal.checkingRound", { i: int(heal.checks - 1) }))}</p>
      <div class="ck-slide"><span></span></div></div>`;
  }

  // Over the diagram (D-435): whose report it is, when and by what it was checked, and its download.
  function headHTML() {
    if (!view) return "";
    const state = tr("analyze.checkedIn", { s: num(view.seconds, 1) });
    return `
        ${view.group ? `<h4 class="gs-of">${esc(view.group.title)}</h4>` : ""}
        ${view.chat ? `<p class="section-note">${esc(tr("html.c.fromChat", { q: view.chat }))}</p>` : ""}
        <div class="ck-bar">
          <span class="mono rp-small">${esc(!view.report ? state : view.chat ? (view.report.model_version ? `model ${view.report.model_version}` : "") : tr("analyze.model", { state, v: view.report.model_version ?? "" }))}${!view.chat && view.how?.task ? `<br>${esc(view.how.profile ? tr("analyze.checkedAsProfile", { task: label("task", view.how.task), profile: view.how.profile }) : tr("analyze.checkedAs", { task: label("task", view.how.task) }))}` : ""}</span>
          ${heal.result ? "" : `<button type="button" class="btn-ghost" data-act="json">${esc(tr("analyze.download"))}</button>`}
        </div>`;
  }

  function resultsHTML() {
    if (!view) return "";
    const healable = !view.chat && !view.group?.run && view.report && view.report.verdict !== "grounded"; // the light check has no fixes, nor has an agent's run here
    return `
      <div class="ck-view">
        ${heal.result || healable ? `<div class="ck-bar">${heal.result ? `<button type="button" class="btn-ghost" data-act="back">${esc(tr("heal.showReport"))}</button>`
          : `${goldHTML()}<button type="button" class="btn-primary" data-act="heal" ${working() ? "disabled" : ""}>${esc(tr("analyze.heal"))}</button>`}</div>` : ""}
        ${heal.running ? healingHTML() : ""}
        ${heal.error ? `<p class="rp-warn" role="alert">${esc(tr("heal.failed", { error: heal.error }))}</p>` : ""}
        ${heal.result ? healHTML() : `${healable ? "" : goldHTML()}<div id="ck-report"></div>`}
      </div>`;
  }

  function draw() {
    const focus = document.activeElement && root.contains(document.activeElement) ? document.activeElement.id || document.activeElement.dataset?.source : null;
    root.querySelector("#ck-form-card").innerHTML = `<h4>${esc(inGroup() ? tr("html.group.form", { n: int(window.TGGroup.next()) }) : tr("common.orOwn"))}</h4>${formHTML()}`;
    root.querySelector("#ck-head").innerHTML = headHTML();
    root.querySelector("#ck-after").innerHTML = `
        ${check.error ? `<p class="rp-warn" role="alert">${esc(tr("common.checkFailed", { error: check.error }))}</p>` : ""}
        ${resultsHTML()}`;
    wire();
    drawProgress();
    const reportEl = root.querySelector("#ck-report");
    if (reportEl && view && window.TGReport) window.TGReport.render(reportEl, { text: view.input.answer, report: view.report, light: view.light, names: view.input.names, files: filesOf(view.input), texts: textsOf(view), steps: check.done ? check.stages.map((s) => s.stage) : null });
    const healAnswer = root.querySelector("#ck-heal-answer");
    if (healAnswer && heal.result && window.TGReport) {
      window.TGReport.render(healAnswer, { text: heal.result.rounds[0].answer, report: heal.result.rounds[0].report }, { compact: true });
      healAnswer.querySelector(".rp-verdict")?.remove();
    }
    if (focus) {
      const el = root.querySelector(`#${CSS.escape(focus)}`) || root.querySelector(`[data-source="${focus}"]`);
      if (el) { el.focus(); if (el.setSelectionRange && typeof el.value === "string") el.setSelectionRange(el.value.length, el.value.length); }
    }
  }

  // Only the parts that change while a check or a heal streams, so the form keeps its focus.
  const drawProgress = () => window.TGDiagram.stand(root.querySelector("#ck-progress"), check, tr("analyze.checking"));
  function drawHealing() {
    const el = root.querySelector("#ck-healing");
    if (el) el.outerHTML = healingHTML();
  }

  // Typing changes the input without drawing the whole tab again; only the submit button's state follows it.
  function refreshSubmit() {
    const btn = root.querySelector("#ck-form .ck-submit");
    if (btn) btn.disabled = inGroup() ? !canAdd() || working() || window.TGGroup.full() : !canCheck() || working() || !ready;
    const next = root.querySelector("#ck-form .ck-next");
    if (next) next.disabled = !canCheck() || working();
  }

  // The sample in the form, or the one whose report is shown, goes to the group, and the form is empty for the next one
  // (D-400). A ready-made example takes its annotators' label with it.
  // The report under the form goes with its sample when the form still holds the very answer it is about (D-435).
  const checked = () => (view && !view.chat && !view.group && JSON.stringify(body(view.input)) === JSON.stringify(body(input)) ? view : null);
  function toGroup(of = null) {
    if (!window.TGGroup || working()) return;
    const value = of ? of.input : input;
    const gold = of ? of.gold : example && example.id === input.exampleId ? example : null;
    const found = of && (of.report || of.light) ? { report: of.report ?? null, light: of.light ?? null, seconds: of.seconds, task: of.how?.task ?? null, profile: of.how?.profile ?? null } : null;
    if (!window.TGGroup.add(value, found, gold?.gold ?? null)) return;
    picking++;
    input = blank();
    example = null;
    note = null;
    clear();
    root.querySelector("#ck-form-card").scrollIntoView({ behavior: "smooth", block: "nearest" });
    root.querySelector("#ck-question")?.focus({ preventScroll: true });
  }

  // The report of one sample of a group, under the group; and none, when its sample goes.
  function show(value, found, of) {
    stopHeal();
    check.abort?.abort(); // a check still at work would put its own report here at its end
    check = none();
    view = { report: found.report, light: found.light, seconds: found.seconds, input: value, gold: null, chat: null, how: { task: found.task, profile: found.profile }, group: of };
    draw();
    root.querySelector(".ck-results")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function clear() {
    stopHeal();
    view = null;
    if (!check.running) check = none();
    draw();
  }

  function download(name, data) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    a.click();
    URL.revokeObjectURL(url);
  }

  // The form and all that stands under it as they were at first, ready for the next answer (D-435), as in Check an agent: a
  // check still going is cancelled. An open group keeps its samples.
  function reset() {
    picking++;
    stopHeal();
    check.abort?.abort();
    check = none();
    view = null;
    input = blank();
    example = null;
    note = null;
    window.TGLog?.log("check", "reset");
    draw();
    window.TGGroup?.refresh();
    root.querySelector("#ck-form-card").scrollIntoView({ behavior: "smooth", block: "nearest" });
    root.querySelector("#ck-question")?.focus({ preventScroll: true });
  }

  function wire() {
    const form = root.querySelector("#ck-form");
    const edit = () => { input.exampleId = null; refreshSubmit(); };
    root.querySelector("#ck-question")?.addEventListener("input", (e) => { input.question = e.target.value; edit(); });
    root.querySelector("#ck-answer")?.addEventListener("input", (e) => { input.answer = e.target.value; edit(); });
    root.querySelector("#ck-evidence")?.addEventListener("input", (e) => { input.evidence = e.target.value; refreshSubmit(); }); // an example stays one
    root.querySelectorAll("[data-source]").forEach((t) => t.addEventListener("input", (e) => {
      const i = Number(t.dataset.source);
      input.sources[i] = e.target.value;
      edit();
      if (i === input.sources.length - 1 && e.target.value.trim() && input.sources.length < MAX_SOURCES) draw(); // an empty box under it (D-339)
    }));
    root.querySelectorAll("[data-remove]").forEach((b) => b.addEventListener("click", () => {
      const i = Number(b.dataset.remove);
      input.sources.splice(i, 1);
      input.names.splice(i, 1);
      input.pages.splice(i, 1);
      input.exampleId = null;
      note = null; // it may tell of the file just taken out
      draw();
    }));
    root.querySelector("#ck-files")?.addEventListener("change", (e) => addFiles([...(e.target.files || [])]));
    const sources = root.querySelector("#ck-sources");
    sources?.addEventListener("dragover", (e) => { if (e.dataTransfer?.types.includes("Files")) { e.preventDefault(); sources.classList.add("drop"); } });
    sources?.addEventListener("dragleave", (e) => { if (!sources.contains(e.relatedTarget)) sources.classList.remove("drop"); });
    sources?.addEventListener("drop", (e) => { e.preventDefault(); sources.classList.remove("drop"); addFiles([...e.dataTransfer.files]); });
    const submit = () => {
      if (inGroup()) { if (canAdd()) toGroup(); return; }
      if (window.TGGroup?.running()) return;
      if (!canCheck() || check.running || heal.running || !ready) return;
      picking++;
      run(input, example && example.id === input.exampleId ? example : null);
    };
    form?.addEventListener("submit", (e) => { e.preventDefault(); submit(); });
    form?.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); submit(); } });
    root.querySelectorAll("[data-round]").forEach((b) => b.addEventListener("click", () => { heal.round = Number(b.dataset.round); draw(); }));
    root.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => {
      const act = b.dataset.act;
      if (act === "json") download(`truth-guardian-report-${view.report?.id ?? "answer"}.json`, { input: body(view.input), report: view.report, ...(view.light ? { light: view.light } : {}) });
      if (act === "next") toGroup(checked());
      if (act === "reset") reset();
      if (act === "heal") startHeal();
      if (act === "back") { stopHeal(); draw(); }
      if (act === "copy") navigator.clipboard?.writeText(heal.result.answer);
      if (act === "heal-json") download("truth-guardian-healing.json", { input: body(view.input), healing: heal.result });
    }));
  }

  // The chat's last answer and its report, brought here by "Truth Guardian check" (js/chat.js).
  function showChat(question, answer) {
    if (!answer?.report) return;
    check.abort?.abort();
    check = none();
    stopHeal();
    const sources = (answer.citations || []).map((c) => c.text);
    view = { report: answer.report, seconds: 0, input: { ...blank(), question, answer: answer.text, sources: sources.length ? sources : [""] }, gold: null, chat: question };
    draw();
  }
  // The files in the form when no answer stands beside them, taken out of it: a list of samples given after them is
  // checked against them (js/group.js).
  function filesAlone() {
    if (input.answer.trim() || input.exampleId || !input.names.some(Boolean) || input.sources.some((s, i) => s.trim() && !input.names[i])) return null;
    const value = input;
    input = { ...blank(), question: value.question };
    note = null;
    return value;
  }
  window.TGCheck = { showChat, filesAlone, stream, base64, show, clear, redraw: () => draw(), accept: ACCEPT, ready: () => ready, busy: () => check.running || heal.running, version: () => version };

  // The models' state: the check waits until they are ready.
  async function poll() {
    try {
      const h = await (await fetch("/api/health", { cache: "no-store" })).json();
      if (h.state === "ready") { ready = true; version = h.model_version ?? null; draw(); window.TGGroup?.refresh(); return; }
    } catch { /* not up yet */ }
    setTimeout(poll, 2000);
  }

  // The page's parts: the deck stays mounted (drawn again only for new examples or a new language), so checking,
  // typing and reports never restart it; the form and the results are drawn by draw().
  root.innerHTML = `
    <div class="ck-top">
      <div id="ck-deck"></div>
      <div class="rp-card ck-form-card" id="ck-form-card"></div>
    </div>
    <div class="ck-results"><div id="ck-head"></div><div id="ck-progress" hidden></div><div id="ck-after"></div></div>`;

  fetch("/api/examples").then((r) => r.json()).then(async (e) => {
    examples = e.answers || [];
    deck = [...examples];
    drawDeck();
    draw();
    try {
      deck = [...examples, ...(await questions(0, QUEUE_FIRST))];
      drawDeck();
    } catch (err) {
      console.error(err);
    }
  }).catch(() => {});
  (window.TG?.once || ((u) => fetch(u).then((r) => r.json())))("/api/model-card").then((c) => { card = c; }).catch(() => {}); // shared with the agent and the Fool (D-450)
  if (window.TG) window.TG.onLang(() => { drawDeck(); draw(); });
  draw();
  poll();
})();
