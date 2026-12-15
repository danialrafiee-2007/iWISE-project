"""The human evaluation kit (scripts/annotation_kit.py): what is chosen, the form, and what two filled files say."""

import importlib.util
import json
import random
import re
from pathlib import Path

from truth_guardian.pipeline import make_sample

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("annotation_kit", ROOT / "scripts" / "annotation_kit.py")
kit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kit)


def row(i, verdict="passed", **more):
    return {**dict.fromkeys(kit.FIELDS, ""), "claim_id": i, "verdict": verdict, **more}


def test_flagged_and_passed_sentences_are_taken_apart_and_no_answer_fills_the_form():
    checked = {f"a{n}": [row(f"a{n}#{i}", "passed" if i % 2 else "unsupported") for i in range(12)] for n in range(5)}
    got = kit.chosen(checked, 8, 6, random.Random(0))
    flagged = [r for r in got if r["verdict"] != "passed"]
    assert len(flagged) == 8 and len(got) == 14 and len({r["claim_id"] for r in got}) == 14
    for kind in (flagged, [r for r in got if r["verdict"] == "passed"]):
        assert max(sum(r["claim_id"].startswith(f"a{n}#") for r in kind) for n in range(5)) <= kit.PER_ANSWER
    assert len(kit.chosen(checked, 100, 100, random.Random(0))) == 20  # what there is, when there is less
    assert kit.enough(checked, 10, 10) and not kit.enough(checked, 11, 0) and not kit.enough(checked, 0, 11)


def test_the_form_is_one_page_with_the_sources_and_needs_no_internet():
    sample = make_sample("It opened in </script> 1946.", ["It opened in 1932."], "When?", sample_id="s")
    page = kit.form([row("s#0", "contradicted", claim="It opened in 1946.", evidence="It opened in 1932.")], {"s": sample})
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1].replace("<\\/", "</"))
    assert data["items"][0]["sources"][-1] == "It opened in 1932." and data["fields"] == kit.FIELDS
    assert "http" not in page and page.count("</script>") == 2


def test_two_filled_files_give_agreement_and_how_often_the_guardian_is_right():
    a = {r["claim_id"]: r for r in [
        row("1", "unsupported", verdict_right="yes", type_right="yes", explanation_helpful="4"), row("2", "contradicted", verdict_right="no", type_right="na", explanation_helpful="2"),
        row("3", verdict_right="yes"), row("4", verdict_right="no"), row("5", "unsupported", verdict_right="yes", type_right="yes", explanation_helpful="5"), row("6", "unsupported")]}
    b = {i: dict(r) for i, r in a.items()}
    b["5"]["verdict_right"] = "no"
    lines = kit.score(a, b)
    assert lines[0] == "5 of 6 sentences answered by both people"
    assert lines[1].startswith("verdict_right: the same answer on 4 of 5, Cohen's kappa 0.") and "3 of 3" in lines[2]
    assert "flagged: both call the Guardian right on 1 of the 2 they agree on" in lines
    assert "passed: both call the Guardian right on 1 of the 2 they agree on" in lines and lines[-1] == "to talk over: 5"


def test_the_committed_form_is_the_kit_s_and_the_same_for_both():
    a, b = kit.read("claims_A.csv"), kit.read("claims_B.csv")
    assert list(a) == list(b) and len(a) == 60 and all(list(r) == kit.FIELDS for r in a.values())
    assert sum(r["verdict"] != "passed" for r in a.values()) == 40
    guide = (ROOT / "docs" / "ANNOTATION_GUIDE.md").read_text(encoding="utf-8")
    assert all(f"`{q}`" in guide for q in kit.QUESTIONS)
