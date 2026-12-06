"""D-324: Fool the Guardian's answers are the grounded answers of Check an answer's queue of questions (RAGTruth dev and
HaluEval summary dev), twenty at a time in the queue's fixed order, every one checked without a domain profile; the
suite's 60 answers stay the names the name trick draws from, and the game's answers where the queue is not on this
computer."""

import json

import pytest
from fastapi.testclient import TestClient

from truth_guardian.pipeline import make_sample
from truth_guardian.report import ClaimReport, Report
from truth_guardian.web.app import FOOL_SETS, create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import QUEUE_SETS, ExampleStore, fool_answers

HAVE_DATA = all((ROOT / "data" / "processed" / name).exists() for name, _, _ in QUEUE_SETS.values())
needs_data = pytest.mark.skipif(not HAVE_DATA, reason="the development sets are not on this computer")


class FakeEngine:
    state, version, error = "ready", "fake-fool-1", None

    def __init__(self):
        self.calls = []
        self.pools = []
        self.profiles = {}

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

    def edit(self, sample, kind, seed, pool_from):
        self.pools.append([s.id for s in pool_from])
        return None


def lines(response) -> list[dict]:
    return [json.loads(line) for line in response.iter_lines() if line]


@pytest.fixture
def game():
    engine, store = FakeEngine(), ExampleStore(ROOT)
    with TestClient(create_app(engine, store, load=False)) as c:
        c.engine, c.store = engine, store
        yield c


def pool_of(store: ExampleStore) -> list:
    return [e for e in store.queue() if e.gold == "grounded" and e.queue in FOOL_SETS]


@needs_data
def test_the_game_serves_the_queues_grounded_answers_twenty_at_a_time_in_its_fixed_order(game):
    pool = pool_of(game.store)
    first = game.get("/api/fool/answers").json()
    assert first["total"] == len(pool) > 700 and first["start"] == 0
    assert set(FOOL_SETS) == {"ragtruth", "halueval-summary"}
    assert [a["id"] for a in first["items"]] == [e.id for e in pool[:20]]
    assert game.get("/api/fool/answers").json() == first  # the same twenty each time the site opens, not a random one
    second = game.get("/api/fool/answers?start=20&count=20").json()
    assert second["start"] == 20 and [a["id"] for a in second["items"]] == [e.id for e in pool[20:40]]
    wrapped = game.get(f"/api/fool/answers?start={len(pool) - 5}&count=20").json()
    assert [a["id"] for a in wrapped["items"]] == [e.id for e in pool[-5:] + pool[:15]]
    assert len(game.get("/api/fool/answers?count=500").json()["items"]) == 40
    items = [a for start in range(0, 200, 40) for a in game.get(f"/api/fool/answers?start={start}&count=40").json()["items"]]
    assert {a["queue"] for a in items} == set(FOOL_SETS)  # the sets mixed, as on Check an answer's cards
    assert all(a["answer"] and a["sources"] and a["task"] and a["origin"].endswith(" dev") for a in items)


@needs_data
def test_only_the_games_answers_can_be_tricked_or_checked(game):
    queue = game.store.queue()
    lie = next(e for e in queue if e.gold == "hallucinated" and e.queue in FOOL_SETS)  # people found a lie in it already
    short = next(e for e in queue if e.queue == "halueval-qa")  # a few words, nothing for the tricks to change
    dialogue = next(e for e in queue if e.queue == "halueval-dialogue" and e.gold == "grounded")  # flagged before any edit
    for e in (lie, short, dialogue):
        assert game.get(f"/api/fool/tricks/{e.id}").status_code == 404
        assert game.post("/api/fool/edit", json={"answer_id": e.id, "kind": "number"}).status_code == 404
        assert game.post("/api/fool/check", json={"answer_id": e.id, "answer": e.answer}).status_code == 404
    assert game.post("/api/fool/check", json={"answer_id": "nope", "answer": "x."}).status_code == 404


@needs_data
def test_every_answer_is_checked_without_a_profile_and_the_names_still_come_from_the_suite(game):
    pool = pool_of(game.store)
    summary = next(e for e in pool if e.queue == "halueval-summary")
    game.engine.profiles = {summary.profile: object()}  # the profile is there, and still not used
    edited = summary.answer + " It closed in 1999."
    result = lines(game.post("/api/fool/check", json={"answer_id": summary.id, "answer": edited}))[-1]
    assert result["type"] == "result" and result["edit"] is not None
    assert game.engine.calls[-1][1] is None and game.engine.calls[-1][0].answer == edited
    assert "profile" not in game.get("/api/fool/answers").json()["items"][0]
    assert game.post("/api/fool/edit", json={"answer_id": summary.id, "kind": "number"}).status_code == 422
    controls = [s.id for s in fool_answers(ROOT)]
    assert game.engine.pools[-1] == controls or (not controls and game.engine.pools[-1])


def test_without_the_queue_the_game_plays_the_suites_answers(tmp_path):
    control = make_sample("The bridge opened in 1932.", ["The bridge opened to traffic in 1932."], "When did the bridge open?", sample_id="perturb-control-bridge")
    (tmp_path / "data" / "processed").mkdir(parents=True)
    (tmp_path / "data" / "processed" / "perturb_dev.jsonl").write_text(control.model_dump_json() + "\n", encoding="utf-8")
    engine = FakeEngine()
    with TestClient(create_app(engine, ExampleStore(tmp_path), root=tmp_path, load=False)) as c:
        got = c.get("/api/fool/answers").json()
        assert got["total"] == 1 and got["start"] == 0 and [a["id"] for a in got["items"]] == [control.id]
        assert got["items"][0]["queue"] is None
        result = lines(c.post("/api/fool/check", json={"answer_id": control.id, "answer": "The bridge opened in 1936."}))[-1]
        assert result["type"] == "result" and engine.calls[-1][1] is None


def test_the_page_asks_for_twenty_answers_and_has_a_new_answers_button():
    page = (ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js" / "fool.js").read_text(encoding="utf-8")
    assert "/api/fool/answers?start=${start}&count=${FOOL_PAGE}" in page and "const FOOL_PAGE = 20;" in page
    assert 'data-act="more"' in page and "Math.random() * Math.max(1, answers.length)" not in page
    i18n = (ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js" / "i18n.js").read_text(encoding="utf-8")
    for key in ("fool.more", "fool.moreHint", "fool.count"):
        assert i18n.count(f'"{key}":') == 7
