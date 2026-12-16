"""D-432: the whole site in liquid metal, drawn by the site's own WebGL2 code behind the HTML, and the glass it keeps wherever
the metal cannot be drawn."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
HTML = (STATIC / "index.html").read_text(encoding="utf-8")


def js():
    return (STATIC / "js" / "metal.js").read_text(encoding="utf-8")


def css():
    return re.sub(r"/\*.*?\*/", "", (STATIC / "css" / "metal.css").read_text(encoding="utf-8"), flags=re.S)


def metals():
    """Each metal of the METALS table: its three tones, and the tone a wide surface settles on."""
    block = js()[js().index("const METALS = {") : js().index("for (const m of Object.values(METALS))")]
    found = {}
    for name, body in re.findall(r"^    (\w+): \{(.*)\},$", block, flags=re.M):
        found[name] = {
            "tones": re.search(r'tones: \["(#\w{6})", "(#\w{6})", "(#\w{6})"\]', body).groups(),
            "rest": float(re.search(r"rest: ([\d.]+)", body).group(1)),
        }
    return found


def roles():
    """(selector, metal) of every line of the ROLES table."""
    block = js()[js().index("const ROLES = [") : js().index("const ALL =")]
    return [(a or b, metal) for a, b, metal in re.findall(r"""^    \[(?:"([^"]*)"|'([^']*)'), "(\w+)\"""", block, flags=re.M)]


def selectors(text):
    """Every selector of a style sheet, its @media blocks opened and a list split at its outer commas."""
    text = re.sub(r"@keyframes metal-[\w-]+ \{(?:[^{}]*\{[^{}]*\})*\s*\}", "", text)  # they paint nothing by themselves
    text = re.sub(r"@media[^{]*\{((?:[^{}]*\{[^{}]*\})*)\s*\}", r"\1", text)
    for head in re.findall(r"([^{}]+)\{[^{}]*\}", text):
        depth, part = 0, ""
        for c in head + ",":
            depth += (c == "(") - (c == ")")
            if c == "," and not depth:
                yield " ".join(part.split())
                part = ""
            else:
                part += c


def light(colour):
    r, g, b = (int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return sum(w * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for w, v in zip((0.2126, 0.7152, 0.0722), (r, g, b)))


def contrast(one, other):
    a, b = sorted((light(one), light(other)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def at_rest(metal):
    """The colour the shader's tones() gives at the metal's resting tone."""
    low, middle, high = metal["tones"]
    v = metal["rest"]
    one, other, t = (low, middle, v * 2) if v < 0.5 else (middle, high, v * 2 - 1)
    return "#" + "".join(f"{round(int(one[i:i + 2], 16) * (1 - t) + int(other[i:i + 2], 16) * t):02x}" for i in (1, 3, 5))


def test_the_page_loads_the_metal_after_the_styles_it_changes_and_the_code_that_turns_the_pages():
    assert HTML.index("/css/metal.css?v=") > HTML.index("/css/style.css?v=")
    assert HTML.index("/js/metal.js?v=") > HTML.index("/js/pages.js?v=")


def test_without_the_metal_the_site_keeps_its_glass_untouched():
    """Every rule works only under .metal, the class metal.js sets once the metal is really drawn."""
    for one in selectors(css()):
        assert re.match(r"(:root)?\.metal(?![\w-])|\.metal\.metal-pictures", one) or one in {".metal-canvas", ".metal-under"}, one
    assert ".metal-canvas, .metal-under { display: none; }" in css()
    assert 'class="metal' not in HTML and "metal" not in (STATIC / "css" / "style.css").read_text(encoding="utf-8").replace("/css/metal.css", "")


def test_the_glass_comes_back_when_the_metal_cannot_be_drawn():
    code = js()
    assert '"(forced-colors: active)"' in code  # a high-contrast theme
    assert "failIfMajorPerformanceCaveat: !force" in code and "if (!gl) return null;" in code  # no WebGL2, or drawn by software
    lost = code[code.index('"webglcontextlost"') :].split("\n")[0]
    assert 'root.classList.remove("metal")' in lost  # the graphics card gave up
    assert code.index('root.classList.add("metal");\n    dressAll();') > code.index("if (!pageLayer || !windowLayer)")


def test_it_stands_still_for_people_who_asked_for_less_motion_and_rests_when_nobody_is_there():
    code = js()
    assert '"(prefers-reduced-motion: reduce)"' in code and "if (still.matches || now <= clockAt) return;" in code
    assert "if (lost || still.matches || !parent" in code[code.index("press(e) {") :]  # no wave
    assert "const REST = 30000;" in code and "document.hidden" in code


def test_the_canvases_are_only_a_picture():
    """The words stay real HTML: nothing is written into the page, and no click or reader meets a canvas."""
    code = js()
    assert 'canvas.setAttribute("aria-hidden", "true")' in code
    name = code[code.index("    function engrave() {") : code.index("    function fit() {")]  # the opening's name, whose letters stay in the page under it
    assert 'class="intro-name" data-text="Truth Guardian">Truth Guardian</span>' in HTML and "textContent" not in name
    assert "innerHTML" not in code and not re.search(r"fillText|insertAdjacent|\.value =", code.replace(name, ""))
    canvas = css()[css().index(".metal .metal-host > .metal-canvas {") :].split("}")[0]
    assert "pointer-events: none;" in canvas and "z-index: -1;" in canvas


def test_every_piece_is_of_a_metal_that_exists_and_still_on_the_site():
    made = metals()
    assert len(made) >= 15 and len(roles()) >= 20
    site = HTML + "".join(p.read_text(encoding="utf-8") for p in (STATIC / "js").glob("*.js") if p.name not in {"metal.js", "arch-src.js", "i18n.js"})
    for selector, metal in roles():
        assert metal in made, (selector, metal)
        for name in re.findall(r"\.(-?[a-z][\w-]*)", selector):
            stem = next((s for s in ("imp-chip-", "kind-") if name.startswith(s)), "")
            written = rf"{stem}\$\{{" if stem else rf"{re.escape(name)}(?![\w-])"  # its colour is put in by the code
            assert re.search(rf"(?<![\w-]){written}", site), (selector, name)


def test_every_metal_that_lies_in_a_scrolling_list_has_its_picture():
    code, styles = js(), css()
    drawn = {}
    for names, shape in re.findall(r"for \(const metal of \[([^\]]*)\]\) await draw\(`(pill|plate)-", code):
        for name in re.findall(r'"(\w+)"', names):
            drawn.setdefault(name, []).append(shape)
    for name, shapes in drawn.items():
        assert name in metals()
        assert f'.metal [data-metal-picture="{name}"] {{ --metal-art: var(--metal-{shapes[0]}-{name}); }}' in styles, name
        if shapes[1:]:  # drawn as a plate too, for the boxes of a diagram (D-433)
            assert f'.metal .tgd-node[data-metal-picture="{name}"] {{ --metal-art: var(--metal-{shapes[1]}-{name}); }}' in styles, name
    # what an answer, a report or the lists of the Improvement page hold
    assert {"plate", "steel", "mint", "white", "copper", "rose", "smoke", "slab"} <= set(drawn)


def test_the_words_on_each_metal_can_be_read():
    """The shader keeps a piece near its resting tone under the words; each metal's word colour is read against that tone."""
    made, styles = metals(), css()
    for name in ("copper", "mint", "gold", "sky", "rose", "wine"):
        word = re.search(rf'\.metal :is\(\[data-metal="{name}"\], \[data-metal-picture="{name}"\]\) \{{ color: (#\w{{6}})', styles).group(1)
        assert contrast(word, at_rest(made[name])) >= 4.5, (name, word, at_rest(made[name]))
    assert contrast("#edf8f2", at_rest(made["smoke"])) >= 4.5  # the chips on a dark banner
    soft = re.search(r"--ink-soft: (#\w{6})", styles).group(1)
    for name in ("pearl", "sheet", "plate"):
        assert contrast(soft, at_rest(made[name])) >= 4.5, (name, soft)


def test_the_words_beside_the_architectures_map_lie_on_metal():
    """The card that comes from About, the panel of what the pointer is on and the words at the pointer (D-440)."""
    code, styles = js(), css()
    assert '[".ag-side, .ag-guide, .ch-tip", "leaf", "plate"]' in code
    assert 'await draw("tall", "leaf",' in code and "--metal-art: var(--metal-tall)" in styles
    assert ".ag-guide" in re.search(r'const SCROLLS = "([^"]*)"', code).group(1)  # the card scrolls: its buttons wear pictures
    for word in ("#e6f2ec", "#9fc3b4", "#ffd27a", "#ffd9a8", "#f3b27a", "#6ee0a2"):
        assert contrast(word, at_rest(metals()["leaf"])) >= 4.5, word


def test_the_metals_are_the_projects_own_colours():
    """Emerald, mint and the project's peach; no bright neon green (the owner's rule, D-299)."""
    for name, metal in metals().items():
        for tone in metal["tones"]:
            r, g, b = (int(tone[i : i + 2], 16) for i in (1, 3, 5))
            assert not (g > 180 and g - max(r, b) > 70), (name, tone)
    for tone in ("#03120f", "#11352b"):  # the rail's and the banners' emerald
        assert tone in metals()["steel"]["tones"]


def test_a_button_that_cannot_be_pressed_and_a_groups_delete_are_white_metal():
    """D-419 in metal: green, copper and wine mean "press me". The first role that fits counts, so white comes first."""
    order = roles()
    white = next(i for i, (selector, metal) in enumerate(order) if metal == "white")
    selector = order[white][0]
    assert ":disabled" in selector and '.btn-ghost[data-do="delete"]:not(.bad)' in selector and ".chip.off" in selector
    for button in (".btn-primary", ".btn-ghost", ".ex-arrow"):
        assert button in selector.split(":disabled")[0], button
    for other, metal in order[:white]:
        assert not re.search(r"\.(btn-|liar-btn|chip\b|ex-arrow)", other), (other, metal)


def test_the_states_the_glass_showed_with_its_paint_can_still_be_seen():
    """What these showed with a border, a background or a shadow, the metal shows with one of its own."""
    styles = css()
    for state in (".metal .pa-tab:is(:hover, :focus-visible) { box-shadow:", ".metal .ck-group.drop .gs-card { box-shadow:",
                  ".metal .composer:focus-within { box-shadow:", ".metal :is(.ex-deck, .tk-stage):focus-visible { box-shadow:"):
        assert "!important" in styles[styles.index(state) :].split("}")[0], state
    assert ".metal :is(.check-offline, .pg-live).flash { animation: metal-flash" in styles and "@keyframes metal-flash { 0%, 100% { outline:" in styles
    still = styles[styles.index("@media (prefers-reduced-motion: reduce)") :].split("\n")[0]
    assert ".flash { animation: none; }" in still


def test_new_pieces_in_a_deck_and_the_tour_cards_buttons_are_dressed_again():
    watch = js()[js().index("new MutationObserver(") :]
    assert 'if (m.type !== "childList" && el.closest(BUSY)) continue;' in watch  # the Apply button after a card's turn
    assert 'else if (el.closest(".tour-card")) fresh = true;' in watch  # Back on the first step, Autoplay while it plays


def test_paper_is_printed_in_glass_and_another_screen_gets_its_own_sharpness():
    code = js()
    assert 'addEventListener("beforeprint", () => root.classList.remove("metal"))' in code and 'addEventListener("afterprint"' in code
    assert "@${ratio}@${share}`" in code and "dppx)" in code


def test_a_slow_computer_gets_fewer_points_whatever_its_screen():
    """The share multiplies the points: a ceiling above the screen's own ratio did nothing on a screen at 100 %."""
    code = js()
    assert "Math.min(2, ratio, Math.sqrt(6e6 / Math.max(1, wide * high))) * share;" in code
    assert "if (middle > first * 0.85) share = 1; first = -1;" in code  # something else is slow: the metal gets them back


def test_pale_words_on_a_dark_piece_never_stand_on_nothing():
    """A very fast scroll of the long Architecture page is a picture or two ahead of the canvas: a flat colour of the same
    tone lies beneath the two dark pieces there, and the pale words on it can be read."""
    code, styles = js(), css()
    table = code[code.index("const ROLES = [") : code.index("const ALL =")]
    for piece in (".banner", ".arch-chain"):
        under = re.search(rf'\["{re.escape(piece)}", .*under: "(#\w{{6}})"', table).group(1)
        assert contrast("#e6f2ec", under) >= 7, (piece, under)
    beneath = styles[styles.index(".metal .metal-host > .metal-under {") :].split("}")[0]
    assert "z-index: -2;" in beneath and "position: absolute;" in beneath


def test_a_piece_out_of_sight_while_the_page_faded_in_is_read_anew_when_it_comes_back():
    code = js()
    assert "if (away) i.fresh = true;" in code and "if (r.width < 2 || r.height < 2) { i.fresh = true; continue; }" in code
    assert "measure(moving || moved);" in code


def test_the_opening_and_the_rail_wear_the_same_logo_in_metal():
    """D-438, the owner's word: the name, the logo and its frame in the site's metal, and the logo right on the rail too."""
    code, styles = js(), css()
    assert code.count("function logo(") == 1 and "...logo(M, l.y + M, l.w, l.h, 1, ticked)," in code and "if (how.logo) { out.push(...logo(i.x, i.y, i.w, i.h, i.alpha)); continue; }" in code
    for outline in re.findall(r'(?:OUTLINE|CHECK|PLATE|TAB) = "([^"]+)"', code):
        assert f'd="{outline}"' in HTML, outline  # the shapes the page itself draws
    for hidden in (".metal .rail-logo svg { visibility: hidden; }", ".metal.metal-opening .intro-shield svg { visibility: hidden; }"):
        assert hidden in styles, hidden  # only while the metal is drawn
    intro = (STATIC / "css" / "intro.css").read_text(encoding="utf-8")
    assert "body.intro-on .rail-logo { opacity: 0; }" in intro and "body.entering .rail-logo { animation: logo-landed" in intro  # one logo at a time
    assert "body.entering .intro-guard::before { animation: intro-fade-out" in intro  # no stain left where the guard stood


def test_the_openings_metal_ends_with_the_opening():
    code = js()
    end = code[code.index("    function end() {") : code.index("    function loop(now) {")]
    assert 'root.classList.remove("metal-opening");' in end and "loseContext()" in end and "c.remove()" in end
    assert 'body.contains("entered")) return end();' in code and "if (!still.matches) requestAnimationFrame(loop);" in code
    assert "opening().catch(" in code  # without it the opening keeps its glass
