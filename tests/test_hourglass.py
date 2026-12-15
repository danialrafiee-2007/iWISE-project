"""D-418: wherever the site waits on its models, an hourglass empties and turns over beside the words that say so."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
UI = (STATIC / "js" / "ui.js").read_text(encoding="utf-8")
CSS = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
I18N = (STATIC / "js" / "i18n.js").read_text(encoding="utf-8")
LANGUAGES = ("en", "ar", "zh", "fr", "ru", "es", "fa")


def messages():
    found, code = {}, None
    for line in I18N.splitlines():
        start = re.match(r'^ "(\w\w)": \{', line)
        if start:
            code = start.group(1)
            found[code] = {}
            continue
        pair = re.match(r'^  "([^"]+)": "((?:[^"\\]|\\.)*)"', line)
        if code and pair:
            found[code][pair.group(1)] = pair.group(2)
    return found


def waiting_keys():
    block = UI[UI.index("const WAITING = [") : UI.index("];", UI.index("const WAITING = ["))]
    return re.findall(r'"([\w.]+)"', block)


def test_every_waiting_text_the_hourglass_looks_for_is_written_in_all_seven_languages():
    keys, found = waiting_keys(), messages()
    assert set(found) == set(LANGUAGES)
    assert len(keys) == len(set(keys)) >= 40
    for key in keys:
        for code in LANGUAGES:
            assert found[code].get(key), (code, key)
    # the TG5 card the owner pointed at, and the one before it
    assert {"agent.judgeAsking", "agent.preparingText", "agent.read.tracing", "html.chat.thinking"} <= set(keys)


def test_the_tour_and_the_rail_lamps_are_left_alone():
    keys = waiting_keys()
    assert not [k for k in keys if k.startswith("html.tour")]
    assert "html.guard.loading" not in keys and "html.online.checking" not in keys
    assert ".tour-card" in UI[UI.index("const SKIP") :].split("\n")[0]


def test_the_hourglass_is_only_a_picture_and_changes_no_words():
    assert 'glass.setAttribute("aria-hidden", "true")' in UI
    assert "el.prepend(glass)" in UI and "textContent =" not in UI[UI.index("const WAITING") : UI.index("window.TG.waiting")]


def test_its_sand_runs_down_then_it_turns_over_and_it_stands_still_for_reduced_motion():
    for name in ("tg-hg-turn", "tg-hg-drain", "tg-hg-fill", "tg-hg-stream"):
        assert f"@keyframes {name}" in CSS
    assert "rotate(180deg)" in CSS[CSS.index("@keyframes tg-hg-turn") :].split("\n")[0]
    assert "@media (prefers-reduced-motion: reduce) { .tg-hourglass * { animation: none; } }" in CSS
    # the length of one turn is the same in the script and the style sheet, so a redrawn hourglass does not jump
    ms = re.search(r"const HOURGLASS_MS = (\d+);", UI).group(1)
    assert f"animation-duration: {ms}ms" in CSS
