"""D-342: a detail of a source sentence changed into another of its kind, or two of its values or names exchanged, raises
the sentence to MISMATCH_SCORE with that source sentence as evidence and the source's word as a Fix-it replacement;
the same thing said, a broader word or a coordination is no finding."""

import pytest
from test_report_and_pipeline import fake_encode, trained_model

from truth_guardian import mismatch
from truth_guardian.overrides import apply_mismatch
from truth_guardian.evaluation import Prediction, SentenceScore
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.signals import SIGNALS, lexical, symbolic
from truth_guardian.text import split_sentences
from truth_guardian.web.engine import ROOT

JS = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"


def check(answer: str, source: str) -> mismatch.MismatchCheck:
    sample = make_sample(answer, [source])
    found = [c for c in mismatch.check_sample(sample, split_sentences(answer)) if c.confirmed]
    return found[0] if found else mismatch.MismatchCheck()


@pytest.mark.parametrize("answer, source, kind, said, there", [
    ("The match lasted 30 hours in the end.", "The match lasted 30 minutes in the end.", "time unit", "hours", "minutes"),
    ("The company earned 2 billion dollars last year.", "The company earned 2 million dollars last year.", "scale", "billion", "million"),
    ("Less than 100 people came to the opening show.", "More than 100 people came to the opening show.", "bound", "Less than", "More than"),
    ("She met the minister at the summit in Geneva.", "He met the minister at the summit in Geneva.", "gender", "She", "He"),
    ("The village lies south of the river near the old mill.", "The village lies north of the river near the old mill.", "compass", "south", "north"),
    ("The game went ahead despite the heavy rain on Sunday.", "The game was called off because of the heavy rain on Sunday.", "cause", "despite", "because of"),
    ("The award went to Vice President Smith at the gala.", "The award went to President Smith at the gala.", "job", "Vice President", "President"),
    ("They serve dinner on the terrace every day.", "They serve lunch on the terrace every day.", "meal", "dinner", "lunch"),
    ("The festival takes place in March each year in Lyon.", "The festival takes place in June each year in Lyon.", "month", "March", "June"),
])
def test_a_word_of_one_family_changed_in_its_place_is_found_with_the_source_word(answer, source, kind, said, there):
    found = check(answer, source)
    assert found.kind == kind and found.original == said and found.replacement == there and found.evidence == source
    assert found.detail == f'"{said}" where the source sentence it restates has "{there}"'
    start, end = found.spans[0]
    assert answer[start:end] == said


@pytest.mark.parametrize("answer, source, one, two", [
    ("Revenue rose from 35 to 20 million over the decade.", "Revenue rose from 20 to 35 million over the decade.", "35", "20"),
    ("The company moved from Denver to Toronto in 2004.", "The company moved from Toronto to Denver in 2004.", "Denver", "Toronto"),
])
def test_two_values_or_names_the_other_way_round_are_an_exchange(answer, source, one, two):
    found = check(answer, source)
    assert found.kind == "swap" and [answer[a:b] for a, b in found.spans] == [one, two]
    assert found.detail == f'"{one}" and "{two}" are exchanged: the source sentence it restates has them the other way round'


@pytest.mark.parametrize("answer, source", [
    ("The match lasted 30 minutes in the end.", "The match lasted 30 minutes in the end."),  # the same
    ("His children run the family bakery in Leeds.", "His sons run the family bakery in Leeds."),  # a broader word
    ("The doctor treated the patient overnight at the clinic.", "The surgeon treated the patient overnight at the clinic."),
    ("Her dad opened the shop on Main Street in 1990.", "Her father opened the shop on Main Street in 1990."),  # one meaning
    ("The show starts in the evening at the theatre.", "The show starts at night at the theatre."),
    ("Smith and Jones met the mayor on Friday.", "Jones and Smith met the mayor on Friday."),  # a coordination
    ("The match was won by Smith and later by Jones at home.", "The match was won by Jones and Smith at home."),
    ("The 41-year-old mother was arrested after police found her son in the woods.",  # whose tie?
     "Police arrested Parler, who is 41, after she left her 21-year-old son in the woods."),
    ("Her brother, Josh, has three children.", "Eldest Duggar son Josh has three children."),
    ("The bridge is over the river near the station.", "The bridge is under repair near the station."),  # "over" bounds no number
    ("The museum opens in May every year.", "The museum may open every year."),  # a month only with its capital
])
def test_the_same_thing_said_a_broader_word_or_no_order_is_no_finding(answer, source):
    assert not check(answer, source).confirmed


def test_nothing_is_said_when_another_source_sentence_says_what_the_answer_says():
    source = "The match lasted 30 minutes in the end. The final lasted 30 hours in the end."
    assert not check("The match lasted 30 hours in the end.", source).confirmed
    # A month anywhere in the sources may be the answer's.
    assert not check("The top band will be announced in December 2023.", "The top band was ranked in October 2023. "
                     "The winner will be named on December 15, 2023.").confirmed


def test_a_unit_beside_another_number_or_a_negated_bound_is_left_to_the_other_checks():
    assert not check("He died a week later in the city hospital.", "He died seven days later in the city hospital.").confirmed
    assert not check("Have less than 3,700 dollars in gross income.", "She did not have gross income of more than 3,700 dollars.").confirmed
    assert check("She had less than 3,700 dollars in gross income.", "She had more than 3,700 dollars in gross income.").kind == "bound"


def prediction(*scores: float) -> Prediction:
    sentences = [SentenceScore(start=10 * i, end=10 * i + 9, score=s) for i, s in enumerate(scores)]
    return Prediction(id="x", score=max(scores), sentences=sentences)


def test_a_finding_raises_its_sentence_and_the_answer_to_the_rule_score():
    rows = [{"start": 0, "end": 9, "mis_confirmed": 0}, {"start": 10, "end": 19, "mis_confirmed": 1}]
    raised = apply_mismatch(prediction(0.1, 0.2), rows)
    assert [s.score for s in raised.sentences] == [0.1, mismatch.MISMATCH_SCORE] and raised.score == mismatch.MISMATCH_SCORE
    assert apply_mismatch(prediction(0.1, 0.2), rows[:1]).score == 0.2


def test_the_report_names_the_changed_word_shows_its_source_and_offers_it_as_the_fix():
    answer = "The company earned 2 billion dollars last year."
    source = "The company earned 2 million dollars last year."
    sample = make_sample(answer, [source])
    base = {"lexical": lexical, "symbolic": symbolic}
    report = analyze(sample, trained_model(), use_polarity=False, signal_fns={**base, "mismatch": SIGNALS["mismatch"][1]}, encode=fake_encode)
    claim = report.claims[0]
    assert report.risk >= mismatch.MISMATCH_SCORE and claim.status != "supported"
    assert claim.explanation == 'it changes a detail of the source: "billion" where the source sentence it restates has "million"'
    assert claim.evidence.text == source
    assert [(f.original, f.replacement) for f in claim.fixes] == [("billion", "million")]


def test_the_check_runs_by_default_and_the_page_has_its_words_in_every_language():
    assert "mismatch" in SIGNALS
    page = (JS / "report.js").read_text(encoding="utf-8")
    assert '[/^it changes a detail of the source: (?<d>.*)$/s, "changes"]' in page
    strings = (JS / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.sv.changes", "html.sv.x.changed", "html.sv.x.exchanged"):
        assert strings.count(f'"{key}":') == 7
