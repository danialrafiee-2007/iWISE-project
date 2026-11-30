"""Readiness check for running the web app offline: what is present, what is missing, and how to get it.

Nothing here touches the network; Hugging Face models are looked up in the local cache only.
"""

import sys
from pathlib import Path
from typing import NamedTuple

from truth_guardian import models
from truth_guardian.polarity import NLTK_DATA
from truth_guardian.rag.library import FOLDER
from truth_guardian.web import lineup
from truth_guardian.web.app import STATIC

SETUP = (
    "run TruthGuardian.bat setup once with internet"
    if sys.platform == "win32"
    else "run python -m truth_guardian.web --prepare once with internet (in Docker: rebuild the image, docker compose build)"
)


class Item(NamedTuple):
    name: str
    ok: bool
    required: bool
    hint: str
    model: bool = False  # listed under "Models": one line per model the app loads (lineup.py, D-236)


def _trained(root: Path, kind: str) -> bool:
    latest = root / "models" / kind / "LATEST"
    return latest.exists() and (root / "models" / kind / latest.read_text(encoding="utf-8").strip() / "model.joblib").exists()


def _profiles(root: Path) -> bool:
    """A domain profile is fitted on one fusion model's scores (adapt.py), so it counts only for the model the app uses."""
    import json

    from truth_guardian import fusion

    try:
        version = fusion.usable_version(root / "models" / "fusion")
    except OSError:
        return False
    return any(json.loads(p.read_text(encoding="utf-8")).get("model_version") == version for p in (root / "models" / "profiles").glob("*.json"))


def _portable(root: Path) -> bool:
    """uv, Python, the package cache and the language models all live in runtime/, so a copy of the folder runs offline."""
    from huggingface_hub import constants

    runtime = (root / "runtime").resolve()
    return (
        (runtime / "uv" / "uv.exe").exists()
        and (runtime / "uv-cache").is_dir()
        and Path(sys.base_prefix).resolve().is_relative_to(runtime)
        and Path(constants.HF_HUB_CACHE).resolve().is_relative_to(runtime)
    )


def readiness(root: Path) -> list[Item]:
    """What the app needs, data and tools first, then every model it loads (lineup.py) in the order they load."""
    processed = root / "data" / "processed"
    return [
        Item("web front end", (STATIC / "index.html").exists(), True, "restore src/truth_guardian/web/static_html from the repository"),
        Item("WordNet", (NLTK_DATA / "corpora" / "wordnet").exists(), True, SETUP),
        Item("fast HHEM (ONNX export)", models.HHEM_ONNX.exists() and models.HHEM_ONNX.with_suffix(".json").exists() and models.HHEM_TOKENIZER.exists(),
             False, f"{SETUP} (about 35% faster per answer)"),
        Item("development data for the examples", (processed / "ragtruth_dev.jsonl").exists(), False, f"{SETUP} (without it only the written showcase examples appear)"),
        Item("Fool-the-Guardian answers", (processed / "perturb_dev.jsonl").exists(), False, f"{SETUP} (the game needs them)"),
        Item("TG-Agent trajectories", (processed / "tg_agent_dev.jsonl").exists(), False, f"{SETUP} (without them only the written agent example appears)"),
        Item("document library with the project's documents", (root / FOLDER / "library.sqlite").exists(), False, f"{SETUP} (without it questions about the project find nothing)"),
    ] + ([
        Item("portable folder (runtime)", _portable(root), False, f"{SETUP}; afterwards the whole folder runs offline on another Windows computer"),
    ] if sys.platform == "win32" else []) + [
        Item("trained fusion model and tracer", _trained(root, "fusion") and _trained(root, "tracer"), True, "restore models/fusion and models/tracer from the repository", True),
        Item("domain profiles", _profiles(root), False, "none was fitted for the fusion model in use: uv run python scripts/fit_profiles.py (without them the Domain profile menu is hidden)", True),
    ] + [Item(part.name, part.present, part.required, part.hint if sys.platform == "win32" else part.hint.replace(lineup.SETUP, SETUP), True)
         for part in lineup.parts()]


def report(root: Path) -> bool:
    """Print the checklist; True when everything required is present."""
    items = readiness(root)
    connected = [i for i in items if i.model]
    for heading, group in (("Data and tools", [i for i in items if not i.model]), (f"Models ({sum(i.ok for i in connected)} of {len(connected)} on this computer)", connected)):
        print(f"  {heading}")
        for item in group:
            mark = "ok  " if item.ok else ("MISS" if item.required else "warn")
            print(f"  [{mark}] {item.name}" + ("" if item.ok else f"  ->  {item.hint}"))
    ready = all(i.ok for i in items if i.required)
    print("  ready to run offline" if ready else "  not ready: fix the items marked MISS")
    return ready
