import random

import pytest

from truth_guardian.perturb import KINDS, perturb
from truth_guardian.pipeline import make_sample
from truth_guardian.schema import Sample

SOURCE = "Anne Frank died in 1945 in Bergen-Belsen. The museum is open and attendance increased. Otto Frank thanked Miep Gies. Some visitors may return."
ANSWER = "Anne Frank died in 1945 in Bergen-Belsen. The museum is open, and attendance increased. Otto Frank thanked Miep Gies. Some visitors may return."


def base() -> Sample:
    return Sample.model_validate({
        "id": "b1",
        "documents": [{"id": "d", "text": SOURCE}],
        "answer": ANSWER,
        "labels": {"response": "grounded"},
        "meta": {"dataset": "ragtruth", "task": "summary", "split": "dev", "group_id": "g1"},
    })


@pytest.mark.parametrize("kind", KINDS[:8])
def test_every_kind_produces_a_valid_hallucinated_sample(kind):
    pool = {"PERSON": ["Marie Curie"], "GPE": ["Paris"], "ORG": [], "NORP": [], "LOC": []}
    result = perturb(base(), kind, random.Random(0), pool)
    assert result is not None
    (span,) = result.labels.spans
    assert result.labels.response == "hallucinated" and result.answer[span.start : span.end] == span.text
    assert result.id == f"perturb-{kind}-b1" and result.meta.synthetic and result.meta.group_id == "g1"
    assert span.note.startswith("Original: ") and span.source_label == f"perturb:{kind}"
    assert result.answer != ANSWER


def test_number_edit_avoids_numbers_in_the_source():
    result = perturb(base(), "number", random.Random(1))
    assert result.labels.spans[0].note == "Original: 1945"
    assert result.labels.spans[0].text not in SOURCE


def test_negation_and_antonym_change_meaning():
    negated = perturb(base(), "negation", random.Random(0))
    assert " not" in negated.answer
    flipped = perturb(base(), "antonym", random.Random(0))
    assert any(w in flipped.answer for w in ("closed", "decreased"))


def test_inapplicable_edit_returns_none():
    sample = base().model_copy(update={"answer": "Nothing to see here"})
    assert perturb(sample, "number", random.Random(0)) is None
    assert perturb(sample, "entity", random.Random(0), {}) is None


def test_the_name_trick_leaves_common_words_the_name_finder_took_for_names(monkeypatch):
    """D-321: "gel polish" tagged as a nationality was swapped for "Cambodian", which is nonsense, not a lie."""
    from types import SimpleNamespace

    from truth_guardian import perturb as module

    answer = "Soak the gel polish in acetone, then ask Maria at the salon."
    # D-329: a name that is also a word ("maria", the moon's seas) is a name where a source writes it inside a sentence,
    # as a grounded answer's sources do.
    sample = make_sample(answer, ["Soak it in acetone. The salon is run by Maria, who removes it in minutes."], "How?", sample_id="polish")
    ents = [SimpleNamespace(text="polish", label_="NORP", start_char=answer.index("polish"), end_char=answer.index("polish") + 6),
            SimpleNamespace(text="Maria", label_="PERSON", start_char=answer.index("Maria"), end_char=answer.index("Maria") + 5)]
    monkeypatch.setattr(module, "_ner", lambda: (lambda text: SimpleNamespace(ents=ents)))
    pool = {"NORP": ["Cambodian", "garlic"], "PERSON": ["Marie Curie", "garlic powder"]}
    for seed in range(10):
        edit = module._edit_entity(sample, random.Random(seed), pool)
        assert edit.original == "Maria" and edit.new == "Marie Curie"
    only_common = sample.model_copy(update={"answer": "Soak the gel polish in acetone."})
    monkeypatch.setattr(module, "_ner", lambda: (lambda text: SimpleNamespace(ents=ents[:1])))
    assert module._edit_entity(only_common, random.Random(0), pool) is None


def test_edits_are_deterministic_for_a_seed():
    first = perturb(base(), "addition", random.Random(7))
    assert first.answer == perturb(base(), "addition", random.Random(7)).answer


def test_meaning_shift_edits():
    swapped = perturb(base(), "role_swap", random.Random(0))
    assert "Miep Gies thanked Otto Frank" in swapped.answer
    assert "All visitors" in perturb(base(), "quantifier", random.Random(0)).answer
    assert "will return" in perturb(base(), "certainty", random.Random(0)).answer


# D-337: the twelve tricks added to the first eight, each on an answer it fits (its own source says the same), with
# what it must write.
NEW_TRICKS = {
    "date": ("The festival opened on March 3.", *(f"on {m} 3" for m in ("January", "February", "April", "May", "June", "July", "August", "September", "October", "November", "December"))),
    "time": ("The cafe serves lunch to students.", "serves dinner"),
    "unit": ("The drive takes 30 minutes.", "30 hours"),
    "scale": ("The city has 2 million residents.", "2 billion"),
    "swap_numbers": ("Sales rose from 20 to 35 units.", "from 35 to 20"),
    "swap_names": ("The company moved from Toronto to Denver.", "from Denver to Toronto"),
    "job": ("The award went to President Smith.", "Vice President Smith"),
    "family": ("Her son lives in the city.", "Her nephew"),
    "gender": ("He met the mayor.", "She met"),
    "direction": ("The park lies north of the river.", "south of the river"),
    "bound": ("More than 100 people attended.", "Less than 100"),
    "cause": ("The match was cancelled because of rain.", "despite rain"),
}


def grounded(answer: str) -> Sample:
    return make_sample(answer, [answer], "What happened?", sample_id="n1")


def test_the_trick_list_has_twenty_tricks_with_the_first_eight_first():
    assert len(KINDS) == len(set(KINDS)) == 20 and KINDS[:8] == ("number", "entity", "negation", "antonym", "addition", "role_swap", "quantifier", "certainty")
    assert set(KINDS[8:]) == set(NEW_TRICKS)


@pytest.mark.parametrize("kind", list(NEW_TRICKS))
def test_each_new_trick_writes_a_lie_the_sources_do_not_back(kind):
    answer, *wanted = NEW_TRICKS[kind]
    result = perturb(grounded(answer), kind, random.Random(0), {})
    assert result is not None and result.id == f"perturb-{kind}-n1" and result.labels.response == "hallucinated"
    (span,) = result.labels.spans
    assert result.answer[span.start : span.end] == span.text and span.source_label == f"perturb:{kind}"
    original = span.note.removeprefix("Original: ")
    assert answer[span.start : span.start + len(original)] == original != span.text
    assert any(w in result.answer for w in wanted), result.answer
    for seed in range(1, 6):  # the seed picks where, never whether
        assert perturb(grounded(answer), kind, random.Random(seed), {}) is not None


def test_the_new_tricks_leave_what_would_not_be_a_lie_or_would_be_nonsense():
    none = [
        ("date", "Visitors may return."),  # "may" is no month
        ("job", "The co-founder spoke."),  # inside a hyphenated word
        ("swap_numbers", "It costs between 5 and 10 dollars."),  # a range: swapped, it says the same
        ("swap_numbers", "Cook it for 30 to 45 minutes."),
        ("swap_numbers", "The 24-year-old has 189,000 followers."),  # counts of other sizes: nonsense swapped
        ("swap_numbers", "Cook it for 30 minutes at 180 degrees."),  # counts of other things
        ("swap_names", "Smith and Jones founded it."),  # a list: the order says nothing
        ("cause", "The film is due to be released."),  # a plan, not a cause
        ("direction", "Oil is shipped from the Middle East."),  # a place's name
        ("time", "She wrote for the Daily Mail."),  # a name
        ("unit", "Every day counts."),  # no number before it
        ("bound", "They talked about the plan."),  # no number after it
        ("time", "They met in the morning, not the evening."),  # the sources already say "evening"
    ]
    for kind, answer in none:
        assert perturb(grounded(answer), kind, random.Random(0), {}) is None, (kind, answer)

def test_the_name_swap_leaves_two_parts_of_one_name(monkeypatch):
    """D-337: "Gisele" and "Bundchen", which the sources write together, are one person, not two names to swap."""
    from types import SimpleNamespace

    from truth_guardian import perturb as module

    answer = "Gisele said: thanks, Bundchen."
    ents = [SimpleNamespace(text="Gisele", label_="PERSON", start_char=0, end_char=6),
            SimpleNamespace(text="Bundchen", label_="PERSON", start_char=answer.index("Bundchen"), end_char=answer.index("Bundchen") + 8)]
    monkeypatch.setattr(module, "_ner", lambda: (lambda text: SimpleNamespace(ents=ents)))
    one = make_sample(answer, ["Gisele Bundchen said thanks."], "Who?", sample_id="gb")
    assert module._edit_swap_names(one, random.Random(0)) is None
    two = make_sample(answer, ["Gisele and Bundchen said thanks."], "Who?", sample_id="gb2")
    assert module._edit_swap_names(two, random.Random(0)).new == "Bundchen said: thanks, Gisele"
