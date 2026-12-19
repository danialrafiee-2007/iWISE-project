"""D-328: Fool the Guardian's outcome follows the report's verdict (uncertain is amber, never "caught" nor "got through"),
the edited words marked are never red, a catch on an answer flagged before any edit is not a win, and the name and role
swap tricks write lies, not nonsense."""

import json
import random

from fastapi.testclient import TestClient

from truth_guardian import liar, perturb
from truth_guardian.pipeline import make_sample
from truth_guardian.report import ClaimReport, Report
from truth_guardian.text import split_sentences
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

JS = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"


class VerdictEngine:
    """Its verdict is set by words in the answer: "1999" a contradicted sentence under the line, "maybe" uncertain at
    the line, "already" hallucinated with every sentence supported."""

    state, version, error = "ready", "fake-outcome-1", None

    def __init__(self):
        self.checked = []

    def load(self):
        pass

    def busy(self):
        return False

    def info(self):
        return {"state": self.state, "model_version": self.version}

    def analyze(self, sample, profile=None, policy="strict", progress=None, cancelled=None, hint=None):
        self.checked.append(sample.answer)
        text = sample.answer
        verdict, risk = ("grounded", 0.2) if "1999" in text else ("uncertain", 0.45) if "maybe" in text else ("hallucinated", 0.8) if "already" in text else ("grounded", 0.1)
        claims = [ClaimReport(start=s.start, end=s.end, text=s.text, status="contradicted" if "1999" in s.text else "supported",
                              risk=0.9 if "1999" in s.text else 0.1,
                              spans=[(s.start + s.text.index("1999"), s.start + s.text.index("1999") + 4)] if "1999" in s.text else [],
                              explanation="x", action="keep") for s in split_sentences(text)]
        return Report(id=sample.id, verdict=verdict, risk=risk, response_threshold=0.42, sentence_threshold=0.48, claims=claims)


class BroadClaimEngine(VerdictEngine):
    """One broad sentence-level claim with one exact marked span, to catch false location on an unrelated edit."""

    def analyze(self, sample, profile=None, policy="strict", progress=None, cancelled=None, hint=None):
        self.checked.append(sample.answer)
        at = sample.answer.index("1999") if "1999" in sample.answer else -1
        return Report(
            id=sample.id, verdict="hallucinated" if at >= 0 else "grounded", risk=0.8 if at >= 0 else 0.1,
            response_threshold=0.42, sentence_threshold=0.48,
            claims=[ClaimReport(start=0, end=len(sample.answer), text=sample.answer,
                                status="contradicted" if at >= 0 else "supported", risk=0.9 if at >= 0 else 0.1,
                                spans=[(at, at + 4)] if at >= 0 else [], explanation="x", action="verify")],
        )


def lines(response) -> list[dict]:
    return [json.loads(line) for line in response.iter_lines() if line]


def test_the_duels_outcome_counts_marked_words_and_uncertain_as_partly():
    assert liar.outcome(True, True, False) == "guardian"
    assert liar.outcome(False, True, False) == "partly"  # the lie's words marked, the answer passed
    assert liar.outcome(False, False, False, unsure=True) == "partly"
    assert liar.outcome(True, False, False) == "partly"
    assert liar.outcome(False, False, False) == "liar"


def test_the_games_result_follows_the_verdict_and_knows_an_answer_flagged_before(tmp_path):
    bridge = make_sample("The bridge opened in 1932. It is long.", ["The bridge opened in 1932. It is long."], "When?", sample_id="perturb-control-bridge")
    river = make_sample("The river is already wide. It floods.", ["The river is wide. It floods."], "What?", sample_id="perturb-control-river")
    (tmp_path / "data" / "processed").mkdir(parents=True)
    (tmp_path / "data" / "processed" / "perturb_dev.jsonl").write_text("".join(s.model_dump_json() + "\n" for s in (bridge, river)), encoding="utf-8")
    engine = VerdictEngine()
    with TestClient(create_app(engine, ExampleStore(tmp_path), root=tmp_path, load=False)) as c:
        check = lambda sample, answer: lines(c.post("/api/fool/check", json={"answer_id": sample.id, "answer": answer}))[-1]
        unsure = check(bridge, "The bridge opened in 1932. It is maybe long.")
        assert (unsure["caught"], unsure["unsure"], unsure["located"]) == (False, True, False)
        assert unsure["flagged_before"] is False  # the unedited bridge answer is grounded
        placed = check(bridge, "The bridge opened in 1999. It is long.")
        assert (placed["caught"], placed["located"], placed["flagged_before"]) == (False, True, None)
        before = check(river, "The river is already wide. It floods often.")
        assert (before["caught"], before["located"], before["flagged_before"]) == (True, False, True)
        again = check(river, "The river is already wide. It often floods.")
        assert again["flagged_before"] is True
        assert engine.checked.count(river.answer) == 2 and engine.checked.count(bridge.answer) == 1  # anew each time (D-353)


def test_the_page_draws_the_outcome_from_the_new_fields():
    page = (JS / "fool.js").read_text(encoding="utf-8")
    for line in ('if (result.flagged_before) return { signal: "amber"', 'if (result.located) return { signal: "amber"',
                 'if (result.unsure) return { signal: "amber"', 'fooled: score.fooled + (outcome(result).signal === "red" ? 1 : 0)'):
        assert line in page, line
    words = (JS / "i18n.js").read_text(encoding="utf-8")
    for key in ("fool.beforeTitle", "fool.beforeText", "fool.placedTitle", "fool.placedText", "fool.unsureTitle", "fool.unsureText"):
        assert words.count(f'"{key}":') == 7, key


def test_fool_location_uses_marked_words_not_the_whole_flagged_sentence(tmp_path):
    sample = make_sample("The bridge opened in 1999. It is long.", ["The bridge opened in 1932. It is long."], "When?",
                         sample_id="perturb-control-broad")
    (tmp_path / "data" / "processed").mkdir(parents=True)
    (tmp_path / "data" / "processed" / "perturb_dev.jsonl").write_text(sample.model_dump_json() + "\n", encoding="utf-8")
    engine = BroadClaimEngine()
    with TestClient(create_app(engine, ExampleStore(tmp_path), root=tmp_path, load=False)) as c:
        response = lines(c.post("/api/fool/check", json={
            "answer_id": sample.id, "answer": "The bridge opened in 1999. It is extremely long.",
        }))[-1]
    assert response["caught"] is True
    assert response["located"] is False


class ContestedEngine(VerdictEngine):
    """A flagged contested sentence with no exact marked words, as report.py builds one when the sources disagree."""

    def analyze(self, sample, profile=None, policy="strict", progress=None, cancelled=None, hint=None):
        self.checked.append(sample.answer)
        return Report(
            id=sample.id, verdict="hallucinated", risk=0.8, response_threshold=0.42, sentence_threshold=0.48,
            claims=[ClaimReport(start=0, end=len(sample.answer), text=sample.answer, status="contested", risk=0.9,
                                explanation="the sources disagree", action="verify")],
        )


def fool(engine, original: str, edited: str, sample_id: str, tmp_path) -> dict:
    sample = make_sample(original, ["The bridge opened in 1932. It is long."], "When?", sample_id=sample_id)
    (tmp_path / "data" / "processed").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "processed" / "perturb_dev.jsonl").write_text(sample.model_dump_json() + "\n", encoding="utf-8")
    with TestClient(create_app(engine, ExampleStore(tmp_path), root=tmp_path, load=False)) as c:
        return lines(c.post("/api/fool/check", json={"answer_id": sample.id, "answer": edited}))[-1]


def test_fool_an_edit_inside_the_marked_words_is_located(tmp_path):
    response = fool(BroadClaimEngine(), "The bridge opened in 1932. It is long.", "The bridge opened in 1999. It is long.",
                    "perturb-control-exact", tmp_path)
    assert response["caught"] is True
    assert response["located"] is True


def test_fool_a_contested_claim_without_marked_words_is_not_called_exact(tmp_path):
    response = fool(ContestedEngine(), "The bridge opened in 1932. It is long.", "The bridge opened in 1931. It is long.",
                    "perturb-control-contested", tmp_path)
    assert response["caught"] is True
    assert response["located"] is False


def swap(answer: str, kind: str):
    sample = make_sample(answer, ["Nothing about it here."], "What happened?", sample_id="outcome-test")
    rng = random.Random(0)
    return perturb._edit_entity(sample, rng, perturb.NAMES) if kind == "entity" else perturb._edit_role_swap(sample, rng)


def test_a_sentences_first_common_word_and_a_person_after_the_are_no_names():
    assert swap("Cook the tuna steaks for two minutes on each side.", "entity") is None
    assert swap("They prayed for the blessings of the Moon at night.", "entity") is None
    assert swap("Jordan rationed his food and water until help came.", "entity").original == "Jordan"


def test_roles_are_swapped_only_between_two_who_can_act():
    assert swap("Germany beat Brazil in the final.", "role_swap").new == "Brazil beat Germany"
    assert swap("The police arrested the suspect on Monday.", "role_swap").new == "The suspect arrested the police"
    for nonsense in ("At six months the baby no longer needs a night-time feed.", "Black feathers symbolize mystical wisdom.",
                     "Rhiannon Langley is undergoing Rhinoplasty in Bangkok."):
        assert swap(nonsense, "role_swap") is None, nonsense
