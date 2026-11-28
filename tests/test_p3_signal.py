"""D-229: the fusion model reads P3's signal (the NLI model fine-tuned on Kaggle into "is this sentence unsupported?");
without the P3 model on the computer the engine falls back to the model before it."""

import json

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
