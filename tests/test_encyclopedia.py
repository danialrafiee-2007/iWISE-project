"""The offline encyclopedia's client (rag/encyclopedia.py): kiwix-serve's catalogue and search results read, two files
searched in turn, an article in both once, each page's words. kiwix-serve itself is stood in for: no program, no files."""

from pathlib import Path

import pytest

from truth_guardian.rag import encyclopedia as enc

CATALOG = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="https://specs.opds.io/opds-1.2">
  <entry><id>urn:uuid:aaaa</id><title>Wikipedia (most read)</title><name>wikipedia_en_top</name>
    <link rel="http://opds-spec.org/acquisition/open-access" type="application/x-zim" href="/catalog/v2/x"/>
    <link type="text/html" href="/content/wikipedia_en_top_nopic_2026-09"/></entry>
  <entry><id>urn:uuid:bbbb</id><title>Wikipedia (all, mini)</title><name>wikipedia_en_all</name>
    <link type="text/html" href="/content/wikipedia_en_all_mini_2026-09"/></entry>
</feed>"""


def rss(*items: tuple[str, str]) -> str:
    body = "".join(f"<item><title>{t}</title><link>{l}</link><description>…</description></item>" for t, l in items)
    return f'<rss version="2.0" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/"><channel>{body}</channel></rss>'


PAGES = {
    "/content/wikipedia_en_top_nopic_2026-09/Eiffel_Tower": "<html><style>x{}</style><p>The Eiffel Tower was completed in <b>1889</b>.<sup class=\"reference\">[1]</sup></p></html>",
    "/content/wikipedia_en_top_nopic_2026-09/Paris": "<p>Paris is the capital of France.</p>",
    "/content/wikipedia_en_all_mini_2026-09/Eiffel_Tower": "<p>The tower in Paris.</p>",
    "/content/wikipedia_en_all_mini_2026-09/Gustave_Eiffel": "<p>Gustave Eiffel was a civil engineer.</p>",
}


def fake_fetch(asked: list[str]):
    def fetch(url: str) -> str:
        asked.append(url)
        if "/catalog/" in url:
            return CATALOG
        if "/search?" in url:
            if "books.id=aaaa" in url:
                return rss(("Eiffel Tower", "/content/wikipedia_en_top_nopic_2026-09/Eiffel_Tower"), ("Paris", "/content/wikipedia_en_top_nopic_2026-09/Paris"))
            return rss(("Eiffel Tower", "/content/wikipedia_en_all_mini_2026-09/Eiffel_Tower"), ("Gustave Eiffel", "/content/wikipedia_en_all_mini_2026-09/Gustave_Eiffel"))
        path = url.split("127.0.0.1:1", 1)[-1]
        if path not in PAGES:
            raise OSError(f"HTTP Error 404: Not Found ({path})")  # as urllib raises for kiwix-serve's 404
        return PAGES[path]
    return fetch


def ready(asked: list[str]) -> enc.Encyclopedia:
    book = enc.Encyclopedia(fetch=fake_fetch(asked))
    book.base, book.books = "http://127.0.0.1:1", enc.books_of(CATALOG)
    book.start = lambda: None  # no program: the server is already "running"
    return book


def test_the_catalogue_names_each_book_its_id_and_its_content_path():
    books = enc.books_of(CATALOG)
    assert [(b["id"], b["name"], b["content"]) for b in books] == [
        ("aaaa", "wikipedia_en_top", "/content/wikipedia_en_top_nopic_2026-09"),
        ("bbbb", "wikipedia_en_all", "/content/wikipedia_en_all_mini_2026-09"),
    ]


def test_two_files_are_searched_in_turn_an_article_in_both_once():
    asked: list[str] = []
    pages = ready(asked).search("eiffel tower", k=3)
    # Rank by rank (each file's first, then each file's second), as measured on Kaggle (training/zim-speed version 3).
    assert [(p.title, p.book) for p in pages] == [("Eiffel Tower", "wikipedia_en_top"), ("Paris", "wikipedia_en_top"), ("Gustave Eiffel", "wikipedia_en_all")]
    assert pages[0].text == "The Eiffel Tower was completed in 1889 ." and pages[0].url == "/content/wikipedia_en_top_nopic_2026-09/Eiffel_Tower"
    searches = [u for u in asked if "/search?" in u]
    assert len(searches) == 2 and all("format=xml" in u and "pageLength=3" in u and "pattern=eiffel+tower" in u for u in searches)


def test_an_article_is_opened_by_its_title_from_the_file_holding_the_most_of_it():
    asked: list[str] = []
    book = ready(asked)
    page = book.article("eiffel  Tower")
    # Both files have it: the top file's whole article is longer than the mini file's opening.
    assert (page.title, page.book, page.url) == ("Eiffel Tower", "wikipedia_en_top", "/content/wikipedia_en_top_nopic_2026-09/Eiffel_Tower")
    assert page.text == "The Eiffel Tower was completed in 1889 ." and not any("/search?" in u for u in asked)
    assert book.article("Gustave Eiffel").book == "wikipedia_en_all"  # in the mini file only
    assert book.article("Statue of Liberty") is None and book.article("  ") is None


def test_each_page_is_cut_to_the_lead():
    pages = ready([]).search("eiffel", k=1, lead=12)
    assert pages[0].text == "The Eiffel T"


def test_not_installed_without_the_files_or_the_server(tmp_path):
    book = enc.Encyclopedia(folder=tmp_path, server=tmp_path / "kiwix-serve.exe")
    assert not book.installed()
    with pytest.raises(FileNotFoundError):
        book.start()
    (tmp_path / "kiwix-serve.exe").write_bytes(b"")
    for name in enc.FILES:
        (tmp_path / name).write_bytes(b"")
    assert book.installed() and [p.name for p in book.paths()] == list(enc.FILES)


def test_kiwix_serve_listens_on_this_computer_only_and_ends_with_the_app(monkeypatch, tmp_path):
    started = {}

    class Process:
        def poll(self):
            return None

    def popen(args, **kw):
        started["args"] = args
        return Process()

    (tmp_path / "kiwix-serve.exe").write_bytes(b"")
    for name in enc.FILES:
        (tmp_path / name).write_bytes(b"")
    monkeypatch.setattr(enc.subprocess, "Popen", popen)
    book = enc.Encyclopedia(folder=tmp_path, server=tmp_path / "kiwix-serve.exe", fetch=lambda url: CATALOG)
    book.start()
    args = started["args"]
    assert "--address=127.0.0.1" in args and any(a.startswith("--attachToProcess=") for a in args)
    assert [Path(a).name for a in args[-2:]] == list(enc.FILES) and book.base.startswith("http://127.0.0.1:") and len(book.books) == 2


def test_the_module_needs_only_the_standard_library():
    source = Path(enc.__file__).read_text(encoding="utf-8")
    imported = {line.split()[1].split(".")[0] for line in source.splitlines() if line.startswith(("import ", "from "))}
    assert imported <= {"html", "os", "re", "socket", "subprocess", "threading", "time", "urllib", "xml", "pathlib", "typing"}


def test_an_article_is_read_as_its_prose_without_the_infobox_notes_or_marks():
    page = ('<div class="hatnote">This article is about the landmark.</div><table class="infobox"><tr><td>Completed 1889'
            '<table><tr><td>Height 300 m</td></tr></table></td></tr></table><figure><figcaption>Seen from afar</figcaption></figure>'
            '<p>The tower was designed by <b>Gustave Eiffel</b>&apos;s company.<sup class="reference">[1]</sup></p><p></p><p>It opened in 1889.</p>')
    assert enc.text_of(page) == "The tower was designed by Gustave Eiffel 's company. It opened in 1889."
    assert enc.text_of("<div>No paragraph at all</div>") == "No paragraph at all"


def test_the_search_uses_the_key_words_not_the_question_words():
    assert enc.search_words("When was the Eiffel Tower completed, and who designed it?") == "eiffel tower completed designed"
    assert enc.search_words("Who is it?") == "Who is it?"  # nothing left: the query itself
