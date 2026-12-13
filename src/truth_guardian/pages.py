"""The page of a PDF a piece of evidence stands on (D-396).

A PDF's pages are joined into one text, which is checked as one source or, when it is long, as several. Where each page
begins stays beside that text, so the report can say "Source 1, page 7" and a person opens the file there. Text typed by
hand, a Word file, a web page and a text file have no pages. A person may change a file's text before the check: the text as
it was read then stays beside it too, and a page is told only for a sentence that still stands in it whole.
"""

import re
from bisect import bisect_right
from collections.abc import Sequence

from pydantic import BaseModel

from truth_guardian.schema import Document, Pages, Sample
from truth_guardian.text import split_sentences


def marks_of(by_page: Sequence[str]) -> list[tuple[int, int]]:
    """Where each page begins, as (character, page), in the pages joined by an empty line (web/documents.py joins them so);
    an empty page is counted and has no place."""
    marks, at = [], 0
    for page, text in enumerate(by_page, 1):
        if text:
            marks.append((at, page))
            at += len(text) + 2
    return marks


def whole(page: int | None) -> Pages | None:
    """For a passage of the library, which is cut within one page."""
    return Pages(starts=[(0, page)]) if page else None


def within(marks: Sequence[tuple[int, int]], start: int, part: str) -> list[tuple[int, int]]:
    """The marks of the part of the text that begins at start; the page running on into it begins it."""
    before = [page for at, page in marks if at <= start]
    return [(0, before[-1])] * bool(before) + [(at - start, page) for at, page in marks if start < at < start + len(part)]


def pages_of(document: Document, text: str) -> list[int]:
    """The pages of the document a sentence stands on, every one when it is written on several. A whole sentence is looked
    for: a heading's word inside another page's sentence is not that heading. Text a signal cut otherwise than
    split_sentences does is taken where it stands, unless the person changed the file's text."""
    wanted = text.strip()
    if not document.pages or not wanted:
        return []
    read = document.pages.text or document.text
    places = [(s.start, s.end) for s in split_sentences(read) if s.text.strip() == wanted]
    if not places and document.pages.text is None:
        places = [m.span() for m in re.finditer(re.escape(wanted), read)]
    if not places and " … " in wanted:  # sentences far apart, as evidence.quoted_from brings them
        return sorted({page for part in wanted.split(" … ") for page in pages_of(document, part)})
    starts = sorted(document.pages.starts)
    first = [bisect_right(starts, start, key=lambda m: m[0]) for start, _ in places]
    return sorted({page for i, (_, end) in zip(first, places) for at, page in starts[max(i - 1, 0) :] if at < end})


def with_pages[R: BaseModel](report: R, sample: Sample) -> R:
    """The report with the pages of every sentence that names its source: evidence, and two documents that disagree. Nothing
    is judged here: the report is otherwise the same."""
    documents = {d.id: d for d in sample.documents if d.pages}
    if not documents:
        return report
    found: dict[tuple[str, str], list[int]] = {}

    def look(document: str | None, text: str) -> list[int]:
        if document not in documents:
            return []
        if (document, text) not in found:
            found[document, text] = pages_of(documents[document], text)
        return found[document, text]

    def walk(value):
        if type(value) is list:
            return [walk(v) for v in value]
        if not isinstance(value, BaseModel):
            return value
        fields = type(value).model_fields
        changed = {name: walk(getattr(value, name)) for name in fields if isinstance(getattr(value, name), list | BaseModel)}
        if {"text", "document_id", "pages"} <= fields.keys():
            changed["pages"] = look(value.document_id, value.text)
        if "first_pages" in fields:
            changed |= {"first_pages": look(value.first_document, value.first), "second_pages": look(value.second_document, value.second)}
        return value.model_copy(update=changed)

    return walk(report)
