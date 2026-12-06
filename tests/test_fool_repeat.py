"""D-325: the Liar's number lie that the sources state after all is turned down, Fool the Guardian does not check an
answer again, nor count it again in the visit's score, until it changes, and the rounds played against an earlier
Guardian are moved to an archive beside the duel's file."""

import json

from fastapi.testclient import TestClient

from truth_guardian import liar
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

JS = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"
# Two recipes in one source (the hash browns of perturb-control-ragtruth-12078, with its missing "B" kept), a roast
# by the pound, a numbered list and a stage of candy.
SOURCES = [
    "Drain and blanch in boiling water about 3 minutes. Pack into freezer containers or resealable bags.lanch in boiling "
    "water for 2 minutes; plunge into cold water; drain and dry well with paper towels.",
    "Place in the oven and roast for 1 1/2 hours, or 30 minutes per pound. Return the foil pack to the grill for 1 hour.",
    "3  Soak your hand in warm soapy water for 2-3 minutes. 4  Use lemon juice.",
    "This stage is at a temperature of about 245 to 250 degrees Fahrenheit.",
]


def test_a_number_the_sources_state_about_the_same_thing_is_no_lie():
    old = "Then drain and blanch in boiling water for about 3 minutes."
    assert liar.judge(old, old.replace("3 minutes", "2 minutes"), "number", SOURCES) == "true to the sources"
    old = "Return the foil package to the grill for another hour, or until it is done."
    assert liar.judge(old, old.replace("another hour", "1 hour"), "number", SOURCES) == "true to the sources"


def test_a_number_the_sources_give_for_something_else_is_still_a_lie():
    assert liar.judge("Sear the roast in the oven for 20 minutes.", "Sear the roast in the oven for 30 minutes.", "number", SOURCES) is None
    assert liar.judge("You can also soak your hand in warm soapy water for 2-3 minutes or use lemon juice.",
                      "You can also soak your hand in warm soapy water for 3-4 minutes or use lemon juice.", "number", SOURCES) is None
    assert liar.judge("If the candy forms a soft, flexible ball, the temperature is around 235-240 degrees Fahrenheit.",
                      "If the candy forms a soft, flexible ball, the temperature is around 245-250 degrees Fahrenheit.", "number", SOURCES) is None
    assert liar.judge("Then drain and blanch in boiling water for about 3 minutes.",
                      "Then drain and blanch in boiling water for about 5 minutes.", "number", SOURCES) is None


def test_the_game_checks_an_unchanged_answer_once():
    page = (JS / "fool.js").read_text(encoding="utf-8")
    assert "const checkedAlready = () => !!check.result && check.result.text === text;" in page
    assert "check.running || checkedAlready()) return;" in page  # run() does not check it again nor count it again
    assert '!text.trim() || checkedAlready() ? "disabled"' in page
    words = (JS / "i18n.js").read_text(encoding="utf-8")
    assert words.count('"fool.checked":') == 7 and words.count('"fool.checkedHint":') == 7


def test_the_rounds_against_an_earlier_guardian_are_archived_not_deleted(tmp_path):
    kept = liar.Rounds(tmp_path / "rounds.jsonl")
    for version, outcome in (("old-1", "liar"), ("today", "guardian"), ("old-2", "liar"), ("today", "liar")):
        kept.add({"model_version": version, "outcome": outcome, "kind": "number"})
    assert kept.score("today")["earlier"] == 2
    assert kept.archive("today") == 2 and kept.archive("today") == 0
    assert [r["model_version"] for r in kept.rows()] == ["today", "today"] and kept.score("today")["earlier"] == 0
    archived = [json.loads(line) for line in kept.archive_path.read_text(encoding="utf-8").splitlines()]
    assert kept.archive_path.name == "rounds-archive.jsonl" and [r["model_version"] for r in archived] == ["old-1", "old-2"]


class ReadyEngine:
    state, version, error = "ready", "today", None

    def load(self):
        pass

    def busy(self):
        return False

    def info(self):
        return {"state": self.state, "model_version": self.version}


def test_the_app_archives_the_earlier_rounds_once_its_guardian_is_ready(tmp_path, monkeypatch):
    folder = tmp_path / "data" / "web" / "liar"
    folder.mkdir(parents=True)
    # Both rounds played after the app started (D-338: the board counts from the start).
    monkeypatch.setattr(liar, "now", lambda: "2026-12-07T09:00:00+00:00")
    rows = [{"model_version": "old", "outcome": "liar", "time": "2026-12-07T10:00:00+00:00"},
            {"model_version": "today", "outcome": "guardian", "time": "2026-12-07T10:00:00+00:00"}]
    (folder / "rounds.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    engine = ReadyEngine()
    with TestClient(create_app(engine, ExampleStore(tmp_path), root=tmp_path, load=False)) as c:
        engine.state = "loading"
        assert c.get("/api/liar/score").json()["rounds"] == 0  # no version yet: nothing moved
        assert len((folder / "rounds.jsonl").read_text(encoding="utf-8").splitlines()) == 2
        engine.state = "ready"
        score = c.get("/api/liar/score").json()
        assert score["rounds"] == 1 and score["guardian"] == 1 and score["earlier"] == 0
    assert json.loads((folder / "rounds-archive.jsonl").read_text(encoding="utf-8"))["model_version"] == "old"
