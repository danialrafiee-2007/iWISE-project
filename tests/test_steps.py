"""D-434: a check tells the page which steps it will take, and what each gave to the next ones, so that a box of the
diagram can be opened and read. Telling changes nothing of the report, and what fails in it never stops a check."""

import json
from pathlib import Path

import pytest
from test_report_and_pipeline import SOURCE, fake_encode, trained_model

from truth_guardian import persian, steps
from truth_guardian.pipeline import analyze, analyze_persian, make_sample
from truth_guardian.report import LanguageReport
from truth_guardian.signals import lexical, symbolic
from truth_guardian.steps import Steps
from truth_guardian.text import split_sentences

RIGHT = make_sample("Anne Frank died in 1945 in Bergen-Belsen.", [SOURCE])
WRONG = make_sample("Anne Frank died in 2022 in Bergen-Belsen. The camp was liberated weeks later.", [SOURCE])


class Told(Steps):
    def __init__(self):
        self.began, self.out, self.took, self.planned = [], {}, {}, None
        super().__init__(self.began.append, self._gave, self._plan)

    def _gave(self, stage, out, took):
        self.out[stage], self.took[stage] = out, took

    def _plan(self, stages):
        self.planned = stages


def check(sample, told, **more):
    fns = {"lexical": lexical, "symbolic": symbolic, **more}
    return analyze(sample, trained_model(), use_polarity=False, signal_fns=fns, encode=fake_encode, progress=told)


def tokens(sample, sentences):
    return [{"det_max": 0.9, "det_tokens": [[s.start, s.start + 4, 0.9]]} for s in sentences]


def test_the_steps_to_come_are_told_first_in_the_order_they_are_taken():
    told = Told()
    check(WRONG, told, detector=tokens)
    assert told.planned == ["lexical", "symbolic", "detector", "score", "claims", "checks", "verdict"]
    assert told.began == told.planned


def test_tg1_is_planned_after_the_score_when_p4_reads_the_answer():
    told = Told()
    check(RIGHT, told, detector=tokens, p4=lambda _, sentences: [{"p4_risk": 0.1, "p4_tokens": []} for _ in sentences])
    assert told.planned == ["lexical", "symbolic", "p4", "score", "detector", "claims", "checks", "verdict"]
    assert "detector" not in told.began and "detector" not in told.out  # nothing flagged: it was not needed


def test_each_step_gives_what_it_found_for_each_sentence():
    told = Told()
    report = check(WRONG, told, detector=tokens)
    assert set(told.out) == {"answer", "sources", *told.began}
    assert told.out["answer"]["sentences"] == ["Anne Frank died in 2022 in Bergen-Belsen.", "The camp was liberated weeks later."]
    assert told.out["sources"]["sources"] == [{"name": "source1", "sentences": 2, "words": 13}]
    assert told.out["symbolic"]["rows"][0]["numbers"] == [1, 1] and told.out["symbolic"]["rows"][0]["words"] == [["2022", 19, 23]]
    assert told.out["symbolic"]["rows"][1]["numbers"] == [0, 0] and told.out["symbolic"]["rows"][1]["words"] == []
    assert 0 < told.out["lexical"]["rows"][0]["value"] <= 1
    score = told.out["score"]
    assert [r["value"] for r in score["rows"]] == [pytest.approx(c.risk, abs=1e-3) for c in report.claims]
    assert score["rows"][0]["flagged"] and not score["rows"][1]["flagged"]
    assert score["answer"]["value"] == pytest.approx(report.risk, abs=1e-3)
    assert score["lines"] == {"answer": report.response_threshold, "sentence": report.sentence_threshold}
    claims = told.out["claims"]["rows"]
    assert claims[0]["flagged"] and claims[0]["fixes"] == [["2022", "1945"]] and claims[0]["closest"] == "Anne Frank died in 1945 in Bergen-Belsen."
    assert told.out["verdict"] == {"verdict": report.verdict, "risk": pytest.approx(report.risk, abs=1e-3), "line": report.response_threshold, "grade": report.card.grade}


def test_a_rule_that_raises_the_risk_shows_the_score_before_and_after():
    told = Told()
    changed = lambda _, sentences: [{
        "mis_confirmed": int(i == 1), "mis_kind": "direction", "mis_spans": [[sentences[1].start, sentences[1].start + 8]] if i == 1 else [],
        "mis_original": "later" if i == 1 else "", "mis_replacement": "earlier" if i == 1 else "", "mis_evidence": "The camp…" if i == 1 else "", "mis_detail": "",
    } for i in range(len(sentences))]
    check(WRONG, told, mismatch=changed)
    row = told.out["mismatch"]["rows"]
    assert row[0] == {"found": False}
    assert row[1] == {"found": True, "words": [["The camp", 0, 8]], "from": "later", "to": "earlier", "evidence": "The camp…"}
    score = told.out["score"]["rows"][1]
    assert score["value"] > score["before"]


def test_every_signal_of_the_engine_has_an_output_the_page_can_send():
    from truth_guardian.signals import SIGNALS

    sentence = [type("S", (), {"start": 0, "end": 4, "text": "Four"})()]
    for name in SIGNALS:
        if name in ("nli", "nli_large", "lettuce"):  # kept for measuring only, in no shipped model
            continue
        assert name in steps.ROWS, name
        assert json.dumps(steps.rows(name, "Four", sentence, [{}]))  # an older cached row without a field


def test_each_step_s_own_time_is_told_also_when_the_models_ran_side_by_side(monkeypatch):
    import time

    def slow(seconds, key):
        def fn(_, sentences):
            time.sleep(seconds)
            return [{key: 0.5} for _ in sentences]
        return fn

    monkeypatch.setattr("truth_guardian.pipeline._side_by_side", lambda: True)
    told = Told()
    check(RIGHT, told, hhem=slow(0.3, "hhem_consistency"), p3=slow(0.2, "p3_risk"))
    assert told.took["hhem"] >= 0.29 and 0.19 <= told.took["p3"] < 0.29  # p3 was read while hhem was: not "0.0 s"


def test_the_report_is_the_same_whether_or_not_anyone_listens():
    quiet = check(WRONG, None, detector=tokens)
    assert check(WRONG, Told(), detector=tokens) == quiet
    stages = []
    assert check(WRONG, stages.append, detector=tokens) == quiet  # a plain function is still told each step
    assert stages == ["lexical", "symbolic", "detector", "score", "claims", "checks", "verdict"]


def test_what_fails_in_telling_never_stops_a_check(monkeypatch, caplog):
    monkeypatch.setitem(steps.ROWS, "symbolic", lambda answer, row: 1 / 0)
    told = Told()
    assert check(RIGHT, told).verdict == "grounded"
    assert told.out["symbolic"] is None and told.out["lexical"] is not None
    assert "symbolic" in caplog.text


def test_a_quantity_read_in_the_answer_s_unit_is_told_as_the_source_has_it():
    told = Told()
    check(make_sample("The bridge is 650 m long.", ["The bridge is 0.65 km long."]), told)
    said = json.dumps(told.out, ensure_ascii=False)
    assert "0.65 km" in said and "(0.65 km)" not in said


def test_the_persian_check_tells_its_steps(monkeypatch):
    monkeypatch.setattr(persian, "rows", lambda _, sentences: [{"det_max": 0.8, "det_tokens": [[s.start, s.start + 3, 0.8]], "det_threshold": 0.5} for s in sentences])
    monkeypatch.setattr(persian, "thresholds", lambda: {"answer": 0.5, "word": 0.5})
    monkeypatch.setattr(persian, "version", lambda: "v")
    told = Told()
    sample = make_sample("این پل در سال ۱۳۷۷ باز شد.", ["این پل در سال ۱۳۷۸ باز شد."])
    analyze_persian(sample, LanguageReport(check="persian", answer="fa", sources=["fa"], guessed=False, measured=True), told)
    assert told.planned == ["persian", "verdict"]
    assert told.out["persian"]["rows"][0] == {"found": False, "value": 0.8, "words": [["این", 0, 3]]}
    assert told.out["verdict"]["verdict"] == "hallucinated"


def test_the_evidence_given_with_the_answer_is_the_last_step_when_there_is_some():
    told = Told()
    told.then = ("given",)
    check(RIGHT, told)
    assert told.planned[-1] == "given"


def test_the_page_is_sent_the_plan_and_what_each_step_gave(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from test_web_api import FakeEngine

    from truth_guardian.web.app import create_app
    from truth_guardian.web.engine import ROOT
    from truth_guardian.web.examples import ExampleStore

    class Telling(FakeEngine):
        def analyze(self, sample, profile=None, policy="strict", progress=None, cancelled=None, hint=None):
            listener = Steps.of(progress)
            listener.plan(["lexical", "score", "verdict"])
            report = super().analyze(sample, profile, policy, listener, cancelled, hint)
            listener.gave("lexical", lambda: {"rows": [{"value": 0.25}]}, 0.0123)
            return report

    client = TestClient(create_app(Telling(), ExampleStore(ROOT), load=False))
    sent = {"answer": "Anne Frank died in 1945.", "sources": [SOURCE]}
    events = [json.loads(line) for line in client.post("/api/analyze", json=sent).text.splitlines()]
    assert events[0] == {"type": "plan", "steps": ["lexical", "score", "verdict"]}
    assert {"type": "output", "stage": "lexical", "out": {"rows": [{"value": 0.25}]}, "took": 0.012} in events
    assert [e["stage"] for e in events if e["type"] == "stage"] == ["lexical", "score", "verdict"] and events[-1]["type"] == "result"
    files = [{"name": "a.txt", "parts": [SOURCE]}]
    group = {"files": files, "samples": [{"key": k, "answer": "Anne Frank died in 1945.", "files": [0]} for k in (0, 1)], "run": [0, 1]}
    told = [json.loads(line)["type"] for line in client.post("/api/groups/check", json=group).text.splitlines()]
    assert "stage" in told and not {"plan", "output"} & set(told)  # a group's table draws no diagram


def test_the_engine_tells_the_given_evidence_last(monkeypatch):
    from truth_guardian.web.engine import Engine

    engine, told = Engine.__new__(Engine), Told()
    from test_web_api import FakeEngine
    import threading

    engine._lock = threading.Lock()
    monkeypatch.setattr(Engine, "_read", lambda self, sample, profile, policy, progress, hint: FakeEngine().analyze(sample, progress=progress))
    monkeypatch.setattr("truth_guardian.web.engine.forget", lambda: None)
    engine.analyze(make_sample("Anne Frank died in 1945.", [SOURCE], evidence=["Anne Frank died in 1945 in Bergen-Belsen."]), progress=told)
    assert told.began[-1] == "given" and told.out["given"] == {"pieces": [{"text": "Anne Frank died in 1945 in Bergen-Belsen.", "status": "quoted"}], "as_source": False}


def test_a_marked_word_keeps_its_own_place_in_its_sentence():
    """The same letters may stand earlier in the sentence, as the 19 in 2019 (D-434's review)."""
    answer = "The shop is old. In 2019 it opened 19 shops."
    s = split_sentences(answer)[1]
    at = answer.rindex("19")
    assert steps.ROWS["symbolic"](answer, s, {"sym_numbers": 2, "sym_numbers_unmatched": 1, "sym_spans": [[at, at + 2]]})["words"] == [["19", 18, 20]]
    assert s.text[18:20] == "19"


def test_a_number_that_stands_only_elsewhere_is_told_as_the_score_reads_it():
    """misplaced() (D-399) changes the rows of the numbers' step at the start of the score."""
    long = " ".join(f"Part {i} of the guide tells of the garden and its trees." for i in range(400))
    guide = f"The check of an answer takes 9 seconds on a laptop processor. {long} The tour of the house takes 25 minutes on foot."
    told = Told()
    sample = make_sample("The check of an answer takes 25 seconds on a laptop processor.", [guide])
    check(sample, told, p3=lambda _, sentences: [{"p3_risk": 0.95} for _ in sentences])
    row = told.out["symbolic"]["rows"][0]
    assert row == {"numbers": [1, 0], "names": [0, 0], "elsewhere": 1, "words": [["25", 29, 31]]}


def test_the_score_before_the_rules_is_the_fusion_model_s_own(monkeypatch):
    """whole_answer() moves the risk of a one-sentence answer to its sentence's: that is no longer the model's word."""
    from truth_guardian import pipeline

    seen = []
    real = pipeline.whole_answer
    monkeypatch.setattr(pipeline, "whole_answer", lambda prediction, lines: (seen.append(prediction.score), real(prediction, lines).model_copy(update={"score": 0.77}))[1])
    told = Told()
    check(RIGHT, told)
    assert told.out["score"]["answer"] == {"before": round(seen[0], 4), "value": 0.77}


def test_tg1_asked_after_the_score_marks_the_words_the_report_marks(monkeypatch):
    from truth_guardian import detector

    monkeypatch.setattr(detector, "word_threshold", lambda: 0.4)
    monkeypatch.setattr(detector, "thresholds", lambda: {"suspect": 0.75, "gated": 0.4})
    found = lambda sample, sentences: [{"det_max": 0.6, "det_tokens": [[s.start, s.start + 4, 0.6]]} for s in sentences]
    told = Told()
    check(WRONG, told, detector=found, p4=lambda _, sentences: [{"p4_risk": 0.9, "p4_tokens": []} for _ in sentences])
    flagged = [row["flagged"] for row in told.out["score"]["rows"]]
    assert told.planned.index("detector") > told.planned.index("score") and True in flagged
    assert [bool(row["words"]) for row in told.out["detector"]["rows"]] == flagged


def test_the_persian_step_tells_the_changed_sign(monkeypatch):
    """The detector reads 5 for -5 as the same word; the rule of D-407 finds it, and the verdict rests on it."""
    monkeypatch.setattr(persian, "rows", lambda sample, sentences: [{"det_max": 0.02, "det_tokens": [], "det_threshold": 0.5} for _ in sentences])
    monkeypatch.setattr(persian, "thresholds", lambda: {"answer": 0.5, "word": 0.5})
    monkeypatch.setattr(persian, "version", lambda: "test")
    told = Told()
    sample = make_sample("دمای هوا دیشب ۵ درجه بود.", ["دمای هوا دیشب -۵ درجه بود."])
    report = analyze_persian(sample, LanguageReport(check="persian", answer="fa", sources=["fa"], guessed=False, measured=True), told)
    row = told.out["persian"]["rows"][0]
    assert report.verdict == "hallucinated" and row["found"] and row["value"] == round(report.risk, 4)
    assert [w for w, *_ in row["words"]] == ["۵"] and row["to"].replace("−", "-") == "-۵"


def test_the_sources_are_counted_as_they_were_given():
    """The check reads "650 m" as "0.65 km (650 m)" beside an answer in kilometres: two words more."""
    told = Told()
    check(make_sample("The bridge is 0.65 km long.", ["The bridge is 650 m long."]), told)
    assert told.out["sources"]["sources"] == [{"name": "source1", "sentences": 1, "words": 6}]


def test_nothing_is_worked_out_when_nobody_listens(monkeypatch):
    def never(*_):
        raise AssertionError("worked out for nobody")

    for name in ("answer", "sources", "rows", "score", "claims", "checks", "verdict"):
        monkeypatch.setattr(steps, name, never)
    assert check(WRONG, None).claims


def test_the_game_s_check_tells_its_steps_as_the_page_s_own_does():
    app = (Path(steps.__file__).parent / "web" / "app.py").read_text(encoding="utf-8")
    assert app.count("telling(emit, started)") == 2 and app.count('"type": "plan"') == 1
