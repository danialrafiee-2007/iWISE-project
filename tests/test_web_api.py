import json
import threading
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from truth_guardian import models
from truth_guardian.heal import Change, Healing
from truth_guardian.pipeline import make_sample
from truth_guardian.report import ClaimReport, Report
from truth_guardian.web.app import _changed_range, create_app, prepare
from truth_guardian.web.engine import ROOT, Cancelled, Engine, NotChecked
from truth_guardian.web.examples import ExampleStore


class FakeEngine:
    state, version, error = "ready", "fake-1", None

    def __init__(self):
        self.calls = []

    def load(self):
        pass

    def busy(self):
        return False

    def info(self):
        return {"state": self.state, "model_version": self.version}

    route = Engine.route  # the real language routing, with the multilingual check counted as installed
    readable = Engine.readable
    multilingual = object()

    def analyze(self, sample, profile=None, policy="strict", progress=None, cancelled=None, hint=None):
        self.calls.append((sample, profile, policy))
        for stage in ("lexical", "score", "verdict"):
            (progress or (lambda s: None))(stage)
        risky = "2022" in sample.answer
        claim = ClaimReport(start=0, end=len(sample.answer), text=sample.answer, status="contradicted" if risky else "supported", risk=0.9 if risky else 0.1, explanation="x", action="verify" if risky else "keep")
        return Report(id=sample.id, verdict="hallucinated" if risky else "grounded", risk=claim.risk, response_threshold=0.4, sentence_threshold=0.3, claims=[claim])

    def heal(self, sample, profile=None, on_check=None, cancelled=None, hint=None):
        self.heal_hint = hint
        first = self.analyze(sample)
        on_check and on_check(0)
        fixed = sample.answer.replace("2022", "1945")
        on_check and on_check(1)
        return Healing(fixed, [first, self.analyze(sample.model_copy(update={"answer": fixed}))], [[Change(12, 16, "2022", "1945", "replaced with the value in the sources")]])

    def edit(self, sample, kind, seed):
        if kind == "number":
            return None
        raise KeyError(f"unknown edit kind {kind!r}")


@pytest.fixture
def client():
    engine = FakeEngine()
    with TestClient(create_app(engine, ExampleStore(ROOT), load=False)) as c:
        c.engine = engine
        yield c


def events(response) -> list[dict]:
    return [json.loads(line) for line in response.iter_lines() if line]


def test_health_and_examples(client):
    assert client.get("/api/health").json()["state"] == "ready"
    listing = client.get("/api/examples").json()
    assert {"anne-frank", "semi-final", "library"} <= {e["id"] for e in listing["answers"]}
    assert listing["agents"][0]["id"] == "agent-liberation"


def test_a_ready_made_example_is_checked_by_the_models_every_time_it_is_picked(client):
    """D-351: no report kept from an earlier check stands in for one, so the time and the steps the page shows are
    the check's own; an example comes without a report, and an agent's ready run is checked as well."""
    assert set(client.get("/api/examples/anne-frank").json()) == {"example"}
    for _ in range(2):
        found = events(client.post("/api/analyze", json={"example_id": "anne-frank"}))
        assert [e["type"] for e in found] == ["stage", "stage", "stage", "result"] and "cached" not in found[-1]
    assert len(client.engine.calls) == 2
    ran = events(client.post("/api/agent", json={"example_id": "agent-liberation", "policy": "strict"}))
    assert ran[-1]["type"] == "result" and len(client.engine.calls) == 3

def test_analyze_streams_stages_then_the_report(client):
    body = {"question": "When?", "sources": ["She died in 1945."], "answer": "She died in 2022.", "task": "qa"}
    found = events(client.post("/api/analyze", json=body))
    assert [e["type"] for e in found] == ["stage", "stage", "stage", "result"]
    assert found[-1]["report"]["verdict"] == "hallucinated"
    sample = client.engine.calls[-1][0]
    assert sample.meta.task == "qa" and sample.documents[0].text == "She died in 1945."


FA = "این موزه در سال ۱۳۲۹ باز شد و قدیمی‌ترین ساختمان شهر است."
EN = "The museum opened in 1950 and it is the oldest building in the town."


def test_a_document_the_check_cannot_read_is_left_out_and_named_and_the_check_still_runs(client):
    """D-388, the owner's rule: a file and a sample given together always bring a report, whatever the file holds. One
    document in a language the check does not read beside the answer's used to refuse the whole check."""
    body = {"sources": [FA, EN], "source_names": ["museum-fa.docx", None], "answer": "The museum opened in 2022 and it is the oldest building in the town."}
    report = events(client.post("/api/analyze", json=body))[-1]["report"]
    assert report["left_out"] == [{"document_id": "source1", "origin": "museum-fa.docx", "language": "fa"}]
    read = client.engine.calls[-1][0]
    assert [(d.id, d.text.strip()) for d in read.documents] == [("source1", ""), ("source2", EN)]  # the others keep their numbers
    run = {"question": "When did it open?", "steps": [{"step": 1, "kind": "action", "content": "search('museum')", "observation": EN},
           {"step": 2, "kind": "answer", "content": EN}], "sources": [FA], "source_names": ["museum-fa.docx"]}
    report = events(client.post("/api/agent", json=run))[-1]["report"]
    assert report["verdict"] == "grounded" and [d["document_id"] for d in report["left_out"]] == ["source1"]
    healed = events(client.post("/api/heal", json=body))[-1]
    assert [r["put_in"] for r in healed["rounds"]] == [False, True]  # the page asks the person to look at the words put in (D-413)
    assert healed["type"] == "result" and [d.text.strip() for d in client.engine.calls[-1][0].documents] == ["", EN]
    assert events(client.post("/api/analyze", json={**body, "sources": [EN]}))[-1]["report"]["left_out"] == []


def test_an_answer_no_check_reads_gets_the_light_check_not_an_error(client, monkeypatch):
    """D-388: with nothing the full check can read, the sentence by sentence check of the chat answers, and says so."""
    from truth_guardian import multicheck

    monkeypatch.setattr(multicheck, "_embed", lambda texts, kind: np.ones((len(texts), 1)))
    for path, body in (("/api/analyze", {"sources": [EN], "answer": FA}),
                       ("/api/agent", {"sources": [EN], "steps": [{"step": 1, "kind": "answer", "content": FA}]})):
        found = events(client.post(path, json=body))[-1]
        assert found["type"] == "result" and found["report"] is None
        light = found["light"]
        assert [(c["text"], c["status"]) for c in light["claims"]] == [(FA, "doubtful")]  # 1329 is not in the source
        assert light["language"] == "fa" and light["left_out"] == [{"document_id": "source1", "origin": None, "language": "en"}]
    spanish = {"sources": ["El museo se abrió en 1950 y es el edificio más antiguo de la ciudad."], "answer": "El museo se abrió en 2022 y es el más antiguo de la ciudad."}
    assert events(client.post("/api/analyze", json=spanish))[-1]["report"]["verdict"] == "hallucinated"


def test_inputs_are_validated(client):
    assert client.post("/api/analyze", json={"sources": ["x"], "answer": " "}).status_code == 422
    assert client.post("/api/analyze", json={"sources": [], "answer": "An answer."}).status_code == 422
    assert client.post("/api/analyze", json={"sources": ["x"], "answer": "a" * 5_001}).status_code == 422
    assert client.post("/api/analyze", json={"sources": ["x"], "answer": "y", "extra": 1}).status_code == 422
    assert client.post("/api/analyze", json={"example_id": "nope"}).status_code == 404


@pytest.mark.parametrize("answer", ["...", "!!!", "؟؟؟"])
def test_an_answer_without_words_is_refused_with_a_plain_reason(client, answer):
    for path in ("/api/analyze", "/api/heal"):
        refused = client.post(path, json={"sources": ["She died in 1945."], "answer": answer})
        assert refused.status_code == 422 and "no words" in refused.json()["detail"]
    assert client.post("/api/agent", json={"steps": [{"step": 1, "kind": "answer", "content": answer}]}).status_code == 422


def test_heal_passes_on_the_language_a_media_reader_found(client):
    body = {"sources": ["Madrid 1945"], "answer": "Sí, 1945", "language": "es"}
    assert events(client.post("/api/heal", json=body))[-1]["type"] == "result"
    assert client.engine.heal_hint == "es"


def test_the_engine_heals_with_the_language_it_was_routed_with(monkeypatch):
    monkeypatch.setattr("truth_guardian.web.engine.heal_answer", lambda sample, check: "healed")
    engine = Engine()
    engine.multilingual = object()
    engine.version, engine.tracer, engine.calibration, engine.triage = "v", None, None, None
    short = make_sample("نعم", ["الف باء"])
    assert engine.heal(short, hint="ar") == "healed"
    with pytest.raises(NotChecked):
        engine.heal(short)


def test_each_check_and_each_healing_starts_with_nothing_kept_from_earlier_ones(monkeypatch):
    """D-353: the engine forgets what earlier checks read before each check and each healing, under its lock, so a
    question asked again is thought through again by the models."""
    forgot = []
    monkeypatch.setattr("truth_guardian.web.engine.forget", lambda: forgot.append(1))
    monkeypatch.setattr("truth_guardian.web.engine.analyze_multilingual", lambda *args, **kwargs: "checked")
    monkeypatch.setattr("truth_guardian.web.engine.heal_answer", lambda sample, check: "healed")
    engine = Engine()
    engine.multilingual, engine.multilingual_manifest = object(), {"version": "m"}
    engine.version, engine.tracer, engine.calibration, engine.triage = "v", None, None, None
    short = make_sample("نعم", ["الف باء"])
    assert [engine.analyze(short, hint="ar") for _ in range(2)] == ["checked", "checked"]
    assert engine.heal(short, hint="ar") == "healed" and len(forgot) == 3

def test_only_localhost_host_names_are_served(client):
    assert client.get("/api/health", headers={"host": "evil.example.com"}).status_code == 400


def test_a_hosted_demo_accepts_its_host_and_asks_for_the_access_code(monkeypatch):
    monkeypatch.setenv("TG_ALLOWED_HOSTS", "*.example.org")
    monkeypatch.setenv("TG_ACCESS_CODE", "judge-2027")
    with TestClient(create_app(FakeEngine(), ExampleStore(ROOT), load=False)) as c:
        host = {"host": "truth-guardian.example.org"}
        assert c.get("/api/health", headers=host).status_code == 200
        refused = c.get("/api/examples", headers=host)
        assert refused.status_code == 401 and refused.headers["www-authenticate"].startswith("Basic")
        assert c.get("/api/examples", headers=host, auth=("judge", "wrong")).status_code == 401
        assert c.get("/api/examples", headers=host, auth=("judge", "judge-2027")).status_code == 200
        assert c.get("/api/health", headers={"host": "evil.example.com"}).status_code == 400


def test_heal_returns_every_round_with_its_changes(client):
    found = events(client.post("/api/heal", json={"sources": ["She died in 1945."], "answer": "She died in 2022."}))
    result = found[-1]
    assert [e["round"] for e in found if e["type"] == "check"] == [0, 1]
    assert result["answer"] == "She died in 1945."
    assert [r["report"]["verdict"] for r in result["rounds"]] == ["hallucinated", "grounded"]
    assert result["rounds"][1]["changes"][0]["new"] == "1945"
    assert [r["answer"] for r in result["rounds"]] == ["She died in 2022.", "She died in 1945."]


def test_agent_needs_steps_and_an_answer(client):
    assert client.post("/api/agent", json={"steps": []}).status_code == 422
    steps = [{"step": 1, "kind": "action", "content": "search", "observation": "It opened in 1932."}, {"step": 2, "kind": "answer", "content": "It opened in 2022."}]
    found = events(client.post("/api/agent", json={"question": "When?", "steps": steps, "policy": "lenient"}))
    assert found[-1]["type"] == "result" and client.engine.calls[-1][2] == "lenient"
    assert client.engine.calls[-1][0].documents[0].text == "It opened in 1932."


def test_a_live_run_is_read_again_with_the_whole_file_its_agent_read(client):
    """D-395: a file short enough to be read whole is one tool output of up to about 8,600 characters; cut at 5,000, the
    check after the run would not know what stood at its end."""
    whole = "The bridge is made of grey stone. " * 250 + "It opened in 1932."
    steps = [{"step": 1, "kind": "action", "content": "read: bridge.txt", "observation": whole}, {"step": 2, "kind": "answer", "content": "It opened in 1932."}]
    assert 8_000 < len(whole) < 10_000 and events(client.post("/api/agent", json={"question": "When?", "steps": steps}))[-1]["type"] == "result"
    assert client.engine.calls[-1][0].documents[0].text.endswith("It opened in 1932.")
    assert client.post("/api/agent", json={"steps": [{**steps[0], "content": "x" * 5_001}, steps[1]]}).status_code == 422


def test_a_ready_run_takes_the_documents_the_agent_was_given(client):
    """D-386: Check a ready run takes the documents the agent retrieved, as the Check page takes its sources; an empty
    box is left out and a file's name goes with its text."""
    steps = [{"step": 1, "kind": "thought", "content": "The bridge is 412 metres long."}, {"step": 2, "kind": "answer", "content": "It is 412 metres long."}]
    body = {"question": "How long?", "steps": steps, "sources": ["The bridge is 412 metres long.", "  "], "source_names": ["bridge.pdf", None]}
    assert events(client.post("/api/agent", json=body))[-1]["type"] == "result"
    sample = client.engine.calls[-1][0]
    assert [(d.id, d.text, d.origin) for d in sample.documents] == [("source1", "The bridge is 412 metres long.", "bridge.pdf")]
    assert client.post("/api/agent", json={**body, "sources": ["x"] * 11}).status_code == 422


def test_fool_edit_errors_are_explained(client):
    answers = client.get("/api/fool/answers").json()["items"]
    if not answers:
        pytest.skip("neither the queue of questions nor the Fool-the-Guardian controls are here")
    first = answers[0]["id"]
    assert "does not apply" in client.post("/api/fool/edit", json={"answer_id": first, "kind": "number"}).json()["detail"]
    assert client.post("/api/fool/edit", json={"answer_id": first, "kind": "bogus"}).status_code == 422


def test_fool_tricks_lists_only_the_tricks_that_can_change_the_answer(client):
    """D-188: the fake engine fits no trick (number gives None, the rest are unknown to it), so none is listed."""
    answers = client.get("/api/fool/answers").json()["items"]
    if not answers:
        pytest.skip("neither the queue of questions nor the Fool-the-Guardian controls are here")
    found = client.get(f"/api/fool/tricks/{answers[0]['id']}").json()
    assert found == {"answer_id": answers[0]["id"], "kinds": []}
    assert client.get("/api/fool/tricks/nope").status_code == 404


def test_model_card_reads_the_committed_results(client):
    card = client.get("/api/model-card").json()
    assert 0.8 < card["ragtruth_dev"]["auroc"] < 0.9 and "B1 lexical overlap" in card["baselines"]
    assert card["sources"]["final__ragtruth_dev.json"].startswith("eval/results/")
    assert 0.8 < card["ragtruth_dev"]["fusion_only_auroc"] < 0.95  # 0.904 with P3 and P4 (D-231)
    assert card["locked_test"]["answers"] == 2700 and set(card["locked_halueval"]) == {"qa", "dialogue", "summary"}
    assert card["locked_agenthallu"]["trajectories"] == 462 and 0 < card["locked_agenthallu"]["random"] < card["locked_agenthallu"]["exact"]
    assert 0.6 < card["locked_baselines"]["B1 lexical overlap"]["ragtruth"] < card["locked_test"]["auroc"]


def test_unknown_api_paths_are_not_served_the_app(client):
    assert client.get("/api/nothing").status_code == 404


def test_missing_asset_files_get_a_404_while_page_routes_get_the_app(client):
    assert client.get("/assets/Fool-old.js").status_code == 404
    assert client.get("/layers/missing.html").status_code == 404
    page = client.get("/fool")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]


def test_cached_reports_expire_with_the_model_or_the_brain_source(tmp_path):
    store = ExampleStore(ROOT)
    store.folder = tmp_path
    report = Report(id="x", verdict="grounded", risk=0.1, response_threshold=0.4, sentence_threshold=0.3, claims=[])
    store.store("anne-frank", "m1", report)
    assert store.cached("anne-frank", "m1") == report
    assert store.cached("anne-frank", "m2") is None
    store.code = "changed"
    assert store.cached("anne-frank", "m1") is None


def test_a_damaged_cached_report_counts_as_absent_and_is_replaced(tmp_path):
    store = ExampleStore(ROOT)
    store.folder = tmp_path
    report = Report(id="x", verdict="grounded", risk=0.1, response_threshold=0.4, sentence_threshold=0.3, claims=[])
    for damaged in ('{"model_version": "m1", "code"', "[]"):
        store._path("anne-frank").write_text(damaged, encoding="utf-8")
        assert store.cached("anne-frank", "m1") is None
    store.store("anne-frank", "m1", report)
    assert store.cached("anne-frank", "m1") == report
    assert [p.suffix for p in tmp_path.iterdir()] == [".json"]


def test_a_check_whose_client_left_is_dropped_before_it_runs():
    gone = threading.Event()
    gone.set()
    with pytest.raises(Cancelled):
        Engine().analyze(None, cancelled=gone)
    with pytest.raises(Cancelled):
        Engine().heal(None, cancelled=gone)


def test_setup_runs_the_nli_model_even_when_every_example_is_cached(monkeypatch):
    pairs = []
    monkeypatch.setattr(models, "nli_probabilities", pairs.extend)
    store = SimpleNamespace(examples={}, agents={})
    prepare(FakeEngine(), store)
    assert pairs == []
    prepare(FakeEngine(), store, every_model=True)
    assert len(pairs) == 1


def test_changed_range_finds_the_edit():
    assert _changed_range("She died in 1945.", "She died in 2022.") == (12, 16)
    assert _changed_range("It is big.", "It is not big.") == (6, 10)
    assert _changed_range("It is not big.", "It is big.") == (6, 7)
    assert _changed_range("Same.", "Same.") is None


def test_the_activity_log_follows_a_check_and_leaves_out_the_polling(client):
    """D-210: a check is logged as its start, each stage and its result (verdict and risk); the page's polling of the
    lamps is not a row; the log is shown since a row, downloaded as CSV or JSON, and the project's history read."""
    client.get("/api/health")
    body = {"question": "When?", "sources": ["She died in 1945."], "answer": "She died in 2022.", "task": "qa"}
    events(client.post("/api/analyze", json=body))
    rows = client.get("/api/activity").json()["rows"]
    kinds = [(r["category"], r["action"]) for r in rows]
    assert ("check", "start") in kinds and ("check", "result") in kinds and ("request", "POST /api/analyze") in kinds
    assert ("check", "stage") in kinds
    assert not any(r["action"].startswith("GET /api/health") for r in rows)
    result = next(r for r in rows if r["action"] == "result")
    assert "verdict hallucinated" in result["detail"] and result["ms"] is not None
    last = rows[-1]["id"]
    assert client.get(f"/api/activity?after={last}").json()["rows"] == []
    csv_file = client.get("/api/activity/download?format=csv")
    assert csv_file.headers["content-disposition"].startswith("attachment") and "category" in csv_file.text.splitlines()[0]
    assert isinstance(client.get("/api/activity/download?format=json").json(), list)
    history = client.get("/api/activity/history").json()
    assert history["decisions"] and history["decisions"][0]["id"] == "D-001"


def test_the_guardians_steps_during_an_online_answer_are_rows_of_the_log(client, monkeypatch):
    """D-254: while an online answer is checked, each step of the Guardian's models is a row of the activity log, as on
    /api/analyze, so the judges see the project's models at work."""
    from truth_guardian.pipeline import make_sample
    from truth_guardian.rag import free
    from truth_guardian.rag.answer import Answer

    def online(question, engine, emit=None, cancelled=None, **rest):
        engine.analyze(make_sample("She died in 1945.", ["She died in 1945."], question, sample_id="free"))
        return Answer(status="checked", question=question, searched_for=question, text="She died in 1945.", generator="free-online:groq/x")

    monkeypatch.setattr(free, "answer_free", online)
    events(client.post("/api/ask/free", json={"question": "When did she die?", "local": "not_in_documents"}))
    rows = client.get("/api/activity").json()["rows"]
    assert [r["detail"] for r in rows if r["action"] == "stage" and r["detail"].startswith("guardian")] == ["guardian step=lexical", "guardian step=score", "guardian step=verdict"]


def test_the_activity_log_writes_day_files_and_keeps_questions_short(tmp_path):
    from truth_guardian.web import activity

    log = activity.ActivityLog(tmp_path / "logs")
    log.record("answer", "start", "word " * 200)
    log.changed("guardian", "ready")
    log.changed("guardian", "ready")
    rows = log.everything()
    assert len(rows) == 2 and len(rows[0]["detail"]) <= 400
    assert list((tmp_path / "logs").glob("activity-*.jsonl"))
    assert activity.short("a " * 100, 20).endswith("…")


def test_the_agent_samples_come_a_few_at_a_time_from_a_random_place_with_their_label(client):
    """D-386, the owner: Check a ready run offers every run of TG-Agent dev, a few at a time; a start below zero is a
    random place, the next few follow round the end, and a sample comes with its steps and its dataset label."""
    first = client.get("/api/examples/agents?count=4").json()
    if not first["total"]:
        pytest.skip("TG-Agent dev is not on this computer")
    # Every run of the file is offered (a computer set up anew builds a run less than the 220 measured).
    total = sum(1 for line in (ROOT / "data" / "processed" / "tg_agent_dev.jsonl").open(encoding="utf-8") if line.strip())
    assert first["total"] == total > 200 and len(first["items"]) == 4 and 0 <= first["start"] < total
    assert set(first["items"][0]) == {"id", "title"}
    end = client.get(f"/api/examples/agents?start={total - 2}&count=4").json()
    again = client.get("/api/examples/agents?start=0&count=2").json()
    assert end["start"] == total - 2 and [e["id"] for e in end["items"][2:]] == [e["id"] for e in again["items"]]
    starts = {client.get("/api/examples/agents").json()["start"] for _ in range(12)}
    assert len(starts) > 1  # a random place each time the page opens
    shown = [e["title"] for e in client.get("/api/examples/agents?start=0&count=12").json()["items"]]
    assert len(set(shown)) == len(shown)  # the runs of one question are not offered at once
    e = client.get(f"/api/examples/{first['items'][0]['id']}").json()["example"]
    assert e["agent_steps"] and e["origin"] == "TG-Agent dev" and "category" in e and "responsible_step" in e
    planted = client.get("/api/examples/tgagent-fabricated_fact-ragtruth-14730").json()["example"]
    assert planted["category"] == "synthetic: fabricated fact" and planted["responsible_step"] == 3
    clean = client.get("/api/examples/tgagent-clean-ragtruth-15180").json()["example"]
    assert clean["category"] is None and clean["responsible_step"] is None


def test_an_answer_alone_is_refused_in_words_and_checked_once_a_document_is_given(client):
    """D-386, the owner: text with no step label is sent as a run of one step, the agent's answer. With a document it is
    checked; with no document, question or tool's output there is nothing to check it against, and that is said (it was
    a failure of the server before)."""
    alone = {"steps": [{"step": 1, "kind": "answer", "content": "The bridge is 412 metres long."}], "answer": "The bridge is 412 metres long."}
    for url in ("/api/agent", "/api/agent/judge"):
        refused = client.post(url, json=alone)
        assert refused.status_code == 422 and "document" in refused.json()["detail"]
    assert client.post("/api/agent", json={**alone, "sources": ["  "]}).status_code == 422
    ran = events(client.post("/api/agent", json={**alone, "sources": ["The bridge is 412 metres long."]}))
    assert ran[-1]["type"] == "result"
    assert events(client.post("/api/agent", json={**alone, "question": "How long is the bridge?"}))[-1]["type"] == "result"


def test_given_evidence_goes_with_the_answer_and_never_among_its_sources(client):
    """D-387: Check an answer and Check an agent take the evidence given with an answer, which the engine then checks
    against the sources; an example keeps it too, and it stands in for the sources only when there is none."""
    body = {"question": "When?", "sources": ["It opened in 1998."], "answer": "It opened in 1998.", "evidence": ["It opened in 1850.", "  "]}
    assert client.post("/api/analyze", json=body).status_code == 200
    sample = client.engine.calls[-1][0]
    assert sample.evidence == ["It opened in 1850."] and [d.text for d in sample.documents] == ["It opened in 1998."]
    client.post("/api/analyze", json={"example_id": "anne-frank", "evidence": ["Anne Frank died in 1945."]})
    assert client.engine.calls[-1][0].evidence == ["Anne Frank died in 1945."]
    client.post("/api/analyze", json={"answer": "It opened in 1998.", "evidence": ["It opened in 1998."]})
    assert client.engine.calls[-1][0].documents[0].source == "evidence given"
    run = {"steps": [{"step": 1, "kind": "answer", "content": "It opened in 1998."}], "sources": ["It opened in 1998."], "evidence": ["It opened in 1998."]}
    assert client.post("/api/agent", json=run).status_code == 200 and client.engine.calls[-1][0].evidence == ["It opened in 1998."]
    assert client.post("/api/analyze", json={**body, "evidence": ["x" * 5_001]}).status_code == 422
