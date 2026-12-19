"""The site (plain HTML, CSS and JavaScript), the only front end since D-214, started by TruthGuardian.bat."""

import json
import re
from pathlib import Path

from truth_guardian.web import app as web_app

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"


def test_the_html_site_is_the_only_front_end_served():
    # D-214: the HTML site is the only one; whatever TG_UI says, it is served.
    for choice in (None, "", "html", " HTML ", "react", "static"):
        assert web_app.ui_folder(choice) == HTML
    assert not (HTML.parent / "static").exists() and not (ROOT / "web").exists()


def test_the_html_front_end_loads_nothing_from_the_internet():
    files = [p for p in HTML.rglob("*") if p.suffix in {".html", ".css", ".js"}]
    assert (HTML / "index.html") in files
    for path in files:
        if path.name == "arch-src.js":
            continue  # the project's source code shown as text on the Architecture page (D-206); nothing in it is loaded
        if path.name == "pictures.js":
            continue  # the pages of the pictures' authors, opened only by a click; the pictures lie in the site (tests/test_pictures.py)
        assert not re.search(r"https?://", path.read_text(encoding="utf-8")), path


def test_the_model_card_carries_todays_calibration_speed_and_the_teams_readers(tmp_path):
    """D-304: the About page reads today's calibration and speed from /api/model-card; the first speech and image
    readers' measures (D-139) are gone with them, and the team's readers' are in media_tg.json."""
    import json

    from truth_guardian.web.metrics import model_card

    results = tmp_path / "eval" / "results"
    results.mkdir(parents=True)
    (results / "calibration.json").write_text(json.dumps({"model": "today", "model_version": "v", "risk": "own", "bins": 10, "sets": {
        "ragtruth_dev": {"answers": 1506, "ece": 0.025, "bins": [{"low": 0, "high": 0.1, "n": 9, "mean_risk": 0.05, "observed": 0.04}]}}}), encoding="utf-8")
    (results / "speed_onnx.json").write_text(json.dumps({"answers": 20, "cold_start_seconds": 38.0, "model_version": "v", "machine": {"logical_cpus": 8},
                                                         "warm_seconds": {"mean": 8.7, "p50": 6.8, "p95": 17.2}}), encoding="utf-8")
    (results / "media_tg.json").write_text(json.dumps({"speech": {"error_rate": {"fa": [0.56, 0.131]}}, "image": {"chair_i": {"tg_two_sentences": 0.072}}}), encoding="utf-8")
    card = model_card(tmp_path)
    assert card["calibration"]["ragtruth_dev"]["ece"] == 0.025 and card["calibration_of"]["model"] == "today"
    assert card["speed"]["mean"] == 8.7 and card["speed"]["p50"] == 6.8 and card["speed"]["machine"]["logical_cpus"] == 8
    assert card["media_tg"]["speech"]["error_rate"]["fa"] == [0.56, 0.131] and "media" not in card
    assert "media_tg" not in model_card(tmp_path / "none")  # no file, no section


def test_the_reliability_tab_is_gone_and_what_it_alone_showed_is_on_the_about_page():
    """D-304: Model performance keeps the Guardian's own work; the measures only the Reliability tab showed are in the
    About page's Results (LettuceDetect, by task, F1, precision and recall, the agents' step, every language, today's
    calibration) and Where it runs (today's speed, the readers' state here, Tesseract's measure)."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert 'id="tab-reliability"' not in page and 'id="panel-reliability"' not in page and "/js/models.js" not in page
    assert not (HTML / "js" / "models.js").exists()
    assert 'id="about-here-body"' in page and 'class="ab-extra"' in page
    credits = (HTML / "js" / "credits.js").read_text(encoding="utf-8")
    for needed in ("results:calibration", "here:machine", "/api/model-card", "/api/media/status", 'ref: "0.827"',
                   "RAGTruth test · data2text", "the exact faulty step in 32%", "TG_AUDIO · Arabic", "TextVQA · English photos"):
        assert needed in credits, needed
    tour = (HTML / "js" / "ui.js").read_text(encoding="utf-8")
    assert "tab-reliability" not in tour


def test_the_server_shows_the_html_pages_when_asked(monkeypatch):
    from fastapi.testclient import TestClient

    from truth_guardian.web.examples import ExampleStore
    from test_web_api import FakeEngine

    monkeypatch.setattr(web_app, "STATIC", HTML)
    with TestClient(web_app.create_app(FakeEngine(), ExampleStore(ROOT), load=False)) as c:
        page = c.get("/analyze")
        assert page.status_code == 200 and "/js/app.js" in page.text
        assert c.get("/css/style.css").status_code == 200
        assert c.get("/api/health").status_code == 200
        # D-316: the page and every file of it are checked with the server before use, so a browser never mixes an old
        # script with new words; an unchanged file is answered "not modified".
        assert page.headers["cache-control"] == "no-cache"
        script = c.get("/js/ui.js")
        assert script.headers["cache-control"] == "no-cache" and script.headers.get("etag")
        assert c.get("/js/ui.js", headers={"if-none-match": script.headers["etag"]}).status_code == 304


def test_check_an_answer_is_its_own_tab_and_ask_the_documents_is_gone():
    """D-185: the chat answers from the documents, so the separate Ask tab and js/library.js were removed; Check an
    answer is the previous site's page (examples, own input, streamed check, report, heal) in js/check.js."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert 'id="tab-ask"' not in page and 'id="panel-ask"' not in page and "library.js" not in page
    assert not (HTML / "js" / "library.js").exists()
    assert 'id="check-tab"' in page and "/js/check.js" in page
    check = (HTML / "js" / "check.js").read_text(encoding="utf-8")
    for endpoint in ("/api/examples", "/api/analyze", "/api/heal", "/api/documents"):
        assert endpoint in check
    assert "drawFull" in (HTML / "js" / "chat.js").read_text(encoding="utf-8")  # D-191: the full report shows under the chat


def test_fool_the_guardian_chooses_its_trick_from_the_sites_own_cards_and_waits_for_the_models():
    """D-186, D-219: the tricks are the site's own pile of cards (js/deck.js), the check streams its stages, the
    sources read in their own direction, and nothing is tricked or checked before the models are ready."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert page.index("/js/deck.js") < page.index("/js/fool.js") and 'id="fool-score"' in page
    fool = (HTML / "js" / "fool.js").read_text(encoding="utf-8")
    assert "TGDeck?.tricks" in fool and "TGDiagram.stand(" in fool and "TGDiagram.hear(" in fool and "getReader" in fool
    assert "/api/health" in fool and 'dir="auto"' in fool
    deck = (HTML / "js" / "deck.js").read_text(encoding="utf-8")
    assert 'role="tablist"' in deck and "ArrowRight" in deck and "ArrowDown" in deck


def test_fool_outcome_is_the_coloured_shield_and_the_sources_are_a_list():
    """D-187: the outcome shows the project's shield in green, amber or red beside its title (no lamp); the sources are
    a list always in view whose text can be selected; report text cannot push its box off the page."""
    fool = (HTML / "js" / "fool.js").read_text(encoding="utf-8")
    assert "outcome-shield" in fool and "signal-lamp" not in fool and "<details" not in fool
    assert all(colour in fool for colour in ("green:", "amber:", "red:")) and "fool-source" in fool
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert "unicode-bidi: plaintext" in css and "overflow-wrap: anywhere" in css and "user-select: text" in css
    assert "signal-studio" not in css


def test_fool_marks_tricks_that_do_not_fit_and_its_score_starts_at_zero():
    """D-188: the cards of tricks that cannot change the answer are marked and their button finds an answer they fit;
    the score is kept for the visit only."""
    fool = (HTML / "js" / "fool.js").read_text(encoding="utf-8")
    assert "/api/fool/tricks/" in fool and "findAnswer" in fool and "localStorage" not in fool
    assert '.querySelectorAll(".tk-card").forEach((el, i) => el.classList.toggle("unfit"' in fool


def test_a_click_on_a_tricks_card_does_what_its_button_does_and_a_drag_does_not():
    """D-437, the owner's word."""
    fool, deck = ((HTML / "js" / f"{name}.js").read_text(encoding="utf-8") for name in ("fool", "deck"))
    assert "onPick: act," in fool and '"#fool-apply")' in fool and '.addEventListener("click", act)' in fool
    click = deck[deck.index("els.forEach((el, i) => el.addEventListener("):deck.index("opts.onPick?.(i)")]
    assert "if (stage.dataset.dragged) return;" in click and "set(i, { person: true });" in click
    assert "turn !== asked" in fool  # of two tricks asked for quickly, the last one is written


def test_the_agents_page_is_one_column_and_shows_the_hourglass_while_it_thinks():
    """D-437, the owner's word: no narrow column with nothing under its one card, and no page that looks stuck."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    assert "rp-side" not in agent and "rp-grid" not in agent
    assert agent.index('tr("agent.measuredTitle")') < agent.index("tracerHTML(a) /*") < agent.index('<div id="agent-final"></div>${givenReadHTML()}')
    assert '${running ? window.TGDiagram.hourglass() : ""' in agent
    css = (HTML / "css" / "diagram.css").read_text(encoding="utf-8")
    assert "linear var(--hg-at, 0ms) infinite" in css and "--hg-at:" in (HTML / "js" / "diagram.js").read_text(encoding="utf-8")


def test_fool_answer_comes_first_and_the_apply_row_sits_under_the_tricks():
    """D-189, D-214: the answer panel before the tricks, the Apply row under them."""
    fool = (HTML / "js" / "fool.js").read_text(encoding="utf-8")
    assert fool.index('id="fool-answer-card"') < fool.index('id="fool-deck"')
    assert '.querySelector(".tk-foot")?.prepend(applyEl)' in fool  # over the line that names the picture's author


def test_check_an_answer_shows_its_examples_as_the_sites_own_cards_and_nothing_of_the_bought_layers_is_left():
    """D-190, D-219: the examples are the site's own ring of cards (js/deck.js, loaded before js/check.js); the
    example titles come in every language; no file of the site comes from the bought layers any more."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert page.index("/js/deck.js") < page.index("/js/check.js")
    check = (HTML / "js" / "check.js").read_text(encoding="utf-8")
    assert "TGDeck.examples(" in check
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert '"example.anne-frank.title": "سال اشتباه و ارجاع اشتباه"' in i18n
    for path in HTML.rglob("*"):
        if path.suffix in {".js", ".css", ".html"} and path.name != "arch-src.js":
            text = path.read_text(encoding="utf-8").lower()
            assert "getlayers" not in text and "spectra" not in text and "cardscascade" not in text, path
    assert not (HTML / "js" / "spectra.js").exists() and not (HTML / "js" / "cascade.js").exists()


def test_the_examples_and_the_tricks_are_card_decks_in_3d_of_the_sites_own_code():
    """D-219: the examples turn as a ring and the tricks stand as a pile, both in 3D, written for this project: one
    position eases toward the card asked for; the ring waits while a check runs or a report is shown and for people who
    asked for less motion; both follow the page's direction; the Apply row sits under the cards, not over them."""
    deck = (HTML / "js" / "deck.js").read_text(encoding="utf-8")
    assert "function glide(" in deck and "requestAnimationFrame" in deck and "prefers-reduced-motion" in deck
    assert "opts.paused?.()" in deck and "setInterval" in deck and "rtl()" in deck
    assert "rotateY(" in deck and "rotateX(" in deck and 'aria-roledescription="carousel"' in deck
    check = (HTML / "js" / "check.js").read_text(encoding="utf-8")
    assert "paused: () => check.running || heal.running || !!view" in check and 'tr("html.deck.next")' in check
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".ex-stage {" in css and "perspective:" in css and "transform-style: preserve-3d" in css
    assert "align-items: stretch" in css[css.index(".ck-top {"):][:200]
    assert "align-self: stretch" in css[css.index(".fool-left { display: flex"):][:200]
    row = css[css.index(".fool-apply-row {"):]
    assert row[: row.index("}")].count("position: relative") == 1
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert '"html.deck.next": "نمونهٔ بعدی"' in i18n


def test_check_an_agent_draws_its_steps_as_the_guardians_path():
    """D-220: the agent's steps as a rail with a shield on each step the Guardian checked (passed, warned, stopped),
    the rail cut under a stop, the steps not reached and the ones that would not have run told apart; the step just
    reached lands on the rail. Its classes (gp-) stay apart from the code map's (ag-)."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    assert "function pathHTML(" in agent and "drawnShown" in agent and 'class="gp-path"' in agent
    for state in ('"ahead"', '"skipped"', '"stop"', '"warn"', '"pass"', '"line-cut"', '"line-done"', '"line-next"'):
        assert state in agent, state
    assert all(key in agent for key in ("agent.titleStop", "agent.titleWarn", "agent.stoppedAt", "agent.warningAt", "agent.wouldNot"))
    assert "ag-" not in agent.replace("agent-", "").replace("page-", "")
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    block = css[css.index("/* ---- Check an agent: the Guardian's path"):]
    assert ".gp-step.is-stop .gp-card" in block and ".gp-step.line-cut .gp-rail::after" in block and "prefers-reduced-motion" in block
    assert ".ag-" not in block and ".step-text" not in css


def test_check_an_agent_has_two_ways_in_a_ready_run_or_our_agent_live():
    """D-320: Run our agent and Check an agent are one tab with two ways in. The live way streams the project's own
    agent (/api/agent/run) onto the same rail, a step of the Guardian's own (sending the agent back) in its own colour,
    with a clock per stage and a Cancel; the run then goes to the same after-panel as a ready run: TG_TRACER through
    /api/agent (the Guardian's own steps left out) and TG5 through /api/agent/judge. Every word in all seven languages."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    assert '"/api/agent/run"' in agent and "AbortController" in agent and "controller?.abort()" in agent
    assert '["ready", "agent.mode.ready"]' in agent and '["live", "agent.mode.live"]' in agent
    assert 's.kind === "guardian" ? "guard"' in agent and 'filter((s) => s.kind !== "guardian")' in agent
    assert '"/api/agent/judge"' in agent and "function readLive(" in agent and "function tickClock(" in agent
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".gp-shield.guard .gp-shield-body" in css and ".gp-step.is-guard .gp-card" in css and ".agent-modes {" in css
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    used = set(re.findall(r'tr\("(agent\.(?:mode|live|docs|end|read|kind|stage)\.[A-Za-z]+|agent\.titleGuardian|agent\.citations)"', agent))
    stages = {f"agent.stage.{s}" for s in ("think", "search", "documents", "calculate", "write", "check", "heal", "recall", "sources")} | {"agent.kind.guardian"}
    assert len(used) >= 20
    for key in used | stages:
        assert i18n.count(f'"{key}":') == 7, key
    server = (ROOT / "src" / "truth_guardian" / "web" / "app.py").read_text(encoding="utf-8")
    assert '"/api/agent/run"' in server


def test_a_run_is_written_by_hand_in_plain_lines_and_the_person_adds_their_own_documents():
    """D-323: no JSON to write. A run is written one line per step with its label (Question, Thought, Action,
    Observation, Answer, in English or Persian), or added from a text file with the one file button, which knows a run from a
    document (D-386), and read in the page with the limits
    /api/agent takes; the live way adds the person's own documents to the library (/api/library/documents) from the tab,
    and its task box starts empty. Every word in all seven languages."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    assert "function parseRun(" in agent and "function plainRun(" in agent and "JSON.parse(custom)" not in agent and "agent-json" not in agent
    assert "RUN_TYPES = /\\.(?:txt|md|markdown|log)$/i" in agent and "function looksLikeRun(" in agent and "file.text()" in agent
    assert 'data-act="open-run"' not in agent and "agent-own-file" not in agent  # one file button, not two (the owner, D-386)
    # The run box opens empty and the sample run is only its guide, so a document added alone is never checked against the
    # sample; an empty box says what it needs (the owner, D-386).
    assert 'let custom = "";' in agent and 'placeholder="${esc(plainRun(SAMPLE))}"' in agent and 'tr("agent.own.needed")' in agent
    assert "LIMITS = { steps: 30, step: 5000, question: 1000 }" in agent
    server = (ROOT / "src" / "truth_guardian" / "web" / "app.py").read_text(encoding="utf-8")
    assert "MAX_QUESTION, MAX_ANSWER, MAX_SOURCE, MAX_SOURCES = 1_000," in server and "MAX_STEPS, MAX_STEP, MAX_OBSERVATION = 30, 5_000, 10_000" in server
    assert '"/api/library/documents"' in agent and "function addDoc(" in agent and 'docs.add("mine")' in agent
    assert 'let task = "";' in agent and 'filter((t) => t !== ".json")' in agent
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    used = set(re.findall(r'tr\("(agent\.own(?:\.[A-Za-z]+)?|agent\.run|agent\.live\.add[A-Za-z]*)"', agent))
    assert len(used) >= 16
    for key in used:
        assert i18n.count(f'"{key}":') == 7, key
    assert '"agent.json":' not in i18n and '"agent.stepsError":' not in i18n


def test_the_live_agent_offers_the_offline_encyclopedia_once_it_is_on_this_computer():
    """Phase 2 of the offline agent: the live way offers the offline encyclopedia (English Wikipedia, kiwix-serve on
    127.0.0.1) beside the documents once setup has put it here (/api/encyclopedia), sends the choice with the run, and
    the end card says when the answer came from it. Its words in all seven languages."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    assert 'fetch("/api/encyclopedia")' in agent and "withEncyclopedia() ? { encyclopedia: true } : {}" in agent and "data-encyclopedia" in agent
    assert 'FROM_ENCYCLOPEDIA = "the documents did not hold it, so the answer was written from the offline encyclopedia"' in agent
    from truth_guardian.rag.agent import ENCYCLOPEDIA_NOTE

    assert ENCYCLOPEDIA_NOTE.startswith("the documents did not hold it, so the answer was written from the offline encyclopedia")
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("agent.docs.encyclopedia", "agent.live.noEncyclopedia", "agent.stage.encyclopedia", "agent.end.fromEncyclopedia"):
        assert i18n.count(f'"{key}":') == 7, key
    server = (ROOT / "src" / "truth_guardian" / "web" / "app.py").read_text(encoding="utf-8")
    assert '@app.get("/api/encyclopedia")' in server and "encyclopedia=body.encyclopedia" in server


def test_check_an_agent_offline_answers_from_memory_fits_the_device_and_tells_one_set_of_numbers():
    """The owner's word (2026-12-06): the live way has no sample tasks (the person writes their own); under the lenient
    policy a task nothing holds gets the model's own answer with TG3's word on whether its answers agree, never "checked"
    (rag/unsourced.py); /api/device says what this computer has, TG5 reads by itself on a strong one and waits for a
    button elsewhere; TG_TRACER's and TG5's measures in the tab are the Architecture map's. Every word seven times."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert "data-task" not in agent and "TASKS" not in agent and '"agent.live.samples":' not in i18n
    # Reset clears the way shown to check again with new text; a live run still going is cancelled and never drawn again.
    assert "function reset(" in agent and 'data-act="reset"' in agent and 'if (act === "reset") return reset();' in agent
    assert "live?.controller?.abort();" in agent and "if (live !== mine) return;" in agent and "if (ask !== judgeAsk) return;" in agent
    assert "function memoryHTML(" in agent and "r.unsourced ? memoryHTML(r.unsourced)" in agent
    assert 'fetch("/api/device")' in agent and "function deviceHTML(" in agent and 'state: "offer"' in agent and "judgeByItself()" in agent
    keys = {f"agent.memory.{k}" for k in ("title", "pill", "note", "agree", "disagree", "noScore", "unknown", "samples")}
    keys |= {"agent.stage.memory", "agent.stage.agreement", "agent.judgeAsk", "agent.tracerMeasured", "agent.judgeInterval", "agent.reset", "agent.resetTitle"}
    keys |= {f"agent.device.{k}" for k in ("line", "graphics", "weak", "strong")}
    for key in keys:
        assert i18n.count(f'"{key}":') == 7, key
    server = (ROOT / "src" / "truth_guardian" / "web" / "app.py").read_text(encoding="utf-8")
    assert '@app.get("/api/device")' in server
    # One set of numbers: the tab's TG_TRACER and TG5 measures are the map's (arch-data.js g_trace and d_p5).
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    trace = next(line for line in data.splitlines() if '{ node: "g_trace"' in line)
    for said in ("AUROC out of fold 0.562 (231 runs)", "(220): AUROC 0.760", "within one of the right one in 83%", "462 runs, 2026-10-24",
                 "AUROC 0.534", "exact faulty step in 32%", "within one in 57%", "random step 18%"):
        assert said in trace, said
    assert "dev: { runs: 231, auroc: 0.562 }" in agent and "team: { runs: 220, auroc: 0.76, within: 0.83 }" in agent
    assert 'locked: { runs: 462, date: "2026-10-24", auroc: 0.534, exact: 0.32, within: 0.57, random: 0.18 }' in agent
    from truth_guardian.rag.agentjudge import MEASURED

    p5 = next(line for line in data.splitlines() if '{ node: "d_p5"' in line)
    assert f"all {MEASURED['runs']} runs, AUROC {MEASURED['auroc']} (95% CI {MEASURED['ci95'][0]}–{MEASURED['ci95'][1]}); TG_TRACER {MEASURED['tracer']}" in p5


def test_the_chat_goes_to_the_free_online_answer_and_shows_the_full_report_below():
    """D-191: no Claude in the chat's online answer; "Truth Guardian check" shows the full report under the chat."""
    chat = (HTML / "js" / "chat.js").read_text(encoding="utf-8")
    assert "/api/ask/free" in chat and "/api/ask/web" not in chat and "TG.go" not in chat
    assert 'id="chat-full"' in (HTML / "index.html").read_text(encoding="utf-8")
    server = (ROOT / "src" / "truth_guardian" / "web" / "app.py").read_text(encoding="utf-8")
    assert '"/api/ask/free"' in server and '"/api/ask/web"' not in server


def test_the_chat_bubble_shows_the_answer_alone_and_an_untrusted_documents_answer_goes_online():
    """D-198: the Guardian's report is under the chat only; a documents' answer the check does not trust is not shown."""
    chat = (HTML / "js" / "chat.js").read_text(encoding="utf-8")
    bubble = chat[chat.index("  function showAnswer(box, a"):chat.index("  function untrusted(a) {")]
    assert "TGReport.render" not in bubble and "sourcesHTML" not in bubble
    # D-253: the answer alone, as a chatbot; the model, the Guardian's word and the tags are in the report.
    assert "msg-hint" not in bubble and "verdictLine" not in bubble and "tagsHTML" not in bubble and "online-tag" not in bubble
    full = chat[chat.index("  function drawFullIn(code) {"):]
    assert "${tagsHTML(a)}" in full and "${verdictLine(a)}" in full
    assert "function untrusted(a)" in chat and 'a.status === "not_in_documents" || rejected' in chat


def test_an_image_answers_check_is_shown_in_the_full_report():
    """D-199: the full report shows the image check's verdict, its share and each sentence; the opinion note is translated."""
    chat = (HTML / "js" / "chat.js").read_text(encoding="utf-8")
    assert "function seenHTML(a)" in chat and "${seenHTML(a)}" in chat and "html.free.n.opinion" in chat
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert '"html.seen.hallucinated": "توهم: پاسخ می‌گوید در تصویر متنی هست که وجود ندارد"' in i18n


def test_the_second_opinion_is_shown_in_the_full_report():
    """D-200: the full report shows the second model's opinion on an image or a recording, agreed or disputed."""
    chat = (HTML / "js" / "chat.js").read_text(encoding="utf-8")
    assert "function secondHTML(a)" in chat and "${secondHTML(a)}" in chat
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert '"html.second.disputed": "دو مدل اختلاف دارند: احتمال توهم"' in i18n


def test_the_chat_scrolls_inside_itself_and_the_report_opens_in_a_window():
    """D-201: the chat keeps its height and its log scrolls; the full report opens in a window over the page."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert '<dialog class="person-dialog report-dialog" id="chat-full"' in page and 'class="report-dialog-body"' in page
    chat = (HTML / "js" / "chat.js").read_text(encoding="utf-8")
    assert "full.showModal()" in chat and "scrollIntoView" not in chat and "log.scrollTop = log.scrollHeight" in chat
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".chat .chat-log { flex: 1 1 0; min-height: 0;" in css and ".report-dialog-body {" in css


def test_the_banner_has_a_second_lamp_for_the_online_models_and_the_new_description():
    """D-202: under the local models' lamp, a second one says whether the free online models answer; the banner's
    description says what is checked for text, images and recordings, in all seven languages."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert 'id="online-lamp"' in page and 'id="online-state"' in page and 'data-i18n="html.lead"' in page
    assert page.index('id="chip-lamp"') < page.index('id="online-lamp"')
    script = (HTML / "js" / "app.js").read_text(encoding="utf-8")
    assert "/api/online/status" in script and "html.online.on" in script
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.lead", "html.online.on", "html.online.partly", "html.online.off", "html.online.checking"):
        assert strings.count(f'"{key}"') == 7, key


def test_the_architecture_page_and_the_rails_online_lamp():
    """D-203: a rail button opens the Architecture page, which names its models, local or online (since D-265 in what
    runs in each part, under the map); the online lamp also stands in the rail under the local models' one; the home
    page fits the screen."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert 'href="/architecture" data-page="architecture"' in page and 'class="page" data-page="architecture"' in page
    assert page.count('id="arch-chain"') == 1
    assert page.index('id="rail-lamp"') < page.index('id="rail-online-lamp"')
    assert '"/architecture": "architecture"' in (HTML / "js" / "pages.js").read_text(encoding="utf-8")
    assert "rail-online-lamp" in (HTML / "js" / "app.js").read_text(encoding="utf-8")
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.ag.catalog", "html.ag.ch.hint", "html.ag.ch.part", "html.ag.ch.runs", "html.ag.ch.gives", "html.ag.ch.map"):
        assert strings.count(f'"{key}"') == 7, key
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert 'grid-template-rows: auto minmax(0, 1fr)' in css and "text-align: justify" in css


def test_three_lamps_soft_tabs_and_the_reliability_diagram():
    """D-204: a third lamp for the Guardian in the banner and the rail; the Model performance tabs change without the
    page dropping to the top (the new height is worked out, never measured by letting the page go short); Reliability
    has the previous site's reliability diagram."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert 'id="guard-lamp"' in page and 'id="rail-guard-lamp"' in page
    assert page.index('id="rail-online-lamp"') < page.index('id="rail-guard-lamp"')
    script = (HTML / "js" / "app.js").read_text(encoding="utf-8")
    assert "html.guard.ready" in script and "/api/health" in script and "/api/media/status" in script
    pages = (HTML / "js" / "pages.js").read_text(encoding="utf-8")
    assert "from - shownHeight + next.offsetHeight" in pages and 'page.style.minHeight = ""' in pages
    about = (HTML / "js" / "credits.js").read_text(encoding="utf-8")  # the diagram moved to the About page (D-304)
    assert "calib.aria" in about and "card.calib1" in about
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.guard.ready", "calib.point", "card.calib3"):
        assert strings.count(f'"{key}"') == 7, key


def test_a_reload_goes_home_and_the_lamps_are_level_with_the_description():
    """D-205: a reload anywhere opens the home page; the banner's three lamps share the description's row, as tall as
    its box, in three equal rows."""
    pages = (HTML / "js" / "pages.js").read_text(encoding="utf-8")
    assert '"reload"' in pages and 'history.replaceState(null, "", "/")' in pages
    assert pages.index('history.replaceState(null, "", "/")') < pages.index("show(location.pathname, { instant: true")
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".home-banner .status-stack { height: 100%; grid-template-rows: repeat(3, minmax(0, 1fr))" in css


def test_the_architecture_graph_shows_the_real_code_in_seven_languages():
    """D-206: every node of the code map names code that exists, the page's copy of that code is the code as it is now
    (run scripts/build_arch_source.py after changing a file it shows), and every node says what it does in all seven
    languages."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_arch_source", ROOT / "scripts" / "build_arch_source.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    assert (HTML / "js" / "arch-src.js").read_text(encoding="utf-8") == builder.build(), "run scripts/build_arch_source.py"
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    ids = re.findall(r'id: "([^"]+)"', data)
    assert len(ids) == len(set(ids)) >= 90
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for node in ids:
        assert strings.count(f'"html.ag.{node}"') == 7, node
    page = (HTML / "index.html").read_text(encoding="utf-8")
    order = [page.index(f'<script src="/js/{name}') for name in ("arch-data.js", "arch-src.js", "arch-graph.js")]
    assert 'id="arch-graphs"' in page and order == sorted(order)


def test_the_code_map_comes_first_and_every_row_of_what_runs_opens_real_code():
    """D-207, D-265: on the Architecture page the code map comes right after the banner and what runs in each part
    follows it, as the Guardian's report draws its chain: the map's six parts, every module each holds on the map and
    the models used as they are inside them; every row names a node of the map, and its code (or its functions') is
    code the page carries."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    arch = page[page.index('data-page="architecture"'):page.index('data-page="team" hidden')]
    assert arch.index('id="arch-graphs"') < arch.index('id="arch-chain"') < arch.index('id="code-dialog"')
    assert 'class="arch-flow"' not in arch and 'class="arch-fn"' not in arch
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    graph = data[:data.index("window.TG_ARCH_CHAIN")]
    nodes = {}
    for line in graph.splitlines():
        found = re.search(r'\{ id: "([^"]+)"', line)
        if found and found.group(1) not in nodes:
            code = re.search(r'src: "([^"]+)"', line)
            nodes[found.group(1)] = code.group(1) if code else ""
    groups = dict(re.findall(r'\{ id: "([^"]+)", type: "leaf", group: "([^"]+)"', graph))
    chain = data[data.index("window.TG_ARCH_CHAIN"):]
    rows = re.findall(r'\{ node: "([^"]+)"', chain)
    assert len(rows) == len(set(rows)) >= 45
    shown = (HTML / "js" / "arch-src.js").read_text(encoding="utf-8")
    for row in rows:
        assert row in nodes, row
        codes = [nodes[row]] if nodes[row] else [nodes[leaf] for leaf, group in groups.items() if group == row and nodes[leaf]]
        assert codes and all(f'"{code}":' in shown for code in codes), row
    parts = re.findall(r'\{ key: "(\w+)".*?modules: \[([^\]]+)\]', data[data.index("window.TG_ARCH_PARTS"):data.index("window.TG_ARCH_FLOW")])
    assert len(parts) == 7
    for key, modules in parts:
        if key == "meta":
            continue
        block = chain[chain.index(f"  {key}: ["):]
        block = block[:block.index("  ],")]
        assert set(re.findall(r'"([^"]+)"', modules)) <= set(re.findall(r'\{ node: "([^"]+)"', block)), key


def test_each_input_goes_through_the_map_step_by_step():
    """D-306: under the list, each input's path names the map's own nodes in the order the code runs them, a step that
    hands the input over names another path, every arrow between the parts names the code that passes it on, and every
    word of the section is in the seven languages."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    arch = page[page.index('data-page="architecture"'):page.index('data-page="team" hidden')]
    assert arch.index('id="arch-chain"') < arch.index('id="arch-paths"') < arch.index('id="code-dialog"')
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    ids = set(re.findall(r'\{ id: "([^"]+)"', data[:data.index("window.TG_ARCH_CHAIN")]))
    paths = data[data.index("window.TG_ARCH_PATHS"):data.index("window.TG_ARCH_FLOWS")]
    keys = re.findall(r'\{ key: "(\w+)", api: "[^"]+", steps:', paths)
    assert keys == ["both", "docs", "online", "sound", "image", "check", "agent", "test"]
    for nodes in re.findall(r"nodes: \[([^\]]+)\]", paths):
        for node in re.findall(r'"([^"]+)"', nodes):
            assert node in ids, node
    assert set(re.findall(r'\{ path: "(\w+)" \}', paths)) <= set(keys)
    flows = data[data.index("window.TG_ARCH_FLOWS"):]
    code = dict(re.findall(r'(\w+): \{ (?:by|file): "([^"]+)" \}', flows))
    arrows = re.findall(r'\["(\w+)", "(\w+)"\]', data[data.index("window.TG_ARCH_FLOW ="):data.index("window.TG_ARCH_CHAIN")])
    assert len(arrows) == 13 and set(code) == {f"{a}_{b}" for a, b in arrows}
    for value in code.values():
        assert value in ids or (HTML / value).is_file(), value
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    words = ["paths.title", "paths.hint", "paths.inLabel", "paths.shownLabel", "paths.then", "flows.title", "flows.hint"]
    words += [f"paths.{k}.{w}" for k in keys for w in ("t", "in", "shown")]
    words += [f"paths.when.{w}" for w in set(re.findall(r'when: "(\w+)"', paths))] + [f"flows.{k}" for k in code]
    for word in words:
        assert strings.count(f'"html.ag.{word}"') == 7, word


def test_a_node_opens_the_code_window_and_the_page_behind_it_is_locked():
    """D-208: a node of the code map opens the same window as the stages' buttons (no side panel), with its role, what
    it does, its inputs and outputs and its whole code; while any window is open the page behind it does not scroll."""
    script = (HTML / "js" / "arch-graph.js").read_text(encoding="utf-8")
    assert "ag-panel" not in script and "showNode(n," in script
    page = (HTML / "index.html").read_text(encoding="utf-8")
    for part in ("code-dialog-role", "code-dialog-desc", "code-dialog-io", "data-in", "data-out"):
        assert part in page[page.index('id="code-dialog"'):], part
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert "html:has(dialog[open]) { overflow: hidden;" in css


def test_the_site_tour_walks_the_site_its_brain_and_every_page():
    """D-209, D-211, D-240, D-268; D-315, D-317: one button in the rail starts the tour; it walks every part of the site
    in the owner's order: the home page with the rail second, Model performance, the brain on the Architecture page (the
    map, each of its parts and its own part, What runs in each part, How each input goes through), Team, About (each of
    its tabs), Contact, the tour itself and the languages last. Each step's words are named (html.tour.<id>) or are the
    site's own words for that part, in seven languages, so a step can be taken out alone. D-354: the fifteen steps the
    owner recorded for the laptop's tour (D-275) have their recordings' words and its placements: the site's name lit in
    the first, the map with the card at its left, the input and evidence rows of the list under the map (the evidence
    with the card above), and Team's card where it covers no face."""
    script = (HTML / "js" / "ui.js").read_text(encoding="utf-8")
    tour = script[script.index("const STEPS = ["):script.index("].map((step) =>")]
    rows = [line for line in tour.splitlines() if 'id: "' in line]
    urls = [re.search(r'url: "([^"]+)"', r).group(1) for r in rows]
    # D-358: the Improvement page, under the languages in the rail, comes after them.
    pages = ["/", "/models", "/architecture", "/team", "/about", "/contact", "/improve"]
    assert urls == sorted(urls, key=pages.index) and set(urls) == set(pages)
    ids = [re.search(r'id: "(\w+)"', r).group(1) for r in rows]
    assert len(ids) == len(set(ids)) and ids[:2] == ["welcome", "rail"] and ids[-3:] == ["tour", "languages", "improve"]
    # D-354: the owner took the second map step (flow) out, and moved Evidence and Detection after the list.
    assert re.findall(r'graph: "([a-z]+)"', tour) == ["map", "verdict", "online", "answers", "meta", "detect"]
    assert tour.count('side: "left"') == 1 and tour.count('side: "top"') == 1 and tour.count("clear: ") == 1
    assert tour.count("lift: true") == 1 and tour.count("#arch-chain .ch-group") == 2
    for part in ("function sideFit(", "function topFit(", "function clearFit(", "function zoomOf(",
                 "window.scrollTo({ top: window.scrollY + by"):
        assert part in script, part
    # D-354: the owner took the step on the whole list (#arch-chain) out; its parts' rows are still steps.
    assert {"#arch-paths", "#panel-fool"} <= set(re.findall(r'target: "([^"]+)"', tour))
    assert "#arch-chain" not in set(re.findall(r'target: "([^"]+)"', tour))
    tabs = re.findall(r'tab: "([\w-]+)"', tour)
    about = re.findall(r'id="(tab-(?:progress|ab-[a-z]+))"', (HTML / "index.html").read_text(encoding="utf-8"))
    assert all(t in tabs for t in about), [t for t in about if t not in tabs]  # every About tab has its step
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert page.count('data-tour="site"') == 1 and 'data-tour="play"' not in page and 'id="tour-menu"' not in page
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for row, name in zip(rows, ids):
        for part, field in (("t", "title"), ("b", "body")):
            key = re.search(rf'{field}: "([\w.]+)"', row)
            key = key.group(1) if key else f"html.tour.{name}.{part}"
            assert strings.count(f'"{key}"') == 7, (name, key)
    named = set(re.findall(r'"html\.tour\.(\w+)\.[tb]"', strings))
    assert named <= set(ids), named - set(ids)  # no words left for a step there is not
    assert not re.search(r'"html\.tour\.s\d+\.', strings)  # the numbered words are gone


def test_the_activity_log_button_window_and_the_site_records():
    """D-210: the activity log's button and window come from js/activity.js, loaded right after ui.js (it needs the
    languages); the site records pages, tabs, questions, answers, files, reports, code opened, the tour, the language
    and the lamps; the window's words are in seven languages."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert page.index('src="/js/ui.js') < page.index('src="/js/activity.js') < page.index('src="/js/pages.js')
    script = (HTML / "js" / "activity.js").read_text(encoding="utf-8")
    for part in ("/api/activity?after=", "/api/activity/history", "window.TGLog"):
        assert part in script, part
    # D-254: every page load starts the log afresh (nothing kept in the browser, the engine's rows since the page was
    # opened), the first tab shows the page's rows and the engine's together, and downloads hold what is shown.
    assert "localStorage.removeItem(STORE)" in script and "localStorage.setItem" not in script and "/api/activity/download" not in script
    assert "const together = ()" in script and "table(together())" in script and "if (!marked) { marked = true; return; }" in script
    app = (ROOT / "src" / "truth_guardian" / "web" / "app.py").read_text(encoding="utf-8")
    # The Guardian's steps reach the log during an answer: the documents', the online one and both at once (D-341).
    assert "class Watched:" in app and app.count("Watched(emit)") == 3
    hooks = {"pages.js": '"page", "open"', "chat.js": '"chat", "ask"', "arch-graph.js": '"code opened"', "ui.js": '"tour"', "app.js": '"lamp"'}
    for name, hook in hooks.items():
        assert hook in (HTML / "js" / name).read_text(encoding="utf-8"), name
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.log.title", "html.log.tab.engine", "html.log.tab.history", "html.log.csv", "html.log.empty.site", "html.log.guardian"):
        assert strings.count(f'"{key}"') == 7, key


def test_the_activity_log_button_moves_off_the_rail_on_right_to_left_pages():
    """D-212: in Persian and Arabic the rail is on the right, so the log's button goes to the bottom left and its count
    to its other side."""
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ':root[dir="rtl"] .log-fab { right: auto; left: 22px; }' in css
    assert ':root[dir="rtl"] .log-fab-n { right: auto; left: -4px; }' in css


def test_the_full_report_draws_the_claim_map_and_its_claims_open_the_claim():
    """D-226: js/claimmap.js, loaded before report.js, draws every claim, the evidence it rests on and its source as
    three columns joined by lines of the claim's verdict colour; a claim on the map opens it like the answer's words do;
    a recomputed calculation is listed under its claim; the map's words are in seven languages."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert page.index('src="/js/claimmap.js') < page.index('src="/js/report.js')
    script = (HTML / "js" / "claimmap.js").read_text(encoding="utf-8")
    for part in ("window.TGClaimMap", 'role="button"', "data-claim", "html.map.title", "evidence?.text", "document_id"):
        assert part in script, part
    report = (HTML / "js" / "report.js").read_text(encoding="utf-8")
    assert "TGClaimMap.html(r, selected, mapWidth)" in report and "TGClaimMap.wire(" in report and '"html.r.calc"' in report
    assert "ResizeObserver" in report and report.index('<div class="rp-row">${verdictHTML(r)}${sideHTML(r)}</div>') < report.index('<div class="rp-main">')  # drawn at its width; the small cards are one row over it (D-437)
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".tgd-view { " in (HTML / "css" / "diagram.css").read_text(encoding="utf-8") and ".rp-row > .rp-card { flex: 1 1 250px;" in css
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("title", "claims", "evidence", "sources", "source", "unknown", "none", "hint"):
        assert strings.count(f'"html.map.{key}"') == 7, key
    assert strings.count('"html.r.calc"') == 7 and '"html.map.title": "TG_CLAIMMAP · نقشهٔ ادعاها: هر ادعا، شاهدی که بر آن تکیه دارد و منبع آن"' in strings


def test_fool_the_guardian_has_the_liars_turn_and_the_duels_score():
    """D-227: Fool the Guardian lets the Liar (the local model, liar.py) tell a lie and checks it with its lie_id, so the
    round is kept; the duel's score is read from the server; an answer edited after the Liar wrote it is not its round;
    the Liar's words are in seven languages."""
    script = (HTML / "js" / "fool.js").read_text(encoding="utf-8")
    for part in ('"/api/liar/lie"', '"/api/liar/score"', '"/api/ask/generators"', "lie_id: lieId", 'data-act="liar"', "liar.lie.answer === text"):
        assert part in script, part
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".btn-primary.liar-btn {" in css and ".score > .duel {" in css
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("btn", "writing", "trying", "told", "off", "lead", "guardian", "partly", "liar", "duel", "kind.number", "kind.entity",
                "kind.reversal", "kind.relation", "kind.detail", "kind.scope"):
        assert strings.count(f'"html.liar.{key}"') == 7, key
    assert '"html.liar.btn": "نوبت TG_LIAR"' in strings  # the Liar by its TG name (D-278)


def test_the_answer_underlines_the_suspect_words_apart_from_the_claims_colours():
    """D-228: the report's suspect words (the exact-word detector's words on their own) are underlined in the answer,
    inside and outside the claims, with a legend entry and a note that they do not change the verdict, in seven
    languages."""
    report = (HTML / "js" / "report.js").read_text(encoding="utf-8")
    for part in ("function withSuspects(", "answerHTML(a.text, r.claims, selected, r.suspect_words)", "legend(r.suspect_words)", "suspectNote(r.suspect_words)", 'class="suspect"'):
        assert part in report, part
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".suspect { text-decoration: underline wavy" in css
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.r.suspect", "html.r.suspectNote", "html.r.suspectTip"):
        assert strings.count(f'"{key}"') == 7, key
    assert '"html.r.suspect": "کلمه‌های مشکوک"' in strings


def test_the_architecture_shows_the_models_the_team_trained():
    """D-240: the Architecture page follows the trained models. A fourth graph gathers them as web/lineup.py loads them
    (P1 to P7 but P5, which is not connected, and M1, M2), each module with its real code; in every graph a node a
    trained model runs is tagged with its name in gold, the Guardian's with P1, P2, P3, P4, P6 and P7 and the readers'
    with M1 and M2; the stages name M1 and M2 instead of the readers they replaced, and their code buttons open the new
    models' code; every new word is in seven languages."""
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    order = ("guardian", "answers", "readers", "trained", "meta")
    cuts = [data.index(f"\n  {name}: {{") for name in order] + [len(data)]
    assert cuts == sorted(cuts)
    graphs = {name: data[cuts[i]:cuts[i + 1]] for i, name in enumerate(order)}
    tags = {name: set(re.findall(r'model: "(TG\w+)"', block)) for name, block in graphs.items()}
    # By their TG names since D-278 (P1 to P7, M1 and M2 in the earlier rows).
    assert tags["trained"] == {"TG1", "TG2", "TG3", "TG4", "TG6", "TG7", "TG_AUDIO", "TG_IMAGE"}
    # D-290: the fusion model, the multilingual one and the tracer carry their own TG names; TG2 is the Persian
    # detector's, in Detection, no longer on pipeline.analyze_persian too.
    assert tags["guardian"] == {"TG1", "TG3", "TG4", "TG6", "TG7", "TG_FUSION", "TG_FUSION_MULTI", "TG_TRACER"} and tags["readers"] == {"TG_AUDIO", "TG_IMAGE"} and tags["answers"] == {"TG_IMAGE"}
    assert 'src: "web/lineup.py:parts"' in graphs["trained"] and "TG5" not in re.sub(r"//.*", "", graphs["trained"])
    for src in ("signals.py:p3", "signals.py:p4", "models.py:p3_risk", "models.py:p4_tokens", "shortanswer.py:risk", "errortype.py:kinds",
                "persian.py:rows", "detector.py:Detector", "media/speech.py:transcribe", "media/vision.py:describe"):
        assert f'src: "{src}"' in data, src
    script = (HTML / "js" / "arch-graph.js").read_text(encoding="utf-8")
    for part in ("modelsOf(", "function tags(", '"ag-tag"', "ag-dot trained", '"html.ag.trained"'):
        assert part in script, part
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    for part in (".ag-node.trained {", ".ag-tag {", ".ag-dot.trained {", ".ch-item.kind-trained {"):
        assert part in css, part
    page = (HTML / "index.html").read_text(encoding="utf-8")
    arch = page[page.index('data-page="architecture"'):page.index('data-page="team" hidden')]
    assert 'id="arch-graphs"' in arch and 'data-i18n="html.arch.trained"' in arch and "Whisper Small" not in arch
    # Since D-265 each trained model is a gold row of what runs in its part, tagged with its name; P5 too (D-266: the
    # owner keeps it gold, the team's trained P5 is to be connected).
    chain = data[data.index("window.TG_ARCH_CHAIN"):]
    # Since D-278 every model the team made is tagged with its TG name, TG_FUSION, TG_FUSION_MULTI and TG_TRACER too.
    tagged = dict(re.findall(r'tag: "(TG\w+)", kind: "(\w+)"', chain))
    assert set(tagged) == {"TG1", "TG2", "TG3", "TG4", "TG5", "TG6", "TG7", "TG_AUDIO", "TG_IMAGE", "TG_FUSION", "TG_FUSION_MULTI", "TG_TRACER"}
    assert set(tagged.values()) == {"trained"}
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.ag.tab.trained", "html.ag.t.trained", "html.ag.s.trained", "html.ag.trained", "html.arch.trained"):
        assert strings.count(f'"{key}"') == 7, key
    assert '"html.ag.tab.trained": "مدل‌های آموزش‌دیده"' in strings
    shown = [line for line in strings.splitlines() if line.lstrip().startswith(('"html.ag.', '"html.arch.', '"html.tour.'))]
    assert not [line for line in shown if "Whisper Small" in line]


def test_the_code_window_scrolls_alone_its_code_coloured_and_the_stages_are_small_cards():
    """D-242: while the code window is open the wheel moves only the window, over its code too and over the dimmed page
    around it, and the page behind stays locked until the X, Escape or a click outside closes it; the code is coloured
    as code editors colour it (VS Code's Dark+), Python or JavaScript, its lines numbered; each of the six stages is a row
    of small cards, one per model or part, each saying how it works in seven languages and opening its code."""
    script = (HTML / "js" / "arch-graph.js").read_text(encoding="utf-8")
    for part in ('dialog.addEventListener("wheel"', "{ passive: false }", "body.scrollTop += e.deltaY * unit", "function tokens(",
                 "function colorize(", 'q("code").innerHTML = colorize(', ": codeOf(n), langOf(src));", "if (e.target === dialog) closeCode();"):
        assert part in script, part
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert "html:has(dialog[open]) { overflow: hidden;" in css and ".code-dialog .ag-code { overscroll-behavior: auto;" in css
    for token, colour in (("kw", "#569cd6"), ("ctrl", "#c586c0"), ("str", "#ce9178"), ("com", "#6a9955"), ("num", "#b5cea8"),
                          ("fn", "#dcdcaa"), ("cls", "#4ec9b0"), ("var", "#9cdcfe")):
        assert re.search(rf"\.tok-{token}\b[^{{]*\{{ color: {colour};", css), token
    assert ".code-line::before { counter-increment: line;" in css and ".ch-group {" in css and ".ch-item {" in css
    # Since D-265 what runs in each part replaces the stages' cards: each row is trained, online, used as it is or the
    # team's code, and the words its code window opens with are in seven languages.
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    chain = data[data.index("window.TG_ARCH_CHAIN"):]
    assert set(re.findall(r'kind: "(\w+)"', chain)) == {"trained", "online", "used"}
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in set(re.findall(r'"(html\.arch\.p\.\w+)"', chain)) | {"html.ag.ch.used", "html.ag.ch.code"}:
        assert strings.count(f'"{key}"') == 7, key
    assert strings.count('"html.ag.x_colors"') == 7 and '"html.ag.ch.code": "کد خود تیم"' in strings
    assert '"html.arch.s1.t"' not in strings and '"html.arch.p.online"' not in strings


def test_a_main_part_rings_a_bright_beep_and_an_opened_part_a_soft_low_note():
    """D-243: a click on one of the site's main parts (the rail) rings a bright beep, a click that opens a part inside
    a page (a tab, a graph, a node, a code button, a card, a menu, the log) a soft, low note; both made by Web Audio
    from sine partials that fade like a bell, no sound file; only a person's own clicks ring."""
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert page.index('src="/js/ui.js') < page.index('src="/js/sound.js') < page.index('src="/js/activity.js')
    script = (HTML / "js" / "sound.js").read_text(encoding="utf-8")
    for part in ("window.AudioContext", "createOscillator", "exponentialRampToValueAtTime", 'document.addEventListener("click"',
                 "if (!e.isTrusted) return;", ".rail-btn:not(.rail-lamp)", '[role="tab"]', ".ag-node", ".ch-item", ".person-card",
                 ".log-fab"):
        assert part in script, part
    main = re.search(r"main: \(\) => ring\(([\d.]+),", script)
    soft = re.search(r"open: \(\) => ring\(([\d.]+),", script)
    assert main and soft and float(main.group(1)) > 1000 > 300 > float(soft.group(1))
    # The clicks have no sound file; the one kind of sound file is the tour's recorded voice, in its own folder (D-275,
    # D-354).
    sounds = [p for pattern in ("*.mp3", "*.wav", "*.ogg") for p in HTML.rglob(pattern)]
    assert all(p.parent == HTML / "tour" and p.suffix == ".mp3" for p in sounds), sounds


def test_the_map_has_the_guardian_in_the_centre_and_six_parts_named_by_what_they_do():
    """D-257: one upright map instead of four graphs and their buttons: the Guardian's shield in the centre, six parts
    around it named by what the Guardian does (so they stay when the team's models become one model), each made of
    nodes the code map has, opening forward to its modules and functions; the map's words are in seven languages and
    no line of text or button stands above it."""
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    parts = data[data.index("window.TG_ARCH_PARTS = ["):data.index("window.TG_ARCH_FLOW")]
    keys = re.findall(r'key: "([a-z]+)"', parts)
    assert keys == ["input", "evidence", "detect", "verdict", "online", "answers", "meta"]
    ids = set(re.findall(r'id: "([^"]+)"', data))
    for modules in re.findall(r"modules: \[([^\]]+)\]", parts):
        for module in re.findall(r'"([^"]+)"', modules):
            assert module in ids, module
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in keys:
        for end in ("t", "s"):
            assert strings.count(f'"html.ag.part.{key}.{end}"') == 7, (key, end)
    detect = re.search(r'key: "detect".*?modules: \[([^\]]+)\]', parts).group(1)
    for module in re.findall(r'"([^"]+)"', detect):
        assert strings.count(f'"html.ag.skill.{module}"') == 7, module
    for key in ("html.ag.map.t", "html.ag.map.s", "html.ag.back", "html.ag.metaBtn", "html.ag.hintMap", "html.ag.hintPart", "html.ag.count"):
        assert strings.count(f'"{key}"') == 7, key
    script = (HTML / "js" / "arch-graph.js").read_text(encoding="utf-8")
    for part in ("function shield(", "function zoomTo(", "function back(", "function openMeta(", "window.TGArchMap", "showNode(n,"):
        assert part in script, part
    page = (HTML / "index.html").read_text(encoding="utf-8")
    section = page[page.index('class="card section ag-section"'):page.index('id="arch-graphs"')]
    assert "ag-tabs" not in section and "html.ag.lead" not in section


def test_the_about_page_tells_the_chat_fool_the_guardian_and_the_rules_as_they_are_today():
    """D-344: the About page says what D-337, D-338, D-340, D-341 and D-342 changed. Fool the Guardian's suite is the one
    measured today (eval/results/fool_suite_today.json: the answers measured and those refused), with twenty tricks and
    the duel's score from each start; the chat asks online and the Guardian at once and names its files; mismatch.py is
    among the rules. Each text in the seven languages."""
    import json

    suite = json.loads((ROOT / "eval" / "results" / "fool_suite_today.json").read_text(encoding="utf-8"))
    total = suite["answers"] + len(suite["refused"])
    assert len(suite["by_edit"]) == 20
    credits = (HTML / "js" / "credits.js").read_text(encoding="utf-8")
    assert f'use: "fool", size: [["{total:,}", "answers"]]' in credits
    about = (HTML / "js" / "about.js").read_text(encoding="utf-8")
    fool = about[about.index("    m4: {"):about.index("    m5: {")]
    for needed in (f"{total:,} answers", f"{suite['answers']:,} measured", "20 tricks", "from 0 for 0 each time the app starts"):
        assert needed in fool, needed
    chat = about[about.index("    m6: {"):about.index("    m7: {")]
    code = re.search(r'\["code", "([^"]+)"\]', chat).group(1).split(" · ")
    assert {"rag/both.py", "rag/encyclopedia.py", "rag/selfname.py", "rag/free.py"} <= set(code)
    for name in code:
        assert (ROOT / "src" / "truth_guardian" / name).exists() or (HTML / name).exists(), name
    assert "hold none" not in chat

    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")

    def values(key):
        return re.findall(rf'^  "{re.escape(key)}": "(.*)",$', strings, re.M)

    for key in ("html.ch.m6.b", "html.chx.m6", "html.runs.o.b", "html.gd.online", "html.gd.m6", "html.chx.m4",
                "about.s4.sub", "html.gd.s4"):
        assert len(values(key)) == 7, key
    for key in ("html.ch.m6.b", "html.chx.m6", "html.runs.o.b", "html.gd.online", "html.gd.m6"):
        english = values(key)[0]
        assert "hold no answer" not in english and "no answer in them" not in english, key
        assert "at once" in english or "at the same time" in english, key
    assert all("both.py" in text for text in values("html.gd.online"))
    assert all("761" in text or "۷۶۱" in text for text in values("html.chx.m4"))
    assert all("mismatch.py" in text for text in values("html.gd.s4"))
    assert "a source's detail changed or two of its values exchanged" in values("about.s4.sub")[0]


def test_the_architecture_map_shows_the_chat_asking_both_the_encyclopedia_and_the_name_record():
    """D-347: the Architecture page says what the About page says since D-344. The map has both.py (asked online and of
    the Guardian at once, D-341), the offline encyclopedia among the evidence and the name record (D-340); the arrows
    send the chat's question online at the same time and no longer only after the verdict; a path walks a chat question
    through both sides; the list carries Fool the Guardian's suite as measured today and the duel from 0; each text is in
    the seven languages."""
    import json

    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    graph = data[:data.index("window.TG_ARCH_CHAIN")]
    for node in ("a_both", "a_askb", "a_attach", "a_query", "a_docsrc", "a_comp", "a_models", "e_ency", "e_wiki",
                 "e_look", "e_near", "o_asks", "o_record", "a_me"):
        assert f'{{ id: "{node}"' in graph, node
    parts = data[data.index("window.TG_ARCH_PARTS"):data.index("window.TG_ARCH_FLOW =")]
    answers = parts[parts.index('{ key: "answers"'):]
    assert 'src: "rag/both.py:ask_both"' in answers.splitlines()[0] and 'modules: ["a_both"' in answers.splitlines()[0]
    assert '"e_ency"' in parts[parts.index('{ key: "evidence"'):].splitlines()[0]
    flow = data[data.index("window.TG_ARCH_FLOW ="):data.index("window.TG_ARCH_CHAIN")]
    assert '["online", "evidence"]' in flow and '["evidence", "online"]' in flow and '["verdict", "online"]' not in flow
    paths = data[data.index("window.TG_ARCH_PATHS"):data.index("window.TG_ARCH_FLOWS")]
    both = paths[paths.index('{ key: "both"'):paths.index('{ key: "docs"')]
    assert "POST /api/ask/both" in both and '{ path: "check", when: "online" }' in both
    for node in ("o_asks", "a_attach", "a_query", "e_look", "a_af", "a_comp", "a_models", "r_keep"):
        assert f'"{node}"' in both, node
    app = (ROOT / "src" / "truth_guardian" / "web" / "app.py").read_text(encoding="utf-8")
    assert '@app.post("/api/ask/both")' in app
    # The steps in the order the code runs them: app.py keeps the turn before a grounded online answer; the free model's
    # answer is read for the person's words before its self-name check; a recording is stored before a second listener
    # hears it; a second vision model looks before the OCR reading checks the sentences; the claim's explanation is
    # written in the report; TG1 runs beside TG3 over short sources and after the score when TG4 read the answer; no
    # fusion model reads the NLI rows.
    route = app[app.index('@app.post("/api/ask/both")'):app.index('@app.get("/api/memory")')]
    assert route.index("keep_turn(") < route.index("learned.keep(")

    def steps(key):
        block = paths[paths.index(f'{{ key: "{key}"'):]
        return re.findall(r"\{ (?:nodes: \[([^\]]+)\]|path: \"(\w+)\")", block[:block.index("  ] },")])

    def at(key, node):
        return next(i for i, (nodes, path) in enumerate(steps(key)) if f'"{node}"' in nodes or path == node)

    for key in ("both", "online"):
        assert at(key, "r_mem") < at(key, "r_keep") and at(key, "r_said") <= at(key, "o_check") < at(key, "a_wd"), key
    assert at("online", "r_online") < at("online", "r_context") < at("online", "a_genf") < at("online", "r_again") < at("online", "r_said")
    assert at("sound", "a_library") < at("sound", "a_hear") < at("sound", "docs")
    assert at("image", "docs") < at("image", "a_look") < at("image", "a_cs") < at("image", "a_agree")
    assert at("check", "g_bm25") <= at("check", "g_rrf") and at("check", "g_build") < at("check", "g_expl")
    assert [i for i, (nodes, _) in enumerate(steps("check")) if '"g_detsig"' in nodes] == [at("check", "g_p4") + 1, at("check", "t_p6risk") + 1]
    assert '"d_nlirows"' not in paths
    for manifest in (ROOT / "models" / "fusion").glob("*/manifest.json"):
        assert not {"nli", "nli_large"} & set(json.loads(manifest.read_text(encoding="utf-8"))["signals"]), manifest
    code = (ROOT / "src" / "truth_guardian" / "rag" / "both.py").read_text(encoding="utf-8")
    for name in ("ask_both", "english_query", "look_up", "nearest", "document_sources", "attached_of", "compare", "models_of"):
        assert f"def {name}(" in code, name

    suite = json.loads((ROOT / "eval" / "results" / "fool_suite_today.json").read_text(encoding="utf-8"))
    total = suite["answers"] + len(suite["refused"])
    chain = data[data.index("window.TG_ARCH_CHAIN"):data.index("window.TG_ARCH_PATHS")]
    test_row = next(line for line in chain.splitlines() if '{ node: "v_test"' in line)
    edits = total - suite["controls"]
    for needed in (f"{total} answers", f"{edits} with one lie", f"{suite['controls']} left", f"{suite['answers']} measured",
                   "twenty tricks", "0 for 0"):
        assert needed in test_row, needed
    assert '{ node: "a_both"' in chain and '{ node: "e_ency"' in chain
    about = (HTML / "js" / "about.js").read_text(encoding="utf-8")
    assert re.search(r'm6: \["answers", \["a_both"', about)

    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")

    def values(key):
        return re.findall(rf'^  "{re.escape(key)}": "(.*)",$', strings, re.M)

    assert not values("html.ag.flows.verdict_online")
    for key in ("html.ag.part.online.s", "html.ag.part.answers.s", "html.ag.a_free", "html.ag.flows.answers_online",
                "html.ag.paths.when.online", "html.ag.a_askb"):
        english = values(key)[0]
        assert "at once" in english or "at the same time" in english, key
        assert "hold no answer" not in english and "no answer in them" not in english, key
    for key in ("html.ag.a_both", "html.ag.e_ency", "html.ag.o_record", "html.ag.a_me", "html.ag.paths.both.t",
                "html.ag.paths.when.name", "html.ag.flows.online_evidence", "html.ag.flows.evidence_online"):
        assert len(values(key)) == 7, key
    assert "chosen" not in values("html.ag.paths.when.profile")[0]
    tricks = ("twenty", "عشرين", "二十", "vingt", "двадцати", "veinte", "بیست")
    assert all(word in text for word, text in zip(tricks, values("html.ag.v_perturb")))
    assert all(word in text for word, text in zip(tricks, values("html.ag.paths.test.in")))
    assert all("D-340" in text for text in values("html.ag.a_me"))


def test_a_step_that_hands_over_keeps_its_when_beside_its_button():
    """D-350: a step that hands the input to another path has its when beside its button, as a step of nodes has beside its
    nodes. Three children of a two-column grid had put the button in the number's column, a word on each line; each has
    its own column now (D-441), on a phone too."""
    script = (HTML / "js" / "arch-graph.js").read_text(encoding="utf-8")
    step = script[script.index('pa-handoff" : ""}'):]
    step = step[:step.index('"</li>"')]
    assert step.index('class="pa-no"') < step.index('class="pa-when"') < step.index('class="pa-go"')
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".pa-no { grid-column: 1;" in css and ".pa-when { grid-column: 3;" in css and ".pa-go { grid-column: 5 / -1;" in css
    assert ".pa-step > :is(.pa-when, .pa-go, .ch-item) { grid-column: 2 / -1 !important; }" in css


def test_a_new_check_clears_the_last_report_and_a_card_is_never_shown_from_a_kept_report():
    """D-351: Check an answer drops the last report the moment a check starts (only the new check's steps show), and
    a picked card is checked by the models, never shown from a report kept from an earlier check."""
    js = (HTML / "js" / "check.js").read_text(encoding="utf-8")
    run = js[js.index("async function run("):js.index("async function startHeal(")]
    assert run.index("view = null;") < run.index("check = { ...none(), running: true") < run.index("await stream(")
    pick = js[js.index("async function pick("):js.index("// ---- Files into sources")]
    assert "report" not in pick.split(") {", 1)[1] and "await run(input, input.exampleId ? e : null);" in pick
    assert 'class="ck-view${' not in js and "cached" not in js
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("analyze.previous", "analyze.readyMade"):
        assert key not in js and key not in i18n


def test_the_team_page_names_each_person_in_the_sites_language_and_keeps_the_rank_under_the_cover():
    """D-352: the five names on the Team page and in a person's introduction come from i18n (team.name.*), so they are
    written in the language the site is shown in, and the teacher's rank sits beside "Read more", lifted, so the cover
    strip's glass (D-294) never covers it."""
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")

    def values(key):
        return re.findall(rf'^  "{re.escape(key)}": "(.*)",$', strings, re.M)

    page = (HTML / "index.html").read_text(encoding="utf-8")
    pages = (HTML / "js" / "pages.js").read_text(encoding="utf-8")
    for key in ("hamed", "danial", "mojdeh", "sepehr", "majid"):
        names = values(f"team.name.{key}")
        assert len(names) == 7 and all(names), key
        # en, ar, zh, fr, ru, es, fa: the Latin name in English, French and Spanish, the others in their own script
        assert names[0] == names[3] == names[5], key
        assert len({names[0], names[1], names[2], names[4], names[6]}) == 5, key
        assert f'<span class="person-name" data-i18n="team.name.{key}">{names[0]}</span>' in page, key
        assert f'{key}: {{ name: "team.name.{key}",' in pages, key
    assert 'class="person-name" lang="en"' not in page and 'id="person-dialog-name" lang="en"' not in page
    assert "textContent = tr(p.name);" in pages
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".person-side { position: relative; display: grid; grid-auto-flow: column;" in css


def test_a_ready_run_takes_a_random_sample_into_its_box_and_checks_only_on_the_button():
    """D-386, the owner: the five fixed example buttons are gone; plain buttons (no cards) offer a few of TG-Agent dev's
    runs from a random place, a sample only fills the run box so a document can be added before the check, the policy
    sits by the button, and the dataset label shows beside the Guardian's word once the unchanged sample is checked."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert "data-example" not in agent and "/api/examples\")" not in agent and "<details class=\"own\"" not in agent
    assert "TGDeck" not in agent  # plain buttons, not the cards of Check an answer
    assert "loadSamples(-1);" in agent and "/api/examples/agents?start=${from}&count=${SAMPLES}" in agent
    take = agent[agent.index("async function takeSample("):agent.index("function runCustom(")]
    assert "custom = plainRun(" in take and "start(" not in take and "runCustom" not in take
    assert 'data-act="more-samples"' in agent and 'if (act === "more-samples") return loadSamples(' in agent
    ready = agent[agent.index("function readyHTML("):agent.index("// Under the lenient policy")]
    assert ready.index("${samplesHTML()}") < ready.index('id="agent-own"') < ready.index("${givenHTML()}") < ready.index("${policyChips()}") < ready.index('id="agent-run"')
    assert "inBox() ? sampleFrom : null" in agent and "run.sample ?" in agent and 'tr("agent.sample.note")' in agent
    for key in ("agent.runTitle", "agent.samples.lead", "agent.samples.count", "agent.samples.more", "agent.sample.note",
                "agent.sample.label", "agent.sample.kind.fabricated", "agent.sample.kind.tool", "agent.sample.kind.addition",
                "agent.sample.kind.clean"):
        assert i18n.count(f'"{key}":') == 7, key
    assert '"agent.pick":' not in i18n and '"agent.own":' not in i18n


def test_text_without_any_label_is_checked_as_the_agents_answer():
    """D-386, the owner: the run box refused text whose lines had no step label; with no label at all the whole text is
    the agent's answer, and the result says so. An answer with nothing to check it against is told to add a document."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert "const plain = !lines.some((raw) => kindOf(raw.trim()));" in agent
    assert 'if (plain) steps.push({ step: 1, kind: "answer"' in agent and 'tr("agent.own.unlabelled"' in agent
    assert "run.plain ?" in agent and 'tr("agent.own.asAnswer")' in agent and 'tr("agent.own.needsSource")' in agent
    # One step alone has no place where an error began, so the tracer's mark and card are left out.
    assert "suspected: run.plain || !originShown(" in agent and '${run.plain || !a ? "" : tracerHTML(a)' in agent
    assert 'class="btn-primary agent-reset"' in agent  # peach, to be seen
    for key in ("agent.own.asAnswer", "agent.own.needsSource"):
        assert i18n.count(f'"{key}":') == 7, key
    # A stop at the last step speaks of no steps after it, and the final answer's card names what it was checked against.
    assert 'stop === run.steps.length - 1 ? "agent.stoppedLast" : "agent.stoppedText"' in agent and "tr(finalTitle(run))" in agent
    for key in ("agent.stoppedLast", "agent.finalTitle", "agent.finalTitle.given", "agent.finalTitle.both"):
        assert i18n.count(f'"{key}":') == 7, key
    # A text for one thing exists in every language, so none of them shows the English one ("as 1 source").
    for key in ("analyze.goldSpans", "form.pages", "form.addedAs", "heal.roundTitle"):
        assert i18n.count(f'"{key}.one":') == i18n.count(f'"{key}.other":') == 7, key


def test_the_two_ways_of_checking_an_agent_say_whose_run_it_is():
    """D-386, the owner: "ready run" and "offline model" did not tell the two ways apart; their names say whose run it is,
    a line under each says what it does, and a lone answer checked there is pointed to Check an answer."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert '"agent.mode.ready": "Check another agent\'s run"' in i18n and '"agent.mode.live": "Run our agent live"' in i18n
    assert "tr(`${key}Note`)" in agent and 'tr("agent.own.toAnswer", { tab: tr("nav.analyze") })' in agent
    for key in ("agent.mode.readyNote", "agent.mode.liveNote", "agent.own.toAnswer"):
        assert i18n.count(f'"{key}":') == 7, key
    assert "Check a ready run" not in i18n and "Run with the offline model" not in i18n


def test_the_live_agent_is_given_the_file_added_with_or_without_a_task_and_says_how_much_it_read():
    """D-395: until then a task written beside a file went without it, so the agent found the file only by searching. The
    page now sends it each time, and says under the step and at the end of the run how many of its parts were read."""
    agent = (HTML / "js" / "agent.js").read_text(encoding="utf-8")
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    live = agent[agent.index("async function runLive("):agent.index("function reset(")]
    assert "const read = added();" in live and "documents: [...new Set(read.map((u) => u.id))]" in live
    assert "const coverageText = (c) => tr(`agent.coverage.${c.first}`" in agent
    assert agent.count("coverageText(") == 2 and "s.coverage ?" in agent and "(r.coverage || [])" in agent
    # A name in another script than the sentence's keeps its own order in it, as in the report's sources.
    assert "name: `\\u2068${c.document}\\u2069`" in agent
    # The ordinary way may have read other parts after the run: the note on unread parts is the run's own.
    assert "!fellBack && (r.coverage || []).some((c) => c.read < c.parts)" in agent
    # A file still being read in would be left out of the run, so the button waits for it.
    assert '!uploads.some((u) => u.state === "busy")' in agent
    for key in ("agent.coverage.all", "agent.coverage.nearest", "agent.coverage.beginning", "agent.coverage.note"):
        assert i18n.count(f'"{key}":') == 7, key
    assert "leave the task empty and run it to have the file read" not in i18n
    # The step that read a file holds up to about 8,600 characters; TG_TRACER gets them all.
    assert "s.observation.slice(0, 10000)" in agent


def test_evidence_has_its_own_box_and_card_and_a_source_its_name():
    """D-387: the evidence given with an answer has one optional box in both tabs, its card says what the sources hold of
    it and that it is not one of them, a claim shows more of what was read for it, and Check an agent shows the claim
    map with each source by its name ("Step 1 output", where it read "Source 1" or "step1")."""
    report, check, agent, claimmap, i18n = ((HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("report", "check", "agent", "claimmap", "i18n"))
    assert check.count('evidenceField("ck-evidence"') == 1 and agent.count('evidenceField("agent-evidence"') == 1
    form = check[check.index("function formHTML("):check.index("function goldHTML(")]
    assert form.index('id="ck-answer"') < form.index("evidenceField(") < form.index("ck-submit")
    ready = agent[agent.index("function readyHTML("):agent.index("// Under the lenient policy")]
    assert ready.index("${givenHTML()}") < ready.index("evidenceField(") < ready.index('id="agent-run"')
    assert 'type="file"' not in report  # no file button of its own
    assert 'evidence: "", task' in check and agent.count('evidence = "";') == 3  # empty at first, for another sample and on Reset
    assert "const canCheck = " in check and check.count("canCheck()") == 6 and "input.evidence.trim()" in check
    for key in ("form.evidence", "form.evidenceHelp", "form.evidencePlaceholder", "given.title", "given.note", "given.asSource", "given.quoted",
                "given.supported", "given.changed", "given.absent", "given.unread", "given.says", "given.left", "panels.alsoRead", "panels.inGiven",
                "panels.notInGiven", "stage.given", "agent.finalTitle.evidence", "html.map.step", "html.map.task", "html.map.given"):
        assert i18n.count(f'"{key}":') == 7, key
    assert "${givenHTML(r)}" in report and report.count("${givenHTML(r)}") == 2  # the full report and the compact one
    assert agent.count("{ compact: true, withMap: true, agent: true }") == 2
    assert 'kind === "step" ? "html.map.step"' in claimmap and " sourceName, " in claimmap and "panels.evidenceSource" not in report + i18n


def test_evidence_from_a_pdf_names_its_page_in_every_place():
    """D-396: the check pages keep where the pages of a PDF begin and send it with its text, and a source's name is
    followed by "page 7" in the report, in the live agent's citations and under a chat answer, in the seven languages."""
    report, check, agent, chat, claimmap, i18n = ((HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("report", "check", "agent", "chat", "claimmap", "i18n"))
    assert i18n.count('"ask.page":') == i18n.count('"ask.pages":') == 7 and len(set(re.findall(r'"ask\.pages": "(.*?)"', i18n))) == 6  # English and French write it alike
    assert all("sourcePages(kept)" in page and "read.starts" in page for page in (check, agent))
    for at_once in (("sources.splice(i, 1);", "names.splice(i, 1);", "pages.splice(i, 1);"),):
        assert all(check.count(words) == 1 for words in at_once)
    assert agent.count("givenPages = [null]") == 3 and "givenPages.splice(i, 1);" in agent
    assert all("pagesName([c.page])" in page for page in (agent, chat)) and "· p. $" not in chat
    assert report.count("placeName(") == 4 and "pagesName(pages)" in report


def test_a_check_always_ends_in_a_report_that_names_each_document():
    """D-388, the owner's rule: a file and a sample given together always bring a report. A document the check cannot read
    is named with its language, a run no tracer reads still shows its final answer's report (the page stayed empty), and
    an answer no check reads shows the light check; under the final answer each given document says whether it was read."""
    report, check, agent, chat, i18n = ((HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("report", "check", "agent", "chat", "i18n"))
    for key in ("left.out", "left.unknown", "left.answer", "agent.given.title", "agent.given.rests", "agent.given.none", "agent.given.left", "agent.notTraced"):
        assert i18n.count(f'"{key}":') == 7, key
    assert report.count("${leftOutHTML(r)}") == 2 and "if (!r && a.light)" in report  # the full report and the compact one
    assert "light: view.light, names:" in check and "light: run.light, names:" in agent
    ready = agent[agent.index("function readyHTML("):agent.index("// Under the lenient policy")]
    assert "${run ? `" in ready and "${a && run ? `" not in ready and "agent.notTraced" in ready and "${givenReadHTML()}" in ready
    assert "const REASON" in report and "const REASON" not in chat and "TGReport.lightList" in chat  # one light list, the chat's too
    assert '["judging", "done"].includes(reading?.state) ? ""' in agent  # no empty card once the run is read


def test_a_file_stays_beside_a_sample_and_its_line_is_always_shown():
    """D-392: on Check an answer a picked card took the place of the files added before it while the page still said they
    were added, and on Check an agent a run the Guardian stopped did not show what became of the documents given."""
    report, check, agent, i18n = ((HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("report", "check", "agent", "i18n"))
    pick = check[check.index("async function pick("):check.index("// ---- Files into sources")]
    assert "const files = input.sources.map(" in pick and "...kept.map((s) => s.text)]" in pick and "exampleId: kept.length ? null : e.id" in pick
    assert "if (!files.length) note = null;" in pick and "note = null; // it may tell of the file just taken out" in check
    assert "files: filesOf(view.input)" in check and "${filesHTML(r, a.files)}" in report and "scanNote, filesHTML," in report
    assert "window.TGReport.filesHTML(run.report" in agent and "halted && !finished && givenReadHTML()" in agent
    # D-393: a sentence that only shares a word with a file is not counted among those that rest on it.
    assert 'c.evidence?.document_id === id && c.evidence.rests !== false' in report


def test_what_tg4_reads_of_a_long_file_is_on_the_map():
    """D-393: the Architecture map, its paths and About's card on suspect parts tell that of sources longer than TG4 can
    hold it reads the sentences closest to the answer's."""
    js = {n: (HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("arch-data", "arch-src", "i18n")}
    assert '{ id: "t_p4reads"' in js["arch-data"] and "signals.py:p4_reads" in js["arch-src"] and js["i18n"].count('"html.ag.t_p4reads":') == 7
    assert '{ nodes: ["t_p4reads", "g_p4"], when: "p4" }' in js["arch-data"]
    for key in ("html.ag.g_p4", "html.ag.t_p4reads"):
        assert sum("D-393" in line for line in js["i18n"].splitlines() if f'"{key}":' in line) == 7
    assert sum("p4_reads" in line for line in js["i18n"].splitlines() if '"html.gd.d2":' in line) == 7
    measured = json.loads((ROOT / "eval" / "results" / "long_file_20261212.json").read_text(encoding="utf-8"))["summary"]
    let = {way: f"{100 - 100 * m['right_flagged'] / m['right_sentences']:.1f}%" for way, m in measured.items()}
    row = f'(RAGTruth dev; no file: {let["alone"]})", "{measured["alone"]["right_sentences"]}", "{let["with_file_before"]}", "{let["with_file_now"]}"]'
    assert row in (HTML / "js" / "credits.js").read_text(encoding="utf-8")
    assert f'{let["with_file_before"]} → {let["with_file_now"]}' in (ROOT / "README.md").read_text(encoding="utf-8")


def test_what_a_step_takes_from_a_long_document_is_on_the_map_with_its_measure():
    """D-394: the Architecture map and its agent path tell that a step takes from a document only what stands beside its
    words, About's Results and the README hold the measured stops, and the report's figures stay on one line."""
    js = {n: (HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("arch-data", "arch-src", "credits", "i18n")}
    assert '{ id: "g_beside"' in js["arch-data"] and "tracer.py:beside" in js["arch-src"] and '{ nodes: ["g_known", "g_beside"], when: "documents" }' in js["arch-data"]
    assert sum("D-394" in line for line in js["i18n"].splitlines() if '"html.ag.g_beside":' in line) == 7
    assert sum("long_file_20261212.json" in line for line in js["i18n"].splitlines() if '"html.ab.note.checks":' in line) == 7
    found = json.loads((ROOT / "eval" / "results" / "long_file_20261212.json").read_text(encoding="utf-8"))["guardian"]
    alone, before, now = (f"{100 * found[way]['wrong_stopped'] / found[way]['wrong_runs']:.1f}%" for way in ("alone", "with_file_before", "with_file_now"))
    assert f'(TG-Agent dev; no file: {alone})", "{found["alone"]["wrong_runs"]}", "{before}", "{now}"]' in js["credits"]
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert f"Guardian stops {found['with_file_now']['wrong_stopped']} of TG-Agent dev's 160 runs with a planted error, as many as with no file, where it had stopped {found['with_file_before']['wrong_stopped']}" in readme
    assert found["with_file_now"]["faithful_stopped"] == found["alone"]["faithful_stopped"] == found["outputs_held_in_the_file_now"]["faithful_stopped"]
    assert ".share-row .mono { flex: none; white-space: nowrap; }" in (HTML / "css" / "style.css").read_text(encoding="utf-8")


def test_the_number_of_another_page_is_told_with_its_measure():
    """D-399: About's Results and the README hold what was measured on the half of the answers kept aside, the note under
    the table names its file, and the two new steps stand on the path of a check."""
    js = {n: (HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("arch-data", "credits", "i18n")}
    assert '{ nodes: ["g_elsewhere", "g_feat", "g_ens", "g_platt", "g_whole"] }' in js["arch-data"]
    assert sum("numbers_20261213.json" in line for line in js["i18n"].splitlines() if '"html.ab.note.checks":' in line) == 7
    found = json.loads((ROOT / "eval" / "results" / "numbers_20261213.json").read_text(encoding="utf-8"))["report"]
    n = found["answers"]
    told = lambda way, kind, when: n - found[way][f"{kind}_number"][when]["grounded"]  # not shown as grounded
    share = lambda k: f"{100 * k / n:g}%"
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for way, words in (("one_sentence_beside_a_long_file", "One-sentence answers"), ("whole_answer_beside_a_long_file", "Whole answers")):
        before, now = (told(way, "wrong", when) for when in ("before", "now"))
        assert f'["{words} with a wrong number no longer shown as grounded, beside a long file that holds it elsewhere (RAGTruth dev)", "{n}", "{share(before)}", "{share(now)}"]' in js["credits"], way
        assert f"{before} → {now}" in readme, way


def test_tg5_below_its_line_is_never_shown_as_right():
    """D-392: below TG5's 50% line the page said "looks right" in green, also under a run the Guardian had stopped; more
    than half of the runs it put there on the locked test held a hallucination. It now says what its word is worth."""
    agent, i18n = ((HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("agent", "i18n"))
    assert "judgeRight" not in agent + i18n and "judgeChance" not in agent + i18n and '"contradicted" : "neutral"' in agent
    for key in ("agent.judgeSawNone", "agent.judgeScore", "agent.judgeNotProof", "agent.judgeStopStands", "agent.judgeNoDocuments"):
        assert i18n.count(f'"{key}":') == 7 and f'tr("{key}"' in agent or key == "agent.judgeSawNone" and f'"{key}"' in agent, key
    from truth_guardian.rag.agentjudge import LOCKED, serialize

    missed = LOCKED["hallucinated"] - LOCKED["caught"]
    under = missed + LOCKED["faithful"] - LOCKED["false_alarms"]
    assert (missed, under) == (138, 253) and missed / under > 0.5
    from truth_guardian.pipeline import make_sample

    run = [{"step": 1, "kind": "action", "content": "search", "observation": "Nothing."}, {"step": 2, "kind": "answer", "content": "It is 5."}]
    assert "A GIVEN DOCUMENT" not in serialize(make_sample("It is 5.", ["A GIVEN DOCUMENT"], "How many?", run))  # as the page says


def test_what_the_check_pages_gained_is_on_the_about_and_architecture_pages_with_its_measured_figures():
    """D-389: stages 1 and 2 of the check pages (D-386 to D-388) are told where the site tells of the Guardian: About's
    cards, Progress and Results, and the Architecture map, its list and its paths; every figure is the measured one."""
    js = {n: (HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("about", "arch-data", "arch-src", "credits", "i18n")}
    measured = json.loads((ROOT / "eval" / "results" / "checks_20261212.json").read_text(encoding="utf-8"))
    nodes = {"i_left": "language.py:readable_with", "e_read": "signals.py:sentences_read", "e_quoted": "evidence.py:quoted_from",
             "t_p7differs": "errortype.py:differs", "v_given": "report.py:given_report", "g_known": "tracer.py:given_to", "e_pages": "pages.py:pages_of",
             "g_elsewhere": "elsewhere.py:misplaced", "g_whole": "overrides.py:whole_answer"}
    for node, src in nodes.items():
        assert f'{{ id: "{node}"' in js["arch-data"] and f'src: "{src}"' in js["arch-data"], node
        assert src in js["arch-src"] and js["i18n"].count(f'"html.ag.{node}":') == 7, node
        assert f'"{node}"' in js["arch-data"][js["arch-data"].index("TG_ARCH_PATHS"):], node  # each is a step of a path
    for key in ("html.ab.rg.checks", "html.ab.note.checks", "html.ab.col.was", "html.ab.col.now",
                *(f"html.ag.paths.when.{w}" for w in ("left", "unread", "differs", "evidence", "file", "documents"))):
        assert js["i18n"].count(f'"{key}":') == 7, key

    def share(pair):
        return f"{int(1000 * pair[0] / pair[1] + 0.5) / 10:g}%"

    kind, shown, given, lang = (measured[k] for k in ("kind_of_error_short_sources", "source_sentence_shown", "evidence_given", "language"))
    table = js["credits"][js["credits"].index("const CHECKS = ["):js["credits"].index("const MEDIA = [")]
    rows = [[c.replace(".0%", "%") for c in re.findall(r'"([^"]*)"', line)[1:]] for line in table.splitlines()
            if line.startswith('    ["') and not any(w in line for w in ("file", "TG3", "TG6", "Live agent"))]  # a long file: the test of D-392; TG3: test_p3_signal.py; TG6: D-390's; the live agent: test_added_file.py
    english = [(d, d.get("answers", d.get("runs"))) for d in lang["full_english_check"].values()]
    told = lang["psiloqa_test_passages_told_right"]
    assert rows == [
        ["300", share((kind["right_before"], 1)), share((kind["right_after"], 1))],
        ["87", share(shown["before_one_sentence"]), share(shown["after_three_sentences"])],
        ["240", "–", share(given["first_draw_right"])], ["240", "–", share(given["second_draw_right"])],
        *([f"{n:,}", share((d["before"], n)), share((d["after"], n))] for d, n in english),
        *([n, share((told[k][0], 1)), share((told[k][1], 1))] for k, n in (("it", "98"), ("fr", "95"), ("de", "96")))]
    steps = {line["id"]: line["steps"][-1] for line in json.loads((ROOT / "eval" / "results" / "progress.json").read_text(encoding="utf-8"))["lines"] if "steps" in line}
    assert (steps["kindShort"]["before"], steps["kindShort"]["after"]) == (kind["right_before"], kind["right_after"])
    assert (steps["shown"]["before"], steps["shown"]["after"]) == tuple(round(shown[k][0] / shown[k][1], 3) for k in ("before_one_sentence", "after_three_sentences"))
    dev = lang["full_english_check"]["ragtruth_dev"]
    assert (steps["language"]["before"], steps["language"]["after"]) == (round(dev["before"] / dev["answers"], 3), dev["after"] / dev["answers"])


def test_a_scanned_pdf_is_told_while_it_is_read_after_it_and_under_its_report():
    """D-391: both check pages read a file through the route that tells each page of a scan, say which pages came from
    the text reader and which were hard to read, and name such a source under the report; the map shows the step."""
    js = {n: (HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("check", "agent", "chat", "report", "arch-data", "arch-src", "i18n")}
    for page in ("check", "agent"):
        assert 'stream("/api/documents/read"' in js[page] and 'fetch("/api/documents"' not in js[page], page
        assert 'tr("form.scan.progress"' in js[page] and "scanNote(file.name, read.scans)" in js[page], page
    assert js["report"].count("${scansHTML(a.names)}") == 2 and "scanNote," in js["report"]
    assert 'event.stage === "scan"' in js["chat"] and all('tr("form.scan.sources"' in js[page] for page in ("chat", "agent"))
    keys = ["form.scan.progress", "form.scan.read", "form.scan.unsure", "form.scan.unread", "form.scan.sources",
            "html.ag.paths.when.scan", "html.ag.m_pages", "html.ag.m_scan"]
    for key in keys:
        assert js["i18n"].count(f'"{key}":') == 7, key
    for node, src in {"m_pages": "media/scans.py:pictures", "m_scan": "media/scans.py:read", "m_rt": "media/ocr.py:read_image"}.items():
        assert f'{{ id: "{node}"' in js["arch-data"] and f'src: "{src}"' in js["arch-data"] and src in js["arch-src"], node
    assert '{ nodes: ["m_pages", "m_scan", "m_rt"], when: "scan" }' in js["arch-data"]
    told = next(line for line in js["arch-data"].splitlines() if '{ node: "m_ocr"' in line)
    measured = json.loads((ROOT / "eval" / "results" / "scans_20261212.json").read_text(encoding="utf-8"))["scans"]["scanner_200dpi"]
    for lang in measured.values():
        assert f"{100 * lang['words_right']:.1f}%" in told
    # About, Where it runs: the same figures, with the numbers read right
    credits = (HTML / "js" / "credits.js").read_text(encoding="utf-8")
    table = credits[credits.index("const SCANS = ["):credits.index("const TRIAGE = [")]
    rows = {tuple(re.findall(r'"([^"]*)"', line)[1:]) for line in table.splitlines() if line.startswith('    ["')}
    assert rows == {(str(x["pages"]), f"{100 * x['words_right']:g}%", f"{100 * x['numbers_right']:g}%") for x in measured.values()}
    for key in ("html.ab.here.scans", "html.ab.here.scansNote", "html.ab.col.pages", "html.ab.col.words", "html.ab.col.numbers"):
        assert js["i18n"].count(f'"{key}":') == 7 and f'tr("{key}")' in credits, key


def test_what_tg7_reads_of_a_long_file_is_told_with_its_measured_figures():
    """D-392: About's Results and its card on suspect parts, the Architecture map, its list and its paths, and the README
    tell that TG7 reads the closest sentences of a long file, with the figures of the measure on RAGTruth dev."""
    js = {n: (HTML / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("about", "arch-data", "arch-src", "credits", "i18n")}
    measured = json.loads((ROOT / "eval" / "results" / "error_types_long_20261212.json").read_text(encoding="utf-8"))
    pct = lambda x: f"{100 * x:.1f}%".replace(".0%", "%")
    for size in ("4,000", "8,000"):
        row = measured["dev"][f"file of {size}"]
        n, before, after = str(row["whole"]["sentences"]), row["whole"]["right"], row["1024"]["right"]
        assert f'"Kind of error beside a file of about {size} tokens, told right (TG7, RAGTruth dev)", "{n}", "{pct(before)}", "{pct(after)}"]' in js["credits"]
        assert f"{before:.3f} → {after:.3f}" in next(line for line in js["arch-data"].splitlines() if '{ node: "t_p7"' in line)
    seconds = [round(measured["check_seconds"]["check_an_answer"][k]) for k in ("whole", "nearest")]
    assert f'"1", "{seconds[0]}", "{seconds[1]}"]' in js["credits"] and f"{seconds[0]} s → {seconds[1]} s" in js["about"]
    assert f"from {seconds[0]} to {seconds[1]} seconds" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '{ id: "t_p7near"' in js["arch-data"] and "errortype.py:nearest" in js["arch-src"] and js["i18n"].count('"html.ag.t_p7near":') == 7
    assert '{ nodes: ["t_p7near", "t_p7kinds", "g_split"], when: "flagged" }' in js["arch-data"]


def test_a_healed_answer_with_words_put_in_is_not_called_grounded_but_asks_the_person_to_look():
    """D-413: of 38 healed answers the check then found grounded, six held a wrong word from the source. The page says
    whose eyes it needs, in place of "Grounded" and its grade; where words were only taken out the verdict stands."""
    check = (HTML / "js" / "check.js").read_text(encoding="utf-8")
    i18n = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    assert 'const toLook = (round) => round.put_in && round.report.verdict === "grounded";' in check
    assert 'toLook(r) ? `<b class="v-uncertain">${esc(tr("heal.look"))}</b>`' in check and 'r.report.card?.grade && !toLook(r)' in check
    assert 'toLook(shown) ? "heal.lookWhy" : shown.report.verdict !== "grounded" ? "heal.stopped" : null' in check
    for key in ("heal.look", "heal.lookWhy"):
        assert i18n.count(f'"{key}":') == 7, key
