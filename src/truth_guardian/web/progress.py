"""The models' measured progress from the first day to the last training (D-247), for the Model performance page's
Progress tab (/api/progress).

Read again at every request, so a newer measure shows without anyone editing the page: every fusion model version in
models/fusion (its date and its RAGTruth dev AUROC and calibration error, from its manifest), the date each trained model
was built (the manifest in its folder, when it is installed here), and the measured steps of the other models from
eval/results/progress.json (each with its date, its decision row and its value before and after). Only measured values:
nothing is filled in between two measures.
"""

import json
from pathlib import Path

HISTORY = Path("eval") / "results" / "progress.json"
# Where each trained model keeps the manifest written when it was built.
MANIFESTS = {
    "TG1": "models/detector/modernbert/p1_manifest.json",
    "TG2": "models/detector/persian/p2_manifest.json",
    "TG3": "models/p3/p3_manifest.json",
    "TG4": "models/p4/p4_manifest.json",
    "TG6": "models/p6/p6_manifest.json",
    "TG7": "models/p7/p7_manifest.json",
    "TG_AUDIO": "models/m1/whisper-turbo-tg-ct2/m1_manifest.json",
    "TG_IMAGE": "models/m2/m2_gguf_manifest.json",
}
# Models kept in versions, the one in use named by LATEST, whose manifest says when it was made (D-309).
VERSIONED = {
    "TG_TRACER": "models/tracer",
    "TG_FUSION_MULTI": "models/fusion-multilingual",
}


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def fusion_versions(root: Path) -> list[dict]:
    """Every fusion model version here with a dev measure, oldest first."""
    found = []
    for path in (root / "models" / "fusion").glob("*/manifest.json"):
        data = _read(path) or {}
        dev = data.get("dev") or {}
        if dev.get("auroc") is None or not data.get("created"):
            continue
        found.append({
            "version": data.get("version", path.parent.name),
            "date": data["created"],
            "signals": list(data.get("signals", {})),
            "auroc": round(dev["auroc"], 4),
            "ece": None if dev.get("ece") is None else round(dev["ece"], 4),
        })
    return sorted(found, key=lambda v: v["date"])


def built(root: Path) -> dict[str, str]:
    """When each trained model installed here was built (UTC, ISO 8601)."""
    found = {}
    for tag, rel in MANIFESTS.items():
        told = _read(root / rel) or {}
        date = (told.get("round_three") or told.get("round_two") or {}).get("built") or told.get("built")  # TG3 (D-408), TG6 (D-390)
        if date:
            found[tag] = date
    for tag, rel in VERSIONED.items():
        try:
            version = (root / rel / "LATEST").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        date = (_read(root / rel / version / "manifest.json") or {}).get("created")
        if version and date:
            found[tag] = date
    return found


def progress(root: Path) -> dict:
    history = _read(root / HISTORY) or {"lines": []}
    versions = fusion_versions(root)
    names = history.get("versions", {})
    lines = []
    for line in history.get("lines", []):
        steps = list(line.get("steps", []))
        if line.get("source") == "fusion":
            field, before, steps = line.get("field", "auroc"), line.get("baseline"), []
            for v in versions:
                if v[field] is None:
                    continue
                info = names.get(v["version"], {})
                steps.append({"date": v["date"][:10], "d": info.get("d"), "with": info.get("with"), "version": v["version"],
                              "before": before, "after": v[field], **({"note": info["notes"][field]} if field in info.get("notes", {}) else {})})
                before = v[field]
        lines.append({**{k: v for k, v in line.items() if k != "steps"}, "steps": steps})
    when = built(root)
    # A model with no manifest of its own (TG_PROFILES' thresholds) says in the history the day it was fitted.
    for line in lines:
        if line.get("model") and line.get("built") and line["model"] not in when:
            when[line["model"]] = line["built"]
    stamps = [(v["date"], "TG_FUSION") for v in versions] + [(date, tag) for tag, date in when.items()]
    last = max(stamps) if stamps else None
    return {
        "start": history.get("start"),
        "lines": lines,
        "built": when,
        "last": {"date": last[0], "model": last[1]} if last else None,
    }
