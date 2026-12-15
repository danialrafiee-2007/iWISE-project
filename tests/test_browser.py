"""D-238: TruthGuardian.bat opens the page full screen in its own window, and the page starts in English."""

from pathlib import Path

from truth_guardian.web import browser
from truth_guardian.web.app import STATIC


def test_the_page_opens_full_screen_as_an_app_window_with_its_own_profile(tmp_path):
    line = browser.command(Path("C:/x/chrome.exe"), "http://127.0.0.1:8765", tmp_path / "profile")
    assert line[0].endswith("chrome.exe") and "--start-fullscreen" in line and "--app=http://127.0.0.1:8765" in line
    assert f"--user-data-dir={tmp_path / 'profile'}" in line and "--no-first-run" in line


def test_without_a_chromium_browser_the_default_browser_opens_it(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(browser, "chromium", lambda: None)
    monkeypatch.setattr(browser.webbrowser, "open", opened.append)
    browser.open_page("http://127.0.0.1:8765", tmp_path)
    assert opened == ["http://127.0.0.1:8765"] and not (tmp_path / "runtime").exists()


def test_a_browser_that_is_not_chromium_is_passed_over_for_edge(tmp_path, monkeypatch):
    firefox = tmp_path / "firefox.exe"
    firefox.write_bytes(b"")
    edge = tmp_path / "x86" / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    edge.parent.mkdir(parents=True)
    edge.write_bytes(b"")
    monkeypatch.setattr(browser.sys, "platform", "win32")
    monkeypatch.setattr(browser, "_default_browser", lambda: firefox)
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "x86"))
    assert browser.chromium() == edge


def test_every_start_is_in_english_unless_a_link_asks_for_another_language():
    ui = (STATIC / "js" / "ui.js").read_text(encoding="utf-8")
    detect = ui[ui.index("function detect()"):ui.index("let lang = detect();")]
    assert "localStorage" not in ui and "navigator.language" not in detect and 'return "en";' in detect


def test_the_page_no_longer_shows_what_was_learned_online():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    chat = (STATIC / "js" / "chat.js").read_text(encoding="utf-8")
    assert "chat-learned" not in html and "learn-dialog" not in html and "/api/learned\"" not in chat


# D-422: the app window opens the page at 80 % of the screen's own scale, the size the owner chose, on any computer.
def test_the_app_window_is_drawn_at_the_size_it_is_given(tmp_path):
    line = browser.command(Path("C:/x/chrome.exe"), "http://127.0.0.1:8765", tmp_path / "profile", 1.12)
    assert "--force-device-scale-factor=1.12" in line and line[-1] == "--app=http://127.0.0.1:8765"
    assert not any(a.startswith("--force-device-scale-factor") for a in browser.command(Path("C:/x/chrome.exe"), "u", tmp_path))


def test_the_page_opens_at_80_percent_of_the_screens_scale(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(browser, "chromium", lambda: Path("C:/x/msedge.exe"))
    monkeypatch.setattr(browser, "screen_scale", lambda: 1.4)
    monkeypatch.setattr(browser.subprocess, "Popen", lambda line, **kw: started.append(line))
    browser.open_page("http://127.0.0.1:8765", tmp_path)
    assert started and "--force-device-scale-factor=1.12" in started[0]


def test_the_screens_scale_is_read_from_windows_or_taken_as_one():
    import sys

    scale = browser.screen_scale()
    assert 0.5 <= scale <= 5 and (sys.platform == "win32" or scale == 1.0)
