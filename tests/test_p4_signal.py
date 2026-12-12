"""D-231 (P4): the fusion model reads P4's signal (ModernBERT fine-tuned on Kaggle to read the whole answer beside the
whole sources in up to 4,096 tokens), P4's words are the report's suspect words, and without the P4 model the engine
falls back to the model before it."""

import json

import pytest

from truth_guardian import conformal, fusion, models, signals, triage
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.signals import lexical, symbolic
from truth_guardian.text import split_sentences
from truth_guardian.web.engine import ROOT

from test_report_and_pipeline import fake_encode, trained_model

FUSION = ROOT / "models" / "fusion"


def test_the_latest_fusion_model_reads_p3_and_p4_and_the_fallbacks_need_less():
    latest = (FUSION / "LATEST").read_text(encoding="utf-8").strip()
    manifest = json.loads((FUSION / latest / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["signals"]["p4"] == signals.P4_VERSION == signals.SIGNALS["p4"][0]
    assert manifest["signals"]["p3"] == signals.P3_VERSION
    assert {s: v for s, v in manifest["signals"].items() if signals.SIGNALS[s][0] != v} == {}
    assert fusion.SIGNAL_KEYS["p4"] == ["p4_risk"]
    assert conformal.load(FUSION / latest, latest) is not None and triage.load(FUSION / latest, latest) is not None
    first, last = [v.strip() for v in (FUSION / "FALLBACK").read_text(encoding="utf-8").splitlines() if v.strip()]
    reads = lambda version: set(json.loads((FUSION / version / "manifest.json").read_text(encoding="utf-8"))["signals"])
    assert "p3" in reads(first) and "p4" not in reads(first)
    assert not {"p3", "p4"} & reads(last)


def test_without_p4_or_p3_the_engine_uses_the_newest_model_it_can_run(tmp_path, monkeypatch):
    for version, sigs in (("new", ["lexical", "p3", "p4"]), ("mid", ["lexical", "p3"]), ("old", ["lexical"])):
        (tmp_path / version).mkdir()
        (tmp_path / version / "manifest.json").write_text(json.dumps({"signals": {s: "v" for s in sigs}}), encoding="utf-8")
    (tmp_path / "LATEST").write_text("new", encoding="utf-8")
    (tmp_path / "FALLBACK").write_text("mid\nold\n", encoding="utf-8")
    for p3, p4, expected in ((True, True, "new"), (True, False, "mid"), (False, True, "old"), (False, False, "old")):
        monkeypatch.setattr(models, "p3_available", lambda p3=p3: p3)
        monkeypatch.setattr(models, "p4_available", lambda p4=p4: p4)
        assert fusion.usable_version(tmp_path) == expected


def test_p4_reads_the_question_then_the_sources_and_scores_each_sentence_by_its_highest_token(monkeypatch):
    seen = []
    answer = "Anne Frank died in 2022. She kept a diary."
    year = answer.index("2022")

    def tokens(premise, text):
        seen.append(premise)
        return ((0, 4, 0.01), (year - 1, year + 4, 0.93), (year + 4, year + 5, 0.2), (year + 6, year + 9, 0.02), (len(answer) - 6, len(answer), 0.05))

    monkeypatch.setattr(models, "p4_tokens", tokens)
    sample = make_sample(answer, ["Anne Frank died in 1945.", "She kept a diary in hiding."], "When did Anne Frank die?")
    rows = signals.p4(sample, split_sentences(answer))
    assert seen == ["When did Anne Frank die?\nAnne Frank died in 1945.\nShe kept a diary in hiding."]
    assert [r["p4_risk"] for r in rows] == [0.93, 0.05]
    assert rows[0]["p4_tokens"][1] == [year - 1, year + 4, 0.93]
    assert signals.p4(sample, []) == []


def test_a_long_file_before_the_sources_does_not_push_them_out_of_what_p4_reads(monkeypatch):
    """D-393: P4 reads 4,096 tokens and what was beyond them was cut off the end. A file of four pages added to an agent's
    run stands before its tools' outputs, so P4 never saw them and called right sentences wrong (the owner's run)."""
    seen = []
    monkeypatch.setattr(models, "p4_tokens", lambda premise, answer: seen.append(premise) or ())
    monkeypatch.setattr(models, "p4_sizes", lambda texts: [len(t.split()) for t in texts])
    file = " ".join(f"Room {i} holds old maps and chairs." for i in range(900))
    answer = "The tower is 330 metres tall. Its lift was closed in May."
    steps = [{"step": 1, "kind": "action", "content": "search", "observation": "The tower is 330 metres tall."},
             {"step": 2, "kind": "action", "content": "search", "observation": "The lift was closed in May for repairs."}]
    sample = make_sample(answer, [file], "How tall is the tower?", steps)
    whole = signals.p4_premise(sample)
    assert len(whole.split()) > models.P4_MAX_LENGTH
    signals.p4(sample, split_sentences(answer), fake_encode)
    (read,) = seen
    assert read.startswith("How tall is the tower?\n")
    assert "The tower is 330 metres tall." in read and "The lift was closed in May for repairs." in read  # each sentence has its evidence
    assert len(read.split()) <= signals.P4_READS
    kept = read.split("\n")[1:]
    assert [whole.index(line) for line in kept] == sorted(whole.index(line) for line in kept)  # the sources' words, in their order


def test_sources_p4_can_hold_are_read_whole_as_it_was_trained(monkeypatch):
    seen = []
    monkeypatch.setattr(models, "p4_tokens", lambda premise, answer: seen.append(premise) or ())
    monkeypatch.setattr(models, "p4_sizes", lambda texts: [len(t.split()) for t in texts])
    file = " ".join(f"Room {i} holds old maps and chairs." for i in range(500))  # longer than P4_READS, within P4_MAX_LENGTH
    sample = make_sample("The tower is 330 metres tall.", [file, "The tower is 330 metres tall."], "How tall is the tower?")
    assert signals.P4_READS < len(signals.p4_premise(sample).split()) < models.P4_MAX_LENGTH
    signals.p4(sample, split_sentences(sample.answer), fake_encode)
    assert seen == [signals.p4_premise(sample)]


def test_p4_words_are_its_tokens_at_the_word_line_counted_once():
    rows = [{"p4_tokens": [[0, 3, 0.1], [4, 8, 0.5], [9, 13, 0.9], [20, 25, 0.36]]}, {"p4_tokens": [[20, 25, 0.36], [30, 34, 0.34]]}, {}]
    assert signals.P4_WORD_LINE == pytest.approx(0.35)
    assert signals.p4_words(rows) == [(4, 13, 0.9), (20, 25, 0.36)]


def test_the_report_takes_its_suspect_words_from_p4_over_the_detector_and_keeps_the_verdict():
    answer = "Anne Frank died in 1945, in Bergen-Belsen."
    sample = make_sample(answer, ["Anne Frank died in 1945 in Bergen-Belsen."])
    start = answer.index("Bergen")
    detector_words = lambda sample, sentences: [{"det_max": 0.9, "det_tokens": [[s.start, s.start + 4, 0.99]]} for s in sentences]
    p4_rows = lambda sample, sentences: [{"p4_risk": 0.9, "p4_tokens": [[s.start, s.start + 4, 0.1], [start - 1, start + 13, 0.88]]} for s in sentences]
    fns = {"lexical": lexical, "symbolic": symbolic}
    plain = analyze(sample, trained_model(), use_polarity=False, signal_fns=fns, encode=fake_encode)
    marked = analyze(sample, trained_model(), use_polarity=False, signal_fns={**fns, "detector": detector_words, "p4": p4_rows}, encode=fake_encode)
    (word,) = marked.suspect_words
    assert (word.start, word.end, word.text, word.probability) == (start, start + 13, "Bergen-Belsen", 0.88)
    assert (marked.verdict, marked.risk) == (plain.verdict, plain.risk)


SOURCE = [("Anne Frank was a German-born Jewish girl who kept a diary while her family hid from the Nazis in Amsterdam. "
           "The family hid in a secret annex behind her father's office from July 1942 until August 1944, when they were "
           "discovered and arrested. Anne and her sister Margot were first sent to Auschwitz and later moved to the "
           "Bergen-Belsen concentration camp in Germany. Both sisters died of typhus at Bergen-Belsen in February 1945, a "
           "few weeks before British troops liberated the camp in April. Anne was 15 years old. Her father, Otto Frank, was "
           "the only member of the family to survive. He returned to Amsterdam, where Miep Gies gave him the diary she had "
           "saved, and he had it published in 1947 as Het Achterhuis. It has since been translated into more than 70 languages.")]


def test_p4_reads_only_sources_as_long_as_it_learned_on():
    assert signals.p4_suits(make_sample("Anne Frank died in 1945.", SOURCE, "When did Anne Frank die?"))
    assert not signals.p4_suits(make_sample("Anne Frank died in 1945.", ["Anne Frank died of typhus in February 1945."], "When?"))


def test_the_engine_reads_short_sources_with_the_model_before_p4():
    from truth_guardian.web.engine import Engine

    engine = Engine()
    engine.model, engine.version, engine.calibration, engine.triage = "long-model", "with-p4", "c", "t"
    engine.short = {"model": "short-model", "version": "before-p4", "calibration": "c0", "triage": "t0"}
    assert engine._english(make_sample("Anne Frank died in 1945.", SOURCE))["version"] == "with-p4"
    assert engine._english(make_sample("Anne Frank died in 1945.", ["Anne Frank died in 1945."]))["version"] == "before-p4"
    engine.short = None  # no model before P4 (or no P4): the one model for every answer
    assert engine._english(make_sample("Anne Frank died in 1945.", ["Anne Frank died in 1945."]))["version"] == "with-p4"


@pytest.mark.skipif(not models.p4_available(), reason="the P4 model (models/p4) is not on this computer")
def test_the_real_p4_model_marks_a_wrong_year_and_not_the_right_answer():
    question = "When did Anne Frank die?"
    right = make_sample("Anne Frank died of typhus at Bergen-Belsen in February 1945, when she was 15. Her father Otto survived "
                        "and published her diary in 1947.", SOURCE, question)
    wrong = make_sample(right.answer.replace("1947", "1952"), SOURCE, question)
    r = signals.p4(right, split_sentences(right.answer))
    w = signals.p4(wrong, split_sentences(wrong.answer))
    assert max(x["p4_risk"] for x in r) < 0.5 < w[1]["p4_risk"]
    assert signals.p4_words(r) == []
    assert any("1952" in wrong.answer[a:b] for a, b, _ in signals.p4_words(w))
