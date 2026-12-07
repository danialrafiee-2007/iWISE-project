"""The offline encyclopedia (the offline agent's phase 2): English Wikipedia from Kiwix in two ZIM files, the most read
articles in full and every article's opening part, searched together. Measured on Kaggle with 500 standard questions
(training/zim-speed, branch train/zim-speed): the answer was in the first five articles for 40.8% of them, against
28.4% for the opening parts alone; a search takes a few hundredths of a second.

Kiwix's software (libzim, kiwix-serve) is GPL-3.0, so it is not part of Truth Guardian's code: kiwix-serve, Kiwix's own
server, runs as a separate program on this computer, listening on 127.0.0.1 only, and this module asks it over HTTP as
it would ask a website (the owner's choice, 2026-12-06). The program and the files come with setup into runtime\\ and
are used offline; the server ends with the app (--attachToProcess). Wikipedia's text is CC BY-SA 4.0 (CREDITS).

Only the standard library, so the same file is measured on Kaggle as it runs here.
"""

import html
import os
import re
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import NamedTuple

_HERE = Path(__file__).resolve()
ROOT = _HERE.parents[3] if len(_HERE.parents) > 3 else _HERE.parent  # the project, or the folder of a copy run alone
FILES = ("wikipedia_en_top_nopic_2026-09.zim", "wikipedia_en_all_mini_2026-09.zim")
FOLDER = ROOT / "runtime" / "encyclopedia"
SERVER = ROOT / "runtime" / "kiwix" / ("kiwix-serve.exe" if os.name == "nt" else "kiwix-serve")
LEAD_CHARS = 1_500  # of each article, as the agent's other tools give a passage
START_WAIT = 60.0  # seconds kiwix-serve may take to open the files and answer
TIMEOUT = 15.0


class Page(NamedTuple):
    title: str
    url: str  # its address on the local server, /content/<book>/<path>
    book: str
    text: str


QUESTION_WORDS = set("""a an the of in on at to for from by with and or is are was were be been being do does did what which
who whom whose when where why how many much there it its this that these those as into than then""".split())


def search_words(query: str) -> str:
    """What to search for: the query without question words ("When was the Eiffel Tower completed?" searches "eiffel
    tower completed"), as the files were measured on Kaggle; the query itself when nothing is left."""
    kept = [w.strip(".,;:!?\"'()") for w in query.lower().split()]
    kept = [w for w in kept if w and w not in QUESTION_WORDS]
    return " ".join(kept) or query


def _plain(page: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", page))).strip()


def text_of(page: str) -> str:
    """An article's prose: its paragraphs, without the infobox and other tables, the notes on top ("This article is
    about..."), captions, [1] marks, scripts and styles; the page's words when it has no paragraph. Read on this
    computer, the first 1,500 characters of the Eiffel Tower's page were its infobox and notes, and the sentence naming
    who designed the tower came after them, so an answer from it could not be supported."""
    page = re.sub(r"(?is)<(script|style|nav|header|footer|figure|figcaption)[^>]*>.*?</\1>", " ", page)
    page = re.sub(r"(?is)<sup[^>]*class=\"[^\"]*reference[^\"]*\"[^>]*>.*?</sup>", " ", page)  # [1] marks
    before = None
    while before != page:  # tables, the innermost first: infoboxes hold tables in tables
        before = page
        page = re.sub(r"(?is)<table(?:(?!<table).)*?</table>", " ", page)
    paragraphs = [_plain(p) for p in re.findall(r"(?is)<p[\s>].*?</p>", page)]
    paragraphs = [p for p in paragraphs if p]
    return " ".join(paragraphs) if paragraphs else _plain(page)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(node: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in node if _local(c.tag) == name]


def _text(node: ET.Element, name: str) -> str:
    found = _children(node, name)
    return (found[0].text or "").strip() if found else ""


def books_of(catalog: str) -> list[dict]:
    """The books kiwix-serve serves, from its OPDS catalogue: {id, name, title, content} (content: /content/<book>)."""
    books = []
    for entry in ET.fromstring(catalog).iter():
        if _local(entry.tag) != "entry":
            continue
        content = next((l.get("href") for l in _children(entry, "link") if (l.get("type") or "").startswith("text/html")), None)
        books.append({"id": _text(entry, "id").removeprefix("urn:uuid:"), "name": _text(entry, "name"), "title": _text(entry, "title"), "content": content})
    return books


def results_of(page: str) -> list[tuple[str, str]]:
    """(title, link) of each result of /search?format=xml, an RSS feed of items."""
    found = []
    for item in ET.fromstring(page).iter():
        if _local(item.tag) == "item":
            title, link = _text(item, "title"), _text(item, "link")
            if link:
                found.append((title, link))
    return found


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Encyclopedia:
    """kiwix-serve started once, on first use, for the files present; searched in turn across them."""

    def __init__(self, folder: Path = FOLDER, server: Path = SERVER, files: tuple[str, ...] = FILES, fetch=None):
        self.folder, self.server, self.files = Path(folder), Path(server), files
        self.fetch = fetch or self._get
        self.base: str | None = None
        self.books: list[dict] = []
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def paths(self) -> list[Path]:
        return [self.folder / name for name in self.files if (self.folder / name).exists()]

    def installed(self) -> bool:
        """Both files and the server here (setup puts them in runtime\\); the agent offers the tool only then."""
        return self.server.exists() and len(self.paths()) == len(self.files)

    @staticmethod
    def _get(url: str) -> str:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "truth-guardian"}), timeout=TIMEOUT) as reply:
            return reply.read().decode("utf-8", "replace")

    def start(self) -> None:
        with self._lock:
            if self.base and (self._process is None or self._process.poll() is None):
                return
            if not self.installed():
                raise FileNotFoundError("the offline encyclopedia is not installed: run TruthGuardian.bat setup")
            port = free_port()
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self._process = subprocess.Popen(
                [str(self.server), "--address=127.0.0.1", f"--port={port}", f"--attachToProcess={os.getpid()}", *map(str, self.paths())],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
            )
            base, started = f"http://127.0.0.1:{port}", time.monotonic()
            while True:
                try:
                    self.books = books_of(self.fetch(f"{base}/catalog/v2/entries?count=-1"))
                    break
                except (OSError, ET.ParseError):
                    if self._process.poll() is not None or time.monotonic() - started > START_WAIT:
                        raise RuntimeError("kiwix-serve did not start") from None
                    time.sleep(0.25)
            self.base = base

    def close(self) -> None:
        with self._lock:
            if self._process and self._process.poll() is None:
                self._process.terminate()
            self._process, self.base = None, None

    def _search(self, book: dict, query: str, k: int) -> list[tuple[str, str]]:
        q = urllib.parse.urlencode({"pattern": search_words(query), "books.id": book["id"], "pageLength": k, "format": "xml"})
        return results_of(self.fetch(f"{self.base}/search?{q}"))

    def search(self, query: str, k: int = 3, lead: int = LEAD_CHARS) -> list[Page]:
        """The first k articles, taken in turn from each file's own results (an article in both files once, by its
        title), each read up to `lead` characters."""
        self.start()
        per_book = [(book, self._search(book, query, k)) for book in self.books]
        chosen, seen = [], set()
        for rank in range(k):
            for book, found in per_book:
                if rank < len(found) and found[rank][0].casefold() not in seen:
                    seen.add(found[rank][0].casefold())
                    chosen.append((book, *found[rank]))
        pages = []
        for book, title, link in chosen[:k]:
            url = link if link.startswith("http") else f"{self.base}{link}"
            pages.append(Page(title, urllib.parse.urlsplit(url).path, book.get("name") or book.get("title") or "", text_of(self.fetch(url))[:lead]))
        return pages

    def article(self, title: str, lead: int = LEAD_CHARS) -> Page | None:
        """The article of this exact title ("Eiffel Tower", as Wikipedia spells it), from the file holding the most of
        it: the top file keeps whole articles, the mini file their openings. None when no file has it. Searched with many
        words, the files ranked "Statue of Liberty" first for the Eiffel Tower's height on this computer (D-341)."""
        name = "_".join(title.split())
        if not name:
            return None
        self.start()
        name = name[0].upper() + name[1:]  # Wikipedia's titles begin with a capital
        best = None
        for book in self.books:
            if not book.get("content"):
                continue
            url = f"{self.base}{book['content']}/{urllib.parse.quote(name)}"
            try:
                text = text_of(self.fetch(url))
            except (OSError, ValueError):  # not in this file: kiwix-serve answers 404
                continue
            if text and (best is None or len(text) > len(best[1])):
                best = (book, text, url)
        if best is None:
            return None
        book, text, url = best
        return Page(name.replace("_", " "), urllib.parse.urlsplit(url).path, book.get("name") or book.get("title") or "", text[:lead])


_shared: Encyclopedia | None = None


def shared() -> Encyclopedia:
    """The one encyclopedia of this process."""
    global _shared
    if _shared is None:
        _shared = Encyclopedia()
    return _shared
