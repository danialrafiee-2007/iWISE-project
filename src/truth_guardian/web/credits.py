"""What the About page tells of the project's sources, licences and models (D-276): /api/credits and /api/about/models.

Read again at every request from the project's own files, so the page holds no copy that can go stale:

- docs/CREDITS.md: every table under its heading (datasets, models, lexical resources, libraries, the web app's own
  resources, the free online services), each row as its name, its link, its licence and what the app uses it for;
- LICENSE: the project's own terms, its opening paragraph (D-274);
- the models the app runs: web/lineup.py's list (what this computer has and loads), TG_FUSION, TG_FUSION_MULTI and
  TG_TRACER named by their LATEST files, TG_WORDS_LITE and TG_PROFILES by their folders, and TG5's offline reader when
  its file is here, each with what it does; for the team's own models NOTICE's words (D-275), the model's TG name
  (D-278), the base model it started from and what its training improved,
  and their licence from 16 February 2027 by docs/MODEL_LICENSES.md; for the models used as they are, their licence
  from CREDITS.md's Models table; for TG5's offline reader (D-273) the measure the Agent page's API gives
  (rag/agentjudge.py MEASURED).

A model added to lineup.py without a row here is told by tests/test_credits.py, so the page's table cannot fall behind.
"""

import re
from pathlib import Path

URL = re.compile(r"https?://[^\s,;|)`]+")
REPOSITORY = "https://github.com/danialrafiee-2007/iWISE-project"  # used when README names no GitHub repository
# CREDITS.md's headings, by the word each begins with, to the page's group keys (html.cr.g.<key> names them).
GROUPS = {"datasets": "data", "models": "models", "lexical": "lexical", "libraries": "libraries", "web": "web", "free": "online"}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("`", "").replace("**", "")).strip()


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _column(header: list[str], *names: str) -> int | None:
    for i, cell in enumerate(header):
        if cell.lower() in names:
            return i
    return None


def credits(root: Path) -> dict:
    """CREDITS.md's tables, LICENSE's opening and where the AI tools used are listed, for the About page."""
    groups, group, header = [], None, None
    path = root / "docs" / "CREDITS.md"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for line in lines:
        if line.startswith("## "):
            title = _clean(line[3:])
            word = title.split()[0].lower() if title else ""
            group, header = {"key": GROUPS.get(word, re.sub(r"[^a-z]", "", word)), "title": title, "rows": []}, None
            groups.append(group)
        elif group is not None and line.lstrip().startswith("|"):
            cells = _cells(line)
            if header is None:
                header = [cell.lower() for cell in cells]
            elif not all(set(cell) <= set("-: ") for cell in cells):
                group["rows"].append(_row(header, cells))
        else:
            header = None  # a table ends with its last row; the next one has a header of its own
    return {
        "groups": [g for g in groups if g["rows"]],
        "licence": licence(root),
        "ai_usage": f"{repository(root)}/blob/main/docs/AI_USAGE.md",
    }


def _row(header: list[str], cells: list[str]) -> dict:
    cell = lambda i: cells[i] if i is not None and i < len(cells) else ""
    name = _clean(cell(0))
    version = _clean(cell(_column(header, "version")))
    link = cell(_column(header, "link"))
    urls = URL.findall(link) or URL.findall(cell(0))
    return {
        "name": f"{name} {version}".strip() if version and version != "-" else name,
        "url": urls[0] if urls else None,
        "where": _clean(link) if link and not urls else None,  # a link cell with no address (a list of sites, say)
        "licence": _clean(cell(_column(header, "license", "licence", "terms"))),
        "use": _clean(cell(_column(header, "planned use", "use", "used for"))) or None,
    }


def licence(root: Path) -> dict | None:
    """LICENSE's title and opening paragraph (the two periods of D-274), or None while the project has no LICENSE."""
    path = root / "LICENSE"
    if not path.exists():
        return None
    paragraphs = [_clean(p) for p in path.read_text(encoding="utf-8").split("\n\n") if p.strip()]
    opening = next((p for p in paragraphs[1:] if not p.lower().startswith("copyright")), "")
    return {"title": paragraphs[0] if paragraphs else "LICENSE", "summary": opening}


def repository(root: Path) -> str:
    readme = root / "README.md"
    found = re.search(r"https://github\.com/[\w.-]+/[\w.-]+", readme.read_text(encoding="utf-8")) if readme.exists() else None
    return found.group(0) if found else REPOSITORY


# ---- The models the app runs ----

# Each of web/lineup.py's models by the words its name begins with: the page's row key, what it does (html.role.<role>),
# and the model's name, NOTICE's TG name for the team's own (team=True, D-278) and the makers' for the models used as
# they are.
LINEUP = [
    ("TG1 exact-word detector", "p1", "words", "TG1", True),
    ("TG_WORDS_LITE exact-word detector", "words_lite", "wordsLite", "TG_WORDS_LITE", True),
    ("TG2 Persian check", "p2", "persian", "TG2", True),
    ("TG3 consistency model", "p3", "flips", "TG3", True),
    ("TG4 long-context detector", "p4", "long", "TG4", True),
    ("TG6 short-answer check", "p6", "short", "TG6", True),
    ("TG7 kind-of-error check", "p7", "type", "TG7", True),
    ("sound reader", "m1", "speech", "TG_AUDIO", True),
    ("image model", "m2", "vision", "TG_IMAGE", True),
    ("sentence encoder", "retrieve", "retrieve", "BM25 + all-MiniLM-L6-v2", False),
    ("NLI model", "nli", "nli", "nli-deberta-v3-base", False),
    ("HHEM consistency model", "hhem", "hhem", "HHEM-2.1-Open (Vectara) · ONNX", False),
    ("spaCy English model", "entities", "entities", "en_core_web_sm (spaCy)", False),
    ("other languages: retrieval", "multi", "multi", "multilingual-e5-small", False),
    ("other languages: entailment", "multi", "multi", "mDeBERTa-v3-base-mnli-xnli", False),
    ("text in images", "ocr", "ocr", "Tesseract", False),
]
# The models used as they are, by the names their rows of CREDITS.md's Models table begin with: their licence is read
# from there (TG5's reader's too), the same before and after 16 February 2027.
CREDIT = {"retrieve": ["all-MiniLM-L6-v2"], "nli": ["nli-deberta-v3-base"], "hhem": ["HHEM-2.1-Open"],
          "entities": ["en_core_web_sm"], "multi": ["multilingual-e5-small", "mDeBERTa-v3-base-mnli-xnli"],
          "ocr": ["tessdata_fast"], "p5": ["Qwen3.6-35B-A3B"]}
# The page's order: the team's models by part, TG5's reader in TG5's place, then the models used as they are.
ORDER = ["p1", "words_lite", "p2", "p3", "p4", "p5", "p6", "p7", "m1", "m2", "fusion", "fusion_multi", "tracer", "profiles",
         "claimmap", "calc", "liar", "retrieve", "nli", "hhem", "entities", "multi", "ocr"]
# The team's own code that carries a TG name (D-278) and is no model (NOTICE's "Features the team made"), each by the file
# it lives in: listed as the Architecture map lists it (D-295, D-297), with NOTICE's words and the code's licence.
CODE = [("claimmap", "claimmap", "TG_CLAIMMAP", Path(__file__).parent / "static_html" / "js" / "claimmap.js"),
        ("calc", "calc", "TG_CALC", Path(__file__).parents[1] / "calc.py"),
        ("liar", "liar", "TG_LIAR", Path(__file__).parents[1] / "liar.py")]
CODE_LICENCE = "Apache-2.0, with the project's code (LICENSE)"


def matched(name: str) -> tuple | None:
    """LINEUP's entry for a model of web/lineup.py, by the words its name begins with."""
    return next((entry for entry in LINEUP if name.startswith(entry[0])), None)


def notice(root: Path) -> dict[str, dict]:
    """NOTICE's blocks by their title: the base model a team model started from, how much it learned from, what its
    training improved, and the note its title gives in brackets (a licence of its own, say)."""
    path = root / "NOTICE"
    blocks, block, field = {}, None, None
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        if line.startswith(("TG", "Truth Guardian ")) and "Copyright" not in line:  # a model's block, by its TG name (D-278)
            block = {"fields": {}}
            blocks[line.strip()] = block
        elif block is not None and line.startswith("  ") and line.strip():
            text = line.strip()
            head = next((h for h in ("trained by", "learned from:", "improved:", "fusion model:", "the truth guardian team's own", "pixmo holds",
                                     "reads ", "the team's work:") if text.lower().startswith(h)), None)
            if head:
                field = head
                block["fields"][field] = text
            elif field:
                block["fields"][field] += " " + text
        elif not line.strip():
            field = None
        else:
            block = None
    found = {}
    for title, b in blocks.items():
        f = b["fields"]
        base = re.search(r"\bfrom (.+?) on (.+)$", f.get("trained by", ""))
        improved = f.get("improved:", "").removeprefix("improved:").strip() or f.get("fusion model:", "").removeprefix("fusion model:").strip()
        bracket = re.search(r"\(([^)]*)\)\s*$", title)
        found[title] = {
            "base": base.group(1) if base else None,  # None for the team's own models with no base (TG_FUSION, TG_TRACER)
            "learned": f.get("learned from:", "").removeprefix("learned from:").strip() or None,  # how much (D-406)
            "improved": improved.replace("->", "→") or None,
            "note": bracket.group(1) if bracket else None,
        }
    return found


def _titled(found: dict, name: str):
    """The entry of a model by its TG name (D-278) in a dict by title: its title is the name, then a comma or the end."""
    for title, told in found.items():
        if title == name or title.startswith(name + ",") or title.startswith(name + " ("):
            return told
    return None


def _told(blocks: dict[str, dict], name: str) -> dict:
    return _titled(blocks, name) or {}


def licences_2027(root: Path) -> dict[str, str]:
    """Each team model's licence from 16 February 2027, from docs/MODEL_LICENSES.md's table of the models (D-275)."""
    path = root / "docs" / "MODEL_LICENSES.md"
    found, header = {}, None
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = _cells(line)
        if header is None:
            header = [cell.lower() for cell in cells]
        elif not all(set(cell) <= set("-: ") for cell in cells):
            name, when = _column(header, "name"), next((i for i, c in enumerate(header) if c.startswith("from 16 feb")), None)
            if name is not None and when is not None and when < len(cells):
                found[_clean(cells[name])] = _clean(cells[when])
    return found


def p5_reader(root: Path, measured: dict | None = None, locked: dict | None = None) -> dict | None:
    """TG5's offline reader (D-273) and its measure, from the constant the Agent page's API returns too
    (rag/agentjudge.py MEASURED): its detection AUROC, with its 95% interval, and the tracer's, the offline answer it
    replaced, and its one run on the locked AgentHallu test (LOCKED, D-381), so a new measure there shows here. None while
    the reader's file is not on this computer."""
    if not any((root / "models" / "p5-agent-judge").glob("*.gguf")):
        return None
    if measured is None:
        try:
            from truth_guardian.rag.agentjudge import LOCKED as locked, MEASURED as measured
        except Exception:
            measured = {}
    auroc, tracer, ci = measured.get("auroc"), measured.get("tracer"), measured.get("ci95") or []
    where = f"AUROC on {measured.get('set', 'AgentHallu dev')}" + (f" ({measured['runs']} runs)" if measured.get("runs") else "")
    if auroc is None:
        return {"improved": None}
    told = f"{tracer} (TG_TRACER) → {auroc}" if tracer is not None else f"{auroc}"
    span = f" (95% CI {ci[0]}–{ci[1]})" if len(ci) == 2 else ""
    held = ""
    if locked and locked.get("auroc") is not None:
        lci = locked.get("ci95") or []
        held = (f"; once on the locked AgentHallu test ({locked.get('runs')} runs): "
                + (f"{locked['tracer']} (TG_TRACER) → " if locked.get("tracer") is not None else "") + f"{locked['auroc']}"
                + (f" (95% CI {lci[0]}–{lci[1]})" if len(lci) == 2 else ""))
    return {"improved": f"offline detection, {where}: {told}{span}{held}"}


def _latest(folder: Path) -> str | None:
    latest = folder / "LATEST"
    if not latest.exists():
        return None
    version = latest.read_text(encoding="utf-8").strip()
    return version if (folder / version / "model.joblib").exists() else None


def profiles_fitted(folder: Path, version: str) -> bool:
    """Whether TG_PROFILES (adapt.py's domain profiles) were fitted for this TG_FUSION version, as the app loads them."""
    from truth_guardian import adapt

    return any(adapt.load(path, version) is not None for path in sorted(folder.glob("*.json")))


def about_models(root: Path, parts: list | None = None) -> dict:
    """The models the app runs, one row each (two of web/lineup.py's join where one role has two models), in ORDER."""
    if parts is None:
        from truth_guardian.web import lineup

        parts = lineup.parts()
    blocks, licences = notice(root), licences_2027(root)
    rows: dict[str, dict] = {}

    def add(key: str, role: str, model: str, team: bool, present: bool, told_as: str | None = None) -> None:
        if key in rows:  # one role, two models (the other languages): one row naming both
            rows[key]["model"] += f" + {model}"
            rows[key]["present"] = rows[key]["present"] and present
            return
        told = _told(blocks, told_as or model) if team else {}
        rows[key] = {"key": key, "role": role, "model": model, "team": team, "present": present,
                     "base": told.get("base"), "learned": told.get("learned"), "improved": told.get("improved"), "note": told.get("note"),
                     # From 16 February 2027 (D-274, D-275): the team's models by MODEL_LICENSES.md; the others keep
                     # their makers' licences, which the page sends to the sources and licences below.
                     "licence": _titled(licences, model) if team else None, "why": None}

    for part in parts:
        entry = matched(part.name)
        if entry:
            _, key, role, model, team = entry
            if key == "ocr":
                model = part.name.split(":", 1)[1].strip() or model
            add(key, role, model, team, bool(part.present))
    models = root / "models"
    if "words_lite" not in rows:  # TG1's fallback, here though TG1 is in use
        add("words_lite", "wordsLite", "TG_WORDS_LITE", True, (models / "detector" / "full" / "config.json").exists())
    fusion_version = _latest(models / "fusion")
    add("fusion", "fusion", "TG_FUSION", True, fusion_version is not None)
    add("fusion_multi", "fusionMulti", "TG_FUSION_MULTI", True, _latest(models / "fusion-multilingual") is not None)
    add("tracer", "tracer", "TG_TRACER", True, _latest(models / "tracer") is not None)
    add("profiles", "profiles", "TG_PROFILES", True, bool(fusion_version) and profiles_fitted(models / "profiles", fusion_version))
    if not rows["profiles"]["present"] and any((models / "profiles").glob("*.json")):
        rows["profiles"]["note"] = "fitted for an earlier TG_FUSION; to be fitted again for this one"
    for key, role, name, path in CODE:
        add(key, role, name, True, path.exists())
        rows[key].update(code=True, licence=CODE_LICENCE)
    # TG5's offline reader (D-273), not trained by the team: the page says it came to sync the model, offline inside the
    # project, to tell better and to raise TG5's score (html.ab.p5why, the owner's words), with its measure.
    # When NOTICE names the team's work on it "TG5" (D-278), the row takes that name, as the Architecture map does, and
    # names the reader beside it; the reader itself never takes a TG name.
    reader = p5_reader(root)
    if reader:
        name, told = "Qwen3.6-35B-A3B (GGUF IQ2_M, bartowski)", _titled(blocks, "TG5")
        add("p5", "agents", "TG5" if told else name, False, True)
        rows["p5"].update(improved=reader["improved"], why="p5",
                          note=f"{told['note']}: {name}" if told and told.get("note") else (name if told else None))
    made_by_others = next((g["rows"] for g in credits(root)["groups"] if g["key"] == "models"), [])
    for row in rows.values():
        if not row["team"]:
            found = [next((r["licence"] for r in made_by_others if r["name"].startswith(name)), None)
                     for name in CREDIT.get(row["key"], [])]
            row["licence"] = " + ".join(dict.fromkeys(f for f in found if f)) or None
    return {"rows": sorted(rows.values(), key=lambda r: ORDER.index(r["key"]) if r["key"] in ORDER else len(ORDER))}
