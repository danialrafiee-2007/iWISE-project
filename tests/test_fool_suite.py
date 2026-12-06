"""D-321: Fool the Guardian's cards show the suite as today's Guardian checks it (scripts/fool_suite_live.py), and the
October 2026 measure of a four-signal model only when that file is missing."""

import json

from truth_guardian.web.metrics import SUITE, SUITE_BEFORE, model_card


def suite(detected: float, version: str | None) -> dict:
    edit = {"n": 10, "detected": detected, "auroc_vs_controls": 0.8, "located": 0.5, "cautioned": 0.1}
    return {"control_false_alarm_rate": 0.1, "by_edit": {"number": edit}, **({"model_version": version, "measured": "2026-12-06"} if version else {})}


def test_the_cards_read_todays_guardian_and_fall_back_to_the_october_measure(tmp_path):
    results = tmp_path / "eval" / "results"
    results.mkdir(parents=True)
    (results / SUITE_BEFORE).write_text(json.dumps(suite(0.79, None)), encoding="utf-8")
    before = model_card(tmp_path)["fool_the_guardian"]
    assert before["edits"]["number"]["detected"] == 0.79 and before["model_version"] is None
    (results / SUITE).write_text(json.dumps(suite(0.95, "today-1")), encoding="utf-8")
    today = model_card(tmp_path)["fool_the_guardian"]
    assert today["edits"]["number"]["detected"] == 0.95 and today["model_version"] == "today-1" and today["measured"] == "2026-12-06"
    assert "fool_the_guardian" not in model_card(tmp_path / "none")
