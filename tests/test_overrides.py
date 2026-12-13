import pytest

from truth_guardian.evaluation import Prediction
from truth_guardian.overrides import apply_polarity, whole_answer


def prediction() -> Prediction:
    return Prediction(id="x", score=0.2, sentences=[{"start": 0, "end": 10, "score": 0.1}, {"start": 11, "end": 20, "score": 0.3}])


def test_confirmed_contradiction_raises_sentence_and_response():
    rows = [
        {"start": 0, "end": 10, "pol_confirmed": 0, "pol_contradiction": 0.0},
        {"start": 11, "end": 20, "pol_confirmed": 1, "pol_contradiction": 0.95},
    ]
    result = apply_polarity(prediction(), rows)
    assert result.score == 0.95
    assert [s.score for s in result.sentences] == [0.1, 0.95]


def test_unconfirmed_rows_change_nothing():
    rows = [{"start": 0, "end": 10, "pol_confirmed": 0, "pol_contradiction": 0.6}]
    assert apply_polarity(prediction(), rows) == prediction()


LINES = {"response": 0.42, "sentence": 0.48}


def scored(answer: float, *sentences: float) -> Prediction:
    return Prediction(id="x", score=answer, sentences=[{"start": 11 * i, "end": 11 * i + 10, "score": s} for i, s in enumerate(sentences)])


def test_an_answer_of_one_sentence_has_the_risk_of_that_sentence():
    """D-399: TG_FUSION read 0.74 for the sentence and 0.12 for the answer made of it alone."""
    assert whole_answer(scored(0.12, 0.74), LINES).score == pytest.approx(0.42 + (0.74 - 0.48) / 0.52 * 0.58)
    assert whole_answer(scored(0.50, 0.24), LINES).score == pytest.approx(0.21)  # half way to one line, half way to the other
    assert whole_answer(scored(0.12, 0.48), LINES).score == pytest.approx(0.42)


def test_a_longer_answer_with_a_sentence_over_the_line_is_not_under_its_own():
    """It is brought to the line and no higher: on HaluEval's dialogues the sentence's whole risk blocked half as many right answers again."""
    assert whole_answer(scored(0.12, 0.1, 0.74), LINES).score == 0.42
    assert whole_answer(scored(0.80, 0.1, 0.74), LINES) == scored(0.80, 0.1, 0.74)
    assert whole_answer(scored(0.12, 0.1, 0.47), LINES) == scored(0.12, 0.1, 0.47)  # none over the line: the model's own


def test_no_sentences_change_nothing():
    assert whole_answer(scored(0.3), LINES) == scored(0.3)
