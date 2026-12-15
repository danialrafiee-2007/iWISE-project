"""The words on the pages of a PDF that are pictures: a scan, a fax, a photographed page (D-391).

Such a page holds no text, or only what a scanning app stamps on it, so it is drawn with PDFium, whatever way the
picture is kept in the file, and read by the offline text reader (ocr.py). The first page tells the language, which
spares the others most of the reader's search for it; a page that is not in that language is read again on its own.
The wrapped lines of a paragraph are joined, as the checks take a line break for the end of a sentence.
"""

import re
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from truth_guardian.media import ocr
from truth_guardian.media.contract import Reading, bcp47

MIN_DPI, MAX_DPI = 150, 300  # a page is drawn at its picture's own sharpness between these: enlarged, it reads worse
AT_ONCE = 4  # pages read together
COVERED = 0.5  # share of a page its pictures take up for it to be a picture of a page
SURE = 0.85  # mean confidence under which a page's words are said to be unsure
MIN_WORDS = 3  # fewer words than this are marks on the paper
PERSIAN = str.maketrans("يك", "یک")  # the reader gives some of a Persian page's letters in their Arabic form


def pictures(data: bytes, pages: dict[int, str]) -> list[int]:
    """Of `pages` (number from 0: the little text it holds), those that are a picture of a page."""
    import pypdfium2 as pdfium
    from pypdfium2.raw import FPDF_PAGEOBJ_IMAGE

    found = []
    with pdfium.PdfDocument(data) as document:
        for number, text in pages.items():
            page = document[number]
            width, height = page.get_size()
            boxes = [item.get_bounds() for item in page.get_objects([FPDF_PAGEOBJ_IMAGE])]
            share = sum(max(0, r - l) * max(0, t - b) for l, b, r, t in boxes) / max(1.0, width * height)
            # Words drawn as lines, without a letter or a picture, are read too; an empty sheet is not.
            if (share >= COVERED or not text.strip()) and drawn(page):
                found.append(number)
            page.close()
    return found


def letters(data: bytes, pages: int) -> list[str]:
    """The text the first pages hold, as PDFium reads it."""
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(data) as document:
        return [document[number].get_textpage().get_text_bounded() for number in range(pages)]


def drawn(page) -> bool:
    low, high = page.render(scale=0.5, grayscale=True).to_pil().getextrema()
    return high - low > 40


def picture(page):
    """The page as an image, as sharp as the picture it holds."""
    from pypdfium2.raw import FPDF_PAGEOBJ_IMAGE

    sharp = []
    for item in page.get_objects([FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = item.get_bounds()
        if max(item.get_px_size()) > 100:  # not a logo or a line
            sharp.append(72 * max(item.get_px_size()) / max(1.0, right - left, top - bottom))
    dpi = min(MAX_DPI, max(MIN_DPI, max(sharp, default=MAX_DPI)))
    return page.render(scale=dpi / 72, grayscale=True).to_pil()


def flow(reading: Reading) -> str:
    """The reading's lines as running text, one paragraph to a line."""
    out = ""
    for segment in reading.segments:
        line = " ".join(segment.text.split())
        if not line:
            continue
        if segment.begins or not out:
            out += ("\n" if out else "") + line
        elif len(out) > 1 and out[-1] == "-" and out[-2].isalpha() and line[0].islower():
            out = out[:-1] + line  # a word broken at the end of its line
        else:
            out += line if re.search(f"[{ocr.CJK}]", out[-1] + line[0]) else f" {line}"
    return out.translate(PERSIAN) if reading.language == "fa" else out


def read(data: bytes, pages: list[int], progress: Callable[[int, int], None] | None = None) -> dict[int, Reading]:
    """The pages (numbers from 0) as the text reader reads them, several at once. progress is told (pages read, pages)."""
    import pypdfium2 as pdfium

    out: dict[int, Reading] = {}
    hint: list[str] = []

    def one(image) -> Reading:
        if hint:
            reading = ocr.read_image(image, hint)
            words = ocr.latin_language(reading.text)[0]
            if not reading.needs_review and reading.language in hint and (words is None or bcp47(words) in hint):
                return reading
        return ocr.read_image(image)

    with ocr.lock, pdfium.PdfDocument(data) as document, ThreadPoolExecutor(AT_ONCE) as pool:
        waiting = list(pages)
        while waiting:
            # PDFium draws one page at a time; the first page is read alone, as it tells the language.
            now = waiting[: AT_ONCE if out else 1]
            waiting = waiting[len(now) :]
            for number, reading in zip(now, pool.map(one, [picture(document[number]) for number in now])):
                out[number] = reading
                if not hint and reading.language and not reading.needs_review:
                    hint = [reading.language]
            if progress:
                progress(len(out), len(pages))
        # A page whose script was mistaken (a Chinese page taken for Urdu) is read once more in the language of the others.
        sure = Counter(reading.language for reading in out.values() if reading.language and not reading.needs_review)
        if sure:
            common = sure.most_common(1)[0][0]
            for number, reading in out.items():
                if reading.needs_review and reading.language != common:
                    again = ocr.read_image(picture(document[number]), [common])
                    if (again.quality or 0) > (reading.quality or 0):
                        out[number] = again
    return out
