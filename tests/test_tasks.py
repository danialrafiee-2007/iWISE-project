"""D-339: the Check page no longer asks for the kind of task nor a domain profile. The server tells the kind from the
texts, and a card of the queue is checked with its own profile, as its ready-made report was."""

import json

import pytest
from fastapi.testclient import TestClient

from truth_guardian.report import ClaimReport, Report
from truth_guardian.tasks import guess_task, is_data
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT, Engine
from truth_guardian.web.examples import ExampleStore

JS = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"


def test_the_kind_of_task_is_told_from_the_texts_as_ragtruth_builds_its_three():
    assert guess_task("how to soak off gel polish", ["Soak it in acetone."]) == "qa"
    assert guess_task(None, ["name: Apna Indian Kitchen | address: 718 State St | city: Santa Barbara | state: CA"]) == "data2text"
    assert guess_task("", ['{"name": "Apna", "city": "Santa Barbara"}']) == "data2text"
    assert guess_task(None, ["name,city,stars\nApna,Santa Barbara,4\nPlaza,Goleta,3"]) == "data2text"
    assert guess_task("  ", ["(CNN) Richard Dysart, the Emmy-winning actor, died at 86. He played Leland McKenzie: a senior partner."]) == "summary"
    assert not is_data("Note: the museum opens at 9. It closes at 5, except on Mondays.")


class Engine2:
    state, version, error = "ready", "fake-tasks", None
    profiles = {"HaluEval summary": object()}
    route = Engine.route
    readable = Engine.readable
    multilingual = object()

    def __init__(self):
        self.calls = []

    def load(self):
        pass

    def busy(self):
        return False

    def info(self):
        return {"state": self.state, "model_version": self.version}

    def analyze(self, sample, profile=None, policy="strict", progress=None, cancelled=None, hint=None):
        self.calls.append((sample, profile))
        claim = ClaimReport(start=0, end=len(sample.answer), text=sample.answer, status="supported", risk=0.1, explanation="x", action="keep")
        return Report(id=sample.id, verdict="grounded", risk=0.1, response_threshold=0.4, sentence_threshold=0.3, claims=[claim])


def result(response) -> dict:
    return [json.loads(line) for line in response.iter_lines() if line][-1]


@pytest.fixture
def client(monkeypatch):
    store = ExampleStore(ROOT)
    monkeypatch.setattr(store, "store", lambda *args: None)  # nothing written under data/web/examples
    monkeypatch.setattr(store, "cached", lambda *args: None)
    engine = Engine2()
    with TestClient(create_app(engine, store, load=False)) as c:
        c.engine, c.store = engine, store
        yield c


def test_the_server_tells_the_kind_of_task_and_says_how_it_checked(client):
    data = result(client.post("/api/analyze", json={"sources": ["name: Plaza Cafe | city: Goleta | stars: 4"], "answer": "Plaza Cafe in Goleta has 4 stars."}))
    assert data["type"] == "result" and data["task"] == "data2text" and data["profile"] is None
    assert client.engine.calls[-1][0].meta.task == "data2text"
    asked = result(client.post("/api/analyze", json={"question": "Where is it?", "sources": ["It is in Goleta."], "answer": "It is in Goleta."}))
    assert asked["task"] == "qa"
    told = result(client.post("/api/analyze", json={"sources": ["It is in Goleta."], "answer": "It is in Goleta.", "task": "other"}))
    assert told["task"] == "other"


def test_a_queue_card_is_checked_with_its_own_profile(client):
    card = next((e for e in client.store.queue() if e.profile == "HaluEval summary"), None)
    if card is None:
        pytest.skip("the HaluEval summary queue is not on this computer")
    data = result(client.post("/api/analyze", json={"example_id": card.id}))
    assert data["profile"] == "HaluEval summary" and data["task"] == "summary"
    own = result(client.post("/api/analyze", json={"sources": [card.sample().documents[0].text], "answer": card.answer}))
    assert own["profile"] is None  # one's own texts: no profile, RAGTruth's calibration


def test_the_check_form_asks_neither_and_has_one_button_for_files():
    js = (JS / "check.js").read_text(encoding="utf-8")
    assert 'id="ck-task"' not in js and 'id="ck-profile"' not in js and 'id="ck-add"' not in js
    assert "function room()" in js and 'id="ck-files"' in js and "analyze.checkedAs" in js
    i18n = (JS / "i18n.js").read_text(encoding="utf-8")
    assert i18n.count('"analyze.checkedAs"') == 7 and i18n.count('"analyze.checkedAsProfile"') == 7
    assert '"form.task"' not in i18n and '"form.profile"' not in i18n and '"form.add"' not in i18n
