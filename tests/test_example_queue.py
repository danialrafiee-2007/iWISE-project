"""D-318: Check an answer's cards after the ready-made examples are a queue of development answers people labelled,
twenty at a time, each card showing its question; never a locked test set, never an answer a domain profile was fitted on."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from truth_guardian.adapt import labelled_choice
from truth_guardian.pipeline import make_sample
from truth_guardian.schema import read_jsonl
from truth_guardian.web import examples as ex
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import QUEUE_SETS, ExampleStore, card_question, queue_examples

HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"
HAVE_DATA = all((ROOT / "data" / "processed" / name).exists() for name, _, _ in QUEUE_SETS.values())


class FakeEngine:
    state, version, error = "ready", "fake-queue-1", None

    def __init__(self):
        self.calls = []

    def load(self):
        pass

    def busy(self):
        return False

    def info(self):
        return {"state": self.state, "model_version": self.version}


def test_the_queue_reads_only_the_development_sets(monkeypatch):
    read = []

    def spy(path):
        read.append(Path(path))
        return read_jsonl(path)

    monkeypatch.setattr(ex, "read_jsonl", spy)
    queue_examples(ROOT)
    assert read and all(p.parent == ROOT / "data" / "processed" and "locked" not in p.parts and "test" not in p.name for p in read)
    assert {name for name, _, _ in QUEUE_SETS.values()} >= {p.name for p in read}


@pytest.mark.skipif(not HAVE_DATA, reason="the development sets are not on this computer")
def test_the_queue_mixes_the_sets_leaves_out_what_profiles_were_fitted_on_and_keeps_labels():
    queue = queue_examples(ROOT)
    assert len(queue) > 2000 and len({e.id for e in queue}) == len(queue)
    assert {e.queue for e in queue} == set(QUEUE_SETS)
    assert {e.queue for e in queue[:40]} == set(QUEUE_SETS)  # mixed, not one set after another
    assert all(e.gold in ("grounded", "hallucinated") and e.title and len(e.title) <= ex.CARD_WORDS for e in queue)
    for key, (name, domain, profile) in QUEUE_SETS.items():
        mine = [e for e in queue if e.queue == key]
        assert all(e.profile == profile for e in mine)
        if domain:
            samples = list(read_jsonl(ROOT / "data" / "processed" / name))
            fitted = {samples[i].id for i in labelled_choice(len(samples), domain)}
            assert fitted and not fitted & {e.id for e in mine}
    store = ExampleStore(ROOT)
    assert not {e.id for e in store.queue()} & set(store.examples)
    assert store.find(store.queue()[5].id) is store.queue()[5] and store.find("nope") is None


def test_a_card_shows_the_question_a_dialogue_turn_a_business_or_an_article():
    qa = make_sample("An answer.", ["A source."], "  How long   should an egg cook? ")
    assert card_question(qa) == "How long should an egg cook?"
    talk = make_sample("Yes.", ["x"], "[Human]: I love the book. [Assistant]: Try this one. [Human]: Who wrote it? [Assistant]:")
    talk = talk.model_copy(update={"meta": talk.meta.model_copy(update={"task": "dialogue"})})
    assert card_question(talk) == "Who wrote it?"
    shop = make_sample("A fine place.", ["name: Apna Indian Kitchen\naddress: 718 State St\ncity: Santa Barbara\nstate: CA"])
    shop = shop.model_copy(update={"meta": shop.meta.model_copy(update={"task": "data2text"})})
    assert card_question(shop) == "Apna Indian Kitchen, Santa Barbara"
    news = make_sample("A summary.", ["(CNN) " + "word " * 80])
    assert card_question(news).startswith("(CNN) word") and card_question(news).endswith("…") and len(card_question(news)) <= ex.CARD_WORDS


@pytest.mark.skipif(not HAVE_DATA, reason="the development sets are not on this computer")
def test_the_queue_comes_twenty_at_a_time_round_to_its_beginning_and_a_card_opens_as_an_example():
    with TestClient(create_app(FakeEngine(), ExampleStore(ROOT), load=False)) as client:
        first = client.get("/api/examples/queue", params={"start": 0, "count": 6}).json()
        assert first["start"] == 0 and len(first["items"]) == 6 and first["total"] > 2000
        page = client.get("/api/examples/queue", params={"start": 6, "count": 20}).json()
        assert len(page["items"]) == 20 and not {e["id"] for e in page["items"]} & {e["id"] for e in first["items"]}
        assert set(page["items"][0]) == {"id", "title", "about", "origin", "task", "queue", "profile"}
        end = client.get("/api/examples/queue", params={"start": first["total"] - 3, "count": 20}).json()
        assert [e["id"] for e in end["items"][3:6]] == [e["id"] for e in first["items"][:3]]  # round to the beginning
        assert len(client.get("/api/examples/queue", params={"count": 500}).json()["items"]) == 40
        card = next(e for e in page["items"] + first["items"] if e["queue"].startswith("halueval"))
        opened = client.get(f"/api/examples/{card['id']}").json()["example"]
        assert opened["gold"] in ("grounded", "hallucinated") and opened["profile"] == card["profile"] and opened["answer"]
        listing = client.get("/api/examples").json()["answers"]
        assert all("question" in e for e in listing) and not {e["id"] for e in listing} & {e["id"] for e in page["items"]}


def test_the_page_draws_the_queue_and_says_it_in_seven_languages():
    check = (HTML / "js" / "check.js").read_text(encoding="utf-8")
    assert "/api/examples/queue" in check and 'id="ck-q-more"' in check and "QUEUE_PAGE = 20" in check
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    keys = ["task.dialogue", "html.q.more", "html.q.moreHint", "html.q.count", "html.q.agree", "html.q.disagree", "html.q.unsure"]
    keys += [f"html.q.about.{key}" for key in QUEUE_SETS]
    for key in keys:
        assert strings.count(f'"{key}"') == 7, key
