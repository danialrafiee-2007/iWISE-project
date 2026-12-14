"""Whether a source sentence speaks of what the claim speaks of (subject.py, D-407)."""

import pytest

from truth_guardian.correct import _nearest, suggest
from truth_guardian.schema import Document, Sample
from truth_guardian.subject import by_words, of_the_same
from truth_guardian.text import split_sentences


def said(claim, value, source, other, before=(), source_before=()):
    at = lambda text, part: (text.index(part), text.index(part) + len(part))
    return of_the_same(claim, at(claim, value), list(before), source, at(source, other), list(source_before))


@pytest.mark.parametrize("claim, value, source, other, before, source_before", [
    ("The bridge was designed by John Miller.", "John Miller", "The bridge was designed by Karl Brandt in 1931.", "Karl Brandt", (), ()),
    ("The bridge was designed by John Miller.", "John Miller", "It was designed by Karl Brandt.", "Karl Brandt", (), ("The bridge was opened in 1932.",)),
    ("He was born in Graz.", "Graz", "The painter was born in Prague.", "Prague", ("The painter studied in Vienna.",), ()),
    ("John Miller designed the bridge.", "John Miller", "Karl Brandt designed the bridge.", "Karl Brandt", (), ()),
    ("The hospital has 300 beds and is led by Susan Clark.", "Susan Clark", "The hospital is led by Omar Haddad.", "Omar Haddad", (), ()),
    ("Lopez works in Seville.", "Seville", "Maria Lopez works as a nurse in Madrid.", "Madrid", (), ()),
])
def test_a_value_said_of_the_same_thing_fits(claim, value, source, other, before, source_before):
    assert said(claim, value, source, other, before, source_before)


@pytest.mark.parametrize("claim, value, source, other, before, source_before", [
    ("The bridge was designed by John Miller.", "John Miller", "The tunnel under the river was designed by Karl Brandt and opened in 1961.", "Karl Brandt", (), ()),
    ("The bridge was designed by John Miller.", "John Miller", "It was designed by Karl Brandt.", "Karl Brandt", (), ("The tunnel was opened in 1961.",)),
    ("The hospital has 300 beds and is led by Susan Clark.", "Susan Clark", "The university next to it is led by Omar Haddad.", "Omar Haddad", (), ()),
    ("He was born in Graz.", "Graz", "His wife was born in Prague in 1870.", "Prague", ("The painter studied in Vienna.",), ()),
    ("John Miller designed the bridge.", "John Miller", "Karl Brandt designed the tunnel.", "Karl Brandt", (), ()),
    ("Maria Lopez works in Seville.", "Seville", "Her brother Pablo works as a teacher in Toledo.", "Toledo", (), ()),
])
def test_a_value_said_of_another_thing_does_not(claim, value, source, other, before, source_before):
    assert not said(claim, value, source, other, before, source_before)


def whole(claim, source, before=(), source_before=()):
    return of_the_same(claim, None, list(before), source, None, list(source_before))


def test_two_sentences_of_one_subject_or_two():
    assert whole("The Arno is 406 km long.", "The Arno is 241 km long and flows through Florence.")
    assert not whole("The hospital has 300 beds and is led by Susan Clark.", "The university next to it is led by Omar Haddad.")
    assert whole("It is 406 km long.", "The river is 241 km long.", ["The river flows through Florence."])
    assert not whole("It was opened in 1932.", "It was opened in 1961.", ["The bridge is made of steel."], ["The tunnel is under the river."])


def test_two_sentences_that_name_the_same_two_others_speak_of_one_thing():
    assert whole("Three painters - Karl Brandt, Maria Lopez and Omar Haddad - have joined the show.", "By Monday there will be three names on the list: John Miller, Maria Lopez and Omar Haddad.")
    assert not whole("The hospital in Seville is led by Susan Clark.", "The university of Seville was led by Omar Haddad.")


def test_by_words():
    assert by_words("موزهٔ شهر در سال ۱۳۱۰ تأسیس شد.", "موزهٔ شهر در سال ۱۳۳۳ تأسیس شد.")
    assert not by_words("موزهٔ شهر در سال ۱۳۱۰ تأسیس شد.", "کتابخانهٔ شهر در سال ۱۳۳۳ تأسیس شد.")


def suggested(answer, source):
    meta = {"dataset": "t", "task": "qa", "split": "dev", "group_id": "t"}
    sample = Sample(id="names", answer=answer, documents=[Document(id="d1", text=source)], meta=meta)
    return [s.replacement for s in suggest(sample, split_sentences(answer)[-1]) if s.replacement]


def test_fix_it_takes_no_name_from_a_sentence_about_something_else():
    assert suggested("The bridge over the river was designed by John Miller.", "The tunnel under the river was designed by Karl Brandt and opened in 1961.") == []
    assert suggested("The bridge over the river was designed by John Miller.", "The bridge over the river was designed by Karl Brandt in 1931.") == ["Karl Brandt"]


def test_the_word_beside_the_name_tells_its_place_past_small_words():
    """"banned from the ...": the player is named another way in the source."""
    answer, source = "The young player was banned from Berlin in May.", "Lopez has been banned from the city of Vienna since May, officials said."
    assert _nearest(answer, answer.index("Berlin"), answer.index("Berlin") + 6)[0] & _nearest(source, source.index("the city"), source.index("the city"))[0] == {"banned"}
