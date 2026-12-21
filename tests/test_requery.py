"""The question queue and its bot (D-361): every question the conversation got no answer for, or whose answer the
Guardian flagged, waits once in a queue; a bot asks it again online, one at a time, at once and whoever uses the site
(D-449), has the Guardian check the answer, keeps a right one to be given offline, and keeps every try, right or wrong."""

import json
import re
from types import SimpleNamespace as NS

import pytest

from truth_guardian.rag import improve, learned, memory as memories, requery
from truth_guardian.rag.generators import NotAvailable
from truth_guardian.web.engine import ROOT, Cancelled

from test_rag_library import fake_encode

HTML = ROOT / "src" / "truth_guardian" / "web" / "static_html"


def said(text: str, status: str = "checked", generator: str = "local", verdict=None, risk=None, citations=()) -> dict:
    """An answer as the page showed it, kept in the conversation."""
    return {"text": text, "status": status, "generator": generator, "report": NS(verdict=verdict, risk=risk) if verdict or risk else None,
            "citations": list(citations)}


def mine(title: str = "notes.txt") -> dict:
    return {"document": title, "place": "", "text": "a passage", "stance": "supports", "collection": "mine"}


def online(question: str, text: str = "Gustave Eiffel's company built it, finished in 1889.", verdict: str = "grounded", stance: str = "supports",
           status: str = "checked") -> NS:
    """The online model's answer, as free.answer_free returns it, checked."""
    cited = [NS(stance=stance, document="Wikipedia (en): Eiffel Tower", place="https://en.wikipedia.org/wiki/Eiffel_Tower",
                text="The tower was built by Gustave Eiffel's company and finished in 1889.", collection="web")]
    return NS(status=status, question=question, text=text, generator="free-online:groq/llama", identity=None, citations=cited,
              report=NS(verdict=verdict, risk=0.1 if verdict == "grounded" else 0.9, claims=[]))


@pytest.fixture
def kept(tmp_path):
    memory = memories.open_memory(tmp_path, fake_encode)
    yield memory
    memory.close()


@pytest.fixture
def queue(tmp_path):
    found = requery.open_queue(tmp_path)
    yield found
    found.close()


def test_each_failed_question_waits_once_and_the_others_never(kept, queue):
    for _ in range(3):
        kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    kept.add("How tall is the Eiffel Tower", said("It is 900 metres.", generator="free-online:groq/x", verdict="hallucinated", risk=0.9))
    kept.add("When did the Berlin wall fall", said("", status="no_data", generator=None))
    kept.add("When did the Berlin wall fall", said("In 1989.", verdict="grounded", risk=0.1, citations=[mine("berlin.txt")]))  # answered here since
    kept.add("Where is Paris", said("In France.", generator="free-online:groq/x", verdict="grounded", risk=0.1, citations=[mine()]))  # fine
    assert queue.sync(kept) == 2
    found = queue.report(True)
    assert [(q["question"], q["kind"], q["asked"], q["state"]) for q in sorted(found["items"], key=lambda q: q["id"])] == [
        ("Who built the Eiffel Tower", "unanswered", 3, "waiting"), ("How tall is the Eiffel Tower", "flagged", 1, "waiting")]
    assert found["items"][-1]["first_answer"] == "" and found["count"] == 2 and found["states"]["waiting"] == 2
    # Each turn is read once: nothing new, nothing added; the same question failing again joins its own.
    assert queue.sync(kept) == 0
    kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    assert queue.sync(kept) == 0 and {q["question"]: q["asked"] for q in queue.report(True)["items"]}["Who built the Eiffel Tower"] == 4
    # Answered on this computer before the bot asked it: answered here, and the bot does not ask it.
    kept.add("How tall is the Eiffel Tower", said("It is 330 metres.", verdict="grounded", risk=0.1, citations=[mine("tower.txt")]))
    queue.sync(kept)
    assert {q["question"]: q["state"] for q in queue.report(True)["items"]} == {"Who built the Eiffel Tower": "waiting", "How tall is the Eiffel Tower": "answered"}
    assert queue.due()["question"] == "Who built the Eiffel Tower"


def bot_for(queue, answers, kept_records, clock, ready=lambda: True, up=lambda: True, files=None, sync=None, mend=None):
    asked = []

    def ask(question, cancelled):
        asked.append(question)
        found = answers.pop(0)
        if isinstance(found, BaseException):
            raise found
        return found(question, cancelled) if callable(found) else found

    def keep(record):
        kept_records.append(record)
        return True

    made = requery.Bot(queue, ask, keep, ready, up, sync=sync, files=files, clock=lambda: clock[0], mend=mend)
    made.asked = asked
    return made


def test_a_right_answer_is_kept_to_be_given_offline_and_the_question_leaves_the_queue(kept, queue):
    kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    queue.sync(kept)
    clock, records = [1000.0], []
    bot = bot_for(queue, [online("Who built the Eiffel Tower")], records, clock)
    assert bot.step() == "right" and bot.asked == ["Who built the Eiffel Tower"]
    assert records and records[0]["question"] == "Who built the Eiffel Tower" and records[0]["sources"][0]["title"] == "Wikipedia (en): Eiffel Tower"
    item = queue.report(True)["items"][0]
    assert item["state"] == "right" and item["tries"] == 1 and item["next"] is None
    assert [(a["right"], a["why"], a["kept"], a["generator"], a["verdict"]) for a in item["attempts"]] == [(True, None, True, "free-online:groq/llama", "grounded")]
    assert item["attempts"][0]["sources"][0]["stance"] == "supports"
    # D-449: no rest after a try; the very next look finds nothing left to ask.
    assert bot.step() == "nothing"


def test_a_wrong_answer_is_asked_again_at_once_and_after_three_stays_unresolved_until_asked_again(kept, queue):
    kept.add("What is the colour of my car", said("", status="no_data", generator=None))
    queue.sync(kept)
    clock = [1000.0]
    question = "What is the colour of my car"
    bot = bot_for(queue, [online(question, status="no_answer", text=""), online(question, verdict="hallucinated"),
                          online(question, stance="contradicts")], [], clock)
    assert bot.step() == "wrong"
    item = queue.report(True)["items"][0]
    assert item["state"] == "waiting" and item["tries"] == 1 and item["next"] is None
    # D-449: asked again at the bot's next look, with no hour or rest between the tries.
    assert bot.step() == "wrong"
    assert bot.step() == "wrong"
    item = queue.report(True)["items"][0]
    assert item["state"] == "unresolved" and item["tries"] == requery.TRIES == 3
    assert [(a["right"], a["why"]) for a in item["attempts"]] == [(False, "no_answer"), (False, "not_found"), (False, "contradicted")]  # D-464: no source says otherwise
    clock[0] += 10**6
    assert bot.step() == "nothing"
    # The person asks it again: it waits again, its earlier tries kept.
    kept.add("What is the colour of my car", said("", status="no_data", generator=None))
    queue.sync(kept)
    item = queue.report(True)["items"][0]
    assert item["state"] == "waiting" and item["tries"] == 0 and len(item["attempts"]) == 3


def test_the_bot_asks_once_the_models_are_loaded_and_online_and_only_its_own_stop_ends_a_try(kept, queue):
    kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    queue.sync(kept)
    clock = [1000.0]
    loading = bot_for(queue, [], [], clock, ready=lambda: False)
    assert loading.step() == "loading" and loading.asked == []  # the Guardian could not check an answer yet
    offline = bot_for(queue, [], [], clock, up=lambda: False)
    assert offline.step() == "offline" and offline.asked == []
    assert offline.step() == "offline"  # D-449: no rest, it looks again at its next look
    down = bot_for(queue, [NotAvailable("no free service answered")], [], clock)
    assert down.step() == "offline" and queue.report(True)["items"][0]["tries"] == 0

    def stopped(question, cancelled):
        bot.stop()  # the app closes while the bot asks (a person's request no longer stops it, D-449)
        assert cancelled.is_set()
        raise Cancelled()

    bot = bot_for(queue, [stopped], [], clock)
    assert bot.step() == "stopped" and bot.asking is None
    assert queue.report(True)["items"][0]["tries"] == 0 and queue.report(True)["items"][0]["attempts"] == []
    # A try that fails for another reason is a wrong try, so a question that always fails ends unresolved.
    broken = bot_for(queue, [RuntimeError("the check broke")], [], clock)
    assert broken.step() == "wrong" and queue.report(True)["items"][0]["attempts"][0]["why"] == "error"


def test_the_bot_reads_new_turns_and_tries_a_failed_file_first(kept, queue):
    clock, tried = [1000.0], []

    def files():
        tried.append(1)
        return len(tried) == 1  # one file was waiting: tried once, then none

    bot = bot_for(queue, [online("Who built the Eiffel Tower")], [], clock, files=files, sync=lambda: queue.sync(kept))
    kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    assert bot.step() == "file" and queue.report(True)["count"] == 1 and bot.asked == []
    assert bot.step() == "right" and bot.asked == ["Who built the Eiffel Tower"] and len(tried) == 2


def test_why_a_try_is_wrong_is_said_in_the_order_learned_keeps_it():
    q = "Who built the Eiffel Tower"
    assert requery.judge(online(q)) == (True, "")
    assert requery.judge(online(q, status="no_answer", text="")) == (False, "no_answer")
    assert requery.judge(online(q, status="light")) == (False, "unchecked")
    # D-464: "made up" only when a source says otherwise; a claim no source holds is "not found in the sources".
    assert requery.judge(online(q, verdict="hallucinated")) == (False, "not_found")
    assert requery.judge(online(q, verdict="hallucinated", stance="contradicts")) == (False, "made_up")
    assert requery.judge(online(q, verdict="uncertain")) == (False, "not_grounded")
    assert requery.judge(online(q, stance="contradicts")) == (False, "contradicted")
    assert requery.judge(online(q, stance="unrelated")) == (False, "unsupported")
    assert requery.judge(online(q, text="ساخت آن را شرکت گوستاو ایفل انجام داد.")) == (False, "language")
    itself = online(q)
    itself.identity = NS(claims=["I am Llama."])
    assert requery.judge(itself) == (False, "about_itself")
    theirs = online(q)
    theirs.citations[0].collection = memories.CONVERSATION
    assert requery.judge(theirs) == (False, "theirs")
    assert learned.record_of(theirs) is None


def test_the_page_shows_the_counts_alone_to_anyone_but_the_owner(kept, queue, tmp_path):
    kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    queue.sync(kept)
    theirs = queue.report(False)
    assert theirs["count"] == 1 and theirs["states"]["waiting"] == 1 and theirs["items"] == [] and theirs["max_tries"] == 3
    whole = improve.report(kept, None, improve.RetryQueue(tmp_path / "retry"), False, [], queue.report(True))
    assert whole["requery"]["count"] == 1 and whole["requery"]["items"] == []


def test_every_reason_and_state_has_its_words_in_the_seven_languages():
    text = (HTML / "js" / "i18n.js").read_text(encoding="utf-8")
    reasons = set(requery.WHY)
    for key in [*(f"why.{r}" for r in reasons), *(f"q.{s}" for s in requery.STATES), "kind.unanswered", "kind.flagged", "requery.t", "requery.h"]:
        assert len(re.findall(rf'^  "html\.improve\.{re.escape(key)}":', text, re.M)) == 7, key
    assert set(requery.QUEUED) <= set(improve.KINDS)


def test_the_page_gets_the_questions_fifty_at_a_time_from_where_it_asks(queue):
    # D-459, D-462: a long queue (the encyclopedia bot's questions) is sent fifty at a time, newest first, from start.
    for n in range(60):
        queue._db.execute("INSERT INTO questions (question, language, kind, first_answer, turns, asked_at, last_at, state, tries, next_at, vector)"
                          " VALUES (?, 'en', 'unanswered', '', '[0]', ?, ?, 'waiting', 0, 0, ?)",
                          (f"Question {n}", f"2026-12-19 01:{n:02d}", f"2026-12-19 01:{n:02d}", b"\0\0\0\0"))
    queue._db.commit()
    first = queue.report(True)
    assert first["count"] == 60 and len(first["items"]) == requery.SHOWN == 50 and first["items"][0]["question"] == "Question 59"
    older = queue.report(True, 50)
    assert older["count"] == 60 and len(older["items"]) == 10 and older["items"][0]["question"] == "Question 9"


def test_the_queue_counts_how_many_questions_joined_it_in_each_hour(queue):
    # D-461: About's candles of the questions asked again online, an hour each.
    for n, at in enumerate(["2026-12-19 01:05", "2026-12-19 01:40", "2026-12-19 02:10"]):
        queue._db.execute("INSERT INTO questions (question, language, kind, first_answer, turns, asked_at, last_at, state, tries, next_at, vector)"
                          " VALUES (?, 'en', 'unanswered', '', '[0]', ?, ?, 'waiting', 0, 0, ?)", (f"Q{n}", at, at, b"\0\0\0\0"))
    queue._db.commit()
    assert queue.growth() == {"2026-12-19 01": 2, "2026-12-19 02": 1}


def test_a_wrong_answer_the_guardian_mends_is_kept_with_its_wrong_part_and_the_right_one(queue, kept):
    """D-466: an online answer right but for one part ("Bram Coulter" for Bram Cohen) was thrown away whole. The Guardian
    mends it (heal.py: the source's name in place of the wrong one); when the mended answer is judged grounded it is
    taken and kept, and the try keeps what the model said, the mended answer and each change, so the page strikes the
    wrong part through and writes the right one beside it."""
    q = "What is BitTorrent"
    kept.add(q, said("", status="no_data", generator=None))
    queue.sync(kept)
    said_ = "BitTorrent is a peer-to-peer protocol. It was created by Bram Coulter in 2001."
    wrong = online(q, text=said_, verdict="hallucinated", stance="contradicts")
    fixed = online(q, text="BitTorrent is a peer-to-peer protocol. It was created by Bram Cohen in 2001.")
    mended = []

    def mend(found, cancelled):
        mended.append(found.text)
        return fixed, [{"original": "Bram Coulter", "new": "Bram Cohen", "reason": "replaced with the value in the sources"}]

    records = []
    bot = bot_for(queue, [wrong], records, [1000.0], mend=mend)
    assert bot.step() == "right" and mended == [said_]
    attempt = queue.report(True)["items"][0]["attempts"][0]
    assert attempt["right"] and attempt["kept"] and attempt["answer"] == said_
    assert attempt["healed"] == fixed.text and attempt["changes"][0]["new"] == "Bram Cohen"
    assert records and records[0]["answer"] == fixed.text


def test_an_answer_the_guardian_cannot_mend_stays_wrong(queue, kept):
    q = "What is BitTorrent"
    kept.add(q, said("", status="no_data", generator=None))
    queue.sync(kept)
    bot = bot_for(queue, [online(q, verdict="hallucinated")], [], [1000.0], mend=lambda found, cancelled: (None, []))
    assert bot.step() == "wrong"
    attempt = queue.report(True)["items"][0]["attempts"][0]
    assert not attempt["right"] and attempt["healed"] is None and attempt["changes"] == []


def test_an_answer_the_mending_takes_as_it_stands_is_right_with_nothing_struck(queue, kept):
    """D-467: the mending gives the answer back unchanged when it is nearly right as it stands (no part taken out); the
    try is right, kept with no change shown."""
    q = "What is Rum and Coke"
    kept.add(q, said("", status="no_data", generator=None))
    queue.sync(kept)
    answer = online(q, verdict="uncertain")
    records = []
    bot = bot_for(queue, [answer], records, [1000.0], mend=lambda found, cancelled: (found, []))
    assert bot.step() == "right"
    attempt = queue.report(True)["items"][0]["attempts"][0]
    assert attempt["right"] and attempt["changes"] == [] and attempt["answer"] == answer.text


def test_the_bots_questions_and_the_state_of_each_persons_question_are_read_for_the_lists(queue, kept):
    """D-468: the Improvement lists show the encyclopedia bot's questions with their first answer, and each person's
    question with where the bot's asking it again stands."""
    import struct

    queue._db.execute("INSERT INTO questions (question, language, kind, status, verdict, risk, generator, first_answer, turns, asked_at, last_at, state, tries,"
                      " next_at, vector) VALUES (?, 'en', 'unanswered', NULL, NULL, NULL, NULL, '', '[0]', ?, ?, 'waiting', 0, 0, ?)",
                      ("What is BitTorrent?", "2026-12-19 05:00", "2026-12-19 05:00", struct.pack("<f", 0.0)))
    queue._db.commit()
    assert queue.bots()[0]["first"] is None
    bot = bot_for(queue, [online("What is BitTorrent?", verdict="hallucinated")], [], [1000.0])
    assert bot.step() == "wrong"
    found = queue.bots()
    assert [(b["question"], b["state"], b["first"]["verdict"]) for b in found] == [("What is BitTorrent?", "waiting", "hallucinated")]
    kept.add("What is the colour of my car", said("", status="no_data", generator=None))
    queue.sync(kept)
    assert set(queue.states().values()) == {"waiting"} and kept.turns()[-1].id in queue.states()


def bot_day(folder, day, *questions):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{day}.json").write_text(json.dumps({"day": day, "questions": list(questions)}), encoding="utf-8")


def bot_try(right, kept=None, healed=None, changes=()):
    return {"at": "2026-12-19 10:01", "generator": "free-online:groq/x", "answer": "A file sharing protocol.", "status": "checked",
            "verdict": "grounded" if right else "hallucinated", "risk": 0.1 if right else 0.9, "right": int(right), "why": None if right else "made_up",
            "kept": kept, "healed": healed, "changes": list(changes), "sources": [{"title": "Wikipedia (en): BitTorrent", "url": "https://en.wikipedia.org/wiki/BitTorrent", "stance": "supports"}]}


def bot_question(qid, text, state, *tries):
    return {"queue_id": qid, "added": "2026-12-19 10:00:30", "article": text, "question": text, "reference": "", "state": state, "tries": list(tries)}


def test_a_new_copy_of_the_project_opens_with_the_bots_questions_once(tmp_path):
    folder = tmp_path / requery.SEED
    bot_day(folder, "2026-12-19", bot_question(16, "What is BitTorrent?", "right", bot_try(False), bot_try(True, 1)),
            bot_question(17, "What is Rum and Coke?", "unresolved", bot_try(False), bot_try(False), bot_try(False)))
    bot_day(folder, "2026-12-20", bot_question(18, "What is Dr Pepper?", "waiting"))
    first = requery.open_queue(tmp_path)
    found = first.report(True)
    assert found["states"] == {"waiting": 0, "right": 1, "unresolved": 1, "answered": 0}  # one still waiting would be asked again here
    asked = {q["question"]: q for q in found["items"]}
    assert [a["right"] for a in asked["What is BitTorrent?"]["attempts"]] == [False, True]
    assert asked["What is BitTorrent?"]["asked_at"] == "2026-12-19 10:00" and asked["What is BitTorrent?"]["tries"] == 2
    assert asked["What is BitTorrent?"]["attempts"][1]["sources"][0]["url"].endswith("/BitTorrent")
    assert [a["kept"] for a in asked["What is BitTorrent?"]["attempts"]] == [None, True]
    assert {q["question"] for q in first.bots()} == set(asked) and first.due() is None
    first.close()
    again = requery.open_queue(tmp_path)
    assert again.report(True)["count"] == 2
    again.close()


def test_the_bots_questions_join_a_persons_own_and_a_broken_file_adds_nothing(tmp_path, kept):
    kept.add("Who built the Eiffel Tower", said("", status="no_data", generator=None))
    before = requery.open_queue(tmp_path)
    assert before.sync(kept) == 1
    before.close()
    bot_day(tmp_path / requery.SEED, "2026-12-19", bot_question(1, "What is BitTorrent?", "right", bot_try(True)))
    (tmp_path / requery.SEED / "2026-12-20.json").write_text("{", encoding="utf-8")
    broken = requery.open_queue(tmp_path)
    assert broken.report(True)["count"] == 1
    broken.close()
    (tmp_path / requery.SEED / "2026-12-20.json").unlink()
    both = requery.open_queue(tmp_path)
    assert {q["question"] for q in both.report(True)["items"]} == {"Who built the Eiffel Tower", "What is BitTorrent?"}
    both.close()


def test_what_the_bot_kept_is_listed_after_the_library_let_it_go(tmp_path):
    change = {"original": "made by Bram Coulter", "new": "made by Bram Cohen", "reason": "x"}
    bot_day(tmp_path / requery.SEED, "2026-12-19",
            bot_question(16, "What is BitTorrent?", "right", bot_try(True, 1, "It was made by Bram Cohen.", [change])),
            bot_question(17, "What is Rum and Coke?", "right", bot_try(True, 1)), bot_question(18, "What is BitTorrent?", "right", bot_try(True, 1)),
            bot_question(19, "What is Dr Pepper?", "unresolved", bot_try(False)), bot_question(20, "What is Gin?", "right", bot_try(True, 0)))
    queue = requery.open_queue(tmp_path)
    first = queue.bots()[-1]
    assert first["question"] == "What is BitTorrent?" and first["first"]["mended"] is True  # so it is listed as flagged, as on the live site
    kept = queue.kept()
    assert [k["question"] for k in kept] == ["What is BitTorrent?", "What is Rum and Coke?"]  # one a question, the newest; one not kept is not said to be
    assert kept[0]["by"] == "bot" and kept[0]["answer"] == "A file sharing protocol." and kept[0]["links"][0]["title"] == "Wikipedia (en): BitTorrent"
    library = [{"id": 5, "question": "What is Rum and Coke", "added_at": "2026-12-19 10:01", "language": "en", "seed": False},
               {"id": 4, "question": "Who is Hafez", "added_at": "2026-12-01 09:00", "language": "en", "seed": True}]
    both = learned.with_bots(library, kept)
    assert [(k["question"], k.get("by")) for k in both] == [("What is Rum and Coke", None), ("What is BitTorrent?", "bot"), ("Who is Hafez", None)]
    assert learned.with_bots([], kept) == kept and learned.with_bots(library, []) == library
    queue.close()


def test_a_mended_answer_is_the_one_listed(tmp_path):
    bot_day(tmp_path / requery.SEED, "2026-12-19", bot_question(16, "What is BitTorrent?", "right", bot_try(True, 1, "It was made by Bram Cohen.", [{"original": "a", "new": "b", "reason": "x"}])))
    queue = requery.open_queue(tmp_path)
    assert queue.kept()[0]["answer"] == "It was made by Bram Cohen."
    assert queue.report(True)["items"][0]["attempts"][0]["changes"][0]["new"] == "b"
    queue.close()


def live_people(tmp_path):
    group = {"id": 7, "ids": [7], "count": 2, "question": "Who is Messi?", "first": "2026-12-19 11:00", "last": "2026-12-19 12:00", "languages": ["en"],
             "status": "checked", "verdict": "hallucinated", "risk": 0.9, "generator": "local", "sources": [], "by": "people", "answer": "A player.", "links": [], "state": "unresolved"}
    asked = {"id": 9, "question": "Who is Messi?", "language": "en", "kind": "flagged", "status": "checked", "verdict": "hallucinated", "risk": 0.9, "generator": "local",
             "first_answer": "A player.", "asked": 2, "asked_at": "2026-12-19 11:00", "last_at": "2026-12-19 12:00", "state": "unresolved", "tries": 1, "attempts": [bot_try(False)]}
    folder = tmp_path / requery.SEED
    bot_day(folder, "2026-12-19", bot_question(16, "What is BitTorrent?", "right", bot_try(True, 1)))
    (folder / requery.PEOPLE).write_text(json.dumps({"read": "2026-12-21 14:00", "groups": {"flagged": [group]}, "queue": [asked]}), encoding="utf-8")


def test_a_new_copy_shows_what_people_asked_on_the_live_site_too(tmp_path):
    live_people(tmp_path)
    queue = requery.open_queue(tmp_path)
    found = queue.report(True)
    assert {q["question"]: q["asked"] for q in found["items"]} == {"What is BitTorrent?": 1, "Who is Messi?": 2}
    assert [b["question"] for b in queue.bots()] == ["What is BitTorrent?"] and queue.due() is None
    people = requery.people(tmp_path)
    lists = improve.questions([], [], None, bots=queue.bots(), people=people["groups"])
    assert [(g["question"], g["by"], g["count"], g["state"]) for g in lists["flagged"]["groups"]] == [("Who is Messi?", "people", 2, "unresolved")]
    assert improve.growth(None, None, improve.RetryQueue(tmp_path / "retry"), [], queue.growth(), queue.bots(), people["groups"])["flagged"] == {"2026-12-19 11": 1}
    queue.close()
    again = requery.open_queue(tmp_path)
    assert again.report(True)["count"] == 2  # once
    again.close()
    assert requery.people(tmp_path / "none") == {"groups": {}, "queue": []}


def test_the_live_site_itself_shows_nobody_twice(tmp_path, kept):
    live_people(tmp_path)
    kept.add("Who is Messi", said("A player.", verdict="hallucinated", risk=0.9))
    ids, vectors = kept.asked()
    lists = improve.questions(kept.turns(), ids, vectors, people=requery.people(tmp_path)["groups"])
    assert lists["flagged"]["count"] == 1 and lists["flagged"]["groups"][0]["id"] == kept.turns()[0].id


def test_the_projects_own_files_of_the_bot_are_whole():
    days = sorted((ROOT / requery.SEED).glob("20*.json"))
    assert [d.stem for d in days] == ["2026-12-19", "2026-12-20", "2026-12-21"]
    questions = [q for d in days for q in json.loads(d.read_text(encoding="utf-8"))["questions"]]
    assert len(questions) == 3655 and len({q["queue_id"] for q in questions}) == 3655
    assert sum(q["state"] == "right" for q in questions) == 3562 and sum(q["state"] == "unresolved" for q in questions) == 93
    people = requery.people(ROOT)
    assert {k: len(v) for k, v in people["groups"].items()} == {"unanswered": 5, "flagged": 17, "online": 12} and len(people["queue"]) == 22
    assert sum(bool(a["kept"]) for q in questions for a in q["tries"]) == 3552 and any(a["changes"] for q in questions for a in q["tries"])
