"""The Improvement page (D-358): the improvement loop (the questions the library could not answer well, grouped, with
what to add or fix) and the knowledge's life (each document's state, its versions, and the files kept to be tried
again), shown in full to every visitor (D-449; until then in full on the computer the site runs on and as counts
elsewhere); its rail button under the languages, its
page in the Team page's colours, and its step at the end of the tour. Since D-361 it only shows, with no button: the
failed questions are asked again online by the bot of rag/requery.py (tests/test_requery.py), and a file that could not
be added is tried once more by itself."""

import base64
import json
import re
import threading
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from truth_guardian.rag import improve, memory as memories
from truth_guardian.rag.library import Library
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

from test_rag_library import fake_encode
from test_web_api import FakeEngine, events

HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"


def said(text: str, status: str = "checked", generator: str = "local", verdict=None, risk=None, citations=()) -> dict:
    """An answer as the page showed it."""
    return {"text": text, "status": status, "generator": generator, "report": NS(verdict=verdict, risk=risk) if verdict or risk else None,
            "citations": list(citations)}


def source(title: str, collection: str, stance: str = "supports") -> dict:
    return {"document": title, "place": "", "text": "a passage", "stance": stance, "collection": collection}


@pytest.fixture
def kept(tmp_path):
    memory = memories.open_memory(tmp_path, fake_encode)
    yield memory
    memory.close()


@pytest.fixture
def shelf(tmp_path):
    books = Library(tmp_path / "library.sqlite", fake_encode)
    yield books
    books.close()


def test_each_question_goes_on_the_list_its_answer_calls_for(kept):
    kinds = {}
    for question, answer in {
        "Nothing held it": said("", status="no_data", generator=None),
        "The documents held none": said("Not in them.", status="not_in_documents"),
        "Made up": said("It is 500 metres.", generator="free-online:groq/x", verdict="hallucinated", risk=0.9),
        "Risky": said("Perhaps.", verdict="uncertain", risk=0.7),
        "Only online": said("In 1889.", generator="free-online:groq/x", verdict="grounded", risk=0.1, citations=[source("Eiffel", "web")]),
        "Online from the library": said("In 1889.", generator="free-online:groq/x", verdict="grounded", risk=0.1, citations=[source("notes.txt", "mine")]),
        "Local and fine": said("In 1889.", verdict="grounded", risk=0.1, citations=[source("notes.txt", "mine")]),
        "Stopped": said("", status="stopped"),
    }.items():
        kinds[question] = improve.kind_of(kept.add(question, answer))
    assert kinds == {"Nothing held it": "unanswered", "The documents held none": "unanswered", "Made up": "flagged", "Risky": "flagged",
                     "Only online": "online", "Online from the library": None, "Local and fine": None, "Stopped": None}


def test_questions_alike_are_one_group_until_the_documents_answer_them(kept):
    for _ in range(3):
        kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    kept.add("How deep is the ocean", said("", status="no_data", generator=None))
    kept.add("When did the Berlin wall fall", said("", status="no_data", generator=None))
    # Answered from the person's documents since: that group leaves the list and is counted as answered.
    kept.add("When did the Berlin wall fall", said("In 1989.", verdict="grounded", risk=0.1, citations=[source("berlin.txt", "mine")]))
    ids, vectors = kept.asked()
    found = improve.questions(kept.turns(), ids, vectors)["unanswered"]
    assert [(g["question"], g["count"]) for g in found["groups"]] == [("How deep is the ocean", 1), ("Who built the Eiffel Tower", 3)]
    assert found["count"] == 2 and found["asked"] == 4 and found["answered"] == 1
    assert found["groups"][1]["ids"] == sorted(found["groups"][1]["ids"], reverse=True) and len(set(found["groups"][1]["ids"])) == 3
    assert improve.SAME == 0.95  # measured on the owner's memory (rag/improve.py)


def test_a_document_that_contradicts_a_grounded_answer_is_to_be_read_again(kept, shelf):
    shelf.add("prices.txt", b"The ticket costs 10 euros at the tower.")
    kept.add("How much is a ticket", said("It costs 29 euros.", generator="free-online:groq/x", verdict="grounded", risk=0.1,
                                          citations=[source("prices.txt", "mine", "contradicts"), source("Tickets", "web")]))
    kept.add("How tall is it", said("500 metres.", generator="free-online:groq/x", verdict="hallucinated", risk=0.9,
                                    citations=[source("prices.txt", "mine", "contradicts")]))
    found = improve.disagreeing(kept.turns(), shelf.documents())
    assert [(d["title"], d["count"], d["question"]) for d in found] == [("prices.txt", 1, "How much is a ticket")]
    assert found[0]["document_id"] == shelf.documents()[0].id


def test_each_document_has_its_state_and_its_versions(shelf):
    shelf.add("notes.txt", b"The tower was finished in 1889.")
    shelf.add("notes.txt", b"The tower was finished in 1889 and is 330 metres tall.")
    shelf.add("other.txt", b"Paris is the capital of France.")
    found = improve.files(shelf.documents())
    assert [(f["name"], f["version"], f["versions"], f["state"]) for f in found["items"]] == [("other.txt", 1, 1, "ready"), ("notes.txt", 2, 2, "ready"), ("notes.txt", 1, 2, "ready")]
    assert found["states"] == {"ready": 3, "doubts": 0, "empty": 0} and found["count"] == 3
    assert found["versions"]["count"] == 1
    assert [(v["version"], v["latest"]) for v in found["versions"]["items"][0]["versions"]] == [(2, True), (1, False)]
    assert improve.state(NS(passages=0, concerns=None)) == "empty" and improve.state(NS(passages=3, concerns="blurred")) == "doubts"


def test_a_file_that_failed_is_kept_once_to_be_tried_again(tmp_path, monkeypatch):
    queue = improve.RetryQueue(tmp_path / "retry")
    first = queue.keep("scan.pdf", b"%PDF scanned", "the PDF holds no text", ["fa"], False)
    again = queue.keep("scan.pdf", b"%PDF scanned", "still no text")
    assert again["id"] == first["id"] and again["tries"] == 2 and len(queue.items()) == 1
    item, raw = queue.get(first["id"])
    assert raw == b"%PDF scanned" and item["reason"] == "still no text" and item["languages"] == ["fa"]
    assert queue.get("../queue") is None and not queue.drop("../../x")
    monkeypatch.setattr(improve, "MAX_KEPT", 2)
    for n in range(3):
        queue.keep(f"f{n}.txt", f"file {n}".encode(), "unreadable")
    assert [i["name"] for i in queue.items()] == ["f2.txt", "f1.txt"]
    assert len(list((tmp_path / "retry").glob("*.bin"))) == 2
    assert queue.drop(queue.items()[0]["id"]) and [i["name"] for i in queue.items()] == ["f1.txt"]


def test_the_report_shows_everything_to_the_owner_and_counts_to_anyone_else(kept, shelf, tmp_path):
    shelf.add("notes.txt", b"The tower was finished in 1889.")
    kept.add("Who built it", said("", status="no_data", generator=None))
    queue = improve.RetryQueue(tmp_path / "retry")
    queue.keep("scan.pdf", b"%PDF", "the PDF holds no text")
    mine = improve.report(kept, shelf, queue, True, [{"id": 9, "question": "Is the Earth flat?"}])
    theirs = improve.report(kept, shelf, queue, False, [{"id": 9, "question": "Is the Earth flat?"}])
    assert mine["owner"] and mine["questions"]["unanswered"]["groups"][0]["question"] == "Who built it"
    assert mine["files"]["items"][0]["name"] == "notes.txt" and mine["waiting"]["retry"][0]["name"] == "scan.pdf"
    assert not theirs["owner"] and theirs["questions"]["unanswered"]["count"] == 1 and theirs["files"]["count"] == 1
    assert theirs["waiting"]["count"] == 1 and theirs["learned"]["count"] == 1
    assert "Who built it" not in json.dumps(theirs) and "notes.txt" not in json.dumps(theirs) and "scan.pdf" not in json.dumps(theirs)
    assert "Is the Earth flat" not in json.dumps(theirs)
    empty = improve.report(None, None, queue, True, [])
    assert empty["turns"] == 0 and empty["files"]["count"] == 0


def test_the_api_shows_everything_to_every_visitor_keeps_a_failed_file_and_the_bot_tries_it_once_more(shelf, tmp_path, monkeypatch):
    # D-449: the page is how the judges see the loop, so a visitor (not this computer's own page) sees every list.
    app = create_app(FakeEngine(), ExampleStore(ROOT), root=tmp_path, load=False, library=shelf)
    empty = {"name": "empty.txt", "data": base64.b64encode(b"   ").decode()}
    with TestClient(app) as mine:
        failed = events(mine.post("/api/library/documents", json=empty))[-1]
        assert failed["type"] == "error"
        report = mine.get("/api/improve").json()
        assert report["owner"] is True and [w["name"] for w in report["waiting"]["retry"]] == ["empty.txt"]
        assert report["waiting"]["retry"][0]["reason"] == failed["message"]
        assert report["requery"] == {"count": 0, "states": {"waiting": 0, "right": 0, "unresolved": 0, "answered": 0}, "items": [], "max_tries": 3}
        # Through a proxy too, as the live site is reached (Caddy on the server).
        behind = mine.get("/api/improve", headers={"X-Forwarded-For": "203.0.113.9"}).json()
        assert behind["owner"] is True and behind["waiting"]["retry"][0]["name"] == "empty.txt"
        item = report["waiting"]["retry"][0]["id"]
        # D-361: no button tries it again or drops it; the bot does, once.
        assert mine.post(f"/api/improve/retry/{item}").status_code in (404, 405)
        assert mine.delete(f"/api/improve/retry/{item}").status_code in (404, 405)
        bot = app.state.requery()
        bot.ready, bot.online = (lambda: True), (lambda: False)
        # A person's request no longer stops the bot's try (D-449): it asks whoever uses the site.
        bot.asking = asking = threading.Event()
        mine.get("/api/library")
        assert not asking.is_set()
        bot.asking = None
        assert bot.step() == "file"  # the same file fails again: it stays, tried twice
        assert mine.get("/api/improve").json()["waiting"]["retry"][0]["tries"] == 2
        assert bot.step() == "nothing"  # tried once more already: never again by itself
        # A file that fails, then can be read: the bot's try adds it, and it leaves the queue.
        events(mine.post("/api/library/documents", json={"name": "later.txt", "data": base64.b64encode(b"  ").decode()}))
        later = next(w["id"] for w in mine.get("/api/improve").json()["waiting"]["retry"] if w["name"] == "later.txt")
        (tmp_path / improve.FOLDER / f"{later}.bin").write_bytes(b"The tower was finished in 1889.")
        assert bot.step() == "file"
        assert [w["name"] for w in mine.get("/api/improve").json()["waiting"]["retry"]] == ["empty.txt"]
        assert "later.txt" in [d["name"] for d in mine.get("/api/library").json()["documents"]]


def test_the_rail_button_sits_under_the_languages_and_opens_its_page():
    page = (HTML / "index.html").read_text(encoding="utf-8")
    rail = page[page.index('<div class="rail-menu" data-menu="lang">'):page.index('id="rail-lamp"')]
    assert rail.index('aria-controls="lang-menu"') < rail.index('href="/improve" data-page="improve"') < rail.index('class="rail-line"')
    assert 'data-i18n-label="html.improve"' in rail
    assert '<div class="page" data-page="improve" hidden>' in page and 'id="improve-questions"' in page and 'id="improve-files"' in page
    assert page.index('src="/js/improve.js?v=') < page.index('src="/js/app.js?v=')
    pages = (HTML / "js" / "pages.js").read_text(encoding="utf-8")
    assert '"/improve": "improve"' in pages and 'improve: "html.improve"' in pages
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    for part in ('fetch("/api/improve"', "html.improve.private", "MutationObserver"):
        assert part in script, part
    # D-361: the page only shows. No button of its own, nothing it sends but the report's reading.
    for part in ("/api/improve/retry/", "/api/memory/", "/api/learned/", "/api/library/documents/", 'getElementById("chat-file")',
                 "window.confirm(", "method:", "imp-btn", "imp-actions", "data-act"):
        assert part not in script, part
    # the side rail's lists, and a long list's "Show more", which only reads more of it (D-459)
    assert script.count("<button") == 3 and 'class="imp-rail-btn" role="tab"' in script and 'class="btn-accent btn-small imp-more"' in script


def test_its_two_parts_are_two_tabs_as_on_model_performance_and_about():
    # D-359: one part at a time, the questions first, by the tabs of the other pages (pages.js, the glass pill of ui.js).
    page = (HTML / "index.html").read_text(encoding="utf-8")
    body = page[page.index('<div class="page" data-page="improve" hidden>'):page.index("</main>")]
    row = body[body.index('<div class="tabs card" role="tablist"'):body.index("</div>", body.index('role="tablist"'))]
    tabs = re.findall(r'<button type="button" class="tab" role="tab" id="([\w-]+)" aria-controls="([\w-]+)" aria-selected="(\w+)" data-i18n="([\w.]+)"', row)
    assert tabs == [("tab-imp-questions", "panel-imp-questions", "true", "html.improve.questions"),
                    ("tab-imp-files", "panel-imp-files", "false", "html.improve.files")]
    panels = re.findall(r'<section class="tab-panel imp-panel" role="tabpanel" id="([\w-]+)" aria-labelledby="([\w-]+)"( hidden)?>\s*'
                        r'<div class="imp-body" id="([\w-]+)">', body)
    assert panels == [("panel-imp-questions", "tab-imp-questions", "", "improve-questions"),
                      ("panel-imp-files", "tab-imp-files", " hidden", "improve-files")]
    assert body.index('id="improve-note"') < body.index('role="tablist"')
    assert "imp-part" not in page and "imp-grid" not in page


def test_each_tab_has_a_side_rail_of_its_lists_that_opens_one_at_a_time():
    # D-359: the owner's "a side rail like the main one, wider, with each part's name; clicked, that part opens from
    # the side": six lists in the first tab (D-361: with the questions asked again online), three in the second, each
    # with its icon, name and count.
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    for part in ('part(questions, "questions", parts)', 'part(files, "files", parts)', 'role="tablist" aria-orientation="vertical"',
                 'class="imp-rail-btn" role="tab"', "imp-rail-lens", "imp-rail-name", "imp-rail-count", 'classList.add("imp-in")',
                 "ResizeObserver", "ArrowDown", "Home", "End", 'chosen = { questions: "unanswered", files: "state" }'):
        assert part in script, part
    icons = re.findall(r"^    (\w+): '<", script[script.index("const ICONS = {"):script.index("};", script.index("const ICONS = {"))], re.M)
    assert icons == ["unanswered", "flagged", "requery", "online", "learned", "disagree", "state", "waiting", "versions"]
    assert 'const parts = [lists.unanswered, lists.flagged, card("requery"' in script
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    rules = css[css.index("/* D-359: the two parts are two tabs"):]
    rail = rules[rules.index(".imp-rail {"):rules.index("}", rules.index(".imp-rail {"))]
    assert "linear-gradient(180deg, var(--rail-top) 0%, #0d2925 45%, var(--rail-bottom) 100%)" in rail  # the main rail's glass
    assert "grid-template-columns: 250px minmax(0, 1fr)" in rules  # wide enough for the names
    lens = rules[rules.index(".imp-rail-lens {"):rules.index("}", rules.index(".imp-rail-lens {"))]
    assert "border: 1.5px solid rgb(196 236 220 / 0.9)" in lens  # the main rail's lens
    # It goes to the list chosen turning over like a card, as the tabs' glass pill (ui.js): top to bottom on the standing
    # rail, side to side when it lies across, with the tabs' timing, landing face up.
    turn = script[script.index("function lens("):script.index("function open(")]
    for part in ('across ? "rotateY" : "rotateX"', "perspective(700px)", "${axis}(${turn / 2}deg)`, offset: 0.5",
                 "${axis}(${-turn / 2}deg)`, offset: 0.5", "Math.min(820, 520 + (steps - 1) * 70)", 'easing: "cubic-bezier(0.4, 0, 0.2, 1)"',
                 "reduced.matches"):
        assert part in turn, part
    tabs = (HTML / "js" / "ui.js").read_text(encoding="utf-8")
    assert "Math.min(820, 520 + (steps - 1) * 70)" in tabs and 'easing: "cubic-bezier(0.4, 0, 0.2, 1)"' in tabs
    assert ".imp-card[hidden] { display: none; }" in rules
    assert "@keyframes imp-from-side { from { opacity: 0; transform: translateX(-28px); }" in rules
    assert ':root[dir="rtl"] .imp-card.imp-in { animation-name: imp-from-side-rtl; }' in rules
    assert ".imp-rail { position: relative; top: auto; flex-direction: row; overflow-x: auto;" in rules  # a narrow screen


def test_the_page_wears_the_team_pages_colours_and_glass():
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    rules = css[css.index("/* ---- The Improvement page (D-358)"):]
    head = rules[rules.index(".imp-head {"):rules.index("}", rules.index(".imp-head {"))]
    assert "linear-gradient(100deg, var(--banner-from), #3f7d68 45%, #d9b49a 85%, var(--peach-warm))" in head  # the Team card's strip
    count = rules[rules.index(".imp-count {"):rules.index("}", rules.index(".imp-count {"))]
    assert "rgb(159 224 201 / 0.8), rgb(118 186 168 / 0.62)" in count  # the Team page's mint glass pill
    assert "imp-btn" not in rules and "imp-actions" not in rules  # D-361: no button
    tries = rules[rules.index(".imp-tries li {"):rules.index("}", rules.index(".imp-tries li {"))]
    assert "border-radius: 12px" in tries and "inset 0 1px 1px rgb(255 255 255 / 0.9)" in tries
    assert "prefers-reduced-motion: reduce" in rules


def test_every_word_of_the_page_and_its_tour_step_is_in_the_seven_languages():
    text = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    keys = set(re.findall(r'"(html\.improve[\w.]*|html\.tour\.improve\.[tb])":', text))
    assert len(keys) == 79  # D-459: stored, more; D-462: back; D-464: why.not_found; D-466: corrected, wrongpart, unconfirmed, source; D-468: by.bot, by.people; D-469: noanswer
    for key in keys:
        assert len(re.findall(rf'^  "{re.escape(key)}":', text, re.M)) == 7, key
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    from truth_guardian.rag import requery

    used = set(re.findall(r'"(html\.improve\.[\w.]+)"', script)) | {f"html.improve.{k}.{p}" for k in
            ("unanswered", "flagged", "requery", "online", "learned", "disagree", "state", "waiting", "versions") for p in "th"}
    used |= {f"html.improve.q.{s}" for s in requery.STATES} | {f"html.improve.why.{w}" for w in requery.WHY}
    used |= {f"html.improve.kind.{k}" for k in requery.QUEUED}
    assert used <= keys, used - keys
    # And no word is left over from the buttons that went (D-361).
    page = (HTML / "index.html").read_text(encoding="utf-8") + (HTML / "js" / "pages.js").read_text(encoding="utf-8")
    shown = used | set(re.findall(r'"(html\.improve[\w.]*)"', page)) | {"html.tour.improve.t", "html.tour.improve.b"}
    assert keys == shown, keys ^ shown
    ui = (HTML / "js" / "ui.js").read_text(encoding="utf-8")
    steps = ui[ui.index("const STEPS = ["):ui.index("].map((step) =>")]
    assert re.findall(r'\{ id: "(\w+)"', steps)[-2:] == ["languages", "improve"]
    assert '{ id: "improve", url: "/improve", target: \'.rail a[data-page="improve"]\'' in steps


def test_each_list_sends_fifty_at_a_time_and_the_one_paged_from_where_the_page_asks(tmp_path):
    # D-459, D-462: the page stays light however long a list grows; a judge pages through the rest, fifty at a time.
    queue = improve.RetryQueue(tmp_path / "retry")
    kept = [{"id": n, "question": f"Q{n}"} for n in range(70)]
    assert len(improve.report(None, None, queue, True, kept)["learned"]["items"]) == improve.SHOWN == 50
    older = improve.report(None, None, queue, True, kept, None, {"learned": 50})
    assert [i["id"] for i in older["learned"]["items"]] == list(range(50, 70)) and older["learned"]["count"] == 70


def test_the_api_takes_how_many_of_each_list_to_send(shelf, tmp_path):
    app = create_app(FakeEngine(), ExampleStore(ROOT), root=tmp_path, load=False, library=shelf)
    with TestClient(app) as mine:
        assert mine.get("/api/improve?of=learned&start=50").status_code == 200
        assert mine.get("/api/improve?of=learned&start=-5").status_code == 200  # held to 0 and up


def test_a_long_list_says_where_all_of_it_is_kept_and_can_show_more():
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    for part in ("html.improve.stored", "html.improve.more", "html.improve.back", "data/web/improve/requery.sqlite",
                 "data/web/memory/memory.sqlite", "data/web/library/library.sqlite", "?of=", "&start=", "imp-first"):
        assert part in script



def test_the_growth_of_every_list_is_counted_by_the_hour(tmp_path):
    # D-461: About's candles count, for each list of the Improvement page, how many of what it holds now joined it in each hour.
    queue = improve.RetryQueue(tmp_path / "retry")
    kept = [{"id": 1, "question": "A", "added_at": "2026-12-19T01:43:54"}, {"id": 2, "question": "B", "added_at": "2026-12-19T03:01:00"}]
    found = improve.growth(None, None, queue, kept, {"2026-12-19 01": 2})
    assert set(found) == {"unanswered", "flagged", "online", "requery", "learned", "disagree", "state", "waiting", "versions"}
    assert found["requery"] == {"2026-12-19 01": 2} and found["learned"] == {"2026-12-19 01": 1, "2026-12-19 03": 1}


def test_the_api_gives_each_lists_growth(shelf, tmp_path):
    app = create_app(FakeEngine(), ExampleStore(ROOT), root=tmp_path, load=False, library=shelf)
    with TestClient(app) as mine:
        found = mine.get("/api/improve/growth").json()
        assert "requery" in found and "learned" in found


def test_about_progress_draws_every_improvement_list_as_hourly_candles_opening_on_the_questions_asked_online():
    # D-461: under How the models got better, every list of the Improvement page as candles of an hour each, read live;
    # it opens on the questions asked again online. The card of D-460 left Where it runs for it.
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert page.index('id="progress-body"') < page.index('id="growth-body"') < page.index('id="panel-ab-challenge"')
    assert 'src="/js/growth.js?v=' in page
    script = (HTML / "js" / "growth.js").read_text(encoding="utf-8")
    for part in ('fetch("/api/improve/growth"', 'let chosen = "requery"', 'href="/improve"', "html.growth.lead", "<rect"):
        assert part in script, part
    assert '"here:library"' not in (HTML / "js" / "credits.js").read_text(encoding="utf-8")
    words = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.ab.grown.title", "html.ab.grown.note", "html.ab.grown.see", "html.growth.lead", "html.growth.hour", "html.growth.empty"):
        assert words.count(f'"{key}": ') == 7, key


def test_the_page_reads_itself_again_while_open_so_the_newest_question_shows_without_a_reload():
    """D-465: the page read the report only when it opened, so a judge watching it saw no new question or result until
    they reloaded. While it is shown it reads again every 30 seconds, draws only when something changed, and keeps
    the place each list was scrolled to; a page turned with Show more goes to its top only when the button is pressed."""
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    assert "setInterval(" in script and "10000" in script and "document.visibilityState" in script  # D-468: ten seconds (was 30)
    assert "if (text === last) return;" in script and ".scrollTop = " in script and "jump" in script


def test_a_mended_answer_strikes_the_wrong_part_through_and_writes_the_right_one_in_green():
    """D-466: the try the Guardian mended shows what the model said with each wrong part struck through, marked as an
    error, and the source's words beside it in green; a part it could only leave out is marked not confirmed."""
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    for part in ("a.changes", "imp-wrong", "imp-fixed", "imp-left", "c.source", "html.improve.source", "html.improve.corrected", "html.improve.wrongpart", "html.improve.unconfirmed", "<del", "<ins"):
        assert part in script, part
    style = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert ".imp-wrong" in style and "line-through" in style and ".imp-fixed" in style


BOTS = [
    {"id": 1, "question": "What is BitTorrent?", "language": "en", "asked_at": "2026-12-19 05:00", "last_at": "2026-12-19 05:02", "state": "right", "tries": 1,
     "first": {"at": "2026-12-19 05:01", "status": "checked", "verdict": "hallucinated", "risk": 0.9, "generator": "groq/x", "answer": "Created by Bram Coulter."}},
    {"id": 2, "question": "What is Olt?", "language": "en", "asked_at": "2026-12-19 04:00", "last_at": "2026-12-19 04:05", "state": "unresolved", "tries": 3,
     "first": {"at": "2026-12-19 04:01", "status": "no_answer", "verdict": None, "risk": None, "generator": "groq/x", "answer": ""}},
    {"id": 3, "question": "What is Qingdao?", "language": "en", "asked_at": "2026-12-19 03:00", "last_at": "2026-12-19 03:01", "state": "right", "tries": 1,
     "first": {"at": "2026-12-19 03:01", "status": "checked", "verdict": "grounded", "risk": 0.1, "generator": "groq/x", "answer": "A city in China."}},
    {"id": 4, "question": "What is Storey?", "language": "en", "asked_at": "2026-12-19 06:00", "last_at": "2026-12-19 06:00", "state": "waiting", "tries": 0, "first": None},
]


def test_the_bots_questions_join_each_list_by_their_first_answer_and_every_question_shows_its_state(kept, tmp_path):
    """D-468: what the encyclopedia bot asks shows in the lists the people's questions do, by the first answer it got
    (none: unanswered; flagged by the Guardian; else answered only online), with its answer and where it stands now; a
    person's question the bot asked again shows that state too. Still never in the public conversation."""
    kept.add("How deep is the ocean", said("", status="no_data", generator=None))
    ids, vectors = kept.asked()
    person = kept.turns()[-1].id
    found = improve.questions(kept.turns(), ids, vectors, bots=BOTS, states={person: "unresolved"})
    assert [(g["question"], g["by"], g["state"]) for g in found["flagged"]["groups"]] == [("What is BitTorrent?", "bot", "right")]
    assert [(g["question"], g["by"]) for g in found["unanswered"]["groups"]] == [("How deep is the ocean", "people"), ("What is Olt?", "bot")]
    assert found["unanswered"]["groups"][0]["state"] == "unresolved" and found["unanswered"]["count"] == 2
    assert [g["question"] for g in found["online"]["groups"]] == ["What is Qingdao?"] and found["online"]["groups"][0]["answer"] == "A city in China."
    assert "What is Storey?" not in json.dumps(found)
    grown = improve.growth(None, None, improve.RetryQueue(tmp_path / "retry"), [], {}, bots=BOTS)
    assert grown["flagged"] == {"2026-12-19 05": 1} and grown["unanswered"] == {"2026-12-19 04": 1} and grown["online"] == {"2026-12-19 03": 1}


def test_the_lists_are_read_again_every_ten_seconds_and_say_who_asked():
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    assert "10000" in script and "30000" not in script
    for part in ("g.by", "g.state", "g.answer", "html.improve.by.bot", "html.improve.by.people"):
        assert part in script, part


def test_a_question_opens_on_a_click_to_its_answer_and_sources_and_closes_on_another(kept, shelf, tmp_path):
    """D-469: in the question lists and Kept from online a click opens a question to the answer it got and its sources,
    each a link that opens; another click closes it; what is open stays open when the page reads itself again."""
    from truth_guardian.rag import learned

    kept.add("Who built the Eiffel Tower", said("Gustave Eiffel's company built it.", verdict="hallucinated", risk=0.9,
                                                citations=[source("Eiffel Tower", "web")]))
    ids, vectors = kept.asked()
    group = improve.questions(kept.turns(), ids, vectors)["flagged"]["groups"][0]
    assert group["answer"] == "Gustave Eiffel's company built it." and group["links"][0]["title"] == "Eiffel Tower"
    q = "What is Qingdao?"
    path = learned._answer_file(shelf, learned.name_of({"question": q}))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"question": q, "answer": {"text": "A city in China.", "citations": [
        {"document": "Wikipedia (en): Qingdao", "place": "https://en.wikipedia.org/wiki/Qingdao", "stance": "supports"}]}}), encoding="utf-8")
    found = improve.report(None, shelf, improve.RetryQueue(tmp_path / "retry"), True, [{"id": 1, "question": q}], root=tmp_path)["learned"]["items"][0]
    assert found["answer"] == "A city in China." and found["links"] == [{"title": "Wikipedia (en): Qingdao", "url": "https://en.wikipedia.org/wiki/Qingdao"}]
    script = (HTML / "js" / "improve.js").read_text(encoding="utf-8")
    for part in ("imp-fold", "aria-expanded", "opened", 'target="_blank"', 'rel="noopener noreferrer"', "html.improve.noanswer"):
        assert part in script, part
