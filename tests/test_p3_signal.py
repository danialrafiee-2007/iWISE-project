"""D-229: the fusion model reads P3's signal (the NLI model fine-tuned on Kaggle into "is this sentence unsupported?");
without the P3 model on the computer the engine falls back to the model before it."""

import json

import pytest

from truth_guardian import conformal, fusion, models, signals, triage
from truth_guardian.pipeline import make_sample
from truth_guardian.text import split_sentences
from truth_guardian.web.engine import ROOT

FUSION = ROOT / "models" / "fusion"


def test_the_latest_fusion_model_reads_p3_and_every_signal_it_reads_is_the_codes_own_version():
    latest = (FUSION / "LATEST").read_text(encoding="utf-8").strip()
    manifest = json.loads((FUSION / latest / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["signals"]["p3"] == signals.P3_VERSION == signals.SIGNALS["p3"][0]
    assert {s: v for s, v in manifest["signals"].items() if signals.SIGNALS[s][0] != v} == {}
    assert fusion.SIGNAL_KEYS["p3"] == ["p3_risk"]
    # its guarantee and triage lanes were made for this very model, on RAGTruth dev
    assert conformal.load(FUSION / latest, latest) is not None and triage.load(FUSION / latest, latest) is not None
    # the last model FALLBACK names (D-231: one per line, newest first) reads no P3
    fallback = (FUSION / "FALLBACK").read_text(encoding="utf-8").split()[-1]
    assert "p3" not in json.loads((FUSION / fallback / "manifest.json").read_text(encoding="utf-8"))["signals"]


def test_without_the_p3_model_the_engine_uses_the_model_before_it(tmp_path, monkeypatch):
    for version, sigs in (("new", ["lexical", "p3"]), ("old", ["lexical"])):
        (tmp_path / version).mkdir()
        (tmp_path / version / "manifest.json").write_text(json.dumps({"signals": {s: "v" for s in sigs}}), encoding="utf-8")
    (tmp_path / "LATEST").write_text("new", encoding="utf-8")
    (tmp_path / "FALLBACK").write_text("old", encoding="utf-8")
    monkeypatch.setattr(models, "p3_available", lambda: False)
    assert fusion.usable_version(tmp_path) == "old"
    monkeypatch.setattr(models, "p3_available", lambda: True)
    assert fusion.usable_version(tmp_path) == "new"
    (tmp_path / "FALLBACK").unlink()
    monkeypatch.setattr(models, "p3_available", lambda: False)
    assert fusion.usable_version(tmp_path) == "new"  # no fallback named: the latest, and loading it says what is missing


def test_the_p3_signal_scores_each_sentence_against_its_evidence(monkeypatch):
    seen = []

    def risk(pairs):
        seen.extend(pairs)
        return [0.9 if "2022" in h else 0.1 for _, h in pairs]

    monkeypatch.setattr(models, "p3_risk", risk)
    sample = make_sample("Anne Frank died in 2022. She kept a diary.", ["Anne Frank died in 1945. She kept a diary in hiding."])
    rows = signals.p3(sample, split_sentences(sample.answer))
    assert [r["p3_risk"] for r in rows] == [0.9, 0.1]
    assert [h for _, h in seen] == ["Anne Frank died in 2022.", "She kept a diary."] and all("1945" in p or "diary" in p for p, _ in seen)


def test_a_tg3_trained_again_is_read_on_the_scale_tg_fusion_learned_on(tmp_path, monkeypatch):
    # its manifest says which log-odds of its own stand for which of the old one's (D-408)
    scale = {"from": [-4.0, 0.0, 4.0], "to": [-2.0, 0.0, 6.0]}
    moved = models.on_scale([0.018, 0.5, 0.88, 0.982], scale)
    assert [round(v, 2) for v in moved] == [0.12, 0.5, 0.95, 1.0] and list(moved) == sorted(moved)
    assert list(models.on_scale([0.2, 0.9], None)) == [0.2, 0.9]  # the weights before it say nothing: their score as it is
    (tmp_path / "p3_manifest.json").write_text(json.dumps({"scale": scale}), encoding="utf-8")
    monkeypatch.setattr(models, "P3_MODEL", tmp_path)
    assert models.p3_scale() == scale
    (tmp_path / "p3_manifest.json").write_text("{}", encoding="utf-8")
    assert models.p3_scale() is None


def test_the_tg3_here_gives_a_name_said_of_the_wrong_thing_a_higher_risk():
    if not models.p3_available() or models.p3_scale() is None:
        pytest.skip("the TG3 of D-408 is not on this computer")
    source = "The stone bridge was designed by Karl Brandt. The tunnel beside it was designed by Elena Rossi."
    right, wrong = models.p3_risk([(source, "The stone bridge was designed by Karl Brandt."), (source, "The stone bridge was designed by Elena Rossi.")])
    assert right < 0.1 and wrong > 0.5


def test_tg3s_figures_are_the_measured_ones_wherever_they_are_told():
    told = json.loads((ROOT / "eval" / "results" / "tg3_round_three_20261214.json").read_text(encoding="utf-8"))
    kinds = told["new_kinds_by_tg3_itself"]["all"]
    before, after = (kinds["wrong_caught"][w] / kinds["pairs"] for w in (0, 1))
    assert (kinds["pairs"], *kinds["right_flagged"]) == (10_052, 26, 11)
    html = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"
    for path in (ROOT / "README.md", ROOT / "NOTICE", ROOT / "docs" / "MODEL_LICENSES.md", html / "credits.js", html / "arch-data.js"):
        text = path.read_text(encoding="utf-8")
        assert "10,052" in text and f"{before:.1%}" in text and f"{after:.1%}" in text, path
    lines = {line["id"]: line for line in json.loads((ROOT / "eval" / "results" / "progress.json").read_text(encoding="utf-8"))["lines"]}
    step = lines["p3kinds"]["steps"][-1]
    assert (step["before"], step["after"]) == (round(before, 3), round(after, 3))
    # the profiles' figures were measured again with it: the progress page, the README and the result file say the same
    profiles = json.loads((ROOT / "eval" / "results" / "profiles.json").read_text(encoding="utf-8"))["profiles"]
    row = next(line for line in (ROOT / "README.md").read_text(encoding="utf-8").splitlines() if line.startswith("| TG_PROFILES |"))
    for name in ("qa", "dialogue", "summary"):
        auroc = profiles[f"halueval-{name}"]["auroc"]
        assert f"{auroc['model']:.3f} → {auroc['profile']:.3f}" in row
    assert lines["profiles"]["steps"][-1]["after"] == round(profiles["halueval-qa"]["auroc"]["profile"], 3)
