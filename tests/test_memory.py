"""The conversation's memory (D-252): each question and its answer are kept on this computer; the online model is given
the conversation; the person's own words are checked against; when the online model has no answer the Guardian looks
again on this computer, and when nothing holds one it says so, in each of the seven languages."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from truth_guardian.rag import free, learned, memory as memories, recall
from truth_guardian.rag.answer import Answer
from truth_guardian.rag.library import Library
from truth_guardian.report import ClaimReport, Evidence, Report
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

from test_rag_answer import Checker, Script
from test_rag_library import fake_encode
from test_web_api import FakeEngine, events

HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"
LANGUAGES = ("en", "fa", "ar", "fr", "ru", "es", "zh")
# "What is my name?" in the site's seven languages, and the answer the person's earlier words give.
NAME = {
    "en": ("What is my name?", "My name is Majid.", "Your name is Majid."),
    "fa": ("اسم من چیه؟", "اسم من مجید است.", "نام شما مجید است."),
    "ar": ("ما اسمي؟", "اسمي مجيد.", "اسمك مجيد."),
    "fr": ("Comment je m'appelle ?", "Je m'appelle Majid.", "Vous vous appelez Majid."),
    "ru": ("Как меня зовут?", "Меня зовут Маджид.", "Вас зовут Маджид."),
    "es": ("¿Cómo me llamo?", "Me llamo Majid.", "Te llamas Majid."),
    "zh": ("我叫什么名字？", "我的名字是马吉德。", "你的名字是马吉德。"),
}


def reply(answer: str = "Nice to meet you.", **more) -> dict:
    """An answer as the page showed it."""
    return {"text": answer, "status": "checked", "generator": "free-online:groq/x", **more}


@pytest.fixture
def kept(tmp_path):
    memory = memories.open_memory(tmp_path, fake_encode)
    yield memory
    memory.close()


@pytest.fixture
def shelf(tmp_path):
    books = Library(tmp_path / "library.sqlite", fake_encode)
    yield books
    books.close()


class Net:
    """The free model and the web: the model says `reply`, every page and search finds nothing; the payloads are kept."""

    def __init__(self, reply="NO_ANSWER", status=200):
        self.reply, self.status, self.asked = reply, status, []

    def __call__(self, url, data=None, headers=None, timeout=None):
        if data is not None and "messages" in data:
            self.asked.append(data)
            if self.status != 200:
                return self.status, "down"
            return 200, json.dumps({"choices": [{"message": {"content": self.reply}}]})
        if "list=search" in url:
            return 200, json.dumps({"query": {"search": []}})
        return 404, ""


class Guardian:
    """Finds the answer supported by its first source."""

    def __init__(self):
        self.samples = []

    def analyze(self, sample, cancelled=None):
        self.samples.append(sample)
        claim = ClaimReport(start=0, end=len(sample.answer), text=sample.answer, status="supported", risk=0.05, explanation="x", action="keep",
                            evidence=Evidence(document_id="source1", text=sample.documents[0].text))
        return Report(id=sample.id, verdict="grounded", risk=0.05, response_threshold=0.4, sentence_threshold=0.3, claims=[claim])


def test_every_turn_is_kept_found_again_and_the_oldest_go(kept, monkeypatch):
    first = kept.add("My name is Majid.", reply("Nice to meet you, Majid."))
    kept.add("When was the Eiffel Tower completed?", reply("It was completed in 1889.", report=NS(verdict="grounded", risk=0.1)))
    assert first.question == "My name is Majid." and first.answer == "Nice to meet you, Majid." and first.language == "en"
    assert [t.question for t in kept.recent(5)] == ["My name is Majid.", "When was the Eiffel Tower completed?"]
    assert kept.closest("Majid name", 1)[0][0].id == first.id
    assert kept.recent(5)[1].verdict == "grounded" and kept.recent(5)[1].risk == 0.1
    assert kept.add("   ", reply()) is None  # nothing asked, nothing kept
    monkeypatch.setattr(memories, "MAX_TURNS", 2)
    kept.add("A third question?", reply())
    assert [t.question for t in kept.turns()] == ["When was the Eiffel Tower completed?", "A third question?"]
    newest = kept.items()[0]
    assert newest["question"] == "A third question?" and "sources" not in newest
    assert kept.forget(newest["id"]) and not kept.forget(newest["id"]) and kept.count() == 1
    assert kept.clear() == 1 and kept.count() == 0 and kept.recent() == []


def test_the_memory_lasts_after_the_app_is_closed(tmp_path):
    first = memories.open_memory(tmp_path, fake_encode)
    first.add("My name is Majid.", reply())
    first.close()
    again = memories.open_memory(tmp_path, fake_encode)
    assert [t.question for t in again.turns()] == ["My name is Majid."] and again.closest("my name", 1)[0][0].question == "My name is Majid."
    again.close()
    assert (tmp_path / memories.FOLDER / "memory.sqlite").is_file()


def test_the_online_model_gets_the_latest_turns_and_the_earlier_ones_close_to_the_question(kept, monkeypatch):
    monkeypatch.setattr(memories, "RECENT", 2)
    kept.add("My name is Majid and I live in Tehran.", reply("Nice to meet you, Majid."))
    for n in range(4):
        kept.add(f"Unrelated question number {n} about rivers?", reply(f"Answer {n} about rivers."))
    told = memories.context(kept, "What is my name?")
    assert [m["role"] for m in told.messages] == ["user", "assistant", "user", "assistant"]
    assert told.messages[-1]["content"] == "Answer 3 about rivers."
    assert told.earlier.startswith("Earlier in this conversation, oldest first:") and "The person: My name is Majid and I live in Tehran." in told.earlier
    assert "You: Nice to meet you, Majid." in told.earlier
    assert any(s["text"] == "My name is Majid and I live in Tehran." and s["title"].startswith("Your words in this conversation") for s in told.said)
    assert memories.context(None, "x") == memories.Context([], "", [])


def test_a_sentence_that_nothing_holds_an_answer_is_never_given_to_a_model(kept):
    """The owner's trial: given the earlier "no answer was found" as the assistant's turn, the local model wrote it back."""
    kept.add("What is my house number?", reply(recall.NO_DATA["en"], status="no_data"))
    kept.add("My name is Majid.", reply("Nice to meet you, Majid."))
    told = memories.context(kept, "What is my name?")
    assert [m["content"] for m in told.messages] == ["What is my house number?", "My name is Majid.", "Nice to meet you, Majid."]
    chat = (HTML / "js" / "chat.js").read_text(encoding="utf-8")
    assert '!["no_data", "not_in_documents"].includes(a.status)' in chat


@pytest.mark.parametrize("code", LANGUAGES)
def test_the_persons_words_are_a_source_only_when_they_hold_a_word_of_the_answer_the_question_does_not(code):
    question, statement, answered = NAME[code]
    earlier = [{"title": "t1", "text": question}, {"title": "t2", "text": statement}, {"title": "t3", "text": "The weather is fine today."}]
    assert [s["title"] for s in memories.sources_from(earlier, question, answered)] == ["t2"]


def test_the_persons_questions_never_take_the_places_of_what_they_told(kept, monkeypatch):
    """The owner's trial: his questions were closer to "What is my name?" than his "سلام، من مجید هستم." and took every place."""
    monkeypatch.setattr(memories, "RECENT", 1)
    monkeypatch.setattr(memories, "SAID", 1)
    kept.add("سلام، من مجید هستم.", reply())
    for question in ("What is my name?", "What is my name, please?", "اسم من چیه"):
        kept.add(question, reply("No answer."))
    told = memories.context(kept, "What is my name?")
    said = [s["text"] for s in told.said]
    assert "سلام، من مجید هستم." in said and not any(s.endswith("?") for s in said)
    assert [s["text"] for s in memories.sources_from(told.said, "What is my name?", "Your name is Majid.")] == ["سلام، من مجید هستم."]
    from truth_guardian.rag.free import split_reply

    assert split_reply("Your name is Majid. (SOURCES: none)") == ("Your name is Majid.", [])


def test_the_persons_words_in_another_script_are_a_source_too():
    """The owner's trial: his name given in Persian, asked in English, answered "Your name is Majid."."""
    earlier = [{"title": "t1", "text": "سلام، من مجید هستم."}, {"title": "t2", "text": "اسم من چیه"}]
    assert [s["title"] for s in memories.sources_from(earlier, "What is my name?", "Your name is Majid.")] == ["t1"]
    assert memories.sources_from(earlier, "What is my name?", "Your name is Ali.") == []


@pytest.mark.parametrize("text", [
    "NO_ANSWER", "NO_ANSWER\nSOURCES: none", "I don't know your name, since I have no personal information about you.",
    "من نام شما را نمی‌دانم. چون هیچ اطلاعات شخصی از شما در اختیار ندارم.", "لا أعرف اسمك لأنه ليس لدي معلومات عنك.",
    "Je ne sais pas comment vous vous appelez.", "Я не знаю, как вас зовут.", "No sé cómo te llamas.", "我不知道你的名字。",
])
def test_a_model_with_no_answer_is_told_apart_in_seven_languages(text):
    assert free.no_answer(text)


@pytest.mark.parametrize("text", [
    "Your name is Majid.", "نام شما مجید است.", "The Eiffel Tower was completed in 1889.", "埃菲尔铁塔于1889年建成。",
    "I don't know the exact figure, but Paris has about 2.1 million people.", "Je ne sais pas exactement, mais la tour mesure 330 mètres.",
    "Nice to meet you, Majid! How can I help you today?",
])
def test_an_answer_is_not_taken_for_no_answer(text):
    assert not free.no_answer(text)


@pytest.mark.parametrize("code", LANGUAGES)
def test_online_the_model_gets_the_conversation_and_the_answer_is_checked_against_the_persons_words(kept, tmp_path, code):
    question, statement, answered = NAME[code]
    kept.add(statement, reply("Nice to meet you."))
    net, guardian = Net(f"{answered}\nSOURCES: none"), Guardian()
    found = recall.ask_online(question, guardian, kept, None, None, code, "not_in_documents", root=tmp_path, fetch=net, sleep=lambda s: None)
    messages = net.asked[0]["messages"]
    assert messages[0]["role"] == "system" and "NO_ANSWER" in messages[0]["content"]
    assert [m["content"] for m in messages[1:]] == [statement, "Nice to meet you.", question]
    assert found.status == "checked" and found.text == answered
    theirs = found.citations[0]
    assert (theirs.found_by, theirs.collection, theirs.text, theirs.stance, theirs.place) == ("conversation", "conversation", statement, "supports", "")
    assert guardian.samples[0].documents[0].text == statement and free.SAID_NOTE in found.notes
    assert [(s.place, s.outcome) for s in found.trail] == [("documents", "nothing"), ("online", "answered"), ("conversation", "found")]


@pytest.mark.parametrize("code", LANGUAGES)
def test_no_answer_online_the_local_model_answers_from_the_persons_words(kept, shelf, tmp_path, code):
    question, statement, answered = NAME[code]
    kept.add(statement, reply("Nice to meet you."))
    writer, checker = Script(f"{answered} [1]"), Checker()
    found = recall.ask_online(question, checker, kept, shelf, writer, code, "not_in_documents", root=tmp_path, fetch=Net("NO_ANSWER"), sleep=lambda s: None)
    assert found.status == "checked" and found.text == f"{answered} [1]" and found.generator == "script"
    assert found.citations[0].collection == "conversation" and found.citations[0].text == statement
    assert "[1] (Your words in this conversation" in writer.asked[0][1][-1]["content"]
    assert found.notes[0] == recall.LOOKED_AGAIN
    assert [(s.place, s.outcome) for s in found.trail] == [("documents", "nothing"), ("online", "no_answer"), ("conversation", "found"), ("local", "answered")]


@pytest.mark.parametrize("code", LANGUAGES)
def test_when_nothing_anywhere_holds_an_answer_it_is_said_in_the_questions_language(shelf, tmp_path, code):
    question = NAME[code][0]
    online = "I don't know your name." if code == "en" else "NO_ANSWER"
    found = recall.ask_online(question, Checker(), None, shelf, Script("never asked"), code, "not_in_documents", root=tmp_path, fetch=Net(online), sleep=lambda s: None)
    assert found.status == "no_data" and found.text == recall.NO_DATA[code] and found.report is None
    assert recall.NOTHING in found.notes
    assert [(s.place, s.outcome) for s in found.trail] == [("documents", "nothing"), ("online", "no_answer"), ("conversation", "nothing"), ("local", "no_answer")]
    if code == "en":  # the model's own words are kept for the report
        assert found.original == online and f"{recall.SAID_ONLINE}{online}" in found.notes


@pytest.mark.parametrize("text", [
    "در این متن از شماره‌ی پلاک خانه‌ی شما صحبت نشده است.", "Your house number is not mentioned.", "لم يُذكر رقم منزلك في النصوص.",
    "Votre numéro de maison n'est pas mentionné.", "Номер вашего дома не упоминается.", "No se menciona el número de su casa.",
    "文中没有提到你的门牌号。", "در این متن وجود شماره‌ی پلاک خانه‌ی شما نیست", "There is no house number in the text.",
    "النص لا يحتوي على رقم منزلك.", "Le texte ne contient pas votre numéro de maison.", "В тексте нет номера вашего дома.",
    "El texto no contiene el número de su casa.", "文本中没有你的门牌号。",
])
def test_a_local_model_saying_in_its_own_words_that_nothing_holds_it_is_no_answer_either(kept, shelf, tmp_path, text):
    """The owner's trial: the local model wrote that the text does not speak of his house number, instead of NOT_IN_DOCUMENTS."""
    kept.add("My name is Majid.", reply())
    found = recall.ask_online("What is my house number?", Checker(), kept, shelf, Script(text), "en", "not_in_documents", root=tmp_path, fetch=Net("NO_ANSWER"), sleep=lambda s: None)
    assert found.status == "no_data" and [(s.place, s.outcome) for s in found.trail][-1] == ("local", "no_answer")
    assert not recall.says_nothing("Your name is Majid [1].") and not recall.says_nothing("It does not say the height, but it opened in 1889 [1].")
    assert not recall.says_nothing("According to the document, he did not attend the meeting [1].")  # it cites: an answer


def test_the_persons_questions_are_not_given_as_sources_and_the_question_written_back_is_no_answer(kept, shelf, tmp_path):
    """The owner's trial: given his earlier "what is my house number?", the local model wrote it back as the answer."""
    kept.add("شماره‌ی پلاک خانه‌ی من چند است؟", reply("پاسخی پیدا نشد."))
    kept.add("شماره‌ی پلاک خانه‌ی من چند است", reply("پاسخی پیدا نشد."))  # without its question mark: still only the question's words
    kept.add("اسم من مجید است.", reply())
    hits = memories.said_hits(kept, "شماره‌ی پلاک خانه‌ی من چند است؟", 5)
    assert [h.text for h in hits] == ["اسم من مجید است."]
    writer = Script("شماره‌ی پلاک خانه‌ی من چند است؟ [1]")
    found = recall.ask_online("شماره‌ی پلاک خانه‌ی من چند است؟", Checker(), kept, shelf, writer, "fa", "not_in_documents", root=tmp_path, fetch=Net("NO_ANSWER"), sleep=lambda s: None)
    assert found.status == "no_data" and found.text == recall.NO_DATA["fa"]


def test_no_connection_looks_on_this_computer_and_says_so_when_nothing_holds_an_answer(shelf, tmp_path):
    found = recall.ask_online("Как меня зовут?", Checker(), None, shelf, Script("x"), "en", "untrusted", root=tmp_path, fetch=Net(status=500), sleep=lambda s: None)
    assert found.status == "no_data" and found.text == recall.NO_DATA_OFFLINE["ru"]  # Cyrillic tells Russian, whatever the page's language
    assert [(s.place, s.outcome) for s in found.trail][:2] == [("documents", "untrusted"), ("online", "unreachable")]
    assert "did not answer" in found.trail[1].detail


def test_without_the_local_model_the_last_look_is_said_to_be_unavailable(kept, tmp_path):
    kept.add("My name is Majid.", reply())
    found = recall.ask_online("What is my name?", Checker(), kept, None, None, "en", None, root=tmp_path, fetch=Net("NO_ANSWER"), sleep=lambda s: None)
    assert found.status == "no_data" and [(s.place, s.outcome) for s in found.trail][-1] == ("local", "unavailable")


def test_an_answer_resting_on_the_persons_words_is_not_learned():
    def online(*stances):
        citations = [NS(stance=stance, collection=collection, document="d", place="", text="t") for stance, collection in stances]
        return NS(status="checked", report=NS(verdict="grounded", risk=0.1), text="Your name is Majid.", question="What is my name?", generator="g", citations=citations)

    assert learned.record_of(online(("supports", "conversation"))) is None
    assert learned.record_of(online(("supports", "conversation"), ("supports", "web"))) is None
    record = learned.record_of(online(("unrelated", "conversation"), ("supports", "web")))
    assert record is not None and len(record["sources"]) == 1


def test_only_what_the_page_shows_from_the_documents_is_kept():
    light = lambda *states: NS(status="light", light=[NS(status=s) for s in states], report=None)
    assert not memories.shown(NS(status="not_in_documents"))
    assert not memories.shown(NS(status="checked", report=NS(verdict="hallucinated")))
    assert memories.shown(NS(status="checked", report=NS(verdict="grounded")))
    assert not memories.shown(light("doubtful", "close")) and memories.shown(light("doubtful", "close", "close"))


def test_training_examples_are_the_full_checks_verdicts_beside_their_source(kept):
    supports = {"document": "Wikipedia", "text": "Completed in 1889.", "stance": "supports", "collection": "web"}
    against = {"document": "Wikipedia", "text": "It is 330 metres tall.", "stance": "contradicts", "collection": "web"}
    theirs = {"document": "Your words", "text": "My name is Majid.", "stance": "supports", "collection": "conversation"}
    kept.add("When was it completed?", reply("In 1889.", report=NS(verdict="grounded", risk=0.1), citations=[supports]))
    kept.add("How tall is it?", reply("It is 500 metres tall.", report=NS(verdict="hallucinated", risk=0.9), citations=[against]))
    kept.add("What is my name?", reply("Your name is Majid.", report=NS(verdict="grounded", risk=0.1), citations=[theirs]))
    kept.add("Is it nice?", reply("Yes.", status="light", report=None))
    examples = memories.training_examples(kept)
    assert [(e["question"], e["label"], e["source"]) for e in examples] == [("When was it completed?", 0, "Completed in 1889."), ("How tall is it?", 1, "It is 330 metres tall.")]
    assert set(examples[0]) >= {"set", "lang", "id", "question", "source", "answer", "label"} and examples[0]["set"] == "chat"


@pytest.fixture
def client(shelf, tmp_path):
    writer = Script("Your name is Majid [1].")
    with TestClient(create_app(FakeEngine(), ExampleStore(ROOT), root=tmp_path, load=False, library=shelf, generators={"local": writer})) as c:
        c.writer = writer
        yield c


def test_the_api_keeps_each_turn_asks_online_with_it_and_looks_again(client, monkeypatch):
    asked = []

    def online(question, engine, emit=None, cancelled=None, root=None, history=None, earlier="", told=None, **network):
        asked.append({"question": question, "history": history, "told": told})
        if question.startswith("My name"):
            return Answer(status="checked", question=question, searched_for=question, text="Nice to meet you, Majid.", generator="free-online:groq/x")
        return Answer(status="no_answer", question=question, searched_for=question, text="", generator="free-online:groq/x")

    monkeypatch.setattr(free, "answer_free", online)
    first = events(client.post("/api/ask/free", json={"question": "My name is Majid.", "local": "not_in_documents"}))[-1]
    assert first["answer"]["text"] == "Nice to meet you, Majid." and [s["place"] for s in first["answer"]["trail"]] == ["documents", "online"]
    second = events(client.post("/api/ask/free", json={"question": "What is my name?", "language": "en", "local": "not_in_documents"}))
    result = second[-1]["answer"]
    assert asked[1]["history"] == [{"role": "user", "content": "My name is Majid."}, {"role": "assistant", "content": "Nice to meet you, Majid."}]
    assert asked[1]["told"][0]["text"] == "My name is Majid."
    assert result["status"] == "checked" and result["text"] == "Your name is Majid [1]." and result["citations"][0]["collection"] == "conversation"
    assert any(e.get("stage") == "recall" for e in second) and second[-1]["learned"] is None
    listed = client.get("/api/memory").json()
    assert listed["count"] == 2 and [i["question"] for i in listed["items"]] == ["What is my name?", "My name is Majid."]
    assert client.delete(f"/api/memory/{listed['items'][0]['id']}").json()["removed"] == listed["items"][0]["id"]
    assert client.delete("/api/memory/999").status_code == 404
    assert client.delete("/api/memory").json() == {"removed": 1} and client.get("/api/memory").json()["count"] == 0


def test_the_page_tells_why_it_went_online_and_the_report_shows_where_the_guardian_looked():
    chat = (HTML / "js" / "chat.js").read_text(encoding="utf-8")
    assert 'local: rejected ? "untrusted" : "not_in_documents"' in chat and "history: history.slice(-8)" in chat
    assert "function trailHTML(a)" in chat and "${trailHTML(a)}" in chat and 'a.status === "no_data"' in chat
    assert 'event.stage === "recall"' in chat and "html.free.by.conversation" not in chat  # the label comes through FOUND_BY's key
    strings = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    blocks = strings.split('\n "')[1:]
    assert len(blocks) == 7
    keys = ["html.mem.recall", "html.mem.writing", "html.mem.tag", "html.mem.looked", "html.trail.title", "html.free.by.conversation",
            "html.mem.n.said", "html.mem.n.looked", "html.mem.n.lookedOffline", "html.mem.n.nothing", "html.mem.n.replied",
            *[f"html.trail.place.{p}" for p in ("documents", "online", "conversation", "local")],
            *[f"html.trail.out.{o}" for o in ("found", "nothing", "untrusted", "answered", "no_answer", "unreachable", "unavailable")]]
    for block in blocks:
        for key in keys:
            assert f'"{key}":' in block, (block[:4], key)


def test_the_package_leaves_the_conversation_on_this_computer():
    build = (ROOT / "scripts" / "build_portable.py").read_text(encoding="utf-8")
    assert '"data/web/memory"' in build and '"runtime/chat-training"' in build
