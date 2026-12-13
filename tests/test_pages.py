"""The page of a PDF beside each piece of evidence (truth_guardian/pages.py, D-396)."""

import base64

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from test_documents import PAGE, joined, pdf_of, pdf_with, reads, scan_of

from truth_guardian.pages import marks_of, pages_of, with_pages, within
from truth_guardian.pipeline import make_sample
from truth_guardian.report import ConflictReport, Evidence, GivenPiece
from truth_guardian.schema import Document, Pages
from truth_guardian.web.app import create_app
from truth_guardian.web.documents import extract, split_at
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

ONE = "The bridge over the river Karun was opened in 1998."
TWO = "The steel came from the works in Ahvaz."
THREE = "The bridge has four lanes and is 412 metres long."


def test_a_pdf_tells_where_each_of_its_pages_begins():
    found = extract("bridge.pdf", pdf_of(ONE, TWO, THREE))
    marks = marks_of(found.by_page)
    assert [page for _, page in marks] == [1, 2, 3]
    assert [found.text[at:].split("\n")[0] for at, _ in marks] == [ONE, TWO, THREE]


def test_an_empty_page_is_counted_and_holds_nothing():
    found = extract("bridge.pdf", pdf_of(ONE, "", THREE))
    marks = marks_of(found.by_page)
    assert [page for _, page in marks] == [1, 3] and found.text[marks[1][0] :] == THREE


def test_a_scanned_page_is_named_like_any_other():
    words, read = "Anne Frank died in 1945. " * 6, "The bridge is 412 metres long."
    found = extract("mixed.pdf", joined(pdf_with(words), scan_of(PAGE), scan_of(PAGE)), reads(read)[0])
    assert pages_of(document(found.text, marks_of(found.by_page)), read) == [2, 3]


def test_a_long_document_cut_into_sources_keeps_the_pages_of_each():
    pages = [f"Page {name} speaks of the town and of its old bridge over the river." for name in ("one", "two", "three", "four")]
    text, marks = "\n\n".join(pages), marks_of(pages)
    parts = split_at(text, 150)
    assert len(parts) == 2 and all(text[at : at + len(part)] == part for at, part in parts)
    cut = [within(marks, at, part) for at, part in parts]
    assert cut[0][0] == (0, 1) and cut[1][0][0] == 0
    for (_, part), own in zip(parts, cut):
        for page, words in enumerate(pages, 1):
            if words in part:
                assert pages_of(document(part, own), words) == [page]


def test_a_page_that_runs_on_into_the_next_source_is_still_that_page():
    text = "First sentence of the long page. Second sentence of the long page. Third sentence of the long page."
    parts = split_at(text, 60)
    assert [within([(0, 7)], at, part) for at, part in parts] == [[(0, 7)]] * len(parts) and len(parts) > 1


def document(text: str, starts, read: str | None = None) -> Document:
    return Document(id="source1", text=text, pages=Pages(starts=starts, text=read) if starts else None)


def test_a_sentence_is_found_on_its_page():
    text = "\n\n".join([ONE, TWO, THREE])
    source = document(text, marks_of([ONE, TWO, THREE]))
    assert [pages_of(source, s) for s in (ONE, TWO, THREE)] == [[1], [2], [3]]


def test_a_sentence_that_stands_on_two_pages_names_both():
    pages = [f"Annual report\n{ONE}", f"Annual report\n{TWO}"]
    assert pages_of(document("\n\n".join(pages), marks_of(pages)), "Annual report") == [1, 2]


def test_words_inside_a_longer_sentence_of_another_page_are_not_that_sentence():
    pages = [f"Results\n{ONE}", "Results of the second year were lower."]
    assert pages_of(document("\n\n".join(pages), marks_of(pages)), "Results") == [1]


def test_part_of_a_sentence_a_check_read_names_every_page_it_stands_on():
    pages = [f"In short, {ONE[0].lower()}{ONE[1:]}", TWO, f"As said, {ONE[0].lower()}{ONE[1:]}"]
    assert pages_of(document("\n\n".join(pages), marks_of(pages)), "the river Karun was opened") == [1, 3]


def test_text_without_pages_or_not_in_the_document_has_none():
    assert pages_of(document(ONE, None), ONE) == []
    assert pages_of(document(ONE, [(0, 1)]), TWO) == []


def test_only_what_still_stands_as_the_file_had_it_has_a_page():
    read = "\n\n".join([ONE, THREE])
    changed = f"{ONE.replace('was opened', 'was not opened')}\n\nI added this sentence myself.\n\n{THREE}"
    source = document(changed, marks_of([ONE, THREE]), read)
    assert [pages_of(source, s) for s in changed.split("\n\n")] == [[], [], [2]]


def test_part_of_a_sentence_left_by_the_person_is_not_the_files():
    read = "It is not true that the bridge has six lanes."
    assert pages_of(document("The bridge has six lanes.", [(0, 4)], read), "The bridge has six lanes.") == []
    assert pages_of(document("the bridge has six lanes.", [(0, 4)], read), "the bridge has six lanes.") == []


class Shown(BaseModel):
    """A report in small: evidence inside lists, a piece of the evidence given, and two documents that disagree."""

    claims: list[Evidence]
    given: GivenPiece
    conflicts: list[ConflictReport]
    warnings: list[str] = ["nothing"]


def test_every_piece_of_evidence_in_a_report_gets_its_page():
    sample = make_sample("An answer.", [ONE, "\n\n".join([TWO, THREE])], pages=[None, Pages(starts=marks_of([TWO, THREE]))])
    shown = Shown(
        claims=[Evidence(text=ONE, document_id="source1"), Evidence(text=THREE, document_id="source2"), Evidence(text=THREE)],
        given=GivenPiece(text=TWO, status="quoted", source=Evidence(text=TWO, document_id="source2")),
        conflicts=[ConflictReport(first=ONE, first_document="source1", second=THREE, second_document="source2", first_value="1998", second_value="412")],
    )
    told = with_pages(shown, sample)
    assert [e.pages for e in told.claims] == [[], [2], []] and told.given.source.pages == [1]
    assert (told.conflicts[0].first_pages, told.conflicts[0].second_pages) == ([], [2])
    plain = {"claims": {"__all__": {"pages"}}, "given": {"source": {"pages"}}, "conflicts": {"__all__": {"first_pages", "second_pages"}}}
    assert told.model_dump(exclude=plain) == shown.model_dump(exclude=plain)


def test_an_empty_source_before_a_pdf_does_not_move_its_pages():
    sample = make_sample("An answer.", ["", TWO], pages=[None, Pages(starts=[(0, 5)])])
    assert [(d.id, d.pages.starts if d.pages else None) for d in sample.documents] == [("source2", [(0, 5)])]


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(store=ExampleStore(ROOT), load=False)) as c:
        yield c


def test_the_documents_endpoint_says_where_the_pages_begin(client):
    read = client.post("/api/documents", json={"name": "bridge.pdf", "data": base64.b64encode(pdf_of(ONE, TWO)).decode()}).json()
    assert len(read["parts"]) == len(read["starts"]) == 1
    (first, second), text = read["starts"][0], read["parts"][0]
    assert first == [0, 1] and second[1] == 2 and text[second[0] :] == TWO
    plain = client.post("/api/documents", json={"name": "bridge.txt", "data": base64.b64encode(ONE.encode()).decode()}).json()
    assert plain["starts"] == [None]
