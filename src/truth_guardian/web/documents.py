"""Text from a document the user drops in as a source: PDF, Word (.docx), HTML, Markdown or plain text.

Everything is read in memory, offline, with caps on size and pages. A long document is split at paragraph or
sentence boundaries into parts no longer than one source may be, so it can be checked as several sources.

A page of a PDF that is a picture (a scan) is read by the offline text reader (media/scans.py, D-391), and what comes
back names those pages, as a reader may misread a letter or a digit where a text layer does not.
"""

import io
import re
import zipfile
from collections import Counter
from collections.abc import Callable
from html.parser import HTMLParser
from typing import NamedTuple
from xml.etree import ElementTree

MAX_BYTES = 10_000_000
MAX_PAGES = 300
MAX_SCANS = 60  # pictures of pages read in one PDF: two minutes on the team's computer
FEW_LETTERS = 100  # a page with fewer letters than this may be a picture with only a scanning app's stamp as its text
MAX_WORD_XML_BYTES = 50_000_000
TEXT_TYPES = {".txt", ".md", ".markdown", ".csv", ".json", ".log"}
HTML_TYPES = {".html", ".htm"}
SUPPORTED = sorted({".pdf", ".docx", *TEXT_TYPES, *HTML_TYPES})
_PRINTED_NUMBER = re.compile(r"[^\w]*(\d{1,4})[^\w]*$")
# A number in Persian or Arabic digits with the marks inside it. A hyphen is inside it between Persian digits only:
# between Arabic ones it parts two numbers, the first of them on the right.
_EASTERN = re.compile(r"[۰-۹٠-٩](?:[۰-۹٠-٩]|[.,/:٫٬](?=[۰-۹٠-٩])|(?<=[۰-۹])-(?=[۰-۹]))*")
_ONE_SET = str.maketrans("٠١٢٣٤٥٦٧٨٩", "۰۱۲۳۴۵۶۷۸۹")  # some fonts mix the two sets of digits in one number
CELLS = 12  # neighbouring numbers of a table's row looked for in one that ran together
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class Scans(NamedTuple):
    """The pages that are pictures, numbered from 1."""

    read: list[int]
    unsure: list[int]  # read, with words the reader was not sure of
    unread: list[int]  # past MAX_SCANS, no words found in the picture, or the text reader could not run
    reader: str | None
    why: str | None = None  # what stopped the text reader


class Extracted(NamedTuple):
    kind: str
    text: str
    pages: int | None
    by_page: list[str] | None = None
    scans: Scans | None = None


# Reads pages of a PDF (its bytes, the pages numbered from 0) with media/scans.py; raises ValueError with words for the person.
ReadScans = Callable[[bytes, list[int]], dict]


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


class _HtmlText(HTMLParser):
    BLOCKS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "blockquote"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _scans(data: bytes, by_page: list[str], read: ReadScans | None) -> Scans | None:
    """Puts the words of the pages that are pictures in by_page."""
    few = {i: text for i, text in enumerate(by_page) if sum(map(str.isalpha, text)) < FEW_LETTERS}
    if not few:
        return None
    from truth_guardian.media import scans

    try:
        pages = scans.pictures(data, few)
    except ImportError:
        why = "the reader of scanned pages is not on this computer yet; run TruthGuardian.bat setup once with internet"
        return Scans([], [], [i + 1 for i, text in few.items() if not text.strip()], None, why)
    except RuntimeError:  # PDFium cannot open every file pypdf can
        return None
    if not pages:
        return None
    try:
        found = (read or scans.read)(data, pages[:MAX_SCANS])
    except ValueError as e:
        return Scans([], [], [i + 1 for i in pages], None, str(e))
    done, unsure = [], []
    for i, reading in found.items():
        text = scans.flow(reading)
        words, held = ([w.casefold() for w in re.findall(r"\w+", t)] for t in (text, by_page[i]))
        if held and len(set(words) - set(held)) <= len(held) / 2:
            pages.remove(i)  # a slide or a cover whose words are text over a picture: they are kept as they are
        elif len(words) >= scans.MIN_WORDS:
            by_page[i] = text
            done.append(i + 1)
            if (reading.quality or 0) < scans.SURE:
                unsure.append(i + 1)
    if not pages:
        return None
    reader = next((reading.reader for reading in found.values()), None)
    return Scans(sorted(done), sorted(unsure), [i + 1 for i in pages if i + 1 not in done], reader)


def without_printed_numbers(by_page: list[str]) -> list[str]:
    """The pages without the number printed at their head or foot: alone on its line it is no fact of the document, and it
    can be taken for one (a page's 25 for an answer's "25 seconds"). It is known by counting: on most pages, three at the
    least, the number goes up with the page."""
    for edge in (0, -1):
        lines = [text.strip().split("\n") for text in by_page]
        numbers = {i: int(m[1]) - i for i, own in enumerate(lines) if (m := _PRINTED_NUMBER.match(own[edge]))}
        if not numbers:
            continue
        step, pages = Counter(numbers.values()).most_common(1)[0]
        if pages >= 3 and pages * 2 > sum(bool(text.strip()) for text in by_page):
            by_page = ["\n".join(own[1:] if edge == 0 else own[:-1]) if numbers.get(i) == step else text for i, (own, text) in enumerate(zip(lines, by_page))]
    return by_page


def straight_numbers(by_page: list[str], again: list[str]) -> list[str]:
    """The pages with their numbers in Persian and Arabic digits the right way round. pypdf puts each letter of a
    right-to-left line before the last one, and the digits with them: 1405 comes out as 5041, in most files and not for
    every number of one. `again` is the same pages as PDFium reads them: its digits are right, its letters not always.
    So a number is turned when that page holds it only the other way round, and one it does not tell of goes the way
    most of the file's went. The numbers of neighbouring cells that came out as one are set apart."""
    pages = [_EASTERN.findall(text.translate(_ONE_SET)) for text in again]
    ways = Counter()
    for text, numbers in zip(by_page, pages):
        held = set(numbers)
        for number in _EASTERN.findall(text.translate(_ONE_SET)):
            ways[number in held, number[::-1] in held] += 1
    turned = ways[False, True] > ways[True, False]

    def straight(text: str, numbers: list[str]) -> str:
        held, cells = set(numbers), {}
        for row in (numbers, numbers[::-1]):
            for i in range(len(row)):
                for j in range(i + 2, min(i + CELLS, len(row)) + 1):
                    cells.setdefault("".join(row[i:j]), " ".join(row[i:j]))

        def right(match: re.Match) -> str:
            as_read, other = match[0], match[0][::-1]
            if (own := as_read.translate(_ONE_SET) in held) != (other.translate(_ONE_SET) in held):
                return as_read if own else other
            likely = (other, as_read) if turned else (as_read, other)
            return likely[0] if own else next((cells[n] for way in likely if (n := way.translate(_ONE_SET)) in cells), likely[0])

        return _EASTERN.sub(right, text)

    return [straight(text, numbers) for text, numbers in zip(by_page, pages)]


def _pdf(data: bytes, read: ReadScans | None = None) -> Extracted:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("the PDF is password-protected")
        by_page = [page.extract_text() or "" for page in reader.pages[:MAX_PAGES]]
    except PdfReadError as e:
        raise ValueError(f"the PDF could not be read ({e})") from None
    if any(len(number) > 1 for text in by_page for number in _EASTERN.findall(text)):
        from truth_guardian.media import scans

        try:
            by_page = straight_numbers(by_page, scans.letters(data, len(by_page)))
        except (ImportError, RuntimeError):  # no PDFium here, or it cannot open the file: the pages stay as pypdf read them
            pass
    found = _scans(data, by_page, read)
    by_page = without_printed_numbers(by_page)
    text = "\n\n".join(by_page)
    if not text.strip():
        raise ValueError(found.why if found and found.why else "no words could be read on the PDF's pages")
    return Extracted("pdf", text, len(reader.pages), by_page, found)


def _docx(data: bytes) -> Extracted:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size > MAX_WORD_XML_BYTES:
                raise ValueError(f"the Word document unpacks to more than {MAX_WORD_XML_BYTES // 1_000_000} MB of text and markup")
            root = ElementTree.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
        raise ValueError("the file is not a valid Word document (.docx)") from None
    paragraphs = []
    for p in root.iter(f"{_WORD}p"):
        pieces = []
        for node in p.iter():
            if node.tag == f"{_WORD}t" and node.text:
                pieces.append(node.text)
            elif node.tag in (f"{_WORD}tab",):
                pieces.append("\t")
            elif node.tag in (f"{_WORD}br", f"{_WORD}cr"):
                pieces.append("\n")
        paragraphs.append("".join(pieces))
    return Extracted("docx", "\n".join(paragraphs), None)


def clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract(name: str, data: bytes, read_scans: ReadScans | None = None) -> Extracted:
    """Raises ValueError with a message meant for the user when the file cannot be used. read_scans stands in for
    media/scans.py's read, for a caller that shares the text reader or tells its progress."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"the file is {len(data) / 1e6:.1f} MB; the limit is {MAX_BYTES / 1e6:.0f} MB")
    suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if suffix == ".pdf":
        found = _pdf(data, read_scans)
    elif suffix == ".docx":
        found = _docx(data)
    elif suffix in HTML_TYPES:
        parser = _HtmlText()
        parser.feed(_decode(data))
        found = Extracted("html", "".join(parser.parts), None)
    elif suffix in TEXT_TYPES:
        found = Extracted("text", _decode(data), None)
    else:
        raise ValueError(f"{suffix or 'this'} files are not supported; use {', '.join(SUPPORTED)}")
    by_page = [clean(page) for page in found.by_page] if found.by_page else None
    text = "\n\n".join(page for page in by_page if page) if by_page else clean(found.text)  # as pages.marks_of counts them
    if not text:
        raise ValueError("no text was found in the file")
    return found._replace(text=text, by_page=by_page)


def listed(pages: list[int]) -> str:
    """1, 2, 3, 7 as 1-3, 7."""
    runs: list[list[int]] = []
    for page in pages:
        if runs and page == runs[-1][-1] + 1:
            runs[-1] = [runs[-1][0], page]
        else:
            runs.append([page])
    return ", ".join("-".join(map(str, run)) for run in runs)


def split(text: str, limit: int) -> list[str]:
    return [part for _, part in split_at(text, limit)]


def split_at(text: str, limit: int) -> list[tuple[int, str]]:
    """Parts of at most `limit` characters with the place each begins in the text, cut at a paragraph break, else a
    sentence end, else a space."""
    parts, at = [], 0

    def keep(piece: str) -> None:
        if piece.strip():
            parts.append((at + len(piece) - len(piece.lstrip()), piece.strip()))

    while len(text) > limit:
        window = text[:limit]
        cut = max(window.rfind("\n\n"), -1)
        if cut < limit // 2:
            cut = max(window.rfind(". "), window.rfind("? "), window.rfind("! "))
            cut = cut + 1 if cut >= limit // 2 else window.rfind(" ")
        if cut <= 0:
            cut = limit
        keep(text[:cut])
        left = text[cut:].strip()
        at += len(text) - len(text[cut:].lstrip())
        text = left
    keep(text)
    return parts
