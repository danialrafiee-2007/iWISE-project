// Several samples checked together on Check an answer (D-400, web/groups.py). It wakes by itself, and only when there is more
// than one answer: a JSONL file of samples, or "Add the next sample too" under the form or under a report, which makes the
// sample there the first of a group. Several files with one answer stay that answer's sources, as ever (js/check.js).
// The group stands under the form as a table: each sample with the sources it is checked against, its right answer when a
// person knows it, and its verdict, risk and report as soon as its own check ends; then the comparison, the share judged
// right, and the downloads. A file the site chose for an answer by itself is marked as its guess before anything is checked,
// can be changed, and is looked for anew with each file added or taken out (D-402). The server keeps a group's samples and
// reports on this computer only (none on a hosted demo), each time saying so beside the button that deletes them; the kept
// groups open again from their own line.
// Server: /api/groups, /api/groups/read, /match, /check, /score, /{id}; /api/documents/read for the files.

(() => {
  const root = document.getElementById("check-tab");
  if (!root || !window.TGCheck) return;
  const C = window.TGCheck;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const t = (key, vars) => tr(`html.group.${key}`, vars);
  const tn = (key, n, vars) => t(`${key}.${n === 1 ? "one" : "other"}`, { n: int(n), ...vars });
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const lang = () => (window.TG ? window.TG.lang : "en");
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang();
  const int = (x) => new Intl.NumberFormat(loc()).format(x);
  const pct = (x) => (x == null ? "–" : new Intl.NumberFormat(loc(), { style: "percent", maximumFractionDigits: 0 }).format(x));
  const num = (x, d = 2) => (x == null ? "–" : new Intl.NumberFormat(loc(), { minimumFractionDigits: d, maximumFractionDigits: d }).format(x));
  const day = (iso) => new Intl.DateTimeFormat(loc(), { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
  const VERDICTS = ["grounded", "hallucinated", "uncertain"];
  const MAX_FILE_BYTES = 10_000_000;
  const MAX_PARTS = 10; // the parts of all the sources of one sample, as the server takes them
  const SECONDS = 8; // one check's usual time, until this group's own are known

  const panel = Object.assign(document.createElement("div"), { className: "ck-group", id: "ck-group" });
  root.querySelector(".ck-top").after(panel);

  // files: the group's sources, [{ name, own, parts, pages }], own a text typed in the page or written in the JSONL.
  // rows: [{ key, question, answer, evidence, steps, files, label, kind, task, profile, named, chosen, guess, state, stage, result, error, version, checked }];
  // chosen: a person gave the sample its sources or picked them, so the site never moves it.
  const fresh = () => ({ id: null, files: [], rows: [], key: 0, score: null, notes: [], saved: false, opened: null });
  let group = fresh();
  let on = false;
  let keeps = false; // whether this computer keeps groups (its own person's page does)
  let most = 100;
  let kept = [];
  let busy = 0; // how many times files are being read
  let asked = 0; // the latest search for the samples' files; the answer of an older one is not used
  let job = null; // { abort, total, done, seconds, late } while the group is checked; late: files came meanwhile
  let sure = false; // the delete button was pressed once
  let picking = null; // the row whose list of files is open
  let shown = null; // the row whose report stands below

  const json = async (url, options) => {
    const res = await fetch(url, options);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  };
  const post = (url, body) => json(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const row = (key) => group.rows.find((r) => r.key === key);
  const at = (r) => int(group.rows.indexOf(r) + 1);
  const uploaded = () => group.files.map((f, i) => ({ ...f, i })).filter((f) => !f.own);
  const logGives = (r) => r.steps.some((s) => (s.observation || "").trim());
  // A sample waits for its file when the group has files and nothing says which is its own.
  const waits = (r) => !r.files.length && !r.evidence.length && !logGives(r) && (uploaded().length > 0 || r.named.length > 0 || !(r.question || "").trim());
  const ready = () => group.rows.filter((r) => !waits(r));
  const toCheck = () => ready().filter((r) => !r.result);
  const parts = (files) => files.reduce((n, i) => n + group.files[i].parts.length, 0);

  // What was wrong with a list's lines stays until the next list (D-402).
  const listNotes = () => group.notes.filter((n) => n.list);

  // ---- Samples into the group ----

  function put(sample, result = null) {
    if (group.rows.length >= most) { group.notes = [...listNotes(), { text: t("tooMany", { m: int(most), n: int(1) }), bad: true }]; return null; }
    const made = { question: null, evidence: [], steps: [], files: [], label: null, kind: null, task: null, profile: null, named: [], ...sample, key: group.key++, guess: false, state: result ? "done" : "waiting", stage: null, result, error: null };
    made.chosen = made.files.length > 0;
    group.rows.push(made);
    return made;
  }

  // One source on the group's shelf; a file given before, or a text typed twice, keeps its one place.
  function shelve(file) {
    const same = group.files.findIndex((f) => f.name === file.name && f.own === file.own && f.parts.length === file.parts.length && f.parts.every((p, i) => p === file.parts[i]));
    return same >= 0 ? same : group.files.push(file) - 1;
  }

  // The sources of the form: the parts of one file are one source again, each typed text a source of its own.
  function sourcesOf(value) {
    const files = [];
    let last = null;
    value.sources.forEach((text, i) => {
      if (!text.trim()) return;
      const name = value.names[i] ? value.names[i].split(" · ")[0] : null;
      const page = value.pages[i] && window.TGClaimMap ? window.TGClaimMap.sourcePages([{ text, pages: value.pages[i] }]).source_pages?.[0] ?? null : null;
      if (name && last?.name === name) { last.parts.push(text); last.pages.push(page); return; }
      last = { name, own: !name, parts: [text], pages: [page] };
      files.push(last);
    });
    return files;
  }

  function add(value, result = null, label = null) {
    on = true;
    group.saved = false;
    const made = put({
      question: value.question.trim() || null, answer: value.answer, evidence: window.TGReport ? window.TGReport.passages(value.evidence) : [],
      files: sourcesOf(value).map(shelve), label, task: value.task || null, profile: value.profile || null,
    }, result);
    if (made) { group.notes = listNotes(); matchFiles(); }
    draw();
    return !!made;
  }

  // A file of samples among the files given: the group takes it, and the files beside it are the samples' sources. Returns
  // false when there is none, and the files are then one answer's sources.
  async function take(files) {
    const lists = files.filter((f) => /\.jsonl$/i.test(f.name));
    let first = null;
    if (!lists.length) {
      // A .json file is a source (data the answer is about) unless it is a list of at least two samples and nothing else.
      const one = files.filter((f) => /\.json$/i.test(f.name) && f.size <= MAX_FILE_BYTES);
      for (const f of one) {
        const text = await f.text();
        if (text.trimStart()[0] !== "[") continue;
        const read = await post("/api/groups/read", { text }).catch(() => null);
        if (read && read.samples.length > 1 && !read.faults.length) { lists.push(f); first = read; break; }
      }
      if (!lists.length) return false;
    }
    on = true;
    busy += 1;
    const mine = group; // it may be closed, or another opened, while a file is read
    group.saved = false;
    group.notes = [];
    // Files added before the list, with no answer beside them yet, were meant for its samples.
    const before = C.filesAlone();
    if (before) sourcesOf(before).forEach(shelve);
    draw();
    C.redraw();
    for (const file of lists) {
      try {
        if (file.size > MAX_FILE_BYTES) throw new Error(tr("form.tooBig", { name: file.name, mb: num(file.size / 1e6, 1) }));
        const read = first || (await post("/api/groups/read", { text: await file.text() }));
        if (mine !== group) break;
        first = null;
        const places = read.files.map((f) => shelve({ ...f, pages: [] }));
        const room = most - group.rows.length;
        for (const s of read.samples.slice(0, room)) {
          const { line, odd_label: odd, key, ...sample } = s;
          put({ ...sample, files: s.files.map((i) => places[i]) });
        }
        const placed = Math.min(read.samples.length, room);
        const left = read.left + read.samples.length - placed;
        const odd = read.samples.slice(0, room).filter((s) => s.odd_label).length;
        const tell = (text, bad = true) => group.notes.push({ text, bad, list: true });
        tell(tn("read", placed, { name: file.name }), !placed);
        for (const f of read.faults.slice(0, 8)) tell(t("faultLine", { l: int(f.line), why: t(`fault.${f.code}`) }));
        if (read.faults.length > 8) tell(t("faultMore", { n: int(read.faults.length - 8) }));
        if (left) tell(t("tooMany", { m: int(most), n: int(left) }));
        if (odd) tell(tn("oddLabel", odd));
      } catch (e) {
        mine.notes.push({ text: tr("form.fileError", { name: file.name, error: e.message }), bad: true });
      }
    }
    busy -= 1;
    await addFiles(mine === group ? files.filter((f) => !lists.includes(f)) : []);
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
    return true;
  }

  async function addFiles(files) {
    const mine = group;
    busy += 1;
    draw();
    for (const file of files) {
      try {
        if (file.size > MAX_FILE_BYTES) throw new Error(tr("form.tooBig", { name: file.name, mb: num(file.size / 1e6, 1) }));
        const read = await C.stream("/api/documents/read", { name: file.name, data: await C.base64(file) }, () => {});
        if (mine !== group) break;
        if (!read.parts.length) throw new Error(t("fault.words"));
        shelve({ name: file.name, own: false, parts: read.parts.slice(0, MAX_PARTS), pages: read.parts.slice(0, MAX_PARTS).map((_, k) => (read.starts?.[k] ? { starts: read.starts[k] } : null)) });
        if (read.parts.length > MAX_PARTS) group.notes.push({ text: tr("form.partial", { placed: int(MAX_PARTS), n: int(read.parts.length), name: file.name, max: int(MAX_PARTS) }), bad: true });
        const scan = window.TGReport?.scanNote(file.name, read.scans);
        if (scan) group.notes.push({ text: scan, bad: false });
      } catch (e) {
        mine.notes.push({ text: tr("form.fileError", { name: file.name, error: e.message }), bad: true });
      }
    }
    busy -= 1;
    await matchFiles();
    draw();
    C.redraw();
  }

  // A sample checked beside other sources is another check: its old report goes.
  function place(r, files, guess, chosen) {
    if (files.join() !== r.files.join()) {
      Object.assign(r, { files, result: null, state: "waiting", error: null });
      if (shown === r.key) { shown = null; C.clear(); }
    }
    Object.assign(r, { guess, chosen });
  }

  // A file for each sample whose sources no person gave or chose: the one its line names, the only one there is, or the one
  // the server finds by the words they share, marked as a guess. Every file added or taken out asks it anew, or a sample
  // stays beside the first file added (D-402). One that fits none waits for the person; if it has a report already, the
  // report stays and its file is marked. While the group is checked nothing moves, or the report of the old file would stand
  // beside the new one: the files that came meanwhile are looked at when the check ends.
  async function matchFiles() {
    if (job) { job.late = true; return; }
    asked += 1;
    const turn = asked;
    const files = uploaded();
    const ask = [];
    for (const r of group.rows.filter((x) => !x.chosen)) {
      const named = r.named.map((n) => files.find((f) => f.name.toLowerCase() === n.split(/[\\/]/).pop().toLowerCase())).filter(Boolean);
      if (named.length) place(r, [...new Set(named.map((f) => f.i))], false, false);
      else if (files.length && !r.named.length && !r.evidence.length && !logGives(r)) ask.push(r);
    }
    const unsure = (r) => { r.guess = r.files.length > 0 && files.length > 1; };
    try {
      const found = ask.length ? await post("/api/groups/match", { answers: ask.map((r) => ({ question: r.question, answer: r.answer })), files: files.map((f) => f.parts.join("\n")) }) : null;
      if (job) { job.late = true; return; }
      if (turn !== asked) return;
      ask.forEach((r, k) => {
        if (r.chosen || !group.rows.includes(r)) return;
        const at_ = found.files[k];
        if (at_ != null) place(r, [files[at_].i], files.length > 1, false);
        else if (r.result) unsure(r);
        else place(r, [], false, false);
      });
    } catch { if (turn === asked && !job) ask.forEach(unsure); /* the person chooses */ }
    await tally();
    draw();
  }

  // ---- The check ----

  const forServer = (r) => ({ key: r.key, question: r.question, answer: r.answer, evidence: r.evidence, steps: r.steps, files: r.files, label: r.label, kind: r.kind, task: r.task, profile: r.profile, chosen: r.chosen, named: r.named });
  const resultOf = (r) => ({ report: r.result.report ?? null, light: r.result.light ?? null, seconds: r.result.seconds ?? 0, task: r.result.task ?? null, profile: r.result.profile ?? null });

  async function check(all = false) {
    const go = all ? ready() : toCheck();
    if (!go.length || job) return;
    const abort = new AbortController();
    job = { abort, total: go.length, done: 0, seconds: [] };
    const before = group.rows.filter((r) => r.result && !go.includes(r));
    for (const r of go) Object.assign(r, { result: null, state: "waiting", stage: null, error: null });
    group.opened = null;
    group.notes = group.notes.filter((n) => n.bad);
    if (go.some((r) => r.key === shown)) { shown = null; C.clear(); }
    draw();
    C.redraw();
    if (group.id === null) group.version = C.version?.() ?? null;
    const body = {
      group: group.id, files: group.files, samples: group.rows.map(forServer), run: go.map((r) => r.key),
      gone: group.rows.filter((r) => !r.result).map((r) => r.key), // a sample whose sources changed lost its report here, and loses the kept one
      ready: group.id === null ? Object.fromEntries(before.map((r) => [r.key, resultOf(r)])) : {},
    };
    try {
      await C.stream("/api/groups/check", body, (e) => {
        if (e.type === "group") { group.id = e.group; group.saved = e.group !== null; return draw(); }
        const r = row(e.key);
        if (!r) return undefined;
        if (e.type === "stage") { r.stage = e.stage; return drawState(r); }
        if (e.type === "queued") { r.stage = "queued"; return drawState(r); }
        r.state = e.state;
        if (e.state === "done") {
          r.result = e.result;
          r.checked = new Date().toISOString();
          job.seconds.push(e.result.seconds);
        }
        if (e.state === "failed") r.error = e.error;
        if (e.state !== "checking") { job.done += 1; tally(); }
        return draw();
      }, abort.signal);
    } catch (e) {
      if (!abort.signal.aborted) group.notes.push({ text: tr("common.checkFailed", { error: e.message }), bad: true });
    } finally {
      for (const r of group.rows) if (r.state === "checking") r.state = "waiting";
      const { late } = job;
      job = null;
      await (late ? matchFiles() : tally());
      await listKept();
      draw();
      C.redraw();
    }
  }

  // The counts come from the server, so the page and its downloads tell the figures the tests hold (web/groups.py's score);
  // a kept group's right answers are kept with it.
  async function tally() {
    if (!group.rows.some((r) => r.result)) { group.score = null; return; }
    const rows = group.rows.map((r) => ({ key: r.key, label: r.label, verdict: r.result?.report?.verdict ?? null, kind: r.kind }));
    const mine = group;
    try {
      const score = await post("/api/groups/score", { group: group.id, rows });
      if (mine === group) { group.score = score; drawSummary(); }
    } catch { /* the table still stands */ }
  }

  // ---- The groups this computer keeps ----

  async function listKept() {
    try {
      const found = await json("/api/groups", { cache: "no-store" });
      keeps = found.keeps;
      kept = found.groups;
      most = found.most;
    } catch { /* the server is not up yet */ }
  }

  async function open(id) {
    try {
      const found = await json(`/api/groups/${id}`, { cache: "no-store" });
      group = { ...fresh(), id, files: found.files, saved: true, opened: found.samples.find((s) => s.checked)?.checked ?? found.created };
      // Who chose its files is kept with each sample; in a group kept before that, the only file there was counts as not chosen.
      const only = uploaded().length === 1 ? String(uploaded()[0].i) : null;
      group.rows = found.samples.map((s) => {
        const chosen = s.chosen ?? (s.files.length > 0 && s.files.join() !== only);
        const named = s.named ?? [];
        return { ...s, named, guess: !chosen && !named.length && s.files.length > 0 && uploaded().length > 1, chosen, stage: null, error: null, state: s.result ? "done" : "waiting" };
      });
      group.key = Math.max(-1, ...group.rows.map((r) => r.key)) + 1;
      group.version = found.samples.find((s) => s.version)?.version ?? null;
      on = true;
      shown = null;
      await tally();
    } catch {
      await listKept();
    }
    draw();
    C.redraw();
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function close() {
    on = false;
    group = fresh();
    sure = false;
    shown = null;
    picking = null;
    await listKept();
    draw();
    C.clear();
  }

  async function erase(id) {
    try { await json(`/api/groups/${id}`, { method: "DELETE" }); } catch { /* gone already */ }
    if (group.id === id) return close();
    await listKept();
    return draw();
  }

  async function remove(key) {
    const r = row(key);
    group.rows = group.rows.filter((x) => x !== r);
    // A text only that sample had goes with it, as in the store; its place stays, since the others name theirs by number.
    group.files = group.files.map((f, i) => (f.own && !group.rows.some((x) => x.files.includes(i)) ? { name: null, own: true, parts: [""], pages: [] } : f));
    if (group.id !== null) await json(`/api/groups/${group.id}/samples/${key}`, { method: "DELETE" }).catch(() => {});
    if (shown === key) { shown = null; C.clear(); }
    if (!group.rows.length && group.id !== null) return erase(group.id);
    if (!group.rows.length && !group.files.some((f) => !f.own)) return close();
    await tally();
    draw();
    return C.redraw();
  }

  function dropFile(i) {
    for (const r of group.rows) {
      if (r.files.includes(i)) { const rest = r.files.filter((x) => x !== i); place(r, rest, false, r.chosen && rest.length > 0); }
      r.files = r.files.map((x) => (x > i ? x - 1 : x));
    }
    group.files.splice(i, 1);
    matchFiles().then(() => C.redraw());
  }

  function choose(r, i, chosen) {
    const files = chosen ? [...r.files, i].sort((a, b) => a - b) : r.files.filter((x) => x !== i);
    if (parts(files) > MAX_PARTS) { group.notes = [...listNotes(), { text: t("fault.long_documents"), bad: true }]; return draw(); }
    place(r, files, false, true);
    tally();
    draw();
    return C.redraw();
  }

  function report(key) {
    const r = row(key);
    if (!r?.result) return;
    shown = key;
    const sources = r.files.flatMap((i) => group.files[i].parts.map((text, k) => ({ text, name: group.files[i].name, pages: group.files[i].pages?.[k] ? { text, ...group.files[i].pages[k] } : null })));
    C.show({
      question: r.question || "", answer: r.answer, evidence: r.evidence.join("\n"), task: r.task || "", profile: r.profile || "", exampleId: null,
      sources: sources.map((s) => s.text), names: sources.map((s) => s.name), pages: sources.map((s) => s.pages),
    }, r.result, { title: t("reportOf", { i: at(r) }), run: r.steps.length > 0 });
    draw();
  }

  // ---- What is taken away ----

  const csvCell = (x) => {
    const s = String(x ?? "");
    return `"${(/^[=+\-@\t\r]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`; // a cell is never read as a formula
  };
  const errorsOf = (r) => (r.result?.report ? r.result.report.claims.filter((c) => c.status !== "supported") : []);
  const judged = (r) => (!r.label || !r.result?.report ? null : r.result.report.verdict === "uncertain" ? "unsure" : r.result.report.verdict === r.label ? "right" : "wrong");
  // The report names its most suspected step in every run, a right one too: it went wrong only where the answer did (D-402).
  const failedStep = (v) => (v?.verdict === "hallucinated" ? v.agent?.suspected_step : null);
  const namesOf = (r) => r.files.map((i) => group.files[i].name || t("ownText"));

  function csv() {
    const head = ["sample", "question", "answer", "sources", "verdict", "risk", "sentences", "flagged", "really", "judged", "kind", "failed_step", "seconds", "checked"];
    const lines = group.rows.map((r, k) => {
      const v = r.result?.report;
      return [k + 1, r.question, r.answer, namesOf(r).join("; "), v?.verdict ?? "", v ? v.risk.toFixed(4) : "", v?.claims.length ?? "", v ? errorsOf(r).length : "", r.label, judged(r), r.kind, failedStep(v) ?? "", r.result?.seconds ?? "", r.checked ?? ""];
    });
    return `\ufeff${[head, ...lines].map((l) => l.map(csvCell).join(",")).join("\r\n")}\r\n`;
  }

  // Each line is a sample as the group takes it back, with what the Guardian found under a name of its own.
  function jsonl() {
    return group.rows.map((r) => JSON.stringify({
      ...(r.question ? { question: r.question } : {}), documents: r.files.map((i) => ({ ...(group.files[i].name ? { name: group.files[i].name } : {}), text: group.files[i].parts.join("\n\n") })), ...(r.named.length && !r.files.length ? { files: r.named } : {}),
      answer: r.answer, ...(r.evidence.length ? { evidence: r.evidence } : {}), ...(r.steps.length ? { agent_log: r.steps } : {}), ...(r.label ? { label: r.label } : {}), ...(r.kind ? { type: r.kind } : {}),
      ...(r.result ? { truth_guardian: { ...(judged(r) ? { judged: judged(r) } : {}), seconds: r.result.seconds, checked: r.checked, report: r.result.report, ...(r.result.light ? { light: r.result.light } : {}) } } : {}),
    })).join("\n") + "\n";
  }

  function save(name, text, type) {
    const url = URL.createObjectURL(new Blob([text], { type }));
    Object.assign(document.createElement("a"), { href: url, download: name }).click();
    URL.revokeObjectURL(url);
  }

  // ---- Drawing ----

  const verdictOf = (v) => `<span class="gs-verdict ${v}">${esc(tr(`verdict.${v}`))}</span>`;

  function stateHTML(r) {
    if (r.state === "checking") {
      const key = `stage.${r.stage}`;
      return `<span class="gs-now"><span class="gs-dot" aria-hidden="true"></span>${esc(r.stage === "queued" ? tr("panels.waiting") : r.stage && tr(key) !== key ? tr(key) : t("checking"))}</span>`;
    }
    if (r.error) return `<span class="bad">${esc(t("failed", { error: r.error }))}</span>`;
    const v = r.result?.report;
    if (v) {
      const step = failedStep(v);
      const j = judged(r);
      return `${verdictOf(v.verdict)}${j ? `&nbsp;<span class="gs-judged ${j}" title="${esc(t(`judged.${j}`))}" aria-label="${esc(t(`judged.${j}`))}">${{ right: "✓", wrong: "✗", unsure: "?" }[j]}</span>` : ""}${step != null ? `<span class="rp-small">${esc(t("step", { i: int(step) }))}</span>` : ""}`;
    }
    if (r.result?.light) return `<span class="rp-small">${esc(r.result.light.left_out?.length ? t("light") : tr("blame.no_sources"))}</span>`;
    return `<span class="rp-small">${esc(waits(r) ? t("choose") : t("waiting"))}</span>`;
  }

  function filesHTML(r) {
    const files = uploaded();
    const own = r.files.filter((i) => !group.files[i].name).length;
    const chips = [
      ...r.files.filter((i) => group.files[i].name).map((i) => `<span class="gs-file" dir="auto">${esc(group.files[i].name)}</span>`),
      own ? `<span class="gs-file">${esc(tn("own", own))}</span>` : "",
      r.evidence.length ? `<span class="gs-file soft">${esc(t("withEvidence"))}</span>` : "",
      r.steps.length ? `<span class="gs-file soft">${esc(tn("withLog", r.steps.length))}</span>` : "",
    ].filter(Boolean).join("");
    const absent = r.chosen && r.files.length ? [] : r.named.filter((n) => !files.some((f) => f.name.toLowerCase() === n.split(/[\\/]/).pop().toLowerCase()));
    const lacks = absent.length ? `<span class="gs-choose">${esc(t("notFound", { name: absent.join(", ") }))}</span>` : "";
    const text = chips || lacks ? `${chips}${lacks}` : `<span class="gs-choose">${esc(waits(r) ? t("choose") : t("questionOnly"))}</span>`;
    if (!files.length || job) return `<div class="gs-files">${text}</div>`;
    return `<details class="gs-pick" data-pick="${r.key}" ${picking === r.key ? "open" : ""}>
      <summary aria-label="${esc(t("change", { i: at(r) }))}"><span class="gs-files">${text}</span>${r.guess ? `<span class="gs-guess">${esc(t("guess"))}</span>` : ""}</summary>
      <div class="gs-menu">${files.map((f) => `<label><input type="checkbox" data-file="${f.i}" data-row="${r.key}" ${r.files.includes(f.i) ? "checked" : ""}> <span dir="auto">${esc(f.name)}</span></label>`).join("")}</div></details>`;
  }

  function rowHTML(r) {
    const v = r.result?.report;
    return `<tr data-key="${r.key}" class="${shown === r.key ? "shown" : ""}${waits(r) ? " wait" : ""}">
      <td class="num">${at(r)}</td>
      <td class="gs-text">${r.question ? `<span class="rp-small" dir="auto">${esc(r.question)}</span>` : ""}<span dir="auto" title="${esc(r.answer.slice(0, 600))}">${esc(r.answer.slice(0, 400))}</span></td>
      <td>${filesHTML(r)}</td>
      <td><select data-label="${r.key}" aria-label="${esc(t("truthOf", { i: at(r) }))}">
        ${["", "grounded", "hallucinated"].map((x) => `<option value="${x}" ${x === (r.label || "") ? "selected" : ""}>${esc(x ? tr(`verdict.${x}`) : t("unknown"))}</option>`).join("")}</select></td>
      <td class="gs-state">${stateHTML(r)}</td>
      <td class="num">${v ? esc(pct(v.risk)) : "–"}</td>
      <td class="num">${v ? esc(t("ofAll", { a: int(errorsOf(r).length), n: int(v.claims.length) })) : "–"}</td>
      <td class="gs-acts">${r.result ? `<button type="button" class="btn-ghost" data-report="${r.key}" ${shown === r.key ? 'aria-pressed="true"' : ""}>${esc(t("report"))}</button>` : ""}
        <button type="button" class="ck-remove" data-out="${r.key}" aria-label="${esc(t("remove", { i: at(r) }))}" ${job ? "disabled" : ""}>×</button></td></tr>`;
  }

  // The same file under different answers: where one file served at least two checked samples.
  function byFile() {
    const rows = group.files.map((f, i) => ({ name: f.name || t("ownText"), found: group.rows.filter((r) => r.files.includes(i) && r.result?.report) })).filter((x) => x.found.length > 1);
    if (!rows.length) return "";
    return `<h5 class="gs-h">${esc(t("byFile"))}</h5><div class="table-wrap"><table class="facts"><thead><tr><th>${esc(t("col.files"))}</th><th class="num">${esc(t("samples"))}</th>${VERDICTS.map((v) => `<th class="num">${esc(tr(`verdict.${v}`))}</th>`).join("")}<th>${esc(t("highest"))}</th></tr></thead>
      <tbody>${rows.map(({ name, found }) => {
        const top = found.reduce((a, b) => (b.result.report.risk > a.result.report.risk ? b : a));
        return `<tr><td dir="auto">${esc(name)}</td><td class="num">${int(found.length)}</td>${VERDICTS.map((v) => `<td class="num">${int(found.filter((r) => r.result.report.verdict === v).length)}</td>`).join("")}<td>${esc(t("riskOf", { i: at(top), p: pct(top.result.report.risk) }))}</td></tr>`;
      }).join("")}</tbody></table></div>`;
  }

  function summaryHTML() {
    const s = group.score;
    if (!s || !group.rows.some((r) => r.result)) return "";
    const list = (keys) => keys.map(row).filter(Boolean).map(at).join(tr("common.comma"));
    return `<div class="rp-card gs-sum"><h4>${esc(t("results"))}</h4>
      <div class="gs-tiles">
        <div><b>${esc(t("ofAll", { a: int(s.checked), n: int(s.samples) }))}</b><span>${esc(t("checked"))}</span></div>
        ${VERDICTS.map((v) => `<div class="${v}"><b>${int(s[v])}</b><span>${esc(tr(`verdict.${v}`))}</span></div>`).join("")}
        ${s.labelled ? `<div class="strong"><b>${esc(pct(s.accuracy))}</b><span>${esc(t("accuracy", { r: int(s.right), n: int(s.labelled) }))}</span></div>` : ""}
      </div>
      ${s.labelled ? `<ul class="gs-facts">
        ${s.recall != null ? `<li>${esc(t("caught", { p: pct(s.recall) }))}${s.precision != null ? `${esc(tr("common.comma"))}${esc(t("precision", { p: pct(s.precision) }))}` : ""}${s.f1 != null ? `${esc(tr("common.comma"))}<span dir="ltr">F1</span> ${esc(num(s.f1))}` : ""}</li>` : ""}
        ${s.missed.length ? `<li class="bad">${esc(t("missed", { list: list(s.missed) }))}</li>` : ""}
        ${s.alarms.length ? `<li class="bad">${esc(t("alarms", { list: list(s.alarms) }))}</li>` : ""}
        ${s.unsure ? `<li>${esc(tn("unsure", s.unsure))}</li>` : ""}
        ${s.kinds.length ? `<li>${esc(t("kinds", { list: s.kinds.map((k) => t("kind", { kind: k.kind, a: int(k.caught), n: int(k.samples) })).join(tr("common.comma")) }))}</li>` : ""}
      </ul>` : `<p class="rp-small">${esc(t("noTruth"))}</p>`}
      ${byFile()}
      <div class="chips"><button type="button" class="btn-ghost" data-do="csv">${esc(t("csv"))}</button><button type="button" class="btn-ghost" data-do="jsonl">${esc(t("jsonl"))}</button></div></div>`;
  }

  function keptHTML() {
    if (on || !kept.length) return "";
    return `<div class="gs-kept"><span class="rp-small">${esc(t("kept"))}</span><div class="chips">${kept.map((g) => `<span class="gs-keep">
      <button type="button" class="chip" data-open="${g.id}">${esc(t("keptItem", { d: day(g.created), n: int(g.samples) }))}</button></span>`).join("")}</div></div>`;
  }

  function timeLeft() {
    const each = job.seconds.length ? job.seconds.reduce((a, b) => a + b, 0) / job.seconds.length : SECONDS;
    const left = Math.max(0, job.total - job.done) * each;
    return left < 90 ? t("left", { t: tr("common.seconds", { s: int(Math.ceil(left / 5) * 5) }) }) : t("left", { t: t("minutes", { m: int(Math.round(left / 60)) }) });
  }

  function footHTML() {
    const n = toCheck().length;
    const waiting = group.rows.filter(waits).length;
    if (job) {
      return `<div class="gs-run"><div class="gs-bar" role="progressbar" aria-valuemin="0" aria-valuemax="${job.total}" aria-valuenow="${job.done}"><span style="inline-size:${(100 * job.done) / job.total}%"></span></div>
        <span class="rp-small" aria-live="polite">${esc(t("running", { done: int(job.done), n: int(job.total) }))} · ${esc(timeLeft())}</span>
        <button type="button" class="btn-ghost" data-do="stop">${esc(t("stop"))}</button></div>`;
    }
    const again = ready().length && !n;
    return `<div class="gs-foot">
      <div class="gs-says">
        ${group.rows.some((r) => r.guess && !r.result) ? `<p class="rp-warn">${esc(t("guessNote"))}</p>` : ""}
        ${waiting ? `<p class="rp-warn">${esc(tn("wait", waiting))}</p>` : ""}
      </div>
      <button type="button" class="${again ? "btn-ghost" : "btn-primary"} ck-submit" data-do="${again ? "again" : "check"}" ${(!n && !again) || busy || !C.ready() || C.busy() ? "disabled" : ""}>${esc(!C.ready() ? tr("common.loadingModels") : again ? t("again") : tn("check", n))}</button></div>`;
  }

  function draw() {
    panel.hidden = !on && !kept.length;
    if (!on) { panel.innerHTML = keptHTML(); return wire(); }
    const side = panel.querySelector(".gs-wrap")?.scrollLeft;
    const at_ = panel.contains(document.activeElement) ? document.activeElement : null;
    const held = at_ && [...at_.attributes].filter((a) => a.name.startsWith("data-")).map((a) => `[${a.name}="${a.value}"]`).join("");
    const files = uploaded();
    const told = group.rows.length < 2 && !group.saved ? "" : group.opened ? t("savedOn", { d: day(group.opened), v: group.version ?? "" }) : group.saved ? t("saved") : keeps ? t("willSave") : t("notSaved");
    panel.innerHTML = `<div class="rp-card gs-card">
      <div class="gs-head"><h4>${esc(tn("title", group.rows.length))}</h4>
        <div class="chips end">
          ${group.id !== null && !job ? `<button type="button" class="btn-ghost${sure ? " bad" : ""}" data-do="delete">${esc(sure ? t("deleteSure") : t("delete"))}</button>` : ""}
          <button type="button" class="btn-ghost" data-do="close" ${job ? "disabled" : ""}>${esc(t("close"))}</button></div></div>
      ${told ? `<p class="rp-small">${esc(told)}</p>` : ""}
      <div class="chips gs-shelf"><span class="rp-small">${esc(t("files"))}</span>
        ${files.map((f) => `<span class="gs-file" dir="auto">${esc(f.name)}<button type="button" data-drop="${f.i}" aria-label="${esc(t("fileOut", { name: f.name }))}" ${job ? "disabled" : ""}>×</button></span>`).join("")}
        <input type="file" id="gs-add" multiple accept="${esc(C.accept)}" hidden><label for="gs-add" class="chip file-btn${busy || job ? " off" : ""}">${esc(busy ? tr("form.reading") : tr("form.addFiles"))}</label></div>
      ${group.notes.length ? `<ul class="gs-notes" role="status">${group.notes.map((n) => `<li class="rp-small${n.bad ? " bad" : ""}">${esc(n.text)}</li>`).join("")}</ul>` : ""}
      ${group.rows.length ? `<div class="table-wrap gs-wrap"><table class="facts gs-table"><thead><tr><th class="num">#</th>${["sample", "files", "truth", "verdict", "risk", "errors"].map((c) => `<th${c === "risk" || c === "errors" ? ' class="num"' : ""}>${esc(t(`col.${c}`))}</th>`).join("")}<th></th></tr></thead>
        <tbody>${group.rows.map(rowHTML).join("")}</tbody></table></div>` : ""}
      ${footHTML()}</div><div id="gs-summary">${summaryHTML()}</div>`;
    wire();
    // A table drawn anew keeps its place and the control a person was on.
    const wrap = panel.querySelector(".gs-wrap");
    if (wrap && side) wrap.scrollLeft = side;
    if (held) panel.querySelector(held)?.focus({ preventScroll: true });
    return undefined;
  }

  function drawState(r) {
    const cell = panel.querySelector(`tr[data-key="${r.key}"] .gs-state`);
    if (cell) cell.innerHTML = stateHTML(r);
  }
  function drawSummary() {
    const el = panel.querySelector("#gs-summary");
    if (el) { el.innerHTML = summaryHTML(); wireSummary(); }
  }

  const on_ = (selector, event, fn, where = panel) => where.querySelectorAll(selector).forEach((el) => el.addEventListener(event, () => fn(el)));
  function wireSummary() {
    const el = panel.querySelector("#gs-summary");
    if (!el) return;
    on_('[data-do="csv"]', "click", () => save("truth-guardian-group.csv", csv(), "text/csv;charset=utf-8"), el);
    on_('[data-do="jsonl"]', "click", () => save("truth-guardian-group.jsonl", jsonl(), "application/x-ndjson"), el);
  }
  function wire() {
    wireSummary();
    on_("[data-open]", "click", (b) => open(Number(b.dataset.open)));
    on_("[data-report]", "click", (b) => report(Number(b.dataset.report)));
    on_("[data-out]", "click", (b) => remove(Number(b.dataset.out)));
    on_("[data-drop]", "click", (b) => dropFile(Number(b.dataset.drop)));
    on_("[data-label]", "change", (s) => { const r = row(Number(s.dataset.label)); r.label = s.value || null; drawState(r); tally(); });
    on_("[data-file]", "change", (c) => choose(row(Number(c.dataset.row)), Number(c.dataset.file), c.checked));
    on_("[data-pick]", "toggle", (d) => { const key = Number(d.dataset.pick); if (d.open) picking = key; else if (picking === key) picking = null; });
    on_('[data-do="check"]', "click", () => check());
    on_('[data-do="again"]', "click", () => check(true));
    on_('[data-do="stop"]', "click", () => job?.abort.abort());
    on_('[data-do="close"]', "click", () => close());
    on_('[data-do="delete"]', "click", () => {
      if (sure) { sure = false; return erase(group.id); }
      sure = true;
      setTimeout(() => { if (sure) { sure = false; draw(); } }, 5000);
      return draw();
    });
    panel.querySelector("#gs-add")?.addEventListener("change", async (e) => {
      const files = [...(e.target.files || [])];
      group.notes = listNotes();
      if (files.length && !(await take(files))) addFiles(files);
    });
  }
  // Files dropped on the group are its own; one open list of files closes when a person clicks beside it.
  panel.addEventListener("dragover", (e) => { if (on && !job && e.dataTransfer?.types.includes("Files")) { e.preventDefault(); panel.classList.add("drop"); } });
  panel.addEventListener("dragleave", (e) => { if (!panel.contains(e.relatedTarget)) panel.classList.remove("drop"); });
  panel.addEventListener("drop", async (e) => {
    panel.classList.remove("drop");
    if (!on || job || !e.dataTransfer?.files.length) return;
    e.preventDefault();
    const files = [...e.dataTransfer.files];
    group.notes = listNotes();
    if (!(await take(files))) addFiles(files);
  });
  document.addEventListener("click", (e) => { if (picking !== null && !e.target.closest?.(".gs-pick")) panel.querySelector(".gs-pick[open]")?.removeAttribute("open"); });

  window.TGGroup = {
    active: () => on, running: () => !!job, next: () => group.rows.length + 1, full: () => group.rows.length >= most,
    // Whether the form's sample may come without a source: the group then finds one among its files.
    finds: () => uploaded().length > 0, add, take, refresh: () => { if (!job) draw(); },
  };
  if (window.TG) window.TG.onLang(draw);
  listKept().then(() => { draw(); C.redraw(); });
})();
