"""D-446: on the live site the page is drawn at 80 %, as the app window draws it on this computer (D-422).

The page cannot set the browser's own zoom, and CSS zoom on the page would shrink every 100vh and misplace the tour's
frames, which read positions on the screen. So the live site's page goes into a frame (hosted.html) as large as the window
divided by 0.8 and drawn at 0.8: inside it every measure (100vh, innerWidth, the tour's frames) is the page's own, as under
a smaller screen scale. js/frame.js, the first thing the page loads, sends the page there; it leaves alone the app window
on this computer (a localhost name, already at 80 % by D-422), a narrow window, and the page inside the frame itself. The
decision is made in the page, not by the server, so it holds on any host and behind any proxy, inside another site's
frame too.
"""

import re
from pathlib import Path

from fastapi.testclient import TestClient

HTML = Path(__file__).resolve().parents[1] / "src" / "truth_guardian" / "web" / "static_html"


def test_the_page_loads_frame_js_first_and_at_once():
    page = (HTML / "index.html").read_text(encoding="utf-8")
    head = page[: page.index("</head>")]
    tag = re.search(r'<script src="/js/frame\.js\?v=\d+"></script>', head)
    assert tag, "js/frame.js is loaded in the head, without defer or async"
    assert tag.start() < head.index('rel="stylesheet"'), "before the styles, so the page goes to its frame at once"


def test_frame_js_leaves_this_computer_narrow_windows_and_its_own_frame_alone():
    js = (HTML / "js" / "frame.js").read_text(encoding="utf-8")
    assert "function wants(" in js and "window.TGFrame" in js
    for local in ("localhost", r"127\.0\.0\.1", "::1"):
        assert local in js
    assert "TG_FRAME" in js and "window.parent" in js and "catch" in js  # another site's frame cannot be read: not ours
    assert "1024" in js
    assert 'location.replace("/hosted.html#"' in js
    assert "visibility" in js  # the page is hidden while it goes, so it does not flash


def test_hosted_html_draws_the_page_at_80_percent_of_a_window_large_enough():
    page = (HTML / "hosted.html").read_text(encoding="utf-8")
    assert 'id="tg-frame"' in page and "fullscreen" in page and "clipboard-write" in page
    assert re.search(r'<script src="/js/hosted\.js\?v=\d+"></script>', page)
    assert "transform-origin: 0 0" in page and "scale(var(--tg-scale" in page and "/ var(--tg-scale" in page
    js = (HTML / "js" / "hosted.js").read_text(encoding="utf-8")
    assert js.index("window.TG_FRAME = true") < js.index("frame.src ="), "marked as ours before the page inside loads"
    assert '"0.8"' in js and "1024" in js
    assert "history.replaceState" in js and "document.title" in js  # the address bar and the title follow the page inside
    # only a page of this site is opened in the frame, never another address: "//x", "/\\x" and "http:..." all are read
    # as a URL first and refused when its origin is not this site's
    assert "new URL(" in js and ".origin !== location.origin" in js


def test_the_server_gives_hosted_html_and_frame_js_as_files_of_the_site(monkeypatch):
    from test_web_api import FakeEngine

    from truth_guardian.web import app as web_app
    from truth_guardian.web.examples import ExampleStore

    monkeypatch.setattr(web_app, "STATIC", HTML)
    with TestClient(web_app.create_app(FakeEngine(), ExampleStore(HTML.parents[3]), load=False)) as c:
        assert c.get("/hosted.html").status_code == 200
        assert c.get("/js/frame.js").status_code == 200 and c.get("/js/hosted.js").status_code == 200


def test_a_reload_on_the_live_site_opens_the_home_page_not_the_page_it_was_on():
    """D-469: on the live site a reload goes through frame.js to hosted.html, which loads as a new page, so the home page
    rule for a reload (D-205) never saw it and the page it was on opened again. frame.js and hosted.js send a reload home."""
    for name in ("frame.js", "hosted.js"):
        js = (HTML / "js" / name).read_text(encoding="utf-8")
        assert 'getEntriesByType("navigation")' in js and '"reload"' in js, name
