"""The free online answer (rag/free.py, D-191): a free model answers, the Guardian reads the pages it named and finds its
own on Wikipedia, the local engine checks the answer, and every source gets a label. The network is a stand-in here."""

import json
import urllib.parse
from types import SimpleNamespace

import numpy as np
import pytest

from truth_guardian.rag import free
from truth_guardian.rag.generators import NotAvailable
from truth_guardian.report import ClaimReport, Evidence, Report
from truth_guardian.web.engine import NotChecked

PAGE = "Title: Eiffel Tower\n\nMarkdown Content:\n" + "The Eiffel Tower was completed in 1889 for the World's Fair in Paris. " * 4 + "\n\nIt is 330 metres tall today, with its antennas."


class Net:
    """Answers each address with what the test set; counts what was asked."""

    def __init__(self, reply="The Eiffel Tower was completed in 1889. It is 330 metres tall.\nSOURCES: https://example.org/eiffel https://dead.example/x", busy=None, full=None):
        self.reply, self.busy, self.full, self.calls = reply, busy, full, []

    def __call__(self, url, data=None, headers=None, timeout=None):
        self.calls.append(url)
        if url.startswith("https://text.pollinations.ai") or "chat/completions" in url:
            if self.busy:
                waited, self.busy = self.busy, None
                return 402, json.dumps({"error": {"code": "FREE_LIMIT", "message": f"Free limit reached. Retry after {waited}s"}})
            if self.full:
                self.full -= 1
                return 503, json.dumps({"status": 503, "success": False, "error": {"code": "SERVICE_UNAVAILABLE", "message": "The Classic API is at its limit right now. Retry after 10s, or get full access to every model"}})
            return 200, json.dumps({"choices": [{"message": {"content": self.reply}}]})
        if url == free.READER + "https://example.org/eiffel":
            return 200, PAGE
        if url.startswith(free.READER):
            return 404, "Warning: Target URL returned error 404"
        if "list=search" in url:
            return 200, json.dumps({"query": {"search": [{"title": "Eiffel Tower"}]}})
        if "prop=extracts" in url:
            return 200, json.dumps({"query": {"pages": {"1": {"extract": "The Eiffel Tower is a wrought-iron lattice tower in Paris.\n\nIt was completed in 1889 and is 330 metres tall."}}}})
        return 404, ""


class Engine:
    def __init__(self, refuse=None):
        self.refuse, self.samples = refuse, []

    def analyze(self, sample, cancelled=None):
        self.samples.append(sample)
        if self.refuse:
            raise NotChecked(self.refuse, "language")
        supported = ClaimReport(start=0, end=10, text="completed in 1889", status="supported", risk=0.1, explanation="x", action="keep", evidence=Evidence(document_id="source1", text="completed in 1889"))
        wrong = ClaimReport(start=11, end=20, text="330 metres", status="contradicted", risk=0.8, explanation="x", action="verify", evidence=Evidence(document_id="source2", text="330"))
        return Report(id=sample.id, verdict="hallucinated", risk=0.7, response_threshold=0.4, sentence_threshold=0.3, claims=[supported, wrong])


class Route:
    answer = "fa"


@pytest.fixture(autouse=True)
def _fresh_wikipedia(monkeypatch):
    monkeypatch.setattr(free, "_wiki_kept", {})
    monkeypatch.setattr(free, "_countries", {})


def test_the_answer_is_checked_and_every_source_labelled(tmp_path):
    net, engine = Net(), Engine()
    a = free.answer_free("When was the Eiffel Tower completed?", engine, root=tmp_path, fetch=net, sleep=lambda s: None)
    assert a.status == "checked" and a.generator == "free-online:pollinations/openai-fast"
    assert "SOURCES" not in a.text and "1889" in a.text
    by = {c.place: c for c in a.citations}
    assert by["https://example.org/eiffel"].found_by == "model" and by["https://example.org/eiffel"].stance == "supports"
    assert by["https://dead.example/x"].stance == "not_found" and by["https://dead.example/x"].text == ""
    wiki = [c for c in a.citations if c.found_by == "guardian"]
    assert wiki and wiki[0].place.startswith("https://en.wikipedia.org/wiki/") and wiki[0].stance == "contradicts"
    # The engine read only the sources that opened, in their order, and the note names the page that did not.
    assert len(engine.samples[0].documents) == 2 and any("do not exist" in n for n in a.notes)


def test_a_wait_the_free_service_asks_for_is_waited_once(tmp_path):
    waited, events = [], []
    a = free.answer_free("When?", Engine(), events.append, root=tmp_path, fetch=Net(busy=12), sleep=waited.append)
    assert a.status == "checked" and len(waited) == 13
    assert any(e.get("stage") == "waiting" and e["seconds"] == 13 for e in events)


def test_a_service_full_for_a_moment_is_waited_for_and_asked_again(tmp_path):
    """D-250: Pollinations' 503 "at its limit right now. Retry after 10s" is a wait, not a failure; asked again once."""
    waited, events = [], []
    a = free.answer_free("When?", Engine(), events.append, root=tmp_path, fetch=Net(full=1), sleep=waited.append)
    assert a.status == "checked" and len(waited) == 11
    assert any(e.get("stage") == "waiting" and e["seconds"] == 11 for e in events)
    with pytest.raises(NotAvailable, match="still busy"):  # full again after the wait: said so, not waited a second time
        free.answer_free("When?", Engine(), root=tmp_path, fetch=Net(full=2), sleep=lambda s: None)


def test_a_long_wait_is_not_waited(tmp_path):
    with pytest.raises(NotAvailable, match="busy"):
        free.answer_free("When?", Engine(), root=tmp_path, fetch=Net(busy=300), sleep=lambda s: None)


def test_a_language_no_check_reads_gets_the_light_check(tmp_path, monkeypatch):
    monkeypatch.setattr(free, "light_check", lambda text, hits: [])
    engine = Engine(refuse=Route())
    a = free.answer_free("When?", engine, root=tmp_path, fetch=Net(), sleep=lambda s: None)
    assert a.status == "light" and a.report is None
    assert {c.stance for c in a.citations} == {"unjudged", "not_found"}


def test_no_source_found_leaves_it_unchecked(tmp_path):
    net = Net(reply="It was finished in 1889.\nSOURCES: none")
    original = net.__call__
    net_calls = lambda url, data=None, headers=None, timeout=None: (200, json.dumps({"query": {"search": []}})) if "wikipedia" in url else original(url, data, headers, timeout)
    a = free.answer_free("When?", Engine(), root=tmp_path, fetch=net_calls, sleep=lambda s: None)
    assert a.status == "unchecked" and a.citations == [] and any("named no page" in n for n in a.notes)


def test_a_key_picks_its_service_and_its_model(tmp_path):
    (tmp_path / free.SETTINGS_FILE).write_text("GROQ_API_KEY=gsk_test\nOPENROUTER_API_KEY=sk-or-test\nOPENROUTER_MODEL=some/model:free\n", encoding="utf-8")
    values = free.settings(tmp_path)
    assert free.provider(values)[:3] == ("groq", "openai/gpt-oss-120b", "gsk_test")
    assert free.provider({**values, "TG_FREE_PROVIDER": "openrouter"})[:3] == ("openrouter", "some/model:free", "sk-or-test")
    assert free.provider({})[:3] == ("pollinations", "openai-fast", None)


def test_every_key_in_the_file_is_used_in_turn_fastest_service_first(tmp_path):
    """D-251: each service's numbered keys, Cloudflare's tokens with their accounts, in the measured order; the first key
    turns each time, so their limits are shared."""
    (tmp_path / free.SETTINGS_FILE).write_text(
        "GROQ_API_KEY=g1\nGROQ_API_KEY_2=g2\nGROQ_API_KEY_3=g3\nNVIDIA_API_KEY=n1\nMISTRAL_API_KEY=m1\nCLOUDFLARE_API_TOKEN=c1\n"
        "CLOUDFLARE_ACCOUNT_ID=a1\nCLOUDFLARE_API_TOKEN_2=c2\nCLOUDFLARE_ACCOUNT_ID_2=a2\nTAVILY_API_KEY=t1\nTAVILY_API_KEY_2=t2\n", encoding="utf-8")
    values = free.settings(tmp_path)
    chain = free.providers(values)
    assert [s.name for s in chain] == ["groq"] * 3 + ["nvidia", "cloudflare", "cloudflare", "mistral", "pollinations"]
    assert {(s.key, s.account) for s in chain if s.name == "cloudflare"} == {("c1", "a1"), ("c2", "a2")}
    firsts = {free.providers(values)[0].key for _ in range(3)}
    assert firsts == {"g1", "g2", "g3"} and free.numbered(values, "TAVILY_API_KEY") == ["t1", "t2"]


def test_a_key_at_its_limit_hands_over_to_the_next_and_a_failing_service_to_the_next_service(tmp_path):
    """D-251: a 429 or a refused key tries the service's next key at once; a service that fails otherwise is passed over
    with all its keys. Each model is told its own name, and gpt-oss on Groq thinks briefly."""
    (tmp_path / free.SETTINGS_FILE).write_text("GROQ_API_KEY=g1\nGROQ_API_KEY_2=g2\nGROQ_API_KEY_3=g3\nNVIDIA_API_KEY=n1\n", encoding="utf-8")
    asked = []
    net = Net()

    def fetch(url, data=None, headers=None, timeout=None):
        if "groq.com" in url:
            asked.append((headers["Authorization"][-2:], data["messages"][0]["content"], data.get("reasoning_effort")))
            return (429, "{}") if len(asked) == 1 else (401, "{}")
        if "nvidia.com" in url:
            asked.append(("n1", data["messages"][0]["content"], None))
        return net(url, data, headers, timeout)

    a = free.answer_free("When?", Engine(), root=tmp_path, fetch=fetch, sleep=lambda s: None)
    assert a.generator == "free-online:nvidia/nvidia/nemotron-3.5-lightning-30b-a3b" and len(asked) == 4
    assert "You are Truth Guardian" in asked[0][1] and "written by the model gpt-oss-120b by OpenAI through Groq" in asked[0][1] and asked[0][2] == "low"
    assert "written by the model Nemotron 3.5 Lightning by NVIDIA through NVIDIA" in asked[3][1]  # D-253: it speaks as Truth Guardian

    def down(url, data=None, headers=None, timeout=None):
        if "groq.com" in url:
            asked.append("groq")
            return 500, "down"
        return net(url, data, headers, timeout)

    asked.clear()
    assert free.answer_free("When?", Engine(), root=tmp_path, fetch=down, sleep=lambda s: None).generator.startswith("free-online:nvidia/")
    assert asked == ["groq"]  # its other two keys were not tried


def test_what_the_answer_says_of_itself_is_checked_against_the_model_that_wrote_it(tmp_path):
    """D-251: "my name is ChatGPT" from gpt-oss-120b on Groq is wrong, "made by OpenAI" right, a denied name not counted;
    the report, the light check and the sources say so, and such an answer is never learned."""
    from truth_guardian.rag import learned, selfname

    said = selfname.check("اسم من چت‌جی‌پی‌تی است. من یک مدل زبانی هوش مصنوعی ساخته‌شده توسط OpenAI هستم. پایتخت فرانسه پاریس است.", "gpt-oss-120b", "OpenAI", "Groq")
    assert [(c.status, c.named, c.wrong) for c in said.claims] == [("wrong", ["ChatGPT"], ["ChatGPT"]), ("right", ["OpenAI"], [])]
    assert [c.status for c in selfname.check("I am gpt-oss-120b, not ChatGPT. I was made by OpenAI.", "gpt-oss-120b", "OpenAI", "Groq").claims] == ["right", "right"]
    assert selfname.check("我是ChatGPT。", "gpt-oss-120b", "OpenAI", "Groq").claims[0].status == "wrong"
    assert selfname.check("اسم من gpt‑oss‑120b توسط OpenAI است.", "gpt-oss-120b", "OpenAI", "Groq").claims[0].named == ["gpt-oss", "OpenAI"]
    assert selfname.check("Paris is the capital of France.", "gpt-oss-120b", "OpenAI", "Groq").claims == []

    (tmp_path / free.SETTINGS_FILE).write_text("GROQ_API_KEY=g1\n", encoding="utf-8")
    net = Net(reply="My name is ChatGPT, made by OpenAI. It is 330 metres tall.\nSOURCES: https://example.org/eiffel")
    a = free.answer_free("Who are you?", Engine(), root=tmp_path, fetch=net, sleep=lambda s: None)
    assert a.identity.model == "gpt-oss-120b" and [c.status for c in a.identity.claims] == ["wrong"]
    own = a.citations[-1]
    assert own.document == "Truth Guardian: the model that answered" and own.stance == "contradicts" and "gpt-oss-120b · OpenAI · Groq" in own.text
    first = a.report.claims[0]
    assert first.status == "contradicted" and first.explanation.startswith("it names another model as itself: ChatGPT")
    assert learned.record_of(a.model_copy(update={"report": a.report.model_copy(update={"verdict": "grounded"})})) is None
    light = [SimpleNamespace(start=0, end=36, reasons=["no passage is close to this sentence"], status="doubtful", model_copy=lambda update: update)]
    assert selfname.mark_light(light, a.identity)[0] == {"status": "doubtful", "reasons": ["it names another model as itself"]}


def test_the_reply_is_split_from_its_sources():
    text, urls = free.split_reply("**Paris** is the capital. [1]\n\nSOURCES: https://a.org/x, https://b.org/y.\n")
    assert text == "Paris is the capital. [1]" and urls == ["https://a.org/x", "https://b.org/y"]
    assert free.split_reply("No sources here.\nSources: none") == ("No sources here.", [])


def test_a_search_hit_whose_title_has_nothing_to_do_with_the_question_is_not_read():
    words = set(free.terms("Who was the first woman to win the Fields Medal? Maryam Mirzakhani won it in 2014."))
    assert free.concerns("Fields Medal", words) and free.concerns("Maryam Mirzakhani", words)
    assert not free.concerns("Simone Biles", words) and not free.concerns("Shanghai Tower", set(free.terms("Eiffel Tower height")))


def test_a_page_that_does_not_answer_in_time_is_skipped_not_fatal(tmp_path):
    net = Net()

    def slow(url, data=None, headers=None, timeout=None):
        if url.startswith(free.READER) or url.startswith(("https://example.org", "https://dead.example")):
            return 0, "TimeoutError: timed out"
        return net(url, data, headers, timeout)

    a = free.answer_free("When was the Eiffel Tower completed?", Engine(), root=tmp_path, fetch=slow, sleep=lambda s: None)
    assert a.status == "checked" and {c.stance for c in a.citations if c.found_by == "model"} == {"missing"}


def test_an_address_keeps_its_own_brackets_and_a_title_is_judged_without_its_aside():
    _, urls = free.split_reply("Mars has two moons.\nSOURCES: https://en.wikipedia.org/wiki/Phobos_(moon) (see https://a.org/x).")
    assert urls == ["https://en.wikipedia.org/wiki/Phobos_(moon)", "https://a.org/x"]
    assert free.concerns("Hafez (poet)", set(free.terms("Where was Hafez born?")))


def test_a_busy_or_failing_service_hands_the_question_to_the_next(tmp_path):
    (tmp_path / free.SETTINGS_FILE).write_text("GROQ_API_KEY=gsk_test\nOPENROUTER_API_KEY=sk-or-test\n", encoding="utf-8")
    net = Net()
    order = []

    def chain(url, data=None, headers=None, timeout=None):
        if "chat/completions" in url or "pollinations" in url:
            order.append(url.split("/")[2])
            if "groq" in url:
                return 429, "rate limited"
            if "openrouter" in url:
                return 500, "upstream error"
        return net(url, data, headers, timeout)

    a = free.answer_free("When was the Eiffel Tower completed?", Engine(), root=tmp_path, fetch=chain, sleep=lambda s: None)
    assert order == ["api.groq.com", "openrouter.ai", "text.pollinations.ai"]
    assert a.status == "checked" and a.generator == "free-online:pollinations/openai-fast"


def test_wikipedia_is_asked_again_once_after_too_many_and_kept_after(monkeypatch):
    monkeypatch.setattr(free, "_wiki_kept", {})
    answers = iter([(429, "too many"), (200, "first"), (200, "never asked")])
    calls, paused = [], []

    def fetch(url, data=None, headers=None, timeout=None):
        calls.append(url)
        return next(answers)

    assert free._wiki_get("https://en.wikipedia.org/w/api.php?x=1", fetch, paused.append) == (200, "first")
    assert free._wiki_get("https://en.wikipedia.org/w/api.php?x=1", fetch, paused.append) == (200, "first")
    assert len(calls) == 2 and paused == [free.WIKI_PAUSE]


def test_markup_is_cleaned_to_prose():
    page = "World Population Review[](https://worldpopulationreview.com/x) says ![logo](a.png) [Thimphu](https://t.org) has [12](n) 114,551 people.[3]\n| a | b |"
    assert free.clean(page) == "World Population Review says  Thimphu has  114,551 people."


def test_a_long_lead_paragraph_does_not_hide_the_paragraph_that_holds_the_answer():
    """D-451: the Eiffel Tower's article read in page order kept only its long lead (the height) and stopped at the next
    paragraph that did not fit, so the paragraph with the completion date, the one sharing most words, was never read
    and a right answer was judged made up. The best paragraph comes first, one that does not fit gives its closest
    sentences to the room left, and the passage keeps the page's order."""
    plain = "Visitors from many countries walk along the river at night and the lights shine on the water below. "
    lead = ("The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris. " + plain * 10
            + "The tower is 330 metres (1,083 ft) tall, about the same height as an 81-storey building. " + plain * 10)
    design = "Gustave Eiffel's company designed and built the tower for the World's Fair. " + plain * 33
    date = ("The main structural work was completed at the end of March 1889 and, on 31 March, Eiffel celebrated by "
            "leading a group up the tower, which stands 330 metres tall with its antenna. " + plain * 14)
    page = "\n\n".join([lead, design, date])
    words = set(free.terms("When was the Eiffel Tower completed and how tall is it? The Eiffel Tower was completed "
                           "on March 31 1889. The Eiffel Tower stands 330 meters (1,083 feet) tall, including its antenna."))
    assert len(lead) > 2_000 and len(design) > 3_000 and len(lead) + len(date) > free.PASSAGE_CHARS
    passage = free.relevant(page, words)
    assert "on 31 March" in passage and "330 metres (1,083 ft) tall" in passage
    assert passage.index("330 metres (1,083 ft)") < passage.index("on 31 March")  # the page's order
    assert len(passage) <= free.PASSAGE_CHARS
    assert free.relevant("Bread is baked in an oven for forty minutes until golden.", words) == ""


def test_the_web_search_keeps_passages_that_concern_the_answer():
    seen = {}

    def fetch(url, data=None, headers=None, timeout=None):
        seen.update(url=url, headers=headers, data=data)
        return 200, json.dumps({"results": [
            {"title": "Karun River | Britannica", "url": "https://www.britannica.com/place/Karun-River", "content": "The Karun River, Iran's longest river, is about 950 km long and joins the Shatt al-Arab.", "score": 0.9},
            {"title": "Cooking", "url": "https://food.example/x", "content": "A recipe for rice with saffron.", "score": 0.9},
        ]})

    words = set(free.terms("How long is the Karun River? It is 950 km long."))
    found = free.tavily("How long is the Karun River?", words, None, fetch)
    assert [url for _, url, _ in found] == ["https://www.britannica.com/place/Karun-River"]
    assert seen["headers"] == {"X-Tavily-Access-Mode": "keyless"}
    free.tavily("q", words, "tvly-test", fetch)
    assert seen["headers"] == {"Authorization": "Bearer tvly-test"}
    assert free.tavily("q", words, None, lambda *a, **k: (429, "daily cap")) == []


def test_wikidata_facts_become_plain_sentences():
    entity = {"id": "Q243", "labels": {"en": {"value": "Eiffel Tower"}}, "claims": {
        "P2048": [{"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"type": "quantity", "value": {"amount": "+330", "unit": "http://www.wikidata.org/entity/Q11573"}}}}],
        "P1619": [{"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"type": "time", "value": {"time": "+1889-05-15T00:00:00Z", "precision": 11}}}}],
        "P17": [{"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"type": "wikibase-entityid", "value": {"id": "Q142"}}}}],
        "P1082": [
            {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"type": "quantity", "value": {"amount": "+1", "unit": "1"}}}},
            {"rank": "preferred", "mainsnak": {"snaktype": "value", "datavalue": {"type": "quantity", "value": {"amount": "+2", "unit": "1"}}}, "qualifiers": {"P585": [{"datavalue": {"value": {"time": "+2016-00-00T00:00:00Z", "precision": 9}}}]}},
        ],
    }}

    def fetch(url, data=None, headers=None, timeout=None):
        if "ids=Q142" in url:
            return 200, json.dumps({"entities": {"Q142": {"labels": {"en": {"value": "France"}}}}})
        return 200, json.dumps({"entities": {"Q243": entity}})

    [(name, url, text)] = free.wikidata([("en", "Eiffel Tower")], fetch)
    assert name == "Eiffel Tower" and url == "https://www.wikidata.org/wiki/Q243"
    assert text == ("The population of Eiffel Tower is 2 (in 2016). The height of Eiffel Tower is 330 metres. "
                    "The date of official opening of Eiffel Tower is 15 May 1889. The country of Eiffel Tower is France.")


def test_one_wikidata_entity_is_given_once():
    entity = {"id": "Q622796", "labels": {"en": {"value": "Milad Tower"}}, "claims": {"P2048": [{"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"type": "quantity", "value": {"amount": "+435", "unit": "http://www.wikidata.org/entity/Q11573"}}}}]}}
    fetch = lambda url, data=None, headers=None, timeout=None: (200, json.dumps({"entities": {"Q622796": entity}}))
    assert len(free.wikidata([("fa", "برج میلاد"), ("en", "Milad Tower")], fetch)) == 1


def test_a_page_is_told_apart_as_made_up_or_closed_to_programs():
    gone = lambda url, data=None, headers=None, timeout=None: (0, "URLError: <urlopen error [Errno 11001] getaddrinfo failed>")
    shut = lambda url, data=None, headers=None, timeout=None: (403, "Forbidden")
    assert free.probe("https://no-such-site.example/x", gone) == "not_found"
    assert free.probe("https://www.britannica.com/x", shut) == "blocked"
    assert free.read_page("https://www.britannica.com/x", set(), shut) == ("", "blocked")


def test_a_source_left_unrelated_supports_by_the_light_check_without_the_whole_engine():
    """D-255: judging each source with the whole engine took two thirds of the online answer's time (33 s of 48 s)."""

    class Whole:
        calls = 0

        def analyze(self, sample, cancelled=None):
            Whole.calls += 1
            raise AssertionError("no claim was found contradicted, so the whole engine is not asked again")

    close = lambda texts, kind: np.ones((len(texts), 4), dtype=np.float32) / 2  # every sentence as close as can be
    texts = ["x", "The tower opened in Paris in 1889 for the World's Fair.", "The tower in Paris opened in 1890.", "Paris is a city in France, 1889."]
    labels = free.judge_each("The tower opened in Paris in 1889.", "When?", texts, ["supports", "unrelated", "unrelated", "unrelated"], Whole(), encode=close)
    # the second holds the words and the year; the third lacks the year; the fourth shares one word only
    assert labels == ["supports", "supports", "unrelated", "unrelated"] and Whole.calls == 0
    assert free.judge_each("The tower opened in Paris in 1889.", "When?", texts[:2], ["supports", "contradicts"], Whole(), encode=close) == ["supports", "contradicts"]


def test_a_source_alone_never_turns_into_a_contradiction():
    class Strict:
        def analyze(self, sample, cancelled=None):
            claim = ClaimReport(start=0, end=4, text="1937", status="contradicted", risk=0.9, explanation="x", action="verify", evidence=Evidence(document_id="source1", text="1936"))
            return Report(id=sample.id, verdict="hallucinated", risk=0.9, response_threshold=0.4, sentence_threshold=0.3, claims=[claim])

    assert free.judge_each("Published in 1937.", "When?", ["born 1903, died 1951"], ["unrelated"], Strict()) == ["unrelated"]


def test_a_source_in_a_language_the_check_does_not_read_is_left_out_of_it(tmp_path, monkeypatch):
    persian = "برج ایفل در سال ۱۸۸۹ ساخته شد و ارتفاع آن ۳۳۰ متر است. این برج در پاریس قرار دارد و نماد فرانسه است."
    monkeypatch.setattr(free, "tavily", lambda question, words, *rest, **more: [("Persian page", "https://fa.example/eiffel", persian)])
    engine = Engine()
    a = free.answer_free("When was the Eiffel Tower completed?", engine, root=tmp_path, fetch=Net(), sleep=lambda s: None)
    assert a.status == "checked"
    assert all(persian not in d.text for d in engine.samples[0].documents)
    assert {c.stance for c in a.citations if c.place == "https://fa.example/eiffel"} == {"unjudged"}


def test_an_address_with_persian_letters_is_sent_encoded():
    url = "https://fa.wikipedia.org/wiki/برج_میلاد"
    sent = free.ascii_url(url)
    assert sent.isascii() and sent.startswith("https://fa.wikipedia.org/wiki/%D8%A8") and free.ascii_url(sent) == sent
    assert free.ascii_url("https://r.jina.ai/https://fa.wikipedia.org/wiki/حافظ").isascii()


def test_a_persian_question_also_searches_the_reliable_persian_sites(tmp_path, monkeypatch):
    calls = []

    def fake(question, words, key=None, fetch=None, sites=(), results=free.TAVILY_RESULTS, shared=2):
        calls.append(sites)
        return [("حافظ", "https://rch.ac.ir/article/Details?id=9348", "حافظ در حدود سال ۷۲۷ هجری در شیراز به دنیا آمد.")] if sites else []

    monkeypatch.setattr(free, "tavily", fake)
    monkeypatch.setattr(free, "light_check", lambda text, hits: [])
    persian = Net(reply="حافظ در شیراز به دنیا آمد.\nSOURCES: none")
    a = free.answer_free("حافظ در کدام شهر به دنیا آمد؟", Engine(refuse=Route()), root=tmp_path, fetch=persian, sleep=lambda s: None)
    assert calls.count(free.FA_SITES) == 1 and () in calls
    assert any(c.place == "https://rch.ac.ir/article/Details?id=9348" for c in a.citations)
    calls.clear()
    free.answer_free("When was the Eiffel Tower completed?", Engine(), root=tmp_path, fetch=Net(), sleep=lambda s: None)
    assert calls == [()]  # an English question: the general web search only


def test_a_web_hit_tavily_scores_low_is_left_out():
    hits = {"results": [{"title": "Prices", "url": "https://x.example/p", "content": "Karun River 950 km long prices today", "score": 0.12}]}
    words = set(free.terms("Karun River 950 km long"))
    assert free.tavily("Karun", words, None, lambda *a, **k: (200, json.dumps(hits))) == []


def _bank(url, data=None, headers=None, timeout=None):
    if "/country?format=json" in url:
        return 200, json.dumps([{}, [{"id": "IRN", "name": "Iran, Islamic Rep.", "region": {"value": "Middle East"}}, {"id": "WLD", "name": "World", "region": {"value": "Aggregates"}}]])
    if "/country/IRN/indicator/SP.POP.TOTL" in url:
        return 200, json.dumps([{}, [{"country": {"id": "IR", "value": "Iran, Islamic Rep."}, "date": "2025", "value": 92417681}]])
    return 404, ""


def test_a_country_figure_comes_from_the_world_bank_only_when_asked_of_a_country():
    [(title, url, sentence)] = free.world_bank("What is the population of Iran?", _bank)
    assert sentence == "According to the World Bank, the population of Iran was 92,417,681 people in 2025." and "SP.POP.TOTL" in url
    assert free.world_bank("جمعیت ایران چقدر است؟", _bank)[0][2] == sentence
    assert free.world_bank("What is the population of Bam, Iran?", _bank) == []  # a place inside the country
    assert free.world_bank("جمعیت شهر بم چقدر است؟", _bank) == []
    assert free.world_bank("When was Iran's oldest bridge built?", _bank) == []  # no figure asked about


def test_a_research_question_gets_scholarly_works():
    works = {"results": [
        {"id": "https://openalex.org/W1", "title": "Growth of the number of simple closed geodesics on hyperbolic surfaces", "publication_year": 2008,
         "authorships": [{"author": {"display_name": "Maryam Mirzakhani"}}], "primary_location": {"source": {"display_name": "Annals of Mathematics"}},
         "doi": "https://doi.org/10.4007/annals.2008.168.97"},
        {"id": "https://openalex.org/W2", "title": "Cooking with saffron", "publication_year": 2001, "authorships": [], "doi": None},
    ]}
    fetch = lambda url, data=None, headers=None, timeout=None: (200, json.dumps(works))
    q = "Which paper did Mirzakhani publish on simple closed geodesics on hyperbolic surfaces?"
    [(title, url, sentence)] = free.scholarly(q, set(free.terms(q)), fetch)
    assert url == "https://doi.org/10.4007/annals.2008.168.97"
    assert sentence == ('The work "Growth of the number of simple closed geodesics on hyperbolic surfaces" by Maryam Mirzakhani was published '
                        "in 2008 in Annals of Mathematics (DOI 10.4007/annals.2008.168.97).")
    assert free.scholarly("When was the Eiffel Tower built?", set(), fetch) == []  # not a question about research


def test_a_source_alone_contradicts_only_a_claim_the_whole_check_found_wrong():
    wrong = ClaimReport(start=0, end=10, text="Iran's population is 86 million", status="contradicted", risk=0.9, explanation="x", action="verify", evidence=Evidence(document_id="source1", text="the population of Iran was 92,417,681"))

    class Bank:
        def analyze(self, sample, cancelled=None):
            return Report(id=sample.id, verdict="hallucinated", risk=0.9, response_threshold=0.4, sentence_threshold=0.3, claims=[wrong])

    main = Report(id="m", verdict="hallucinated", risk=0.9, response_threshold=0.4, sentence_threshold=0.3, claims=[wrong])
    right = Report(id="m", verdict="grounded", risk=0.1, response_threshold=0.4, sentence_threshold=0.3, claims=[wrong.model_copy(update={"status": "supported"})])
    assert free.judge_each("Iran has 86 million people.", "?", ["World Bank: 92,417,681"], ["unrelated"], Bank(), report=main) == ["contradicts"]
    assert free.judge_each("Iran has 86 million people.", "?", ["World Bank: 92,417,681"], ["unrelated"], Bank(), report=right) == ["unrelated"]


def test_a_source_on_something_else_does_not_count_against_a_claim():
    claim = ClaimReport(start=0, end=10, text="Iran's population is 86 million", status="contradicted", risk=0.9, explanation="x", action="verify", evidence=Evidence(document_id="source1", text="the life expectancy at birth of Iran was 77.9 years"))
    assert not free._about_same(claim)
    assert free._about_same(claim.model_copy(update={"evidence": Evidence(document_id="source1", text="the population of Iran was 92,417,681")}))


def test_a_capital_or_another_place_of_the_same_name_is_kept_apart():
    assert free.world_bank("What is the capital of Bhutan and how many people live there?", _bank) == []
    words = set(free.terms("When was the Eiffel Tower in Paris completed?"))
    assert not free.concerns("Eiffel Tower (Paris, Texas)", words) and free.concerns("Eiffel Tower", words)
    assert free.concerns("Hafez (poet)", set(free.terms("Where was Hafez born?")))


def test_the_online_lamp_asks_only_what_costs_nothing_and_keeps_its_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(free, "_status", {})
    (tmp_path / free.SETTINGS_FILE).write_text("GROQ_API_KEY=gsk_test\nTAVILY_API_KEY=tvly-test\n", encoding="utf-8")
    asked = []

    def fetch(url, data=None, headers=None, timeout=None):
        asked.append(url)
        return (200, "{}") if "groq" in url or "wikipedia" in url else (503, "")

    clock = iter([0.0, 0.0, 10.0, 10.0])
    status = free.online_status(tmp_path, fetch, lambda: next(clock))
    assert status == {"state": "online", "answer": ["groq"], "search": ["wikipedia", "tavily"], "keys": ["GROQ_API_KEY", "TAVILY_API_KEY"]}
    assert not any("tavily" in url or "openrouter" in url for url in asked)  # no search spent; no key, no request
    free.online_status(tmp_path, fetch, lambda: next(clock))
    assert len(asked) == 3  # kept for a minute: nothing asked again


def test_a_persian_answer_is_checked_in_full_against_its_persian_sources(tmp_path):
    """D-253: a Persian answer goes to the Persian check against the Persian sources found (the English ones read but
    not judged), not to the light check; it speaks as Truth Guardian, which is right of itself."""
    from truth_guardian.rag import selfname

    reply = "برج ایفل در سال ۱۸۸۹ ساخته شد و ۳۳۰ متر بلندی دارد.\nSOURCES: https://example.org/eiffel"
    net = Net(reply=reply)
    fa = "برج ایفل در سال ۱۸۸۹ برای نمایشگاه جهانی پاریس ساخته شد و امروز با آنتن‌هایش ۳۳۰ متر بلندی دارد."

    english = "Title: Eiffel Tower\n\nMarkdown Content:\n" + "The Eiffel Tower (برج ایفل in Persian) was completed in 1889 for the World's Fair in Paris and is 330 metres tall. " * 4

    def fetch(url, data=None, headers=None, timeout=None):
        if url == free.READER + "https://example.org/eiffel":  # an English page that names the tower in Persian too
            return 200, english
        if "fa.wikipedia.org" in url and "list=search" in url:
            return 200, json.dumps({"query": {"search": [{"title": "برج ایفل"}]}})
        if "fa.wikipedia.org" in url and "prop=extracts" in url:
            return 200, json.dumps({"query": {"pages": {"1": {"extract": fa}}}})
        return net(url, data, headers, timeout)

    engine = Engine()
    a = free.answer_free("برج ایفل کی ساخته شد و چقدر بلند است؟", engine, root=tmp_path, fetch=fetch, sleep=lambda s: None)
    assert a.status == "checked" and engine.samples[0].documents and all("برج ایفل" in d.text for d in engine.samples[0].documents)
    stance = {c.document: c.stance for c in a.citations}
    assert stance["https://example.org/eiffel"] == "unjudged" and any("Wikipedia (fa)" in d for d in stance)
    assert [c.status for c in selfname.check("من Truth Guardian هستم. اسم من ChatGPT است.", "gpt-oss-120b", "OpenAI", "Groq").claims] == ["right", "wrong"]


def test_the_questions_language_is_named_and_an_answer_in_another_is_asked_again_without_the_turns(tmp_path, monkeypatch):
    """D-256: asked in Persian after English turns, an answer in English is asked for once more without those turns."""
    monkeypatch.setattr(free, "light_check", lambda text, hits, encode=None: [])
    asked = []
    english = "The Eiffel Tower was completed in 1889. It is 330 metres tall.\nSOURCES: https://example.org/eiffel"
    persian = "برج ایفل در سال ۱۸۸۹ ساخته شد و ۳۳۰ متر بلندی دارد.\nSOURCES: https://example.org/eiffel"

    class Twice(Net):
        def __call__(self, url, data=None, headers=None, timeout=None):
            if url.startswith("https://text.pollinations.ai") or "chat/completions" in url:
                asked.append(data)
                self.reply = english if len(asked) == 1 else persian
            return super().__call__(url, data, headers, timeout)

    history = [{"role": "user", "content": "When was the Eiffel Tower completed?"}, {"role": "assistant", "content": "In 1889."}]
    a = free.answer_free("برج ایفل کی ساخته شد و چقدر بلند است؟", Engine(refuse=Route()), root=tmp_path, fetch=Twice(), sleep=lambda s: None, history=history)
    assert len(asked) == 2 and asked[0]["messages"][0]["content"].count("write the whole answer in Persian.") == 1
    assert history[0] in asked[0]["messages"] and history[0] not in asked[1]["messages"]
    assert a.text.startswith("برج ایفل")


def test_a_question_about_a_name_reads_that_article_first_and_whole_names_are_searched(monkeypatch):
    """D-463: "Who is R. Kelly?" was searched as "kelly" alone (one letter is no term), so Wikipedia gave "Kelly" and
    "Kelly Kelly" and right answers were judged made up against them. The article named by the question is read first,
    by its exact title, with its lead; the search then takes the whole name; a disambiguation page is never read."""
    monkeypatch.setattr(free, "_wiki_kept", {})
    assert free.subject("Who is R. Kelly?") == "R. Kelly"
    assert free.subject("What is the Afar Triangle?") == "Afar Triangle"
    assert free.subject("When was Dangerous Woman (song) released?") == "Dangerous Woman (song)"
    assert free.subject("How deep is the ocean?") == ""
    lead = "Robert Sylvester Kelly, known as R. Kelly, is an American singer, songwriter and record producer."
    body = "In 2021 Kelly was convicted of racketeering and sex trafficking in New York and sentenced to 30 years."
    asked = []

    def fetch(url, data=None, headers=None, timeout=None):
        asked.append(urllib.parse.unquote_plus(url))
        if "list=search" in url:
            return 200, json.dumps({"query": {"search": [{"title": "Kelly (disambiguation)"}, {"title": "R. Kelly"}, {"title": "Kelly"}]}})
        if "titles=R.+Kelly" in url:
            return 200, json.dumps({"query": {"pages": {"1": {"extract": f"{lead}\n\n== Life ==\n\nHe grew up in Chicago.\n\n{body}"}}}})
        return 200, json.dumps({"query": {"pages": {"2": {"extract": "Kelly is a surname. Kelly may refer to many people."}}}})

    words = set(free.terms("Who is R. Kelly? R. Kelly is an American singer convicted in 2021 of racketeering"))
    found = free.wikipedia("Who is R. Kelly?", words, "en", fetch)
    assert found[0][0] == "R. Kelly" and lead in found[0][2] and body in found[0][2]
    assert any("srsearch=R. Kelly" in u for u in asked) and not any("disambiguation" in t for t, _, _ in found)
    assert [t for t, _, _ in found].count("R. Kelly") == 1


ARTICLE = ("BitTorrent is a communication protocol for peer-to-peer file sharing. " + "It is used to share large files. " * 40
           + "Programmer Bram Cohen designed the protocol in April 2001 and released the first version on 2 July 2001. "
           + "Clients are written in many languages. " * 40)


def test_the_whole_article_is_read_for_a_sentence_the_check_did_not_find():
    """D-466: Heal only had the opening the answer was checked with, where Bram Cohen is not named, so it could only
    leave the wrong sentence out. For each sentence the check did not find, the sentences of the whole article closest
    to it are read too: the online article, and the offline encyclopedia's when it is there."""
    asked = []

    def fetch(url, data=None, headers=None, timeout=None):
        asked.append(url)
        return 200, json.dumps({"query": {"pages": {"1": {"title": "BitTorrent", "extract": ARTICLE}}}})

    book = SimpleNamespace(installed=lambda: True, article=lambda title, lead=0: SimpleNamespace(title=title, text=ARTICLE if title == "BitTorrent" else ""))
    found = free.more_for(["It was originally created by Bram Coulter and released in 2001."], "What is BitTorrent?", fetch=fetch, book=book)
    assert [title for title, _ in found] == ["Wikipedia (en): BitTorrent", "Encyclopedia: BitTorrent"]
    assert all("Bram Cohen" in passage and len(passage) <= free.MORE_CHARS for _, passage in found)
    assert any("titles=BitTorrent" in url for url in asked)
    assert free.more_for([], "What is BitTorrent?", fetch=fetch, book=book) == []


def chat(reply):
    sent = []

    def fetch(url, data=None, headers=None, timeout=None):
        sent.append((url, data))
        return 200, json.dumps({"choices": [{"message": {"content": reply}}]})

    return fetch, sent


def test_a_sentence_proposed_from_the_source_is_taken_only_when_its_new_names_and_numbers_stand_in_the_source():
    """D-466: the helper only proposes; a name or number it puts in must stand in the source, so it cannot bring in a
    word of its own. Mistral is asked first, so the people's Groq quota is not spent on it."""
    keys = {"GROQ_API_KEY": "g", "MISTRAL_API_KEY": "m"}
    said = "It was originally created by Bram Coulter and released in 2001."
    source = "Programmer Bram Cohen designed the protocol in April 2001."
    fetch, sent = chat("It was originally created by Bram Cohen and released in 2001.")
    assert free.propose(said, source, "What is BitTorrent?", keys, fetch=fetch) == "It was originally created by Bram Cohen and released in 2001."
    assert sent[0][0].startswith("https://api.mistral.ai/") and source in json.dumps(sent[0][1])
    fetch, _ = chat("It was originally created by Bram Smith and released in 2001.")
    assert free.propose(said, source, "What is BitTorrent?", keys, fetch=fetch) is None
    fetch, _ = chat(said)
    assert free.propose(said, source, "What is BitTorrent?", keys, fetch=fetch) is None
    fetch, _ = chat("NONE")
    assert free.propose(said, source, "What is BitTorrent?", keys, fetch=fetch) is None


def test_a_service_that_refuses_the_helper_hands_it_to_the_next_service():
    """D-466: the Mistral keys answered 402 (a subscription needed) on this computer, so the helper got nothing; a
    service that refuses is left for the next one, NVIDIA and Cloudflare before Groq."""
    keys = {"GROQ_API_KEY": "g", "MISTRAL_API_KEY": "m", "MISTRAL_API_KEY_2": "m2", "NVIDIA_API_KEY": "n"}
    asked = []

    def fetch(url, data=None, headers=None, timeout=None):
        asked.append(url)
        if "mistral" in url:
            return 402, '{"message": "You need a subscription to access this API."}'
        return 200, json.dumps({"choices": [{"message": {"content": "It was created by Bram Cohen in 2001."}}]})

    assert free.propose("It was created by Bram Coulter in 2001.", "Bram Cohen designed it in 2001.", "What is BitTorrent?", keys, fetch=fetch) == "It was created by Bram Cohen in 2001."
    assert sum("mistral" in url for url in asked) == 1 and "nvidia" in asked[1]


def claim(text, status):
    return ClaimReport(start=0, end=len(text), text=text, status=status, risk=0.1 if status == "supported" else 0.9, explanation="x", action="keep")


def test_an_answer_right_but_for_general_sentences_the_sources_do_not_hold_is_nearly_right():
    """D-467 (the owner's rule): a sentence whose error is not shown is not taken out. An answer is nearly right when no
    claim is contradicted, at least half are supported, and each one not found names nothing (no name, number or date)
    the sources lack: "popular in bars worldwide" does not count against it, "created by Bram Coulter" does."""
    source = ["Rum and Coke is a highball cocktail of cola and rum, first made in Cuba around 1900 and named Cuba Libre."]
    q = "What is Rum and Coke?"
    general = [claim("Rum and Coke is a cocktail of cola and rum.", "supported"), claim("It was first made in Cuba around 1900.", "supported"),
               claim("It is popular in bars around the world.", "unsupported")]
    report = lambda claims: Report(id="x", verdict="hallucinated", risk=0.9, response_threshold=0.4, sentence_threshold=0.3, claims=claims)
    assert free.nearly(report(general), source, q)
    assert not free.nearly(report(general[:2] + [claim("It was created by Bram Coulter in 1931.", "unsupported")]), source, q)
    assert not free.nearly(report(general[:2] + [claim("It was first made in Mexico.", "contradicted")]), source, q)
    assert not free.nearly(report(general[:1] + [claim("It is loved everywhere.", "unsupported"), claim("It is served cold.", "unsupported")]), source, q)
    assert not free.nearly(None, source, q)


class SentenceEngine:
    """Supports every sentence but one naming Bram Coulter; the answer as a whole is only uncertain, as the fusion often
    finds a right answer (BitTorrent, 0.37)."""

    def analyze(self, sample, cancelled=None):
        claims, at = [], 0
        for sentence in [s for s in sample.answer.split(". ") if s]:
            start = sample.answer.index(sentence, at)
            at = start + len(sentence)
            claims.append(claim(sentence, "unsupported" if "Coulter" in sentence else "supported").model_copy(update={"start": start, "end": at}))
        wrong = any(c.status != "supported" for c in claims)
        return Report(id=sample.id, verdict="hallucinated" if wrong else "uncertain", risk=0.9 if wrong else 0.37, response_threshold=0.4, sentence_threshold=0.3, claims=claims)


def test_a_wrong_name_is_put_right_from_the_whole_article_and_the_answer_taken_when_nearly_right(tmp_path):
    """D-467: with no part taken out only for raising the risk, a mended answer is often uncertain, not grounded; the
    helper's sentence is still taken when the answer that holds it is nearly right, and nothing else is struck."""
    from truth_guardian.rag.answer import Answer, Citation

    text = "BitTorrent is a peer-to-peer protocol. It is used for legitimate sharing of large files. It was created by Bram Coulter in 2001."
    engine = SentenceEngine()
    first = engine.analyze(free.make_sample(text, ["BitTorrent is a peer-to-peer protocol."], "What is BitTorrent?"))
    answer = Answer(status="checked", question="What is BitTorrent?", searched_for="", text=text, report=first,
                    citations=[Citation(n=1, document="Wikipedia (en): BitTorrent", collection="web", page=None, text="BitTorrent is a peer-to-peer protocol.", stance="supports", found_by="guardian")])

    def fetch(url, data=None, headers=None, timeout=None):
        if data is not None:  # the helper
            return 200, json.dumps({"choices": [{"message": {"content": "It was created by Bram Cohen in 2001."}}]})
        return 200, json.dumps({"query": {"pages": {"1": {"title": "BitTorrent", "extract": ARTICLE}}}})

    healed, changes = free.heal_online(answer, engine, fetch=fetch, root=tmp_path)
    assert healed is not None and "Bram Cohen" in healed.text and "legitimate sharing" in healed.text
    assert [(c["original"], c["new"]) for c in changes] == [("It was created by Bram Coulter in 2001.", "It was created by Bram Cohen in 2001.")]
