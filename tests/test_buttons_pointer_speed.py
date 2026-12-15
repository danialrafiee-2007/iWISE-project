"""The owner's three asks of 2026-12-15: green buttons on Model performance (D-419), the system's own mouse pointer with
no light behind it (D-420), and page changes that do not keep him waiting (D-421)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
CSS = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
UI = (STATIC / "js" / "ui.js").read_text(encoding="utf-8")


def rule(selector_start):
    at = CSS.index(selector_start)
    return CSS[at : CSS.index("}", at)]


def test_a_white_button_that_does_something_on_model_performance_is_green_while_it_can_be_pressed():
    green = rule('.page[data-page="models"] :is(.btn-ghost:not(')
    head = green[: green.index("{")]
    # actions only, while they can be pressed: New questions, the arrows, Add the next sample too, Download report, the
    # kept groups, Next step, Replay, Another answer, New answers
    assert ".ex-arrow" in head and ":not(:disabled)" in head and "#panel-agent" in head
    # a choice not taken stays white, so the chosen sample or policy still stands out; Delete is never green
    for kept_white in ("[aria-pressed]", "[aria-checked]", "[aria-selected]", '[data-do="delete"]', ".bad"):
        assert kept_white in head, kept_white
    assert "rgb(196 238 221" in green and "color: #0b2a22" in green
    # it comes after the white glass it replaces, and the chosen chip's deeper mint is left as it was
    assert CSS.index(head) > CSS.index('.page[data-page="models"] #panel-agent :is(.chip, .btn-ghost) {')
    assert "linear-gradient(180deg, rgb(159 224 201 / 0.8), rgb(118 186 168 / 0.62))" in CSS


def test_the_mouse_pointer_is_the_systems_own_and_no_light_follows_it():
    assert "--tg-cursor: auto;" in CSS and "--tg-hand: pointer;" in CSS
    assert not re.search(r"--tg-(cursor|hand):\s*url\(", CSS)
    assert "tg-trail" not in CSS and "tg-trail" not in UI and "getCoalescedEvents" not in UI


def test_a_page_change_does_not_keep_one_waiting():
    timing = {name: float(re.search(rf"--{name}: (\d+)ms;", CSS).group(1)) for name in ("fade-out", "layer-in", "stagger", "content-delay")}
    assert timing["fade-out"] <= 200 and timing["layer-in"] <= 420 and timing["stagger"] <= 60 and timing["content-delay"] <= 120
    assert "--ease-soft: cubic-bezier(0.22, 0.61, 0.36, 1);" in CSS  # still soft
