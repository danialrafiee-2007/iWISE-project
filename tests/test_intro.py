"""D-239: the opening: circuit traces, the round guard with the logo growing inside it, the rising light, the way in."""

import re

from truth_guardian.web.app import STATIC

HTML = (STATIC / "index.html").read_text(encoding="utf-8")
CSS = (STATIC / "css" / "intro.css").read_text(encoding="utf-8")
JS = (STATIC / "js" / "intro.js").read_text(encoding="utf-8")


def test_the_logo_grows_inside_the_guard_and_the_name_stands_beneath():
    intro = HTML[HTML.index('<section class="intro"'):HTML.index("</section>")]
    guard = intro[intro.index('<div class="intro-guard"'):intro.index('<p class="intro-brand">')]
    assert '<svg class="intro-circuits"' in intro and "intro-rise" not in intro
    assert '<div class="intro-logo-box">' in guard and guard.count('class="g-lamp"') == 8 and guard.count('class="g-tab"') == 8
    assert '<div class="intro-hole">' in guard and '<canvas class="intro-forge">' in guard and "intro-burst" not in guard
    assert 'class="g-part g-ring-part"' in guard and 'class="g-part g-tabs-part"' in guard and 'class="g-part g-plate-part"' in guard
    assert 'class="g-plate-rim"' in guard and 'class="g-line"' in guard
    assert 'class="intro-name" data-text="Truth Guardian"' in intro


def test_the_traces_come_from_all_four_edges_on_a_grid_where_none_crosses_another():
    assert "used.has(" in JS and "crossed.has(" in JS and 'class="trace"' in JS
    # all four edges, around the name and the hint, the long ones sinking under the guard together at JOIN
    assert "starts.push([c, 0, 2], [c, rows - 1, 6])" in JS and "starts.push([0, r, 0], [cols - 1, r, 4])" in JS
    assert "keepOut" in JS and "sunk = true" in JS and "const JOIN = 2300;" in JS


def test_lightning_builds_the_guard_part_by_part_in_green_and_red():
    assert "function forge()" in JS and "const clock = () =>" in JS and "PALETTES" in JS and "red:" in JS and "green:" in JS
    # ring from four sides, eight tabs, both sides of the plate, the logo; parts appear as their bolts close
    assert "pair(outer.slice(q * 12, q * 12 + 25), 7, 26, JOIN, 720)" in JS and "pair(right, 5, 30, JOIN + 900, 620)" in JS
    # woven as a basket: two strands in opposite phase on every outline, and the weft across the plate
    assert "function strand(points, amp, wave, phase)" in JS and "function wefts()" in JS and "n < 4" in JS
    assert re.search(r"\.intro-ring \.g-ring-part \{ animation: part-in 0\.6s ease-out 2\.55s forwards; \}", CSS)
    assert "hole-swirl" not in CSS and "intro-burst" not in CSS and "guard-emerge" not in CSS
    assert re.search(r"\.intro-circuits \.trace \{[^}]*stroke-dasharray: 1;", CSS)


def test_leaving_flies_the_logo_out_of_the_guard_at_its_full_size():
    assert "logo.offsetHeight" in JS and ".rail-logo svg" in JS
    assert re.search(r"body\.entering \.intro-logo-box \{[^}]*scale: 1;", CSS)
    assert re.search(r"body\.entering \.intro-circuits,\s*body\.entering \.intro-circuits-lit,\s*body\.entering \.intro-hole,\s*body\.entering \.intro-forge,\s*body\.entering \.intro-ring \{", CSS)


def test_the_tabs_turn_clockwise_round_the_logo_once_the_guard_stands():
    # D-355: only the eight tabs turn, inside the group that casts their shadow, so the shadow stays below them
    tabs = HTML[HTML.index('class="g-part g-tabs-part"'):HTML.index('class="g-part g-plate-part"')]
    turn = tabs[tabs.index('<g class="g-tabs-turn">'):]
    assert turn.count('class="g-tab"') == 8 and "g-ring-part" not in turn
    assert re.search(r"\.intro-ring \.g-tabs-turn > g \{ opacity: 0; animation: part-in", CSS)
    rule = re.search(r"\.intro-ring \.g-tabs-turn \{([^}]*)\}", CSS).group(1)
    assert "transform-origin: 120px 120px;" in rule
    # it starts after the forge's lightning has gone, gathering speed evenly (x squared) to the speed it then keeps, clockwise
    assert "g-turn-in 3s cubic-bezier(0.3333, 0, 0.6667, 0.3333) 4.6s both, g-turn 24s linear 7.6s infinite" in rule
    assert re.search(r"@keyframes g-turn-in \{\s*from \{ transform: rotate\(0deg\); \}\s*to \{ transform: rotate\(22\.5deg\); \}", CSS)
    assert re.search(r"@keyframes g-turn \{\s*from \{ transform: rotate\(22\.5deg\); \}\s*to \{ transform: rotate\(382\.5deg\); \}", CSS)
    assert "const end = JOIN + 2600;" in JS  # the forge's last frame, 4.9 s; the tabs' own bolts are gone by 4.2 s
    reduced = CSS[CSS.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".intro-ring .g-tabs-turn { animation: none; }" in reduced


def test_less_motion_shows_the_finished_opening():
    reduced = CSS[CSS.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".intro-circuits-lit" in reduced and "if (reduced) {" in JS and "board = [];" in JS


def test_every_file_of_the_page_is_asked_for_in_the_same_version():
    versions = set(re.findall(r"\?v=(\d+)", HTML))
    assert versions == {"190"}


def test_current_runs_along_each_trace_toward_the_guard_and_its_pad_flashes():
    # painted on a canvas, only the sparks running at that moment, so a screen full of traces stays light
    assert '<canvas class="intro-circuits-lit"' in HTML and "requestAnimationFrame(paint)" in JS and "CURRENT_SPEED" in JS
    assert "cancelAnimationFrame(frame); // nothing keeps running behind the site" in JS
