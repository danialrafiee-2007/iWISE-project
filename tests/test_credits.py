"""The About page's sources and licences and its models (D-276): read from docs/CREDITS.md, LICENSE, NOTICE and
web/lineup.py, so the page cannot fall behind the project."""

from pathlib import Path
from types import SimpleNamespace

from truth_guardian.web import credits

ROOT = Path(__file__).resolve().parents[1]
STRINGS = (ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js" / "i18n.js").read_text(encoding="utf-8")


def test_every_table_of_credits_md_comes_with_its_heading_name_licence_and_link():
    found = credits.credits(ROOT)
    groups = {g["key"]: g for g in found["groups"]}
    assert {"data", "models", "libraries", "online"} <= set(groups)
    for g in found["groups"]:
        assert STRINGS.count(f'"html.cr.g.{g["key"]}"') == 7, g["key"]  # each heading is named in the seven languages
        for row in g["rows"]:
            assert row["name"] and row["licence"], row
            assert row["url"] is None or row["url"].startswith(("https://", "http://")), row
    assert any(r["name"] == "RAGTruth" and r["url"] == "https://github.com/ParticleMedia/RAGTruth" and r["licence"] == "MIT"
               for r in groups["data"]["rows"])
    assert all(r["use"] is None for r in groups["libraries"]["rows"])  # CREDITS.md gives libraries no use column
    assert any(r["name"].startswith("fastapi ") for r in groups["libraries"]["rows"])  # their version beside the name
    assert found["ai_usage"].startswith("https://github.com/") and found["ai_usage"].endswith("/docs/AI_USAGE.md")


def test_the_projects_own_licence_is_licenses_opening_paragraph(tmp_path):
    told = credits.licence(ROOT)
    assert told and "16 February 2027" in told["summary"] and "Apache" in told["summary"]
    assert credits.licence(tmp_path) is None  # no LICENSE, no line


def test_a_table_without_a_heading_row_is_read_with_its_own_header(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "CREDITS.md").write_text(
        "# Credits\n\n## Models\n\n| Resource | Link | License | Use |\n|---|---|---|---|\n"
        "| A | https://a.example/x | MIT | `reads` things |\n\nA note between tables.\n\n"
        "| Library | Version | License |\n|---|---|---|\n| b | 1.0 | BSD |\n\n## Free online services\n\n"
        "| Service | Link | Terms | Use |\n|---|---|---|---|\n| Sites | a.ir, b.ir | each site's own | reads |\n",
        encoding="utf-8")
    groups = {g["key"]: g["rows"] for g in credits.credits(tmp_path)["groups"]}
    assert groups["models"] == [
        {"name": "A", "url": "https://a.example/x", "where": None, "licence": "MIT", "use": "reads things"},
        {"name": "b 1.0", "url": None, "where": None, "licence": "BSD", "use": None},
    ]
    assert groups["online"][0]["where"] == "a.ir, b.ir" and groups["online"][0]["url"] is None


def test_every_model_the_app_runs_has_its_row_and_notices_words_for_the_teams_own():
    from truth_guardian.web import lineup

    parts = lineup.parts()
    assert not [p.name for p in parts if not credits.matched(p.name)], "a model of web/lineup.py has no row on the About page"
    # Every name lineup.py can give a model, here or on a computer that lacks some of them.
    for name in ("TG1 exact-word detector (ModernBERT, trained on Kaggle)", "TG_WORDS_LITE exact-word detector (MiniLM, used when TG1 is missing)",
                 "sound reader: x", "text in images: x", "image model: x"):
        assert credits.matched(name), name
    rows = {r["key"]: r for r in credits.about_models(ROOT, parts)["rows"]}
    # By their TG names (D-278); TG1 or, on a computer without it, TG_WORDS_LITE in its place, which is listed anyway.
    for key in ("words_lite", "p2", "p3", "p4", "p6", "p7", "m1", "m2", "fusion", "fusion_multi", "tracer", "profiles"):
        assert rows[key]["team"], key
    for key in ("retrieve", "nli", "hhem", "entities", "multi"):
        assert not rows[key]["team"], key
    for r in rows.values():
        assert STRINGS.count(f'"html.role.{r["role"]}"') == 7, r["role"]
    # NOTICE's base model and measured improvement, where NOTICE names the model (D-275).
    if (ROOT / "NOTICE").exists():
        if "p1" in rows:  # TG1's files here
            assert rows["p1"]["model"] == "TG1" and rows["p1"]["base"].startswith("ModernBERT-base") and "0.581" in rows["p1"]["improved"]
        assert rows["words_lite"]["model"] == "TG_WORDS_LITE" and rows["words_lite"]["base"].startswith("all-MiniLM-L6-v2")
        assert rows["p2"]["base"].startswith("mDeBERTa-v3-base") and "0.885" in rows["p2"]["improved"]
        assert rows["p7"]["model"] == "TG7" and rows["p7"]["base"] == "TG4"
        assert "BY-SA" in rows["p6"]["note"] and "non-commercial" in rows["m2"]["note"]
        assert rows["fusion"]["base"] is None and "0.906" in rows["fusion"]["improved"]
        assert rows["fusion"]["model"] == "TG_FUSION" and "0.849" in rows["fusion_multi"]["improved"]
        assert rows["tracer"]["model"] == "TG_TRACER" and "0.562" in rows["tracer"]["improved"]
        # As the Architecture map's list says them (D-297): the locked measure with its date, TG_IMAGE's two sentences.
        assert "0.534" in rows["tracer"]["improved"] and "first two sentences" in rows["m2"]["improved"]
        assert "0.406" in rows["words_lite"]["improved"] and "0.940" in rows["p7"]["improved"]
    # The team's code with a TG name (NOTICE's features) listed as the map lists it, as code, under the project's licence.
    for key, name in (("claimmap", "TG_CLAIMMAP"), ("calc", "TG_CALC"), ("liar", "TG_LIAR")):
        assert rows[key]["model"] == name and rows[key]["team"] and rows[key]["code"] and rows[key]["present"], key
        assert rows[key]["licence"].startswith("Apache-2.0") and rows[key]["base"] is None, key
    # The licence from 16 February 2027: the team's by MODEL_LICENSES.md, the others' by CREDITS.md (D-274, D-275).
    if (ROOT / "docs" / "MODEL_LICENSES.md").exists():
        assert rows["p1"]["licence"].startswith("Apache-2.0") and rows["p6"]["licence"].startswith("CC BY-SA 4.0")
        assert rows["p3"]["licence"].startswith("CC BY-SA 4.0") and "BY-SA" in rows["p3"]["note"]  # D-409
        assert rows["m2"]["licence"].startswith("non-commercial")
    assert rows["nli"]["licence"] == "Apache-2.0" and rows["entities"]["licence"] == "MIT"
    assert STRINGS.count('"html.ab.p5why"') == 7


def test_p5s_offline_reader_tells_why_it_came_and_its_measure_from_the_agent_api(tmp_path):
    measured = {"set": "AgentHallu dev", "runs": 231, "auroc": 0.647, "ci95": [0.571, 0.717], "tracer": 0.562}
    assert credits.p5_reader(tmp_path, measured) is None  # no reader's file here, no row
    (tmp_path / "models" / "p5-agent-judge").mkdir(parents=True)
    (tmp_path / "models" / "p5-agent-judge" / "reader.gguf").write_bytes(b"")
    assert credits.p5_reader(tmp_path, measured)["improved"] == (
        "offline detection, AUROC on AgentHallu dev (231 runs): 0.562 (TG_TRACER) → 0.647 (95% CI 0.571–0.717)")
    assert credits.p5_reader(tmp_path, {})["improved"] is None
    locked = {"runs": 462, "auroc": 0.666, "ci95": [0.613, 0.719], "tracer": 0.534}  # its one locked run (D-381)
    assert credits.p5_reader(tmp_path, measured, locked)["improved"] == (
        "offline detection, AUROC on AgentHallu dev (231 runs): 0.562 (TG_TRACER) → 0.647 (95% CI 0.571–0.717); once on the "
        "locked AgentHallu test (462 runs): 0.534 (TG_TRACER) → 0.666 (95% CI 0.613–0.719)")
    assert "locked AgentHallu test (462 runs): 0.534 (TG_TRACER) → 0.666" in credits.p5_reader(tmp_path)["improved"]
    # Named as NOTICE names the team's work on it, with the reader beside the name; never "trained by the team".
    row = lambda: next(r for r in credits.about_models(tmp_path, [])["rows"] if r["key"] == "p5")
    assert row()["model"].startswith("Qwen3.6-35B-A3B") and not row()["team"]
    (tmp_path / "NOTICE").write_text(
        "Truth Guardian\n\nTG5, agent runs (the team's work on a model used as it is)\n"
        "  reads a whole agent run with Qwen3.6-35B-A3B, used as it is\n  the team's work: the model and its data synced\n",
        encoding="utf-8")
    assert row()["model"] == "TG5" and not row()["team"] and row()["why"] == "p5"
    assert row()["note"] == "the team's work on a model used as it is: Qwen3.6-35B-A3B (GGUF IQ2_M, bartowski)"


def test_the_rows_join_one_role_follow_the_order_and_mark_what_is_missing(tmp_path):
    parts = [SimpleNamespace(name="other languages: entailment (x)", present=True),
             SimpleNamespace(name="other languages: retrieval (y)", present=False),
             SimpleNamespace(name="TG1 exact-word detector (z)", present=True),
             SimpleNamespace(name="text in images: Tesseract 5", present=True)]
    rows = credits.about_models(tmp_path, parts)["rows"]
    assert [r["key"] for r in rows] == ["p1", "words_lite", "fusion", "fusion_multi", "tracer", "profiles", "claimmap", "calc", "liar",
                                        "multi", "ocr"]
    by = {r["key"]: r for r in rows}
    assert by["multi"]["model"] == "mDeBERTa-v3-base-mnli-xnli + multilingual-e5-small" and by["multi"]["present"] is False
    assert by["ocr"]["model"] == "Tesseract 5"
    assert by["fusion"]["present"] is False and by["fusion"]["base"] is None  # no models/fusion here, no NOTICE
    assert not by["words_lite"]["present"] and not by["profiles"]["present"]  # TG_WORDS_LITE and TG_PROFILES listed though absent
    assert "p5" not in [r["key"] for r in rows]  # P5's reader only when its file is here
    (tmp_path / "models" / "p5-agent-judge").mkdir(parents=True)
    (tmp_path / "models" / "p5-agent-judge" / "judge.gguf").write_bytes(b"")
    assert "p5" in [r["key"] for r in credits.about_models(tmp_path, parts)["rows"]]
