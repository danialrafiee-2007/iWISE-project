"""Answers from a free online model, checked by the local Guardian against sources it finds itself (D-191).

The owner's decision (2026-11-10): Claude has no part in the online answer; only free services. The order is the same as
before: a question is first answered from the documents (rag/answer.py), and only when they hold no answer does it go
online. Then:

    question -> a free model answers, naming the pages it says it relied on
             -> the Guardian reads those pages (Jina Reader) and finds its own on Wikipedia, in the question's language and
                in English, never from the model's choice
             -> the local engine checks every claim of the answer against all of them
             -> each source is labelled: supports, contradicts, unrelated, could not be opened (a page the model named that
                does not open may not exist), or read but not judged (the light check of a language no check reads)

The verdict is the local engine's, not another model's opinion. A grounded verdict means the answer agrees with what was
found; a source that is wrong itself is not caught, and Wikipedia does not hold everything, which the notes say.

The model is also given the conversation (D-252, rag/memory.py): the latest six turns and six earlier ones closest to the
question, each cut to 600 characters, so what the person told it before ("my name is Majid") answers what they ask now;
that is sent to the model with the question. The person's own words that hold a word of the answer the question does not
are checked against too, labelled as theirs. A model with no answer says NO_ANSWER, or says in its own words that it
does not know, in any of the seven languages; such an answer is not checked but handed back as "no_answer", and the
Guardian looks again on this computer (rag/recall.py).

Free services, tried in this order (D-251, fastest first as measured on 2026-12-01): Groq, NVIDIA, Cloudflare Workers AI,
Mistral and OpenRouter when their keys are set (free.local.env, which git ignores; free.example.env shows the
lines; the owner fills it in, never the code), each with up to ten keys (GROQ_API_KEY, GROQ_API_KEY_2 ... _10) taken in
turn, so their limits are shared, and the next one tried at once when one is at its limit; then Pollinations, which
needs no key and allows one answer every 45 seconds from one address: a wait it asks for is waited once and told. Each
model is told its own name, maker and service, so asked who it is it says so (rag/selfname.py checks what it says). Sources: the
Wikipedia API (no key) and Jina Reader (r.jina.ai, no key). Sent: the question to the model; search words and page
addresses to Wikipedia and Jina. Nothing found on a page is acted on: page text is only read and checked.
"""

import itertools
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from typing import NamedTuple

from truth_guardian.language import detect, same_language, write_in
from truth_guardian.pipeline import make_sample
from truth_guardian.rag.answer import WRITE_IN_NOTE, Answer, Citation, light_check
from truth_guardian.rag import selfname
from truth_guardian.rag.generators import NotAvailable
from truth_guardian.rag.memory import CONVERSATION, sources_from
from truth_guardian.rag.words import terms
from truth_guardian.text import split_sentences
from truth_guardian.report import Report
from truth_guardian.web.engine import NotChecked, _proceed

ROOT = Path(__file__).resolve().parents[3]
SETTINGS_FILE = "free.local.env"
# Each service's key and up to nine more of it (GROQ_API_KEY_2 ... GROQ_API_KEY_10, D-251); Cloudflare's tokens each with
# the account of the same number.
MORE_KEYS = 10
NUMBERED = ("GROQ_API_KEY", "NVIDIA_API_KEY", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "TAVILY_API_KEY")
KEYS = (
    *[f"{name}{'' if i == 1 else f'_{i}'}" for name in NUMBERED for i in range(1, MORE_KEYS + 1)],
    "GROQ_MODEL", "NVIDIA_MODEL", "CLOUDFLARE_MODEL", "MISTRAL_MODEL", "OPENROUTER_MODEL", "TG_FREE_PROVIDER",
)
# Wikimedia asks every program to name itself and a way to reach its makers (its User-Agent policy).
AGENT = "TruthGuardian/1.0 (iWISE 2026 hallucination research; https://github.com/danialrafiee-2007/iWISE-project)"
# The free services, each OpenAI-compatible. key: the setting that holds its key (None: it needs none); account: the
# setting its address needs (Cloudflare's account); service: its name, as the model is told and the report shows it.
# Measured with one short question on 2026-12-01: Groq 0.5 s, NVIDIA's Nemotron 3.5 Lightning 1.9 s; Cloudflare's
# accounts had spent their day's free allowance and Mistral's keys asked for a subscription (both tried after the others).
PROVIDERS = {
    "groq": {"url": "https://api.groq.com/openai/v1/chat/completions", "key": "GROQ_API_KEY", "model": "GROQ_MODEL", "default": "openai/gpt-oss-120b", "service": "Groq"},
    "nvidia": {"url": "https://integrate.api.nvidia.com/v1/chat/completions", "key": "NVIDIA_API_KEY", "model": "NVIDIA_MODEL", "default": "nvidia/nemotron-3.5-lightning-30b-a3b", "service": "NVIDIA"},
    "cloudflare": {"url": "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions", "key": "CLOUDFLARE_API_TOKEN", "account": "CLOUDFLARE_ACCOUNT_ID", "model": "CLOUDFLARE_MODEL", "default": "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "service": "Cloudflare Workers AI"},
    "mistral": {"url": "https://api.mistral.ai/v1/chat/completions", "key": "MISTRAL_API_KEY", "model": "MISTRAL_MODEL", "default": "mistral-small-latest", "service": "Mistral AI"},
    "openrouter": {"url": "https://openrouter.ai/api/v1/chat/completions", "key": "OPENROUTER_API_KEY", "model": "OPENROUTER_MODEL", "default": "nvidia/nemotron-3.5-lightning:free", "service": "OpenRouter"},
    "pollinations": {"url": "https://text.pollinations.ai/openai", "key": None, "model": None, "default": "openai-fast", "service": "Pollinations"},
}
ORDER = ("groq", "nvidia", "cloudflare", "mistral", "openrouter", "pollinations")
# A model's name and maker, as it is told to give them when asked who it is (D-251). Another model: the last part of its
# name, and the maker its first part names.
WHO = {
    "openai/gpt-oss-120b": ("gpt-oss-120b", "OpenAI"),
    "openai/gpt-oss-20b": ("gpt-oss-20b", "OpenAI"),
    "nvidia/nemotron-3.5-lightning-30b-a3b": ("Nemotron 3.5 Lightning", "NVIDIA"),
    "nvidia/nemotron-3.5-lightning:free": ("Nemotron 3.5 Lightning", "NVIDIA"),
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast": ("Llama 3.3 70B Instruct", "Meta"),
    "mistral-small-latest": ("Mistral Small", "Mistral AI"),
    "openai-fast": ("GPT-6 Luna", "OpenAI"),  # Pollinations' own description of the model (its /models list)
}
MAKERS = {"openai": "OpenAI", "meta": "Meta", "meta-llama": "Meta", "nvidia": "NVIDIA", "google": "Google", "mistralai": "Mistral AI",
          "qwen": "Alibaba", "deepseek-ai": "DeepSeek", "z-ai": "Zhipu AI", "moonshotai": "Moonshot AI", "minimaxai": "MiniMax"}


class Service(NamedTuple):
    """One free model to ask: the service, its model, one of its keys, and the account its address needs."""

    name: str
    model: str
    key: str | None
    account: str | None = None


class BadKey(ValueError):
    """The service refused the key (401, 403): the next key may be accepted."""
WIKI = "https://{lang}.wikipedia.org/w/api.php"
READER = "https://r.jina.ai/"
# Tavily: a web search made for checking answers; without a key it runs in its free "keyless" mode (rate-limited), with
# TAVILY_API_KEY (free, 1,000 searches a month) on the account's own limit.
TAVILY = "https://api.tavily.com/search"
TAVILY_RESULTS = 4
# For a question or answer in Persian, a second web search kept to reliable Persian sites (D-196): encyclopaedias (the
# Great Islamic Encyclopaedia, the Encyclopaedia of the World of Islam, Encyclopaedia Iranica), the Persian poetry
# corpus Ganjoor, the Statistical Centre of Iran, the national news agencies IRNA and ISNA, and the journal and
# conference indexes Noormags and Civilica. Each was checked to answer for Persian questions on 2026-11-10.
FA_SITES = ("cgie.org.ir", "rch.ac.ir", "iranicaonline.org", "ganjoor.net", "amar.org.ir", "irna.ir", "isna.ir", "noormags.ir", "civilica.com")
FA_RESULTS = 5
MIN_SCORE = 0.3  # Tavily's relevance score (0 to 1) below which a hit is left out
# Specialised sources, asked only when the question is of their kind (D-197), both free without a key.
# The World Bank's figures for countries: a country named in the question and a figure it asks about.
WORLD_BANK = "https://api.worldbank.org/v2"
INDICATORS = {  # what the question asks about: its words in English and Persian, the World Bank's indicator
    "population": (("population", "people live", "inhabitants", "جمعیت"), "SP.POP.TOTL", "{:,.0f} people"),
    "GDP": (("gdp", "gross domestic product", "economy size", "تولید ناخالص"), "NY.GDP.MKTP.CD", "{:,.0f} US dollars"),
    "GDP per person": (("per capita", "سرانه"), "NY.GDP.PCAP.CD", "{:,.0f} US dollars"),
    "life expectancy at birth": (("life expectancy", "امید به زندگی"), "SP.DYN.LE00.IN", "{:.1f} years"),
    "land area": (("area", "square kilomet", "مساحت"), "AG.LND.TOTL.K2", "{:,.0f} square kilometres"),
    "unemployment rate": (("unemployment", "بیکاری"), "SL.UEM.TOTL.ZS", "{:.1f} percent"),
    "inflation rate": (("inflation", "تورم"), "FP.CPI.TOTL.ZG", "{:.1f} percent"),
    "adult literacy rate": (("literacy", "باسوادی", "سواد"), "SE.ADT.LITR.ZS", "{:.1f} percent"),
}
# Country names the World Bank writes otherwise, and Persian names, to its three-letter codes.
COUNTRY_ALIASES = {
    "iran": "IRN", "ایران": "IRN", "russia": "RUS", "روسیه": "RUS", "south korea": "KOR", "north korea": "PRK",
    "egypt": "EGY", "مصر": "EGY", "turkey": "TUR", "türkiye": "TUR", "ترکیه": "TUR", "united states": "USA", "usa": "USA",
    "america": "USA", "آمریکا": "USA", "امریکا": "USA", "united kingdom": "GBR", "britain": "GBR", "uk": "GBR",
    "انگلستان": "GBR", "بریتانیا": "GBR", "syria": "SYR", "سوریه": "SYR", "venezuela": "VEN", "yemen": "YEM", "یمن": "YEM",
    "laos": "LAO", "vietnam": "VNM", "ویتنام": "VNM", "عراق": "IRQ", "افغانستان": "AFG", "پاکستان": "PAK",
    "عربستان": "SAU", "امارات": "ARE", "قطر": "QAT", "کویت": "KWT", "عمان": "OMN", "بحرین": "BHR", "آذربایجان": "AZE",
    "ارمنستان": "ARM", "ترکمنستان": "TKM", "تاجیکستان": "TJK", "ازبکستان": "UZB", "قزاقستان": "KAZ", "چین": "CHN",
    "هند": "IND", "ژاپن": "JPN", "آلمان": "DEU", "فرانسه": "FRA", "ایتالیا": "ITA", "اسپانیا": "ESP", "کانادا": "CAN",
    "برزیل": "BRA", "استرالیا": "AUS", "بوتان": "BTN", "نپال": "NPL", "اندونزی": "IDN", "مالزی": "MYS", "لبنان": "LBN",
    "اردن": "JOR", "مکزیک": "MEX", "آرژانتین": "ARG", "نیجریه": "NGA", "سوئد": "SWE", "نروژ": "NOR", "هلند": "NLD",
}
_countries: dict[str, str] = {}
PLACE_WORDS = (" city", " town", " village", " province", " county", " state of ", " capital", "شهر", "روستا", "استان", "شهرستان", "پایتخت")
# OpenAlex: scholarly works (papers, theses, some books) for a question about research, with authors, year, venue, DOI.
OPENALEX = "https://api.openalex.org/works"
RESEARCH = ("paper", "study", "studies", "journal", "article", "published", "research", "researcher", "scientist", "theorem",
            "thesis", "doi", "مقاله", "پژوهش", "تحقیق", "مجله", "دانشمند", "پایان‌نامه", "قضیه")
SCHOLARLY_RESULTS = 3
# Wikidata: the structured facts behind Wikipedia (a population with its year, a height, a date of birth), read for
# the articles found, as plain sentences the check can compare numbers and dates with.
WIKIDATA = "https://www.wikidata.org/w/api.php"
FACTS = {
    "P1082": "population", "P2048": "height", "P2043": "length", "P2046": "area", "P2044": "elevation above sea level",
    "P2386": "diameter", "P2067": "mass", "P571": "date of founding or construction", "P1619": "date of official opening",
    "P577": "date of publication", "P569": "date of birth", "P570": "date of death", "P19": "place of birth",
    "P20": "place of death", "P36": "capital", "P17": "country", "P50": "author", "P1120": "number of deaths",
    "P166": "award received", "P585": "date",
}
UNITS = {
    "Q11573": "metres", "Q828224": "kilometres", "Q712226": "square kilometres", "Q25343": "square metres",
    "Q174728": "centimetres", "Q3710": "feet", "Q11570": "kilograms", "Q191118": "tonnes", "Q11574": "seconds",
    "Q7727": "minutes", "Q25235": "hours", "Q573": "days", "Q577": "years", "Q11229": "percent", "Q81454": "ångström",
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
WIKI_LANGS = {"en", "fa", "ar", "fr", "ru", "es", "zh"}
CHECKED = {"en", "ar", "fr", "ru", "es", "zh"}  # the languages the full check reads (language.py); Persian gets the light one
MAX_MODEL_PAGES = 3
WIKI_ARTICLES = 2
WIKI_HITS = 5  # search hits looked at; only those whose title concerns the question are read
PASSAGE_CHARS = 3_000
PARAGRAPHS = 6
LONGEST_WAIT = 60  # seconds: a longer wait asked for by a free service is not waited
TIMEOUT = 25  # the free model's answer
FIRST_TIMEOUT = 15  # a service with others after it: a slow one hands the question on sooner (D-251)
PAGE_TIMEOUT = 8  # one page or one Wikipedia call: a slow or dead page never holds the answer up
PERSIAN_SOURCES = 3  # a Persian answer's Persian check reads at most this many sources (D-253) ...
PERSIAN_CHARS = 500  # ... and of each about this many characters, its sentences closest to the answer
GENERATOR = "free-online"
NO_ANSWER = "NO_ANSWER"
SYSTEM = (
    "Answer the question in at most five whole sentences, in the language of the question, each naming what it is about. "
    "The conversation so far comes before the question: what the person told you there, about themselves or anything "
    "else, counts when they ask about it. If the person tells you something instead of asking, acknowledge it in one "
    f"sentence. If neither the conversation nor what you know holds the answer, reply with exactly {NO_ANSWER} and nothing "
    "else. Otherwise, after the answer, on a new line, write SOURCES: followed by the full addresses (URLs) of up to three "
    "web pages that support your answer, separated by spaces, or SOURCES: none if you cannot name any."
)
# A model that does not know may say so in its own words instead of NO_ANSWER: such a short reply, in any of the seven
# languages, with no "but" after which it might still answer, is taken as no answer (D-252).
REFUSAL = re.compile(
    r"\bi (?:do not|don't|cannot|can't|am not able to|am unable to) (?:know|tell|say|access|determine|find)|\bi have no (?:way|information|access|data)"
    r"|\bi don't have (?:any|that|access|personal|information)|\bno information about you"
    r"|نمی\u200c?دانم|نمیدونم|نمی\u200c?توانم (?:بدانم|بگویم)|(?:اطلاعاتی|اطلاعات شخصی|دسترسی)[^.؟!]{0,40}(?:ندارم|در اختیار ندارم)"
    r"|لا أعرف|لا أعلم|لا يمكنني (?:معرفة|أن أعرف)|ليس لدي[ي]? (?:أي )?معلومات|لا أملك (?:أي )?معلومات"
    r"|je ne (?:sais|connais) pas|je n'ai (?:pas|aucune) (?:accès|d'information|information)|je ne peux pas (?:savoir|connaître)"
    r"|я не знаю|не могу знать|у меня нет (?:информации|доступа|сведений|данных)"
    r"|\bno (?:lo )?sé\b|no tengo (?:información|acceso|datos)|no puedo saber"
    r"|我不知道|我无法知道|我没有[^。]{0,6}(?:信息|资料)|无法获取|我不清楚",
    re.I,
)
STILL_ANSWERS = re.compile(r"\b(?:but|however|mais|pero|sin embargo|но|однако)\b|اما|ولی|لكن|但是|不过|但", re.I)
REFUSAL_CHARS = 400
SAID_NOTE = (
    "part of the sources are your own words earlier in this conversation: what rests on them is checked against what you "
    "said, not against a public source"
)
_SOURCES = re.compile(r"^\s*\**\s*(SOURCES|Sources|sources)\s*\**\s*:(.*)$", re.M | re.S)
# The same at the end of the answer's own line, as Groq's gpt-oss wrote it once: "Your name is Majid. (SOURCES: none)" (D-252).
_SOURCES_AT_END = re.compile(r"\s*[\(\[]?\s*\**SOURCES\**\s*:([^\n]*?)[\)\]]?\s*$")
_URL = re.compile(r"https?://[^\s<>\"'\]]+")
_WAIT = re.compile(r"[Rr]etry after (\d+)\s*s")
NOTE = (
    "answered online by a free model, because the documents held no answer; the Guardian checked it here against the pages "
    "the model named and against Wikipedia articles it found itself, so a grounded verdict means the answer agrees with "
    "what was found, not that every page is right"
)
BOTH_NOTE = (
    "answered online at the same time as Truth Guardian wrote its own answer; the Guardian checked it here against the pages "
    "the model named, the sources it found online and its own documents and offline encyclopedia, so a grounded verdict "
    "means the answer agrees with what was found, not that every page is right"
)
# What the files added with the question say (a recording's transcript, the words in an image), read on this computer and
# given to the online model with the question (rag/both.py, D-341).
ATTACHED = "The person added files with this question. What they say, read on this computer:\n"
STANCES = ("supports", "contradicts", "unrelated", "missing", "not_found", "unjudged")


class Busy(Exception):
    """The free service asked to wait (seconds)."""

    def __init__(self, seconds: int):
        super().__init__(f"the free service asks to wait {seconds} s")
        self.seconds = seconds


def settings(root: Path = ROOT) -> dict[str, str]:
    """The keys and model names, from the environment first, then free.local.env."""
    values: dict[str, str] = {}
    path = root / SETTINGS_FILE
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() in KEYS and value.strip():
                values[name.strip()] = value.strip().strip('"').strip("'")
    for name in KEYS:
        if os.environ.get(name):
            values[name] = os.environ[name]
    return values


_turn = itertools.count()  # which of a service's keys goes first: the next one each time, so their limits are shared


def numbered(values: dict[str, str], name: str) -> list[str]:
    """A setting and its numbered others (NAME, NAME_2 ... NAME_10), those that are set."""
    return [values[n] for n in [name, *[f"{name}_{i}" for i in range(2, MORE_KEYS + 1)]] if values.get(n)]


def providers(values: dict[str, str]) -> list[Service]:
    """The models that may answer, in the order they are asked: those of the service named in TG_FREE_PROVIDER alone,
    else every service in ORDER with a key set, one entry per key (the first key turning each time), ending with
    Pollinations, which needs none."""
    wanted = values.get("TG_FREE_PROVIDER", "").strip().lower()
    turn = next(_turn)
    found: list[Service] = []
    for name in [wanted] if wanted in PROVIDERS else list(ORDER):
        spec = PROVIDERS[name]
        model = (values.get(spec["model"]) if spec["model"] else None) or spec["default"]
        if not spec["key"]:
            found.append(Service(name, model, None))
            continue
        if "account" in spec:  # each token with the account of the same number, or the first account
            suffixes = ["", *[f"_{i}" for i in range(2, MORE_KEYS + 1)]]
            keys = [(values.get(f"{spec['key']}{x}"), values.get(f"{spec['account']}{x}") or values.get(spec["account"])) for x in suffixes]
            keys = [(key, account) for key, account in keys if key and account]
        else:
            keys = [(key, None) for key in numbered(values, spec["key"])]
        if keys:
            first = turn % len(keys)
            found += [Service(name, model, key, account) for key, account in keys[first:] + keys[:first]]
    return found or [Service("pollinations", PROVIDERS["pollinations"]["default"], None)]


def provider(values: dict[str, str]) -> Service:
    """The model asked first."""
    return providers(values)[0]


def who(service: Service) -> tuple[str, str | None, str]:
    """The model's name, its maker (None when not known) and the service it is reached through."""
    if service.model in WHO:
        name, maker = WHO[service.model]
    else:
        parts = service.model.lstrip("@").split("/")
        name, maker = parts[-1], MAKERS.get(parts[-2].lower()) if len(parts) > 1 else None
    return name, maker, PROVIDERS[service.name]["service"]


# Truth Guardian's record of itself (D-338): how it was trained and how it works. The online model gives it in short when
# asked its name, and an answer that calls itself Truth Guardian is checked against it, in the answer's language (the
# Persian check reads Persian sources only). Kept with the other six languages in rag/selfname.py (D-340).
ABOUT = selfname.ABOUT["en"]
ABOUT_FA = selfname.ABOUT["fa"]


def introduce(service: Service) -> str:
    """What the model is told of itself (D-251, D-253): it speaks as Truth Guardian, the assistant the person talks to, and
    the page names under each answer the model that wrote it; asked who it is, it says Truth Guardian, says in short how
    it was trained and how it works (ABOUT, D-338) and may name that model, never another."""
    name, maker, via = who(service)
    made = f" by {maker}" if maker else ""
    return (f"You are Truth Guardian, an assistant whose every answer is checked for hallucinations before it is shown. This "
            f"answer is written by the model {name}{made} through {via}. If you are asked who or what you are, or your name, "
            "say that you are Truth Guardian and add, in two or three short sentences, how it was trained and how it works, "
            f"from this record: {ABOUT} You may add that this answer was written by {name}{made}. Never call yourself "
            "ChatGPT or any other model or product.")


def ascii_url(url: str) -> str:
    """An address as the network sends it: letters outside ASCII (a Persian article's title) percent-encoded, and a
    non-ASCII site name in its IDNA form, so such an address is read and never breaks the request."""
    parts = urllib.parse.urlsplit(url)
    try:
        host = parts.hostname.encode("idna").decode("ascii") if parts.hostname else ""
    except UnicodeError:
        host = parts.hostname or ""
    netloc = host + (f":{parts.port}" if parts.port else "")
    keep = "/:@!$&'()*+,;=%-._~"
    return urllib.parse.urlunsplit((parts.scheme, netloc, urllib.parse.quote(parts.path, safe=keep), urllib.parse.quote(parts.query, safe=keep + "?/"), urllib.parse.quote(parts.fragment, safe=keep)))


def _request(url: str, data: dict | None = None, headers: dict | None = None, timeout: float = TIMEOUT) -> tuple[int, str]:
    body = json.dumps(data).encode() if data is not None else None
    try:
        request = urllib.request.Request(ascii_url(url), data=body, headers={"User-Agent": AGENT, **({"Content-Type": "application/json"} if body else {}), **(headers or {})})
    except ValueError as e:  # an address that cannot be sent at all
        return 0, f"{type(e).__name__}: {e}"
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:  # no answer in time, or no connection: that page is skipped
        return 0, f"{type(e).__name__}: {e}"


def no_answer(text: str) -> bool:
    """The model said it has no answer: NO_ANSWER, or a short reply saying it does not know, with no "but" after it (D-252)."""
    if NO_ANSWER in text.upper().replace(" ", "_"):
        return True
    return len(text) <= REFUSAL_CHARS and bool(REFUSAL.search(text)) and not STILL_ANSWERS.search(text)


def generate(question: str, service: Service, fetch=_request, timeout: float = TIMEOUT, history: list[dict] | None = None, earlier: str = "") -> str:
    """The free model's reply as it wrote it: history is the conversation's latest turns, earlier the older ones close to
    the question (rag/memory.py, D-252). Busy when it asks to wait; BadKey when it refuses the key; ValueError on any
    other failure."""
    spec = PROVIDERS[service.name]
    headers = {"Authorization": f"Bearer {service.key}"} if service.key else {}
    # The question's language named, any of the seven told surely (D-256): the conversation in another language pulls an
    # answer into it.
    name = write_in(question)
    system = f"{SYSTEM} {introduce(service)}" + (f" {WRITE_IN_NOTE.format(name=name)}" if name else "") + (f"\n\n{earlier}" if earlier else "")
    messages = [{"role": "system", "content": system}, *(history or []), {"role": "user", "content": question}]
    payload = {"model": service.model, "messages": messages, "temperature": 0.7}
    if service.name == "groq" and "gpt-oss" in service.model:
        payload["reasoning_effort"] = "low"  # its thinking kept short, so the answer comes sooner (D-251)
    status, text = fetch(spec["url"].format(account=service.account or ""), payload, headers, timeout)
    # A limit reached (402, 429), or the service full for a moment (503: Pollinations' "The Classic API is at its limit
    # right now. Retry after 10s", D-250): the wait it asks for, or a minute, or ten seconds for a 503 that names none.
    if status in (402, 429, 503):
        wait = _WAIT.search(text)
        raise Busy(int(wait.group(1)) + 1 if wait else 11 if status == 503 else 46)
    if status in (401, 403):
        raise BadKey(f"{service.name} refused the key ({status})")
    if status != 200:
        raise ValueError(f"{service.name} answered {status}: {text[:200]}")
    try:
        reply = json.loads(text)["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise ValueError(f"{service.name} sent an answer that could not be read") from e
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError(f"{service.name} wrote no answer")
    return reply


def _balanced(url: str) -> str:
    """An address without the punctuation after it: a closing bracket stays only when the address opened one, so
    "wiki/Phobos_(moon)" keeps its bracket and "(see https://a.org/x)" loses the one that closed the aside."""
    url = url.rstrip(".,;:")
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1].rstrip(".,;:")
    return url


def split_reply(reply: str) -> tuple[str, list[str]]:
    """The answer without its SOURCES line, and the addresses it named (up to MAX_MODEL_PAGES, each once)."""
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S).strip()
    found = _SOURCES.search(reply) or _SOURCES_AT_END.search(reply)
    text = reply[: found.start()].strip() if found else reply
    named = _URL.findall(found.group(found.lastindex)) if found else []
    named += [url for url in _URL.findall(text) if url not in named]
    text = _URL.sub("", text) if not found else text
    urls = [_balanced(url) for url in dict.fromkeys(named)][:MAX_MODEL_PAGES]
    return " ".join(text.replace("**", "").split()), urls


def clean(page: str) -> str:
    """A page as Jina Reader gives it, made into plain prose: no images, links reduced to their words, no table rows,
    footnote marks or lines made only of symbols, so the check reads what the page says and not its markup."""
    page = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", page)
    page = re.sub(r"\[\[?(\d+)\]?\]\([^)]*\)", "", page)
    page = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", page)
    page = re.sub(r"\[\s*\]\([^)]*\)", "", page)  # a link with no words ("Review[](https://…)") leaves nothing
    page = re.sub(r"\[\d+\]|\[citation needed\]", "", page)
    lines = []
    for line in page.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") or not re.search(r"\w{3}", stripped):
            lines.append("")
            continue
        lines.append(re.sub(r"^[#>*\-\s]+", "", stripped).replace("**", "").replace("__", ""))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def closest(text: str, words: set[str], limit: int) -> str:
    """The sentences of a source sharing most words with the answer, in the source's order, up to limit characters
    (D-253: what the Persian check reads of a source)."""
    sentences = [sentence.text for sentence in split_sentences(text)]
    shared = [len(words & set(terms(sentence))) for sentence in sentences]
    kept, size = set(), 0
    for i in sorted((i for i in range(len(sentences)) if shared[i]), key=lambda i: -shared[i]):
        if size + len(sentences[i]) > limit and kept:
            break
        kept.add(i)
        size += len(sentences[i])
    return " ".join(sentences[i] for i in sorted(kept))


def relevant(page: str, words: set[str], limit: int = PASSAGE_CHARS) -> str:
    """The paragraphs of a page that share most words with the answer and the question, in the page's order. A paragraph
    sharing none is never kept, so a page about something else gives nothing. D-451: they are taken best first, and one
    that no longer fits gives its sentences closest to the answer to the room left: read in page order, a long lead
    filled the room and the paragraph holding the answer, further down, was never read."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page) if len(p.strip()) > 40]
    shared = [len(words & set(terms(p))) for p in paragraphs]
    scored = [i for i in sorted(range(len(paragraphs)), key=lambda i: -shared[i]) if shared[i] > 0][:PARAGRAPHS]
    kept, size = {}, 0
    for i in scored:
        text = paragraphs[i]
        if kept and size + len(text) > limit:
            text = closest(text, words, limit - size)
            if not text or size + len(text) > limit:
                continue
        kept[i] = text[:limit]
        size += len(kept[i])
    return "\n\n".join(kept[i] for i in sorted(kept))


_WIKI_PAGE = re.compile(r"^https?://([a-z]{2,3})(?:\.m)?\.wikipedia\.org/wiki/([^#?]+)")


# Wikipedia asks for few requests at a time: at most two go at once, one it refuses as too many (429) is asked again
# once after a short pause, and what it answered is kept for the session, so an article is never fetched twice.
WIKI_SLOTS = threading.Semaphore(2)
WIKI_PAUSE = 1.5
WIKI_KEPT = 256
_wiki_kept: dict[str, tuple[int, str]] = {}


def _wiki_get(url: str, fetch=_request, sleep=time.sleep) -> tuple[int, str]:
    if url in _wiki_kept:
        return _wiki_kept[url]
    with WIKI_SLOTS:
        status, text = fetch(url, None, None, PAGE_TIMEOUT)
        if status == 429:
            sleep(WIKI_PAUSE)
            status, text = fetch(url, None, None, PAGE_TIMEOUT)
    if status == 200:
        if len(_wiki_kept) >= WIKI_KEPT:
            _wiki_kept.pop(next(iter(_wiki_kept)))
        _wiki_kept[url] = (status, text)
    return status, text


def wiki_article(lang: str, title: str, fetch=_request) -> str | None:
    """A Wikipedia article's plain text, from the API (cleaner than the page)."""
    query = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json", "redirects": 1})
    status, text = _wiki_get(f"{WIKI.format(lang=lang)}?{query}", fetch)
    if status != 200:
        return None
    try:
        page = next(iter(json.loads(text)["query"]["pages"].values()))
    except (ValueError, KeyError, TypeError, StopIteration):
        return None
    return None if "missing" in page else page.get("extract") or None


_GONE = ("getaddrinfo failed", "Name or service not known", "nodename nor servname", "No address associated", "Errno 11001")


def probe(url: str, fetch=_request) -> str:
    """Whether a page that could not be read exists: asked directly, "not_found" when the site answers 404 or 410 or
    its name does not exist (the model may have made the address up), else "blocked" (it exists but keeps programs out,
    or did not answer in time)."""
    status, text = fetch(url, None, {"Accept": "text/html"}, PAGE_TIMEOUT)
    if status in (404, 410) or (status == 0 and any(sign in text for sign in _GONE)):
        return "not_found"
    return "blocked"


def read_page(url: str, words: set[str], fetch=_request) -> tuple[str, str]:
    """What a page the model named says about the answer, and its state: ("passage", "ok"), where the passage is empty
    when nothing on the page concerns the answer, or ("", "not_found") or ("", "blocked"). A Wikipedia article is read
    from Wikipedia's API, any other page through Jina Reader, cleaned of its markup."""
    wiki = _WIKI_PAGE.match(url)
    if wiki:
        lang, title = wiki.group(1), urllib.parse.unquote(wiki.group(2)).replace("_", " ")
        query = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json", "redirects": 1})
        status, text = _wiki_get(f"{WIKI.format(lang=lang)}?{query}", fetch)
        if status != 200:
            return "", "blocked"
        try:
            page = next(iter(json.loads(text)["query"]["pages"].values()))
        except (ValueError, KeyError, TypeError, StopIteration):
            return "", "blocked"
        return ("", "not_found") if "missing" in page or "invalid" in page else (relevant(page.get("extract") or "", words), "ok")
    status, text = fetch(READER + url, None, {"Accept": "text/plain"}, PAGE_TIMEOUT)
    head = text[:600]
    if status == 200 and len(text.strip()) >= 200 and "Warning: Target URL returned error" not in head:
        return relevant(clean(text.split("Markdown Content:", 1)[-1]), words), "ok"
    if re.search(r"Target URL returned error (404|410)", head):
        return "", "not_found"
    return "", probe(url, fetch)


def concerns(title: str, words: set[str]) -> bool:
    """A search hit concerns the question when every word of its title is in the question or the answer: "Fields Medal"
    or "Maryam Mirzakhani" for a question about the first woman to win the Fields Medal, never "Simone Biles"."""
    # "Hafez (poet)": a bracket of one describing word is set aside; "Eiffel Tower (Paris, Texas)", a bracket naming
    # another place, is not, so the replica's article is not read for a question about the tower in Paris.
    title_words = set(terms(re.sub(r"\(\s*[^),\s]+\s*\)", "", title)))
    return bool(title_words) and title_words <= words


# D-463: a short question about one thing names it ("Who is R. Kelly?", "When was Dangerous Woman (song) released?"):
# its article is read first by that exact title, and the search takes the whole name, since one letter is no term.
_SUBJECT = re.compile(r"^\s*(who|what|when|where)\s+(?:is|was|are|were)\s+(?:the\s+|an?\s+)?(.+?)\s*\?\s*$", re.I)


def subject(question: str) -> str:
    """The name a short question is about, or "" (a question that is not of that shape, or too long to be a name)."""
    found = _SUBJECT.match(question or "")
    if not found:
        return ""
    name = found.group(2).strip()
    if found.group(1).lower() == "when":
        name = name.rsplit(" ", 1)[0] if " " in name else ""  # "When was X released?": X
    return name if name and len(name) <= 100 and len(name.split()) <= 8 and "," not in name else ""


def _named(article: str, words: set[str]) -> str:
    """The named article's passage: its first paragraph (what the thing is) and the paragraphs that concern the answer,
    with twice the usual room, as the answer is mostly about it."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", article) if len(p.strip()) > 40 and not p.strip().startswith("==")]
    first = paragraphs[0][:PASSAGE_CHARS] if paragraphs else ""
    rest = relevant(article, words, 2 * PASSAGE_CHARS - len(first))
    if first and first not in rest:
        return "\n\n".join(x for x in (first, rest) if x)
    return rest or first


def wikipedia(question: str, words: set[str], lang: str, fetch=_request) -> list[tuple[str, str, str]]:
    """Articles found for the question on Wikipedia in one language: (title, address, the paragraphs that concern it).
    It searches by the question's own words (no "when", "who" or "how"), and reads only the hits whose title concerns the
    question or the answer (concerns), at most WIKI_ARTICLES, at once."""
    name, found = subject(question), []
    if name:
        article = wiki_article(lang, name, fetch)
        if article and "may refer to" not in article[:600]:
            passage = _named(article, words)
            if passage:
                found.append((name, f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(name.replace(' ', '_'))}", passage))
    query = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": name or " ".join(terms(question)) or question, "format": "json", "srlimit": WIKI_HITS})
    status, text = _wiki_get(f"{WIKI.format(lang=lang)}?{query}", fetch)
    if status != 200:
        return found
    try:
        titles = [hit["title"] for hit in json.loads(text)["query"]["search"]]
    except (ValueError, KeyError, TypeError):
        return found
    read = {title.casefold() for title, _, _ in found}
    titles = [title for title in titles if concerns(title, words) and "(disambiguation)" not in title and title.casefold() not in read][:WIKI_ARTICLES - len(found)]
    with ThreadPoolExecutor(max_workers=max(1, len(titles))) as pool:
        articles = list(pool.map(lambda title: wiki_article(lang, title, fetch), titles))
    for title, article in zip(titles, articles):
        passage = relevant(article, words) if article else ""
        if passage:
            found.append((title, f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}", passage))
    return found


def tavily(question: str, words: set[str], key: str | None = None, fetch=_request, sites: tuple[str, ...] = (), results: int = TAVILY_RESULTS, shared: int = 2) -> list[tuple[str, str, str]]:
    """Web pages found for the question by Tavily: (title, address, the passage it found), keeping only passages that
    share at least `shared` words with the question or the answer and that Tavily itself scores at least MIN_SCORE (its
    low-scored hits were noise: prices, unrelated news, profile pages). sites: only these sites (the Persian search)."""
    headers = {"Authorization": f"Bearer {key}"} if key else {"X-Tavily-Access-Mode": "keyless"}
    body = {"query": question[:400], "max_results": results, "search_depth": "basic", **({"include_domains": list(sites)} if sites else {})}
    status, text = fetch(TAVILY, body, headers, PAGE_TIMEOUT)
    if status != 200:
        return []
    try:
        results = json.loads(text).get("results", [])
    except ValueError:
        return []
    found = []
    for result in results:
        content = clean(str(result.get("content") or ""))
        if result.get("url") and float(result.get("score") or 0) >= MIN_SCORE and len(words & set(terms(content))) >= shared:
            found.append((str(result.get("title") or result["url"]), str(result["url"]), content[:PASSAGE_CHARS]))
    return found


def tavily_any(question: str, words: set[str], keys: list[str], fetch=_request, sites: tuple[str, ...] = (), results: int = TAVILY_RESULTS, shared: int = 2) -> list[tuple[str, str, str]]:
    """Tavily with each key in turn (D-251): the next one when one is refused, out of searches or asked too often; with
    none, its keyless mode."""
    if not keys:
        return tavily(question, words, None, fetch, sites, results, shared)
    first = next(_turn) % len(keys)
    for key in keys[first:] + keys[:first]:
        refused = []
        seen = lambda url, data=None, headers=None, timeout=None: _noted(fetch(url, data, headers, timeout), refused)
        found = tavily(question, words, key, seen, sites, results, shared)
        if not refused:
            return found
    return []


def _noted(answered: tuple[int, str], refused: list) -> tuple[int, str]:
    """A Tavily answer, noting a key it refused, ran out of searches on or asked to slow down (401, 429, 432, 433)."""
    if answered[0] in (401, 429, 432, 433):
        refused.append(answered[0])
    return answered


def _when(value: dict) -> str | None:
    """A Wikidata time as words: "31 March 1889", "March 1889" or "1889", by its precision."""
    match = re.match(r"^([+-])(\d+)-(\d\d)-(\d\d)", value.get("time", ""))
    if not match:
        return None
    year, month, day = int(match.group(2)), int(match.group(3)), int(match.group(4))
    year_text = f"{year}" + (" BC" if match.group(1) == "-" else "")
    precision = value.get("precision", 9)
    if precision >= 11 and month and day:
        return f"{day} {MONTHS[month - 1]} {year_text}"
    if precision == 10 and month:
        return f"{MONTHS[month - 1]} {year_text}"
    if precision == 7:
        return f"the {year // 100 + 1}th century"
    return year_text


def _amount(value: dict) -> str | None:
    try:
        number = float(value["amount"])
    except (KeyError, ValueError):
        return None
    shown = f"{int(number):,}" if number.is_integer() else f"{number:,.2f}".rstrip("0").rstrip(".")
    unit = UNITS.get(str(value.get("unit", "")).rsplit("/", 1)[-1], "")
    return f"{shown} {unit}".strip()


def wikidata(articles: list[tuple[str, str]], fetch=_request) -> list[tuple[str, str, str]]:
    """The facts Wikidata holds for Wikipedia articles [(language, title)], one passage of plain sentences per article:
    (title, address, sentences). Each property's preferred statement is taken, else its latest; a population or similar
    number carries its year."""
    found, seen = [], set()
    for lang, title in articles:
        query = urllib.parse.urlencode({"action": "wbgetentities", "sites": f"{lang}wiki", "titles": title, "props": "claims|labels", "languages": f"en|{lang}", "format": "json"})
        status, text = _wiki_get(f"{WIKIDATA}?{query}", fetch)
        if status != 200:
            continue
        try:
            entity = next(iter(json.loads(text)["entities"].values()))
        except (ValueError, KeyError, StopIteration):
            continue
        if "missing" in entity or "claims" not in entity or entity.get("id") in seen:
            continue  # one entity once, though its Persian and English articles were both found
        seen.add(entity.get("id"))
        name = (entity.get("labels", {}).get("en") or entity.get("labels", {}).get(lang) or {}).get("value", title)
        facts, items = [], set()
        for prop, label in FACTS.items():
            statements = [c for c in entity["claims"].get(prop, []) if c.get("mainsnak", {}).get("snaktype") == "value"]
            if not statements:
                continue
            preferred = [c for c in statements if c.get("rank") == "preferred"]
            claim = (preferred or statements)[-1]
            data = claim["mainsnak"]["datavalue"]
            kind, value = data.get("type"), data.get("value")
            if kind == "time":
                shown = _when(value)
            elif kind == "quantity":
                shown = _amount(value)
                when = (claim.get("qualifiers", {}).get("P585") or [{}])[0].get("datavalue", {}).get("value")
                if shown and isinstance(when, dict):
                    shown = f"{shown} (in {_when(when)})"
            elif kind == "wikibase-entityid":
                shown = f"@{value.get('id')}"
                items.add(value.get("id"))
            else:
                shown = None
            if shown:
                facts.append((label, shown))
        if not facts:
            continue
        if items:  # the names of the places, people and countries the facts point to
            query = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(sorted(items)[:50]), "props": "labels", "languages": f"en|{lang}", "format": "json"})
            status, text = _wiki_get(f"{WIKIDATA}?{query}", fetch)
            names = {}
            if status == 200:
                try:
                    for qid, item in json.loads(text)["entities"].items():
                        names[qid] = (item.get("labels", {}).get("en") or item.get("labels", {}).get(lang) or {}).get("value", qid)
                except (ValueError, KeyError):
                    pass
            facts = [(label, names.get(shown[1:], shown[1:]) if shown.startswith("@") else shown) for label, shown in facts]
        sentences = " ".join(f"The {label} of {name} is {shown}." for label, shown in facts)
        found.append((name, f"https://www.wikidata.org/wiki/{entity.get('id', '')}", sentences))
    return found


def _country_names(fetch=_request) -> dict[str, str]:
    """The World Bank's countries by lower-cased name (and the part before a comma: "Iran, Islamic Rep." gives
    "iran"), with COUNTRY_ALIASES; asked once a session. Regions and income groups are left out."""
    if not _countries:
        status, text = fetch(f"{WORLD_BANK}/country?format=json&per_page=400", None, None, PAGE_TIMEOUT)
        if status == 200:
            try:
                for country in json.loads(text)[1]:
                    if (country.get("region") or {}).get("value") == "Aggregates":
                        continue
                    name = country["name"].lower()
                    _countries[name] = _countries.get(name) or country["id"]
                    _countries[name.split(",")[0].strip()] = country["id"]
            except (ValueError, KeyError, IndexError, TypeError):
                pass
        _countries.update({name: code for name, code in COUNTRY_ALIASES.items() if name not in _countries})
    return _countries


def world_bank(question: str, fetch=_request) -> list[tuple[str, str, str]]:
    """The World Bank's latest figure for each figure the question asks about (population, GDP, life expectancy...)
    in each country it names: (title, address, a sentence with the figure and its year). Nothing when it names no
    country or asks about no such figure."""
    lowered = f" {question.lower()} "
    asked = [(label, code, shown) for label, (cues, code, shown) in INDICATORS.items() if any(cue in lowered for cue in cues)]
    if not asked:
        return []
    # A question about a place inside a country ("the city of Bam", "Bam, Iran") must not get the whole country's figure,
    # which the check could read as contradicting the place's own.
    if any(word in lowered for word in PLACE_WORDS):
        return []
    names = _country_names(fetch)
    found_codes = list(dict.fromkeys(
        code for name, code in sorted(names.items(), key=lambda kv: -len(kv[0]))
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", lowered) and not re.search(rf",\s*{re.escape(name)}(?!\w)", lowered)
    ))[:2]
    found = []
    for country in found_codes:
        for label, code, shown in asked[:3]:
            status, text = fetch(f"{WORLD_BANK}/country/{country}/indicator/{code}?format=json&mrnev=1", None, None, PAGE_TIMEOUT)
            if status != 200:
                continue
            try:
                row = json.loads(text)[1][0]
                value, year, name = float(row["value"]), row["date"], row["country"]["value"]
            except (ValueError, KeyError, IndexError, TypeError):
                continue
            found.append((f"{name}: {label}", f"https://data.worldbank.org/indicator/{code}?locations={row.get('country', {}).get('id', '')}",
                          f"According to the World Bank, the {label} of {name.split(',')[0]} was {shown.format(value)} in {year}."))
    return found


def scholarly(question: str, words: set[str], fetch=_request) -> list[tuple[str, str, str]]:
    """Scholarly works found by OpenAlex for a question about research: (title, address, a sentence with their
    authors, year, venue and DOI), keeping works whose title shares two words with the question or the answer."""
    if not any(cue in question.lower() for cue in RESEARCH):
        return []
    query = urllib.parse.urlencode({"search": " ".join(terms(question))[:300] or question[:300], "per_page": SCHOLARLY_RESULTS,
                                    "select": "id,title,publication_year,authorships,primary_location,doi,cited_by_count"})
    status, text = fetch(f"{OPENALEX}?{query}", None, None, PAGE_TIMEOUT)
    if status != 200:
        return []
    try:
        works = json.loads(text).get("results", [])
    except ValueError:
        return []
    found = []
    for work in works:
        title = str(work.get("title") or "")
        if not title or len(words & set(terms(title))) < 2:
            continue
        authors = [a["author"]["display_name"] for a in work.get("authorships", []) if a.get("author", {}).get("display_name")]
        venue = ((work.get("primary_location") or {}).get("source") or {}).get("display_name")
        sentence = f'The work "{title}" by {", ".join(authors[:4]) or "unknown authors"}{" et al." if len(authors) > 4 else ""} was published in {work.get("publication_year")}'
        sentence += f" in {venue}" if venue else ""
        sentence += f" (DOI {work['doi'].removeprefix('https://doi.org/')})." if work.get("doi") else "."
        found.append((title, work.get("doi") or work.get("id") or OPENALEX, sentence))
    return found


def _same(evidence: str, source: str) -> bool:
    flat = lambda text: " ".join(text.split())
    return bool(evidence.strip()) and flat(evidence) in flat(source)


def stances(report: Report | None, texts: list[str]) -> list[str]:
    """Each source's label from the claims' evidence (by its source id, or else by its words found in the source):
    contradicts when a contradicted claim's evidence is in it, supports when a supported one's is, else unrelated;
    unjudged under the light check, which has no evidence."""
    labels = []
    for i, source in enumerate(texts):
        if report is None:
            labels.append("unjudged")
            continue
        here = [
            claim for claim in report.claims
            if claim.evidence and (claim.evidence.document_id == f"source{i + 1}" or (claim.evidence.document_id is None and _same(claim.evidence.text, source)))
        ]
        if any(claim.status == "contradicted" for claim in here):
            labels.append("contradicts")
        elif any(claim.status == "supported" for claim in here):
            labels.append("supports")
        else:
            labels.append("unrelated")
    return labels


ALONE = 6  # at most this many sources are judged again on their own, when the check found a claim contradicted
SUPPORT_WORDS = 2  # a sentence of the answer and a source it is close to share at least this many words, numbers aside


def supported_by(text: str, source: str, encode=None) -> bool:
    """Whether a source on its own supports the answer, by the light check (rag/answer.py) in well under a second instead of
    the whole engine's 2 to 11 s (D-255): a sentence of the answer close to one of the source's sentences, every number
    and date it gives found in the source, and at least SUPPORT_WORDS of its words, numbers aside, in the source."""
    words = lambda t: {w for w in terms(t) if not any(ch.isdigit() for ch in w)}
    held = words(source)
    return any(c.status == "close" and len(words(c.text) & held) >= SUPPORT_WORDS for c in light_check(text, [SimpleNamespace(text=source)], encode))


def judge_each(text: str, question: str, texts: list[str], labels: list[str], engine, cancelled=None, report: Report | None = None, encode=None) -> list[str]:
    """The check names one evidence for each claim, so a second source saying the same thing was left "unrelated".
    Each source left so becomes "supports" when the light check finds it supports the answer on its own (supported_by).
    Judging each one with the whole engine instead took two thirds of the online answer's time: on "What is the distance
    from the Earth to the Moon?", 33 s of 48 s for four sources, and about 90 s for six on the owner's run (D-255). Only
    when the check against all the sources (report) found a claim contradicted are the sources still left (up to ALONE)
    judged again by the whole engine on their own, since only it can say a source contradicts: one becomes "contradicts"
    only when a claim it contradicts alone is one the whole check found contradicted too, since alone a source that simply
    lacks the answer's number but holds other numbers reads as a contradiction (a trial marked five sources of a right
    answer so), while the World Bank's figure against a wrong population is a real one (D-197)."""
    wrong = {claim.text for claim in (report.claims if report else []) if claim.status == "contradicted"}
    labels = list(labels)
    for i in [i for i, label in enumerate(labels) if label == "unrelated"]:
        _proceed(cancelled)
        if supported_by(text, texts[i], encode):
            labels[i] = "supports"
    if not wrong:
        return labels
    for i in [i for i, label in enumerate(labels) if label == "unrelated"][:ALONE]:
        _proceed(cancelled)
        try:
            alone = engine.analyze(make_sample(text, [texts[i]], question, sample_id=f"free-source{i + 1}"), cancelled=cancelled)
        except NotChecked:
            continue
        said = stances(alone, [texts[i]])[0]
        if said == "supports":
            labels[i] = "supports"
        elif said == "contradicts" and any(claim.status == "contradicted" and claim.text in wrong and _about_same(claim) for claim in alone.claims):
            labels[i] = "contradicts"
    return labels


def _about_same(claim) -> bool:
    """A contradiction's evidence speaks of what the claim speaks of: two words other than numbers in common ("population"
    and "Iran"), so a source on Iran's life expectancy does not count against a claim on its population."""
    words = lambda text: {word for word in terms(text) if not any(ch.isdigit() for ch in word)}
    return bool(claim.evidence) and len(words(claim.text) & words(claim.evidence.text)) >= 2


def _look(question: str, picture: bytes, root: Path, fetch) -> tuple[Service, str] | None:
    """An online vision model's answer about the picture (rag/second.py's look): the service that wrote it and the answer,
    or None when no vision service has a key or none answered."""
    from truth_guardian.rag.second import look  # here, as rag/second.py reads this module

    found = look(question, picture, root, fetch)
    if not found:
        return None
    by, answer, _ = found
    name, model = by.split("/", 1)
    return Service(name, model, None), answer


def answer_free(
    question: str,
    engine,
    emit: Callable[[dict], None] | None = None,
    cancelled: threading.Event | None = None,
    root: Path = ROOT,
    fetch=_request,
    sleep=time.sleep,
    history: list[dict] | None = None,
    earlier: str = "",
    told: list[dict] | None = None,
    more_sources: Callable[[str], list[dict]] | None = None,
    picture: bytes | None = None,
    attached: str = "",
) -> Answer:
    """A free model's answer, checked by the local Guardian against the pages it named and the Wikipedia articles found
    for it. `fetch` and `sleep` stand in for the network and the clock in tests. NotAvailable when no free service answers.
    history, earlier and told: the conversation, from rag/memory.py's context (D-252). A model with no answer gets the
    status no_answer, unchecked, with its own words in `original` when it wrote any. With the Guardian's own answer
    written at the same time (rag/both.py, D-341): more_sources gives, for the answer's words, the Guardian's own
    sources to check it against too (its documents' passages and the offline encyclopedia's articles, as dicts with a
    title and a text); picture, an image added with the question, which an online vision model looks at and answers
    about; attached, what the files added with the question say, given to the model with the question."""
    started = time.perf_counter()
    emit = emit or (lambda event: None)
    stage = lambda name, **more: emit({"type": "stage", "stage": name, "t": round(time.perf_counter() - started, 2), **more})
    done = lambda **fields: Answer(question=question, searched_for=question, seconds=round(time.perf_counter() - started, 2), **fields)
    if attached:
        earlier = f"{earlier}\n\n{ATTACHED}{attached}".strip()
    # An image added with the question goes to an online vision model with the question (D-341); with none that answers,
    # the text models are asked with the words read in the files.
    looked = _look(question, picture, root, fetch) if picture else None
    if looked:
        service, reply = looked
        name, model = service.name, service.model
        stage("online", provider=name, model=model)
    # Each free model in turn: a busy one, or one that refuses its key, hands the question to the next key at once; a
    # service that fails otherwise (down, too slow) is passed over with all its keys. Only the last is waited for, when
    # it asks for a short wait.
    chain = [] if looked else providers(settings(root))
    failures, passed = [], set()
    if not looked:
        reply = None
    for at, service in enumerate(chain):
        name, model = service.name, service.model
        if name in passed:
            continue
        last = at == len(chain) - 1
        stage("online", provider=name, model=model)
        try:
            try:
                reply = generate(question, service, fetch, TIMEOUT if last else FIRST_TIMEOUT, history, earlier)
            except Busy as busy:
                if not last:
                    raise
                if busy.seconds > LONGEST_WAIT:
                    raise NotAvailable(f"the free service {name} is busy; try again in {busy.seconds} s") from busy
                stage("waiting", seconds=busy.seconds)
                for _ in range(busy.seconds):
                    _proceed(cancelled)
                    sleep(1)
                stage("online", provider=name, model=model)
                reply = generate(question, service, fetch, TIMEOUT, history, earlier)
            break
        except NotAvailable:
            raise
        except Busy as busy:
            if last:
                raise NotAvailable(f"the free service {name} is still busy; try again in {busy.seconds} s") from busy
            failures.append(f"{name}: busy")
        except BadKey as e:
            if last:
                raise NotAvailable(f"the free service {name} did not answer: {e}") from e
            failures.append(str(e))
        except (OSError, ValueError) as e:
            if last:
                raise NotAvailable(f"the free service {name} did not answer: {str(e)[:200]}") from e
            failures.append(f"{name}: {str(e)[:80]}")
            passed.add(name)
    else:
        if not looked:
            raise NotAvailable("no free service answered: " + "; ".join(failures))
    generator = f"{GENERATOR}:{name}/{model}"
    _proceed(cancelled)
    text, urls = split_reply(reply)
    if text and history and not looked and not same_language(question, text):
        # An answer in another language than the question's is asked for once more without the latest turns, which pulled
        # it into theirs (D-256); kept only when that one is in the question's language.
        stage("online", provider=name, model=model)
        try:
            again = generate(question, service, fetch, TIMEOUT, None, earlier)
        except (Busy, BadKey, OSError, ValueError):
            again = ""
        if again and same_language(question, split_reply(again)[0]):
            reply = again
            text, urls = split_reply(reply)
    if not text:
        return done(status="unchecked", text="", generator=generator, notes=["the free model wrote no answer"])
    if no_answer(text):  # the Guardian looks again on this computer (rag/recall.py, D-252)
        return done(status="no_answer", text="", generator=generator, original=None if NO_ANSWER in text.upper().replace(" ", "_") else text)
    # The person's own words that hold a word of the answer the question does not: checked against, as theirs (D-252).
    theirs = sources_from(told or [], question, text)
    # What the answer says of the model that wrote it, against the model that did (rag/selfname.py, D-251).
    me = who(service)
    identity = selfname.check(text, *me, also=("GPT",) if name == "pollinations" else ())

    def finish(listed: list[dict], labels: list[str], **fields) -> Answer:
        """The answer with what it says of itself; when it speaks of itself, the model that answered is a source too
        (Truth Guardian's own record of the model it asked), supporting or contradicting what it says."""
        if identity.claims:
            wrong = any(c.status == "wrong" for c in identity.claims)
            listed = [*listed, {"title": "Truth Guardian: the model that answered", "url": "", "found_by": "guardian",
                                "text": f"Truth Guardian asked this question of {identity.written_by}; that model wrote the answer."}]
            labels = [*labels, "contradicts" if wrong else "supports"]
        return done(generator=generator, identity=identity, citations=_citations(listed, labels), **fields)
    emit({"type": "text", "text": text})

    stage("sources")
    words = set(terms(f"{question} {text}"))
    code = (detect(f"{question} {text}").code or "en").split("-")[0].lower()
    langs = list(dict.fromkeys([code if code in WIKI_LANGS else "en", "en"]))
    # Every page the model named, every Wikipedia search and the web search are read at once, not one after another;
    # then Wikidata's facts for the articles found.
    persian = "fa" in {code, (detect(question).code or "").split("-")[0].lower()}
    tavily_keys = numbered(settings(root), "TAVILY_API_KEY")
    with ThreadPoolExecutor(max_workers=len(urls) + len(langs) + 4) as pool:
        pages = [pool.submit(read_page, url, words, fetch) for url in urls]
        searches = [pool.submit(wikipedia, question, words, lang, fetch) for lang in langs]
        # For a Persian question the general search is a second voice beside the Persian sites, so it must share more.
        web = pool.submit(tavily_any, question, words, tavily_keys, fetch, (), TAVILY_RESULTS, 3 if persian else 2)
        # A Persian question also searches the reliable Persian sites, where Persian facts are best found.
        fa_web = pool.submit(tavily_any, question, words, tavily_keys, fetch, FA_SITES, FA_RESULTS) if persian else None
        # A country's figure from the World Bank, a research question's works from OpenAlex: only when asked of their kind.
        figures = pool.submit(world_bank, question, fetch)
        works = pool.submit(scholarly, question, words, fetch)
        read = [page.result() for page in pages]
        found = [search.result() for search in searches]
        on_web = web.result()
        on_fa_web = fa_web.result() if fa_web else []
        on_figures = figures.result()
        on_works = works.result()
    articles = [(lang, title) for lang, hits in zip(langs, found) for title, _, _ in hits]
    articles += [(m.group(1), urllib.parse.unquote(m.group(2)).replace("_", " ")) for url in urls if (m := _WIKI_PAGE.match(url))]
    facts = wikidata(list(dict.fromkeys(articles))[:4], fetch)
    _proceed(cancelled)
    sources: list[dict] = [{"title": t["title"], "url": "", "text": t["text"], "opened": True, "state": "ok", "found_by": "conversation"} for t in theirs]
    sources += [{"title": url, "url": url, "text": passage, "opened": state == "ok", "state": state, "found_by": "model"} for url, (passage, state) in zip(urls, read)]
    for lang, hits in zip(langs, found):
        for title, url, passage in hits:
            same = [s for s in sources if urllib.parse.unquote(s["url"]).replace(" ", "_") == urllib.parse.unquote(url)]
            if same:  # the model named the very article the Guardian found: one source, brought by both
                same[0]["found_by"] = "both"
                if not same[0]["text"]:
                    same[0].update(text=passage, opened=True, state="ok")
            else:
                sources.append({"title": f"Wikipedia ({lang}): {title}", "url": url, "text": passage, "opened": True, "state": "ok", "found_by": "guardian"})
    for title, url, passage in [*[(f"(fa) {t}", u, p) for t, u, p in on_fa_web], *on_web]:
        same = [s for s in sources if s["url"].rstrip("/") == url.rstrip("/")]
        if same:
            if same[0]["found_by"] == "model":
                same[0]["found_by"] = "both"
            if not same[0]["text"]:
                same[0].update(text=passage, opened=True, state="ok")
        elif "wikipedia.org/wiki/" not in url:  # Wikipedia is read whole above; a search snippet of it adds nothing
            sources.append({"title": f"Web: {title}", "url": url, "text": passage, "opened": True, "state": "ok", "found_by": "guardian"})
    for name, url, sentences in facts:
        sources.append({"title": f"Wikidata: {name}", "url": url, "text": sentences, "opened": True, "state": "ok", "found_by": "guardian"})
    for name, url, sentence in on_figures:
        sources.append({"title": f"World Bank: {name}", "url": url, "text": sentence, "opened": True, "state": "ok", "found_by": "guardian"})
    for name, url, sentence in on_works:
        sources.append({"title": f"OpenAlex: {name}", "url": url, "text": sentence, "opened": True, "state": "ok", "found_by": "guardian"})
    # The Guardian's own sources, found while the model answered (rag/both.py, D-341): its documents' passages and the
    # offline encyclopedia's articles nearest the answer, each once.
    if more_sources is not None:
        for own in more_sources(text):
            if own.get("text", "").strip() and not any(s["text"] == own["text"] for s in sources):
                sources.append({"url": "", "opened": True, "state": "ok", "found_by": "guardian", **own})
    # An answer that calls itself Truth Guardian is checked against the record the model was given of it (D-338), so its
    # words on how it was trained and how it works are judged by what is true of it, not by pages found for "your name".
    if "Truth Guardian" in selfname.names_in(text):
        about = selfname.ABOUT.get((detect(text).code or "").split("-")[0].lower(), ABOUT)
        sources.append({"title": selfname.RECORD_TITLE, "url": "", "text": about, "opened": True, "state": "ok", "found_by": "guardian"})

    # What each source is before any check: a page that does not exist, one that could not be read, one with nothing on
    # the answer, or one to check against.
    first = {"not_found": "not_found", "blocked": "missing"}
    opened = [s for s in sources if s["state"] == "ok" and s["text"].strip()]
    # A source in a language the full check does not read (a Persian page beside an English answer) would turn the whole
    # check into the light one; it is listed and left out of the check, read but not judged.
    said = (detect(text).code or "").split("-")[0].lower()
    if said in CHECKED:
        apart = [s for s in opened if (detect(s["text"]).code or said).split("-")[0].lower() not in CHECKED]
        opened = [s for s in opened if s not in apart]
        for s in apart:
            s["state"] = "apart"
        first["apart"] = "unjudged"
    elif said == "fa":
        # A Persian answer is checked in full by the Persian check (P2, D-230), which reads Persian sources only: against
        # the Persian sources found, the others read but not judged; with none, the light check reads them all (D-253).
        # The Persian detector reads every source in windows beside each sentence, slowly on this computer's CPU (one
        # source of 3,000 characters took more than a minute): it reads the sentences of each closest to the answer, of
        # the PERSIAN_SOURCES closest sources, as it was trained on one short passage (PsiloQA).
        farsi = [s for s in opened if (detect(s["text"]).code or "").split("-")[0].lower() == "fa"]
        if farsi:
            told = set(terms(text))
            for s in farsi:
                s["text"] = closest(s["text"], told, PERSIAN_CHARS) or s["text"][:PERSIAN_CHARS]
            farsi = sorted(farsi, key=lambda s: -len(told & set(terms(s["text"]))))[:PERSIAN_SOURCES]
            for s in opened:
                if s not in farsi:
                    s["state"] = "apart"
            opened = farsi
            first["apart"] = "unjudged"
    notes = [BOTH_NOTE if more_sources is not None else NOTE]
    gone = [s["url"] for s in sources if s["state"] == "not_found"]
    shut = [s["url"] for s in sources if s["state"] == "blocked"]
    if gone:
        notes.append(f"{len(gone)} page(s) the model named do not exist (the address answers not found): " + ", ".join(gone))
    if shut:
        notes.append(f"{len(shut)} page(s) the model named could not be read; the site may keep programs out: " + ", ".join(shut))
    if theirs:
        notes.append(SAID_NOTE)
    elif not urls:
        notes.append("the model named no page for its answer")
    before = lambda s, judged: first.get(s["state"]) or ("unrelated" if not s["text"].strip() else judged)
    if not opened:
        return finish(sources, [before(s, "unrelated") for s in sources], status="unchecked", text=text, notes=[*notes, "no source was found to check it against"])

    stage("check")
    sample = make_sample(text, [s["text"] for s in opened], question, sample_id="free", origins=[s["title"] for s in opened])
    report, light = None, []
    try:
        report = engine.analyze(sample, cancelled=cancelled)
        status = "checked"
    except NotChecked as refused:
        if refused.reason != "language":
            return finish(sources, [before(s, "unjudged") for s in sources], status="unchecked", text=text, notes=[*notes, str(refused)])
        light = light_check(text, [SimpleNamespace(text=s["text"]) for s in opened])
        status = "light"
    texts = [s["text"] for s in opened]
    judged = stances(report, texts)
    if report is not None:
        judged = judge_each(text, question, texts, judged, engine, cancelled, report)
    labels = iter(judged)
    found = [next(labels) if s in opened else before(s, "unrelated") for s in sources]
    # The sentences the answer says of itself are judged by what Truth Guardian knows of the model it asked (D-251).
    report = selfname.mark(report, identity) if report is not None else None
    return finish(sources, found, status=status, text=text, report=report, light=selfname.mark_light(light, identity), notes=notes)



# ---- Mending a wrong online answer (D-466): the Guardian corrects it, helped by more of the article and a proposal ----
MORE_CHARS = 1_200
REWRITE = (
    "You correct one sentence. Rewrite the sentence so that it says only what the source says, keeping its subject and "
    "its language, as one sentence, changing as few words as you can. Use only names, numbers and dates written in the "
    "source. If the source does not say what the sentence is about, reply with exactly NONE. Reply with the sentence alone."
)
# The services the helper asks, in this order: those with the largest quota first, Groq near the end, so the people's
# answers keep its quota. A service that refuses (402: the Mistral keys need a subscription here) hands it to the next.
HELPER_ORDER = ("mistral", "nvidia", "cloudflare", "groq", "openrouter", "pollinations")
HELPER_TRIES = 4
_SPECIFIC = re.compile(r"\b(?:\d[\d.,:/-]*|[A-Z][\w'’-]*)")


def more_for(sentences: list[str], question: str, lang: str = "en", fetch=_request, book=None) -> list[tuple[str, str]]:
    """For the sentences the check did not find in the sources, the sentences closest to them in the whole article the
    question names (its opening alone was read before): the online Wikipedia article and the offline encyclopedia's,
    when it is on this computer, MORE_CHARS of each. [] when no sentence is flagged or no article is named or found."""
    name = subject(question)
    words = set(terms(" ".join(sentences)))
    if not sentences or not name or not words:
        return []
    found = []
    article = wiki_article(lang, name, fetch)
    if article:
        found.append((f"Wikipedia ({lang}): {name}", closest(clean(article), words, MORE_CHARS)))
    try:
        page = book.article(name, 200_000) if book is not None and book.installed() else None
    except (OSError, ValueError, RuntimeError):  # the encyclopedia is a help: the online article stands alone
        page = None
    if page is not None and getattr(page, "text", ""):
        found.append((f"Encyclopedia: {name}", closest(page.text, words, MORE_CHARS)))
    return [(title, passage) for title, passage in found if passage.strip()]


def _specific(text: str) -> set[str]:
    return {w.lower() for w in _SPECIFIC.findall(text or "")}


def _unfound(text: str, texts: list[str], question: str = "") -> set[str]:
    """The names, numbers and dates a sentence puts forward that no source holds and the question does not give: its
    first word aside ("It", "The"), which is capitalized only for starting the sentence."""
    found = _SPECIFIC.findall(text or "")
    words = {w.lower() for w in found[1:]} if found and (text or "").lstrip().startswith(found[0]) else {w.lower() for w in found}
    words -= _specific(question)
    every = " ".join(texts)
    return {w for w in words if not re.search(rf"(?<!\w){re.escape(w)}(?!\w)", every, re.I)}


NEARLY_SHARE = 0.5


def nearly(report, texts: list[str], question: str) -> bool:
    """D-467 (the owner's rule: an answer nearly right is taken, a sentence whose error is not shown is not taken out):
    no claim contradicted, at least NEARLY_SHARE of the claims supported, and each claim not found naming nothing (no
    name, number or date) the sources lack. "Popular in bars around the world" does not count against an answer; "created
    by Bram Coulter" does. A label for the requery bot alone: the verdict, fusion.py and every number are unchanged."""
    claims = getattr(report, "claims", None) or []
    if not claims or any(c.status == "contradicted" for c in claims):
        return False
    if sum(c.status == "supported" for c in claims) < NEARLY_SHARE * len(claims):
        return False
    return all(not _unfound(c.text, texts, question) for c in claims if c.status != "supported")


def propose(sentence: str, source: str, question: str, values: dict[str, str], fetch=_request, timeout: float = TIMEOUT) -> str | None:
    """An online model asked to rewrite one wrong sentence from the source, in HELPER_ORDER: a service that refuses or
    fails hands it to the next service, at most HELPER_TRIES asked. Only a proposal: None unless it differs from the sentence and every name and number
    it puts in stands in the source; the Guardian then checks the answer that holds it."""
    if not sentence.strip() or not source.strip():
        return None
    services = sorted(providers(values), key=lambda s: HELPER_ORDER.index(s.name) if s.name in HELPER_ORDER else len(HELPER_ORDER))
    refused: set[str] = set()
    messages = [{"role": "system", "content": REWRITE},
                {"role": "user", "content": f"Question: {question}\nSource: {source}\nSentence: {sentence}"}]
    for service in services:
        if service.name in refused:
            continue
        if len(refused) >= HELPER_TRIES:
            break
        spec = PROVIDERS[service.name]
        headers = {"Authorization": f"Bearer {service.key}"} if service.key else {}
        payload = {"model": service.model, "messages": messages, "temperature": 0}
        try:
            status, text = fetch(spec["url"].format(account=service.account or ""), payload, headers, timeout)
            reply = json.loads(text)["choices"][0]["message"]["content"] if status == 200 else None
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            reply = None
        if not isinstance(reply, str) or not reply.strip():
            refused.add(service.name)
            continue
        proposal = " ".join(reply.strip().strip('"').split())
        if proposal.upper().startswith("NONE") or proposal == " ".join(sentence.split()) or len(proposal) > 2 * len(sentence) + 40:
            return None
        new = _specific(proposal) - _specific(sentence)
        return proposal if all(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", source, re.I) for w in new) else None
    return None


def heal_online(answer: Answer, engine, cancelled=None, root: Path = ROOT, fetch=_request, book=None) -> tuple[Answer | None, list[dict]]:
    """D-466: an online answer the check did not find grounded, mended by the Guardian against its sources (heal.py: a
    wrong name or number becomes the source's, a contradicted sentence the source's, a part no source holds is left out).
    Two helps come first and second: the whole article is read for each flagged sentence (more_for), so the right value
    can be found; and a part Heal could only leave out is proposed again by an online model from the source (propose),
    kept only when the Guardian then finds the answer grounded with it. (the mended answer with its own stances, the
    changes) when it is judged grounded, else (None, the changes); the check, the models and every number are untouched."""
    from truth_guardian.heal import heal

    report = answer.report
    if answer.status != "checked" or report is None or report.verdict == "grounded" or not (answer.text or "").strip():
        return None, []
    at = [i for i, c in enumerate(answer.citations) if (c.text or "").strip() and c.found_by != "conversation"]
    if not at:
        return None, []
    sources = [{"title": answer.citations[i].document, "text": answer.citations[i].text, "url": answer.citations[i].place or "", "found_by": answer.citations[i].found_by} for i in at]
    if nearly(report, [s["text"] for s in sources], answer.question) and any(answer.citations[i].stance == "supports" for i in at):
        return answer, []  # nearly right as it stands: taken whole, nothing struck (D-467)
    flagged = [c.text for c in report.claims if c.status != "supported"]
    try:
        more = more_for(flagged, answer.question, fetch=fetch, book=book)
    except (OSError, ValueError):
        more = []
    sources += [{"title": title, "text": passage, "url": "", "found_by": "guardian"} for title, passage in more]
    texts = [s["text"] for s in sources]
    check = lambda s: engine.analyze(s, cancelled=cancelled)

    def mend(text: str):
        sample = make_sample(text, texts, answer.question, sample_id="free-mend", origins=[s["title"] for s in sources])
        healing = heal(sample, check, attribute=False)  # no part is taken out only for raising the answer's risk (D-467)
        return healing, [{"original": c.original, "new": c.new, "reason": c.reason} for round_ in healing.changes for c in round_]

    healing, changes = mend(answer.text)
    left_out = [c["original"] for c in changes if not c["new"] and c["original"].strip()]
    if left_out and not (cancelled is not None and cancelled.is_set()):
        values = settings(root)
        offered = {}
        for part in left_out:
            near = closest(" ".join(texts), set(terms(part)), MORE_CHARS)
            proposal = propose(part, near, answer.question, values, fetch)
            if proposal:
                offered[part] = (proposal, closest(near, set(terms(proposal)), 300))
        if offered:
            text = answer.text
            for part, (proposal, _) in offered.items():
                text = text.replace(part, proposal, 1)
            again, more_changes = mend(text)
            final_again = again.reports[-1]  # grounded, or nearly right (D-467): no part is taken out only for raising the risk
            if (final_again.verdict == "grounded" or nearly(final_again, texts, answer.question)) and all(p in again.answer for p, _ in offered.values()):
                healing = again
                changes = [{"original": part, "new": p, "reason": "rewritten from the sources by an online model, checked by the Guardian", "source": s}
                           for part, (p, s) in offered.items()] + more_changes
    final, text = healing.reports[-1], healing.answer
    # D-467: a part left out that was not contradicted and names nothing the sources lack (a general sentence) was not
    # shown wrong: it is put back, and the answer checked once more with it.
    against = {c.text for r in [report, *healing.reports] for c in r.claims if c.status == "contradicted"}
    general = [c for c in changes if not c["new"] and not c.get("source") and not _unfound(c["original"], texts, answer.question)
               and not any(c["original"] in x or x in c["original"] for x in against)]
    if general and not (cancelled is not None and cancelled.is_set()):
        rest = [c for c in changes if c not in general]
        back = answer.text
        for c in rest:
            back = back.replace(c["original"], c["new"], 1)
        again = check(make_sample(back, texts, answer.question, sample_id="free-mend", origins=[s["title"] for s in sources]))
        if again.verdict == "grounded" or nearly(again, texts, answer.question):
            final, text, changes = again, back, rest
    if final.verdict != "grounded" and not nearly(final, texts, answer.question) or not text.strip():
        return None, changes
    labels = judge_each(text, answer.question, texts, stances(final, texts), engine, cancelled, final)
    citations = list(answer.citations)
    for i, label in zip(at, labels):
        citations[i] = citations[i].model_copy(update={"stance": label})
    citations += _citations(sources[len(at):], labels[len(at):])
    for n, c in enumerate(citations, 1):
        citations[n - 1] = c.model_copy(update={"n": n})
    return answer.model_copy(update={"text": text, "report": final, "citations": citations}), changes


ROLES = {"model": "cited by the model", "guardian": "found by the Guardian", "both": "cited by the model and found by the Guardian",
         "conversation": "your own words earlier in this conversation"}


def _citations(sources: list[dict], labels: list[str]) -> list[Citation]:
    return [
        Citation(n=n, document=s["title"], collection=CONVERSATION if s["found_by"] == "conversation" else "web", page=None, text=s["text"], place=s["url"],
                 role=ROLES[s["found_by"]], stance=label, found_by=s["found_by"])
        for n, (s, label) in enumerate(zip(sources, labels), 1)
    ]


# ---- Whether the free online services can be reached now (D-202), for the second lamp on the home page ----
# Each is asked something that costs nothing: a model list, a key's own page, a site's info. Tavily is not asked (a
# search would spend a credit), only whether its key is set. The result is kept a minute, so the page's polling never
# adds up to many requests.
PROBES = {
    "groq": ("https://api.groq.com/openai/v1/models", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/key", "OPENROUTER_API_KEY"),
    "pollinations": ("https://text.pollinations.ai/models", None),
    "wikipedia": ("https://en.wikipedia.org/w/api.php?action=query&meta=siteinfo&format=json", None),
}
STATUS_KEPT = 60.0
_status: dict = {}


def online_status(root: Path = ROOT, fetch=_request, now=time.monotonic) -> dict:
    """{"state": "online" | "partly" | "offline", "answer": [services that answer], "search": [sources that answer],
    "keys": [keys set]}: online when a model and Wikipedia answer, partly when only one of them does."""
    if _status and now() - _status["at"] < STATUS_KEPT:
        return _status["value"]
    values = settings(root)

    def ask(name: str) -> bool:
        url, key_name = PROBES[name]
        if key_name and not values.get(key_name):
            return False
        status, _ = fetch(url, None, {"Authorization": f"Bearer {values[key_name]}"} if key_name else None, PAGE_TIMEOUT)
        return status == 200

    with ThreadPoolExecutor(max_workers=len(PROBES)) as pool:
        answered = dict(zip(PROBES, pool.map(ask, PROBES)))
    answer = [name for name in ("groq", "openrouter", "pollinations") if answered[name]]
    search = ["wikipedia"] * answered["wikipedia"] + ["tavily"] * bool(values.get("TAVILY_API_KEY"))
    state = "online" if answer and answered["wikipedia"] else "partly" if answer or answered["wikipedia"] else "offline"
    value = {"state": state, "answer": answer, "search": search, "keys": [k for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "TAVILY_API_KEY") if values.get(k)]}
    _status.update(at=now(), value=value)
    return value
