"""A number that stands in the sources, but not where they speak of what the sentence says (D-399)."""

from pathlib import Path

import pytest

from truth_guardian.correct import suggest
from truth_guardian.elsewhere import misplaced
from truth_guardian.explain import ELSEWHERE, explain_sentence
from truth_guardian.pipeline import make_sample
from truth_guardian.schema import HallucinationType
from truth_guardian.signals import symbolic
from truth_guardian.text import split_sentences

FILE = (
    "The check of an answer takes 8.1 seconds on a laptop processor. Most of that time goes to the long reader. "
    "It was timed on two hundred answers in December. The office has new windows. The garden is closed on Mondays. "
    "The search reads keywords with BM25 and keeps the closest passages. Rain is expected later this week. "
    "The museum opened in May. Its first hall shows old maps. The second hall shows coins. "
    "The bus to the station leaves every 25 minutes from the main gate."
)


def read(answer: str, risk: float, source: str = FILE, question: str | None = None) -> list[dict]:
    sample = make_sample(answer, [source], question)
    sentences = split_sentences(answer)
    return misplaced(sample, sentences, symbolic(sample, sentences), [{"p3_risk": risk} for _ in sentences])


def test_a_number_of_another_part_of_the_file_is_not_known_where_tg3_finds_no_support():
    answer = "The check of an answer takes 25 seconds on a laptop processor."
    (row,) = read(answer, 0.92)
    assert (row["sym_numbers"], row["sym_numbers_unmatched"]) == (1, 1) and row["sym_elsewhere"] == [[29, 31]]
    assert [answer[a:b] for a, b in row["sym_spans"]] == ["25"]


def test_the_number_the_file_gives_there_is_known():
    (row,) = read("The check of an answer takes 8.1 seconds on a laptop processor.", 0.92)
    assert row["sym_numbers_unmatched"] == 0 and not row.get("sym_elsewhere")


def test_where_tg3_finds_support_the_place_alone_says_nothing():
    """RAGTruth dev: of 443 sentences whose number stands only elsewhere people marked 17% as wrong; 66% of those TG3 finds no support for."""
    (row,) = read("The check of an answer takes 25 seconds on a laptop processor.", 0.2)
    assert row["sym_numbers_unmatched"] == 0 and not row["sym_spans"]


def test_a_number_inside_a_name_is_no_figure():
    """BM25 beside the words does not make 25 known there, and the 25 of the answer's own BM25 is not looked for."""
    near = "The search of keywords with BM25 takes 3 seconds."
    (row,) = read("The search of keywords takes 25 seconds.", 0.9, f"{near} " + "The garden is closed today. " * 6 + "The bus leaves every 25 minutes.")
    assert row["sym_numbers_unmatched"] == 1
    (row,) = read("The search of keywords with BM25 takes 3 seconds.", 0.9, f"{near} " + "The garden is closed today. " * 6)
    assert row["sym_numbers_unmatched"] == 0


def test_a_number_of_the_question_is_known():
    (row,) = read("The check of an answer takes 25 seconds on a laptop processor.", 0.9, question="Does the check take 25 seconds?")
    assert row["sym_numbers_unmatched"] == 0


def test_a_number_in_no_source_is_counted_once():
    (row,) = read("The check of an answer takes 43 seconds on a laptop processor.", 0.97)
    assert row["sym_numbers_unmatched"] == 1 and len(row["sym_spans"]) == 1 and not row.get("sym_elsewhere")


def test_only_the_sentence_with_the_number_is_marked_and_the_signal_itself_is_left_as_it_was():
    sample = make_sample("The museum opened in May. The check of an answer takes 25 seconds on a laptop processor.", [FILE])
    sentences = split_sentences(sample.answer)
    before = symbolic(sample, sentences)
    rows = misplaced(sample, sentences, before, [{"p3_risk": 0.9}] * 2)
    assert [r["sym_numbers_unmatched"] for r in rows] == [0, 1] and [r["sym_numbers_unmatched"] for r in before] == [0, 0]
    assert [sample.answer[a:b] for a, b in rows[1]["sym_spans"]] == ["25"]


@pytest.mark.parametrize("more", [{}, {"p7_kind": [0.0, 0.0, 1.0, 0.0]}])
def test_the_report_does_not_say_that_such_a_number_is_in_no_source(more):
    (row,) = read("The check of an answer takes 25 seconds on a laptop processor.", 0.92)
    found = explain_sentence({**row, **more}, 0, 62)
    assert found.spans == [(29, 31)] and found.reason.startswith("the sources have this number, but not where they speak of this")
    assert more or found.type is HallucinationType.NUMERIC_ENTITY_MISMATCH


def fixes(answer: str, source: str, number: str) -> list[str | None]:
    sample, at = make_sample(answer, [source]), answer.index(number)
    return [f.replacement for f in suggest(sample, split_sentences(answer)[0], [[at, at + len(number)]])]


def test_the_number_the_file_gives_there_is_suggested_only_where_its_words_match():
    """Of the numbers Fix-it proposed on the choosing half 7 of 36 were wrong, and none of the 24 it was this sure of."""
    assert fixes("The bus to the station leaves every 40 minutes.", FILE + " The museum closes for 40 days.", "40") == ["25"]
    slides = "8.1 s\nmean time of a whole check\non a laptop processor, down\nfrom 11.6 s\nThe bus leaves every 25 minutes.\nmean whole check, median 7.25 s (20 answers)"
    assert fixes("The mean time of a whole check on a laptop processor is 25 s.", slides, "25") == [None]


def test_the_page_says_it_in_its_seven_languages():
    js = Path(__file__).parents[1] / "src" / "truth_guardian" / "web" / "static_html" / "js"
    assert f'[/^{ELSEWHERE}$/, "numberElsewhere"]' in (js / "report.js").read_text(encoding="utf-8")
    said = [line.split(": ", 1)[1] for line in (js / "i18n.js").read_text(encoding="utf-8").splitlines() if line.startswith('  "html.sv.numberElsewhere":')]
    assert len(set(said)) == 7 and said[0] == f'"{ELSEWHERE}",'
