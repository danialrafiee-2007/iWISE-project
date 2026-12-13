import pytest

from truth_guardian.correct import _format_like, apply, suggest
from truth_guardian.schema import Sample
from truth_guardian.text import split_sentences


def make_sample(answer: str, documents: list[tuple[str, str]]) -> Sample:
    return Sample.model_validate({
        "id": "x",
        "documents": [{"id": i, "text": t} for i, t in documents],
        "answer": answer,
        "meta": {"dataset": "unit", "task": "summary", "split": "dev", "group_id": "g"},
    })


def first_sentence_suggestions(sample: Sample):
    return suggest(sample, split_sentences(sample.answer)[0])


def test_wrong_year_is_replaced_from_matching_source_sentence():
    sample = make_sample(
        "Anne Frank died in 2022 in Bergen-Belsen.",
        [("article", "The museum opened in 1960. Anne Frank died in 1945 in Bergen-Belsen, weeks before liberation.")],
    )
    (s,) = first_sentence_suggestions(sample)
    assert (s.original, s.replacement, s.kind) == ("2022", "1945", "number")
    assert "Bergen-Belsen" in s.evidence
    assert apply(sample.answer, [s]) == "Anne Frank died in 1945 in Bergen-Belsen."


def test_number_with_matching_context_is_preferred():
    sample = make_sample("The cafe has 5 stars from 120 reviews.", [("business", "business_stars: 4.5\nreview_count: 87\nThe cafe has 3 stars on another site.")])
    suggestions = {s.original: s.replacement for s in first_sentence_suggestions(sample)}
    assert suggestions["5"] == "3"


def test_closing_time_keeps_answer_style():
    assert _format_like("10", "21:0") == "9"
    assert _format_like("9:45", "21:30") == "9:30"
    assert _format_like("21:45", "21:30") == "21:30"
    sample = make_sample("It closes at 10 pm on Fridays.", [("business", "hours Friday: 8:0-21:0")])
    (s,) = first_sentence_suggestions(sample)
    assert s.replacement == "9"
    sample = make_sample("It opens at 7 am on Fridays.", [("business", "hours Friday: 8:0-21:0")])
    (s,) = first_sentence_suggestions(sample)
    assert s.replacement == "8"


def test_wrong_person_replaced_by_same_entity_type():
    sample = make_sample(
        "Robert Downey Jr. starred in Zodiac with Tom Hanks.",
        [("k", "Robert Downey Jr. starred in Zodiac with Jake Gyllenhaal.")],
    )
    by_original = {s.original: s for s in first_sentence_suggestions(sample)}
    assert by_original["Tom Hanks"].replacement == "Jake Gyllenhaal"


def test_unspecified_attribute_suggests_removal_with_source_line():
    sample = make_sample("The cafe offers free parking.", [("business", "name: Cafe\nattributes BusinessParking: not specified")])
    (s,) = first_sentence_suggestions(sample)
    assert s.replacement is None and s.kind == "null"
    assert s.evidence == "attributes BusinessParking: not specified"


def test_clean_sentence_has_no_suggestions():
    sample = make_sample("Paris is the capital of France.", [("d", "Paris is the capital of France.")])
    assert first_sentence_suggestions(sample) == []


def number_fix(answer: str, source: str, number: str) -> str | None:
    """What Fix-it proposes for a number of the answer's first sentence."""
    (found,) = [s for s in first_sentence_suggestions(make_sample(answer, [("d", source)])) if s.original == number]
    return found.replacement


@pytest.mark.parametrize("answer, source, number", [
    ("A ticket for adults costs 25 euros.", "A ticket for children costs 8 euros. Adults pay at the desk.", "25"),
    ("The South Bridge is 650 m long.", "The North Bridge is 600 m long. The South Bridge opened in 1998.", "650"),
    ("The winter course lasts 12 weeks.", "The summer course lasts 9 weeks.", "12"),
    ("The Paris office has 80 employees.", "The London office has 120 employees.", "80"),
    ("The red wine costs 18 euros.", "The white wine costs 14 euros.", "18"),
    ("Dogs need 60 minutes of exercise.", "Cats need 15 minutes of exercise.", "60"),
    # no near family, but the two sentences say the same except for this one word
    ("Students pay 15 euros.", "Teachers pay 22 euros.", "15"),
    ("The library holds 70 rare maps.", "The library holds 300 rare coins.", "70"),
])
def test_the_number_of_another_subject_is_not_proposed(answer, source, number):
    """D-401: the words beside the two numbers are the same, so it was proposed with full confidence, and Heal put it in."""
    assert number_fix(answer, source, number) is None


def test_the_number_of_another_thing_counted_is_not_proposed():
    assert number_fix("The hotel has 55 employees.", "The hotel has 40 rooms.", "55") is None
    assert number_fix("The hotel has 55 employees.", "The hotel has 40 workers.", "55") == "40"


def test_the_same_subject_in_other_words_still_gets_its_number():
    blue = "If both parents have blue eyes there is a 99% chance for the kid to be blue-eyed."
    assert number_fix("If both parents have blue eyes, there is a 36% chance for the child to have blue eyes.", blue, "36") == "99"
    assert number_fix("Plug in your iPhone and let it charge for up to 5 hours.", "Plug in your device and let it charge for up to 1 hours.", "5") == "1"
    assert number_fix("Let the steak rest for 54 minutes.", "Let the steak rest for 10 min.", "54") == "10"
    assert number_fix("The course lasts 12 weeks.", "The course runs 9 weeks.", "12") == "9"
    assert number_fix("The painting was sold for 90 dollars.", "The painting was bought for 70 dollars.", "90") == "70"
    # a sign or a small word after the number is no other thing counted
    assert number_fix("Increase the oven temperature to 962°F.", "Increase the oven temperature to 400 degrees F.", "962") == "400"
    assert number_fix("Cameron Hardin of Big Brother 38 has revealed his thoughts.", "Big Brother 25 fan Cameron Hardin reveals his thoughts.", "38") == "25"


def test_a_number_with_no_word_beside_it_in_common_is_a_guess_and_not_proposed():
    source = "A person who drives for a single hour burns calories; the museum sold 300 of its old maps."
    assert number_fix("The museum owns 682 paintings.", source, "682") is None


def test_a_number_is_not_chosen_among_several_the_sources_give_there():
    reviews = "Visitor one gave the cafe 5 stars in May. Visitor two gave the cafe 3 stars in June."
    assert number_fix("Visitors gave the cafe 4 stars.", reviews, "4") is None
    assert number_fix("Visitors gave the cafe 4 stars.", "Visitor one gave the cafe 5 stars in May. Visitor two gave the cafe 5 stars in June.", "4") == "5"
    # a sentence that says clearly more of what the claim says is no toss-up
    trains = "The night train to Oslo takes 9 hours. The bus to the airport takes 2 hours."
    assert number_fix("The night train to Oslo takes 7 hours.", trains, "7") == "9"


def test_a_claim_with_no_number_to_propose_still_names_the_closest_sentence():
    sample = make_sample("A ticket for adults costs 25 euros.", [("d", "A ticket for children costs 8 euros. Adults pay at the desk.")])
    (s,) = first_sentence_suggestions(sample)
    assert (s.replacement, s.evidence, s.confidence) == (None, "A ticket for children costs 8 euros.", 0.3)


def test_heal_does_not_put_the_number_of_another_subject_into_the_answer():
    from truth_guardian.heal import corrections
    from truth_guardian.report import ClaimReport, Evidence, Fix, Report

    answer, source = "A ticket for adults costs 25 euros.", "A ticket for children costs 8 euros."
    fixes = first_sentence_suggestions(make_sample(answer, [("d", source)]))
    flagged = ClaimReport(
        start=0, end=len(answer), text=answer, status="contradicted", risk=0.9, explanation="", action="replace",
        fixes=[Fix(start=f.start, end=f.end, original=f.original, replacement=f.replacement, confidence=f.confidence) for f in fixes],
        evidence=Evidence(text=source),
    )
    (change,) = corrections(Report(id="x", verdict="hallucinated", risk=0.9, response_threshold=0.4, sentence_threshold=0.3, claims=[flagged]))
    assert change.new == source  # the source's own sentence, not "A ticket for adults costs 8 euros."
