"""The two faults of the short-answer check: a wrong extra detail it overwrote, and a right answer to half of a
two-part question it called a hallucination (D-390)."""

import json
import re
from pathlib import Path

import pytest

from truth_guardian import shortanswer
from truth_guardian.evaluation import Prediction, SentenceScore
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.signals import lexical, symbolic

from test_report_and_pipeline import fake_encode, trained_model

BRIDGE = ["The Port Alder bridge opened in 1998.", "The Port Alder bridge is 650 metres long and was designed by Helen Ward."]
LINES = {"response": 0.42, "sentence": 0.48}


@pytest.mark.parametrize("question, expected", [
    ("When did the bridge open and who designed it?", ["When did the bridge open?", "Who designed it?"]),
    ("When did the bridge open, and how long is it?", ["When did the bridge open?", "How long is it?"]),
    ("When and where was Helen Ward born?", ["When was Helen Ward born?", "Where was Helen Ward born?"]),
    ("When did the bridge open? Who designed it?", ["When did the bridge open?", "Who designed it?"]),
    ("In what year did it open and by whom was it designed?", ["In what year did it open?", "By whom was it designed?"]),
    ("When did the bridge open?", ["When did the bridge open?"]),
    ("Who designed the bridge and the tower?", ["Who designed the bridge and the tower?"]),
    ("Which man and woman designed it?", ["Which man and woman designed it?"]),
    ("The engineer and who else designed it?", ["The engineer and who else designed it?"]),
    ("Who led the club and for whom an article was published?", ["Who led the club and for whom an article was published?"]),
    ("What ranks teams and of which one northern team is last?", ["What ranks teams and of which one northern team is last?"]),
    ("Who led the club and in which two cities did it play?", ["Who led the club?", "In which two cities did it play?"]),
    ("How many people work there and in how many factories?", ["How many people work there?", "In how many factories?"]),
    ("¿Cuándo se abrió y quién lo diseñó?", ["¿Cuándo se abrió y quién lo diseñó?"]),
])
def test_a_question_of_two_parts_is_read_as_two_questions(question, expected):
    assert shortanswer.parts(question) == expected


def test_a_detail_the_engine_found_wrong_is_never_lowered():
    prediction = Prediction(id="x", score=0.63, sentences=[SentenceScore(start=0, end=26, score=0.1), SentenceScore(start=27, end=49, score=0.92)])
    rows = [{"sym_numbers_unmatched": 0}, {"sym_numbers_unmatched": 1}]
    out = shortanswer.apply(prediction, 0.03, LINES, rows)
    assert out.sentences[0].score < 0.1 and out.sentences[1].score == pytest.approx(0.92)  # only the wrong one keeps its risk
    assert out.score >= 0.63
    plain = shortanswer.apply(prediction, 0.03, LINES, [{"sym_numbers_unmatched": 0}] * 2)
    assert plain.score < 0.1 and max(s.score for s in plain.sentences) < 0.1  # nothing found wrong: the check decides alone
    worse = shortanswer.apply(prediction, 0.99, LINES, rows)
    assert worse.score > 0.9 and min(s.score for s in worse.sentences) > 0.9  # an answer to another question stays one


@pytest.mark.parametrize("rule", shortanswer.RULES)
def test_what_a_rule_confirmed_wrong_stays_wrong(rule):
    """The app's own sample sleep-trial: "some participants" in the source, "Most participants" in the answer. The
    overclaim rule confirmed it and the check wiped it."""
    prediction = Prediction(id="x", score=0.60, sentences=[SentenceScore(start=0, end=39, score=0.70), SentenceScore(start=40, end=65, score=0.12)])
    out = shortanswer.apply(prediction, 0.15, LINES, [{rule: 1}, {rule: 0}])
    assert out.score >= LINES["response"] and out.sentences[0].score >= 0.70 and out.sentences[1].score < LINES["sentence"]


def test_the_report_keeps_a_wrong_extra_number_and_lets_half_an_answer_pass(monkeypatch):
    def risk(sample, question=None):
        return 0.99 if " and who " in (question or sample.question) or "designed" in (question or sample.question) else 0.02

    monkeypatch.setattr(shortanswer, "available", lambda folder=None: True)
    monkeypatch.setattr(shortanswer, "version", lambda: "p6-test")
    monkeypatch.setattr(shortanswer, "risk", risk)
    check = lambda answer, question: analyze(
        make_sample(answer, BRIDGE, question), trained_model(), use_polarity=False,
        signal_fns={"lexical": lexical, "symbolic": symbolic}, encode=fake_encode)
    wrong = check("The bridge opened in 1998 and is 900 metres long.", "When did the bridge open?")
    assert wrong.verdict != "grounded" and wrong.claims[0].status != "supported"
    half = check("The bridge opened in 1998 and is 650 metres long.", "When did the bridge open and who designed it?")
    assert half.verdict == "grounded" and half.short_answer.unanswered == ["Who designed it?"]
    right = check("The bridge opened in 1998 and is 650 metres long.", "When did the bridge open?")
    assert right.verdict == "grounded" and right.short_answer.unanswered == []


def test_a_part_is_named_only_when_the_whole_question_is_not_read_as_answered(monkeypatch):
    readings = {"When did the bridge open and who designed it?": 0.02, "When did the bridge open?": 0.7, "Who designed it?": 0.01}
    monkeypatch.setattr(shortanswer, "risk", lambda sample, question=None: readings[question or sample.question])
    full = make_sample("1998 and Helen Ward", BRIDGE, "When did the bridge open and who designed it?")
    assert shortanswer.read(full) == (0.01, [])
    readings["When did the bridge open and who designed it?"] = 0.9
    assert shortanswer.read(full) == (0.01, ["When did the bridge open?"])


def test_the_pages_tell_the_measured_figures_of_the_second_training():
    """Every figure of TG6 on the site, in the README, NOTICE and the licences is the one its result files hold."""
    root = Path(__file__).resolve().parents[1]
    js = {n: (root / "src" / "truth_guardian" / "web" / "static_html" / "js" / f"{n}.js").read_text(encoding="utf-8") for n in ("about", "arch-data", "credits", "i18n", "report")}
    told = json.loads((root / "eval" / "results" / "tg6_round_two_20261212.json").read_text(encoding="utf-8"))
    five = json.loads((root / "eval" / "results" / "short_answers_p6_dev.json").read_text(encoding="utf-8"))
    assert five["model"].endswith(told["weights_sha256"]["in_use"][:12])
    auroc = {code: f"{v['auroc']:.3f}" for code, v in five["languages"].items()}
    others = sorted(v for code, v in auroc.items() if code != "en")
    assert f"short answers {min(v['auroc'] for v in five['languages'].values()):.2f}–{max(v['auroc'] for v in five['languages'].values()):.2f}" in js["credits"]
    for code, name in (("en", "English"), ("es", "Spanish"), ("ar", "Arabic"), ("ru", "Russian"), ("zh", "Chinese")):
        assert re.search(rf'"TG6 · short answers, {name}", "60", "0\.\d+", "{auroc[code]}"', js["credits"]), name
        assert re.search(rf"{name} 0\.\d+ → {auroc[code]}", js["arch-data"]), name
    texts = {"README.md": " to ", "NOTICE": " to ", "docs/MODEL_LICENSES.md": " to "}
    for name, to in texts.items():
        text = (root / name).read_text(encoding="utf-8").replace("\n  ", " ")
        assert auroc["en"] in text and f"four other languages {others[0]}{to}{others[-1]}" in text and "94%" in text, name
    assert f"English 0.495 → {auroc['en']}, four other languages {others[0]} to {others[-1]}" in js["about"]
    judged = told["judged"]
    before, now = judged["before"], judged["in_use"]
    share = [round(100 * x["right"] / judged["answers"], 1) for x in (before, now)]
    assert f'TG6)", "{judged["answers"]:,}", "{share[0]}%", "{share[1]}%"]' in js["credits"]
    for line in ("html.ag.t_p6", "html.pg.role.p6hard", "html.pg.m.p6hard", "html.ag.g_sread", "panels.unanswered"):
        assert js["i18n"].count(f'"{line}":') == 7, line
    for line in (x for x in js["i18n"].splitlines() if '"html.ag.t_p6":' in x):
        assert re.search("94\\s?%|۹۴٪", line) and re.search("73\\s?%|۷۳٪", line) and "D-390" in line, line
    assert sum("tg6_round_two_20261212.json" in x for x in js["i18n"].splitlines() if '"html.ab.note.checks":' in x) == 7
    assert 'tr("panels.unanswered", { x })' in js["report"]
    steps = {x["id"]: x["steps"][-1] for x in json.loads((root / "eval" / "results" / "progress.json").read_text(encoding="utf-8"))["lines"] if "steps" in x}
    assert steps["p6"]["after"] == float(auroc["en"])
    assert (steps["p6hard"]["before"], steps["p6hard"]["after"]) == (round(before["share_right"], 3), round(now["share_right"], 3))
