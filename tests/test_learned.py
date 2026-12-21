"""What the Guardian learned online (D-222): an online answer found grounded is kept, to be answered offline next time."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from truth_guardian.rag import free, learned
from truth_guardian.rag.library import LEARNED, MINE, PROJECT, Library
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

from test_rag_library import fake_encode
from test_web_api import FakeEngine, events

QUESTION = "When was the Eiffel Tower completed and how tall is it?"
TEXT = "The Eiffel Tower was completed in 1889. It is about 330 metres tall."
SOURCE = "The Eiffel Tower is a wrought-iron lattice tower in Paris. It was completed in 1889 and is 330 metres tall."


def cite(stance: str, n: int = 1):
    return SimpleNamespace(stance=stance, document=f"Wikipedia (en): Eiffel Tower {n}", place=f"https://en.wikipedia.org/wiki/Eiffel_Tower_{n}", text=SOURCE)


def online(verdict="grounded", status="checked", stances=("supports", "unrelated"), text=TEXT):
    report = SimpleNamespace(verdict=verdict, risk=0.12)
    return SimpleNamespace(status=status, report=report, text=text, question=QUESTION, generator="free:groq/model",
                           citations=[cite(s, n) for n, s in enumerate(stances, 1)])


@pytest.fixture
def shelf(tmp_path) -> Library:
    books = Library(tmp_path / "library.sqlite", fake_encode)
    yield books
    books.close()


def test_only_a_grounded_answer_with_a_supporting_source_and_none_against_it_is_kept():
    record = learned.record_of(online())
    assert record["question"] == QUESTION and record["answer"] == TEXT and record["risk"] == 0.12
    assert [s["url"] for s in record["sources"]] == ["https://en.wikipedia.org/wiki/Eiffel_Tower_1"]  # only the supporting one
    assert learned.record_of(online(verdict="uncertain")) is None
    assert learned.record_of(online(verdict="hallucinated")) is None
    assert learned.record_of(online(status="light")) is None  # the light check is not enough
    assert learned.record_of(online(stances=("supports", "contradicts"))) is None
    assert learned.record_of(online(stances=("unrelated", "missing"))) is None
    assert learned.record_of(online(text="  ")) is None


def test_what_is_kept_holds_the_question_the_answer_and_the_sources_own_words():
    text = learned.text_of(learned.record_of(online()))
    assert text.startswith(f"Question: {QUESTION}\nAnswer: {TEXT}\n") and "grounded (risk 0.12)" in text
    assert SOURCE in text and "https://en.wikipedia.org/wiki/Eiffel_Tower_1" in text
    long = learned.record_of(online())
    long["sources"][0]["text"] = learned._excerpt("A sentence. " * 400)
    assert len(long["sources"][0]["text"]) <= learned.SOURCE_CHARS + 2


def test_a_kept_answer_is_found_again_replaces_its_older_self_and_the_oldest_go(shelf, tmp_path, monkeypatch):
    record = learned.record_of(online())
    first = learned.keep(shelf, record, tmp_path)
    assert first.collection == LEARNED and first.name == "Learned online - When was the Eiffel Tower completed and how tall is it?.txt"
    again = learned.keep(shelf, {**record, "date": "2026-12-01"}, tmp_path)
    assert [e.id for e in shelf.documents(LEARNED)] == [again.id]  # one per question
    found = shelf.search("How tall is the Eiffel Tower?", (MINE, PROJECT, LEARNED))
    assert found.hits[0].collection == LEARNED and "330 metres" in found.hits[0].text
    monkeypatch.setattr(learned, "MAX_KEPT", 2)
    for n in range(3):
        learned.keep(shelf, {**record, "question": f"Question number {n}?"}, tmp_path)
    assert [e.name for e in shelf.documents(LEARNED)] == ["Learned online - Question number 1?.txt", "Learned online - Question number 2?.txt"]


def test_a_hundred_right_answers_no_longer_push_the_older_ones_out():
    assert learned.MAX_KEPT == 1000  # D-474: at a hundred, the bot's 3,552 right answers left only its last hundred


def test_switched_off_nothing_is_kept(shelf, tmp_path):
    learned.save_settings(tmp_path, {"on": False})
    assert learned.keep(shelf, learned.record_of(online()), tmp_path) is None and shelf.documents(LEARNED) == []


def test_the_projects_examples_load_once_and_one_removed_stays_removed(shelf, tmp_path):
    record = learned.record_of(online())
    (tmp_path / learned.SEED).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / learned.SEED).write_text(json.dumps([record]), encoding="utf-8")
    assert learned.ensure_seed(shelf, tmp_path) == 1 and learned.ensure_seed(shelf, tmp_path) == 0
    item = learned.items(shelf, tmp_path)[0]
    assert item["seed"] and item["question"] == QUESTION
    assert learned.forget(shelf, tmp_path, item["id"]) and learned.ensure_seed(shelf, tmp_path) == 0
    assert shelf.documents(LEARNED) == []


def test_the_project_ships_its_examples_as_checked_online_answers():
    """Each example the project carries is an online answer the Guardian found grounded, with its supporting sources."""
    seeds = learned.seeds(ROOT)
    assert len(seeds) >= 5
    for record in seeds:
        assert record["question"] and record["answer"] and record["sources"] and 0 <= record["risk"] < 0.5
        assert all(s["url"].startswith("https://") and s["text"] for s in record["sources"])
        assert record["generator"].startswith("free-online:")


@pytest.fixture
def client(shelf, tmp_path):
    with TestClient(create_app(FakeEngine(), ExampleStore(ROOT), root=tmp_path, load=False, library=shelf)) as c:
        yield c


class Online(SimpleNamespace):
    def model_dump(self, mode=None):
        return {"status": self.status, "text": self.text}


def test_the_api_keeps_a_verified_online_answer_lists_switches_and_forgets(client, monkeypatch):
    answer = Online(status="checked", report=SimpleNamespace(verdict="grounded", risk=0.1), text=TEXT, question=QUESTION,
                    generator="free:groq/m", citations=[cite("supports")])
    monkeypatch.setattr(free, "answer_free", lambda *a, **k: answer)
    result = events(client.post("/api/ask/free", json={"question": QUESTION}))[-1]
    assert result["learned"]["question"] == QUESTION and result["answer"]["text"] == TEXT
    listed = client.get("/api/learned").json()
    assert listed["on"] is True and [i["question"] for i in listed["items"]] == [QUESTION]
    kept = listed["items"][0]["id"]
    assert client.delete(f"/api/library/documents/{kept}").status_code == 404  # removing "mine" never reaches it
    assert client.post("/api/learned/settings", json={"on": False}).json() == {"on": False}
    learned_again = events(client.post("/api/ask/free", json={"question": "Another question?"}))[-1]["learned"]
    assert learned_again is None  # switched off: nothing more is kept
    assert client.delete(f"/api/learned/{kept}").json()["removed"] == kept
    assert client.get("/api/learned").json()["items"] == []
    assert client.delete("/api/learned/999").status_code == 404


def test_the_very_same_question_gets_its_kept_answer_checked_again_with_no_model(shelf, tmp_path):
    """D-255: asked a second time, the local model had rewritten the kept answer, the check found it hallucinated and the
    question went online again (56 s for nothing). Now the kept answer is given, checked against its kept sources only."""
    from truth_guardian.rag.answer import answer
    from truth_guardian.rag.library import LEARNED

    from test_rag_answer import Checker

    learned.keep(shelf, learned.record_of(online()), tmp_path)
    entry, text, model, sources = learned.again(shelf, "  " + QUESTION.upper().rstrip("?") + " ?")  # case, spaces and marks aside
    assert text == TEXT and model == "free:groq/model" and sources and all("330 metres" in s for s in sources)
    assert learned.again(shelf, "When was the Eiffel Tower painted?") is None

    class NoModel:
        name = "local"

        def available(self):
            return True

        def write(self, *args, **kwargs):
            raise AssertionError("the kept answer needs no model, nor the question rewritten")

    checker = Checker()
    found = answer(QUESTION, shelf, checker, NoModel(), history=[{"role": "user", "content": "Something asked before."}])
    assert (found.status, found.text, found.generator) == ("checked", TEXT, "learned")
    assert found.citations and all(c.collection == LEARNED for c in found.citations)
    assert all(TEXT not in d.text for d in checker.samples[0].documents)  # checked against the sources, never against itself
    assert found.notes[0].startswith("answered offline: this very question was answered online before by free:groq/model")


def test_the_page_says_a_kept_answer_was_given_again_in_seven_languages():
    html = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"
    assert 'tr("html.learn.n.again", { m: m[1] })' in (html / "chat.js").read_text(encoding="utf-8")
    assert (html / "i18n.js").read_text(encoding="utf-8").count('"html.learn.n.again":') == 7


def test_a_kept_answer_is_shown_with_its_own_report_while_the_same_models_run(shelf, tmp_path):
    """D-255: against its kept sources alone the kept answer's whole risk rose (0.21 to 0.56) though every claim stayed
    supported; the very same question now gets the answer and the report it was learned with, at once, and is checked
    again only once the models are other ones."""
    from truth_guardian.rag.answer import Answer, Citation, answer
    from truth_guardian.rag.library import LEARNED
    from truth_guardian.report import ClaimReport, Evidence, Report

    claim = ClaimReport(start=0, end=10, text="completed in 1889", status="supported", risk=0.1, explanation="x", action="keep", evidence=Evidence(document_id="source1", text=SOURCE))
    report = Report(id="free", verdict="grounded", risk=0.12, response_threshold=0.4, sentence_threshold=0.3, claims=[claim], model_version="fusion-1")
    online_answer = Answer(status="checked", question=QUESTION, searched_for=QUESTION, text=TEXT, generator="free-online:groq/openai/gpt-oss-120b", report=report,
                           citations=[Citation(n=1, document="Wikipedia (en): Eiffel Tower", collection="web", page=None, text=SOURCE, place="https://en.wikipedia.org/wiki/Eiffel_Tower", stance="supports", found_by="guardian")])
    record = learned.record_of(online_answer)
    assert record["evidence"] == [SOURCE] and record["kept"]["report"]["model_version"] == "fusion-1"
    learned.keep(shelf, record, tmp_path)
    assert "kept" not in record and len(list((tmp_path / learned.ANSWERS).glob("*.json"))) == 1

    class Same:
        def __init__(self, version):
            self.version, self.samples = version, []

        def info(self):
            return {"state": "ready", "model_version": self.version}

        def analyze(self, sample, cancelled=None):
            self.samples.append(sample)
            return report

    class NoModel:
        name = "local"

        def available(self):
            return True

        def write(self, *a, **k):
            raise AssertionError("no model")

    same = Same("fusion-1")
    found = answer(QUESTION.lower(), shelf, same, NoModel())
    assert same.samples == [] and found.report.risk == 0.12 and found.text == TEXT and found.generator == "learned"
    assert found.citations[0].collection == LEARNED and found.citations[0].stance == "supports"
    assert found.notes[0].startswith("answered offline: this very question was answered online on ") and "by free-online:groq/openai/gpt-oss-120b" in found.notes[0]
    assert [(s.place, s.outcome) for s in found.trail] == [("documents", "found")]
    other = Same("fusion-2")  # other models: checked again, against the kept sources and evidence
    found = answer(QUESTION, shelf, other, NoModel())
    assert len(other.samples) == 1 and SOURCE in [d.text for d in other.samples[0].documents]
    entry = shelf.documents(LEARNED)[0]
    assert learned.forget(shelf, tmp_path, entry.id) and list((tmp_path / learned.ANSWERS).glob("*.json")) == []
    html = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"
    assert (html / "i18n.js").read_text(encoding="utf-8").count('"html.learn.n.same":') == 7
    assert 'tr("html.learn.n.same", { d: m[1], m: m[2] })' in (html / "chat.js").read_text(encoding="utf-8")
    assert '"data/web/library/answers"' in (ROOT / "scripts" / "build_portable.py").read_text(encoding="utf-8")


PASHTO = "د ځمکې بڼه نږدې کروي ده، خو په قطبونو کې لږه پلنه او د استوا پر کرښه لږه پړسېدلې ده."
FLAT = "ایا زمین تخت است یا گرد و کروی"


def test_an_answer_in_another_language_than_its_question_is_neither_kept_nor_given_again(shelf, tmp_path):
    """D-256: asked in Persian whether the Earth is flat, the online model answered in Pashto, and that was learned."""
    from truth_guardian.rag.answer import _kept

    wrong = online(text=PASHTO)
    wrong.question = FLAT
    assert learned.record_of(wrong) is None
    persian = online(text="زمین تخت نیست؛ تقریباً کروی است و در قطب‌ها کمی پهن است.")
    persian.question = FLAT
    assert learned.record_of(persian)["answer"].startswith("زمین تخت نیست")
    # One learned before this change is in the library still: not given again, so the question takes the usual way.
    record = learned.record_of(online())
    record.update(question=FLAT, answer=PASHTO)
    learned.keep(shelf, record, tmp_path)
    assert learned.again(shelf, FLAT)[1] == PASHTO and _kept(FLAT, shelf) is None


def test_a_nearly_right_answer_the_bot_took_is_kept_but_never_one_a_source_contradicts():
    """D-467: an answer the bot took as nearly right (a general sentence not found, nothing shown wrong) is kept, though
    the verdict is not grounded; a contradicting source or none that supports it still keeps it out."""
    assert learned.record_of(online(verdict="uncertain"), nearly=True) is not None
    assert learned.record_of(online(verdict="hallucinated"), nearly=True) is not None
    assert learned.record_of(online(verdict="uncertain", stances=("supports", "contradicts")), nearly=True) is None
    assert learned.record_of(online(verdict="uncertain", stances=("unrelated", "missing")), nearly=True) is None
    assert learned.record_of(online(verdict="uncertain")) is None
