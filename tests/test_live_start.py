"""What the judges see live from the start (D-338): the countdown beside the Guardian's lamp while its models load, and
the online model that, asked its name, says it is Truth Guardian and how it was trained and works. (The duel's board
from zero at each start is tested in test_liar.py.)"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from truth_guardian.rag import free, selfname
from truth_guardian.web import engine as engine_module
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import FIRST_GUESS, ROOT, Engine
from truth_guardian.web.examples import ExampleStore

from test_free_answer import Engine as CheckEngine
from test_free_answer import Net

STATIC = Path(__file__).resolve().parents[1] / "src" / "truth_guardian" / "web" / "static_html"


def test_before_this_computer_timed_a_load_the_countdown_expects_the_team_laptops():
    """The judges' first start: no load kept here yet (or a file that cannot be read), so the team laptop's load, kept in
    git, is expected, at this computer's pace; an engine without a timeline (tests, scripts) has only FIRST_GUESS."""
    first = json.loads(engine_module.FIRST_LOAD.read_text(encoding="utf-8"))
    assert 20 <= first["seconds"] <= 120 and first["marks"]["warm-up"] == first["seconds"]
    for timeline in ("none.json", "bad.json"):
        path = Path(engine_module.__file__).parents[3] / "runtime" / "tmp" / f"d338-{timeline}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        if timeline == "bad.json":
            path.write_text("not json", encoding="utf-8")
        e = Engine(ROOT, timeline=path)
        assert e.before["seconds"] == first["seconds"] and e.countdown()["expected"] == first["seconds"]
        path.unlink(missing_ok=True)
    assert Engine(ROOT).before == {} and Engine(ROOT).countdown() == {"elapsed": 0.0, "expected": FIRST_GUESS, "left": FIRST_GUESS}


def test_the_team_laptops_load_names_the_models_the_engine_loads():
    """Its marks are matched by name: a model renamed in the lineup would leave the first guess without a pace."""
    from truth_guardian.web import lineup

    marks = json.loads(engine_module.FIRST_LOAD.read_text(encoding="utf-8"))["marks"]
    named = {part.name for part in lineup.parts() if not part.reader}
    assert len(named & set(marks)) >= 8 and "fusion model, the judge over every signal" in marks


def test_the_countdown_follows_the_last_load_at_this_loads_pace(tmp_path, monkeypatch):
    path = tmp_path / "load.json"
    path.write_text(json.dumps({"seconds": 80, "marks": {"fusion": 10, "detector": 40, "warm-up": 80}}), encoding="utf-8")
    e = Engine(tmp_path, timeline=path)
    clock = [100.0]
    monkeypatch.setattr(engine_module.time, "perf_counter", lambda: clock[0])
    e.started = 100.0
    assert e.countdown() == {"elapsed": 0.0, "expected": 80.0, "left": 80.0}
    clock[0], e.marks["fusion"] = 115.0, 15.0  # half as fast again as last time: the end moves with it
    assert e.countdown() == {"elapsed": 15.0, "expected": 15.0 + 70 * 1.5, "left": 105.0}
    clock[0], e.marks["new model"] = 130.0, 30.0  # a model the last load did not have says nothing of the pace
    assert e.countdown()["expected"] == 120.0
    clock[0] = 300.0
    assert e.countdown()["left"] == 0.0  # late: none left, never below; the page holds at 1 until ready
    for state in ("ready", "failed"):
        e.state = state
        assert e.countdown() is None


def test_a_finished_load_is_kept_for_the_next_starts_countdown(tmp_path):
    path = tmp_path / "data" / "web" / "guardian-load.json"
    e = Engine(tmp_path, timeline=path)
    e.warm_seconds, e.marks = 85.61, {"fusion": 9.96, "warm-up": 85.61}
    e._keep_timeline()
    assert json.loads(path.read_text(encoding="utf-8")) == {"seconds": 85.6, "marks": {"fusion": 10.0, "warm-up": 85.6}}
    assert Engine(tmp_path, timeline=path).before == {"seconds": 85.6, "marks": {"fusion": 10.0, "warm-up": 85.6}}
    Engine(tmp_path)._keep_timeline()  # no timeline (tests, scripts): nothing written
    assert engine_module.TIMELINE == ROOT / "data" / "web" / "guardian-load.json"


def test_the_health_says_the_countdown_while_the_models_load(tmp_path):
    with TestClient(create_app(Engine(tmp_path), ExampleStore(ROOT), root=tmp_path, load=False)) as c:
        h = c.get("/api/health").json()
    assert h["state"] == "loading" and h["countdown"]["left"] == FIRST_GUESS


def test_the_page_counts_down_beside_the_guardians_lamp():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "js" / "app.js").read_text(encoding="utf-8")
    css = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
    assert '<span id="guard-state">Guardian · loading…</span><span class="countdown" id="guard-count" aria-hidden="true" hidden></span>' in html
    for part in ('getElementById("guard-count")', "h.countdown", "countTo(h.countdown, h.state)", 'n <= 3 ? "green"', '"amber"', '"red"', "endCount()",
                 "countEl.innerHTML = clock(n)", 'padStart(2, "0")'):
        assert part in js, part
    for part in (".status-chip .countdown[hidden]", '.countdown[data-tone="amber"]', '.countdown[data-tone="green"]', ".countdown.done",
                 ".countdown .colon", "direction: ltr"):
        assert part in css, part


def test_the_clock_reads_minutes_and_seconds_in_dots():
    """70 seconds read 1:10, as a clock: the page's DOTS drawn for each figure, 5 × 7, and a colon of two dots."""
    js = (STATIC / "js" / "app.js").read_text(encoding="utf-8")
    import re

    dots = dict(re.findall(r'^  (\d|":"): (\[[^\]]+\]),$', js, re.M))
    assert sorted(dots) == ['":"', *"0123456789"]
    for key, rows in dots.items():
        rows = json.loads(rows)
        assert len(rows) == 7 and len({len(r) for r in rows}) == 1 and set("".join(rows)) <= {"0", "1"}
        assert len(rows[0]) == (1 if key == '":"' else 5)
    assert '`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`' in js


def test_the_record_of_itself_names_no_other_model():
    assert selfname.names_in(free.ABOUT) == ["Truth Guardian"] and selfname.names_in(free.ABOUT_FA) == ["Truth Guardian"]
    for part in ("TG1 to TG7", "RAGTruth", "five stages", "calibrated risk"):
        assert part in free.ABOUT


def test_asked_its_name_online_it_says_truth_guardian_and_is_checked_against_its_record(tmp_path):
    (tmp_path / free.SETTINGS_FILE).write_text("GROQ_API_KEY=g1\n", encoding="utf-8")
    told = []

    def ask(reply):
        net = Net(reply=reply)

        def fetch(url, data=None, headers=None, timeout=None):
            if data and "messages" in data:
                told.append(data["messages"][0]["content"])
            return net(url, data, headers, timeout)

        return fetch

    engine = CheckEngine()
    reply = "I am Truth Guardian. The team trained its own models on a Kaggle GPU with RAGTruth.\nSOURCES: none"
    a = free.answer_free("What is your name?", engine, root=tmp_path, fetch=ask(reply), sleep=lambda s: None)
    assert "say that you are Truth Guardian and add, in two or three short sentences, how it was trained" in told[0] and free.ABOUT in told[0]
    assert free.ABOUT in [d.text for d in engine.samples[0].documents]
    assert any(c.document == "Truth Guardian: how it was trained and how it works" for c in a.citations)

    engine = CheckEngine()
    free.answer_free("Where is the Eiffel Tower?", engine, root=tmp_path, fetch=ask("It is in Paris.\nSOURCES: https://example.org/eiffel"), sleep=lambda s: None)
    assert all(free.ABOUT not in d.text for d in engine.samples[0].documents)  # only an answer that speaks as Truth Guardian
