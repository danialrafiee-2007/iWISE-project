"""D-322: the check made faster without changing what it says. TG1 (the detector) runs after the score and only when a
sentence is flagged, if P4 reads the answer; the heavy models run side by side; TG1's outputs are kept like the
others'. The reports come out the same as before."""

import threading
import time

from test_report_and_pipeline import SOURCE, fake_encode, trained_model

from truth_guardian import models
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.signals import lexical, symbolic

RIGHT = make_sample("Anne Frank died in 1945 in Bergen-Belsen.", [SOURCE])
WRONG = make_sample("Anne Frank died in 2022 in Bergen-Belsen.", [SOURCE])


def rows(key, value):
    return lambda sample, sentences: [{key: value} for _ in sentences]


def detector_spy(calls):
    def detector(sample, sentences):
        calls.append(sample.answer)
        return [{"det_max": 0.9, "det_tokens": [[s.start, s.start + 5, 0.9]]} for s in sentences]
    return detector


def check(sample, fns, model=None, progress=None):
    return analyze(sample, model or trained_model(), use_polarity=False, signal_fns=fns, encode=fake_encode, progress=progress)


def test_tg1_runs_after_the_score_and_only_for_a_flagged_answer_when_p4_reads_it():
    model, calls, stages = trained_model(), [], []
    fns = {"lexical": lexical, "symbolic": symbolic, "p4": rows("p4_tokens", []), "detector": detector_spy(calls)}
    check(RIGHT, fns, model, stages.append)
    assert calls == [] and "detector" not in stages  # nothing flagged: TG1 not needed
    stages.clear()
    report = check(WRONG, fns, model, stages.append)
    assert calls == [WRONG.answer] and stages.index("detector") > stages.index("score")
    assert report.verdict != "grounded"


def test_tg1_runs_as_before_when_p4_does_not_read_the_answer():
    calls = []
    check(RIGHT, {"lexical": lexical, "symbolic": symbolic, "detector": detector_spy(calls)})
    assert calls == [RIGHT.answer]  # over short sources TG1's words are the suspect words


def test_the_heavy_models_run_side_by_side_and_the_report_is_the_same(monkeypatch):
    seen = {}

    def slow(name, key, value):
        def fn(sample, sentences):
            seen[name] = threading.current_thread().name
            time.sleep(0.4)
            return [{key: value} for _ in sentences]
        return fn

    fns = {"lexical": lexical, "symbolic": symbolic, "p3": slow("p3", "p3_risk", 0.2), "hhem": slow("hhem", "hhem_consistency", 0.8),
           "p4": slow("p4", "p4_tokens", [])}
    model = trained_model()
    started = time.perf_counter()
    together = check(WRONG, fns, model)
    side_by_side = time.perf_counter() - started
    assert len(set(seen.values())) == 3 and side_by_side < 1.0
    monkeypatch.setenv("TG_PARALLEL_SIGNALS", "0")
    started = time.perf_counter()
    alone = check(WRONG, fns, model)
    assert time.perf_counter() - started >= 1.2
    assert together.model_dump() == alone.model_dump()


def test_tg1_outputs_are_kept_and_only_new_pairs_are_read():
    read = []

    def tokens(pairs):
        read.append(list(pairs))
        return [[(0, 3, 0.5 + i / 10)] for i, _ in enumerate(pairs)]

    name = "detector-test"
    first = models.cached_rows(name, [("e", "a"), ("e", "b")], tokens)
    again = models.cached_rows(name, [("e", "b"), ("e", "c"), ("e", "a")], tokens)
    assert read == [[("e", "a"), ("e", "b")], [("e", "c")]]
    assert again[0] == first[1] and again[2] == first[0]
    assert models.cached_rows(name, [], lambda pairs: []) == []


def test_forget_drops_every_reading_kept_from_earlier_inputs():
    """D-353: the web app forgets before each check, so a question asked again is read again by the models; the
    models' readings, P4's and P7's, the source sentences with their embeddings and the word indexes all go."""
    import numpy as np

    from truth_guardian import correct, errortype, evidence, pipeline, polarity, signals

    models.cached_rows("forget-test", [("e", "a")], lambda pairs: [[(0, 1, 0.5)] for _ in pairs])
    evidence._evidence(lambda sentences: np.zeros((len(sentences), 2)), ("Anne Frank died in 1945.",))
    signals._bm25(("anne frank died",))
    correct._source_index(("Anne Frank died in 1945.",))
    polarity._index(("Anne Frank died in 1945.",))
    kept = (models.p4_tokens, errortype._probabilities, evidence._evidence, signals._bm25, correct._source_index, polarity._index)
    assert models._memo and all(f.cache_info().currsize for f in kept[2:])
    pipeline.forget()
    assert models._memo == {} and not any(f.cache_info().currsize for f in kept)
