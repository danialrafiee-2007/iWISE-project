"""D-233 (P7): a flagged claim's kind of error, conflict with the sources or baseless, evident or subtle, from P7 where
no rule proves it; the rules that prove a conflict keep their type, and computers without models/p7 are unchanged."""

import pytest

from truth_guardian import errortype
from truth_guardian.explain import explain_sentence
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.schema import HallucinationType

from test_report_and_pipeline import fake_encode, trained_model

CONFLICT = [0.7, 0.1, 0.15, 0.05]  # evident conflict
SUBTLE_CONFLICT = [0.1, 0.5, 0.2, 0.2]
BASELESS = [0.05, 0.05, 0.3, 0.6]  # subtle baseless information
LONG = " ".join(["The tower was finished in 1889 for the World's Fair. It is 330 metres tall and was the tallest structure until 1930."] * 6)


def test_the_labels_follow_how_p7_was_measured():
    assert errortype.label(CONFLICT) == "evident conflict"
    assert errortype.label(SUBTLE_CONFLICT) == "subtle conflict"
    assert errortype.label(BASELESS) == "subtle baseless information"
    assert errortype.conflict([0.25, 0.25, 0.25, 0.25]) and not errortype.conflict([0.2, 0.2, 0.3, 0.3])
    assert errortype.marked("abcdef", 2, 4) == "ab⟦cd⟧ef"
    sample = make_sample("It is 450 metres tall.", ["It is 330 metres tall."], "How tall is it?")
    assert errortype.premise(sample) == "How tall is it?\nIt is 330 metres tall."


def test_p7_decides_conflict_or_baseless_where_no_rule_proves_it():
    plain = {"dense_max": 0.8}
    assert explain_sentence({**plain, "p7_kind": CONFLICT}, 0, 10).type == HallucinationType.CONTRADICTED
    assert "evident conflict" in explain_sentence({**plain, "p7_kind": CONFLICT}, 0, 10).reason
    assert explain_sentence({**plain, "p7_kind": BASELESS}, 0, 10).type == HallucinationType.UNSUPPORTED
    assert explain_sentence({"dense_max": 0.1, "p7_kind": BASELESS}, 0, 10).type == HallucinationType.WEAK_EVIDENCE
    # a number the sources do not hold: P7 says whether the sources give another one; the symbolic spans stay
    numbers = {**plain, "sym_numbers_unmatched": 1, "sym_spans": [[6, 9]]}
    found = explain_sentence({**numbers, "p7_kind": CONFLICT}, 0, 22)
    assert found.type == HallucinationType.CONTRADICTED and found.spans == [(6, 9)] and "differs" in found.reason
    assert explain_sentence({**numbers, "p7_kind": BASELESS}, 0, 22).type == HallucinationType.UNSUPPORTED
    assert explain_sentence(numbers, 0, 22).type == HallucinationType.NUMERIC_ENTITY_MISMATCH  # without P7, as before


def test_the_rules_that_prove_a_conflict_or_an_overclaim_keep_their_type():
    reversed_ = {"pol_confirmed": 1, "pol_spans": [[0, 4]], "p7_kind": BASELESS}
    assert explain_sentence(reversed_, 0, 10).type == HallucinationType.CONTRADICTED
    wrong_sum = {"calc_wrong": 1, "calc_detail": "2 + 2 is 4", "p7_kind": BASELESS}
    assert explain_sentence(wrong_sum, 0, 10).type == HallucinationType.CONTRADICTED
    more = {"flip_confirmed": 1, "flip_detail": "all, not some", "p7_kind": CONFLICT}
    assert explain_sentence(more, 0, 10).type == HallucinationType.OVERCLAIM


def test_the_report_names_the_kind_only_for_flagged_claims(monkeypatch):
    monkeypatch.setattr(errortype, "available", lambda folder=None: True)
    asked = []
    monkeypatch.setattr(errortype, "kinds", lambda sample, spans: asked.append(spans) or [CONFLICT for _ in spans])
    sample = make_sample("The tower is 330 metres tall. It was painted gold by Pablo Picasso in 1925.", [LONG], "Tell me about the tower.")
    report = analyze(sample, trained_model(), encode=fake_encode)
    flagged = [c for c in report.claims if c.status != "supported"]
    assert flagged
    assert all(c.kind == "evident conflict" for c in flagged)
    assert all(c.kind is None for c in report.claims if c.status == "supported")
    assert sum(len(s) for s in asked) == len([c for c in report.claims if c.kind])
    off = analyze(sample, trained_model(), encode=fake_encode, use_kind=False)
    assert all(c.kind is None for c in off.claims)
    monkeypatch.setattr(errortype, "available", lambda folder=None: False)
    assert all(c.kind is None for c in analyze(sample, trained_model(), encode=fake_encode).claims)


def test_short_sources_keep_the_rules(monkeypatch):
    """P7 learned on long sources: over a 13-word source it called a changed year baseless, so short sources keep the rules."""
    monkeypatch.setattr(errortype, "available", lambda folder=None: True)
    monkeypatch.setattr(errortype, "kinds", lambda sample, spans: pytest.fail("P7 read a short source"))
    short = make_sample("Anne Frank died in 2022 in Bergen-Belsen.", ["Anne Frank died in 1945 in Bergen-Belsen. The camp was liberated weeks later."])
    assert not errortype.suits(short) and errortype.suits(make_sample("x", [LONG]))
    (claim,) = analyze(short, trained_model(), encode=fake_encode).claims
    assert claim.kind is None


@pytest.mark.skipif(not errortype.available(), reason="models/p7 is not on this computer")
def test_the_real_model_gives_four_probabilities():
    sample = make_sample("The tower was painted gold by Pablo Picasso in 1925.", ["The tower was finished in 1889. It is 330 metres tall."])
    probabilities = errortype.kinds(sample, [(0, len(sample.answer))])[0]
    assert len(probabilities) == 4 and abs(sum(probabilities) - 1) < 1e-3
    assert errortype.version().startswith("p7-modernbert-error-type:")


def test_long_sources_give_only_the_sentences_closest_to_the_claim(monkeypatch):
    """D-392: P7 read a whole file for every flagged sentence, over two minutes beside a file of four pages. Sources within
    the limit are read whole, as it was measured; of longer ones it reads what is closest to the claim, in their order."""

    class Words:
        def __call__(self, text, **_):
            one = lambda t: t.split()
            return {"input_ids": one(text) if isinstance(text, str) else [one(t) for t in text]}

    monkeypatch.setattr(errortype, "_model", lambda: (Words(), None))
    filler = " ".join(f"Room {i} holds old maps and chairs." for i in range(60))
    sample = make_sample("The tower is 330 metres tall.", [f"{filler} The tower is 300 metres tall. It was finished in 1889.", filler], "How tall is the tower?")
    whole = errortype.premise(sample)
    assert errortype.nearest(sample, ["The tower is 330 metres tall."], 10_000, fake_encode) == [whole]
    (read,) = errortype.nearest(sample, ["The tower is 330 metres tall."], 60, fake_encode)
    assert read.startswith("How tall is the tower?\n") and "The tower is 300 metres tall." in read
    assert len(read.split()) <= 60 and len(whole.split()) > 800
    kept = [line for line in read.split("\n")[1:]]
    assert all(line in whole for line in kept)  # the sources' own words, what stood between two neighbours included
    assert [whole.index(line) for line in kept] == sorted(whole.index(line) for line in kept)
