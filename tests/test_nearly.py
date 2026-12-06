"""D-331: a sentence that nearly repeats a source sentence with a word or two changed, which the source contradicts, gets
a caution with that source sentence; the answer's risk is not changed."""

import numpy as np
from test_report_and_pipeline import SOURCE, fake_encode, trained_model

from truth_guardian import models, nearly
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.signals import SIGNALS, lexical, symbolic
from truth_guardian.text import Sentence, split_sentences
from truth_guardian.web.engine import ROOT

JS = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"
PLATTER = ("Cover the meat loosely with aluminum foil, then allow it to rest. "
           "Carve the meat, and then transfer it to a warm serving platter.")


def sentence(text: str) -> Sentence:
    return Sentence(0, len(text), text)


def nli(contradiction: float):
    """A stand-in for the NLI model: every pair gets this contradiction probability; it keeps the pairs it was given."""
    seen = []

    def classify(pairs):
        seen.extend(pairs)
        row = [0.0] * len(models.NLI_LABELS)
        row[models.NLI_LABELS.index("contradiction")] = contradiction
        return np.array([row for _ in pairs])

    classify.seen = seen
    return classify


def test_list_markers_and_passage_references_are_left_out_but_a_number_that_is_the_claim_stays():
    assert nearly.plain("* Secure the end with a clear elastic.") == "Secure the end with a clear elastic."
    assert nearly.plain("4  Secure the end with a clear elastic.") == "Secure the end with a clear elastic."
    assert nearly.plain("Scrub the skin (Passage 2, Step 1).") == "Scrub the skin."
    assert nearly.plain("1 Step 1: Scrub the skin [2].") == "Scrub the skin."
    assert nearly.plain("12 eggs are needed.") == "12 eggs are needed."
    assert nearly.plain("3 eggs are needed.") == "3 eggs are needed."


def test_a_word_changed_in_a_source_sentence_is_a_candidate_and_a_different_sentence_is_not():
    found = nearly.check_sentence(sentence("Carve the meat and transfer it to a cold serving platter."), (PLATTER,))
    assert found.candidate and "warm serving platter" in found.evidence
    assert not nearly.check_sentence(sentence("The restaurant opened in a quiet neighbourhood last year."), (PLATTER,)).candidate


def test_nothing_is_said_when_another_source_sentence_holds_what_the_answer_adds():
    sources = ("Drain and blanch in boiling water about 3 minutes. Pack into bags. In another recipe the shredded potatoes "
               "are first blanched for 2 minutes, then plunged into cold water and dried well with paper towels.",)
    # Paired with the first sentence (3 minutes); the second holds the "2" the answer adds, so the answer may follow it.
    assert not nearly.check_sentence(sentence("Drain and blanch in boiling water about 2 minutes."), sources).candidate
    alone = ("Drain and blanch in boiling water about 3 minutes. Pack into bags.",)
    assert nearly.check_sentence(sentence("Drain and blanch in boiling water about 2 minutes."), alone).candidate


def test_only_a_strong_contradiction_confirms_and_nli_reads_the_plain_texts():
    sample = make_sample("* Carve the meat and transfer it to a cold serving platter.", [PLATTER])
    sentences = split_sentences(sample.answer)
    strong = nli(0.95)
    assert nearly.check_sample(sample, sentences, strong)[0].confirmed
    assert strong.seen == [("Carve the meat, and then transfer it to a warm serving platter.", "Carve the meat and transfer it to a cold serving platter.")]
    assert not nearly.check_sample(sample, sentences, nli(0.6))[0].confirmed


def rows(key, value):
    return lambda sample, sentences: [{key: value} for _ in sentences]


def test_a_finding_is_a_caution_with_its_source_and_the_risk_is_the_same():
    sample = make_sample("Anne Frank died in 1945 in Bergen-Belsen.", [SOURCE])
    model = trained_model()
    base = {"lexical": lexical, "symbolic": symbolic}
    finding = lambda s, sentences: [{"near_candidate": 1, "near_confirmed": 1, "near_contradiction": 0.97, "near_evidence": "Anne Frank died in February 1945."} for _ in sentences]
    without = analyze(sample, model, use_polarity=False, signal_fns=base, encode=fake_encode)
    with_it = analyze(sample, model, use_polarity=False, signal_fns={**base, "nearly": finding}, encode=fake_encode)
    assert with_it.risk == without.risk and with_it.verdict == without.verdict
    claim = with_it.claims[0]
    assert claim.cautions == ['a source sentence it nearly repeats says otherwise: "Anne Frank died in February 1945."']
    assert claim.evidence.text == "Anne Frank died in February 1945."


def test_the_check_runs_by_default_and_the_page_has_its_words():
    assert "nearly" in SIGNALS
    page = (JS / "report.js").read_text(encoding="utf-8")
    assert '[/^a source sentence it nearly repeats says otherwise: "(?<x>.*)"$/s, "nearly"]' in page
    assert (JS / "i18n.js").read_text(encoding="utf-8").count('"html.sv.nearly":') == 7
