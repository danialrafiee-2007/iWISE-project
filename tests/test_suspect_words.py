"""D-228 (P1): the app's exact-word detector is ModernBERT when its folder and thresholds are there; its words narrow a
flagged claim (gated threshold) and, on their own in any sentence, are the report's suspect words (suspect threshold),
which do not change the verdict."""

import json

import pytest

from truth_guardian import detector
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.signals import lexical, symbolic

from test_report_and_pipeline import fake_encode, trained_model


@pytest.fixture
def modern(tmp_path, monkeypatch):
    """A stand-in ModernBERT folder with its thresholds, made the active detector."""
    folder = tmp_path / "models" / "detector" / "modernbert"
    folder.mkdir(parents=True)
    (folder / "model.safetensors").write_bytes(b"weights")
    (folder / "thresholds.json").write_text(json.dumps({"gated_threshold": 0.3, "suspect_threshold": 0.75}), encoding="utf-8")
    monkeypatch.setattr(detector, "active_path", lambda root=None: folder)
    detector.thresholds.cache_clear()
    yield folder
    detector.thresholds.cache_clear()


def test_modernbert_is_used_only_with_its_weights_and_thresholds(tmp_path):
    full = tmp_path / "models" / "detector" / "full"
    modern = tmp_path / "models" / "detector" / "modernbert"
    full.mkdir(parents=True)
    modern.mkdir(parents=True)
    assert detector.active_path(tmp_path) == full
    (modern / "model.safetensors").write_bytes(b"w")
    assert detector.active_path(tmp_path) == full  # weights without thresholds: not used
    (modern / "thresholds.json").write_text("{}", encoding="utf-8")
    assert detector.active_path(tmp_path) == modern


def test_the_thresholds_come_from_the_model_folder_and_the_minilm_detector_has_no_suspect_words(modern, monkeypatch):
    assert detector.thresholds() == {"gated": 0.3, "suspect": 0.75} and detector.word_threshold() == 0.3
    monkeypatch.setattr(detector, "active_path", lambda root=None: modern.parent / "full")
    detector.thresholds.cache_clear()
    assert detector.thresholds() == {"gated": detector.WORD_THRESHOLD, "suspect": None}
    assert detector.suspects([{"det_tokens": [[0, 4, 0.99]]}]) == []


def test_suspect_words_are_the_tokens_above_the_suspect_threshold_with_their_highest_probability(modern):
    rows = [{"det_tokens": [[0, 3, 0.2], [4, 8, 0.8], [9, 13, 0.9], [20, 25, 0.76]]}, {"det_tokens": [[30, 34, 0.74]]}, {}]
    assert detector.suspects(rows) == [(4, 13, 0.9), (20, 25, 0.76)]


def test_the_report_carries_the_suspect_words_and_they_do_not_change_the_verdict(modern):
    answer = "Anne Frank died in 1945, in Bergen-Belsen."
    sample = make_sample(answer, ["Anne Frank died in 1945 in Bergen-Belsen."])
    start, comma = answer.index("Bergen"), answer.index(",")

    def words(sample, sentences):
        # " Bergen-Belsen" with its space, as ModernBERT gives it, and a lone comma: the word is trimmed, the comma left out.
        return [{"det_max": 0.9, "det_tokens": [[s.start, s.start + 4, 0.1], [comma, comma + 1, 0.8], [start - 1, start + 13, 0.9]]} for s in sentences]

    plain = analyze(sample, trained_model(), use_polarity=False, signal_fns={"lexical": lexical, "symbolic": symbolic}, encode=fake_encode)
    marked = analyze(sample, trained_model(), use_polarity=False, signal_fns={"lexical": lexical, "symbolic": symbolic, "detector": words}, encode=fake_encode)
    assert plain.suspect_words == []
    (word,) = marked.suspect_words
    assert (word.start, word.end, word.text, word.probability) == (start, start + 13, "Bergen-Belsen", 0.9)
    assert (marked.verdict, marked.risk) == (plain.verdict, plain.risk)
    assert json.loads(marked.model_dump_json())["suspect_words"][0]["text"] == "Bergen-Belsen"
