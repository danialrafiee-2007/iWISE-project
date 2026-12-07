"""Asked its name in the chat, the Guardian answers from its own record, never from the documents (D-340): asked
"اسمت چیه" ("What is your name?"), the local model once answered with a line of a Persian document ("Is the Earth flat
or round?"), which the light check passed as close to that document."""

import pytest

from truth_guardian.rag import free, selfname
from truth_guardian.rag.library import PROJECT

from test_rag_answer import Checker, Script, not_checked, shelf  # noqa: F401 (shelf is a fixture)

EARTH = "1. ایا زمین تخت است یا گرد و کروی؟ زمین گرد است و به شکل کره‌ای کمی پخ در قطب‌ها است.".encode()


@pytest.mark.parametrize("question", [
    "What is your name?", "what's your name", "Who are you?", "Introduce yourself.",
    "اسمت چیه", "اسمت چیه؟", "اسم تو چیست؟", "نامت چیست", "تو کی هستی؟", "شما چه کسی هستید؟", "خودت را معرفی کن",
    "ما اسمك؟", "من أنت؟", "Comment tu t'appelles ?", "Quel est ton nom ?", "¿Cómo te llamas?", "¿Quién eres?",
    "Как тебя зовут?", "Кто ты?", "你叫什么名字？", "你是谁？",
])
def test_a_short_question_of_its_name_is_known_in_the_sites_languages(question):
    assert selfname.asks_name(question)


@pytest.mark.parametrize("question", [
    "What is the name of the river that flows through Paris?",
    "What are you doing?",
    "اسم پایتخت فرانسه چیست؟",
    "زمین تخت است یا گرد؟",
    "Please write your name in the form at the bottom of the page and then sign it with today's date.",
])
def test_other_questions_go_to_the_documents(question):
    assert not selfname.asks_name(question)


@pytest.mark.parametrize("code", sorted(selfname.ABOUT))
def test_the_record_in_each_language_names_truth_guardian_alone(code):
    said = selfname.record(code)
    assert said.startswith(selfname.NAME_LINE[code]) and selfname.ABOUT[code] in said
    assert selfname.names_in(said) == ["Truth Guardian"]
    for part in ("TG1", "TG7", "TG_AUDIO", "TG_IMAGE", "RAGTruth", "PsiloQA", "SQuAD", "iWISE 2026"):  # Kaggle is "کگل" in Persian
        assert part in said


def test_a_language_without_a_record_gets_the_english_one():
    assert selfname.record("de") == selfname.record("en")


def test_the_online_model_is_given_the_same_record():
    assert free.ABOUT == selfname.ABOUT["en"] and free.ABOUT_FA == selfname.ABOUT["fa"]


def test_asked_its_name_in_persian_it_says_truth_guardian_and_never_reads_the_documents(shelf):  # noqa: F811
    from truth_guardian.rag.answer import answer

    shelf.add("earth-fa.txt", EARTH)
    writer, guardian, seen = Script(), Checker(refuses=not_checked("language")), []
    found = answer("اسمت چیه", shelf, guardian, writer, emit=seen.append)
    assert writer.asked == []  # no rewriting, no writing: the local model is never asked
    assert found.text == selfname.record("fa") and "زمین" not in found.text
    assert found.generator == "Truth Guardian" and found.status == "light"
    assert [c.status for c in found.light] and all(c.status == "close" for c in found.light)
    assert [(c.document, c.collection) for c in found.citations] == [(selfname.RECORD_TITLE, PROJECT)]
    assert [e["stage"] for e in seen if e["type"] == "stage"] == ["search", "check"]


def test_asked_its_name_in_english_its_record_is_checked_against_itself(shelf):  # noqa: F811
    from truth_guardian.rag.answer import answer

    guardian = Checker()
    found = answer("What is your name?", shelf, guardian, Script())
    assert found.status == "checked" and found.text == selfname.record("en") and found.report.verdict == "grounded"
    sample = guardian.samples[0]
    assert sample.answer == found.text and [d.text for d in sample.documents] == [found.text]
    assert [d.origin for d in sample.documents] == [selfname.RECORD_TITLE] and "not from the documents" in found.notes[0]


def test_the_page_says_the_note_in_its_own_languages():
    import re

    from truth_guardian.rag.answer import SELF_NOTE
    from truth_guardian.web.engine import ROOT

    js = ROOT / "src" / "truth_guardian" / "web" / "static_html" / "js"
    chat = (js / "chat.js").read_text(encoding="utf-8")
    pattern = re.search(r"\[/(\^asked its name[^/]*)/, \(\) => tr\(\"html\.self\.n\.record\"\)\]", chat)
    assert pattern and re.match(pattern.group(1), SELF_NOTE)
    assert (js / "i18n.js").read_text(encoding="utf-8").count('"html.self.n.record":') == 7
