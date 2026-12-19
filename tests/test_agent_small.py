"""Check an agent, D-471: a run without an Answer: line is checked by its last thought or its final_answer call's output;
the place TG_TRACER puts the start of an error is marked only when something went wrong; and an agent run is not told to
fix its retrieval. Runs the page's own agent.js and report.js in Node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="Node.js is not installed")
LANGS = ["en", "ar", "zh", "fr", "ru", "es", "fa"]
RETRIEVAL = "The sources barely address the question, so the model filled the gap: fix retrieval first."


def agent(**calls):
    done = subprocess.run([NODE, str(Path(__file__).with_name("agent_page.js")), str(STATIC / "js")], input=json.dumps(calls),
                          capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def report(expression, lang="en"):
    done = subprocess.run([NODE, str(Path(__file__).with_name("heal_page.js")), str(STATIC / "js"), lang, expression],
                          capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_a_run_without_an_answer_line_is_checked_by_its_last_thought_or_its_final_answer_output():
    got = agent(
        labelled=["parseRun", ["Question: q\nAction: call search('x')\nObservation: x is 3.\nAnswer: It is 3."]],
        thought=["parseRun", ["Question: q\nAction: call search('x')\nObservation: x is 3.\nThought: So it is 3."]],
        final=["parseRun", ["Question: q\nAction: call search('x')\nObservation: x is 3.\nAction: final_answer(season)\nObservation: Spring/Summer 2021"]],
    )
    assert got["labelled"]["answer"] == "It is 3." and not got["labelled"].get("answerFrom")
    assert got["thought"]["answer"] == "So it is 3." and got["thought"]["answerFrom"] == "thought"
    assert got["final"]["answer"] == "Spring/Summer 2021" and got["final"]["answerFrom"] == "final"
    # The final_answer call's output is the answer, not a tool's evidence for it: it is taken off that step.
    assert "observation" not in got["final"]["steps"][-1] and got["final"]["steps"][0]["observation"] == "x is 3."


def test_a_run_ending_in_another_call_still_asks_for_its_answer():
    got = agent(end=["parseRun", ["Question: q\nAction: call search('x')\nObservation: x is 3.\nAction: call terminate()\nObservation: done"]])
    assert got["end"] == {"error": "agent.own.noAnswer"}


def test_the_start_of_an_error_is_marked_only_when_something_went_wrong():
    shown = lambda *args: agent(x=["originShown", list(args)])["x"]
    faithful = {"state": "answered", "went_wrong": False}
    assert shown(-1, [], faithful, {"verdict": "grounded"}) is False
    assert shown(-1, [], None, None) is False
    assert shown(3, [], None, None) is True  # the Guardian stopped the run
    assert shown(-1, [{"step": 2, "level": "warn"}], None, {"verdict": "grounded"}) is True
    assert shown(-1, [], {"state": "answered", "went_wrong": True}, {"verdict": "grounded"}) is True
    assert shown(-1, [], faithful, {"verdict": "hallucinated"}) is True


def test_an_agent_run_is_not_told_to_fix_its_retrieval():
    r = {"warnings": [RETRIEVAL, "Another warning."]}
    assert report(f"TGReport.shownWarnings({json.dumps(r)}, true)") == ["Another warning."]
    assert report(f"TGReport.shownWarnings({json.dumps(r)}, false)") == [RETRIEVAL, "Another warning."]
    page = (STATIC / "js" / "agent.js").read_text(encoding="utf-8")
    assert page.count("agent: true") >= 2  # both renders of an agent's final answer


def test_the_new_words_are_in_the_seven_languages():
    keys = ["agent.own.fromThought", "agent.own.fromFinal", "agent.own.noAnswer"]
    for lang in LANGS:
        said = report(f"Object.fromEntries({json.dumps(keys)}.map((k) => [k, window.TG_MESSAGES[{json.dumps(lang)}][k] ?? null]))", lang)
        for key in keys:
            assert said[key] and said[key] != key, (lang, key)
        assert "final_answer" in said["agent.own.noAnswer"], lang
