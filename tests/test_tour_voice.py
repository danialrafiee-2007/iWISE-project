"""The site tour's recorded voice (D-275; by step id on E's tour since D-354): every recording in
static_html/tour/voice.json is there, belongs to a step of the tour, says its step's English words in order (the words
the card shows), with the step's title before them where it says the title, and its words' times only go forward."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"
VOICE = HTML / "tour" / "voice.json"

spec = importlib.util.spec_from_file_location("tour_voice", ROOT / "scripts" / "tour_voice.py")
tour_voice = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tour_voice)


def steps() -> dict:
    return json.loads(VOICE.read_text(encoding="utf-8"))["steps"] if VOICE.exists() else {}


def test_every_recording_says_its_steps_words_in_order():
    for step, voice in steps().items():
        shown = tour_voice.text_words(tour_voice.step_text(step))
        assert [w[0] for w in voice["words"]] == shown, f"step {step}: run scripts/tour_voice.py {step} again"
        assert voice["lang"] == "en" and voice["match"] >= tour_voice.MIN_MATCH
        if "title" in voice:
            title = tour_voice.text_words(tour_voice.step_text(step, "t"))
            assert [w[0] for w in voice["title"]] == title, f"step {step}: run scripts/tour_voice.py {step} again"


def test_every_recording_is_in_the_site_on_a_step_of_the_tour_and_its_times_go_forward():
    ids = tour_voice.step_ids()
    # D-354: the owner took the flow step out ("بخش 14 را حذف کن"), then the step on the list of what runs in each part
    # ("قسمت 14 را حذف کن"), and the step on the calibration list ("قسمت 32 را حذف کن"), so the tour has 34 steps.
    # D-358: a 35th step, the Improvement page, after the languages; it is voiced when the owner records it.
    assert len(ids) == len(set(ids)) == 35 and not {"flow", "chain", "calibration"} & set(ids) and ids[-1] == "improve"
    # D-354: the fifteen recordings the owner made for the laptop's tour (D-275), on the same steps of this one, and
    # the ones he recorded for this tour since (models and map again; agent, fool, arch, verdict, online, answers, meta
    # and detect new; then every step from the paths to the languages but the contact, which keeps its own).
    assert list(steps()) == [s for s in ids if s in steps()]
    assert set(ids) - set(steps()) <= {"improve"}
    for step, voice in steps().items():
        path, _, digest = voice["audio"].partition("?h=")
        assert path == f"/tour/{step}.mp3" and (HTML / path.lstrip("/")).is_file() and digest
        said = voice.get("title", []) + voice["words"]
        starts = [w[1] for w in said]
        assert starts == sorted(starts) and all(0 <= w[1] <= w[2] <= voice["seconds"] + 0.5 for w in said)
        # A said title ends before the step's words begin, as the card shows the title first.
        assert all(w[2] <= voice["words"][0][1] for w in voice.get("title", []))
    files = sorted(p.name for p in (HTML / "tour").iterdir())
    assert files == sorted([f"{step}.mp3" for step in steps()] + ["voice.json"])


def test_the_tour_plays_a_voice_only_in_its_language_and_frames_its_words_as_they_are_said():
    script = (HTML / "js" / "ui.js").read_text(encoding="utf-8")
    for part in ('fetch("/tour/voice.json"', "v.lang !== lang", 'class="tour-mark"', '"tour-word"', "v.title",
                 "stopVoice();", "playVoice(current);", "VOICE[STEPS[index].id]"):
        assert part in script, part


def test_a_neon_glass_lens_glides_onto_each_word_said_and_the_word_grows_softly():
    # D-356: a lens in the rail lens's glass glides on a critically damped spring (never past the word, no jump), two of
    # them so a new line's lens fades in where the last line's fades out, and the word being said is drawn larger
    script = (HTML / "js" / "ui.js").read_text(encoding="utf-8")
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    assert script.count('<span class="tour-mark" aria-hidden="true"></span>') == 2
    for part in ("function spring(lens, key, aim, dt)", "if (aim - from > 0 === to > aim) { to = aim; v = 0; }",
                 "function aimLens(voice)", "function moveLens(voice, dt)", "voice.at = 1 - voice.at;",
                 'word.style.setProperty("--zoom"', "const LENS_LEAD = 0.1;", 'root.dir === "rtl" || still.matches ? 1'):
        assert part in script, part
    assert "followVoice" not in script and 'classList.toggle("jump"' not in script
    mark = css[css.index(".tour-mark {"):]
    mark = mark[:mark.index("}")]
    assert "border-radius: 999px;" in mark and "backdrop-filter: blur(1.5px);" in mark and "transition: opacity 260ms" in mark
    assert ".tour-mark::after {" in css and "animation: neon-glow 2.8s ease-in-out infinite;" in css
    now = css[css.index(".tour-word.now {"):]
    assert "scale: var(--zoom, 1);" in now[:now.index("}")]
    assert ':root[dir="rtl"] .tour-word { display: inline; }' in css
    reduced = css[css.index(".tour-mark, .tour-word { transition: none; }") - 400:]
    assert ".tour-mark::after { animation: none; }" in reduced


def test_the_tour_card_wears_the_team_pages_colours_and_glass():
    # D-356: the Team card's white glass, its green-to-peach strip as the card's head, its glass pills for the buttons
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    card = css[css.index(".tour-card {\n  --tg-strip:"):]
    card = card[:card.index("\n}")]
    assert "linear-gradient(100deg, var(--banner-from), #3f7d68 45%, #d9b49a 85%, var(--peach-warm))" in card
    assert "backdrop-filter: blur(12px) saturate(1.3);" in card
    head = css[css.index(".tour-head {"):]
    assert "background: var(--tg-strip);" in head[:head.index("}")]
    primary = css[css.index(".tour-card .btn-primary {"):]
    assert "rgb(242 176 139 / 0.92)" in primary[:primary.index("}")]  # the peach of "Read more"
    assert ".tour-card .btn-ghost[aria-pressed=\"true\"] {" in css and ".tour-card .tour-bar span {" in css
