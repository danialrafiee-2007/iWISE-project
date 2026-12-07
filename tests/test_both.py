"""The home page's online answer and the Guardian's own, written at the same time, each checked and compared (D-341).
The network, the encyclopedia, the local model and the Guardian's check are stand-ins here."""

import json
import re
from pathlib import Path

import pytest

from truth_guardian.heal import Healing
from truth_guardian.rag import both, free, selfname
from truth_guardian.rag.encyclopedia import Page
from truth_guardian.report import ClaimReport, Evidence, Report
from truth_guardian.text import split_sentences

from test_rag_answer import Script, shelf  # noqa: F401 (shelf is a fixture)
from test_web_api import events

QUESTION = "When did Anne Frank die?"
WRONG = "Anne Frank died in 1950 at Bergen-Belsen."
OURS = "Anne Frank died in February 1945 [1]."
ARTICLE = "Anne Frank was a German-born diarist. She died of typhus in February 1945 at the Bergen-Belsen camp."


class Judge:
    """Stands in for the Guardian's check: a sentence holding a year its sources hold is supported, one holding a year
    they do not hold contradicted, any other unsupported. It names the models it loaded, as the engine does."""

    loaded = ["fusion model, the judge over every signal", "TG2 Persian check (detector trained for Persian)"]
    details = {"fusion model, the judge over every signal": "20261128-094628-ensemble-p3-p4; reads lexical, p3, p4"}

    def __init__(self):
        self.samples = []

    def analyze(self, sample, cancelled=None, **more):
        self.samples.append(sample)
        documents = [d.text for d in sample.documents if d.source != "question"]
        claims = []
        for s in split_sentences(sample.answer):
            years = re.findall(r"\b1[89]\d\d\b", s.text)
            holding = [i for i, d in enumerate(documents, 1) if any(y in d for y in years)]
            status = "unsupported" if not years else "supported" if holding else "contradicted"
            at = holding[0] if holding else next((i for i, d in enumerate(documents, 1) if re.search(r"\b1[89]\d\d\b", d)), 1)
            claims.append(ClaimReport(start=s.start, end=s.end, text=s.text, status=status, risk=0.9 if status == "contradicted" else 0.1,
                                      explanation="x", action="keep" if status == "supported" else "verify", evidence=Evidence(document_id=f"source{at}", text="x")))
        wrong = any(c.status == "contradicted" for c in claims)
        return Report(id=sample.id, verdict="hallucinated" if wrong else "grounded", risk=0.8 if wrong else 0.1, response_threshold=0.4, sentence_threshold=0.3, claims=claims)

    def heal(self, sample, cancelled=None, **more):
        return Healing(sample.answer, [self.analyze(sample)], [])


class Encyclopedia:
    """Holds the article "Anne Frank" by its title; a search finds it too, and "Otto Frank" after it."""

    def __init__(self, text=ARTICLE):
        self.text, self.asked = text, []

    def installed(self):
        return True

    def paths(self):
        return [Path("wikipedia_en_top_nopic_2026-09.zim"), Path("wikipedia_en_all_mini_2026-09.zim")]

    def article(self, title, lead):
        self.asked.append(("article", title))
        return Page("Anne Frank", "/content/top/Anne_Frank", "top", self.text) if title == "Anne Frank" else None

    def search(self, query, k, lead):
        self.asked.append(("search", query))
        return [Page("Anne Frank", "/content/top/Anne_Frank", "top", self.text), Page("Otto Frank", "/content/top/Otto_Frank", "top", "Otto Frank was her father.")][:k]


class Net:
    """The online models: the answer, or the article titles asked for the encyclopedia; every other address answers 404."""

    def __init__(self, reply=WRONG, words="Anne Frank", down=False):
        self.reply, self.words, self.down, self.asked = reply, words, down, []

    def __call__(self, url, data=None, headers=None, timeout=None):
        if "pollinations" in url or "chat/completions" in url:
            self.asked.append(data)
            if self.down:
                return 500, "down"
            reply = self.words if data["messages"][0]["content"] == both.QUERY_SYSTEM else self.reply
            return 200, json.dumps({"choices": [{"message": {"content": reply}}]})
        return 404, ""


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(free, "_wiki_kept", {})
    monkeypatch.setattr(free, "_countries", {})
    monkeypatch.setattr(free, "supported_by", lambda *a, **k: False)  # the light check's encoder is not loaded here


def test_both_answers_are_written_at_once_checked_and_compared(shelf, tmp_path):  # noqa: F811
    engine, book, net, seen = Judge(), Encyclopedia(), Net(), []
    found = both.ask_both(QUESTION, engine, shelf, Script(OURS), emit=seen.append, root=tmp_path, encyclopedia=book, fetch=net, sleep=lambda s: None)
    # Online: the free model's answer, its wrong year found against the Guardian's own sources.
    assert found.online.text == WRONG and found.online.generator == "free-online:pollinations/openai-fast"
    assert found.online.status == "checked" and found.online.report.verdict == "hallucinated"
    titles = {c.document: c for c in found.online.citations}
    assert titles["Encyclopedia: Anne Frank"].found_by == "guardian" and any(t.startswith("Document: frank.txt") for t in titles)
    assert found.online.notes[0] == free.BOTH_NOTE
    # The Guardian's own: written by the local model from the encyclopedia and the documents, and checked.
    assert found.guardian.text == OURS and found.guardian.generator == "script" and found.guardian.report.verdict == "grounded"
    assert found.guardian.citations[0].document == "Encyclopedia: Anne Frank" and found.guardian.citations[0].collection == both.ENCYCLOPEDIA
    # The article the online model named is opened by its title, for an English question too.
    assert book.asked == [("article", "Anne Frank")] and found.query == "Anne Frank" and found.articles == ["Anne Frank"]
    assert len([asked for asked in net.asked if asked["messages"][0]["content"] == both.QUERY_SYSTEM]) == 1
    # Compared: the online sentence disputed by the Guardian's own, and contradicted by the sources.
    assert found.comparison.verdict == "disagree"
    assert [(c.text, c.status, c.sources) for c in found.comparison.online] == [(WRONG, "disputed", "contradicted")]
    assert [c.status for c in found.comparison.guardian] == ["disputed"] and found.comparison.guardian[0].sources == "supported"
    # Each event says its side; the models that worked are named with their versions.
    assert {e.get("side") for e in seen} == {"online", "guardian", "compare"}
    used = {m.part: m.model for m in found.models}
    assert used["online model"] == "pollinations/openai-fast" and "wikipedia_en_top_nopic_2026-09.zim" in used["offline encyclopedia"]
    assert used["fusion model, the judge over every signal"].startswith("20261128-094628-ensemble-p3-p4")


def test_answers_that_agree_are_said_to_agree(shelf, tmp_path):  # noqa: F811
    found = both.ask_both(QUESTION, Judge(), shelf, Script(OURS), root=tmp_path, encyclopedia=Encyclopedia(), fetch=Net(reply="Anne Frank died in 1945."), sleep=lambda s: None)
    assert found.online.report.verdict == "grounded" and found.comparison.verdict == "agree"
    assert [c.status for c in found.comparison.online] == ["agreed"] and [c.status for c in found.comparison.guardian] == ["agreed"]


def test_a_question_in_another_language_opens_the_articles_the_online_model_names_in_english(shelf, tmp_path):  # noqa: F811
    book, net = Encyclopedia(), Net(reply="آنه فرانک در سال ۱۹۴۵ درگذشت.", words="Anne Frank | Bergen-Belsen concentration camp")
    found = both.ask_both("آنه فرانک کی درگذشت؟", Judge(), shelf, Script("آنه فرانک در فوریه 1945 درگذشت [1]."), root=tmp_path, encyclopedia=book, fetch=net, sleep=lambda s: None)
    assert found.query == "Anne Frank | Bergen-Belsen concentration camp"
    asked = [a for a in net.asked if a["messages"][0]["content"] == both.QUERY_SYSTEM]
    assert len(asked) == 1 and "آنه فرانک کی درگذشت؟" in asked[0]["messages"][1]["content"] and asked[0]["temperature"] == 0
    # The title no file has is searched for, and an article already read is not read twice.
    assert book.asked == [("article", "Anne Frank"), ("article", "Bergen-Belsen concentration camp"), ("search", "Bergen-Belsen concentration camp")]
    assert found.articles == ["Anne Frank", "Otto Frank"]


def test_the_articles_named_come_first_and_an_english_question_with_no_titles_is_searched_as_it_is():
    book = Encyclopedia()
    assert [p.title for p in both.look_up("Bergen-Belsen | Anne Frank", book)] == ["Anne Frank", "Otto Frank"]
    assert book.asked[:2] == [("article", "Bergen-Belsen"), ("article", "Anne Frank")]
    book = Encyclopedia()
    assert [p.title for p in both.look_up(QUESTION, book)] == ["Anne Frank", "Otto Frank"] and book.asked[-1] == ("search", QUESTION)
    assert both.look_up(None, book) == [] and both.look_up("Anne Frank", None) == []


@pytest.mark.parametrize("words, expected", [
    ("Anne Frank | Otto Frank", "Anne Frank | Otto Frank"), ("<think>x</think> Eiffel Tower.", "Eiffel Tower"),
    ("Eiffel Tower | Gustave Eiffel | Paris |", "Eiffel Tower | Gustave Eiffel | Paris"),  # as gpt-oss-120b wrote it
    ("São Paulo | Kurt Gödel", "São Paulo | Kurt Gödel"), ("آنه فرانک", None),
])
def test_only_english_titles_are_taken_for_the_encyclopedia(tmp_path, words, expected):
    assert both.english_query("آنه فرانک کی درگذشت؟", [], tmp_path, Net(words=words)) == expected


def test_with_no_words_from_a_model_an_english_question_is_searched_as_it_is_and_another_not_at_all(tmp_path):
    assert both.english_query(QUESTION, [], tmp_path, Net(down=True)) == QUESTION
    assert both.english_query("آنه فرانک کی درگذشت؟", [], tmp_path, Net(down=True)) is None


def test_a_document_passage_sharing_no_words_with_the_online_answer_is_not_checked_against(shelf, tmp_path):  # noqa: F811
    shelf.add("limits.txt", b"Wikipedia had refused a fast trial as too many requests, so at most two requests go to it at once.")
    found = both.ask_both(QUESTION, Judge(), shelf, Script(OURS), root=tmp_path, encyclopedia=Encyclopedia(), fetch=Net(), sleep=lambda s: None)
    titles = [c.document for c in found.online.citations]
    assert any(t.startswith("Document: frank.txt") for t in titles) and not any("limits.txt" in t for t in titles)


def test_a_follow_up_is_put_in_english_with_the_latest_turns(tmp_path):
    net = Net()
    history = [{"role": "user", "content": "آنه فرانک که بود؟"}, {"role": "assistant", "content": "یک خاطره‌نویس."}]
    both.english_query("کی درگذشت؟", history, tmp_path, net)
    assert "Conversation so far:" in net.asked[0]["messages"][1]["content"] and "یک خاطره‌نویس." in net.asked[0]["messages"][1]["content"]


def test_without_an_online_answer_the_guardians_own_is_given_and_the_reason_noted(shelf, tmp_path):  # noqa: F811
    found = both.ask_both(QUESTION, Judge(), shelf, Script(OURS), root=tmp_path, encyclopedia=Encyclopedia(), fetch=Net(down=True), sleep=lambda s: None)
    assert found.online is None and found.comparison is None and found.guardian.text == OURS
    assert found.notes and found.notes[0].startswith("online: ")


def test_without_the_encyclopedia_the_guardian_answers_from_the_documents(shelf, tmp_path):  # noqa: F811
    found = both.ask_both(QUESTION, Judge(), shelf, Script("Anne Frank died in February 1945 [1]."), root=tmp_path, encyclopedia=None, fetch=Net(), sleep=lambda s: None)
    assert found.articles == [] and found.guardian.citations[0].document == "frank.txt"
    assert "offline encyclopedia" not in {m.part for m in found.models}


def test_asked_its_name_the_record_answers_and_nothing_is_asked_online(shelf, tmp_path):  # noqa: F811
    net, writer = Net(), Script()
    found = both.ask_both("اسمت چیه", Judge(), shelf, writer, root=tmp_path, encyclopedia=Encyclopedia(), fetch=net)
    assert found.online is None and found.guardian.text == selfname.record("fa") and net.asked == [] and writer.asked == []


class Files:
    """The library's side of the files added with a question."""

    def picture(self, document_id):
        return b"\x89PNG\r\n\x1a\nimage" if document_id == 2 else None

    def passages_of(self, document_id):
        from truth_guardian.rag.library import Passage

        if document_id == 1:
            return [Passage("Hello, this is the museum's guide.", None, "0:00", "transcript")]
        return [Passage("OPEN 9-17", None, None, "ocr"), Passage("A door with a sign", None, None, "description")]


def test_the_files_added_with_the_question_say_what_they_hold_and_give_their_image():
    picture, said = both.attached_of(Files(), [1, 2])
    assert picture.startswith(b"\x89PNG") and said == "Hello, this is the museum's guide.\nOPEN 9-17"


def test_what_the_files_say_goes_to_the_online_model_with_the_question(tmp_path):
    net = Net(reply="The museum opens at 9.")
    free.answer_free("When does it open?", Judge(), root=tmp_path, fetch=net, sleep=lambda s: None, attached="OPEN 9-17")
    assert (free.ATTACHED + "OPEN 9-17") in net.asked[0]["messages"][0]["content"]


def test_an_image_added_with_the_question_is_answered_by_an_online_vision_model(tmp_path, monkeypatch):
    monkeypatch.setenv("TG_SECOND_OPINION", "1")
    (tmp_path / free.SETTINGS_FILE).write_text("GROQ_API_KEY=test-key\n", encoding="utf-8")
    sent = []

    def net(url, data=None, headers=None, timeout=None):
        sent.append(data)
        if "chat/completions" in url:
            return 200, json.dumps({"choices": [{"message": {"content": "The sign says the museum opens at 9.\nTEXT IN IMAGE: OPEN 9-17"}}]})
        return 404, ""

    a = free.answer_free("When does it open?", Judge(), root=tmp_path, fetch=net, sleep=lambda s: None, picture=b"\x89PNG\r\n\x1a\nimage")
    assert a.generator == "free-online:groq/qwen/qwen3.8-27b" and a.text == "The sign says the museum opens at 9."
    image = sent[0]["messages"][1]["content"][1]
    assert image["type"] == "image_url" and image["image_url"]["url"].startswith("data:image/png;base64,")


def test_the_page_asks_both_at_once(monkeypatch):
    """/api/ask/both streams each side's steps and gives both answers, the comparison and the models (D-341)."""
    from fastapi.testclient import TestClient

    from truth_guardian.rag.answer import Answer
    from truth_guardian.web.app import create_app
    from truth_guardian.web.engine import ROOT
    from truth_guardian.web.examples import ExampleStore
    from test_web_api import FakeEngine

    asked = {}

    def ask(question, engine, library, writer, memory, history, language, emit, cancelled, **more):
        asked.update(question=question, history=history, attached=more["attached"])
        emit({"type": "stage", "stage": "online", "side": "online"})
        online = Answer(status="checked", question=question, searched_for=question, text="She died in 1945.", generator="free-online:groq/x")
        return both.Both(question=question, online=online, guardian=online.model_copy(update={"generator": "local"}), models=[both.Used(part="online model", model="groq/x")])

    monkeypatch.setattr(both, "ask_both", ask)
    with TestClient(create_app(FakeEngine(), ExampleStore(ROOT), load=False)) as client:
        got = events(client.post("/api/ask/both", json={"question": "When did she die?", "history": [{"role": "user", "content": "Anne Frank?"}], "attached": [3]}))
    assert got[0] == {"type": "stage", "stage": "online", "side": "online"}
    result = got[-1]
    assert result["type"] == "result" and result["both"]["online"]["text"] == "She died in 1945." and result["both"]["models"][0]["model"] == "groq/x"
    assert asked == {"question": "When did she die?", "history": [{"role": "user", "content": "Anne Frank?"}], "attached": [3]}


def test_the_chat_shows_the_online_answer_alone_and_the_guardians_report_holds_the_rest():
    """D-341, the owner's word: the chat shows only the online answer (the Guardian's own when none came online), each
    side's step told while both are written; the Guardian's report holds the online answer's check, the Guardian's own
    answer with its marked sentences and sources, every sentence compared, the encyclopedia's search and the models."""
    from truth_guardian.web.engine import ROOT

    js = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"
    chat = (js / "chat.js").read_text(encoding="utf-8")
    assert "function showBoth" not in chat and "inLang(told, () => showAnswer(box, main));" in chat and "const main = shownOf(pair);" in chat
    cards = chat[chat.index("  function bothCards(pair, shown) {"):chat.index("  // last: { question, lang }")]
    for part in ("html.both.noOnline", "html.both.guardianTitle", "markedHTML(own)", "sourcesHTML(own)", "compareHTML(pair.comparison)", "html.both.query", "html.both.models"):
        assert part in cards, part
    asked = chat[chat.index("  async function askBoth("):chat.index("  // ---- \"Truth Guardian check\"")]
    assert '"/api/ask/both"' in asked and "attached: sent" in asked and "err.status === 404 || err.status === 405" in asked
    for step in ("html.both.o.asking", "html.both.o.sources", "html.both.o.check", "html.both.g.search", "html.both.g.encyclopedia", "html.both.g.write", "html.both.g.check", "html.both.compare"):
        assert step in asked, step
    # The question goes to both before anything else; the earlier way stays for a server started before D-341.
    submit = chat[chat.index('form.addEventListener("submit"'):]
    assert submit.index("askBoth(question, code, box, ans)") < submit.index('stream("/api/ask", {')
    assert "${last.both ? bothCards(last.both, last.answer) : \"\"}" in chat and "html.both.models" in chat
    words = (js / "i18n.js").read_text(encoding="utf-8")
    for key in ("html.both.noOnline", "html.both.guardianTitle", "html.both.c.disagree", "html.both.models", "html.both.n.main"):
        assert words.count(f'"{key}":') == 7, key
    style = (js.parent / "css" / "style.css").read_text(encoding="utf-8")
    assert "mark.said.contradicted" in style and ".both-compare" in style
