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
    assert len(ids) == len(set(ids)) == 34 and not {"flow", "chain", "calibration"} & set(ids)
    # D-354: the fifteen recordings the owner made for the laptop's tour (D-275), on the same steps of this one, and
    # the ones he recorded for this tour since (models and map again; agent, fool, arch, verdict, online, answers, meta
    # and detect new; then every step from the paths to the languages but the contact, which keeps its own).
    assert list(steps()) == [s for s in ids if s in steps()]
    assert set(steps()) == set(ids)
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
