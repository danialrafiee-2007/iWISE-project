"""D-232 (P6): an answer of a few words with a question is decided by the short-answer check, in English and in the
multilingual check; longer answers, answers without a question and computers without models/p6 are unchanged."""

import pytest

from truth_guardian import shortanswer
from truth_guardian.evaluation import Prediction, SentenceScore
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.signals import lexical, symbolic

from test_report_and_pipeline import fake_encode, trained_model

SOURCE = "The tower was finished in 1889 for the World's Fair. It is 330 metres tall and was the tallest structure until 1930."


def test_only_a_short_answer_with_a_question_on_a_computer_with_the_model(monkeypatch):
    monkeypatch.setattr(shortanswer, "available", lambda folder=None: True)
    assert shortanswer.applies(make_sample("1889 [1]", [SOURCE], "When was the tower finished?"))
    assert not shortanswer.applies(make_sample("1889", [SOURCE]))  # no question: a short answer means nothing alone
    long = "The tower was finished in 1889 for the World's Fair and it was the tallest structure in the world."
    assert not shortanswer.applies(make_sample(long, [SOURCE], "When was the tower finished?"))
    assert shortanswer.words("巴黎铁塔") == 2 and shortanswer.words("330 metres [1]") == 2
    # words the sources do not hold: left to the fusion model (P6 learned on passages that hold the answer)
    assert not shortanswer.applies(make_sample("1945 in Bergen-Belsen", [SOURCE], "When did she die?"))
    assert shortanswer.in_sources(make_sample("330 metres [1]", [SOURCE], "How tall?")) == 1.0
    assert shortanswer.in_sources(make_sample("铁塔", ["巴黎铁塔建于1889年。"], "什么?")) == 1.0
    monkeypatch.setattr(shortanswer, "available", lambda folder=None: False)
    assert not shortanswer.applies(make_sample("1889", [SOURCE], "When was the tower finished?"))


def test_p6_line_falls_on_the_models_line():
    assert shortanswer.on_scale(0.5, 0.42) == pytest.approx(0.42)
    assert shortanswer.on_scale(0.0, 0.42) == 0.0 and shortanswer.on_scale(1.0, 0.42) == pytest.approx(1.0)
    assert shortanswer.on_scale(0.25, 0.42) == pytest.approx(0.21) and shortanswer.on_scale(0.75, 0.42) == pytest.approx(0.71)
    prediction = Prediction(id="x", score=0.1, sentences=[SentenceScore(start=0, end=4, score=0.1)])
    moved = shortanswer.apply(prediction, 0.9, {"response": 0.42, "sentence": 0.48})
    assert moved.score == pytest.approx(0.884) and moved.sentences[0].score == pytest.approx(0.896)


class Words:
    """A stand-in tokenizer: one token per word, with character offsets."""

    def __call__(self, text, add_special_tokens=True, return_offsets_mapping=False):
        spans, at = [], 0
        for word in text.split():
            at = text.index(word, at)
            spans.append((at, at + len(word)))
            at += len(word)
        out = {"input_ids": list(range(len(spans)))}
        if return_offsets_mapping:
            out["offset_mapping"] = spans
        return out


def test_long_sources_are_read_in_overlapping_windows(monkeypatch):
    monkeypatch.setattr(shortanswer, "MAX_LENGTH", 30)
    sources = " ".join(f"w{i}" for i in range(80))
    found = shortanswer.passages(Words(), sources, "q1 q2 a1")
    assert len(found) > 2 and set(" ".join(found).split()) == set(sources.split())
    assert shortanswer.passages(Words(), "a b c", "q a") == ["a b c"]


def test_the_report_of_a_short_answer_carries_p6s_decision(monkeypatch):
    monkeypatch.setattr(shortanswer, "available", lambda folder=None: True)
    monkeypatch.setattr(shortanswer, "version", lambda: "p6-test")
    monkeypatch.setattr(shortanswer, "risk", lambda sample: 0.97 if "1930" in sample.answer else 0.02)
    fns = {"lexical": lexical, "symbolic": symbolic}
    model = trained_model()
    wrong = analyze(make_sample("1930", [SOURCE], "When was the tower finished?"), model, use_polarity=False, signal_fns=fns, encode=fake_encode)
    right = analyze(make_sample("1889", [SOURCE], "When was the tower finished?"), model, use_polarity=False, signal_fns=fns, encode=fake_encode)
    assert wrong.verdict == "hallucinated" and wrong.short_answer.probability == 0.97 and wrong.short_answer.model_version == "p6-test"
    assert right.verdict == "grounded" and right.risk < model.thresholds["response"]
    off = analyze(make_sample("1930", [SOURCE], "When was the tower finished?"), model, use_polarity=False, signal_fns=fns, encode=fake_encode, use_short=False)
    assert off.short_answer is None


@pytest.mark.skipif(not shortanswer.available(), reason="the short-answer model (models/p6) is not on this computer")
def test_the_real_model_tells_the_answer_from_another_questions_answer():
    question = "When was the tower finished?"
    assert shortanswer.risk(make_sample("1930", [SOURCE], question)) > 0.5 > shortanswer.risk(make_sample("1889", [SOURCE], question))
