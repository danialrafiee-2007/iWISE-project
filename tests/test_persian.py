"""D-230 (P2): Persian answers over Persian sources go to the Persian check, the exact-word detector trained for Persian
on Kaggle; without that detector Persian is not checked, as before, and other mixes with Persian stay unchecked."""

import json

import pytest

from truth_guardian import language, persian
from truth_guardian.pipeline import analyze_persian, make_sample
from truth_guardian.report import LanguageReport
from truth_guardian.text import split_sentences
from truth_guardian.web.engine import Engine, NotChecked

FA = "این موزه در سال ۱۳۲۹ باز شد و قدیمی‌ترین ساختمان شهر است که کنار رود قرار دارد."
EN = "The museum opened in 1950 and is the oldest building in the town, standing by the river."
LANGUAGE = LanguageReport(check="persian", answer="fa", sources=["fa"])


def test_a_persian_answer_over_persian_sources_goes_to_the_persian_check_and_no_other_mix_does():
    assert language.route(FA, [FA])[:2] == ("persian", "fa")
    for answer, sources in [(FA, [EN]), (EN, [FA]), (FA, [FA, EN])]:
        assert (language.route(answer, sources).check, language.route(answer, sources).why_not) == (None, "language")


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


def test_long_sources_are_read_in_overlapping_windows_each_after_the_question(monkeypatch):
    monkeypatch.setattr(persian, "MAX_LENGTH", 40)
    sources = " ".join(f"w{i}" for i in range(100))
    found = persian.windows(Words(), "q1 q2", sources, "s1 s2 s3")
    assert len(found) > 2 and all(w.startswith("q1 q2\n") for w in found)
    assert all(len(w.split()) <= 40 - 3 - 4 for w in found)  # the sentence and the special tokens fit beside each
    read = set(" ".join(w.split("\n", 1)[1] for w in found).split())
    assert read == set(sources.split())  # every part of the sources is read
    assert persian.windows(Words(), "q", "a b c", "s") == ["q\na b c"]  # short sources: read whole, as trained


def test_the_persian_report_flags_a_sentence_at_the_answer_line_and_marks_its_words(monkeypatch):
    sample = make_sample("آنه فرانک در سال ۲۰۲۲ درگذشت. او دفترچه‌ای داشت.", ["آنه فرانک در سال ۱۹۴۵ درگذشت و دفترچه‌ای داشت."], "آنه فرانک کی درگذشت؟")
    sentences = split_sentences(sample.answer)
    year = sample.answer.index("۲۰۲۲")
    monkeypatch.setattr(persian, "thresholds", lambda: {"answer": 0.8, "word": 0.2})
    monkeypatch.setattr(persian, "version", lambda: "p2-test")
    monkeypatch.setattr(persian, "tokens", lambda s, ss: [
        [(sentences[0].start, year - 1, 0.05), (year - 1, year + 4, 0.97)],  # the token carries the space before it
        [(sentences[1].start, sentences[1].end, 0.1)],
    ])
    report = analyze_persian(sample, LANGUAGE)
    assert report.verdict == "hallucinated" and report.risk == pytest.approx(0.97) and report.model_version == "p2-test"
    flagged, kept = report.claims
    assert flagged.status != "supported" and [sample.answer[a:b] for a, b in flagged.spans] == [" ۲۰۲۲"]
    assert kept.status == "supported"
    assert [(w.text, w.probability) for w in report.suspect_words] == [("۲۰۲۲", 0.97)]
    assert report.language.check == "persian" and report.response_threshold == 0.8


def test_a_persian_answer_below_the_line_is_grounded(monkeypatch):
    sample = make_sample("آنه فرانک در سال ۱۹۴۵ درگذشت.", ["آنه فرانک در سال ۱۹۴۵ درگذشت."])
    monkeypatch.setattr(persian, "thresholds", lambda: {"answer": 0.8, "word": 0.2})
    monkeypatch.setattr(persian, "version", lambda: "p2-test")
    monkeypatch.setattr(persian, "tokens", lambda s, ss: [[(0, 4, 0.03), (5, 10, 0.1)]])
    report = analyze_persian(sample, LANGUAGE)
    assert report.verdict == "grounded" and report.suspect_words == []


def test_without_the_persian_detector_persian_is_not_checked_as_before():
    engine = Engine()
    engine.persian = False
    with pytest.raises(NotChecked) as refused:
        engine.route(make_sample(FA, [FA]))
    assert (refused.value.reason, refused.value.route.check, refused.value.route.answer) == ("language", None, "fa")
    engine.persian = True
    assert engine.route(make_sample(FA, [FA])).check == "persian"


def test_the_persian_check_needs_both_the_weights_and_the_thresholds(tmp_path):
    assert not persian.available(tmp_path)
    (tmp_path / "model.safetensors").write_bytes(b"w")
    assert not persian.available(tmp_path)
    (tmp_path / "thresholds.json").write_text(json.dumps({"answer_threshold": 0.8, "word_threshold": 0.2}), encoding="utf-8")
    assert persian.available(tmp_path)


@pytest.mark.skipif(not persian.available(), reason="the Persian detector (models/detector/persian) is not on this computer")
def test_the_real_persian_detector_finds_a_wrong_year_and_passes_the_right_one():
    source = ["آنه فرانک در فوریهٔ ۱۹۴۵ در اردوگاه برگن-بلزن بر اثر تیفوس درگذشت."]
    right = analyze_persian(make_sample("آنه فرانک در سال ۱۹۴۵ در برگن-بلزن درگذشت.", source, "آنه فرانک کی درگذشت؟"), LANGUAGE)
    wrong = analyze_persian(make_sample("آنه فرانک در سال ۱۹۵۲ در آمستردام درگذشت.", source, "آنه فرانک کی درگذشت؟"), LANGUAGE)
    assert wrong.risk > right.risk and wrong.verdict == "hallucinated"
    assert any("۱۹۵۲" in w.text or "آمستردام" in w.text for w in wrong.suspect_words)
