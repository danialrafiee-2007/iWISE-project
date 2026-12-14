"""D-247: the Progress tab reads the models' measured steps live (web/progress.py, /api/progress)."""

import json
import re
from pathlib import Path

from truth_guardian.web.progress import progress

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"


def _project(tmp: Path, versions: list[tuple[str, str, float, float]]) -> Path:
    (tmp / "eval" / "results").mkdir(parents=True)
    history = {
        "start": "2026-10-21",
        "versions": {"v1": {"d": "D-001"}},
        "lines": [
            {"id": "guardian", "source": "fusion", "field": "auroc", "baseline": 0.6, "better": "higher"},
            {"id": "calibration", "source": "fusion", "field": "ece", "better": "lower"},
            {"id": "p2", "model": "TG2", "better": "higher", "steps": [{"date": "2026-11-28", "d": "D-230", "before": 0.788, "after": 0.885}]},
        ],
    }
    (tmp / "eval" / "results" / "progress.json").write_text(json.dumps(history), encoding="utf-8")
    for name, created, auroc, ece in versions:
        folder = tmp / "models" / "fusion" / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps({"version": name, "created": created, "dev": {"auroc": auroc, "ece": ece}}), encoding="utf-8")
    return tmp


def test_every_fusion_version_is_a_step_and_a_new_one_shows_by_itself(tmp_path):
    root = _project(tmp_path, [("v1", "2026-10-22T08:00:00+00:00", 0.845, 0.033)])
    first = progress(root)
    guardian = next(line for line in first["lines"] if line["id"] == "guardian")
    assert [(s["d"], s["before"], s["after"]) for s in guardian["steps"]] == [("D-001", 0.6, 0.845)]
    folder = root / "models" / "fusion" / "v2"
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"version": "v2", "created": "2026-11-28T09:00:00+00:00", "dev": {"auroc": 0.904, "ece": 0.025}}))
    later = progress(root)
    guardian = next(line for line in later["lines"] if line["id"] == "guardian")
    calibration = next(line for line in later["lines"] if line["id"] == "calibration")
    assert [s["after"] for s in guardian["steps"]] == [0.845, 0.904] and guardian["steps"][1]["before"] == 0.845
    assert [s["after"] for s in calibration["steps"]] == [0.033, 0.025] and calibration["steps"][0]["before"] is None
    assert later["last"] == {"date": "2026-11-28T09:00:00+00:00", "model": "TG_FUSION"}


def test_the_last_training_comes_from_the_models_own_manifests(tmp_path):
    root = _project(tmp_path, [("v1", "2026-10-22T08:00:00+00:00", 0.845, 0.033)])
    folder = root / "models" / "detector" / "persian"
    folder.mkdir(parents=True)
    (folder / "p2_manifest.json").write_text(json.dumps({"built": "2026-11-28T01:28:28+00:00"}))
    found = progress(root)
    assert found["built"] == {"TG2": "2026-11-28T01:28:28+00:00"} and found["last"]["model"] == "TG2"
    (root / "models" / "p6").mkdir()  # a model trained a second time (TG6, D-390) gives that day
    (root / "models" / "p6" / "p6_manifest.json").write_text(json.dumps({"built": "2026-11-28T12:22:41+00:00", "round_two": {"built": "2026-12-12T20:06:30+00:00"}}))
    found = progress(root)
    assert found["built"]["TG6"] == "2026-12-12T20:06:30+00:00" and found["last"]["model"] == "TG6"
    (root / "models" / "p3").mkdir()  # and TG3, whose training in the project is its third try (D-408)
    (root / "models" / "p3" / "p3_manifest.json").write_text(json.dumps({"built": "2026-11-27T13:07:45+00:00", "round_three": {"built": "2026-12-14T06:00:00+00:00"}}))
    found = progress(root)
    assert found["built"]["TG3"] == "2026-12-14T06:00:00+00:00" and found["last"]["model"] == "TG3"


def test_the_project_history_and_the_tab():
    found = progress(ROOT)
    ids = [line["id"] for line in found["lines"]]
    assert ids[:2] == ["guardian", "calibration"] and {"test", "p1", "p2", "p5", "p6", "p7", "m1", "m2"} <= set(ids)
    for line in found["lines"]:
        for step in line["steps"]:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", step["date"]) and isinstance(step["after"], float), (line["id"], step)
    page = (HTML / "index.html").read_text(encoding="utf-8")
    assert 'id="tab-progress"' in page and 'id="panel-progress"' in page and 'src="/js/progress.js' in page
    script = (HTML / "js" / "progress.js").read_text(encoding="utf-8")
    assert '"/api/progress"' in script and "REFRESH = 30000" in script
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    keys = set(re.findall(r'"(html\.pg\.[\w.]+)"', script + json.dumps(found)))
    assert keys and all(strings.count(f'"{key}"') == 7 for key in keys), [k for k in keys if strings.count(f'"{k}"') != 7]


def test_the_list_keeps_its_place_and_brings_a_chosen_model_up():
    """D-336: drawn again (a click, a new read, another language), the list stays where it was, and a model chosen in it
    moves up to the list's top instead of falling out of sight; a day's name the plot's edge would cut is left out."""
    script = (HTML / "js" / "progress.js").read_text(encoding="utf-8")
    assert "market.scrollTop = keep" in script and "draw(); lift();" in script
    assert 'querySelectorAll("text.pg-xl.day")' in script


def test_every_measured_name_of_the_map_has_its_line(tmp_path):
    """D-309: each TG name the Architecture map gives a measure has its line, with the measures taken with a step and
    what changed at it; a model with no manifest of its own (TG_PROFILES) gives the day it was fitted, the tracer and the
    multilingual fusion the day their version in use was made."""
    found = progress(ROOT)
    tags = {part.strip() for line in found["lines"] for part in line["tag"].split("·")}
    data = (HTML / "js" / "arch-data.js").read_text(encoding="utf-8")
    named = set(re.findall(r'tag: "(TG[\w]*)"', data)) | set(re.findall(r'model: "(TG[\w]*)"', data))
    assert named - tags == {"TG_CLAIMMAP"}, named - tags  # it draws the report: nothing to measure
    lines = {line["id"]: line for line in found["lines"]}
    assert [a["after"] for a in lines["multi"]["steps"][0]["also"]] == [0.844, 0.814, 0.77]
    assert lines["p5"]["steps"][-1]["note"] == "html.pg.note.offline"
    # D-336: TG5 is offline only, as the owner ruled (D-273): its line holds its offline readers, so it no longer drops
    # from the removed online Nemotron's 0.721, and no line is left for that online reader.
    p5 = lines["p5"]["steps"]
    assert [s["after"] for s in p5] == [0.526, 0.647] and p5[-1]["before"] == p5[0]["after"]
    assert not [s for line in found["lines"] for s in line["steps"] if s["d"] == "D-248"]
    assert next(s for s in lines["guardian"]["steps"] if s["d"] == "D-231")["note"] == "html.pg.note.rebuilt"
    assert found["built"]["TG_PROFILES"] == "2026-12-14"  # fitted again with TG3's second training (D-408), the same day
    assert found["last"]["model"] == ("TG3" if found["built"].get("TG3", "") > "2026-12-14" else "TG_PROFILES")
    root = _project(tmp_path, [("v1", "2026-10-22T08:00:00+00:00", 0.845, 0.033)])
    folder = root / "models" / "tracer" / "t1"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"version": "t1", "created": "2026-10-22T08:30:40+00:00"}))
    (root / "models" / "tracer" / "LATEST").write_text("t1\n")
    assert progress(root)["built"] == {"TG_TRACER": "2026-10-22T08:30:40+00:00"}
