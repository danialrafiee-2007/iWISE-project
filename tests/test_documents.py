import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from truth_guardian.media import ocr, scans
from truth_guardian.media.contract import Reading, Segment
from truth_guardian.web import documents
from truth_guardian.web.app import create_app
from truth_guardian.web.documents import extract, split
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore


def pdf_with(text: str) -> bytes:
    """A one-page PDF with one line of text, written by hand (objects plus a cross-reference table)."""
    stream = f"BT /F1 12 Tf 72 712 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    return pdf_from(objects)


def pdf_from(objects: list[bytes]) -> bytes:
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def persian_pdf(*runs: tuple[int, int, str]) -> bytes:
    """A one-page PDF in Persian: each run is its place (x, y) and its letters as they stand on the page, from left to
    right, the order in which a PDF keeps them. Its font says only which letter each code is."""
    codes = {c: i for i, c in enumerate(sorted({c for _, _, run in runs for c in run}), 1)}
    stream = "BT /F1 12 Tf " + " ".join(f"1 0 0 1 {x} {y} Tm <{''.join(f'{codes[c]:02X}' for c in run)}> Tj" for x, y, run in runs) + " ET"
    cmap = "/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Own def /CMapType 2 def\n"
    cmap += "1 begincodespacerange <00> <FF> endcodespacerange\n"
    cmap += f"{len(codes)} beginbfchar\n" + "\n".join(f"<{i:02X}> <{ord(c):04X}>" for c, i in codes.items()) + "\nendbfchar\n"
    cmap += "endcmap CMapName currentdict /CMap defineresource pop end end"
    widths = " ".join(["600"] * 256)
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        f"<< /Type /Font /Subtype /TrueType /BaseFont /Courier /FirstChar 0 /LastChar 255 /Widths [{widths}] /ToUnicode 6 0 R >>",
        f"<< /Length {len(cmap)} >>\nstream\n{cmap}\nendstream",
    ]
    return pdf_from([body.encode() for body in objects])


def pdf_of(*pages: str) -> bytes:
    """A PDF with one line of text on each page ("" for an empty page)."""
    from pypdf import PdfReader, PdfWriter

    writer, out = PdfWriter(), io.BytesIO()
    for text in pages:
        writer.append(PdfReader(io.BytesIO(pdf_with(text))))
    writer.write(out)
    return out.getvalue()


def docx_with(paragraphs: list[str]) -> bytes:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>')
    return out.getvalue()


def test_text_html_word_and_pdf_are_read():
    assert extract("notes.txt", "Anne Frank died in 1945.\r\n\r\n\r\nShe was 15.".encode()).text == "Anne Frank died in 1945.\n\nShe was 15."
    html = extract("page.html", b"<html><script>var x=1</script><p>Anne Frank died in 1945.</p><p>She was 15.</p></html>")
    assert html.text == "Anne Frank died in 1945.\n\nShe was 15."
    word = extract("report.docx", docx_with(["Anne Frank died in 1945.", "She was 15."]))
    assert word.kind == "docx" and word.text == "Anne Frank died in 1945.\nShe was 15."
    pdf = extract("paper.pdf", pdf_with("Anne Frank died in 1945."))
    assert pdf.kind == "pdf" and pdf.pages == 1 and "Anne Frank died in 1945." in pdf.text


def test_unusable_files_are_explained():
    with pytest.raises(ValueError, match="not supported"):
        extract("photo.png", b"\x89PNG")
    with pytest.raises(ValueError, match="not a valid Word document"):
        extract("fake.docx", b"not a zip")
    with pytest.raises(ValueError, match="no text"):
        extract("empty.txt", b"   \n ")


def test_a_word_file_that_unpacks_too_far_is_refused(monkeypatch):
    monkeypatch.setattr(documents, "MAX_WORD_XML_BYTES", 100)
    with pytest.raises(ValueError, match="unpacks"):
        extract("big.docx", docx_with(["x" * 1000]))


def pages_read(*pages: str) -> list[str]:
    return documents.without_printed_numbers(list(pages))


def test_the_number_printed_on_each_page_is_not_part_of_the_text():
    at_the_foot = [f"Words of the page {name}.\n{n}" for n, name in enumerate(("one", "two", "three", "four"), 1)]
    assert pages_read("The cover", *[text.replace(f"\n{n}", f"\n{n + 1}") for n, text in enumerate(at_the_foot, 1)]) == [
        "The cover", "Words of the page one.", "Words of the page two.", "Words of the page three.", "Words of the page four."]
    assert pages_read("- 11 -\nFirst.", "- 12 -\nSecond.", "- 13 -\nThird.") == ["First.", "Second.", "Third."]
    assert pages_read("First.\n\u06f1\u06f9", "Second.\n\u06f2\u06f0", "Third.\n\u06f2\u06f1") == ["First.", "Second.", "Third."]


def test_a_number_that_does_not_count_the_pages_stays():
    table = ["Sold in the north\n412", "Sold in the south\n97", "Sold in the west\n230", "Sold in the east\n58"]
    assert pages_read(*table) == table
    two = ["The first lane\n1", "The second lane\n2"]  # too few pages to tell
    assert pages_read(*two) == two
    odd = ["Text.\n1", "Text.\n2", "Text.\n3", "Text without one", "Other text", "More text", "The end"]  # most pages have none
    assert pages_read(*odd) == odd


def test_long_text_is_split_at_paragraphs_then_sentences():
    text = "First paragraph sentence one. Sentence two.\n\nSecond paragraph is here."
    assert split(text, 60) == ["First paragraph sentence one. Sentence two.", "Second paragraph is here."]
    assert all(len(p) <= 30 for p in split("Alpha beta gamma. Delta epsilon zeta. Eta theta iota kappa.", 30))
    assert split("short", 100) == ["short"]


def test_documents_endpoint_returns_parts_that_fit_a_source():
    with TestClient(create_app(store=ExampleStore(ROOT), load=False)) as client:
        body = {"name": "paper.pdf", "data": base64.b64encode(pdf_with("Anne Frank died in 1945.")).decode()}
        found = client.post("/api/documents", json=body).json()
        assert found["kind"] == "pdf" and found["pages"] == 1 and found["parts"][0].startswith("Anne Frank")
        bad = client.post("/api/documents", json={"name": "x.png", "data": base64.b64encode(b"x").decode()})
        assert bad.status_code == 422 and "not supported" in bad.json()["detail"]
        assert client.post("/api/documents", json={"name": "x.txt", "data": "%%%"}).status_code == 422
        assert ".pdf" in client.get("/api/documents").json()["types"]


PAGE = ["The bridge over the river Karun was opened to", "the traffic in 1998. It is 412 metres long and", "it has four lanes.", "", "The steel came from the works in Ahvaz."]


def scan_of(*pages: list[str] | None, stamp: str = "") -> bytes:
    """A PDF whose pages are pictures of these lines (None: an empty sheet), each with `stamp` as the only real text."""
    from PIL import Image, ImageDraw, ImageFont
    from pypdf import PdfReader, PdfWriter

    font, drawn = ImageFont.load_default(44), []
    for lines in pages:
        page = Image.new("L", (1240, 1754), 250)
        for i, line in enumerate(lines or []):
            ImageDraw.Draw(page).text((120, 160 + 64 * i), line, font=font, fill=20)
        drawn.append(page)
    out = io.BytesIO()
    drawn[0].save(out, "PDF", resolution=150, save_all=True, append_images=drawn[1:])
    if not stamp:
        return out.getvalue()
    writer, words = PdfWriter(clone_from=PdfReader(out)), PdfReader(io.BytesIO(pdf_with(stamp))).pages[0]
    for page in writer.pages:
        page.merge_page(words)
    stamped = io.BytesIO()
    writer.write(stamped)
    return stamped.getvalue()


def reads(text: str, quality: float = 0.95):
    """A text reader that reads every page as `text`, and the pages it was given."""
    asked = []

    def read(data, pages):
        asked.append(pages)
        return {i: Reading(kind="image", reader="Tesseract", quality=quality, segments=[Segment(text=text, role="ocr")] if text else []) for i in pages}

    return read, asked


def joined(*files: bytes) -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer, out = PdfWriter(), io.BytesIO()
    for data in files:
        writer.append(PdfReader(io.BytesIO(data)))
    writer.write(out)
    return out.getvalue()


def test_the_pages_of_a_pdf_that_are_pictures_are_read_and_named():
    """D-391: a scan was refused ("text recognition is not available offline"), and a PDF with some scanned pages lost
    them with no word. A page with a text layer keeps it, a scanning app's stamp does not stand for the page, and an
    empty sheet is no page that could not be read."""
    words = "Anne Frank died in 1945. " * 6
    read, asked = reads("The bridge is 412 metres long.")
    found = extract("mixed.pdf", joined(pdf_with(words), scan_of(PAGE, None), scan_of(PAGE, stamp="Scanned by CamScanner")), read)
    assert asked == [[1, 3]] and found.pages == 4 and found.by_page[0].startswith("Anne Frank") and found.by_page[2] == ""
    assert found.by_page[1] == found.by_page[3] == "The bridge is 412 metres long." and "CamScanner" not in found.text
    assert found.scans == documents.Scans([2, 4], [], [], "Tesseract")
    assert extract("paper.pdf", pdf_with("Anne Frank died in 1945."), read).scans is None and len(asked) == 1  # a short page of real text

    # A slide: its words are text on a picture, and the reader finds no more than they are.
    read_slide, asked = reads("Our plan for spring, in three parts")
    slide = extract("deck.pdf", scan_of(PAGE, stamp="Our plan for spring in three parts"), read_slide)
    assert asked == [[0]] and slide.text == "Our plan for spring in three parts" and slide.scans is None

    blurred, _ = reads("The br1dge is 4l2 metres long.", quality=0.5)
    assert extract("scan.pdf", scan_of(PAGE), blurred).scans.unsure == [1]
    with pytest.raises(ValueError, match="no words could be read"):
        extract("photo.pdf", scan_of(PAGE), reads("")[0])


def test_a_long_scan_is_read_to_a_limit_and_the_rest_is_named(monkeypatch):
    monkeypatch.setattr(documents, "MAX_SCANS", 2)
    read, asked = reads("The bridge is 412 metres long.")
    assert extract("long.pdf", scan_of(PAGE, PAGE, PAGE, PAGE), read).scans[:3] == ([1, 2], [], [3, 4]) and asked == [[0, 1]]
    assert documents.listed([1, 2, 3, 7, 9, 10]) == "1-3, 7, 9-10"


def test_a_text_reader_that_cannot_run_is_told_and_a_text_layer_still_counts():
    def busy(data, pages):
        raise ValueError("another media file is being read; try again in a moment")

    with pytest.raises(ValueError, match="another media file"):
        extract("scan.pdf", scan_of(PAGE), busy)
    found = extract("mixed.pdf", joined(pdf_with("Anne Frank died in 1945. " * 6), scan_of(PAGE)), busy)
    assert found.text.startswith("Anne Frank") and found.scans.unread == [2] and "another media file" in found.scans.why


def test_the_wrapped_lines_of_a_paragraph_are_joined():
    """The checks take a line break for the end of a sentence, so half a sentence must not stand on a line of its own."""
    box = lambda i, width, gap=0: (100, 100 + 40 * i + gap, width, 28)
    lines = [("The bridge over the river Karun was opened to", .9, box(0, 900)), ("traffic in 1998 and has four lanes.", .9, box(1, 600)),
             ("The steel came from the works in Ahvaz, a city", .9, box(2, 900)), ("of the south.", .9, box(3, 250)), ("Name: Sara", .9, box(4, 200)), ("Date: 12 May", .9, box(5, 240))]
    assert ocr.begins(lines, "eng", False) == [True, False, True, False, True, True]
    assert ocr.begins([("a full line of words here", .9, box(0, 900)), ("after a gap", .9, box(1, 900, 60))] + lines[:1], "eng", False)[1]
    line = lambda text, begins: Segment(text=text, role="ocr", begins=begins)
    reading = Reading(kind="image", reader="t", segments=[line("The infor-", True), line("mation is Anglo-", False), line("French.", False), line("New.", True)])
    assert scans.flow(reading) == "The information is Anglo- French.\nNew."
    assert scans.flow(Reading(kind="image", reader="t", segments=[line("博物馆于1950", True), line("年开放", False)])) == "博物馆于1950年开放"
    persian = [line("اين پل در اهواز است و يك", True)]
    assert scans.flow(Reading(kind="image", reader="t", language="fa", segments=persian)) == "این پل در اهواز است و یک"
    assert "ي" in scans.flow(Reading(kind="image", reader="t", language="ar", segments=persian))


have_reader = pytest.mark.skipif(not ocr.files_present(), reason="the text reader is not installed here")


@have_reader
def test_a_real_scan_is_read_page_by_page_and_its_progress_is_told():
    body = {"name": "bridge.pdf", "data": base64.b64encode(scan_of(PAGE, PAGE)).decode()}
    with TestClient(create_app(store=ExampleStore(ROOT), load=False)) as client:
        events = [json.loads(line) for line in client.post("/api/documents/read", json=body).text.splitlines()]
        assert [(e["done"], e["total"]) for e in events if e.get("stage") == "scan"] == [(1, 2), (2, 2)]
        found = events[-1]
        assert found["type"] == "result" and found["scans"]["read"] == [1, 2] and found["scans"]["unread"] == []
        assert found["parts"] == ["\n\n".join(["The bridge over the river Karun was opened to the traffic in 1998. It is 412 metres long and it has four lanes.\nThe steel came from the works in Ahvaz."] * 2)]
        assert client.post("/api/documents", json=body).json()["parts"] == found["parts"]
        bad = [json.loads(line) for line in client.post("/api/documents/read", json={"name": "x.png", "data": base64.b64encode(b"x").decode()}).text.splitlines()]
        assert bad[-1]["type"] == "error" and "not supported" in bad[-1]["message"]


def test_a_scan_waits_for_another_file_being_read_and_stops_when_the_page_goes_away(monkeypatch):
    """One text reader for the computer: a second file is told to wait, in words, and the reader is free again after a
    page that went away."""
    import threading

    from truth_guardian.web.engine import Cancelled

    started, go = threading.Event(), threading.Event()

    def slow(data, pages, progress=None):
        started.set()
        go.wait(10)
        return reads("The bridge is 412 metres long.")[0](data, pages)

    body = {"name": "bridge.pdf", "data": base64.b64encode(scan_of(PAGE)).decode()}
    with TestClient(create_app(store=ExampleStore(ROOT), load=False)) as client:
        monkeypatch.setattr(scans, "read", slow)
        kept = []
        first = threading.Thread(target=lambda: kept.append(client.post("/api/documents", json=body)))
        first.start()
        assert started.wait(10)
        second = client.post("/api/documents", json=body)
        assert second.status_code == 422 and "another media file" in second.json()["detail"]
        go.set()
        first.join()
        assert kept[0].json()["scans"]["read"] == [1]

        def gone(data, pages, progress=None):
            raise Cancelled

        monkeypatch.setattr(scans, "read", gone)
        client.post("/api/documents/read", json=body)
        monkeypatch.setattr(scans, "read", lambda data, pages, progress=None: reads("The bridge is 412 metres long.")[0](data, pages))
        assert client.post("/api/documents", json=body).status_code == 200


def on_the_page(line: str) -> str:
    """A Persian line as it stands on the page, from left to right: its words and their letters turned, its numbers not."""
    return " ".join(word if word[0] in "۰۱۲۳۴۵۶۷۸۹" else word[::-1] for word in reversed(line.split()))


def test_the_numbers_of_a_persian_pdf_are_read_the_right_way_round():
    """pypdf turned the digits with the letters: a source's 1405 came out as 5041, and a right answer was flagged."""
    line = "از ۰٫۴۰۶ در سال ۱۴۰۵ به ۲۰-۳۰ رسید"
    found = extract("report.pdf", persian_pdf((72, 700, on_the_page(line))))
    assert found.text.strip() == line and found.by_page == [found.text]
    # the numbers of neighbouring cells of a table came out as one
    cells = extract("table.pdf", persian_pdf((72, 700, on_the_page("نتیجه")), (72, 680, "۰٫۷۱۷"), (200, 680, "۰٫۳۲۵"))).text
    assert set(cells.split()) == {"نتیجه", "۰٫۷۱۷", "۰٫۳۲۵"}


def test_each_number_is_turned_only_when_the_page_says_so():
    turn = documents.straight_numbers
    # in one file some numbers come out right and others turned; a date, a year in Arabic digits and a palindrome too
    assert turn(["سال ۱۴۰۵ و ۳۱ روز، ۴۲/۹۰/۵۰۴۱"], ["۱۴۰۵ ۱۳ ۱۴۰۵/۰۹/۲۴"]) == ["سال ۱۴۰۵ و ۱۳ روز، ۱۴۰۵/۰۹/۲۴"]
    assert turn(["عام ٧٢٠٢ و ١١"], ["٢٠٢٧ ١١"]) == ["عام ٢٠٢٧ و ١١"]
    # a number the second reading does not hold, or holds both ways, goes as most of the file's numbers went
    assert turn(["۵۰۴۱ ۶۲۰۲ ۸۷", "۲۱ ۱۲"], ["۱۴۰۵ ۲۰۲۶", "۱۲ ۲۱"]) == ["۱۴۰۵ ۲۰۲۶ ۷۸", "۱۲ ۲۱"]
    assert turn(["۱۴۰۵ ۲۰۲۶ ۷۸"], ["۱۴۰۵ ۲۰۲۶"]) == ["۱۴۰۵ ۲۰۲۶ ۷۸"]
    # an English number is never touched, nor the percent sign that stands between two cells
    assert turn(["1945 and ۵۰۴۱ ٪۷٫۶۱٪۲۱"], ["1945 ۱۴۰۵ ۱۶٫۷ ۱۲"]) == ["1945 and ۱۴۰۵ ٪۱۶٫۷٪۱۲"]


def test_a_persian_pdf_is_read_as_before_without_the_second_reader(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "pypdfium2", None)  # the import fails
    assert "سال" in extract("report.pdf", persian_pdf((72, 700, on_the_page("در سال ۱۴۰۵ بود")))).text
