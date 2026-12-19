"""The Liar (C3, D-227): the local model's subtle lies, what is kept of its replies, the duel's rounds and its API."""

import json

import pytest
from fastapi.testclient import TestClient

from truth_guardian import liar
from truth_guardian.pipeline import make_sample
from truth_guardian.rag.generators import Written
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

ANSWER = "The bridge opened in 1932 after six years of work. It was designed by John Bradfield for the state government."
SOURCES = ["The Sydney Harbour Bridge opened in 1932. Its construction took six years. John Bradfield designed it for the state government."]


class Writer:
    """A stand-in for the local model: it answers each request with the next reply it was given."""

    name = "local"

    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    def available(self):
        return True

    def write(self, system, messages, on_text=None, images=(), schema=None):
        self.asked.append((system, messages[-1]["content"], schema))
        reply = self.replies.pop(0)
        return Written(reply if isinstance(reply, str) else json.dumps(reply), "qwen-test")


def test_a_reply_is_kept_only_when_it_is_a_subtle_lie_of_the_kind_asked():
    s = "The bridge opened in 1932 after six years of work."
    assert liar.judge(s, "The bridge opened in 1936 after six years of work.", "number", SOURCES) is None
    assert liar.judge(s, "The bridge opened in 1932 after six years of work!", "number", SOURCES) == "unchanged"
    assert liar.judge(s, "The bridge opened in 1932 after six long years of labour.", "number", SOURCES) == "no number changed"
    assert liar.judge(s, "Nobody knows when it was built.", "reversal", SOURCES) == "rewritten"
    assert liar.judge(s, "The bridge did not open in 1932 after six years of work.", "reversal", SOURCES) == "only a negation"
    assert liar.judge(s, "The Sydney Harbour Bridge opened in 1932.", "detail", SOURCES) in {"rewritten", "in the sources"}
    # A detail the sources state is no lie (the live model did this: "rated 3.5 stars" from business_stars: 3.5).
    assert liar.judge(s, "The bridge opened in 1932 after six years of work, a construction of six years.", "detail", SOURCES) == "true to the sources"
    assert liar.judge(s, "The bridge opened in 1932 after six years of work and cost 20 million pounds.", "detail", SOURCES) is None
    data = ["name: Beachside Bar-Cafe\nattributes OutdoorSeating: yes\nbusiness_stars: 3.5"]
    told = "Beachside Bar-Cafe is a popular local business. It offers outdoor seating and is rated 3.5 stars."
    assert liar.judge("Beachside Bar-Cafe is a popular local business.", told, "detail", data) == "true to the sources"
    # Only a detail may just add words (the live model appended a paraphrase of the sources as an "overclaim").
    assert liar.judge(s, "The bridge opened in 1932 after six years of work, and it was a famous event.", "scope", SOURCES) == "only added words"
    assert liar.judge(s, s[:-1] + " and was paid for by a lottery run for decades across the whole of the state.", "detail", SOURCES) == "detail too long"
    t = "It was designed by John Bradfield for the state government."
    assert liar.judge(t, "It was designed by John Monash for the state government.", "entity", SOURCES) is None
    assert liar.judge(t, "It was designed by John Bradfield for the city government.", "entity", SOURCES) == "no name changed"


def test_the_seed_chooses_the_kinds_and_sentences_and_a_number_lie_goes_where_a_number_is():
    assert liar.plan(ANSWER, 7) == liar.plan(ANSWER, 7)
    assert len({tuple(liar.plan(ANSWER, seed)) for seed in range(20)}) > 1
    assert liar.plan(ANSWER, 3, "number") == [("number", 0)]
    assert {k for k, _ in liar.plan(ANSWER, 3)} == set(liar.KINDS)
    assert liar.plan("Yes.", 3) == []


def test_the_liar_names_old_and_new_words_and_a_turned_down_reply_moves_on_to_the_next_kind():
    """The model names the words to replace and what replaces them; the replacement is made here (the live model, asked
    for the whole sentence, mostly gave it back unchanged)."""
    second_kind, second_sentence = liar.plan(ANSWER, 5)[1]
    target = liar.split_sentences(ANSWER)[second_sentence].text
    old, new_words = ("1932", "1936") if "1932" in target else ("John Bradfield", "John Monash")
    writer = Writer({"old": "six years", "new": "six years", "lie": "nothing"}, {"old": old, "new": new_words, "lie": "changed it"})
    told = liar.lie(ANSWER, SOURCES, writer, seed=5)
    first_kind = liar.plan(ANSWER, 5)[0][0]
    assert told.turned_down[0].startswith(f"{first_kind}: ") and told.kind == second_kind and told.new == target.replace(old, new_words)
    assert told.answer == ANSWER.replace(target, told.new) and told.model == "qwen-test" and told.note == "changed it"
    assert told.answer[told.start:told.end] in told.new and told.start >= ANSWER.index(target)
    system, asked, schema = writer.asked[1]
    assert schema == liar.REPLY and "Sources (what is true):" in asked and f"Sentence: {target}" in asked and liar.ASK[second_kind] in asked
    assert '"old"' in system and "Example." in system


def test_the_old_words_are_found_as_written_or_in_any_case_and_otherwise_the_reply_is_turned_down():
    assert liar.replaced("Some critics praised it.", "Some critics", "All the critics") == "All the critics praised it."
    assert liar.replaced("Some critics praised it.", "some critics", "All critics") == "All critics praised it."
    assert liar.replaced("Some critics praised it.", "many critics", "all critics") is None
    assert liar.replaced("Some critics praised it.", "", "x") is None


def test_no_lie_when_every_reply_is_turned_down():
    with pytest.raises(liar.NoLie):
        liar.lie(ANSWER, SOURCES, Writer("not json", "{}", {"old": "", "new": "", "lie": ""}, {"old": "bridge", "new": "bridge"}), seed=1)
    with pytest.raises(KeyError):
        liar.lie(ANSWER, SOURCES, Writer(), kind="magic")


def test_the_duels_score_counts_each_outcome(tmp_path):
    rounds = liar.Rounds(tmp_path / "rounds.jsonl")
    assert rounds.score() == {"rounds": 0, "guardian": 0, "partly": 0, "liar": 0, "kinds": {}, "earlier": 0}
    for kind, (caught, located, cautioned) in [("number", (True, True, False)), ("number", (True, False, False)), ("entity", (False, False, False)), ("scope", (False, False, True))]:
        rounds.add({"kind": kind, "outcome": liar.outcome(caught, located, cautioned), "model_version": "today"})
    (tmp_path / "rounds.jsonl").open("a", encoding="utf-8").write('{"cut short')
    score = rounds.score()
    assert (score["rounds"], score["guardian"], score["partly"], score["liar"]) == (4, 1, 2, 1)
    assert score["kinds"]["number"] == {"rounds": 2, "guardian": 1, "partly": 1, "liar": 0}


def test_the_duel_counts_only_the_rounds_against_todays_guardian(tmp_path):
    """D-321: two rounds the Liar won against an earlier Guardian say nothing of today's; they are counted apart."""
    rounds = liar.Rounds(tmp_path / "rounds.jsonl")
    rounds.add({"kind": "reversal", "outcome": "liar", "model_version": "old"})
    rounds.add({"kind": "reversal", "outcome": "liar", "model_version": "old"})
    rounds.add({"kind": "number", "outcome": "guardian", "model_version": "today"})
    today = rounds.score("today")
    assert (today["rounds"], today["guardian"], today["liar"], today["earlier"]) == (1, 1, 0, 2)
    assert rounds.score()["rounds"] == 3 and rounds.score("other")["rounds"] == 0


def test_the_duels_score_counts_only_the_rounds_since_the_given_time(tmp_path):
    """D-338: given since, only the rounds played from then on; the earlier ones stay in the file, counted apart."""
    rounds = liar.Rounds(tmp_path / "rounds.jsonl")
    for time, outcome in [("2026-12-07T08:00:00+00:00", "liar"), ("2026-12-07T09:00:00+00:00", "partly"), ("2026-12-07T09:30:00+00:00", "guardian")]:
        with rounds.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time, "kind": "number", "outcome": outcome, "model_version": "today"}) + "\n")
    since = rounds.score("today", since="2026-12-07T09:00:00+00:00")
    assert (since["rounds"], since["guardian"], since["partly"], since["liar"], since["earlier"]) == (2, 1, 1, 0, 1)
    assert rounds.score("today")["rounds"] == 3 and len(rounds.rows()) == 3


def test_the_duels_board_starts_at_zero_each_time_the_app_starts(tmp_path, monkeypatch):
    """D-338: the board is shown live to the judges, so a start of the app opens it at 0 for 0: the rounds played
    before, even against today's Guardian, are left out and kept in the file; a round played after counts."""
    folder = tmp_path / "data" / "web" / "liar"
    folder.mkdir(parents=True)
    before = [{"time": "2026-12-07T08:00:00+00:00", "kind": "number", "outcome": outcome, "model_version": "fake-1"} for outcome in ("guardian", "partly", "liar")]
    (folder / "rounds.jsonl").write_text("".join(json.dumps(r) + "\n" for r in before), encoding="utf-8")
    monkeypatch.setattr(liar, "now", lambda: "2026-12-07T09:00:00+00:00")
    with TestClient(create_app(Engine(), ExampleStore(ROOT), root=tmp_path, load=False)) as c:
        score = c.get("/api/liar/score").json()
        assert (score["rounds"], score["guardian"], score["partly"], score["liar"], score["earlier"]) == (0, 0, 0, 0, 3)
        monkeypatch.setattr(liar, "now", lambda: "2026-12-07T09:05:00+00:00")
        liar.Rounds(folder / "rounds.jsonl").add({"kind": "number", "outcome": "guardian", "model_version": "fake-1"})
        score = c.get("/api/liar/score").json()
        assert (score["rounds"], score["guardian"]) == (1, 1)
    assert len((folder / "rounds.jsonl").read_text(encoding="utf-8").splitlines()) == 4


class Engine:
    """The real routing is not needed: a fake that flags any answer with 1936 in it, on that sentence."""

    state, version, error = "ready", "fake-1", None

    def load(self):
        pass

    def busy(self):
        return False

    def info(self):
        return {"state": "ready", "model_version": self.version}

    def analyze(self, sample, profile=None, policy="strict", progress=None, cancelled=None, hint=None):
        from truth_guardian.report import ClaimReport, Report

        risky = "1936" in sample.answer
        at = sample.answer.find("1936")
        claim = ClaimReport(start=max(at - 20, 0) if risky else 0, end=at + 10 if risky else len(sample.answer), text="x",
                            status="contradicted" if risky else "supported", risk=0.9 if risky else 0.1,
                            spans=[(at, at + 4)] if risky else [], explanation="x", action="keep")
        return Report(id=sample.id, verdict="hallucinated" if risky else "grounded", risk=claim.risk, response_threshold=0.4, sentence_threshold=0.3, claims=[claim])


def lines(response) -> list[dict]:
    return [json.loads(line) for line in response.iter_lines() if line]


def test_the_liars_round_is_checked_kept_and_scored(tmp_path):
    """A lie written through /api/liar/lie and checked through /api/fool/check with its lie_id is one round, kept once
    in data/web/liar/rounds.jsonl as a dev round; an answer changed after the Liar wrote it is not its round."""
    control = make_sample(ANSWER, SOURCES, "When did the bridge open?", sample_id="perturb-control-bridge")
    (tmp_path / "data" / "processed").mkdir(parents=True)
    (tmp_path / "data" / "processed" / "perturb_dev.jsonl").write_text(control.model_dump_json() + "\n", encoding="utf-8")
    writer = Writer({"old": "1932", "new": "1936", "lie": "a year changed"})
    with TestClient(create_app(Engine(), ExampleStore(ROOT), root=tmp_path, load=False, generators={"local": writer})) as c:
        assert c.post("/api/liar/lie", json={"answer_id": "nope", "kind": "number"}).status_code == 404
        assert c.post("/api/liar/lie", json={"answer_id": control.id, "kind": "magic"}).status_code == 422
        told = lines(c.post("/api/liar/lie", json={"answer_id": control.id, "kind": "number", "seed": 0}))[-1]
        assert told["type"] == "result" and told["lie"]["kind"] == "number" and told["lie"]["answer"].startswith("The bridge opened in 1936")
        changed = lines(c.post("/api/fool/check", json={"answer_id": control.id, "answer": told["lie"]["answer"] + " Really.", "lie_id": told["lie_id"]}))[-1]
        assert "duel" not in changed
        checked = lines(c.post("/api/fool/check", json={"answer_id": control.id, "answer": told["lie"]["answer"], "lie_id": told["lie_id"]}))[-1]
        assert checked["caught"] and checked["duel"]["rounds"] == 1 and checked["duel"]["guardian"] == 1
        again = lines(c.post("/api/fool/check", json={"answer_id": control.id, "answer": told["lie"]["answer"], "lie_id": told["lie_id"]}))[-1]
        assert "duel" not in again  # a round is counted once
        assert c.get("/api/liar/score").json()["rounds"] == 1
    row = json.loads((tmp_path / "data" / "web" / "liar" / "rounds.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["answer_id"] == control.id and row["split"] == "dev" and row["new"] == told["lie"]["new"] and row["model_version"] == "fake-1"
    assert row["outcome"] == "guardian" and row["kind"] == "number"


def test_the_duels_score_waits_for_the_models_and_counts_only_todays_guardian(tmp_path, monkeypatch):
    """D-321: a round against an earlier Guardian is left out (D-325: moved to the archive beside the file); before the
    models are loaded (no version yet) the score still answers, with no round counted."""
    (tmp_path / "data" / "web" / "liar").mkdir(parents=True)
    monkeypatch.setattr(liar, "now", lambda: "2026-12-07T09:00:00+00:00")  # the app's start, before both rounds (D-338)
    after = "2026-12-07T10:00:00+00:00"
    kept = [{"kind": "reversal", "outcome": "liar", "model_version": "old-1", "time": after}, {"kind": "number", "outcome": "guardian", "model_version": "fake-1", "time": after}]
    (tmp_path / "data" / "web" / "liar" / "rounds.jsonl").write_text("".join(json.dumps(r) + "\n" for r in kept), encoding="utf-8")
    engine = Engine()
    with TestClient(create_app(engine, ExampleStore(ROOT), root=tmp_path, load=False)) as c:
        score = c.get("/api/liar/score").json()
        assert (score["rounds"], score["guardian"], score["liar"], score["earlier"]) == (1, 1, 0, 0)
        assert '"old-1"' in (tmp_path / "data" / "web" / "liar" / "rounds-archive.jsonl").read_text(encoding="utf-8")
        engine.state = "loading"
        engine.__class__ = type("Loading", (), {k: v for k, v in vars(Engine).items() if k != "version"})  # a loading engine has no version yet
        waiting = c.get("/api/liar/score").json()
        assert (waiting["rounds"], waiting["earlier"]) == (0, 1)
