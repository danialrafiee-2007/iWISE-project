// The conversation on the home page, as in a chat. The person writes a question, or speaks it (the recording is
// turned into text by the local speech reader, /api/media/read, and put in the box to read over), or adds documents,
// recordings and images (each read and added to their documents, /api/library/documents). The question then goes to
// /api/ask: the local model answers from those files and the project's documents, and the Guardian checks the answer
// before it is shown, with its verdict, risk, claims and sources (the Guardian's report).
// When the documents hold no answer, the question goes online to a free model (no Claude, nothing paid; /api/ask/free,
// rag/free.py): the Guardian reads the pages the model named, finds its own sources on Wikipedia, and the project's own
// models check every claim; each source is labelled (supports, contradicts, unrelated, could not be opened).
// "Truth Guardian check" then shows the last answer's full report under the chat, on this page.
// The conversation is kept on this computer (D-252, rag/memory.py): the online model is given it, so what the person said
// before ("my name is Majid") answers what they ask now. When the online model has no answer, or does not answer, the
// Guardian looks again on this computer and the local model answers from what is there; when nothing holds an answer,
// that is said, and the full report shows every place the Guardian looked.

(() => {
  const form = document.getElementById("composer");
  if (!form) return;
  const log = document.getElementById("chat-log");
  const input = document.getElementById("chat-input");
  const fileInput = document.getElementById("chat-file");
  const fileList = document.getElementById("composer-files");
  const mic = document.getElementById("chat-mic");
  const note = document.getElementById("composer-note");
  const send = document.getElementById("chat-send");
  const tr = (key, vars) => (window.TG ? window.TG.t(key, vars) : key);
  const lang = () => (window.TG ? window.TG.lang : "en");
  // The Guardian answers and reports in the question's language, whatever the page's (D-249): a question in Chinese on
  // the English page gets its answer's notes and its full report in Chinese. A question too short to tell (a name) takes
  // the answer's language once it comes; one in a language the site does not have keeps the page's.
  const askedIn = (question) => window.TG?.language?.(question) || null;
  const inLang = (code, draw) => (code && window.TG?.within ? window.TG.within(code, draw) : draw());
  const setLangOf = (el, code) => {
    if (!el || !code) return;
    el.lang = code;
    el.dir = window.TG?.dir ? window.TG.dir(code) : "auto";
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const history = [];
  const uploads = new Set(); // files still being read
  const added = []; // the library ids of the files added since the last question, sent online with the next (D-341)
  // D-472: files chosen together are read one after another; the server reads one image, recording or scan at a time
  // and refuses another sent meanwhile (app.py media_job), so sent all at once every one but the first was refused.
  let fileTurn = Promise.resolve();
  const MAX_DOC = 10_000_000;
  const MAX_MEDIA = 25_000_000;
  const MEDIA = /\.(png|jpe?g|webp|bmp|tiff?|gif|wav|mp3|m4a|ogg|opus|flac|aac|wma|weba|webm)$/i;

  // ---- The server's streamed answers: one JSON event per line, the last of type "result" or "error". ----
  async function stream(url, payload, onEvent) {
    const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
      const failed = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
      failed.status = res.status; // 404 or 405 from /api/ask/both: a server started before it, asked the earlier way (D-341)
      throw failed;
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

  const base64 = (blob) => new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",", 2)[1] || "");
    r.onerror = () => reject(r.error);
    r.readAsDataURL(blob);
  });

  function say(text) { note.textContent = text || ""; }

  // ---- Files: each is read and added to the person's documents, shown as a chip while it is read ----
  async function addFile(file) {
    const limit = MEDIA.test(file.name) ? MAX_MEDIA : MAX_DOC;
    const chip = document.createElement("li");
    chip.className = "file-chip";
    chip.innerHTML = `<span class="file-name"></span><span class="file-state"></span>`;
    chip.querySelector(".file-name").textContent = file.name;
    fileList.hidden = false;
    fileList.appendChild(chip);
    const state = chip.querySelector(".file-state");
    if (file.size > limit) {
      chip.classList.add("bad");
      state.textContent = tr("html.chat.failed", { name: "", error: `> ${Math.round(limit / 1e6)} MB` }).replace(/^\s*:?\s*/, "");
      return;
    }
    const before = fileTurn;
    state.textContent = "…";
    chip.classList.add("busy");
    const job = (async () => {
      await before;
      try {
        const data = await base64(file);
        const kept = await stream("/api/library/documents", { name: file.name, data, describe: true }, (event) => {
          if (event.stage === "embedding" && event.total) state.textContent = `${Math.round((100 * event.done) / event.total)}%`;
          if (event.stage === "scan") state.textContent = `${event.done}/${event.total}`; // the pages of a scan read (D-391)
        });
        if (kept?.document?.id != null) added.push(kept.document.id);
        chip.classList.remove("busy");
        chip.classList.add("ok");
        state.textContent = "✓";
        window.TGLog?.log("chat", "file added", `${file.name} (${file.type || "file"}, ${Math.round(file.size / 1024)} KB)`);
        const scan = kept?.document?.kind === "pdf" && kept.document.reader; // its words came from the text reader (D-391)
        addNote(tr("html.chat.added", { name: file.name }) + (scan ? ` ${tr("form.scan.sources", { list: file.name })}` : ""));
      } catch (e) {
        chip.classList.remove("busy");
        chip.classList.add("bad");
        state.textContent = "!";
        addNote(tr("html.chat.failed", { name: file.name, error: e.message }), "bad");
      }
    })();
    fileTurn = job;
    uploads.add(job);
    job.finally(() => uploads.delete(job));
  }

  fileInput.addEventListener("change", () => {
    [...fileInput.files].forEach(addFile);
    fileInput.value = "";
  });

  // ---- Speaking: the microphone records, the local speech reader writes it out into the box ----
  let recorder = null;
  let chunks = [];
  mic.addEventListener("click", async () => {
    if (recorder && recorder.state === "recording") {
      recorder.stop();
      return;
    }
    try {
      const streamIn = await navigator.mediaDevices.getUserMedia({ audio: true });
      recorder = new MediaRecorder(streamIn);
      chunks = [];
      recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      recorder.onstop = async () => {
        streamIn.getTracks().forEach((t) => t.stop());
        mic.classList.remove("recording");
        mic.setAttribute("aria-pressed", "false");
        say(tr("html.chat.transcribing"));
        try {
          const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
          const res = await fetch("/api/media/read", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: "recording.webm", data: await base64(blob), kind: "audio" }),
          });
          const body = await res.json();
          if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
          const words = (body.reading?.segments || []).map((s) => s.text).join(" ").trim();
          input.value = [input.value.trim(), words].filter(Boolean).join(" ");
          grow();
          input.focus();
          say("");
        } catch (e) {
          say(tr("html.chat.error", { error: e.message }));
        }
      };
      recorder.start();
      mic.classList.add("recording");
      mic.setAttribute("aria-pressed", "true");
      say(tr("html.chat.listening"));
    } catch {
      say(tr("html.chat.micBlocked"));
    }
  });

  // ---- The conversation ----
  // The newest message comes into view inside the chat, which scrolls by itself; the page around it does not move (D-201).
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const toBottom = () => requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });
  function bubble(role) {
    const li = document.createElement("li");
    li.className = `msg ${role}`;
    li.innerHTML = `<span class="msg-who">${esc(tr(role === "user" ? "html.chat.you" : "html.chat.guardian"))}</span><div class="msg-body"></div>`;
    log.appendChild(li);
    toBottom();
    return li.querySelector(".msg-body");
  }
  function addNote(text, kind = "") {
    const li = document.createElement("li");
    li.className = `msg note ${kind}`;
    li.textContent = text;
    log.appendChild(li);
  }

  const STATUS = { checked: "html.chat.checked", healed: "html.chat.healed", light: "html.chat.light", opinion: "html.chat.opinion", unchecked: "html.chat.unchecked", stopped: "html.chat.stopped" };

  const STANCE = (c) => (c.stance ? `<span class="stance ${c.stance}">${esc(tr(`html.free.st.${c.stance}`))}</span>` : "");
  const FOUND_BY = (c) => (c.found_by ? `<span class="rp-small">${esc(tr(`html.free.by.${c.found_by}`))}</span>` : "");
  const isFree = (a) => String(a.generator || "").startsWith("free-online");
  const freeModel = (a) => String(a.generator || "").split(":").slice(1).join(":");
  // Who answered, in the report's language (D-256): the project's local model and what it learned by name, a free model
  // by its own name.
  const BY = { local: "html.full.by.local", learned: "html.full.by.learned" };
  const byName = (g) => (BY[g] ? tr(BY[g]) : g);
  // The light check's heading says why it is light: a Persian answer with no Persian source, an answer in a language the
  // full check reads over sources in one it does not read beside it (D-256), or a language no check reads.
  const lightTitle = (a) => window.TGReport.lightTitle(a.text);

  // The sources: for an online answer each carries what the check found it says (supports, contradicts, unrelated,
  // could not be opened) and who brought it (the model or the Guardian); the documents' passages as before.
  function sourcesHTML(a, open = false) {
    if (!a.citations.length) return "";
    return `<details class="sources"${open ? " open" : ""}><summary>${esc(isFree(a) ? tr("html.free.sourcesTitle") : tr("html.chat.sources"))} (${a.citations.length})</summary><ol>${a.citations.map((c) => `
      <li><strong dir="auto">[${c.n}] ${esc(c.document)}${c.page ? ` · ${esc(window.TGClaimMap.pagesName([c.page]))}` : ""}</strong>
        ${c.stance || c.found_by ? `<span class="source-tags">${STANCE(c)}${FOUND_BY(c)}</span>` : ""}
        ${c.text ? `<span dir="auto">${esc(c.text.slice(0, 320))}${c.text.length > 320 ? "…" : ""}</span>` : ""}
        ${c.place && /^https?:/.test(c.place) ? `<a class="rp-small mono" dir="ltr" href="${esc(c.place)}" target="_blank" rel="noopener noreferrer">${esc(c.place)}</a>` : ""}</li>`).join("")}</ol></details>`;
  }

  // The server's notes on a free online answer come in English (rag/free.py); they are shown in the page's language.
  const count = (n) => new Intl.NumberFormat(({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang()).format(Number(n));
  const NOTES = [
    [/^answered online by a free model/, () => tr("html.free.n.main")],
    [/^answered online at the same time as Truth Guardian wrote its own answer/, () => tr("html.both.n.main")],
    [/^(\d+) page\(s\) the model named could not be opened; they may not exist: (.*)$/, (m) => tr("html.free.n.missing", { n: count(m[1]), urls: m[2] })],
    [/^(\d+) page\(s\) the model named do not exist \(the address answers not found\): (.*)$/, (m) => tr("html.free.n.gone", { n: count(m[1]), urls: m[2] })],
    [/^(\d+) page\(s\) the model named could not be read; the site may keep programs out: (.*)$/, (m) => tr("html.free.n.shut", { n: count(m[1]), urls: m[2] })],
    [/^the model named no page for its answer$/, () => tr("html.free.n.noPage")],
    [/^no source was found to check it against$/, () => tr("html.free.n.noSource")],
    [/^the free model wrote no answer$/, () => tr("html.free.n.noAnswer")],
    [/^the answer written from the documents did not pass the Guardian's check/, () => tr("html.free.n.local")],
    [/^this answer rests on what an image model says it sees/, () => tr("html.free.n.opinion")],
    // The conversation's memory and the last look (D-252).
    [/^part of the sources are your own words earlier in this conversation/, () => tr("html.mem.n.said")],
    [/^the online model had no answer, so Truth Guardian looked again/, () => tr("html.mem.n.looked")],
    [/^the online model did not answer, so Truth Guardian looked again/, () => tr("html.mem.n.lookedOffline")],
    [/^no answer was found in the documents, in what Truth Guardian learned online/, () => tr("html.mem.n.nothing")],
    [/^the online model replied: ([\s\S]*)$/, (m) => tr("html.mem.n.replied", { t: m[1] })],
    // The very same question answered online before: its kept answer given again, checked once more (D-254).
    [/^answered offline: this very question was answered online before by (\S+) and found grounded/, (m) => tr("html.learn.n.again", { m: m[1] })],
    [/^answered offline: this very question was answered online on (\S+) by (\S+) and checked then by the same models/, (m) => tr("html.learn.n.same", { d: m[1], m: m[2] })],
    // The answer in the question's language (D-256), and the documents' notes that came in English.
    [/^the local model first answered in another language than the question's/, () => tr("html.lang.n.again")],
    [/^the local model answered in another language than the question's/, () => tr("html.lang.n.still")],
    [/^(\d+) passage\(s\) in a language the check does not read beside the answer's/, (m) => tr("html.lang.n.readable", { n: count(m[1]) })],
    [/^the model cited a document it was not given/, () => tr("html.full.n.cited")],
    // Asked its name: its own record, not the documents (D-340).
    [/^asked its name: Truth Guardian answered from its own record/, () => tr("html.self.n.record")],
  ];
  function noteText(note) {
    for (const [pattern, say] of NOTES) {
      const m = String(note).match(pattern);
      if (m) return { text: say(m), own: true };
    }
    return { text: String(note), own: false };
  }
  const noteHTML = (note) => {
    const n = noteText(note);
    return `<p class="report-note"${n.own ? ' dir="auto"' : ' lang="en" dir="ltr"'}>${esc(n.text)}</p>`;
  };

  // An answer about an image (D-199): what it says the image reads, checked against the separate OCR reader; a
  // green, red or grey line for the verdict, the share that could be checked, each sentence, and what was read.
  const SEEN_TONE = { grounded: "supports", hallucinated: "contradicts", disputed: "disputed", unverifiable: "unjudged" };
  const SEEN_STANCE = { supported: "supports", contradicted: "contradicts", agreed: "supports", disputed: "disputed", unverifiable: "unjudged" };
  function seenHTML(a) {
    const seen = a.seen;
    if (!seen) return "";
    const share = new Intl.NumberFormat(({ fa: "fa-IR", ar: "ar-u-nu-latn" })[lang()] || lang(), { style: "percent", maximumFractionDigits: 0 }).format(seen.checked_share);
    return `<div class="rp-card seen-card ${seen.verdict}">
      <h4>${esc(tr("html.seen.title"))}</h4>
      <p class="seen-verdict ${SEEN_TONE[seen.verdict]}">${esc(tr(`html.seen.${seen.verdict}`))}</p>
      <p class="rp-small">${esc(tr("html.seen.share", { p: share }))}</p>
      <ul class="light-list">${seen.claims.map((c) => `<li class="${c.status === "contradicted" ? "doubtful" : ""}"><span class="stance ${SEEN_STANCE[c.status]}">${esc(tr(`html.seen.st.${c.status}`))}</span><span dir="auto">${esc(c.text)}</span><span class="rp-small">${esc(tr(`html.seen.r.${c.reason}`))}</span></li>`).join("")}</ul>
      <p class="rp-small">${seen.read ? `${esc(tr("html.seen.read"))} <span class="seen-read" dir="auto">${esc(seen.read)}</span>` : esc(tr("html.seen.none"))}</p>
    </div>`;
  }

  // A second online model's opinion on the image or the recording (D-200): its verdict in green, orange or grey, each
  // sentence of the answer agreed or disputed by it, what it answered or heard, and the caution that agreeing is no proof.
  const SECOND_TONE = { agreed: "supports", disputed: "disputed", unclear: "unjudged" };
  function secondHTML(a) {
    const second = a.second;
    if (!second) return "";
    return `<div class="rp-card seen-card">
      <h4>${esc(tr(`html.second.title.${second.kind}`, { m: second.model }))}</h4>
      <p class="seen-verdict ${SECOND_TONE[second.verdict]}">${esc(tr(`html.second.${second.verdict}`))}</p>
      <ul class="light-list">${second.claims.map((c) => `<li class="${c.status === "disputed" ? "doubtful" : ""}"><span class="stance ${SECOND_TONE[c.status]}">${esc(tr(`html.second.st.${c.status}`))}</span><span dir="auto">${esc(c.text)}</span></li>`).join("")}</ul>
      <p class="rp-small">${esc(tr(`html.second.said.${second.kind}`))} <span class="seen-read" dir="auto">${esc(second.text)}</span></p>
      ${second.read ? `<p class="rp-small">${esc(tr("html.second.read"))} <span class="seen-read" dir="auto">${esc(second.read)}</span></p>` : ""}
      <p class="rp-small">${esc(tr("html.second.caution"))}</p>
    </div>`;
  }

  // What an online answer says of the model that wrote it (D-251): Truth Guardian knows which model it asked, so each
  // sentence in which the answer names itself is right when it names that model (its maker, the service) and wrong when
  // it names another, such as "My name is ChatGPT" from gpt-oss-120b on Groq.
  function identityHTML(a) {
    const id = a.identity;
    if (!id?.claims?.length) return "";
    const wrong = id.claims.some((c) => c.status === "wrong");
    const by = id.maker ? tr("html.id.by", { m: id.model, k: id.maker, s: id.service }) : tr("html.id.byNone", { m: id.model, s: id.service });
    return `<div class="rp-card seen-card">
      <h4>${esc(tr("html.id.title"))}</h4>
      <p class="seen-verdict ${wrong ? "contradicts" : "supports"}" dir="auto">${esc(tr(wrong ? "html.id.someWrong" : "html.id.allRight"))}</p>
      <p class="rp-small" dir="auto">${esc(by)}</p>
      <ul class="light-list">${id.claims.map((c) => `<li class="${c.status === "wrong" ? "doubtful" : ""}"><span class="stance ${c.status === "wrong" ? "contradicts" : "supports"}">${esc(tr(`html.id.${c.status}`))}</span><span dir="auto">${esc(c.text)}</span>${c.status === "wrong" ? `<span class="rp-small" dir="auto">${esc(tr("html.id.why", { x: c.wrong.join(", "), m: id.model }))}</span>` : ""}</li>`).join("")}</ul>
    </div>`;
  }

  // Where the Guardian looked for the answer, in order, and what each place gave (D-252): the documents, the online
  // model, this conversation, the local model. An online model's name or a service's own words stay as they are.
  const TRAIL_TONE = { found: "supports", answered: "supports", nothing: "unjudged", no_answer: "unjudged", untrusted: "contradicts", unreachable: "contradicts", unavailable: "unjudged" };
  function trailDetail(step) {
    if (!step.detail) return "";
    if (step.place === "conversation" && /^\d+$/.test(step.detail)) return esc(tr("html.trail.said", { n: count(step.detail) }));
    if (step.place === "local" && step.outcome === "answered") return esc(step.detail.split(", ").map((c) => tr(`html.trail.from.${c}`)).join(" · "));
    return `<span class="mono" lang="en" dir="ltr">${esc(step.detail)}</span>`;
  }
  function trailHTML(a) {
    if (!a.trail?.length) return "";
    return `<div class="rp-card trail-card">
      <h4>${esc(tr("html.trail.title"))}</h4>
      <ol class="light-list">${a.trail.map((step) => `<li><span class="stance ${TRAIL_TONE[step.outcome] || "unjudged"}">${esc(tr(`html.trail.out.${step.outcome}`))}</span><span dir="auto">${esc(tr(`html.trail.place.${step.place}`))}</span>${step.detail ? `<span class="rp-small">${trailDetail(step)}</span>` : ""}</li>`).join("")}</ol>
    </div>`;
  }

  const lightHTML = (a) => (a.light?.length ? window.TGReport.lightList(a.light) : "");

  // For an online answer, the model that wrote it this time (D-253), at the head of the Guardian's report: the assistant
  // speaks as Truth Guardian, and this line names the model, its maker and the service, and says the Guardian checked it
  // before it was shown.
  function writer(a) {
    const id = a.identity;
    if (!id) return tr("html.free.tag", { m: freeModel(a) });
    return id.maker ? tr("html.free.writer", { m: id.model, k: id.maker, s: id.service }) : tr("html.free.writerNone", { m: id.model, s: id.service });
  }

  // The Guardian's word on an answer, at the head of its report (D-253): the full check's verdict and how many claims it
  // flagged, or the light check's doubtful sentences, or that nothing could be checked; and an answer naming another
  // model as itself. The full report opens with "Truth Guardian check".
  function verdictLine(a) {
    const r = a.report;
    let tone = "";
    let text = "";
    if (r) {
      const flagged = r.claims.filter((c) => c.status !== "supported").length;
      tone = r.verdict === "grounded" ? "supports" : r.verdict === "hallucinated" ? "contradicts" : "disputed";
      text = tr(`html.chat.v.${r.verdict}`, { n: count(flagged), t: count(r.claims.length) });
    } else if (a.light?.length) {
      const doubtful = a.light.filter((l) => l.status === "doubtful").length;
      tone = doubtful ? "disputed" : "supports";
      text = tr(doubtful ? "html.chat.v.lightDoubtful" : "html.chat.v.lightClose", { n: count(doubtful), t: count(a.light.length) });
    } else if (a.identity?.claims?.length) {
      // Only what it says of itself could be checked: against the model Truth Guardian asked.
      const wrong = a.identity.claims.some((c) => c.status === "wrong");
      return `<p class="msg-verdict ${wrong ? "contradicts" : "supports"}" dir="auto">${esc(tr(wrong ? "html.chat.v.selfOnlyWrong" : "html.chat.v.selfRight"))}</p>`;
    } else if (a.status === "unchecked") {
      tone = "disputed";
      text = tr("html.chat.v.unchecked");
    }
    if (a.identity?.claims?.some((c) => c.status === "wrong")) {
      tone = "contradicts";
      text = [text, tr("html.chat.v.self")].filter(Boolean).join(" · ");
    }
    return text ? `<p class="msg-verdict ${tone}" dir="auto">${esc(text)}</p>` : "";
  }

  // Where an answer came from, for the head of the Guardian's report: online (the model that wrote it, D-253), or written
  // offline from what was learned online (D-222), or on this computer once no answer came online (D-252); and an answer
  // resting on what the person said earlier.
  function tagsHTML(a) {
    const fromLearned = (a.citations || []).some((c) => c.collection === "learned");
    const fromTalk = (a.citations || []).some((c) => c.collection === "conversation");
    const lookedAgain = (a.trail || []).some((step) => step.place === "local" && step.outcome === "answered");
    const tag = (key, extra = "") => `<p class="online-tag${extra}" dir="auto">${esc(tr(key, { m: freeModel(a) }))}</p>`;
    return (isFree(a) ? `<p class="online-tag" dir="auto">${esc(writer(a))}</p>` : lookedAgain ? tag("html.mem.looked", " learn-tag") : fromLearned ? tag("html.learn.from", " learn-tag") : "")
      + (fromTalk ? tag("html.mem.tag", " learn-tag") : "");
  }

  // The chat shows the answer alone, as a chatbot does (D-198; D-253, the owner's word): who wrote it, the Guardian's
  // word on it, where it came from, its sources and everything else are in the Guardian's report, "Truth Guardian check".
  function showAnswer(box, a, kept = null) {
    if (!a.text) {
      box.innerHTML = `<p class="msg-off" dir="auto">${esc((a.notes || []).map((n) => noteText(n).text).join(" · ") || tr("html.chat.error", { error: "" }))}</p>`;
      return;
    }
    box.innerHTML = `<p class="msg-text" dir="auto">${esc(a.text)}</p>`;
  }

  // An answer written from the documents that the Guardian's own check does not trust: a hallucination verdict, or half
  // or more of its sentences doubtful under the light check. It is not shown; the question goes online instead (D-198).
  function untrusted(a) {
    if (a.status === "light") {
      const doubtful = (a.light || []).filter((l) => l.status === "doubtful").length;
      return (a.light || []).length > 0 && doubtful * 2 >= a.light.length;
    }
    return a.status === "checked" && a.report?.verdict === "hallucinated";
  }

  // ---- The online answer and the Guardian's own, written at once and compared (D-341, the owner's strategy) ----
  // The chat shows the online answer alone (the owner's word: only the online answer there); the Guardian's report holds
  // the rest: the online answer with the sentences its check did not find in the sources marked, the Guardian's own
  // answer from the documents and the offline encyclopedia, the two compared sentence by sentence, and the models.
  const MARKED = ["contradicted", "unsupported", "insufficient_evidence", "contested"];
  function markedHTML(a) {
    const text = String(a.text || "");
    let spans = [];
    if (a.report) spans = a.report.claims.filter((c) => MARKED.includes(c.status) && c.end > c.start).map((c) => ({ start: c.start, end: c.end, status: c.status }));
    else (a.light || []).filter((l) => l.status === "doubtful").forEach((l) => {
      const at = text.indexOf(l.text);
      if (at >= 0) spans.push({ start: at, end: at + l.text.length, status: "doubtful" });
    });
    spans = spans.sort((x, y) => x.start - y.start);
    let html = "";
    let at = 0;
    for (const s of spans) {
      if (s.start < at) continue;
      const tip = s.status === "doubtful" ? tr("html.full.doubtful") : tr(`status.${s.status}`);
      html += `${esc(text.slice(at, s.start))}<mark class="said ${s.status}" title="${esc(tip)}">${esc(text.slice(s.start, s.end))}</mark>`;
      at = s.end;
    }
    return html + esc(text.slice(at));
  }
  const PAIR_TONE = { agree: "supports", partly: "disputed", disagree: "contradicts", unclear: "unjudged" };
  const bySources = (s) => (s ? tr("html.both.bySources", { s: ["close", "doubtful"].includes(s) ? tr(`html.full.${s}`) : tr(`status.${s}`) }) : "");
  // The comparison in the Guardian's report: its verdict, and each sentence of both answers with what the sources say of it.
  function compareHTML(c) {
    if (!c) return "";
    const rows = [...c.online.map((r) => ({ ...r, from: "online" })), ...c.guardian.map((r) => ({ ...r, from: "guardian" }))];
    const n = (status) => rows.filter((r) => r.status === status).length;
    return `<div class="both-compare">
      <h4>${esc(tr("html.both.compareTitle"))}</h4>
      <p class="seen-verdict ${PAIR_TONE[c.verdict]}" dir="auto">${esc(tr(`html.both.c.${c.verdict}`, { a: count(n("agreed")), d: count(n("disputed")), t: count(rows.length) }))}</p>
      ${rows.length ? `<ul class="light-list">${rows.map((r) => `<li class="${r.status === "disputed" ? "doubtful" : ""}"><span class="stance ${SECOND_TONE[r.status]}">${esc(tr(`html.second.st.${r.status}`))}</span><span class="rp-small">${esc(tr(`html.both.from.${r.from}`))}</span><span dir="auto">${esc(r.text)}</span>${r.sources ? `<span class="rp-small">${esc(bySources(r.sources))}</span>` : ""}</li>`).join("")}</ul>` : ""}
    </div>`;
  }
  const hasAnswer = (a) => Boolean(a && a.text && a.status !== "no_answer");
  // The chat: the online answer alone, or the Guardian's own when no online answer came; nothing else (D-341).
  const shownOf = (pair) => (hasAnswer(pair.online) ? pair.online : pair.guardian || pair.online || { text: "", notes: pair.notes, citations: [] });
  // The question at once to the online model and to the Guardian; each side's step shown on its own line until both
  // answers and their comparison are ready, all shown together (the owner's choice). null when the server was started
  // before /api/ask/both (404, or 405 as its pages answer every other address): then the page asks as before.
  async function askBoth(question, code, box, ans) {
    const sent = added.splice(0);
    const state = { online: ans("html.both.o.asking", { p: "…" }), guardian: ans("html.both.g.search"), compare: "" };
    let countdown = 0;
    const draw = () => {
      box.innerHTML = `<p class="thinking" dir="auto">${esc(ans("html.both.start"))}</p>
        <p class="thinking both-step" dir="auto"><span class="both-side">${esc(ans("html.both.side.online"))}</span> ${esc(state.online)}</p>
        <p class="thinking both-step" dir="auto"><span class="both-side">${esc(ans("html.both.side.guardian"))}</span> ${esc(state.guardian)}</p>
        ${state.compare ? `<p class="thinking both-step" dir="auto">${esc(state.compare)}</p>` : ""}`;
    };
    draw();
    try {
      return await stream("/api/ask/both", { question, history: history.slice(-8), language: code || lang(), attached: sent }, (event) => {
        if (event.type !== "stage" || !event.side) return;
        if (event.side === "online") {
          clearInterval(countdown);
          if (event.stage === "online") state.online = ans("html.both.o.asking", { p: `${event.provider} · ${event.model}` });
          if (event.stage === "sources") state.online = ans("html.both.o.sources");
          if (event.stage === "check") state.online = ans("html.both.o.check");
          if (event.stage === "waiting") {
            let left = event.seconds;
            state.online = ans("html.both.o.waiting", { s: left });
            countdown = setInterval(() => { left = Math.max(0, left - 1); state.online = ans("html.both.o.waiting", { s: left }); draw(); }, 1000);
          }
        }
        if (event.side === "guardian") {
          if (event.stage === "search") state.guardian = ans("html.both.g.search");
          if (event.stage === "encyclopedia" && event.query) state.guardian = ans("html.both.g.encyclopedia", { q: event.query });
          if (event.stage === "write") state.guardian = ans("html.both.g.write");
          if (event.stage === "check" || event.stage === "heal") state.guardian = ans("html.both.g.check");
        }
        if (event.side === "compare") state.compare = ans("html.both.compare");
        draw();
      });
    } catch (err) {
      if (err.status === 404 || err.status === 405) {
        added.unshift(...sent);
        return null;
      }
      throw err;
    } finally {
      clearInterval(countdown);
    }
  }

  // ---- "Truth Guardian check": the last answer's full report, in a window over the page (D-201) ----
  // It opens as the team's introductions do, softly, and its content scrolls inside it when it is longer than the screen.
  const checkBtn = document.getElementById("chat-check");
  const full = document.getElementById("chat-full");
  const fullBody = full?.querySelector(".report-dialog-body");
  let last = null;
  function closeFull() {
    if (!full?.open || full.classList.contains("closing")) return;
    if (reduced) return full.close();
    full.classList.add("closing");
    setTimeout(() => { full.close(); full.classList.remove("closing"); }, 320);
  }
  if (full) {
    full.querySelector(".dialog-x").addEventListener("click", closeFull);
    full.addEventListener("click", (e) => { if (e.target === full) closeFull(); });
    full.addEventListener("cancel", (e) => { e.preventDefault(); closeFull(); });
  }
  // The button opens the report of the last question asked, always (D-250): while its answer is still being checked it
  // says so, and when no answer came (the free service did not answer) it says that, with the service's own words;
  // never an earlier question's report.
  function drawFull() {
    if (!fullBody || !last) return;
    // In the question's language, or the page's when it could not be told (then it follows the page's changes).
    const code = last.lang || lang();
    setLangOf(full, code);
    inLang(code, () => drawFullIn(code));
  }
  function drawFullIn(code) {
    const head = `
      <h2 class="section-title report-dialog-title" id="chat-full-title">${esc(tr("html.full.title"))}</h2>
      <p class="section-note"><strong>${esc(tr("html.full.question"))}${code === "zh" ? "：" : ":"}</strong> <span dir="auto">${esc(last.question)}</span></p>`;
    if (!last.answer) {
      fullBody.innerHTML = `${head}
        <div class="rp-card">${last.error
          ? `<h4>${esc(tr("html.full.failed"))}</h4><p class="msg-off" dir="auto">${esc(last.error)}</p>
             ${last.detail ? `<p class="rp-small">${esc(tr("html.full.detail"))}</p><p class="rp-small mono" lang="en" dir="ltr">${esc(last.detail)}</p>` : ""}`
          : `<p class="thinking" dir="auto">${esc(tr("html.full.pending"))}</p>`}</div>`;
      return;
    }
    const a = { citations: [], notes: [], ...last.answer };
    fullBody.innerHTML = `${head}
      ${tagsHTML(a)}
      ${verdictLine(a)}
      ${a.generator ? `<p class="mono rp-small">${esc(tr("html.full.meta", { g: byName(a.generator), s: Number(a.seconds || 0).toFixed(1) }))}</p>` : ""}
      ${trailHTML(a)}
      ${identityHTML(a)}
      ${seenHTML(a)}
      ${secondHTML(a)}
      <div id="chat-full-report"></div>
      ${a.light?.length ? `<div class="rp-card"><h4>${esc(tr(lightTitle(a)))}</h4>${lightHTML(a)}</div>` : ""}
      ${a.citations.length ? `<div class="rp-card full-sources">${sourcesHTML(a, true)}</div>` : ""}
      ${(a.notes || []).length ? `<div class="rp-card"><h4>${esc(tr("html.full.notes"))}</h4>${a.notes.map(noteHTML).join("")}</div>` : ""}
      ${last.both ? bothCards(last.both, last.answer) : ""}`;
    const body = fullBody.querySelector("#chat-full-report");
    if (a.report && window.TGReport) window.TGReport.render(body, a, { lang: code });
    else if (a.text) body.innerHTML = `<p class="msg-text" dir="auto">${esc(a.text)}</p>`;
    else body.remove(); // no answer written: the notes say why
  }
  // After the online answer's report (D-341): the Guardian's own answer with its verdict and sources, every sentence of
  // both compared, what the encyclopedia was searched for, and the models that worked on the answer with their versions.
  function bothCards(pair, shown) {
    const own = shown === pair.online && pair.guardian?.text ? pair.guardian : null;
    const cards = [];
    // The online model was asked and gave no answer (or none came), so the chat shows the Guardian's own; asked its
    // name, no model was asked, and nothing is said.
    const asked = pair.online || (pair.notes || []).some((n) => n.startsWith("online:"));
    if (shown === pair.guardian && asked) cards.push(`<div class="rp-card"><p class="rp-small" dir="auto">${esc(tr("html.both.noOnline"))}</p></div>`);
    if (own) {
      cards.push(`<div class="rp-card"><h4>${esc(tr("html.both.guardianTitle"))}</h4>${verdictLine(own)}
        <p class="msg-text" dir="auto">${markedHTML(own)}</p>${lightHTML(own)}${(own.citations || []).length ? sourcesHTML(own) : ""}</div>`);
    }
    if (pair.comparison) cards.push(`<div class="rp-card">${compareHTML(pair.comparison)}</div>`);
    if (pair.query) cards.push(`<div class="rp-card"><p class="rp-small" dir="auto">${esc(tr("html.both.query", { q: pair.query, list: (pair.articles || []).join(" · ") || "—" }))}</p></div>`);
    if (pair.models?.length) {
      cards.push(`<div class="rp-card"><h4>${esc(tr("html.both.models"))}</h4><ul class="light-list both-models">${pair.models.map((m) =>
        `<li><span lang="en" dir="ltr">${esc(m.part)}</span>${m.model ? `<span class="rp-small mono" dir="ltr">${esc(m.model)}</span>` : ""}</li>`).join("")}</ul></div>`);
    }
    if ((pair.notes || []).length) cards.push(`<div class="rp-card"><h4>${esc(tr("html.full.notes"))}</h4>${pair.notes.map(noteHTML).join("")}</div>`);
    return cards.join("");
  }
  // last: { question, lang } while its answer is checked, then with its answer, or with the error that came instead.
  function remember(entry) {
    last = entry;
    if (checkBtn) checkBtn.disabled = false;
    if (full?.open) drawFull();
  }
  checkBtn?.addEventListener("click", () => {
    if (!last) return;
    window.TGLog?.log("chat", "Truth Guardian check", last.question);
    drawFull();
    if (full && !full.open) full.showModal();
    if (fullBody) fullBody.scrollTop = 0;
  });
  if (window.TG) window.TG.onLang(() => { if (full?.open) drawFull(); });

  let busy = false;
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const question = input.value.trim();
    if (busy || !question) return;
    busy = true;
    send.disabled = true;
    input.value = "";
    grow();
    // The files added with the question are read and in the documents before it is asked, so it is answered from them.
    if (uploads.size) {
      const had = added.length;
      say(tr("html.chat.thinking"));
      await Promise.allSettled([...uploads]);
      say("");
      // D-472: none of the files it was asked with was added: it is not asked without them, and goes back in the box.
      if (added.length === had) {
        input.value = question;
        grow();
        addNote(tr("html.chat.noneAdded"), "bad");
        busy = false;
        send.disabled = false;
        return;
      }
    }
    bubble("user").textContent = question;
    window.TGLog?.log("chat", "ask", question);
    // The Guardian's side of the conversation, in the question's language (D-249).
    const code = askedIn(question);
    const ans = (key, vars) => inLang(code, () => tr(key, vars));
    const box = bubble("assistant");
    if (code) box.lang = code;
    box.innerHTML = `<p class="thinking" dir="auto">${esc(ans("html.chat.thinking"))}</p>`;
    remember({ question, lang: code }); // the button now opens this question's report, not the one before
    try {
      // D-341: the question goes at once to the online model and to the Guardian, and both answers come back checked
      // and compared. The page shows the online answer first, or the Guardian's own when no online answer came.
      const paired = await askBoth(question, code, box, ans);
      if (paired) {
        const pair = paired.both;
        const main = shownOf(pair);
        const told = code || askedIn(main.text);
        if (told) box.lang = told;
        inLang(told, () => showAnswer(box, main));
        if (paired.learned) window.TGLog?.log("chat", "learned online", paired.learned.question);
        remember({ question, answer: main, both: pair, lang: told });
        const line = (a, side) => a && window.TGLog?.log("chat", `answer · ${side}`, [a.generator, a.status, a.report?.verdict, a.report ? `risk ${(+a.report.risk).toFixed(2)}` : ""].filter(Boolean).join(" · "));
        line(pair.online, "online");
        line(pair.guardian, "Truth Guardian");
        if (pair.comparison) window.TGLog?.log("chat", "compared", pair.comparison.verdict);
        history.push({ role: "user", content: question.slice(0, 5000) });
        if (main.text && !["no_data", "not_in_documents", "no_answer"].includes(main.status)) history.push({ role: "assistant", content: String(main.text).slice(0, 5000) });
        fileList.innerHTML = "";
        fileList.hidden = true;
        return;
      }
      let written = "";
      const result = await stream("/api/ask", { question, history: history.slice(-8), language: lang() }, (event) => {
        if (event.type === "text") written = event.text; // kept back until the Guardian has checked it
      });
      let a = result.answer;
      let kept = null; // what was kept of an online answer, to be answered offline next time (D-222)
      // Not in the documents: the question goes to a free online model, and its answer comes back checked by the
      // project's own models against the pages it named and sources the Guardian found (/api/ask/free). Each step is told.
      const rejected = untrusted(a);
      if (a.status === "not_in_documents" || rejected) {
        // The model's answer is shown the moment it comes; the Guardian's steps go on under it until its report is ready.
        let said = "";
        // The answer is kept back until the Guardian has checked it (D-253): meanwhile only its steps are shown.
        const status = (text) => { box.innerHTML = `<p class="thinking" dir="auto">${esc(text)}</p>`; };
        let countdown = 0;
        status(ans("html.chat.online"));
        window.TGLog?.log("chat", "went online", rejected ? "the documents' answer did not pass the check" : "not in the documents");
        try {
          // The server keeps the conversation and gives it to the online model itself (D-252); the page says why the
          // question came online, and in which language to say that nothing holds an answer.
          let again = false; // the last look on this computer: the local model's words come in pieces
          const online = await stream("/api/ask/free", { question, language: code || lang(), local: rejected ? "untrusted" : "not_in_documents" }, (event) => {
            if (event.type === "text") { said = again ? said + event.text : event.text; return; }
            if (event.type !== "stage") return;
            clearInterval(countdown);
            if (event.stage === "recall") { again = true; said = ""; status(ans("html.mem.recall")); }
            if (event.stage === "write") status(ans("html.mem.writing"));
            if (event.stage === "heal") status(ans("html.free.checking"));
            if (event.stage === "online") status(ans("html.free.asking", { p: `${event.provider} · ${event.model}` }));
            if (event.stage === "waiting") {
              let left = event.seconds;
              status(ans("html.free.waiting", { s: left }));
              countdown = setInterval(() => { left = Math.max(0, left - 1); status(ans("html.free.waiting", { s: left })); }, 1000);
            }
            if (event.stage === "sources") status(ans("html.free.sources"));
            if (event.stage === "check") status(ans("html.free.checking"));
          });
          a = online.answer;
          kept = online.learned || null;
          if (rejected) a = { ...a, notes: ["the answer written from the documents did not pass the Guardian's check, so the question was asked online", ...(a.notes || [])] };
        } finally {
          clearInterval(countdown);
        }
      }
      const told = code || askedIn(a.text);
      if (told) box.lang = told;
      inLang(told, () => showAnswer(box, a, kept));
      // An online answer the Guardian verified is kept in the backend, to be answered offline next time (D-222); the page
      // no longer lists what was kept (D-238), only the activity log says so.
      if (kept) window.TGLog?.log("chat", "learned online", kept.question);
      remember({ question, answer: a, lang: told });
      window.TGLog?.log("chat", "answer", [a.generator, a.status, a.report?.verdict, a.report ? `risk ${(+a.report.risk).toFixed(2)}` : ""].filter(Boolean).join(" · "));
      history.push({ role: "user", content: question.slice(0, 5000) });
      // A sentence saying that nothing holds an answer is no part of the conversation a model goes on from: given it, the
      // local model wrote it back as its answer to the next question (D-252).
      if (a.text && !["no_data", "not_in_documents"].includes(a.status)) history.push({ role: "assistant", content: String(a.text).slice(0, 5000) });
      fileList.innerHTML = "";
      fileList.hidden = true;
    } catch (err) {
      // A free service that is busy past the server's wait, or did not answer, says so in the question's language; the
      // full report keeps the service's own words (D-250).
      const busy = /free service .* (is|still) busy/.test(err.message);
      const down = /free service .* did not answer/.test(err.message);
      const shown = busy ? ans("html.free.busy") : down ? ans("html.free.down") : ans("html.chat.error", { error: err.message });
      box.innerHTML = `<p class="msg-off" dir="auto">${esc(shown)}</p>`;
      remember({ question, lang: code, error: shown, detail: busy || down ? err.message : "" });
      window.TGLog?.log("chat", "failed", err.message, "error");
    } finally {
      busy = false;
      send.disabled = false;
      toBottom();
    }
  });

  // The box grows with what is written, up to a few lines; Enter sends, Shift+Enter starts a new line.
  function grow() {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
  }
  input.addEventListener("input", grow);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      form.requestSubmit();
    }
  });
})();
