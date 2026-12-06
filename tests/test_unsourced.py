"""The offline agent's no-source path (rag/unsourced.py): under the lenient policy, a task no document and no
encyclopedia article holds gets the local model's own answer, two more answers drawn with sampling, and TG3's word on
how far they agree; such an answer is labelled and never "checked"."""

import json

from truth_guardian.rag import unsourced
from truth_guardian.rag.agent import run_agent
from truth_guardian.rag.library import MINE, Library

from test_rag_answer import Checker, Script
from test_rag_library import fake_encode

TASK = "When did the Eiffel Tower open?"


def low(pairs):
    return [0.1] * len(pairs)


def high(pairs):
    return [0.9] * len(pairs)


def test_the_first_answer_is_read_against_two_sampled_ones():
    writer = Script("The Eiffel Tower opened in 1889. It stands in Paris.", "It opened in 1889 in Paris.", "The tower opened in 1889.")
    asked = []
    memory = unsourced.remember(TASK, writer, "English", score=lambda pairs: asked.extend(pairs) or low(pairs))
    assert memory.text.startswith("The Eiffel Tower opened in 1889") and len(memory.samples) == 2
    assert writer.sampled == [(0.0, None), (unsourced.TEMPERATURE, 1), (unsourced.TEMPERATURE, 2)]
    assert len(asked) == 4 and asked[0] == ("It opened in 1889 in Paris.", "The Eiffel Tower opened in 1889.")
    assert memory.agree is True and memory.risk == 0.1 and [s.risk for s in memory.sentences] == [0.1, 0.1]
    assert "Write in English." in writer.asked[0][0]


def test_answers_that_do_not_bear_each_other_out_are_told_as_disagreeing():
    memory = unsourced.remember(TASK, Script("It opened in 1925.", "It opened in 1889.", "It opened in 1901."), score=high)
    assert memory.agree is False and memory.risk == 0.9


def test_a_model_that_does_not_know_says_so_and_is_not_asked_again():
    writer = Script("NOT_IN_DOCUMENTS")
    memory = unsourced.remember(TASK, writer, score=low)
    assert memory.text == "" and len(writer.asked) == 1 and memory.agree is None


def test_without_tg3_the_answers_are_shown_with_no_word_on_agreement(monkeypatch):
    monkeypatch.setattr(unsourced, "_score", lambda: None)
    memory = unsourced.remember(TASK, Script("It opened in 1889.", "1889.", "In 1889."))
    assert memory.text == "It opened in 1889." and memory.risk is None and memory.agree is None and len(memory.samples) == 2


def nothing_close(tmp_path, monkeypatch) -> Library:
    for name in ("LINES",):
        monkeypatch.setattr(f"truth_guardian.rag.library.{name}", {"en": 0.99})
    monkeypatch.setattr("truth_guardian.rag.library.LINE_OTHER_LANGUAGE", 0.99)
    monkeypatch.setattr("truth_guardian.rag.library.LINE_ACROSS_LANGUAGES", 0.99)
    books = Library(tmp_path / "library.sqlite", fake_encode)
    books.add("museum.txt", b"The Riverside Museum opened in 1950 next to the old bridge in the town.")
    return books


def move(tool: str, text: str = "") -> str:
    return json.dumps({"thought": "I will look this up.", "tool": tool, "input": text})


def test_the_lenient_agent_answers_what_nothing_holds_from_memory_and_never_checks_it(tmp_path, monkeypatch):
    monkeypatch.setattr(unsourced, "_score", lambda: low)
    books = nothing_close(tmp_path, monkeypatch)
    writer = Script(move("search", "Eiffel Tower opened"), move("finish", "NOT_IN_DOCUMENTS"), "It opened in 1889.", "In 1889.", "1889.")
    stages = []
    found = run_agent(TASK, books, Checker(), writer, (MINE,), policy="lenient", emit=lambda e: stages.append(e.get("stage")))
    assert found.status == "not_in_documents" and found.text == "The documents do not say."
    assert found.unsourced.text == "It opened in 1889." and found.unsourced.agree is True and unsourced.NOTE in found.notes
    assert "memory" in stages and "agreement" in stages
    books.close()


def test_the_strict_agent_does_not_answer_from_memory(tmp_path, monkeypatch):
    books = nothing_close(tmp_path, monkeypatch)
    writer = Script(move("search", "Eiffel Tower opened"), move("finish", "NOT_IN_DOCUMENTS"))
    found = run_agent(TASK, books, Checker(), writer, (MINE,), policy="strict")
    assert found.status == "not_in_documents" and found.unsourced is None and len(writer.asked) == 2
    books.close()
