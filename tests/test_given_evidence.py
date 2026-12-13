"""D-387: the evidence given with an answer is checked against the sources and never counts as one beside them; over short
sources a number or name is a conflict only when a source says it otherwise; and a claim shows more of what was read for it."""

import threading
from types import SimpleNamespace

import numpy as np
import pytest

from truth_guardian import errortype
from truth_guardian.evidence import GIVEN, MAX_GIVEN, given_sentences, misquotes, quoted_from, same_words
from truth_guardian.heal import corrections
from truth_guardian.models import NLI_LABELS
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.report import ClaimReport, Evidence, LanguageReport, Report, given_report, with_given
from truth_guardian.web.engine import Engine, NotChecked

from test_report_and_pipeline import fake_encode, trained_model

BRIDGE = "The Port Alder bridge opened in 1998. It is 650 metres long and was designed by Helen Ward."
MUSEUM = "The Riverside Museum holds 12,000 books. It is closed on Mondays."


def report_of(sample, statuses: dict[str, str]) -> Report:
    """One claim a line, each with the status its first word stands for and the bridge's opening as its evidence."""
    claims, at = [], 0
    for line in sample.answer.split("\n"):
        status = statuses[line.split()[0]]
        claims.append(ClaimReport(start=at, end=at + len(line), text=line, status=status, risk=0.1 if status == "supported" else 0.9, explanation="x", action="keep",
                                  evidence=Evidence(text="The Port Alder bridge opened in 1998.", document_id="source1")))
        at += len(line) + 1
    return Report(id=sample.id, verdict="hallucinated", risk=0.9, response_threshold=0.4, sentence_threshold=0.3, claims=claims)


def test_a_quote_is_found_word_for_word_and_an_ellipsis_may_leave_words_out():
    sample = make_sample("x", [MUSEUM, BRIDGE])
    assert quoted_from("the port alder bridge opened in 1998", sample).document == 1
    assert quoted_from("“It is closed on Mondays.”", sample).document == 0
    assert quoted_from("The Port Alder bridge ... was designed by Helen Ward.", sample).document == 1
    assert quoted_from("It was designed by Helen Ward … The Port Alder bridge opened", sample) is None  # not in that order
    assert quoted_from("The Port Alder bridge opened in 1850.", sample) is None
    assert quoted_from("It is closed on Mon", sample) is None  # whole words only
    assert quoted_from("桥于1998年开放", make_sample("x", ["该桥于1998年开放。"])).document == 0  # no spaces between words there
    assert same_words("It is closed on Mondays", MUSEUM) and not same_words("It is closed on Fridays", MUSEUM)
    assert given_sentences(["One fact. Another fact.", "One fact.", " "]) == ["One fact.", "Another fact."]


def test_a_quote_with_one_number_or_name_changed_is_not_the_source_in_other_words():
    held = "The militants struck the town of Kerawa on March 10 in a failed attempt to take the army base there."
    assert misquotes(held.replace("10", "12"), held) and not misquotes(held.replace("failed", "vain"), held)
    assert not misquotes("On March 12 they attacked Kerawa.", held)  # said in other words: the models judge it
    sample = make_sample("x", [held], evidence=[held.replace("10", "12")])
    sure = lambda s: Report(id="x", verdict="grounded", risk=0.1, response_threshold=0.4, sentence_threshold=0.3, claims=[ClaimReport(
        start=0, end=len(s.answer), text=s.answer, status="supported", risk=0.1, explanation="x", action="keep", evidence=Evidence(text=held, document_id="source1"))])
    assert given_report(sample, sure).pieces[0].status == "changed"


def test_given_evidence_is_checked_against_the_sources_and_a_quote_needs_no_model():
    asked = []

    def check(sample):
        asked.append(sample)
        return report_of(sample, {"Reworded": "supported", "Port": "contradicted", "Nobody": "unsupported"})

    given = ["The Port Alder bridge opened in 1998.\nReworded the bridge is from 1998.\nPort Alder's bridge opened in 1850.\nNobody paid the Danish government."]
    sample = make_sample("The bridge opened in 1998.", [BRIDGE], "When did it open?", evidence=given)
    assert [d.text for d in sample.documents] == [BRIDGE] and sample.evidence == given
    found = given_report(sample, check)
    assert [p.status for p in found.pieces] == ["quoted", "supported", "changed", "absent"] and not found.as_source
    assert found.pieces[0].source.document_id == "source1" and found.pieces[3].source is None
    assert len(asked) == 1 and asked[0].evidence is None and asked[0].question is None and "opened in 1998" not in asked[0].answer.split("\n")[0]
    assert given_report(make_sample("x", [BRIDGE], evidence=[BRIDGE]), lambda s: pytest.fail("a quote was read by the models")).pieces[0].status == "quoted"
    assert [p.status for p in given_report(sample, lambda s: None).pieces] == ["quoted", "unread", "unread", "unread"]
    assert given_report(make_sample("x", [BRIDGE]), check) is None
    asked.clear()
    mixed = given_report(make_sample("x", [BRIDGE], evidence=["Reworded it opened in 1998.", "پل در سال ۱۹۹۸ باز شد."]), lambda s: check(s) if s.answer[0] == "R" else None)
    assert [p.status for p in mixed.pieces] == ["supported", "unread"] and len(asked) == 1  # each script on its own
    persian = lambda s: check(s).model_copy(update={"language": LanguageReport(check="persian", answer="fa", sources=["fa"], measured=True)})
    assert [p.status for p in given_report(make_sample("x", ["پل در سال ۱۹۹۸ باز شد."], evidence=["Reworded it opened in 1998."]), persian).pieces] == ["unread"]
    bare = lambda s: check(s).model_copy(update={"claims": [c.model_copy(update={"evidence": None}) for c in check(s).claims]})
    assert [p.status for p in given_report(make_sample("x", [BRIDGE], evidence=["Reworded it opened in 1998."]), bare).pieces] == ["absent"]
    long = given_report(make_sample("x", [" ".join(f"Fact {i} is here." for i in range(40))], evidence=[f"Fact {i} is here." for i in range(40)]), check)
    assert len(long.pieces) == MAX_GIVEN and long.left == 10


def test_evidence_stands_in_for_the_sources_only_when_none_is_given():
    alone = make_sample("The bridge opened in 1998.", [" "], "When?", evidence=[BRIDGE, " "])
    assert [(d.id, d.source) for d in alone.documents] == [("source1", GIVEN)]
    assert given_report(alone, lambda s: pytest.fail("nothing to compare it with")).as_source
    assert make_sample("x", [], "When?").documents[0].id == "task"
    steps = [{"step": 1, "kind": "action", "content": "search", "observation": "It opened in 1998."}]
    assert [d.id for d in make_sample("x", [], None, steps, evidence=[BRIDGE]).documents] == ["step1"]


def test_the_report_marks_the_shown_sentences_the_given_evidence_holds_and_keeps_its_verdict():
    sample = make_sample("Reworded the bridge opened in 1998.", [BRIDGE], evidence=["The Port Alder bridge opened in 1998."])
    report = report_of(sample, {"Reworded": "supported"})
    report = report.model_copy(update={"claims": [report.claims[0].model_copy(update={"more_evidence": [Evidence(text="It is 650 metres long.", document_id="source1")]})]})
    marked = with_given(report, given_report(sample, None))
    assert marked.claims[0].evidence.given is True and marked.claims[0].more_evidence[0].given is False
    assert (marked.verdict, marked.risk) == (report.verdict, report.risk)
    assert with_given(report, None).claims[0].evidence.given is None


def test_the_engine_checks_given_evidence_last_and_survives_a_language_no_check_reads(monkeypatch):
    engine = Engine.__new__(Engine)
    engine._lock = threading.Lock()
    read = []

    def one(sample, profile, policy, progress, hint):
        read.append((sample.answer, profile))
        if "språk" in sample.answer:
            raise NotChecked(SimpleNamespace(answer="no", sources=["en"]), "language")
        return report_of(sample, {"The": "supported", "Reworded": "supported"})

    monkeypatch.setattr(engine, "_read", one)
    stages = []
    report = engine.analyze(make_sample("The bridge opened in 1998.", [BRIDGE], evidence=["Reworded it opened in 1998."]), "law", progress=stages.append)
    assert stages == ["given"] and [p.status for p in report.given.pieces] == ["supported"]
    assert read == [("The bridge opened in 1998.", "law"), ("Reworded it opened in 1998.", None)]
    assert engine.analyze(make_sample("The bridge opened in 1998.", [BRIDGE])).given is None
    assert engine.analyze(make_sample("The bridge opened in 1998.", [BRIDGE], evidence=["Et annet språk"])).given.pieces[0].status == "unread"


def contradiction(yes: bool):
    return lambda pairs: np.array([[0.9, 0.05, 0.05] if yes else [0.02, 0.03, 0.95] for _ in pairs])


def test_an_absent_number_or_name_is_no_conflict_and_a_changed_one_is(monkeypatch):
    read = ["The Riverside Museum opened in 1950 and holds 12,000 books.", "It is closed on Mondays."]
    assert NLI_LABELS[0] == "contradiction" and set(NLI_LABELS) == {"contradiction", "entailment", "neutral"}
    never = lambda pairs: pytest.fail("the words settle it")
    assert errortype.differs("The museum opened in 1960.", ["1960"], read, never) == read[0]
    assert errortype.differs("The museum was painted by Anna Keller for guests.", ["Anna Keller"], read, contradiction(False)) == ""
    assert errortype.differs("A grand museum shop sold 45 rare paintings.", ["45"], read, contradiction(True)) == ""  # too little in common
    assert errortype.differs("Museum books show 45 rare paintings.", ["45"], read, contradiction(True)) == read[0]
    assert errortype.differs("Museum books show 45 rare paintings.", ["45"], read, contradiction(False)) == ""
    # the part that holds the wrong value is read, not the rest of its sentence
    bridge = ["The Port Alder bridge opened in 1998.", "It is 650 metres long and was designed by Helen Ward."]
    assert errortype.differs("It opened in 1975 and is 650 metres long.", ["1975"], bridge, never) == bridge[0]
    assert errortype.differs("It opened in 1998, and was designed by Anna Keller.", ["Anna Keller"], bridge, never) == bridge[1]
    assert errortype.differs("The bridge opened in 1998 and was paid for by the Danish government.", ["Danish"], bridge, contradiction(True)) == ""
    assert errortype.differs("It links Port Alder, Riverside and Danville.", ["Danville"], bridge, contradiction(False)) == ""  # the whole claim, as the part is the name alone


def test_over_a_short_source_the_label_the_evidence_and_the_fix_follow_and_the_verdict_stays():
    source = ["Anne Frank died in 1945 in Bergen-Belsen. The camp was liberated weeks later. Many prisoners were ill."]
    (changed,) = analyze(make_sample("Anne Frank died in 2022 in Bergen-Belsen.", source), trained_model(), encode=fake_encode).claims
    assert changed.status == "contradicted" and changed.explanation == "a number, date or name differs from what the sources say" and "1945" in changed.evidence.text
    absent = analyze(make_sample("Her diary sold 30 million copies.", source), trained_model(), encode=fake_encode, classify=contradiction(False))
    claim = absent.claims[0]
    if claim.status != "supported":  # flagged by the small model the tests train
        assert claim.status == "unsupported" and claim.explanation == "a number, date or name does not appear in the sources" and claim.action == "remove"
        assert absent.verdict == "hallucinated" or absent.risk < absent.response_threshold  # as when it was called a conflict
        assert all(source[0][:20] not in c.new for c in corrections(absent))  # healing does not paste a sentence about something else


def test_a_claim_shows_the_next_sentences_the_models_read():
    sample = make_sample("The bridge opened in 1998.", [BRIDGE + " Trucks may not cross it.", MUSEUM])
    (claim,) = analyze(sample, trained_model(), encode=fake_encode).claims
    assert len(claim.more_evidence) == 2 and claim.evidence.text not in [e.text for e in claim.more_evidence]
    assert all(e.document_id in ("source1", "source2") for e in claim.more_evidence)
