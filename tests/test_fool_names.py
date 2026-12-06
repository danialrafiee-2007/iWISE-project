"""D-327: the name trick swaps names, not common words, and puts in ordinary names of its kind (perturb.NAMES) of as
many words, with "The" only at a sentence's start."""

import random

from truth_guardian import perturb
from truth_guardian.pipeline import make_sample
from truth_guardian.web.engine import Engine


def sample(answer: str, source: str = "Nothing about it here."):
    return make_sample(answer, [source], "What happened?", sample_id="names-test")


def test_common_words_are_not_names_and_names_stay_names():
    for word in ("Glad", "Discard", "Salad", "Seafood", "Plaza Cafe", "Twitter", "Quartiles", "Breakfast & Brunch"):
        assert not perturb._named(word), word
    for name in ("Boston", "Wilson", "Jordan", "Cook", "Rosa", "Sarah", "Celtic", "Mercedes", "Farouq", "the Khmer Rouge"):
        assert perturb._named(name), name


def test_the_ready_names_are_names_of_one_two_and_three_words():
    for label, names in perturb.NAMES.items():
        assert label in perturb.ENTITY_LABELS and len(set(names)) == len(names)
        assert all(perturb._named(n) for n in names), label
        assert {1, 2} <= {len(n.split()) for n in names} or label == "NORP", label


def test_a_common_word_at_a_sentences_start_is_left_alone():
    assert perturb._edit_entity(sample("Enjoy your stay. Glad I could help."), random.Random(0), perturb.NAMES) is None


def test_a_name_is_swapped_for_one_of_its_kind_with_as_many_words():
    edit = perturb._edit_entity(sample("The report was written by Stephen Curry last week."), random.Random(0), perturb.NAMES)
    assert edit.original == "Stephen Curry" and edit.new in perturb.NAMES["PERSON"] and len(edit.new.split()) == 2
    edit = perturb._edit_entity(sample("Many Cubans live in the old town."), random.Random(0), perturb.NAMES)
    assert edit.original == "Cubans" and edit.new in perturb.NAMES["NORP"] and edit.new.endswith("s")


def test_an_address_is_not_a_name_and_the_is_capital_only_at_a_start():
    assert perturb._edit_entity(sample("It is at 5764 Hollister Ave."), random.Random(0), perturb.NAMES) is None
    for seed in range(20):
        edit = perturb._edit_entity(sample("Officials criticised the actions in the Middle East this week."), random.Random(seed), perturb.NAMES)
        if edit is not None and edit.new.lower().startswith("the "):
            assert edit.new.startswith("the ")


def test_the_game_edits_with_the_ready_names():
    engine = Engine()
    s = sample("The report was written by Stephen Curry last week.")
    edited = engine.edit(s, "entity", 0)
    span = edited.labels.spans[0]
    assert span.text in perturb.NAMES["PERSON"] and "Stephen Curry" not in edited.answer


def test_a_names_kind_is_the_one_most_of_its_mentions_agree_on():
    """D-329: one mention can be wrong ("Wilson" a company once, a person everywhere else); a split vote leaves the name."""
    from collections import Counter
    from types import SimpleNamespace

    s = sample("Wilson took medical advice.", "Wilson is a midfielder. Wilson said he was fine.")
    assert perturb._kind_of(SimpleNamespace(text="Wilson"), s, {"Wilson": Counter(PERSON=3, ORG=1)}) == "PERSON"
    assert perturb._kind_of(SimpleNamespace(text="Wilson"), s, {"Wilson": Counter(PERSON=1, ORG=1)}) is None
    assert perturb._kind_of(SimpleNamespace(text="NASA"), s, {"NASA": Counter(ORG=2)}) == "ORG"
    assert perturb._kind_of(SimpleNamespace(text="JSON"), s, {"JSON": Counter(GPE=1)}) is None  # capitals as a place


def test_a_common_word_is_a_name_only_where_a_source_capitalises_it_inside_a_sentence():
    from collections import Counter
    from types import SimpleNamespace

    votes = {"Sun": Counter(ORG=2)}
    plain = sample("They read the Sun every morning.", "The sun rose early. Sun was everywhere.")
    paper = sample("They read the Sun every morning.", "A column in The Sun said so. He wrote for the Sun.")
    assert perturb._kind_of(SimpleNamespace(text="Sun"), plain, votes) is None
    assert perturb._kind_of(SimpleNamespace(text="Sun"), paper, votes) == "ORG"
