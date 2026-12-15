"""The human evaluation kit (scripts/annotation_kit.py): what is chosen, the form, and what two filled files say."""

import importlib.util
import json
import random
import re
from pathlib import Path

from truth_guardian.pipeline import make_sample
from truth_guardian.schema import Labels, Span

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
    page = kit.form([row("s#0", "contradicted", claim="It opened in 1946.", evidence="It opened in 1932.")], {"s": sample}, "A")
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1].replace("<\\/", "</"))
    assert data["items"][0]["sources"][-1] == "It opened in 1932." and data["fields"] == kit.FIELDS
    assert "http" not in page and page.count("</script>") == 2


def test_each_person_has_a_form_of_their_own_that_asks_blind_first():
    sample = make_sample("It opened in 1946.", ["It opened in 1932."], "When?", sample_id="s")
    pages = {p: kit.form([row("s#0", "contradicted", claim="It opened in 1946.")], {"s": sample}, p) for p in "AB"}
    for person, page in pages.items():
        data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1].replace("<\\/", "</"))
        assert data["person"] == person and "confirm(" not in page
    # The person's own reading of the sources comes before the Guardian's word, which is not asked about.
    assert list(kit.QUESTIONS)[0] == "sources_back" and "verdict_right" not in kit.QUESTIONS
    assert kit.QUESTIONS["sources_back"] == ("yes", "partly", "no", "unsure")


def test_two_filled_files_give_agreement_and_how_often_the_guardian_is_right():
    a = {r["claim_id"]: r for r in [
        row("1", "unsupported", sources_back="no", type_right="yes", explanation_helpful="4"), row("2", "contradicted", sources_back="yes", type_right="na", explanation_helpful="2"),
        row("3", sources_back="yes"), row("4", sources_back="no"), row("5", "unsupported", sources_back="partly", type_right="yes", explanation_helpful="5"), row("6", "unsupported")]}
    b = {i: dict(r) for i, r in a.items()}
    b["5"]["sources_back"] = "yes"
    gold = {"1": "no", "2": "no", "3": "yes", "4": "yes", "5": "no", "6": "no"}
    lines = kit.score(a, b, gold)
    assert lines[0] == "5 of 6 sentences answered by both people"
    assert lines[1].startswith("sources_back: the same answer on 4 of 5, Cohen's kappa 0.") and "3 of 3" in lines[2]
    # A flag is right when the person finds the sources do not (or only partly) back the sentence; a pass when they do.
    assert "person A: the Guardian is right on 2 of 3 flagged and 1 of 2 passed" in lines
    assert "person B: the Guardian is right on 1 of 3 flagged and 1 of 2 passed" in lines
    assert "flagged: both call the Guardian right on 1 of the 2 they agree on" in lines
    assert "passed: both call the Guardian right on 1 of the 2 they agree on" in lines
    assert "RAGTruth's labels: the Guardian matches them on 6 of 6; person A on 3 of 5; person B on 2 of 5" in lines
    assert lines[-1] == "to talk over: 5"
    assert not any(line.startswith("RAGTruth") for line in kit.score(a, b))  # without the labels, nothing is said of them


def test_ragtruth_s_label_of_a_sentence_is_whether_a_marked_span_falls_in_it():
    answer = "It opened in 1946. It is red. It closed."
    sample = make_sample(answer, ["It opened in 1932. It is red."], "When?", sample_id="s")
    start = answer.index("1946")
    sample = sample.model_copy(update={"labels": Labels(response="hallucinated", spans=[Span(start=start, end=start + 4, text="1946")])})
    rows = [row("s#0", claim="It opened in 1946."), row("s#1", claim="It is red."), row("s#2", claim="Not in the answer.")]
    assert kit.gold_of(rows, {"s": sample}) == {"s#0": "no", "s#1": "yes"}


def test_the_forms_are_made_again_from_the_committed_sentences_only_while_nothing_is_answered(tmp_path, monkeypatch):
    monkeypatch.setattr(kit, "OUT", tmp_path / "eval")
    monkeypatch.setattr(kit, "FORMS", tmp_path / "data")
    sample = make_sample("It opened in 1946.", ["It opened in 1932."], "When?", sample_id="s")
    kit.write([row("s#0", "contradicted", claim="It opened in 1946.")], {"s": sample})
    assert sorted(p.name for p in (tmp_path / "data").iterdir()) == ["form_A.html", "form_B.html"]
    assert list(kit.read("claims_B.csv")["s#0"]) == kit.FIELDS
    kit.rebuild({"s": sample})
    assert (tmp_path / "data" / "form_A.html").exists()
    filled = kit.read("claims_A.csv")
    filled["s#0"]["sources_back"] = "no"
    with (tmp_path / "eval" / "claims_A.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = kit.csv.DictWriter(f, fieldnames=kit.FIELDS)
        writer.writeheader()
        writer.writerows(filled.values())
    try:
        kit.rebuild({"s": sample})
        raise AssertionError("a filled file was written over")
    except SystemExit:
        pass


def test_the_committed_form_is_the_kit_s_and_the_same_for_both():
    a, b = kit.read("claims_A.csv"), kit.read("claims_B.csv")
    assert list(a) == list(b) and len(a) == 60 and all(list(r) == kit.FIELDS for r in a.values())
    assert sum(r["verdict"] != "passed" for r in a.values()) == 40
    guide = (ROOT / "docs" / "ANNOTATION_GUIDE.md").read_text(encoding="utf-8")
    assert all(f"`{q}`" in guide for q in kit.QUESTIONS)
