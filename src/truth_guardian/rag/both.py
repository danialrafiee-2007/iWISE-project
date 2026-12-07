"""The home page's online answer and the Guardian's own, written at the same time and compared (D-341).

The owner's strategy for the home page (2026-12-07): whatever the person gives, a question written or spoken, or a
recording or an image added with it, goes at once to the online model and to the Guardian.

- Online: the free model answers (rag/free.py; an image goes to an online vision model, rag/second.py), and the
  Guardian checks the answer against the pages the model named, the sources it finds online and its own sources below,
  marking the words at fault.
- The Guardian: its own data, the documents on this computer and the offline encyclopedia (rag/encyclopedia.py,
  searched with English words the online model gives for a question in another language, as the encyclopedia is
  English), and its local model writes its own answer from them, checked as every answer is (rag/answer.py).
- Then each sentence of each answer is checked against the other answer, agreed or disputed, beside what the sources
  say of it.

The page waits for all three and shows the online answer first, the Guardian's own under it and the comparison (the
owner's choices). Each part of the check is read by the newest model the team has for it, which is also the best it
measured (web/engine.py loads them); the models that worked on the answer, with their versions, come with it.
"""

import json
import re
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from truth_guardian.rag import free, selfname
from truth_guardian.rag import memory as memories
from truth_guardian.rag.answer import Answer, answer
from truth_guardian.rag.generators import NotAvailable
from truth_guardian.rag.library import LEARNED, MINE, PROJECT, Hit
from truth_guardian.rag.second import agree
from truth_guardian.rag.words import terms
from truth_guardian.web.engine import _proceed

ENCYCLOPEDIA = "encyclopedia"  # the collection of an encyclopedia passage among the Guardian's sources
ARTICLES = 3  # encyclopedia articles read for each question
ARTICLE_CHARS = 40_000  # of each article read, before the sentences nearest the question or the answer are kept
PASSAGE_CHARS = 1_500  # kept of each article, as the agent's encyclopedia tool gives a passage
DOCUMENT_PASSAGES = 5  # of the person's and the project's documents, beside the online answer's own sources
SHARED_WORDS = 2  # a document's passage shares at least this many words with the online answer to be checked against
ATTACHED_CHARS = 4_000  # of what the files added with the question say, given to the online model
ATTACHED_ROLES = ("transcript", "ocr")  # what a recording says and the words in an image; not an image model's description
QUERY_TIMEOUT = 12
QUERY_SERVICES = 2  # the online models asked in turn for the encyclopedia's articles
QUERY_SYSTEM = (
    "Name the English Wikipedia articles that answer the question, the most useful first: at most three exact article "
    "titles in English, on one line, separated by \" | \" (for example: Eiffel Tower | Gustave Eiffel). Write nothing else."
)
LATIN = re.compile(r"[\x00-\x7fÀ-ɏ–—’]+")  # English titles, "São Paulo" and "Gödel" among them
ANSWERED = ("checked", "healed", "light", "opinion", "unchecked")  # an answer with words to compare

OnEvent = Callable[[dict], None]


class Compared(BaseModel):
    """One sentence of one answer against the other answer."""

    text: str
    status: Literal["agreed", "disputed", "unclear"]
    sources: str | None = Field(default=None, description="What the check against the sources found of this sentence: its claim's status, or close or doubtful under the light check")


class Comparison(BaseModel):
    verdict: Literal["agree", "partly", "disagree", "unclear"]
    online: list[Compared] = Field(default_factory=list, description="Each sentence of the online answer, against the Guardian's own")
    guardian: list[Compared] = Field(default_factory=list, description="Each sentence of the Guardian's own answer, against the online one")


class Used(BaseModel):
    """A model that worked on the answer: its part, and its name and version."""

    part: str
    model: str = ""


class Both(BaseModel):
    question: str
    online: Answer | None = Field(default=None, description="The online model's answer, checked by the Guardian")
    guardian: Answer | None = Field(default=None, description="The Guardian's own answer, from its documents and the offline encyclopedia")
    comparison: Comparison | None = None
    query: str | None = Field(default=None, description="The English words the encyclopedia was searched with")
    articles: list[str] = Field(default_factory=list, description="The encyclopedia's articles read")
    models: list[Used] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    seconds: float = 0.0


def english_query(question: str, history: Sequence[dict], root: Path = free.ROOT, fetch=free._request) -> str | None:
    """What to look up in the English encyclopedia: the titles of the articles that answer the question, named by the
    online model (the owner's choice for a question in another language), "Eiffel Tower | Gustave Eiffel", with the
    latest turns for a follow-up. An English question is asked for too: searched whole, "When was the Eiffel Tower
    completed and how tall is it?" found "Eiffel Tower (Paris, Tennessee)" first on the running app, and a model's key
    words, "Eiffel Tower construction date, Eiffel Tower height meters, ...", found "Statue of Liberty". With no titles
    from a model, an English question is searched as it is, and one in another language not at all (None)."""
    english = question if re.fullmatch(r"[\x00-\x7f]+", question) else None
    said = "\n".join(f"{turn['role']}: {str(turn['content'])[:300]}" for turn in list(history)[-2:])
    asked = f"Conversation so far:\n{said}\n\nQuestion: {question}" if said else question
    for service in free.providers(free.settings(root))[:QUERY_SERVICES]:
        spec = free.PROVIDERS[service.name]
        headers = {"Authorization": f"Bearer {service.key}"} if service.key else {}
        payload = {"model": service.model, "temperature": 0, "messages": [{"role": "system", "content": QUERY_SYSTEM}, {"role": "user", "content": asked}]}
        if service.name == "groq" and "gpt-oss" in service.model:
            payload["reasoning_effort"] = "low"
        try:
            status, text = fetch(spec["url"].format(account=service.account or ""), payload, headers, QUERY_TIMEOUT)
            words = json.loads(text)["choices"][0]["message"]["content"] if status == 200 else ""
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            continue
        words = " ".join(re.sub(r"<think>.*?</think>", "", str(words or ""), flags=re.S).split()).strip(" .\"'|")[:200]
        if words and LATIN.fullmatch(words):
            return words
    return english


def look_up(query: str | None, encyclopedia) -> list:
    """The encyclopedia's articles for the query (rag/encyclopedia.py's pages): each title the online model named opened
    by its title, the first; a title no file has, and an English question searched as it is, searched for; at most
    ARTICLES, each once. None when the encyclopedia is not on this computer."""
    if not query or encyclopedia is None or not encyclopedia.installed():
        return []
    titles = [" ".join(t.split()) for t in query.split("|") if t.strip()][:ARTICLES]
    pages: list = []
    try:
        missing = []
        for title in titles:
            page = encyclopedia.article(title, ARTICLE_CHARS)
            if page:
                pages.append(page)
            else:
                missing.append(title)
        for title in missing:
            pages += encyclopedia.search(title, ARTICLES, ARTICLE_CHARS)
    except (OSError, RuntimeError, ValueError):
        pass  # what was found before kiwix-serve failed
    kept, seen = [], set()
    for page in pages:
        if page.title.casefold() not in seen and len(kept) < ARTICLES:
            seen.add(page.title.casefold())
            kept.append(page)
    return kept


def nearest(text: str, words: set[str]) -> str:
    """The sentences of an article nearest the words, in its order, or its opening when none shares a word."""
    return free.closest(text, words, PASSAGE_CHARS) or text[:PASSAGE_CHARS]


def article_hits(pages: list, words: set[str]) -> list[Hit]:
    """The encyclopedia's articles as passages the local model is given before the documents' own."""
    return [Hit(-n, -n, f"Encyclopedia: {page.title}", ENCYCLOPEDIA, None, nearest(page.text, words), 1.0, 1.0) for n, page in enumerate(pages, 1)]


def document_sources(library, question: str) -> list[dict]:
    """The documents' passages close enough to the question, to check the online answer against too: the person's and
    the project's documents, not what was learned online (an earlier online answer is no source for a new one), and not
    an image model's description of an image (an opinion, D-199)."""
    if library is None:
        return []
    found = library.search(question, (MINE, PROJECT), DOCUMENT_PASSAGES)
    if not found.enough:
        return []
    return [{"title": f"Document: {hit.document}", "text": hit.text} for hit in found.hits if hit.role != "description"]


def attached_of(library, ids: Sequence[int]) -> tuple[bytes | None, str]:
    """The files added with the question: the first image among them, and what they say (a recording's transcript, the
    words read in an image)."""
    if library is None:
        return None, ""
    picture, said = None, []
    for document_id in ids:
        picture = picture or library.picture(document_id)
        said += [p.text for p in library.passages_of(document_id) if p.role in ATTACHED_ROLES]
    return picture, "\n".join(said)[:ATTACHED_CHARS]


def _said(found: Answer | None) -> bool:
    return found is not None and bool(found.text) and found.status in ANSWERED


_MARK = re.compile(r"\s*\[\d{1,2}(?:\s*,\s*\d{1,2})*\]")


def _against_sources(found: Answer, sentence: str) -> str | None:
    """What the check against the sources found of a sentence of the answer: its claim's status, or close or doubtful."""
    plain = lambda text: " ".join(_MARK.sub("", text).split())
    for claim in getattr(found.report, "claims", None) or []:
        if plain(claim.text) == sentence or sentence in plain(claim.text) or plain(claim.text) in sentence:
            return claim.status
    for claim in found.light or []:
        if plain(claim.text) == sentence or sentence in plain(claim.text):
            return claim.status
    return None


def compare(online: Answer | None, guardian: Answer | None, question: str, engine, cancelled: threading.Event | None = None) -> Comparison | None:
    """Each sentence of each answer against the other, by the local engine (rag/second.py's agree): agreed when the other
    supports it, disputed when it contradicts it, unclear otherwise; with what the sources say of it. None when either
    side wrote no answer."""
    if not (_said(online) and _said(guardian)):
        return None
    rows = lambda found, other: [Compared(text=a.text, status=a.status, sources=_against_sources(found, a.text)) for a in agree(found.text, other.text, question, engine, cancelled)]
    there, back = rows(online, guardian), rows(guardian, online)
    statuses = [row.status for row in [*there, *back]]
    agreed, disputed = "agreed" in statuses, "disputed" in statuses
    verdict = "partly" if agreed and disputed else "disagree" if disputed else "agree" if agreed else "unclear"
    return Comparison(verdict=verdict, online=there, guardian=back)


def models_of(engine, online: Answer | None = None, guardian: Answer | None = None, articles: Sequence = (), encyclopedia=None) -> list[Used]:
    """The models that worked on the answer, each with its version: the online model, the local model that wrote the
    Guardian's own, the offline encyclopedia's files, and every model of the Guardian's check, as it loaded them."""
    found = []
    if online is not None and online.generator:
        found.append(Used(part="online model", model=online.generator.split(":", 1)[-1]))
    if guardian is not None and guardian.generator == "local":
        try:
            from truth_guardian.media import vision

            found.append(Used(part="local model, the Guardian's own answer", model=vision.reader_name()))
        except Exception:  # the name is a help; the answer stands without it
            found.append(Used(part="local model, the Guardian's own answer"))
    if articles and encyclopedia is not None:
        found.append(Used(part="offline encyclopedia", model=", ".join(path.name for path in encyclopedia.paths())))
    details = getattr(engine, "details", {}) or {}
    found += [Used(part=name, model=details.get(name, "")) for name in getattr(engine, "loaded", []) or []]
    return found


def ask_both(
    question: str,
    engine,
    library,
    writer,
    memory: memories.Memory | None = None,
    history: Sequence[dict] = (),
    language: str | None = None,
    emit: OnEvent | None = None,
    cancelled: threading.Event | None = None,
    root: Path = free.ROOT,
    attached: Sequence[int] = (),
    encyclopedia=None,
    fetch=free._request,
    sleep=time.sleep,
) -> Both:
    """The online answer and the Guardian's own, written at once, each checked, and compared. Each event says its side
    ("online", "guardian" or "compare"). attached: the library ids of the files added with the question. fetch and sleep
    stand in for the network and the clock in tests."""
    started = time.perf_counter()
    emit = emit or (lambda event: None)
    side = lambda name: (lambda event: emit({**event, "side": name}))
    history = list(history)
    # Asked its name: its own record, at once (rag/selfname.py, D-340); no model is asked, online or here.
    if selfname.asks_name(question):
        guardian = answer(question, library, engine, writer, history=history, language=language, emit=side("guardian"), cancelled=cancelled)
        return Both(question=question, guardian=guardian, models=models_of(engine, guardian=guardian), seconds=round(time.perf_counter() - started, 2))
    picture, words = attached_of(library, attached)
    notes: list[str] = []

    with ThreadPoolExecutor(max_workers=4) as pool:
        query_job = pool.submit(english_query, question, history, root, fetch)

        def evidence():
            query = query_job.result()
            side("guardian")({"type": "stage", "stage": "encyclopedia", "query": query or ""})
            return query, look_up(query, encyclopedia)

        evidence_job = pool.submit(evidence)

        def more(text: str) -> list[dict]:
            query, pages = evidence_job.result()
            near = set(terms(f"{question} {text} {query or ''}"))
            # A passage of the documents sharing fewer than two words with the answer is about something else: on the
            # running app a passage of docs/DECISIONS.md on Wikipedia's limits came for the Eiffel Tower, "unrelated".
            said = set(terms(text))
            documents = [d for d in document_sources(library, question) if len(said & set(terms(d["text"]))) >= SHARED_WORDS]
            return [*documents, *[{"title": f"Encyclopedia: {page.title}", "text": nearest(page.text, near)} for page in pages]]

        def online():
            told = memories.context(memory, question)
            try:
                return free.answer_free(question, engine, side("online"), cancelled, root=root, fetch=fetch, sleep=sleep, history=told.messages,
                                        earlier=told.earlier, told=told.said, more_sources=more, picture=picture, attached=words), None
            except NotAvailable as down:
                return None, f"online: {down}"

        def guardian():
            query, pages = evidence_job.result()
            if library is None or writer is None or not writer.available():
                return None, "guardian: the local model is not on this computer"
            hits = article_hits(pages, set(terms(f"{question} {query or ''}")))
            try:
                return answer(question, library, engine, writer, (MINE, PROJECT, LEARNED), history, language, side("guardian"), cancelled, remembered=hits), None
            except NotAvailable as e:
                return None, f"guardian: {e}"

        online_job, guardian_job = pool.submit(online), pool.submit(guardian)
        theirs, down = online_job.result()
        ours, missing = guardian_job.result()
        query, pages = evidence_job.result()
    notes += [n for n in (down, missing) if n]
    _proceed(cancelled)
    comparison = None
    if _said(theirs) and _said(ours):
        emit({"type": "stage", "stage": "compare", "side": "compare"})
        comparison = compare(theirs, ours, question, engine, cancelled)
    return Both(
        question=question, online=theirs, guardian=ours, comparison=comparison, query=query, articles=[page.title for page in pages],
        models=models_of(engine, theirs, ours, pages, encyclopedia), notes=notes, seconds=round(time.perf_counter() - started, 2),
    )
