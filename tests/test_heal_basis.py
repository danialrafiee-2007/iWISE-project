"""D-470: on the check pages, Fix-it tells each change by what the check said of the sentence it changed (a source says
otherwise, not confirmed by the sources, or taken out only for the risk it added), names the source sentence a word put
in came from and warns when that word is not word for word in the sources; the verdict says whether a source says
otherwise or the claims are only not confirmed. Words and colours only: no verdict, risk or measured number changes."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="Node.js is not installed")
LANGS = ["en", "ar", "zh", "fr", "ru", "es", "fa"]
KEYS = {"heal.kind.wrong": [], "heal.kind.left": [], "heal.kind.risk": [], "heal.kind.fixed": [], "heal.sourceSays": ["{s}"],
        "heal.notVerbatim": [], "panels.basis.wrong": ["{n}", "{m}"], "panels.basis.unconfirmed": ["{n}", "{m}"],
        "panels.basis.value": ["{n}", "{m}"], "panels.basis.more": ["{n}"], "panels.basis.contested": ["{n}", "{m}"],
        "panels.basis.whole": [], "panels.basis.close": [], "panels.basis.top": ["{s}"]}


def run(expression, lang="en"):
    done = subprocess.run([NODE, str(Path(__file__).with_name("heal_page.js")), str(STATIC / "js"), lang, expression],
                          capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


CLAIMS = [
    {"start": 0, "end": 18, "text": "It opened in 1920.", "status": "contradicted", "evidence": {"text": "It opened in 1889."}},
    {"start": 19, "end": 31, "text": "It is red.", "status": "unsupported", "evidence": None},
    {"start": 32, "end": 60, "text": "Many people visit it.", "status": "supported", "evidence": {"text": "Millions visit it."},
     "more_evidence": [{"text": "It is in Paris."}]},
]


def why(change, texts=()):
    return run(f"TGReport.healWhy({json.dumps(change)}, {json.dumps(CLAIMS)}, {json.dumps(list(texts))})")


@needs_node
def test_a_word_put_in_names_its_source_sentence_and_whether_it_stands_there_word_for_word():
    fixed = why({"start": 13, "end": 17, "original": "1920", "new": "1889", "reason": "replaced with the value in the sources"})
    assert fixed == {"kind": "fixed", "source": "It opened in 1889.", "verbatim": True}
    assert why({"start": 13, "end": 17, "original": "1920", "new": "1899", "reason": "replaced with the value in the sources"})["verbatim"] is False
    assert why({"start": 32, "end": 60, "original": "Many", "new": "Paris", "reason": "x"})["verbatim"] is True  # a later sentence it read
    assert why({"start": 19, "end": 31, "original": "red", "new": "grey", "reason": "x"}, ["The tower is GREY."])["verbatim"] is True


@needs_node
def test_a_part_taken_out_is_told_by_what_the_check_said_of_it():
    assert why({"start": 0, "end": 18, "original": "It opened in 1920.", "new": "", "reason": "removed: the sources do not support it"})["kind"] == "wrong"
    assert why({"start": 19, "end": 31, "original": "It is red.", "new": "", "reason": "removed: the sources do not support it"})["kind"] == "left"
    assert why({"start": 32, "end": 60, "original": "Many people visit it.", "new": "", "reason": "removed: it raised the answer's risk by 0.12"})["kind"] == "risk"
    assert why({"start": 0, "end": 18, "original": "It opened in 1920.", "new": "", "reason": "removed: it raised the answer's risk by 0.40"})["kind"] == "wrong"


@needs_node
def test_the_verdict_says_why_it_is_not_grounded_by_each_of_its_ways():
    """report.py's verdict(): a claim a source says otherwise of, a number or name in no source (D-387), a risk close to
    the line, or the models' risk over the whole answer; and claims only not confirmed, or the sources disagreeing."""
    def basis(verdict, *claims, **more):
        r = {"verdict": verdict, "claims": [c if isinstance(c, dict) else {"status": c} for c in claims], **more}
        return [tuple(x.get(k) for k in ("kind", "n", "m")) for x in run(f"TGReport.basis({json.dumps(r)})")]
    assert basis("hallucinated", "contradicted", "unsupported", "supported") == [("wrong", 1, 3), ("more", 1, 3)]
    assert basis("uncertain", "unsupported", "insufficient_evidence", "supported") == [("unconfirmed", 2, 3)]
    assert basis("hallucinated", "contradicted", "contested", "supported") == [("wrong", 1, 3), ("contested", 1, 3)]
    assert basis("uncertain", "contested", "supported") == [("contested", 1, 2)]
    assert basis("hallucinated", {"status": "unsupported", "type": "numeric_entity_mismatch"}, "supported") == [("value", 1, 2)]
    assert basis("hallucinated", "supported", "supported") == [("whole", None, None)]
    assert basis("hallucinated") == [("whole", None, None)]
    assert basis("uncertain", "supported") == [("close", None, None)]
    assert basis("grounded", "unsupported") == []
    assert basis("hallucinated", "unsupported", diagnosis={"blame": "no_sources"}) == []


@needs_node
def test_with_no_claim_flagged_the_verdict_names_the_sentence_that_adds_most_to_the_risk():
    """D-471: a verdict reached by the models over the whole answer, or close to the line, says which sentence raises the
    risk most (its contribution, else its own risk), so a judge sees where to look; a flagged claim already says it."""
    def top(verdict, *claims):
        return [(x["kind"], x.get("s")) for x in run(f"TGReport.basis({json.dumps({'verdict': verdict, 'claims': list(claims)})})")]
    a = {"status": "supported", "text": "It opened in 1889.", "risk": 0.2, "contribution": 0.01}
    b = {"status": "supported", "text": "Its death is tied to him.", "risk": 0.4, "contribution": 0.3}
    assert top("hallucinated", a, b) == [("whole", None), ("top", "Its death is tied to him.")]
    assert top("uncertain", a, b) == [("close", None), ("top", "Its death is tied to him.")]
    assert top("hallucinated", {**a, "contribution": None, "risk": 0.5}, {**b, "contribution": None}) == [("whole", None), ("top", "It opened in 1889.")]
    assert all(kind != "top" for kind, _ in top("hallucinated", {**a, "status": "contradicted"}, b))
    assert top("grounded", a, b) == []


@needs_node
def test_the_new_words_are_in_the_seven_languages():
    for lang in LANGS:
        said = run(f"Object.fromEntries({json.dumps(list(KEYS))}.map((k) => [k, window.TG_MESSAGES[{json.dumps(lang)}][k] ?? null]))", lang)
        for key, holes in KEYS.items():
            assert said[key] and said[key] != key, (lang, key)
            assert all(h in said[key] for h in holes), (lang, key, said[key])


def test_the_check_page_draws_them():
    report = (STATIC / "js" / "report.js").read_text(encoding="utf-8")
    check = (STATIC / "js" / "check.js").read_text(encoding="utf-8")
    assert "rp-basis" in report and "panels.basis." in report
    for part in ("TGReport.healWhy", "ck-left", "heal.sourceSays", "heal.notVerbatim", "heal.kind."):
        assert part in check, part
