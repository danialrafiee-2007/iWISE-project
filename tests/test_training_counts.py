"""How much each model learned from (D-406): NOTICE, the About page, the Architecture map and the README say one number,
and it is the one the model's own training record holds."""

import json
from pathlib import Path

import pytest

from truth_guardian.web import credits

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"

# Each model: the number, its folder's record and the fields that give it (None where the record does not keep it).
COUNTS = {
    "TG1": ("41,455", "models/detector/modernbert/p1_manifest.json", lambda m: m["train_examples"]),
    "TG2": ("186,815", "models/detector/persian/p2_manifest.json", None),
    "TG3": ("214,427", "models/p3/p3_manifest.json", lambda m: m.get("round_three", {}).get("data", {}).get("rows")),
    "TG4": ("13,448", "models/p4/p4_manifest.json", lambda m: m["train_answers"]),
    "TG6": ("260,001", "models/p6/p6_manifest.json", lambda m: m["round_two"]["data"]["rows"]),
    "TG7": ("23,301", "models/p7/p7_manifest.json", None),
    "TG_AUDIO": ("19,604", "models/m1/whisper-turbo-tg-ct2/m1_manifest.json", lambda m: m["train_recordings"]),
    # The training ended with its time: the steps it took, of the 21,158 examples made.
    "TG_IMAGE": ("12,784", "models/m2/m2_train_manifest.json", lambda m: m["steps"] * m["micro"] * m["accumulate"]),
    "TG_FUSION": ("13,448", "models/fusion/LATEST", lambda m: m["train"]["samples"]),
    "TG_FUSION_MULTI": ("4,427", "models/fusion-multilingual/LATEST", lambda m: m["train"]["samples"]),
    "TG_TRACER": ("231", "models/tracer/LATEST", lambda m: m["train"]["trajectories"]),
}


@pytest.mark.parametrize("name", COUNTS)
def test_one_number_everywhere(name):
    number = COUNTS[name][0]
    told = credits._told(credits.notice(ROOT), name)["learned"]
    assert told.startswith(number), told  # the About page's list of models reads it from NOTICE
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    lines = [line for line in data.splitlines() if f'tag: "{name}", kind: "trained"' in line]
    assert any(number in line for line in lines), name
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    row = next(line for line in readme.splitlines() if line.startswith(f"| {name} |"))
    assert row.split("|")[4].strip().startswith(number), row


@pytest.mark.parametrize("name", COUNTS)
def test_it_is_the_training_records_own(name):
    number, path, read = COUNTS[name]
    path = ROOT / path
    if not path.exists():
        pytest.skip("the model is not on this computer")
    if path.name == "LATEST":
        path = path.parent / path.read_text(encoding="utf-8").strip() / "manifest.json"
    if read is None:
        pytest.skip("its record does not keep the number: D-230 and D-233 hold it")
    told = read(json.loads(path.read_text(encoding="utf-8")))
    if told is None:
        pytest.skip("the weights on this computer are the ones before its last training")
    assert f"{told:,}" == number


def test_the_about_page_shows_it_in_its_own_language():
    rows = {r["key"]: r for r in credits.about_models(ROOT, [])["rows"]}
    assert rows["fusion"]["learned"].startswith("13,448 answers") and rows["claimmap"]["learned"] is None
    page = (HTML / "js" / "credits.js").read_text(encoding="utf-8")
    assert "r.learned" in page and "html.ab.learned" in page
    assert (HTML / "js" / "i18n.js").read_text(encoding="utf-8").count('"html.ab.learned":') == 7
    assert "~22,000" not in page + (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")


def test_a_model_the_team_did_not_train_claims_no_number():
    assert credits._told(credits.notice(ROOT), "TG5")["learned"] is None
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert next(line for line in readme.splitlines() if line.startswith("| TG5 |")).split("|")[4].strip() == "not trained"
