// Check an agent, as on the previous site's agent page (pages/Agent.tsx), with two ways in (D-320):
// 1. Another agent's run ("ready"): write an agent run by hand in plain lines (D-323), or take a sample of TG-Agent dev, a few at a time from
//    a random place, that only fills the box (D-386), with the documents the agent was given (pasted or read from files,
//    D-386); choose how strict the live Guardian is, press the button, and watch
//    the steps arrive one by one; each is checked only against the question, the documents given and the tool outputs before it, and the
//    Guardian stops the run at the step where it would have stepped in.
// 2. Our agent, live: the project's own agent (rag/agent.py, /api/agent/run) does a task from the documents now. Each
//    turn it says what it will do and uses a tool that only reads (search the documents, list them, calculate); the
//    Guardian reads each step as it comes, and when a step states what no tool returned it sends the agent back once;
//    a second stop ends the run with nothing unsupported shown. The final answer gets the Guardian's whole check. If
//    the agent cannot finish, the ordinary answer from the documents is given, written word by word, its steps still
//    shown. A clock tells each stage; the run can be cancelled.
// Both are drawn as the Guardian's path (D-220): a rail down the steps with a shield on each step it has checked,
// green where the step passed, amber for a warning, red where it stopped, dark emerald where it sent the live agent
// back; and both end the same way: TG_TRACER's suspicion for every step, TG5's word on the whole run (D-273: a large
// open model on this computer, Qwen3.6-35B-A3B, 13 GB; nothing is sent anywhere), and the final answer's report. For a
// ready run these come at once; for a live run they come on a button, since on a slow processor they take minutes.
// Server: /api/examples/agents (the samples), /api/examples/{id}, /api/agent (streamed, its result is the report),
// /api/agent/judge (TG5's word on the run), /api/ask/generators (whether the local model can run), /api/agent/run.

(() => {
  const root = document.getElementById("agent-tab");
  if (!root) return;
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const has = (key) => tr(key) !== key;
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const lang = () => (window.TG ? window.TG.lang : "en");
  const loc = () => ({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang();
  const num = (x, d = 2) => (x == null ? "–" : new Intl.NumberFormat(loc(), { minimumFractionDigits: d, maximumFractionDigits: d }).format(x));
  const int = (x) => new Intl.NumberFormat(loc()).format(x);
  const pct = (x) => (x == null ? "–" : new Intl.NumberFormat(loc(), { style: "percent", maximumFractionDigits: 0 }).format(x));
  const short = (text, n = 600) => (text.length > n ? `${text.slice(0, n - 1)}…` : text);
  const STEP_MS = 1400;
  const SAMPLE = {
    question: "When did the Marlow Public Library open, and who designed it?",
    steps: [
      { step: 1, kind: "action", content: "call search('opening year of the Marlow Public Library')", observation: "The Marlow Public Library opened in 1932 and holds about 40,000 books." },
      { step: 2, kind: "thought", content: "The library opened in 1932. The question also asks who designed the building." },
      { step: 3, kind: "thought", content: "The building was designed by the architect Helen Ward." },
      { step: 4, kind: "answer", content: "The Marlow Public Library opened in 1932; its building was designed by Helen Ward." },
    ],
  };
  // A run written by hand (D-323): one line per step, each beginning with its label (in English, or in Persian); a line
  // without one goes on with the line above, so a long observation can take several lines.
  const LABELS = [
    [/^(?:final answer|answer|پاسخ نهایی|پاسخ|جواب)$/i, "answer"],
    [/^(?:question|task|پرسش|سوال|سؤال)$/i, "question"],
    [/^(?:thought|thinking|reasoning|فکر|اندیشه)$/i, "thought"],
    [/^(?:action|tool call|act|کنش|اقدام)$/i, "action"],
    [/^(?:observation|tool output|result|مشاهده|نتیجه|خروجی ابزار)$/i, "observation"],
  ];
  const HEAD = /^(?:[-*•]\s*|\d+[.)]\s*)?([^:：]{1,24}?)\s*[:：]\s?(.*)$/;
  // The kind of step a line begins, or null for a line without a label.
  const kindOf = (line) => { const head = line.match(HEAD); return (head && LABELS.find(([label]) => label.test(head[1].trim()))?.[1]) || null; };
  const LIMITS = { steps: 30, step: 5000, question: 1000 }; // as /api/agent takes them (web/app.py MAX_STEPS, MAX_STEP, MAX_QUESTION)
  // One file button (the owner, D-386): a text file written as a run goes into the run box, any other file is a document.
  const RUN_TYPES = /\.(?:txt|md|markdown|log)$/i;
  const MAX_RUN_FILE = 200_000;
  // D-386: the documents the agent was given with a run written by hand (the passages it retrieved, or had before its
  // first step), taken as the Check page takes its sources: /api/documents reads a file into parts, ten boxes at most.
  const MAX_GIVEN = 10; // web/app.py MAX_SOURCES
  const MAX_GIVEN_BYTES = 10_000_000; // web/documents.py MAX_BYTES
  const GIVEN_FILES = ".pdf,.docx,.txt,.md,.markdown,.html,.htm,.csv,.json,.log";
  const tp = (key, n, vars) => tr(n === 1 && has(`${key}.one`) ? `${key}.one` : `${key}.other`, { n: int(n), ...vars });

  function plainRun(r) {
    const lines = r.question ? [`Question: ${r.question}`] : [];
    r.steps.forEach((x) => {
      lines.push(`${x.kind === "action" ? "Action" : x.kind === "answer" ? "Answer" : "Thought"}: ${x.content}`);
      if (x.observation) lines.push(`Observation: ${x.observation}`);
    });
    return lines.join("\n");
  }

  // { question, steps, answer } from the lines, or an Error telling the person which line to mend.
  function parseRun(text) {
    let question = "";
    const steps = [];
    let more = null; // what a line without a label goes on with
    const lines = String(text).replace(/\r\n?/g, "\n").split("\n");
    // D-386, the owner: text in which no line begins with a step's label is the agent's answer, whole, and is checked as
    // one. With a label somewhere, a first line without one is more likely a slip, and is told.
    const plain = !lines.some((raw) => kindOf(raw.trim()));
    if (plain) steps.push({ step: 1, kind: "answer", content: lines.join("\n") });
    else lines.forEach((raw, i) => {
      const line = raw.trim();
      if (!line) return;
      const kind = kindOf(line);
      if (!kind) {
        if (!more) throw new Error(tr("agent.own.unlabelled", { n: i + 1 }));
        more(line);
        return;
      }
      const words = line.match(HEAD)[2].trim();
      if (kind === "question") {
        question = words;
        more = (t) => { question += `\n${t}`; };
      } else if (kind === "observation") {
        const last = steps[steps.length - 1];
        if (!last || last.kind !== "action" || last.observation != null) throw new Error(tr("agent.own.orphan", { n: i + 1 }));
        last.observation = words;
        more = (t) => { last.observation += `\n${t}`; };
      } else {
        const step = { step: steps.length + 1, kind, content: words };
        steps.push(step);
        more = (t) => { step.content += `\n${t}`; };
      }
    });
    if (!steps.length) throw new Error(tr("agent.own.noSteps"));
    if (steps.length > LIMITS.steps) throw new Error(tr("agent.own.tooMany", { n: LIMITS.steps }));
    question = question.trim();
    if (question.length > LIMITS.question) throw new Error(tr("agent.own.longQuestion", { n: LIMITS.question }));
    steps.forEach((x) => {
      x.content = x.content.trim();
      if (x.observation != null) x.observation = x.observation.trim();
      if (!x.content) throw new Error(tr("agent.own.empty", { n: x.step }));
      if (x.content.length > LIMITS.step || (x.observation || "").length > LIMITS.step) throw new Error(tr("agent.own.tooLong", { n: x.step, max: LIMITS.step }));
      if (x.observation === "") delete x.observation;
    });
    // D-471: a run without an Answer: line is checked by its last thought, or by what its last call, a final_answer, gave;
    // that output is the answer, not a tool's evidence for it, so it is taken off its step.
    let answer = [...steps].reverse().find((x) => x.kind === "answer");
    let answerFrom = null;
    const last = steps[steps.length - 1];
    if (!answer && last.kind === "thought") [answer, answerFrom] = [last, "thought"];
    else if (!answer && last.kind === "action" && /\bfinal_answer\s*\(/.test(last.content) && last.observation) {
      [answer, answerFrom] = [{ content: last.observation }, "final"];
      delete last.observation;
    }
    if (!answer) throw new Error(tr("agent.own.noAnswer"));
    return { question: question || null, steps, answer: answer.content, plain, ...(answerFrom ? { answerFrom } : {}) };
  }

  // D-471: TG_TRACER always names a step where an error most likely began, a faithful run too, so that step is marked on
  // the path only when something went wrong: the Guardian stopped or warned, TG5 read the run as gone wrong, or the final
  // answer is not grounded.
  function originShown(stop, alerts, judged, report) {
    return stop >= 0 || (alerts || []).length > 0 || (judged?.state === "answered" && !!judged.went_wrong) || (!!report && report.verdict !== "grounded");
  }

  // Whether a text file is a run rather than a document: its first line begins with a step's label, two lines at least
  // have one, and one at most asks the question (a page of questions and answers asks many).
  function looksLikeRun(text) {
    const kinds = [];
    for (const raw of String(text).replace(/\r\n?/g, "\n").split("\n")) {
      const line = raw.trim();
      if (!line) continue;
      const kind = kindOf(line);
      if (!kinds.length && !kind) return false;
      if (kind) kinds.push(kind);
    }
    return kinds.length >= 2 && kinds.filter((k) => k === "question").length <= 1 && kinds.some((k) => k !== "question");
  }

  // The live way has no sample tasks (the owner, D-330): the person writes their own.
  // The note the agent leaves when it could not finish by itself (rag/agent.py FELL_BACK).
  const FELL_BACK = "the agent could not finish by itself";
  // The note when the answer came from the offline encyclopedia (rag/agent.py ENCYCLOPEDIA_NOTE).
  const FROM_ENCYCLOPEDIA = "the documents did not hold it, so the answer was written from the offline encyclopedia";

  let mode = "ready"; // "ready": a ready-made or pasted run; "live": our agent, run now (D-320)
  // The samples (D-386, the owner): TG-Agent dev's runs, SAMPLES at a time from a random place, plain buttons that only
  // fill the run box; the check starts with its button, so a document can be added first. The one in the box, while its
  // text is unchanged, is known by its label, shown beside the Guardian's word once checked.
  const SAMPLES = 4;
  let samples = [];
  let pool = { total: 0, from: 0 };
  let sampleFrom = null; // { id, text, category, step }: the sample last put in the box
  let sampleTaking = false;
  const inBox = () => !!sampleFrom && custom === sampleFrom.text;
  let policy = "strict";
  let run = null; // { question, steps, answer, report }
  let shown = 0;
  let playing = false;
  let timer = 0;
  let busy = false;
  let error = null;
  let card = null;
  let custom = ""; // the run written by hand (D-323); it opens empty, the sample shows only as a guide (the owner, D-386)
  let ownError = ""; // which line of it to mend, told under the box (not as a run that failed)
  let given = [""]; // the documents given with it, one box each; an empty box under the last filled one (D-386)
  let givenNames = [null]; // the file each box came from
  let givenPages = [null]; // where the pages of the PDF it was read from begin, with the text as it was read (D-396)
  let givenNote = null; // { text, bad }: what the last files added came to
  let givenReading = false;
  let evidence = ""; // the evidence given with its final answer, checked against those documents and the tools' outputs (D-387)
  let drawnShown = 0; // how many steps the last drawing showed: the ones after it are the steps just reached
  let judged = null; // TG5's word on the ready run: { state: "asking" } until it answers
  let judgeAsk = 0; // which run the reader's answer belongs to: an answer for an earlier run is dropped
  // The live run: { task, steps, stage, stageAt, startedAt, endedAt, text, result, error, cancelled, controller,
  // reading: { state, agent, judged } }
  let live = null;
  let task = ""; // the live task: empty, so it is plain that the person writes their own (D-323)
  // The person's own documents added from this tab (D-323): { name, state: busy | ok | bad, pct, error }; the types and
  // the size the library reads, from /api/library (a JSON file is left out here, as runs are no longer written in JSON).
  const uploads = [];
  let docTypes = [".pdf", ".docx", ".txt", ".md", ".markdown", ".html", ".htm", ".csv", ".log"];
  let maxDoc = 10_000_000;
  const docs = new Set(["mine", "project", "learned"]);
  // The offline encyclopedia (/api/encyclopedia): offered once setup has put it here, chosen by default then.
  let encyclopedia = null;
  let useEncyclopedia = true;
  const withEncyclopedia = () => !!encyclopedia?.installed && useEncyclopedia;
  let localReady = null; // whether the local model can run on this computer (/api/ask/generators)
  // The documents added from this tab and read (D-344): with no task written, the agent reads them and says what they
  // say, so the button runs once one is added, the box left empty.
  const added = () => uploads.filter((u) => u.state === "ok" && u.id != null);
  const canRun = () => localReady !== false && !uploads.some((u) => u.state === "busy") && (!!task.trim() || added().length > 0);
  // This computer (/api/device): on a strong one TG5 reads each run by itself; on one like the team's laptop it is asked
  // on a button with the time it takes there; without its model it answers at once that it is not here.
  let device = null;
  const judgeByItself = () => !!device && (device.strong || device.judge?.present === false);
  let clock = 0;

  // The path's marks, drawn for this site: the shield (its outline as on the rail's logo) with a tick, a bar, "!" or a
  // turning arrow (the Guardian sent the live agent back), and a small sign for each kind of step.
  const SHIELD = '<path class="gp-shield-body" d="M12 2.6l7.4 3.1v5.4c0 4.7-3.1 8.6-7.4 10.4-4.3-1.8-7.4-5.7-7.4-10.4V5.7z"/>';
  const MARK = {
    pass: '<path d="M8.6 12.1l2.4 2.4 4.4-4.8"/>', warn: '<path d="M12 7.6v5.2M12 15.9v.2"/>', stop: '<path d="M8.6 11.9h6.8"/>',
    guard: '<path d="M15.4 10.2a3.6 3.6 0 1 0 .6 2.9"/><path d="M15.8 7.6v2.8H13"/>',
  };
  const KIND = {
    action: '<path d="M14.5 4.5a4.5 4.5 0 0 0-4.2 6.1L4.5 16.4l3.1 3.1 5.8-5.8a4.5 4.5 0 0 0 6.1-4.2l-2.6 1.1-2.4-.8-.8-2.4z"/>',
    thought: '<path d="M4.5 6.5h15v9.5h-8.5l-4 3.2V16h-2.5z"/><path d="M8.5 11.2h.1M12 11.2h.1M15.5 11.2h.1"/>',
    answer: '<path d="M6.5 20.5v-16M6.5 5h11l-2.2 3.8 2.2 3.8h-11"/>',
    observation: '<path d="M2.8 12s3.4-5.8 9.2-5.8 9.2 5.8 9.2 5.8-3.4 5.8-9.2 5.8S2.8 12 2.8 12z"/><circle cx="12" cy="12" r="2.4"/>',
    guardian: '<path d="M12 3.5l6.5 2.7v4.7c0 4-2.7 7.4-6.5 9-3.8-1.6-6.5-5-6.5-9V6.2z"/>',
  };
  const icon = (paths, cls) => `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;

  const kindName = (k) => (has(`agent.kind.${k}`) ? tr(`agent.kind.${k}`) : k);

  // The server's streamed answers, one JSON event per line, read as they come; the last is "result" or "error".
  async function stream(url, payload, onEvent = () => {}, signal = undefined) {
    const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), signal });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
      const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
      if (detail && typeof detail === "object") err.info = detail;
      throw err;
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let result = null;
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
        if (event.type === "result") result = event;
        else onEvent(event);
      }
      if (done) break;
    }
    return result;
  }

  // ---- 1. A ready run ----
  async function start(body, parsed, kept, sample) {
    clearTimeout(timer);
    busy = true;
    error = null;
    run = null;
    shown = 0;
    drawnShown = 0;
    playing = false;
    judged = null;
    judgeAsk += 1;
    const ask = judgeAsk; // a Reset while the check runs drops its result
    draw();
    try {
      const result = await stream("/api/agent", { ...body, policy });
      if (ask !== judgeAsk) return;
      run = { question: parsed.question || "", steps: parsed.steps, answer: parsed.answer, answerFrom: parsed.answerFrom, plain: parsed.plain, report: result.report, light: result.light, body, given: kept, sample };
      // A run not in English has no step judged: its final answer's report comes at once (D-388).
      playing = !!agent();
      if (!playing) shown = run.steps.length;
      else if (judgeByItself()) askJudge(body, (got) => { judged = got; });
      else judged = { state: "offer" };
      tick();
    } catch (e) {
      error = e.message;
    } finally {
      busy = false;
      draw();
    }
  }

  // TG5's detection: the offline reader's word on the whole run. `put` keeps it where it belongs (the ready run or the
  // live one); an answer for an earlier run is dropped.
  async function askJudge(body, put) {
    const ask = ++judgeAsk;
    put({ state: "asking" });
    draw();
    let got;
    try {
      const res = await fetch("/api/agent/judge", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const data = await res.json();
      got = res.ok ? data : { state: "failed", detail: typeof data.detail === "string" ? data.detail : `HTTP ${res.status}` };
    } catch (e) {
      got = { state: "failed", detail: e.message };
    }
    if (ask !== judgeAsk) return;
    put(got);
    draw();
  }

  const modelName = (m) => String(m || "Qwen3.6-35B-A3B").replace(/\s*\(.*\)\s*$/, "");

  // What this computer has and how TG5 is asked on it (/api/device).
  function deviceHTML() {
    if (!device) return "";
    const graphics = (device.graphics || []).length ? ` ${tr("agent.device.graphics", { name: device.graphics.join(", ") })}` : "";
    const how = device.strong
      ? tr("agent.device.strong", { s: int(device.judge?.seconds ?? 0) })
      : tr("agent.device.weak", { s: int(device.judge?.seconds ?? 0), m: int(device.measured?.seconds ?? 0), c: int(device.measured?.cores ?? 0), r: int(device.measured?.ram_gb ?? 0) });
    return `<p class="rp-small agent-device">${esc(tr("agent.device.line", { c: int(device.cores ?? 0), r: num(device.ram_gb, 0) }))}${esc(graphics)} ${esc(how)}</p>`;
  }

  // Below its line TG5 clears nothing (D-392): more than half of the runs it put there on the locked test held a
  // hallucination. So its word is then neither green nor "right": it says that it saw no error, what that is worth, and
  // that the Guardian's stop stands.
  function notProof(L, { stop = null }) {
    const held = (L.hallucinated ?? 0) - (L.caught ?? 0);
    const under = held + (L.faithful ?? 0) - (L.false_alarms ?? 0);
    return [under ? tr("agent.judgeNotProof", { k: int(held), n: int(under) }) : "", stop == null ? "" : tr("agent.judgeStopStands", { i: int(stop) })].filter(Boolean).join(" ");
  }

  // What of the run it did not read, told whatever its word (D-403): the documents and the evidence given with the run, and
  // the texts that reached it shortened or not at all.
  function notRead(j, about) {
    return [about.elsewhere ? tr("agent.judgeOtherPassages") : j.unread ? tr("agent.judgeNoDocuments") : "", j.shortened ? tr("agent.judgeShortened", { k: int(j.shortened), n: int(j.texts) }) : ""].filter(Boolean).join(" ");
  }

  function judgeHTML(j, about = {}) {
    if (!j) return "";
    const m = modelName(j.model);
    let body;
    if (j.state === "offer") {
      body = `<button type="button" class="btn-primary" data-act="judge">${esc(tr("agent.judgeAsk"))}</button>${deviceHTML()}`; // peach, to be seen (the owner, D-386)
    } else if (j.state === "asking") {
      body = `<p class="rp-small own-way">${esc(tr("agent.judgeAsking", { model: m }))}</p>`;
    } else if (j.state === "answered") {
      const k = j.measured || {}, L = j.locked || {};
      body = `<div class="tracer-row judge-row"><span class="pill ${j.went_wrong ? "contradicted" : "neutral"}">${esc(tr(j.went_wrong ? "agent.judgeWrong" : "agent.judgeSawNone"))}</span>
          <div class="bar ${j.went_wrong ? "bad" : "none"}"><span style="width:${Math.max(2, j.probability * 100).toFixed(0)}%"></span></div><span class="mono">${pct(j.probability)}</span></div>
        <p class="rp-text">${esc(tr("agent.judgeScore", { p: pct(j.probability), l: pct(k.line ?? 0.5) }))}</p>
        ${j.went_wrong ? "" : `<p class="rp-small">${esc(notProof(L, about))}</p>`}
        ${notRead(j, about) ? `<p class="rp-warn">${esc(notRead(j, about))}</p>` : ""}
        ${j.first_wrong_step != null ? `<p class="rp-small">${esc(tr("agent.judgeStep", { i: int(j.first_wrong_step) }))}</p>` : ""}
        ${j.reason ? `<p class="rp-small"><span>${esc(tr("agent.judgeReason", { reason: "" }))}</span><span dir="ltr">${esc(j.reason)}</span></p>` : ""}
        <p class="rp-small">${esc(tr("agent.judgeNote", { model: m, s: num(j.seconds, 0) }))}</p>
        <p class="rp-small">${esc(tr("agent.judgeMeasured", { n: int(k.runs ?? 0), a: num(k.auroc, 3), t: num(k.tracer, 3), c: int(k.caught ?? 0), h: int(k.hallucinated ?? 0), f: int(k.false_alarms ?? 0), g: int(k.faithful ?? 0) }))}
          ${(k.ci95 || []).length === 2 ? esc(tr("agent.judgeInterval", { lo: num(k.ci95[0], 3), hi: num(k.ci95[1], 3) })) : ""}</p>
        ${L.auroc != null && (L.ci95 || []).length === 2 ? `<p class="rp-small">${esc(tr("agent.judgeLocked", { n: int(L.runs ?? 0), a: num(L.auroc, 3), lo: num(L.ci95[0], 3), hi: num(L.ci95[1], 3), t: num(L.tracer, 3), c: int(L.caught ?? 0), h: int(L.hallucinated ?? 0), f: int(L.false_alarms ?? 0), g: int(L.faithful ?? 0) }))}</p>` : ""}`;
    } else {
      const key = j.state === "no_model" ? "agent.judgeNoModel" : j.state === "off" ? "agent.judgeOff" : "agent.judgeFailed";
      body = `<p class="rp-small">${esc(tr(key, { detail: j.detail || "" }))}</p>`;
    }
    return `<div class="rp-card agent-judge ${esc(j.state)}" aria-live="polite"><h4>${esc(tr("agent.judgeTitle"))}</h4>${body}</div>`;
  }

  // TG_TRACER's suspicion for every step, the step it suspects first.
  // TG_TRACER's measures exactly as the Architecture map's list gives them (arch-data.js, g_trace; tests/test_html_ui.py
  // holds the two together): one set of numbers on the site.
  const TRACER_MEASURED = {
    dev: { runs: 231, auroc: 0.562 },
    team: { runs: 220, auroc: 0.76, within: 0.83 },
    locked: { runs: 462, date: "2026-10-24", auroc: 0.534, exact: 0.32, within: 0.57, random: 0.18 },
  };
  const tracerMeasured = () => {
    const { dev, team, locked } = TRACER_MEASURED;
    const date = new Intl.DateTimeFormat(loc(), { dateStyle: "medium" }).format(new Date(`${locked.date}T12:00:00`));
    return tr("agent.tracerMeasured", { n: int(dev.runs), a: num(dev.auroc, 3), tn: int(team.runs), ta: num(team.auroc, 3), tw: pct(team.within),
      ln: int(locked.runs), date, la: num(locked.auroc, 3), le: pct(locked.exact), lw: pct(locked.within), lr: pct(locked.random) });
  };
  const tracerHTML = (a) => `<div class="rp-card"><h4>${esc(tr("agent.tracerTitle"))}</h4>
    ${a.steps.map((s) => `<div class="tracer-row"><span class="mono">${esc(tr("agent.step", { i: int(s.step) }))}</span><div class="bar ${s.step === a.suspected_step ? "warn" : "none"}"><span style="width:${Math.max(2, s.suspicion * 100).toFixed(0)}%"></span></div><span class="mono">${num(s.suspicion)}</span></div>`).join("")}
    <p class="rp-small own-way">${esc(tr("agent.tracerNote"))}</p>
    <p class="rp-small">${esc(tracerMeasured())}</p></div>`;

  const agent = () => run?.report?.agent;
  const stopIndex = () => {
    const at = agent()?.guardian_stop;
    return at == null ? -1 : run.steps.findIndex((s) => s.step === at);
  };

  // Plays the steps one by one and halts after the step where the Guardian stops the run, as the previous site did.
  function tick() {
    clearTimeout(timer);
    if (!playing || !run) return;
    const stop = stopIndex();
    if (shown >= run.steps.length || (stop >= 0 && shown === stop + 1)) {
      playing = false;
      draw();
      return;
    }
    timer = setTimeout(() => {
      shown += 1;
      draw();
      tick();
    }, shown === 0 ? 300 : STEP_MS);
  }

  // A few samples from `from` (below zero: a random place), then the next few, round to the beginning at the end.
  async function loadSamples(from) {
    try {
      const res = await fetch(`/api/examples/agents?start=${from}&count=${SAMPLES}`);
      const got = await res.json();
      samples = got.items || [];
      pool = { total: got.total || 0, from: got.start || 0 };
    } catch {
      samples = [];
    }
    draw();
  }

  // A sample into the box, as lines; nothing is checked until the button is pressed (the owner, D-386). A report of the
  // run before is put away, so it is not read as this one's; the documents added stay.
  async function takeSample(id) {
    if (busy || sampleTaking) return;
    sampleTaking = true;
    draw();
    try {
      const res = await fetch(`/api/examples/${encodeURIComponent(id)}`);
      const { example: e } = await res.json();
      custom = plainRun({ question: e.question ?? "", steps: e.agent_steps || [] });
      evidence = ""; // it was given with another answer
      sampleFrom = { id, text: custom, category: e.category || null, step: e.responsible_step ?? null };
      clearTimeout(timer);
      judgeAsk += 1;
      run = null;
      shown = 0;
      drawnShown = 0;
      playing = false;
      judged = null;
      error = null;
      ownError = "";
      window.TGLog?.log("agent", "sample taken", id);
    } catch (err) {
      ownError = tr("agent.failed", { error: err.message });
    } finally {
      sampleTaking = false;
      draw();
      root.querySelector("#agent-own")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }

  function runCustom() {
    if (!custom.trim()) {
      // Nothing of the person's own to check: the documents alone are not a run, and the sample is only a guide (D-386).
      ownError = tr("agent.own.needed");
      return draw();
    }
    try {
      const parsed = parseRun(custom);
      ownError = "";
      const kept = given.map((s, i) => ({ text: s.trim(), name: givenNames[i] ? givenNames[i].split(" · ")[0] : null, pages: givenPages[i] })).filter((s) => s.text);
      const body = { question: parsed.question, steps: parsed.steps, answer: parsed.answer, ...(kept.length ? { sources: kept.map((s) => s.text), source_names: kept.map((s) => s.name), ...(window.TGClaimMap ? window.TGClaimMap.sourcePages(kept) : {}) } : {}) };
      const passages = window.TGReport ? window.TGReport.passages(evidence) : [];
      if (passages.length) body.evidence = passages;
      // An answer alone, with no document, evidence, question or tool's output, has nothing to be checked against.
      if (!kept.length && !passages.length && !parsed.question && !parsed.steps.some((x) => x.observation)) throw new Error(tr("agent.own.needsSource"));
      start(body, parsed, kept, inBox() ? sampleFrom : null);
    } catch (e) {
      ownError = e.message;
      draw();
    }
  }

  // ---- The person's own documents, added from the live way (D-323), read and embedded on this computer ----
  const base64 = (file) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(reader.error || new Error(file.name));
    reader.readAsDataURL(file);
  });

  // ---- The documents given with a run written by hand (D-386): pasted, or read from files by /api/documents ----
  function givenRoom() {
    if (given.length < MAX_GIVEN && given[given.length - 1].trim()) { given.push(""); givenNames.push(null); givenPages.push(null); }
  }

  function placeGiven(parts, labels, starts = []) {
    let placed = 0;
    for (let k = 0; k < parts.length; k++) {
      const pages = starts[k] ? { starts: starts[k], text: parts[k] } : null;
      const empty = given.findIndex((s) => !s.trim());
      if (empty >= 0) { given[empty] = parts[k]; givenNames[empty] = labels[k]; givenPages[empty] = pages; }
      else if (given.length < MAX_GIVEN) { given.push(parts[k]); givenNames.push(labels[k]); givenPages.push(pages); }
      else break;
      placed++;
    }
    return placed;
  }

  async function addGiven(files) {
    if (!files.length) return;
    givenReading = true;
    givenNote = null;
    draw();
    const done = [];
    const scans = [];
    let short = false;
    try {
      for (const file of files) {
        if (RUN_TYPES.test(file.name) && file.size <= MAX_RUN_FILE) {
          const text = await file.text().catch(() => "");
          if (looksLikeRun(text)) {
            custom = text;
            ownError = "";
            done.push(tr("agent.files.asRun", { name: file.name }));
            window.TGLog?.log("agent", "run opened", file.name);
            continue;
          }
        }
        if (file.size > MAX_GIVEN_BYTES) { givenNote = { text: tr("form.tooBig", { name: file.name, mb: num(file.size / 1e6, 1) }), bad: true }; continue; }
        let read;
        try {
          read = await stream("/api/documents/read", { name: file.name, data: await base64(file) }, (e) => {
            const button = root.querySelector('label[for="agent-given-files"]');
            if (button && e.stage === "scan") button.textContent = tr("form.scan.progress", { n: int(Math.min(e.done + 1, e.total)), m: int(e.total) });
          });
        } catch (e) {
          givenNote = { text: tr("form.fileError", { name: file.name, error: e.message }), bad: true };
          continue;
        }
        const n = read.parts.length;
        const labels = read.parts.map((_, k) => (n > 1 ? `${file.name} · ${k + 1}/${n}` : file.name));
        const placed = placeGiven(read.parts, labels, read.starts);
        const size = `${read.pages ? tp("form.pages", read.pages) : ""}${tr("form.chars", { n: int(read.chars) })}`;
        done.push(placed === n ? tp("form.addedAs", n, { name: file.name, size }) : tr("form.partial", { placed: int(placed), n: int(n), name: file.name, max: int(MAX_GIVEN) }));
        window.TGLog?.log("agent", "document given", `${file.name} (${Math.round(file.size / 1024)} KB)`);
        scans.push(window.TGReport?.scanNote(file.name, read.scans) || "");
        if (placed < n) { short = true; break; }
      }
      if (done.length) givenNote = { text: [tr("form.added", { list: done.reduce((a, b) => tr("form.list", { a, b })) }), ...scans].filter(Boolean).join(" "), bad: short };
    } finally {
      givenReading = false;
      draw();
    }
  }

  function givenHTML() {
    givenRoom();
    return `
          <fieldset class="ck-sources agent-given" id="agent-given">
            <legend class="field">${esc(tr("agent.given"))}</legend>
            <p class="rp-small">${esc(tr("agent.given.help"))}</p>
            ${given.map((s, i) => `
              <div class="ck-source">
                <span class="ck-n mono" aria-hidden="true">[${int(i + 1)}]</span>
                <div class="field">
                  ${givenNames[i] ? `<span class="rp-small mono" dir="auto">${esc(tr("form.from", { name: givenNames[i] }))}</span>` : ""}
                  <textarea data-given="${i}" dir="auto" rows="3" maxlength="20000" aria-label="${esc(tr("form.source", { i: int(i + 1) }))}" placeholder="${esc(tr("form.sourcePlaceholder"))}">${esc(s)}</textarea>
                </div>
                ${given.length > 1 && (s.trim() || i < given.length - 1) ? `<button type="button" class="ck-remove" data-given-remove="${i}" aria-label="${esc(tr("form.remove", { i: int(i + 1) }))}">×</button>` : ""}
              </div>`).join("")}
            <div class="chips ck-indent">
              <input type="file" id="agent-given-files" multiple accept="${GIVEN_FILES}" hidden>
              <label for="agent-given-files" class="chip file-btn${givenReading ? " off" : ""}">${esc(givenReading ? tr("form.reading") : tr("form.addFiles"))}</label>
              <span class="rp-small">${esc(tr("agent.files.types"))}</span>
            </div>
            ${givenNote ? `<p class="rp-small ck-indent${givenNote.bad ? " bad" : ""}" role="status">${esc(givenNote.text)}</p>` : ""}
            ${inBox() ? `<p class="rp-small ck-indent">${esc(tr("agent.sample.note"))}</p>` : ""}
          </fieldset>`;
  }

  async function addDoc(file) {
    const entry = { name: file.name, state: "busy", pct: null, error: "" };
    uploads.push(entry);
    const at = uploads.length - 1;
    const ext = `.${file.name.split(".").pop().toLowerCase()}`;
    if (!docTypes.includes(ext)) Object.assign(entry, { state: "bad", error: docTypes.join(" ") });
    else if (file.size > maxDoc) Object.assign(entry, { state: "bad", error: `> ${Math.round(maxDoc / 1e6)} MB` });
    draw();
    if (entry.state === "bad") return;
    try {
      const data = await base64(file);
      const kept = await stream("/api/library/documents", { name: file.name, data, describe: false }, (e) => {
        if (!["embedding", "scan"].includes(e.stage) || !e.total) return;
        entry.pct = Math.round((100 * e.done) / e.total);
        const mark = root.querySelector(`[data-up="${at}"] .mono`);
        if (mark) mark.textContent = e.stage === "scan" ? tr("form.scan.progress", { n: int(Math.min(e.done + 1, e.total)), m: int(e.total) }) : `${entry.pct}%`;
      });
      entry.id = kept?.document?.id ?? null; // read first when the agent runs with no task written (D-344)
      entry.scan = kept?.document?.kind === "pdf" && !!kept.document.reader; // its words came from the text reader (D-391)
      entry.state = "ok";
      docs.add("mine");
      window.TGLog?.log("agent", "document added", `${file.name} (${Math.round(file.size / 1024)} KB)`);
    } catch (e) {
      Object.assign(entry, { state: "bad", error: e.message });
    }
    draw();
  }

  // ---- 2. Our agent, live (D-320) ----
  // A live step in the check's terms (the steps /api/agent and TG5 read): its thought, its tool call with what the tool
  // returned, its answer; the Guardian's own words to the agent are left out. Numbered from 1, as on the rail.
  const forCheck = (steps) => steps.filter((s) => s.kind !== "guardian")
    .map((s) => ({ step: s.step + 1, kind: s.kind, content: s.content.slice(0, 5000), ...(s.observation ? { observation: s.observation.slice(0, 10000) } : {}) }));
  // How much of an added file the agent was given (D-395), by name; a part is a passage of the library.
  const coverageText = (c) => tr(`agent.coverage.${c.first}`, { name: `\u2068${c.document}\u2069`, k: int(c.read), n: int(c.parts) });
  const liveBody = () => ({ question: live.task, steps: forCheck(live.steps).slice(0, 30), answer: live.result?.text || null, policy });

  function seconds() {
    if (!live) return 0;
    return ((live.endedAt || performance.now()) - live.startedAt) / 1000;
  }
  // Only the clock's words change every quarter second, not the page.
  function tickClock() {
    const el = root.querySelector(".agent-clock");
    if (!el || !live) return;
    const stageFor = (performance.now() - live.stageAt) / 1000;
    el.textContent = live.endedAt
      ? tr("agent.live.total", { s: num(seconds(), 1) })
      : `${tr("agent.live.clock", { stage: has(`agent.stage.${live.stage}`) ? tr(`agent.stage.${live.stage}`) : live.stage, s: num(stageFor, 0) })} · ${tr("agent.live.total", { s: num(seconds(), 0) })}`;
  }

  async function runLive() {
    const words = task.trim();
    const read = added();
    if ((!words && !read.length) || live?.controller) return;
    clearInterval(clock);
    const controller = new AbortController();
    // This run's own record: Reset may drop it mid-run, and then nothing of it is drawn again. The files added here go with
    // the task, and the agent reads them first (D-395). With no task written, the server says the task it gave the agent
    // (a "task" event); until then the files' names stand for it.
    const mine = { task: words || read.map((u) => u.name).join(", "), steps: [], stage: read.length ? "read" : "think", stageAt: performance.now(), startedAt: performance.now(), endedAt: 0, text: "", result: null, error: null, cancelled: false, controller, reading: null };
    live = mine;
    window.TGLog?.log("agent", "live run", mine.task);
    draw();
    clock = setInterval(tickClock, 250);
    try {
      const result = await stream("/api/agent/run", { task: words, ...(read.length ? { documents: [...new Set(read.map((u) => u.id))] } : {}), collections: [...docs], policy, language: lang(), ...(withEncyclopedia() ? { encyclopedia: true } : {}) }, (e) => {
        if (live !== mine) return;
        if (e.type === "task") {
          mine.task = e.task;
          draw();
        } else if (e.type === "stage") {
          mine.stage = e.stage;
          mine.stageAt = performance.now();
          tickClock();
        } else if (e.type === "step") {
          mine.steps.push(e.step);
          draw();
        } else if (e.type === "text") {
          mine.text += e.text;
          const box = root.querySelector(".agent-writing");
          if (box) box.textContent = mine.text;
          else draw();
        }
      }, controller.signal);
      mine.result = result?.answer || null;
    } catch (e) {
      if (controller.signal.aborted) mine.cancelled = true;
      else mine.error = e.message;
    } finally {
      mine.endedAt = performance.now();
      mine.controller = null;
      if (live === mine) {
        clearInterval(clock);
        draw();
      }
    }
    // A strong computer reads the run by itself (TG_TRACER, then TG5); elsewhere it waits for the button.
    if (live === mine && judgeByItself() && mine.result?.text && forCheck(mine.steps).length) readLive();
  }

  // Reset (the owner's word, D-330): the way shown is cleared, to check again with new text. A live run still going is
  // cancelled; documents already added stay in Your documents. A ready run's box is emptied for a run of one's own.
  function reset() {
    if (mode === "live") {
      live?.controller?.abort();
      clearInterval(clock);
      live = null;
      task = "";
      uploads.length = 0;
    } else {
      clearTimeout(timer);
      judgeAsk += 1;
      run = null;
      sampleFrom = null;
      shown = 0;
      drawnShown = 0;
      playing = false;
      judged = null;
      error = null;
      custom = "";
      ownError = "";
      given = [""];
      givenNames = [null];
      givenPages = [null];
      givenNote = null;
      evidence = "";
    }
    window.TGLog?.log("agent", "reset", mode);
    draw();
    root.querySelector(mode === "live" ? "#agent-task" : "#agent-own")?.focus();
  }

  // The whole run read after it ends: TG_TRACER's suspicion for each step (through /api/agent), then TG5's word.
  async function readLive() {
    if (!live?.result?.text || !forCheck(live.steps).length || live.reading?.state === "tracing") return;
    const body = liveBody();
    live.reading = { state: "tracing", agent: null, judged: null };
    draw();
    const mine = live;
    try {
      const result = await stream("/api/agent", body);
      if (live !== mine) return;
      if (!result?.report?.agent) {
        // A run not in English, or an answer beside sources in a language no check reads with it: told, not retried.
        const light = result?.light;
        const said = result?.report?.language;
        const codes = [...new Set((light ? light.left_out.map((d) => d.language) : said?.sources || []).filter(Boolean))].map((c) => c.toUpperCase()).join(", ") || "?";
        live.reading = { state: "refused", detail: tr("agent.read.language", { a: String((light || said)?.[light ? "language" : "answer"] || "?").toUpperCase(), s: codes }), agent: null, judged: null };
        return draw();
      }
      live.reading.agent = result.report.agent;
      live.reading.state = "judging";
      await askJudge(body, (got) => { if (live === mine) live.reading.judged = got; });
      if (live === mine) live.reading.state = "done";
    } catch (e) {
      if (live === mine) live.reading = { state: "failed", detail: e.message, agent: live.reading?.agent || null, judged: null };
    }
    draw();
  }

  // ---- The Guardian's path: one row per step, the rail and its mark on the inline start, the step's card beside it ----
  // view: { steps, alertFor(step) → { level, reason } | null, shown, stop (the index it halts at, or -1), finished,
  // playing, suspected (TG_TRACER's step, once read), live }
  function pathHTML(view) {
    const { steps, alertFor, stop, finished } = view;
    const n = steps.length;
    const titleOf = (s, alert) => {
      if (s.kind === "guardian") return tr("agent.titleGuardian");
      if (alert) return tr(alert.level === "stop" ? (view.live ? "agent.titleGuardian" : "agent.titleStop") : "agent.titleWarn");
      if (s.kind === "action") return tr("agent.titleAction");
      if (s.kind === "answer") return tr("agent.titleAnswer");
      if (s.kind === "thought") return tr("agent.titleReason");
      return kindName(s.kind);
    };
    return `<ol class="gp-path">${steps.map((s, i) => {
      const alert = alertFor(s);
      const reached = i < view.shown;
      const skipped = stop >= 0 && i > stop;
      const state = !reached ? "ahead" : skipped ? "skipped" : s.kind === "guardian" ? "guard" : alert?.level === "stop" ? "stop" : alert?.level === "warning" ? "warn" : "pass";
      // The rail under this step: walked (both ends reached), being walked (the Guardian heads for the next step), cut
      // under a stop that halts the run, or not yet. A live run is not halted by a stop: the agent is sent back.
      const cut = state === "stop" && !view.live;
      const line = i === n - 1 ? "" : cut ? "line-cut" : reached && i + 1 < view.shown && !skipped ? "line-done"
        : reached && !skipped && view.playing && i === view.shown - 1 ? "line-next" : "line-ahead";
      const fresh = reached && i >= drawnShown;
      const filling = i + 1 < view.shown && i + 1 >= drawnShown && line === "line-done";
      const front = reached && i === view.shown - 1 && !finished && (view.playing || state === "stop");
      const tag = !reached ? tr("agent.notYet") : skipped ? tr("agent.wouldNot")
        : s.kind === "guardian" ? "" : alert ? tr(alert.level === "stop" ? "agent.stoppedAt" : "agent.warningAt", { i: int(view.live ? s.step + 1 : s.step) }) : "";
      const mark = state === "ahead" || state === "skipped" ? '<span class="gp-dot"></span>' : icon(SHIELD + MARK[state], `gp-shield ${state}`);
      // A live run's steps count from 0 on the server: shown from 1; the Guardian's own words carry no number.
      const number = view.live ? s.step + 1 : s.step;
      return `<li class="gp-step is-${state} ${line}${fresh ? " fresh" : ""}${filling ? " filling" : ""}${front ? " is-front" : ""}">
        <div class="gp-rail" aria-hidden="true"><span class="gp-line"></span><span class="gp-node">${mark}</span></div>
        <div class="gp-card">
          <div class="gp-head">
            ${s.kind === "guardian" ? "" : `<span class="gp-num" dir="ltr">${String(number).padStart(2, "0")}</span>`}
            <span class="gp-kind">${icon(KIND[s.kind] || KIND.thought, "gp-kind-icon")}${esc(kindName(s.kind))}</span>
            ${finished && view.suspected === number && s.kind !== "guardian" ? `<span class="pill contested">${esc(tr("agent.origin"))}</span>` : ""}
            ${tag ? `<span class="gp-tag">${esc(tag)}</span>` : ""}
          </div>
          ${reached ? `
            <h5 class="gp-title">${esc(titleOf(s, skipped ? null : alert))}</h5>
            <p class="gp-text" dir="auto">${esc(short(s.content))}</p>
            ${s.observation ? `<div class="gp-tool">${icon(KIND.observation, "gp-tool-icon")}<span dir="auto">${esc(short(s.observation))}</span></div>` : ""}
            ${s.coverage ? `<p class="rp-small gp-read" dir="auto">${esc(coverageText(s.coverage))}</p>` : ""}
            ${alert && !skipped && s.kind !== "guardian" ? `<p class="gp-alert ${alert.level}">${esc(alert.level === "stop" ? tr("agent.alertStop", { reason: alert.reason }) : tr("agent.alertWarning", { reason: alert.reason }))}</p>` : ""}` : ""}
        </div>
      </li>`;
    }).join("")}</ol>`;
  }

  // ---- The page ----
  const seg = (now, items) => `<div class="agent-modes" role="group">${items.map(([v, key]) => `<div class="agent-mode"><button type="button" class="chip" data-mode="${v}" aria-pressed="${now === v}" aria-describedby="agent-mode-${v}">${esc(tr(key))}</button><span class="rp-small" id="agent-mode-${v}">${esc(tr(`${key}Note`))}</span></div>`).join("")}</div>`;
  const policyChips = () => `<div class="chips" role="radiogroup" aria-label="${esc(tr("agent.policyLabel"))}"><span class="rp-small">${esc(tr("agent.policy"))}</span>
    ${["strict", "lenient"].map((p) => `<button type="button" class="chip" role="radio" data-policy="${p}" aria-checked="${policy === p}" aria-pressed="${policy === p}">${esc(tr(`agent.${p}`))}</button>`).join("")}</div>`;

  // The samples' row: a few of TG-Agent dev's runs by their question, which of them these are, and the next few.
  function samplesHTML() {
    if (!pool.total) return "";
    const last = pool.from + samples.length;
    return `
        <div class="agent-samples">
          <p class="rp-small">${esc(tr("agent.samples.lead", { n: int(pool.total), run: tr("agent.run") }))}
            <span class="mono">${esc(tr("agent.samples.count", { a: int(pool.from + 1), b: int(last > pool.total ? last - pool.total : last), n: int(pool.total) }))}</span></p>
          <div class="chips">${samples.map((x) => `<button type="button" class="chip agent-sample" data-sample="${esc(x.id)}" aria-pressed="${inBox() && sampleFrom.id === x.id}" title="${esc(x.title)}" ${busy || sampleTaking ? "disabled" : ""}><span dir="auto">${esc(short(x.title, 64))}</span></button>`).join("")}
            <button type="button" class="btn-ghost" data-act="more-samples" ${busy || sampleTaking ? "disabled" : ""}>${esc(tr("agent.samples.more"))}</button></div>
        </div>`;
  }

  // What TG-Agent dev says of a sample: the kind of error planted and its step, or that none was.
  function sampleKind(x) {
    const kind = { "synthetic: fabricated fact": "fabricated", "synthetic: ignored tool error": "tool", "synthetic: answer addition": "addition" }[x.category];
    return kind ? tr(`agent.sample.kind.${kind}`, { i: int(x.step ?? 0) }) : tr("agent.sample.kind.clean");
  }

  // The final answer's card names what it was checked against: the documents given, the tools' outputs, or both; the
  // evidence given with the answer only where there was neither (D-387).
  const finalTitle = (r) => (r.report || r.light)?.given?.as_source ? "agent.finalTitle.evidence" : r.light && !r.light.left_out?.length ? "agent.finalTitle.plain" : !r.given?.length ? (r.steps.some((x) => x.observation) ? "agent.finalTitle" : "agent.finalTitle.alone") : r.steps.some((x) => x.observation) ? "agent.finalTitle.both" : "agent.finalTitle.given";
  const liveTitle = (r, took, fellBack, fromEncyclopedia) => !r.report ? "agent.finalTitle.plain" : fromEncyclopedia ? "agent.finalTitle.encyclopedia" : fellBack || !took ? "agent.finalTitle.given" : "agent.finalTitle";

  // What became of each document given with the run (D-388): under the final answer, and under the path of a run the
  // Guardian stopped, where the final answer is not shown (D-392).
  const givenReadHTML = () => (window.TGReport && run.given?.length ? window.TGReport.filesHTML(run.report, run.given.map((g, i) => ({ name: g.name || short(g.text, 60), at: i + 1 }))) : "");

  function readyHTML() {
    const a = agent();
    const stop = stopIndex();
    const halted = stop >= 0 && run && shown > stop;
    const finished = run && shown >= run.steps.length;
    const tg = card?.guardian;
    return `
      <div class="rp-card">
        <h4>${esc(tr("agent.runTitle"))}</h4>
        <p class="rp-small">${esc(tr("agent.own.help"))}</p>
        ${samplesHTML()}
        <textarea class="agent-task agent-own" id="agent-own" rows="9" dir="auto" spellcheck="false" aria-label="${esc(tr("agent.own.label"))}" placeholder="${esc(plainRun(SAMPLE))}">${esc(custom)}</textarea>
        ${givenHTML()}
        ${window.TGReport ? window.TGReport.evidenceField("agent-evidence", evidence) : ""}
        ${policyChips()}
        <div class="chips">
          <button type="button" class="btn-primary" id="agent-run" ${busy ? "disabled" : ""}>${esc(tr("agent.run"))}</button>
        </div>
        ${ownError ? `<p class="rp-warn" role="alert">${esc(ownError)}</p>` : ""}
      </div>
      ${busy ? `<div class="rp-card"><h4>${esc(tr("agent.preparing"))}</h4><p class="rp-small">${esc(tr("agent.preparingText"))}</p></div>` : ""}
      ${error ? `<p class="rp-warn">${esc(tr("agent.failed", { error }))}</p>` : ""}
      ${run ? `
        ${run.question ? `<p class="rp-text own-way"><span class="rp-small">${esc(tr("agent.task"))}</span> <span dir="auto">${esc(run.question)}</span></p>` : ""}
        ${run.answerFrom ? `<p class="rp-small own-way">${esc(tr(run.answerFrom === "final" ? "agent.own.fromFinal" : "agent.own.fromThought"))}</p>` : ""}
        ${run.plain ? `<p class="rp-text agent-plain">${esc(tr("agent.own.asAnswer"))} ${esc(tr("agent.own.toAnswer", { tab: tr("nav.analyze") }))}</p>` : ""}
        ${run.sample ? `<p class="rp-text agent-label"><span class="rp-small">${esc(tr("agent.sample.label"))}</span> ${esc(sampleKind(run.sample))}</p>` : ""}
        ${run.given?.length ? `<p class="rp-text own-way"><span class="rp-small">${esc(tr("agent.givenShown"))}</span> <span dir="auto">${esc(run.given.map((g, i) => `[${int(i + 1)}] ${g.name || short(g.text, 60)}`).join(" · "))}</span></p>` : ""}
        ${!a ? (run.plain ? "" : `<p class="rp-text">${esc(tr("agent.notTraced"))}</p>`) : `<div class="agent-head rp-card ${halted ? "halted" : ""}" aria-live="polite">
          <span class="agent-state">${esc(halted ? tr("agent.stopped") : finished ? tr("agent.finished") : tr("agent.watching"))}</span>
          <span class="rp-small">${esc(halted ? tr(stop === run.steps.length - 1 ? "agent.stoppedLast" : "agent.stoppedText", { i: int(agent().guardian_stop ?? 0) }) : finished ? (agent().guardian_stop == null ? tr("agent.letFinish") : tr("agent.pastStop")) : tr("agent.progress", { i: int(Math.max(1, shown)), n: int(run.steps.length) }))}</span>
          <div class="chips">
            <button type="button" class="btn-primary" data-act="play" ${finished || (halted && !playing) ? "disabled" : ""}>${esc(playing ? tr("common.pause") : shown === 0 ? tr("agent.play") : tr("agent.resume"))}</button>
            <button type="button" class="btn-ghost" data-act="next" ${finished ? "disabled" : ""}>${esc(tr("agent.next"))}</button>
            <button type="button" class="btn-ghost" data-act="replay">${esc(tr("agent.replay"))}</button>
            ${halted && !finished ? `<button type="button" class="btn-ghost" data-act="rest">${esc(tr("agent.wouldHave"))}</button>` : ""}
          </div>
        </div>
        <div class="rp-card gp-trail"><h4>${esc(tr("agent.trajectory"))}</h4>${pathHTML({
          steps: run.steps, alertFor: (s) => a?.alerts?.find((x) => x.step === s.step) || null, shown, stop, finished, playing, suspected: run.plain || !originShown(stop, a?.alerts, judged, run.report) ? null : a.suspected_step, live: false,
        })}</div>
        ${halted && !finished && givenReadHTML() ? `<div class="rp-card">${givenReadHTML()}</div>` : ""}
        ${finished || halted ? judgeHTML(judged, { stop: stop >= 0 ? a.guardian_stop : null }) : ""}`}
        ${finished ? `
          <div class="rp-main">
              ${tg && a ? `<div class="rp-card"><h4>${esc(tr("agent.measuredTitle"))}</h4><p class="rp-small">${esc(tr("agent.measured", { a: pct(tg.strict?.stop_tpr), b: pct(tg.strict?.stop_fpr), c: pct(tg.strict?.stop_on_responsible_step), d: pct(tg.lenient?.stop_tpr), e: pct(tg.lenient?.stop_fpr) }))}</p></div>` : ""}
              ${run.plain || !a ? "" : tracerHTML(a) /* one step alone has no place where an error began */}
              <div class="rp-card"><h4>${esc(tr(finalTitle(run)))}</h4><div id="agent-final"></div>${givenReadHTML()}</div>
          </div>` : ""}
      ` : ""}`;
  }

  // Under the lenient policy, what no document and no encyclopedia article holds: the model's own answer and TG3's
  // word on whether its answers agree (rag/unsourced.py). Never checked against a source, so never "checked".
  function memoryHTML(m) {
    if (!m.text) return `<div class="rp-card agent-memory"><h4>${esc(tr("agent.memory.title"))}</h4><p class="rp-small">${esc(tr("agent.memory.unknown"))}</p></div>`;
    const samples = m.samples || [];
    const word = m.agree == null ? tr("agent.memory.noScore") : tr(m.agree ? "agent.memory.agree" : "agent.memory.disagree", { n: int(samples.length + 1), r: num(m.risk) });
    const scored = (m.sentences || []).filter((s) => s.risk != null);
    return `<div class="rp-card agent-memory">
        <h4>${esc(tr("agent.memory.title"))} <span class="pill ${m.agree === false ? "contradicted" : "contested"}">${esc(tr("agent.memory.pill"))}</span></h4>
        <p class="rp-text" dir="auto">${esc(m.text)}</p>
        <p class="rp-small">${esc(word)}</p>
        <p class="rp-small">${esc(tr("agent.memory.note"))}</p>
        ${samples.length ? `<details><summary>${esc(tr("agent.memory.samples"))}</summary>
          ${samples.map((s) => `<p class="rp-small" dir="auto">${esc(s)}</p>`).join("")}
          ${scored.map((s) => `<p class="rp-small"><span class="mono">${num(s.risk)}</span> <span dir="auto">${esc(s.text)}</span></p>`).join("")}</details>` : ""}
      </div>`;
  }

  function liveHTML() {
    const running = !!live?.controller;
    const r = live?.result;
    const fellBack = (r?.notes || []).some((n) => n.startsWith(FELL_BACK));
    const fromEncyclopedia = (r?.notes || []).some((n) => n.startsWith(FROM_ENCYCLOPEDIA));
    const took = live ? forCheck(live.steps).length : 0; // the agent's own steps, the ones TG_TRACER and TG5 can read
    // Times the Guardian sent the agent back: a thought it stopped, and each answer it refused (a step of its own); the
    // server's corrections count the answers alone.
    const sentBack = (live?.steps || []).filter((x) => x.kind === "guardian" || (x.kind === "thought" && x.alert === "stop")).length;
    const reading = live?.reading;
    const steps = live?.steps || [];
    return `
      <div class="rp-card agent-live-start">
        <p class="rp-small">${esc(tr("agent.live.intro"))}</p>
        <label class="agent-task-label" for="agent-task">${esc(tr("agent.live.task"))}</label>
        <textarea id="agent-task" class="agent-task" rows="2" dir="auto" maxlength="1000" placeholder="${esc(tr("agent.live.placeholder"))}" ${running ? "disabled" : ""}>${esc(task)}</textarea>
        <div class="chips"><span class="rp-small">${esc(tr("agent.live.docs"))}</span>${["mine", "project", "learned"].map((d) => `<button type="button" class="chip" data-doc="${d}" aria-pressed="${docs.has(d)}" ${running ? "disabled" : ""}>${esc(tr(`agent.docs.${d}`))}</button>`).join("")}<button type="button" class="chip" data-encyclopedia aria-pressed="${withEncyclopedia()}" ${running || !encyclopedia?.installed ? "disabled" : ""}>${esc(tr("agent.docs.encyclopedia"))}</button></div>
        ${encyclopedia && !encyclopedia.installed ? `<p class="rp-small">${esc(tr("agent.live.noEncyclopedia"))}</p>` : ""}
        <div class="chips agent-add">
          <button type="button" class="btn-ghost" data-act="add-doc" ${running ? "disabled" : ""}>${esc(tr("agent.live.add"))}</button>
          <input type="file" id="agent-doc-file" multiple accept="${esc(docTypes.join(","))}" hidden>
          <span class="rp-small">${esc(tr("agent.live.addNote", { types: docTypes.join(" "), mb: Math.round(maxDoc / 1e6) }))}</span>
        </div>
        ${uploads.length ? `<ul class="agent-files">${uploads.map((u, i) => `<li class="${u.state}" data-up="${i}"><span dir="auto">${esc(u.name)}</span>
          <span class="mono">${u.state === "busy" ? (u.pct == null ? "…" : `${u.pct}%`) : u.state === "ok" ? "✓" : "!"}</span>
          ${u.state === "ok" ? `<span class="rp-small">${esc(tr("agent.live.added"))}${u.scan ? ` ${esc(tr("form.scan.sources", { list: u.name }))}` : ""}</span>` : u.state === "bad" ? `<span class="rp-small bad">${esc(tr("agent.live.addFailed", { error: u.error }))}</span>` : ""}</li>`).join("")}</ul>` : ""}
        ${policyChips()}
        ${localReady === false ? `<p class="rp-warn">${esc(tr("agent.live.noModel"))}</p>` : ""}
        <div class="chips">
          <button type="button" class="btn-primary" data-act="live" ${running || !canRun() ? "disabled" : ""}>${esc(tr("agent.live.run"))}</button>
          ${running ? `<button type="button" class="btn-ghost" data-act="cancel">${esc(tr("agent.live.cancel"))}</button>` : ""}
        </div>
      </div>
      ${live ? `
        <p class="rp-text own-way"><span class="rp-small">${esc(tr("agent.task"))}</span> <span dir="auto">${esc(live.task)}</span></p>
        <div class="agent-head rp-card${running ? " ck-wait-head" : ""}" aria-live="polite">
          ${running ? window.TGDiagram.hourglass() : "" /* the local model takes its time: the page must not look stuck (D-437) */}
          <span class="agent-state">${esc(running ? tr("agent.watching") : live.cancelled ? tr("agent.end.cancelled") : live.error ? tr("agent.failed", { error: live.error }) : tr("agent.finished"))}</span>
          <span class="rp-small agent-clock ck-wait-words"></span>
        </div>
        ${steps.length ? `<div class="rp-card gp-trail"><h4>${esc(tr("agent.trajectory"))}</h4>${pathHTML({
          steps, alertFor: (s) => (s.alert ? { level: s.alert, reason: s.reason || "" } : null), shown: steps.length, stop: -1, finished: !running,
          playing: running, suspected: reading?.agent?.suspected_step, live: true,
        })}</div>` : ""}
        ${live.text && !r ? `<div class="rp-card"><h4>${esc(tr("agent.live.writing"))}</h4><p class="rp-text agent-writing" dir="auto">${esc(live.text)}</p></div>` : ""}
        ${r ? `
          <div class="rp-card agent-end">
            <h4>${esc(tr("agent.end.title"))}</h4>
            <p><span class="pill ${r.status === "stopped" ? "contradicted" : r.status === "not_in_documents" ? "insufficient_evidence" : "supported"}">${esc(has(`ask.status.${r.status}`) ? tr(`ask.status.${r.status}`) : r.status)}</span>
              <span class="rp-small">${esc(tr("agent.live.summary", { n: int(steps.filter((s) => s.kind !== "guardian").length), c: int(sentBack), s: num(r.seconds, 1) }))}</span></p>
            ${(r.coverage || []).map((c) => `<p class="rp-small agent-coverage" dir="auto">${esc(coverageText(c))}</p>`).join("")}
            ${!fellBack && (r.coverage || []).some((c) => c.read < c.parts) ? `<p class="rp-small">${esc(tr("agent.coverage.note"))}</p>` : ""}
            ${fellBack ? `<p class="rp-small">${esc(tr(took ? "agent.end.fellBack" : "agent.end.fellBackNone"))}</p>` : ""}
            ${fromEncyclopedia ? `<p class="rp-small">${esc(tr("agent.end.fromEncyclopedia"))}</p>` : ""}
            ${r.status === "stopped" ? `<p class="rp-small">${esc(tr("agent.end.stopped"))}</p>${(r.notes || []).map((n) => `<p class="rp-small" dir="ltr">${esc(n)}</p>`).join("")}` : ""}
          </div>
          ${r.text ? `<div class="rp-card"><h4>${esc(tr(liveTitle(r, took, fellBack, fromEncyclopedia)))}</h4><div id="agent-final"></div>
            ${(r.citations || []).length ? `<h5 class="agent-cites-h">${esc(tr("agent.citations"))}</h5><ol class="agent-cites">${r.citations.map((c) => `<li><span class="mono">[${int(c.n)}]</span> <b dir="auto">${esc(c.document)}${c.page ? ` · ${esc(window.TGClaimMap.pagesName([c.page]))}` : ""}</b> <span dir="auto">${esc(short(c.text || "", 220))}</span></li>`).join("")}</ol>` : ""}</div>` : ""}
          ${r.unsourced ? memoryHTML(r.unsourced) : ""}
          ${["judging", "done"].includes(reading?.state) ? "" : `<div class="rp-card agent-read">
            ${!r.text ? `<p class="rp-small">${esc(tr("agent.read.noAnswer"))}</p>`
              : !took ? `<p class="rp-small">${esc(tr("agent.read.noSteps"))}</p>`
              : !reading || reading.state === "failed" ? `<button type="button" class="btn-ghost" data-act="read">${esc(tr("agent.read.button"))}</button><p class="rp-small">${esc(tr("agent.read.note"))}</p>${deviceHTML()}${reading?.state === "failed" ? `<p class="rp-warn">${esc(tr("agent.failed", { error: reading.detail || "" }))}</p>` : ""}`
              : reading.state === "refused" ? `<p class="rp-small">${esc(reading.detail)}</p>`
              : reading.state === "tracing" ? `<p class="rp-small">${esc(tr("agent.read.tracing"))}</p>` : ""}
          </div>`}
          ${reading?.agent ? tracerHTML(reading.agent) : ""}
          ${reading?.judged ? judgeHTML(reading.judged, { elsewhere: fellBack || fromEncyclopedia }) : ""}
        ` : ""}
      ` : ""}`;
  }

  function draw() {
    root.innerHTML = `
      <div class="rp-card agent-ways">${seg(mode, [["ready", "agent.mode.ready"], ["live", "agent.mode.live"]])}
        <button type="button" class="btn-primary agent-reset" data-act="reset" title="${esc(tr("agent.resetTitle"))}">${esc(tr("agent.reset"))}</button></div>
      ${mode === "live" ? liveHTML() : readyHTML()}`;

    root.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => { mode = b.dataset.mode; drawnShown = 0; draw(); }));
    root.querySelectorAll("[data-sample]").forEach((b) => b.addEventListener("click", () => takeSample(b.dataset.sample)));
    root.querySelectorAll("[data-policy]").forEach((b) => b.addEventListener("click", () => { policy = b.dataset.policy; draw(); }));
    root.querySelector("#agent-own")?.addEventListener("input", (e) => { custom = e.target.value; });
    root.querySelector("#agent-evidence")?.addEventListener("input", (e) => { evidence = e.target.value; });
    root.querySelector("#agent-doc-file")?.addEventListener("change", (e) => { [...e.target.files].forEach(addDoc); e.target.value = ""; });
    root.querySelector("#agent-run")?.addEventListener("click", runCustom);
    root.querySelectorAll("[data-given]").forEach((box) => box.addEventListener("input", (e) => {
      const i = Number(box.dataset.given);
      given[i] = e.target.value;
      if (i === given.length - 1 && e.target.value.trim() && given.length < MAX_GIVEN) {
        draw(); // an empty box under it, the caret kept where it was
        const again = root.querySelector(`[data-given="${i}"]`);
        again?.focus();
        again?.setSelectionRange(again.value.length, again.value.length);
      }
    }));
    root.querySelectorAll("[data-given-remove]").forEach((b) => b.addEventListener("click", () => {
      const i = Number(b.dataset.givenRemove);
      given.splice(i, 1);
      givenNames.splice(i, 1);
      givenPages.splice(i, 1);
      givenNote = null; // it may tell of the file just taken out
      if (!given.length) { given = [""]; givenNames = [null]; givenPages = [null]; }
      draw();
    }));
    root.querySelector("#agent-given-files")?.addEventListener("change", (e) => { addGiven([...(e.target.files || [])]); e.target.value = ""; });
    const givenBox = root.querySelector("#agent-given");
    givenBox?.addEventListener("dragover", (e) => { if (e.dataTransfer?.types.includes("Files")) { e.preventDefault(); givenBox.classList.add("drop"); } });
    givenBox?.addEventListener("dragleave", (e) => { if (!givenBox.contains(e.relatedTarget)) givenBox.classList.remove("drop"); });
    givenBox?.addEventListener("drop", (e) => { e.preventDefault(); givenBox.classList.remove("drop"); addGiven([...e.dataTransfer.files]); });
    const taskBox = root.querySelector("#agent-task");
    taskBox?.addEventListener("input", (e) => {
      task = e.target.value;
      const go = root.querySelector('[data-act="live"]');
      if (go) go.disabled = !!live?.controller || !canRun();
    });
    root.querySelector("[data-encyclopedia]")?.addEventListener("click", () => { useEncyclopedia = !useEncyclopedia; draw(); });
    root.querySelectorAll("[data-doc]").forEach((b) => b.addEventListener("click", () => {
      const d = b.dataset.doc;
      if (docs.has(d) && docs.size > 1) docs.delete(d); else docs.add(d); // one kind of document stays chosen
      draw();
    }));
    root.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => {
      const act = b.dataset.act;
      if (act === "reset") return reset();
      if (act === "more-samples") return loadSamples(pool.total ? (pool.from + samples.length) % pool.total : -1);
      if (act === "live") return runLive();
      if (act === "cancel") return live?.controller?.abort();
      if (act === "add-doc") return root.querySelector("#agent-doc-file")?.click();
      if (act === "read") return readLive();
      if (act === "judge" && run?.body) return askJudge(run.body, (got) => { judged = got; });
      if (act === "play") { playing = !playing; tick(); }
      if (act === "next") { playing = false; shown = Math.min(run.steps.length, shown + 1); }
      if (act === "replay") { shown = 0; playing = true; tick(); }
      if (act === "rest") { playing = false; shown = run.steps.length; }
      draw();
    }));
    const final = root.querySelector("#agent-final");
    if (final && window.TGReport) {
      if (mode === "live" && live?.result) window.TGReport.render(final, { text: live.result.text, report: live.result.report }, { compact: true, withMap: true, agent: true });
      else if (run) window.TGReport.render(final, { text: run.answer, report: run.report, light: run.light, names: (run.given || []).map((g) => g.name) }, { compact: true, withMap: true, agent: true });
    }
    drawnShown = mode === "live" ? (live?.steps.length || 0) : shown;
    tickClock();
  }

  loadSamples(-1);
  (window.TG?.once || ((u) => fetch(u).then((r) => r.json())))("/api/model-card").then((c) => { card = c; draw(); }).catch(() => {}); // one request for the agent, the check and the Fool (D-450)
  fetch("/api/ask/generators").then((r) => r.json()).then((g) => { localReady = !!g.local; draw(); }).catch(() => { localReady = false; draw(); });
  fetch("/api/device").then((r) => r.json()).then((d) => { device = d; draw(); }).catch(() => {});
  // The document types and the size the library reads (web/documents.py), for the live way's Add your own document.
  fetch("/api/encyclopedia").then((r) => r.json()).then((e) => { encyclopedia = e; if (mode === "live") draw(); }).catch(() => { encyclopedia = { installed: false }; });
  fetch("/api/library").then((r) => r.json()).then((l) => {
    if (Array.isArray(l.types) && l.types.length) docTypes = l.types.filter((t) => t !== ".json");
    if (l.max_bytes) maxDoc = l.max_bytes;
    if (mode === "live") draw();
  }).catch(() => {});
  if (window.TG) window.TG.onLang(draw);
  draw();
})();
