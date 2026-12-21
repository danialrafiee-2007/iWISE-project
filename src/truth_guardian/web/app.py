"""HTTP API and static file server for the Truth Guardian web app (FastAPI).

Long checks stream newline-delimited JSON events ({"type": "stage" | "check" | "queued" | "result" |
"error", ...}) so the page shows live progress instead of a blank wait. Every answer goes through the same report
contract as the Python API (report.py). Inputs are capped, nothing is fetched from the internet, no path is taken
from the user, and only localhost host names are accepted (against DNS rebinding). The one exception to staying offline
is the Contact page, whose messages the server sends by SMTP when the owner has set up a mail account (contact.py). For a hosted demo,
TG_ALLOWED_HOSTS adds host names (comma-separated, "*.example.org" style) and TG_ACCESS_CODE asks every visitor for
that code (HTTP basic authentication, any user name).
"""

import asyncio
import base64
import binascii
import functools
import json
import os
import queue
import random
import secrets
import smtplib
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import datetime
from email.message import EmailMessage
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from truth_guardian import liar, models
from truth_guardian.heal import apply as apply_changes
from truth_guardian.media.evidence import evidence
from truth_guardian.pages import marks_of, with_pages, within
from truth_guardian.perturb import KINDS as TRICKS
from truth_guardian.pipeline import NO_WORDS, make_sample
from truth_guardian.report import LeftOut, given_report
from truth_guardian.rag.media import MEDIA_KINDS, Kept, concerns, kind_of, shown
from truth_guardian.schema import Pages, Sample
from truth_guardian.steps import Steps
from truth_guardian.tasks import guess_task
from truth_guardian.text import split_sentences
from truth_guardian.web import activity, contact, groups
from truth_guardian.web.engine import ROOT, Cancelled, Engine, NotChecked
from truth_guardian.web.documents import MAX_BYTES, SUPPORTED, extract, split_at
from truth_guardian.web.examples import Example, ExampleStore, fool_answers
from truth_guardian.web.metrics import model_card



def ui_folder(choice: str | None = None) -> Path:
    """The front end the server shows: the site in plain HTML5, CSS3 and JavaScript (static_html). The first site, in
    React with bought visual layers, was removed for the final project (D-214); TG_UI is no longer needed and is
    ignored, so an old launcher that sets it still opens this site."""
    return Path(__file__).with_name("static_html")


STATIC = ui_folder(os.environ.get("TG_UI"))
MAX_QUESTION, MAX_ANSWER, MAX_SOURCE, MAX_SOURCES = 1_000, 5_000, 20_000, 10
MAX_STEPS, MAX_STEP, MAX_OBSERVATION = 30, 5_000, 10_000  # a tool output may be a short file read whole (D-395)
MAX_GIVEN_TEXT = 5_000  # one passage of evidence given with an answer (D-387)
MAX_MEDIA_BYTES = 25_000_000
MAX_LIES = 64  # the Liar's turns kept until they are checked (C3)
# D-324: the sets of the queue of questions whose grounded answers Fool the Guardian plays with, and the most answers
# one page of the game asks for. Not HaluEval QA (a few words, too short for most tricks) nor HaluEval dialogue (the
# Guardian flags 15 of 20 of its grounded answers before any edit, so a trick caught there says little).
FOOL_SETS = ("ragtruth", "halueval-summary")
FOOL_PAGE = 40
HOSTS =["127.0.0.1", "localhost", "testserver"]
ACCESS_PROMPT = 'Basic realm="Truth Guardian", charset="UTF-8"'
Task = Literal["qa", "summary", "data2text", "other"]


def allowed_hosts() -> list[str]:
    return HOSTS + [h.strip() for h in os.environ.get("TG_ALLOWED_HOSTS", "").split(",") if h.strip()]


def has_access(authorization: str | None, code: str) -> bool:
    if not authorization or not authorization.startswith("Basic "):
        return False
    try:
        password = base64.b64decode(authorization[6:], validate=True).decode().partition(":")[2]
    except (binascii.Error, UnicodeDecodeError):
        return False
    return secrets.compare_digest(password.encode(), code.encode())


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CheckIn(_Strict):
    example_id: str | None = None
    question: str | None = Field(default=None, max_length=groups.MAX_QUESTION)  # what a group checked can be healed as well (D-400)
    sources: Annotated[list[Annotated[str, Field(max_length=MAX_SOURCE)]], Field(max_length=MAX_SOURCES)] = []
    source_names: Annotated[list[Annotated[str, Field(max_length=255)] | None], Field(max_length=MAX_SOURCES)] = []
    source_pages: Annotated[list[Pages | None], Field(max_length=MAX_SOURCES)] = []
    answer: str | None = Field(default=None, max_length=MAX_ANSWER)
    # D-387: the passages the answer is said to rest on; checked against the sources, never counted as one beside them.
    evidence: Annotated[list[Annotated[str, Field(max_length=MAX_GIVEN_TEXT)]], Field(max_length=MAX_SOURCES)] = []
    # D-339: told from the texts when not given (tasks.py): a question means question answering, data in a source data
    # to text, otherwise a summary. The Check page no longer asks.
    task: Task | None = None
    # D-339: an example's own profile when not given (the profiles it was measured with); none for one's own texts.
    profile: str | None = None
    language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}([_-][A-Za-z]{2,8})?$", description="the language a media reader found in the sources, used when the texts are too short to tell")


class StepIn(_Strict):
    step: int = Field(ge=0, le=1_000)
    kind: Literal["thought", "action", "observation", "answer"]
    content: str = Field(max_length=MAX_STEP)
    observation: str | None = Field(default=None, max_length=MAX_OBSERVATION)


class AgentIn(_Strict):
    example_id: str | None = None
    question: str | None = Field(default=None, max_length=MAX_QUESTION)
    steps: Annotated[list[StepIn], Field(max_length=MAX_STEPS)] = []
    answer: str | None = Field(default=None, max_length=MAX_ANSWER)
    policy: Literal["strict", "lenient"] = "strict"
    # D-386: the documents the agent retrieved or had before its first step, as the Check page takes its sources.
    sources: Annotated[list[Annotated[str, Field(max_length=MAX_SOURCE)]], Field(max_length=MAX_SOURCES)] = []
    source_names: Annotated[list[Annotated[str, Field(max_length=255)] | None], Field(max_length=MAX_SOURCES)] = []
    source_pages: Annotated[list[Pages | None], Field(max_length=MAX_SOURCES)] = []
    evidence: Annotated[list[Annotated[str, Field(max_length=MAX_GIVEN_TEXT)]], Field(max_length=MAX_SOURCES)] = []  # as CheckIn's (D-387)


class EditIn(_Strict):
    answer_id: str
    kind: str
    seed: int = Field(default=0, ge=0, le=1_000_000)


class FoolIn(_Strict):
    answer_id: str
    answer: str = Field(min_length=1, max_length=MAX_ANSWER)
    lie_id: str | None = Field(default=None, max_length=64, description="the Liar's turn this answer comes from (/api/liar/lie)")


class LieIn(_Strict):
    answer_id: str
    seed: int = Field(default=0, ge=0, le=1_000_000)
    kind: str | None = Field(default=None, description="one of liar.KINDS; by default the seed chooses")


class FileIn(_Strict):
    name: str = Field(min_length=1, max_length=255)
    data: str = Field(max_length=(MAX_BYTES // 3 + 1) * 4, description="the file's bytes, base64")


class MediaIn(_Strict):
    name: str = Field(min_length=1, max_length=255)
    data: str = Field(max_length=(MAX_MEDIA_BYTES // 3 + 1) * 4, description="the file's bytes, base64")
    languages: Annotated[list[Annotated[str, Field(pattern=r"^[A-Za-z]{2,3}([_-][A-Za-z]{2,8})?$")]], Field(max_length=3)] = []
    describe: bool = Field(default=False, description="also ask the image model what the image shows")
    question: str | None = Field(default=None, max_length=500, description="what the person asks about the image; implies describe")
    kind: Literal["image", "audio"] | None = Field(default=None, description="overrides the type the file name suggests")


class ContactIn(_Strict):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")
    subject: str = Field(min_length=1, max_length=150)
    message: str = Field(min_length=1, max_length=5_000)
    lang: str = Field(default="en", max_length=10)

    @field_validator("email")
    @classmethod
    def _ascii_address(cls, value: str) -> str:
        """A Reply-To header cannot carry a non-ASCII address without SMTPUTF8, which not every mail server takes."""
        if not value.isascii():
            raise ValueError("the email address can only use Latin letters, digits and punctuation")
        return value


class SearchIn(_Strict):
    query: str = Field(min_length=1, max_length=MAX_QUESTION)
    collections: Annotated[list[Literal["mine", "project", "learned"]], Field(min_length=1, max_length=3)] = ["mine", "project", "learned"]
    k: int = Field(default=5, ge=1, le=20)


class ShelfFileIn(_Strict):
    name: str = Field(min_length=1, max_length=255)
    data: str = Field(max_length=(MAX_MEDIA_BYTES // 3 + 1) * 4, description="the file's bytes, base64")
    languages: Annotated[list[Annotated[str, Field(pattern=r"^[A-Za-z]{2,3}([_-][A-Za-z]{2,8})?$")]], Field(max_length=3)] = []
    describe: bool = Field(default=True, description="also ask the image model what an image shows, so a picture without words can be found")


class KeptIn(_Strict):
    index: int = Field(ge=0)
    text: str = Field(max_length=MAX_SOURCE)
    confirmed: bool = Field(default=False, description="the person says this description of the image is right")


class ReviewIn(_Strict):
    draft: str = Field(min_length=1, max_length=64)
    parts: Annotated[list[KeptIn], Field(max_length=5_000)] = Field(description="what stays, as the person left it; a part left out is removed")


class TurnIn(_Strict):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=MAX_ANSWER)


class AskIn(_Strict):
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    history: Annotated[list[TurnIn], Field(max_length=20)] = []
    collections: Annotated[list[Literal["mine", "project", "learned"]], Field(min_length=1, max_length=3)] = ["mine", "project", "learned"]
    generator: Literal["local"] = "local"
    language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}([_-][A-Za-z]{2,8})?$", description="the interface's language, for a question too short to tell its own")


class AskFreeIn(_Strict):
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}([_-][A-Za-z]{2,8})?$", description="the interface's language, for the sentence that no answer was found when the question is too short to tell its own")
    local: Literal["not_in_documents", "untrusted"] | None = Field(default=None, description="why the question came online: the documents held no answer, or theirs did not pass the check (D-252)")


class AskBothIn(_Strict):
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    history: Annotated[list[TurnIn], Field(max_length=20)] = []
    language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}([_-][A-Za-z]{2,8})?$", description="the interface's language, for a question too short to tell its own")
    attached: Annotated[list[int], Field(max_length=10)] = Field(default=[], description="the library ids of the files added with the question, sent to the online model too (D-341)")


class LearnedIn(_Strict):
    on: bool = Field(description="keep the online answers the Guardian finds grounded, to answer them offline next time (D-222)")


class AgentRunIn(_Strict):
    task: str = Field(default="", max_length=MAX_QUESTION, description="empty when documents are given: the agent then says what they say (D-344)")
    documents: list[int] = Field(default_factory=list, max_length=200, description="the person's documents added from the page (at most as many as the library holds), read before the agent's first turn")
    collections: Annotated[list[Literal["mine", "project", "learned"]], Field(min_length=1, max_length=3)] = ["mine", "project", "learned"]
    generator: Literal["local"] = "local"
    policy: Literal["strict", "lenient"] = "strict"
    language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}([_-][A-Za-z]{2,8})?$", description="the interface's language, for a task too short to tell its own")
    encyclopedia: bool = Field(default=False, description="also the offline encyclopedia, when setup has put it on this computer (rag/encyclopedia.py)")

    @model_validator(mode="after")
    def _something_to_do(self) -> "AgentRunIn":
        if not self.task.strip() and not self.documents:
            raise ValueError("write a task, or add a document for the agent to read")
        return self


def _stream(work: Callable[[Callable[[dict], None], threading.Event], dict], log: activity.ActivityLog | None = None, kind: str = "", head: str = "") -> StreamingResponse:
    """Run work in a thread; it reports events through its first argument and returns the final result. The second
    argument is set when the client disconnects, so the checks it queued are dropped. With a log, its start, each stage,
    its result and any error become rows of the activity log (D-210)."""
    events: queue.Queue = queue.Queue()
    cancelled = threading.Event()
    started = activity.timer()
    since = lambda: (activity.timer() - started) * 1000

    def emit(event: dict) -> None:
        events.put(event)
        if log is not None and (line := activity.stage_line(event)):
            log.record(kind, "stage", line, ms=since())

    def run() -> None:
        if log is not None:
            log.record(kind, "start", head)
        try:
            result = work(emit, cancelled)
            events.put({"type": "result", **result})
            if log is not None:
                log.record(kind, "result", activity.summary(result), ms=since())
        except Cancelled:
            if log is not None:
                log.record(kind, "cancelled", "the page went away before it ran", "error", since())
        except (KeyError, ValueError) as e:
            events.put({"type": "error", "message": str(e).strip("'\"")})
            if log is not None:
                log.record(kind, "error", str(e).strip("'\""), "error", since())
        except Exception as e:
            events.put({"type": "error", "message": f"the check failed: {type(e).__name__}"})
            if log is not None:
                log.record(kind, "error", f"{type(e).__name__}: {e}", "error", since())
        finally:
            events.put(None)

    threading.Thread(target=run, daemon=True).start()

    async def body():
        try:
            while (event := await asyncio.to_thread(events.get)) is not None:
                yield json.dumps(event) + "\n"
        finally:
            cancelled.set()

    return StreamingResponse(body(), media_type="application/x-ndjson")


def _changed_range(before: str, after: str) -> tuple[int, int] | None:
    """The span of `after` that differs from `before` (common prefix and suffix removed)."""
    if before == after:
        return None
    start = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b), min(len(before), len(after)))
    end_before, end_after = len(before), len(after)
    while end_before > start and end_after > start and before[end_before - 1] == after[end_after - 1]:
        end_before, end_after = end_before - 1, end_after - 1
    return start, max(end_after, start + 1)


def _absent_reader(kind: str, describe: bool) -> str | None:
    """The reader whose model files are not on this computer, so a failed reading is not blamed on the person's file."""
    from truth_guardian.media import ocr, speech, vision

    if kind == "audio":
        return None if speech.files_present() else "the speech model"
    if not ocr.files_present():
        return "the text reader's models"
    return "the image model" if describe and not vision.files_present() else None


def prepare(engine, store: ExampleStore, every_model: bool = False) -> None:
    """Load and warm up the models, then check every ready-made example once and keep its report on disk, so a later
    start skips them; the page never shows a kept report in place of a check (D-351).

    every_model (the setup step) also runs the NLI model once: only rule-proposed sentence pairs reach it, so the
    warm-up never calls it and, with every example report already cached, setup would not download it.
    """
    engine.load()
    if every_model:
        models.nli_probabilities([("The sky is blue.", "The sky is not blue.")])
    for example in [*store.examples.values(), *store.agents.values()]:
        if store.cached(example.id, engine.version) is None:
            profile = example.profile if example.profile in getattr(engine, "profiles", {}) else None
            store.store(example.id, engine.version, engine.analyze(example.sample(), profile))


def create_app(
    engine=None, store: ExampleStore | None = None, root: Path = ROOT, load: bool = True, mailer: Callable[[contact.Settings, EmailMessage], None] = contact.send, library=None,
    generators: dict | None = None,
) -> FastAPI:
    engine = engine or Engine(root)
    limit = contact.RateLimit()
    media_lock = threading.Lock()
    store = store or ExampleStore(root)
    # The suite's 60 grounded answers (data/processed/perturb_dev.jsonl): the game's answers where the queue of questions
    # is not on this computer.
    fool = {s.id: s for s in fool_answers(root)}

    # D-324: the game's answers are the grounded answers of Check an answer's queue of questions (RAGTruth dev and HaluEval
    # summary dev, FOOL_SETS), in the queue's fixed order, twenty at a time. Every answer is checked without a domain
    # profile, as the suite measured the tricks: the HaluEval summary profile read an obvious changed number as grounded
    # (risk 0.89 made 0.26), so the game said "caught" beside a report that said "grounded".
    def fool_pool() -> list[Example]:
        return [e for e in store.queue() if e.gold == "grounded" and e.queue in FOOL_SETS]

    def fool_answer(answer_id: str) -> Sample:
        """The answer; 404 for an answer that is not the game's."""
        if answer_id in fool:
            return fool[answer_id]
        found = store.find(answer_id)
        if found is None or found.gold != "grounded" or found.queue not in FOOL_SETS:
            raise HTTPException(404, f"no answer {answer_id!r}")
        return found.sample()
    # The Liar's turns not yet checked (the latest MAX_LIES), and the rounds played on this computer (C3, D-227).
    lies: dict[str, tuple[str, liar.Lie]] = {}
    rounds = liar.Rounds(root / "data" / "web" / "liar" / "rounds.jsonl")
    # The duel's board counts from this start (D-338): it is shown live to the judges, so each start of the app opens it
    # at 0 for 0; the rounds played before stay in the file.
    board_from = liar.now()
    # The question queue's bot (rag/requery.py, D-361): it asks again online the questions the conversation got no answer
    # for or a flagged one, at once and whoever is using the site (D-449). TG_REQUERY=0 keeps it off.
    bot = None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if load and engine.state != "ready":
            threading.Thread(target=prepare, args=(engine, store), daemon=True).start()
        if load and os.environ.get("TG_REQUERY", "1").strip() != "0":
            requery_bot().start()
        yield
        if bot is not None:
            bot.stop()
        if "truth_guardian.media.vision" in sys.modules:
            sys.modules["truth_guardian.media.vision"].stop()
        if "truth_guardian.rag.agentjudge" in sys.modules:
            sys.modules["truth_guardian.rag.agentjudge"].stop()

    app = FastAPI(title="Truth Guardian", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    log = activity.ActivityLog(activity.folder(root))
    log.record("system", "server started", f"engine {engine.state}")
    # Polled by the page every few seconds; their changes are logged as states (below), not as requests.
    QUIET = ("/api/health", "/api/online/status", "/api/activity", "/api/ask/generators", "/api/media/status")

    @app.middleware("http")
    async def every_request(request: Request, call_next):
        """Each request to the API, with its answer's status and time (D-210); the page's polling is left out."""
        path = request.url.path
        if not path.startswith("/api/") or path.startswith(QUIET):
            return await call_next(request)
        started = activity.timer()
        try:
            response = await call_next(request)
        except Exception as e:
            log.record("request", f"{request.method} {path}", type(e).__name__, "error", (activity.timer() - started) * 1000)
            raise
        log.record("request", f"{request.method} {path}", f"HTTP {response.status_code}", "error" if response.status_code >= 400 else "ok",
                   (activity.timer() - started) * 1000)
        return response
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts())
    if code := os.environ.get("TG_ACCESS_CODE"):

        @app.middleware("http")
        async def access(request: Request, call_next):
            if request.url.path == "/api/health" or has_access(request.headers.get("authorization"), code):
                return await call_next(request)
            return Response("Truth Guardian needs the access code you were given.", status_code=401, headers={"WWW-Authenticate": ACCESS_PROMPT})

    def ready() -> None:
        if engine.state != "ready":
            raise HTTPException(503, "the models are still loading" if engine.state != "failed" else f"the models failed to load: {engine.error}")

    def example(example_id: str) -> Example:
        found = store.find(example_id)
        if found is None:
            raise HTTPException(404, f"no example {example_id!r}")
        return found

    def refused(e: NotChecked) -> HTTPException:
        return HTTPException(422, {"code": e.reason, "language": e.route.answer, "sources": e.route.sources})

    def light(sample: Sample, route) -> dict:
        """For an answer no check reads beside its sources: the chat's light check, sentence by sentence, with no verdict,
        so that a check always ends in a report (D-388, the owner's rule) and never in an error."""
        from truth_guardian.rag.answer import light_check

        started = time.perf_counter()
        sources = [d for d in sample.documents if d.source != "question"]
        given = given_report(sample, lambda s: None)
        left = [LeftOut(document_id=d.id, origin=d.origin, language=code) for d, code in zip(sources, route.sources)]
        found = {
            "claims": [c.model_dump(mode="json") for c in light_check(sample.answer, sources)], "language": route.answer,
            "left_out": [d.model_dump(mode="json") for d in left], "given": with_pages(given, sample).model_dump(mode="json") if given else None,
        }
        return {"report": None, "light": found, "seconds": round(time.perf_counter() - started, 2), "task": sample.meta.task}

    def telling(emit, started: float) -> Steps:
        """Each step as it starts, the steps to come and what each one gave, for the page's diagram (steps.py, D-434)."""
        return Steps(
            lambda name: emit({"type": "stage", "stage": name, "t": round(time.perf_counter() - started, 2)}),
            lambda name, out, took: emit({"type": "output", "stage": name, "out": out, "took": None if took is None else round(took, 3)}),
            lambda names: emit({"type": "plan", "steps": names}),
        )

    def full(sample: Sample, left: list[LeftOut], profile: str | None, policy: str, hint: str | None, emit, cancelled) -> dict:
        """The Guardian's whole check of one sample, its stages told as they pass."""
        started = time.perf_counter()
        how = {"task": sample.meta.task, "profile": profile}  # what the check was told or found (D-339)
        if engine.busy():
            emit({"type": "queued"})
        report = engine.analyze(sample, profile, policy, telling(emit, started), cancelled, hint).model_copy(update={"left_out": left})
        return {"report": report.model_dump(mode="json"), "seconds": round(time.perf_counter() - started, 2), **how}

    def look(sample: Sample, profile: str | None, emit, cancelled) -> dict:
        """One sample of a group (web/groups.py, D-400), checked as check() checks one answer."""
        try:
            sample, left = engine.readable(sample, None)
        except NotChecked as e:
            if e.reason == "not_installed":
                raise ValueError("the check of this language is not installed") from None
            return light(sample, e.route)
        told = lambda event: None if event["type"] in ("plan", "output") else emit(event)  # a group's table has no diagram
        return full(sample, left, profile if profile in getattr(engine, "profiles", {}) else None, "strict", None, told, cancelled)

    def check(sample: Sample, profile: str | None = None, policy: str = "strict", hint: str | None = None) -> StreamingResponse:
        """Every check runs the models, a ready-made example's or a queue card's too (D-351): a report kept from an
        earlier check is never shown in its place, so the time and the steps the page shows are this check's own."""
        ready()
        try:
            sample, left = engine.readable(sample, hint)
        except NotChecked as e:
            if e.reason == "not_installed":
                raise refused(e) from None
            route = e.route
            return _stream(lambda emit, cancelled: light(sample, route), log, "check", "light check")
        return _stream(lambda emit, cancelled: full(sample, left, profile, policy, hint, emit, cancelled), log, "check")

    def given_with(body: CheckIn | AgentIn) -> list[str]:
        return [t for t in body.evidence if t.strip()]

    def sample_from(body: CheckIn) -> Sample:
        given = given_with(body)
        if body.example_id:
            return example(body.example_id).sample().model_copy(update={"evidence": given or None})
        if not body.answer or not split_sentences(body.answer):
            raise HTTPException(422, NO_WORDS)
        if not any(s.strip() for s in body.sources) and not given and not (body.question or "").strip():
            raise HTTPException(422, "give at least one source (or a question) to check the answer against")
        sample = make_sample(body.answer, body.sources, body.question or None, origins=body.source_names, evidence=given, pages=body.source_pages)
        task = body.task or guess_task(body.question, body.sources)
        return sample.model_copy(update={"meta": sample.meta.model_copy(update={"task": task})})

    def profile_of(body: CheckIn) -> str | None:
        """The profile asked for, or an example's own when none is (D-339): a card of the HaluEval queue is checked with
        the profile it was measured with."""
        if body.profile or not body.example_id:
            return body.profile
        found = store.find(body.example_id)
        return found.profile if found and found.profile in getattr(engine, "profiles", {}) else None

    @app.get("/api/health")
    def health() -> dict:
        info = engine.info()
        log.changed("guardian", info["state"], info.get("model_version") or info.get("error") or "")
        return {**info, "examples": len(store.examples), "agent_examples": len(store.agents), "fool_answers": len(fool)}

    @app.get("/api/examples")
    def examples() -> dict:
        brief = lambda e: {k: getattr(e, k) for k in ("id", "title", "about", "origin", "task", "question")}  # its question on its card (D-318)
        return {"answers": [brief(e) for e in store.examples.values()], "agents": [brief(e) for e in store.agents.values()]}

    @app.get("/api/examples/queue")
    def example_queue(start: int = 0, count: int = 20) -> dict:
        """Check an answer's queue of questions (D-318): count of them from start, round to its beginning at its end.
        A card's answer, sources and the annotators' label come with /api/examples/{id}, as a ready-made one's; its report
        comes only from checking it (D-351)."""
        items = store.queue()
        if not items:
            return {"total": 0, "start": 0, "items": []}
        start %= len(items)
        chosen = [items[(start + k) % len(items)] for k in range(min(max(1, min(count, 40)), len(items)))]
        brief = lambda e: {k: getattr(e, k) for k in ("id", "title", "about", "origin", "task", "queue", "profile")}
        return {"total": len(items), "start": start, "items": [brief(e) for e in chosen]}

    @app.get("/api/examples/agents")
    def agent_samples(start: int = -1, count: int = 4) -> dict:
        """Check a ready run's samples (D-386): count of TG-Agent dev's runs from start, round to the beginning at the end;
        a start below zero is a random place. A sample's steps and its label come with /api/examples/{id}."""
        items = store.pool()
        if not items:
            return {"total": 0, "start": 0, "items": []}
        start = random.randrange(len(items)) if start < 0 else start % len(items)
        chosen = [items[(start + k) % len(items)] for k in range(min(max(1, min(count, 12)), len(items)))]
        return {"total": len(items), "start": start, "items": [{"id": e.id, "title": e.title} for e in chosen]}

    @app.get("/api/examples/{example_id}")
    def get_example(example_id: str) -> dict:
        """An example's input and its annotators' label, with no report: the page checks it (D-351)."""
        return {"example": example(example_id).model_dump()}

    @app.post("/api/analyze")
    def analyze(body: CheckIn) -> StreamingResponse:
        return check(sample_from(body), profile_of(body), hint=body.language)

    @app.post("/api/heal")
    def heal(body: CheckIn) -> StreamingResponse:
        sample = sample_from(body)
        ready()
        try:
            sample, left = engine.readable(sample, body.language)
        except NotChecked as e:
            raise refused(e) from None

        def work(emit, cancelled) -> dict:
            started = time.perf_counter()
            if engine.busy():
                emit({"type": "queued"})
            healing = engine.heal(sample, profile_of(body), lambda i: emit({"type": "check", "round": i, "t": round(time.perf_counter() - started, 2)}), cancelled, body.language)
            answers = [sample.answer]
            for changes in healing.changes:
                answers.append(apply_changes(answers[-1], changes))
            rounds = [
                {"answer": answer, "changes": [c._asdict() for c in changes], "put_in": put_in, "report": report.model_copy(update={"left_out": left}).model_dump(mode="json")}
                for answer, changes, put_in, report in zip(answers, [[], *healing.changes], healing.put_in(), healing.reports)
            ]
            return {"original": sample.answer, "answer": healing.answer, "rounds": rounds, "seconds": round(time.perf_counter() - started, 2)}

        return _stream(work, log, "heal")

    def agent_sample(body: AgentIn) -> Sample:
        given = given_with(body)
        if body.example_id:
            return example(body.example_id).sample().model_copy(update={"evidence": given or None})
        if not body.steps:
            raise HTTPException(422, "the trajectory has no steps")
        answer = body.answer or next((s.content for s in reversed(body.steps) if s.kind == "answer"), "")
        if not split_sentences(answer):
            raise HTTPException(422, "the trajectory has no final answer")
        steps = [s.model_dump(exclude_none=True) for s in body.steps]
        # The documents given with the run are checked beside the tools' outputs, and the tracer knows them from the
        # first step (tracer.given_to, D-386); empty boxes are left out.
        nones = [None] * len(body.sources)
        kept = [source for source in zip(body.sources, [*body.source_names, *nones], [*body.source_pages, *nones]) if source[0].strip()]
        if not kept and not given and not (body.question or "").strip() and not any((s.observation or "").strip() for s in body.steps):
            raise HTTPException(422, "give a document, a question or a tool's output to check the answer against")
        texts, names, pages = zip(*kept) if kept else ((), (), ())
        return make_sample(answer, list(texts), body.question or None, steps, sample_id="agent-input", origins=list(names), evidence=given, pages=list(pages))

    @app.post("/api/agent")
    def agent(body: AgentIn) -> StreamingResponse:
        return check(agent_sample(body), policy=body.policy)

    @app.post("/api/agent/judge")
    def agent_judge(body: AgentIn) -> dict:
        """P5's detection (rag/agentjudge.py, D-273): the whole run read by a large open model on this computer, which
        says how likely it went wrong. Needs its 13 GB model in models/p5-agent-judge; without it, it says why and the
        tracer stands."""
        from truth_guardian.rag import agentjudge

        sample = agent_sample(body)
        started = activity.timer()
        found = agentjudge.judge(sample, root)
        detail = f"{found.model}: {found.probability:.0%} went wrong" if found.state == "answered" else f"{found.state}: {found.detail}"
        log.record("agent", "TG5 reader", detail, "error" if found.state == "failed" else "ok", (activity.timer() - started) * 1000)
        return found.model_dump()

    @app.get("/api/fool/answers")
    def fool_list(start: int = 0, count: int = 20) -> dict:
        """Answers start..start+count of the game's queue (wrapping round its end), in its fixed order: the same twenty
        first on every start, the next twenty for "New answers"."""
        count = max(1, min(count, FOOL_PAGE))
        pool = fool_pool()
        if pool:
            start %= len(pool)
            items = [(e.sample(), e) for e in (pool[(start + i) % len(pool)] for i in range(min(count, len(pool))))]
        else:
            answers = list(fool.values())
            start = start % len(answers) if answers else 0
            items = [(answers[(start + i) % len(answers)], None) for i in range(min(count, len(answers)))]
        return {
            "total": len(pool) or len(fool), "start": start,
            "items": [{
                "id": s.id, "question": s.question, "answer": s.answer, "sources": [d.text for d in s.documents],
                "task": s.meta.task, "origin": e.origin if e else "Fool-the-Guardian suite (dev)",
                "queue": e.queue if e else None,
            } for s, e in items],
        }

    @app.post("/api/fool/edit")
    def fool_edit(body: EditIn) -> dict:
        ready()
        sample = fool_answer(body.answer_id)
        try:
            edited = engine.edit(sample, body.kind, body.seed)
        except KeyError as e:
            raise HTTPException(422, str(e).strip("'\"")) from None
        if edited is None:
            raise HTTPException(422, "this trick does not apply to this answer; pick another trick or another answer")
        span = edited.labels.spans[0]
        return {"answer": edited.answer, "edit": {"start": span.start, "end": span.end, "new": span.text, "original": (span.note or "").removeprefix("Original: ")}}

    # Which tricks can change an answer at all (dropping a hedge needs a "may" or "reportedly" in it, changing a
    # quantifier a "some" or "most"): the edit tried once with seed 0, which fits exactly when any seed does (the seed
    # only picks where), kept once worked out. The page marks the other tricks so none ends in "does not apply".
    fits: dict[str, list[str]] = {}

    def fitting(sample: Sample, kind: str) -> bool:
        try:
            return engine.edit(sample, kind, 0) is not None
        except KeyError:
            return False

    @app.get("/api/fool/tricks/{answer_id}")
    def fool_tricks(answer_id: str) -> dict:
        ready()
        sample = fool_answer(answer_id)
        if answer_id not in fits:
            fits[answer_id] = [kind for kind in TRICKS if fitting(sample, kind)]
        return {"answer_id": answer_id, "kinds": fits[answer_id]}

    archived = threading.Event()

    def duel_score() -> dict:
        """The duel against today's Guardian only (D-321); before its models are loaded it has no version yet, so no
        round counts. Once they are, the rounds played against an earlier Guardian are moved once to
        rounds-archive.jsonl beside them (D-325), so the duel shows today's alone; of those, only the rounds played since
        the app started (D-338)."""
        if engine.state != "ready":
            return rounds.score("")
        if not archived.is_set():
            rounds.archive(engine.version)
            archived.set()
        return rounds.score(engine.version, since=board_from)

    def was_flagged(original: Sample, cancelled) -> bool:
        """D-328: whether the game answer, unedited, is already flagged, asked only when an edit of it is flagged: a catch
        on an answer flagged before any edit says nothing of the edit unless the Guardian marked the changed words.
        Checked anew each time, never taken from an earlier round (D-353)."""
        return engine.analyze(original, cancelled=cancelled).verdict != "grounded"

    @app.post("/api/fool/check")
    def fool_check(body: FoolIn) -> StreamingResponse:
        ready()
        original = fool_answer(body.answer_id)
        if not split_sentences(body.answer):
            raise HTTPException(422, NO_WORDS)
        edited = original.model_copy(update={"id": "fool-input", "answer": body.answer, "labels": None})
        changed = _changed_range(original.answer, body.answer)
        # The Liar's round: only the answer exactly as it wrote it, for the answer it was written in, counted once.
        told = lies.get(body.lie_id) if body.lie_id else None
        told = told[1] if told and told[0] == body.answer_id and told[1].answer == body.answer else None

        def work(emit, cancelled) -> dict:
            started = time.perf_counter()
            if engine.busy():
                emit({"type": "queued"})
            report = engine.analyze(edited, progress=telling(emit, started), cancelled=cancelled)
            hit = lambda c: changed is not None and c.start < changed[1] and changed[0] < c.end
            # A claim's sentence range is deliberately broad. The Fool result says that the exact place was found
            # only when the edit intersects the report's exact marked words; using the whole sentence here made an
            # unrelated edit in a flagged sentence look like a located lie.
            marked_hit = lambda c: changed is not None and any(
                a < changed[1] and changed[0] < b for a, b in c.spans
            )
            # D-328: the game's word follows the report's verdict, so the two never disagree: caught when it says
            # hallucinated, unsure when it says uncertain (the risk at the line, or only weak evidence flagged).
            caught = report.verdict == "hallucinated"
            unsure = report.verdict == "uncertain"
            located = any(marked_hit(c) and c.status != "supported" for c in report.claims)
            cautioned = any(hit(c) and c.cautions for c in report.claims)
            before = was_flagged(original, cancelled) if changed is not None and (caught or unsure) and not located else None
            result = {
                "report": report.model_dump(mode="json"), "edit": changed, "caught": caught, "unsure": unsure,
                "located": located, "cautioned": cautioned, "flagged_before": before,
                "seconds": round(time.perf_counter() - started, 2),
            }
            if told is not None and lies.pop(body.lie_id, None) is not None:
                rounds.add({
                    "answer_id": body.answer_id, "split": "dev", "kind": told.kind, "original": told.original, "new": told.new,
                    "note": told.note, "liar_model": told.model, "model_version": engine.version,
                    "outcome": liar.outcome(caught, located, cautioned, unsure), "caught": caught, "located": located,
                    "cautioned": cautioned, "unsure": unsure,
                    "risk": round(report.risk, 4), "threshold": round(report.response_threshold, 4),
                })
                result["duel"] = duel_score()
            return result

        return _stream(work, log, "fool")

    @app.post("/api/liar/lie")
    def liar_lie(body: LieIn) -> StreamingResponse:
        """The Liar's turn (C3, liar.py): the local model tells one subtle lie in a Fool-the-Guardian answer, each try
        streamed as it starts. The page checks the lie through /api/fool/check with the lie_id it gets, which keeps the
        round. The answers are the dev suite's: these rounds measure, they are never trained on."""
        ready()
        sample = fool_answer(body.answer_id)
        if body.kind is not None and body.kind not in liar.KINDS:
            raise HTTPException(422, f"unknown lie kind {body.kind!r}")
        writer = writers()["local"]
        if not writer.available():
            raise HTTPException(503, "the Liar is the local model, which is not on this computer yet; TruthGuardian.bat setup fetches it")

        def work(emit, cancelled) -> dict:
            started = time.perf_counter()
            on_try = lambda kind, i: emit({"type": "try", "kind": kind, "sentence": i, "t": round(time.perf_counter() - started, 2)})
            told = liar.lie(sample.answer, [d.text for d in sample.documents], writer, body.seed, body.kind, sample.question, on_try)
            lie_id = secrets.token_hex(8)
            lies[lie_id] = (body.answer_id, told)
            while len(lies) > MAX_LIES:
                lies.pop(next(iter(lies)))
            return {"lie_id": lie_id, "lie": told.to_dict(), "seconds": round(time.perf_counter() - started, 2)}

        return _stream(work, log, "liar", body.answer_id)

    @app.get("/api/liar/score")
    def liar_score() -> dict:
        """The duel's score: the Liar's rounds played on this computer against today's Guardian (its model version, D-321),
        by outcome and by kind of lie, with how many earlier rounds are left out."""
        return duel_score()

    @app.get("/api/documents")
    def document_types() -> dict:
        return {"types": SUPPORTED, "max_bytes": MAX_BYTES, "max_source_chars": MAX_SOURCE, "max_sources": MAX_SOURCES}

    def scan_reader(tell: Callable[[int, int], None] | None = None, cancelled: threading.Event | None = None):
        """Reads the pages of a PDF that are pictures (media/scans.py, D-391), as one media job: tell hears (pages read,
        pages), and a page that went away stops it."""
        def progress(done: int, total: int) -> None:
            if cancelled is not None and cancelled.is_set():
                raise Cancelled
            if tell:
                tell(done, total)

        def read(data: bytes, pages: list[int]) -> dict:
            from truth_guardian.media import scans

            with media_job("image", False):
                return scans.read(data, pages, progress)

        return read

    def document_parts(name: str, raw: bytes, read_scans) -> dict:
        found = extract(name, raw, read_scans)
        marks, parts = marks_of(found.by_page or []), split_at(found.text, MAX_SOURCE)
        return {"name": name, "kind": found.kind, "pages": found.pages, "chars": len(found.text), "parts": [part for _, part in parts],
                "starts": [within(marks, at, part) if marks else None for at, part in parts], "scans": found.scans._asdict() if found.scans else None}

    def file_bytes(data: str) -> bytes:
        try:
            return base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "the file could not be read") from None

    @app.post("/api/documents")
    def read_document(body: FileIn) -> dict:
        """Text of an uploaded document, split into parts that each fit one source."""
        raw = file_bytes(body.data)
        try:
            return document_parts(body.name, raw, scan_reader())
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.post("/api/documents/read")
    def read_document_stream(body: FileIn) -> StreamingResponse:
        """/api/documents as the check pages ask it: the pages of a scan take about a second or two each, so each is told."""
        raw = file_bytes(body.data)

        def work(emit, cancelled) -> dict:
            return document_parts(body.name, raw, scan_reader(lambda done, total: emit({"type": "stage", "stage": "scan", "done": done, "total": total}), cancelled))

        return _stream(work, log, "documents")

    @app.get("/api/model-card")
    def card() -> dict:
        return {**model_card(root), "engine": engine.info()}

    @app.get("/api/progress")
    def model_progress() -> dict:
        """The models' measured progress over time (D-247), read from the project's files at every request."""
        from truth_guardian.web.progress import progress

        return progress(root)

    @app.get("/api/credits")
    def about_credits() -> dict:
        """The About page's sources and licences (D-276): docs/CREDITS.md's tables and LICENSE, read at every request."""
        from truth_guardian.web.credits import credits

        return credits(root)

    @app.get("/api/about/models")
    def about_models() -> dict:
        """The About page's models (D-276): what web/lineup.py runs here, with NOTICE's words for the team's own."""
        from truth_guardian.web.credits import about_models as rows

        return rows(root)

    @app.get("/api/media/status")
    def media_status() -> dict:
        """What each media reader can do here: files present, runtime installed, run on known samples, quality evaluated."""
        from truth_guardian.media import status

        return {"components": status.status()}

    @app.post("/api/media/read")
    def media_read(body: MediaIn) -> dict:
        """The text in an image or a recording, with where each piece came from (truth_guardian.media). One media job
        runs at a time: the readers are large and the image model alone takes about 2 GB."""
        suffix = Path(body.name).suffix.lower()
        known = suffix in set().union(*MEDIA_KINDS.values())
        kind = body.kind if body.kind and known else next((k for k, suffixes in MEDIA_KINDS.items() if suffix in suffixes), None)
        if kind is None:
            raise HTTPException(422, f"unsupported file type {suffix or '(none)'}; images and sound are read")
        question = (body.question or "").strip() or None
        describe = body.describe or question is not None
        try:
            raw = base64.b64decode(body.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "the file could not be read") from None
        if len(raw) > MAX_MEDIA_BYTES:
            raise HTTPException(413, f"the file is larger than {MAX_MEDIA_BYTES // 1_000_000} MB")
        try:
            from truth_guardian.media import ocr, speech, vision
        except ImportError:
            raise HTTPException(503, "the media readers are not installed on this computer") from None
        if not media_lock.acquire(timeout=1):
            raise HTTPException(429, "another media file is being read; try again in a moment")
        try:
            with tempfile.TemporaryDirectory(prefix="tg-media-") as folder:
                path = Path(folder) / f"input{suffix}"
                path.write_bytes(raw)
                if kind == "image":
                    reading = ocr.read_text(path, body.languages)
                    if describe:
                        seen = vision.describe(path, question)
                        reading.segments += seen.segments
                        reading.seconds = round(reading.seconds + seen.seconds, 2)
                        for reason in seen.reasons:
                            reading.review(reason)
                else:
                    hint = body.languages[0].replace("_", "-").split("-")[0].lower() if body.languages else None
                    reading = speech.transcribe(path, language=hint)
        except (OSError, RuntimeError, ValueError) as e:
            if absent := _absent_reader(kind, describe):
                raise HTTPException(503, f"{absent} is not on this computer yet; run TruthGuardian.bat setup once with internet") from None
            raise HTTPException(422, f"the file could not be read: {type(e).__name__}") from None
        finally:
            media_lock.release()
        # What the file gives a claim check as sources: the words read, one per line, with their places (D-135).
        found = evidence(reading, raw, MAX_SOURCE, MAX_SOURCES)
        return {"name": body.name, "kind": kind, "reading": reading.model_dump(mode="json"), "evidence": found.model_dump(mode="json")}

    @contextmanager
    def media_job(kind: str | None, describe: bool):
        """One media job at a time, and a reader's failure in words; no lock for a plain document (kind None)."""
        if kind and not media_lock.acquire(timeout=1):
            raise ValueError("another media file is being read; try again in a moment")
        try:
            yield
        except ImportError as e:
            raise ValueError("the media readers are not installed on this computer") from e
        except (OSError, RuntimeError) as e:
            absent = _absent_reader(kind, describe) if kind else None
            raise ValueError(f"{absent} is not on this computer yet; run TruthGuardian.bat setup once with internet" if absent else f"the file could not be read: {type(e).__name__}") from e
        finally:
            if kind:
                media_lock.release()

    def shelf():
        """The library opens on first use. It reads with multilingual E5."""
        nonlocal library
        if library is None:
            from truth_guardian.media import models_dir, multilingual
            from truth_guardian.rag.library import open_library

            if not (models_dir() / multilingual.E5).is_dir():
                raise HTTPException(503, "the model the library reads with is not on this computer; run TruthGuardian.bat setup once with internet")
            library = open_library(root)
            # The project's own learned examples (data/web/learned_seed.json, D-222), the first time the library opens.
            from truth_guardian.rag import learned

            try:
                learned.ensure_seed(library, root)
            except (OSError, ValueError):
                pass
            # A recording added is also heard by a second, online listener when a free key is set (rag/second.py, D-200).
            from truth_guardian.rag import second

            library.hear = lambda name, data: second.hear(name, data, root)
        return library

    @app.get("/api/library")
    def library_documents() -> dict:
        media = sorted(set().union(*MEDIA_KINDS.values()))
        return {"documents": [entry._asdict() for entry in shelf().documents()], "types": SUPPORTED, "max_bytes": MAX_BYTES, "media_types": media, "max_media_bytes": MAX_MEDIA_BYTES}

    def owner(request: Request) -> bool:
        """Whether the page was opened on this computer itself (D-358): asked for by a localhost name, from this computer,
        through no proxy. A hosted demo (TG_ALLOWED_HOSTS) is not. Since D-449 the Improvement page no longer asks: it
        shows everything to every visitor, so the judges see the whole loop."""
        host = (request.url.hostname or "").strip("[]").lower()
        client = request.client.host if request.client else ""
        proxied = any(name in request.headers for name in ("x-forwarded-for", "forwarded", "x-real-ip"))
        return host in ("localhost", "127.0.0.1", "::1") and client in ("127.0.0.1", "::1") and not proxied

    retry = None

    def retry_queue():
        """The files that could not be added, kept to be tried again (rag/improve.py, D-358), opened on first use."""
        nonlocal retry
        if retry is None:
            from truth_guardian.rag.improve import FOLDER, RetryQueue

            retry = RetryQueue(root / FOLDER)
        return retry

    def add_file(emit, books, name: str, raw: bytes, languages, describe: bool, cancelled: threading.Event | None = None) -> dict:
        """Reads and adds one file to the person's documents, its progress told as it goes."""
        kind = kind_of(name)
        started = time.perf_counter()
        stage = lambda step, **more: emit({"type": "stage", "stage": step, "t": round(time.perf_counter() - started, 2), **more})
        progress = lambda done, total: stage("embedding", done=done, total=total)
        with media_job(kind, describe):
            if kind:
                stage("reading")
            read_scans = scan_reader(lambda done, total: stage("scan", done=done, total=total), cancelled)
            entry = books.add(name, raw, progress=progress, languages=languages, describe=describe, read_scans=read_scans)
        return {"document": entry._asdict(), "seconds": round(time.perf_counter() - started, 2)}

    def why(e: Exception) -> str:
        return str(e).strip("'\"") if isinstance(e, ValueError) else f"the file could not be read: {type(e).__name__}"

    @app.post("/api/library/documents")
    def library_add(body: ShelfFileIn) -> StreamingResponse:
        """Adds a document, a recording or an image to the person's documents. Reading and embedding take a while, so the
        progress is streamed; like /api/media/read, one media job runs at a time. A file that could not be added is kept
        to be tried again, and listed on the Improvement page (D-358; on every computer since D-449)."""
        try:
            raw = base64.b64decode(body.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "the file could not be read") from None
        books = shelf()

        def work(emit, cancelled) -> dict:
            try:
                return add_file(emit, books, body.name, raw, body.languages, body.describe, cancelled)
            except (ValueError, OSError, RuntimeError) as e:
                try:
                    retry_queue().keep(body.name, raw, why(e), body.languages, body.describe)
                except OSError:
                    pass  # keeping it is a help; the person is told why the file was not added all the same
                raise

        return _stream(work, log, "library")

    @app.post("/api/library/read")
    def library_read(body: ShelfFileIn) -> StreamingResponse:
        """Reads a recording or an image and shows what was extracted, without adding it: the person reviews it and sends
        it to /api/library/reviewed. Nothing goes on the shelf until then."""
        kind = kind_of(body.name)
        if kind is None:
            raise HTTPException(422, "only recordings and images are read for review; add a document directly")
        try:
            raw = base64.b64decode(body.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "the file could not be read") from None
        books = shelf()

        def work(emit, cancelled) -> dict:
            started = time.perf_counter()
            emit({"type": "stage", "stage": "reading", "t": 0.0})
            with media_job(kind, body.describe):
                made = books.draft(body.name, raw, body.languages, body.describe)
            reading = made.reading
            return {
                "draft": made.id, "name": made.name, "kind": kind, "reader": reading.reader, "language": reading.language, "concerns": concerns(reading),
                "parts": shown(reading), "seconds": round(time.perf_counter() - started, 2),
            }

        return _stream(work, log, "reader")

    @app.post("/api/library/reviewed")
    def library_reviewed(body: ReviewIn) -> StreamingResponse:
        """Adds what was read as the person left it, marked as reviewed."""
        books = shelf()
        if not books.has_draft(body.draft):
            raise HTTPException(404, "this reading is no longer here; read the file again")

        def work(emit, cancelled) -> dict:
            started = time.perf_counter()
            progress = lambda done, total: emit({"type": "stage", "stage": "embedding", "t": round(time.perf_counter() - started, 2), "done": done, "total": total})
            entry = books.add_reviewed(body.draft, [Kept(part.index, part.text, part.confirmed) for part in body.parts], progress=progress)
            return {"document": entry._asdict(), "seconds": round(time.perf_counter() - started, 2)}

        return _stream(work, log, "library")

    @app.get("/api/library/documents/{document_id}/picture")
    def library_picture(document_id: int) -> Response:
        picture = shelf().picture(document_id)
        if picture is None:
            raise HTTPException(404, f"document {document_id} has no picture")
        return Response(picture, media_type="image/png")

    @app.get("/api/library/documents/{document_id}/passages")
    def library_passages(document_id: int) -> dict:
        """What the library holds of a document, such as what was extracted from a recording."""
        books = shelf()
        if not any(entry.id == document_id for entry in books.documents()):
            raise HTTPException(404, f"no document {document_id}")
        return {"passages": [passage._asdict() for passage in books.passages_of(document_id)]}

    @app.delete("/api/library/documents/{document_id}")
    def library_remove(document_id: int) -> dict:
        if not shelf().remove(document_id):
            raise HTTPException(404, f"no document {document_id} among yours")
        return {"removed": document_id}

    @app.post("/api/library/search")
    def library_search(body: SearchIn) -> dict:
        found = shelf().search(body.query, tuple(body.collections), body.k)
        return {"hits": [hit._asdict() for hit in found.hits], "similarity": found.similarity, "enough": found.enough}

    remembered = None

    def memory():
        """The conversation's memory (rag/memory.py, D-252), opened on first use with the library's reader; None when the
        library cannot open (no multilingual E5), so the chat still answers, only without it."""
        nonlocal remembered
        if remembered is None:
            from truth_guardian.rag.memory import open_memory

            try:
                remembered = open_memory(root, shelf().encode)
            except HTTPException:
                return None
        return remembered

    def keep_turn(question: str, found) -> None:
        """A question and the answer the page shows for it, kept in the memory; keeping is a help, never a failure."""
        try:
            kept = memory()
            if kept is not None:
                kept.add(question, found)
        except Exception as e:  # a full disk or a locked file: the answer is shown all the same
            log.record("memory", "error", f"{type(e).__name__}: {e}", "error")

    def writers() -> dict:
        nonlocal generators
        if generators is None:
            from truth_guardian.rag.generators import LocalGenerator

            generators = {"local": LocalGenerator()}
        return generators

    @app.get("/api/ask/generators")
    def ask_generators() -> dict:
        return {name: writer.available() for name, writer in writers().items()}

    @app.post("/api/agent/run")
    def agent_run(body: AgentRunIn) -> StreamingResponse:
        """The agent that works from the library, each step told as it happens with the Guardian's word on it (rag/agent.py)."""
        ready()
        books, writer = shelf(), writers()[body.generator]
        if not writer.available():
            raise HTTPException(503, f"the {body.generator} model cannot run on this computer yet; TruthGuardian.bat check says what is missing")
        from truth_guardian.rag.agent import run_agent

        def work(emit, cancelled) -> dict:
            found = run_agent(body.task, books, engine, writer, tuple(body.collections), body.policy, body.language, emit, cancelled,
                              encyclopedia=body.encyclopedia, documents=body.documents)
            return {"answer": found.model_dump(mode="json")}

        return _stream(work, log, "agent", body.task or f"read documents {body.documents}")

    @app.get("/api/device")
    def device_report() -> dict:
        """What this computer has (web/device.py): cores, memory, graphics card, and whether TG5's reader and
        the writer are here and up; Check an agent asks TG5 by itself on a strong one and offers a button otherwise."""
        from truth_guardian.web import device

        return device.report(root)

    @app.get("/api/encyclopedia")
    def encyclopedia_status() -> dict:
        """Whether the offline encyclopedia is on this computer (setup puts kiwix-serve and the two files in runtime\\),
        for Check an agent's choice; nothing is started here."""
        from truth_guardian.rag import encyclopedia

        book = encyclopedia.shared()
        return {"installed": book.installed(), "server": book.server.exists(), "files": {name: (book.folder / name).exists() for name in book.files}}

    class Watched:
        """The engine, with each step of its check told as a stage (D-254): the activity log shows which of the project's
        models read an answer, step by step, as it happens."""

        def __init__(self, emit):
            self._emit = emit

        def analyze(self, sample, *args, **kwargs):
            if "progress" not in kwargs and len(args) < 3:
                kwargs["progress"] = lambda step: self._emit({"type": "stage", "stage": "guardian", "step": step})
            return engine.analyze(sample, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(engine, name)

    @app.post("/api/ask")
    def ask(body: AskIn) -> StreamingResponse:
        """An answer written from the library and checked before it is shown (rag/answer.py), told as it comes."""
        ready()
        books, writer = shelf(), writers()[body.generator]
        if not writer.available():
            raise HTTPException(503, f"the {body.generator} model cannot run on this computer yet; TruthGuardian.bat check says what is missing")
        from truth_guardian.rag.answer import answer

        def work(emit, cancelled) -> dict:
            history = [turn.model_dump() for turn in body.history]
            found = answer(body.question, books, Watched(emit), writer, tuple(body.collections), history, body.language, emit, cancelled)
            # Kept when the page shows it; otherwise the page asks online and that answer is kept (D-252).
            from truth_guardian.rag.memory import shown

            if shown(found):
                keep_turn(body.question, found)
            return {"answer": found.model_dump(mode="json")}

        return _stream(work, log, "answer", body.question)

    @app.get("/api/online/status")
    def online_status() -> dict:
        """Whether the free online services answer now (rag/free.py, D-202): the home page's second lamp. Asks nothing
        that costs, and keeps its answer a minute."""
        from truth_guardian.rag import free

        found = free.online_status(root)
        log.changed("online", found["state"], " · ".join(found["answer"] + found["search"]))
        return found

    @app.post("/api/ask/free")
    def ask_free(body: AskFreeIn) -> StreamingResponse:
        """When the documents hold no answer: a free online model answers (no Claude), given the conversation kept on this
        computer, and the local Guardian checks the answer against the pages the model named, the Wikipedia articles it
        finds itself and the person's own words, labelling each source (rag/free.py, D-191). When the model has no
        answer, or does not answer, the Guardian looks again on this computer and the local model answers from what is
        there; when nothing holds an answer, that is said, with where it looked (rag/recall.py, D-252). Needs no key:
        Pollinations answers when no free key is set."""
        from truth_guardian.rag import recall

        ready()

        def work(emit, cancelled) -> dict:
            try:
                books = shelf()
            except HTTPException:
                books = None  # no library on this computer: online only, and no last look
            writer = writers().get("local")
            found = recall.ask_online(body.question, Watched(emit), memory() if books is not None else None, books, writer, body.language, body.local, emit, cancelled, root=root)
            keep_turn(body.question, found)
            # An answer the Guardian found grounded is kept, to be answered offline next time (rag/learned.py, D-222).
            from truth_guardian.rag import learned

            record, kept = learned.record_of(found), None
            if record is not None and learned.settings(root)["on"]:
                try:
                    entry = learned.keep(shelf(), record, root)
                    kept = {"id": entry.id, "question": record["question"], "record": record} if entry else None
                except (HTTPException, OSError, ValueError):
                    kept = None  # keeping is a help; the answer is shown all the same
            return {"answer": found.model_dump(mode="json"), "learned": kept}

        return _stream(work, log, "online", body.question)

    @app.post("/api/ask/both")
    def ask_both(body: AskBothIn) -> StreamingResponse:
        """The home page's question, sent at once to the online model and to the Guardian (rag/both.py, D-341): the
        online answer checked against the pages it named, the sources found online and the Guardian's own; the Guardian's
        own answer from the documents and the offline encyclopedia, written by the local model and checked; and each
        sentence of each compared with the other. The answer the page shows first is kept in the conversation, and an
        online answer found grounded is kept to be answered offline next time (D-222)."""
        from truth_guardian.rag import both, encyclopedia, learned

        ready()

        def work(emit, cancelled) -> dict:
            try:
                books = shelf()
            except HTTPException:
                books = None  # no library on this computer: online only
            history = [turn.model_dump() for turn in body.history]
            found = both.ask_both(body.question, Watched(emit), books, writers().get("local"), memory() if books is not None else None, history,
                                  body.language, emit, cancelled, root=root, attached=body.attached, encyclopedia=encyclopedia.shared())
            shown = found.online if found.online is not None and found.online.text and found.online.status != "no_answer" else found.guardian
            if shown is not None:
                keep_turn(body.question, shown)
            record, kept = (learned.record_of(found.online) if found.online is not None else None), None
            if record is not None and learned.settings(root)["on"]:
                try:
                    entry = learned.keep(shelf(), record, root)
                    kept = {"id": entry.id, "question": record["question"], "record": record} if entry else None
                except (HTTPException, OSError, ValueError):
                    kept = None  # keeping is a help; the answers are shown all the same
            return {"both": found.model_dump(mode="json"), "learned": kept}

        return _stream(work, log, "online", body.question)

    @app.get("/api/memory")
    def memory_list(limit: int = 50) -> dict:
        """The conversation kept on this computer (rag/memory.py, D-252): how many turns, and the latest, newest first."""
        kept = memory()
        if kept is None:
            return {"count": 0, "items": [], "max": 0}
        from truth_guardian.rag.memory import MAX_TURNS

        return {"count": kept.count(), "items": kept.items(max(1, min(limit, 500))), "max": MAX_TURNS}

    @app.delete("/api/memory/{turn_id}")
    def memory_forget(turn_id: int) -> dict:
        kept = memory()
        if kept is None or not kept.forget(turn_id):
            raise HTTPException(404, f"no turn of the conversation has the id {turn_id}")
        return {"removed": turn_id}

    @app.delete("/api/memory")
    def memory_clear() -> dict:
        """Forgets the whole conversation kept on this computer."""
        kept = memory()
        return {"removed": kept.clear() if kept is not None else 0}

    @app.get("/api/learned")
    def learned_list() -> dict:
        """What the Guardian learned online (rag/learned.py, D-222): the kept answers, newest first, and whether keeping is on."""
        from truth_guardian.rag import learned

        return {"on": learned.settings(root)["on"], "items": learned.items(shelf(), root), "max": learned.MAX_KEPT}

    @app.post("/api/learned/settings")
    def learned_settings(body: LearnedIn) -> dict:
        from truth_guardian.rag import learned

        return {"on": learned.save_settings(root, {**learned.settings(root), "on": body.on})["on"]}

    @app.delete("/api/learned/{document_id}")
    def learned_forget(document_id: int) -> dict:
        from truth_guardian.rag import learned

        if not learned.forget(shelf(), root, document_id):
            raise HTTPException(404, f"nothing learned has the id {document_id}")
        return {"removed": document_id}

    asked_again = None

    def requery_queue():
        """The question queue (rag/requery.py, D-361), opened on first use."""
        nonlocal asked_again
        if asked_again is None:
            from truth_guardian.rag.requery import open_queue

            asked_again = open_queue(root)
        return asked_again

    @functools.cache
    def live_people() -> dict:
        """What people asked on the live site (rag/requery.py's people, D-475), read once."""
        from truth_guardian.rag import requery

        return requery.people(root)

    def models_ready() -> bool:
        """The models are loaded, so the Guardian can check the bot's answer (D-449: the bot no longer waits for the site to
        be idle; its check takes its turn at the engine as a person's does)."""
        return engine.state == "ready"

    def requery_sync() -> None:
        kept = memory()
        if kept is not None:
            requery_queue().sync(kept)

    def requery_online() -> bool:
        from truth_guardian.rag import free

        return free.online_status(root)["state"] == "online"

    def requery_ask(question: str, cancelled: threading.Event):
        """The question alone, with no conversation, to the free online model, its answer checked by the Guardian."""
        from truth_guardian.rag import free

        return free.answer_free(question, engine, cancelled=cancelled, root=root)

    def requery_mend(found, cancelled: threading.Event):
        """D-466: a wrong online answer mended by the Guardian against its own sources (rag/free.py's heal_online)."""
        from truth_guardian.rag import encyclopedia, free

        return free.heal_online(found, engine, cancelled, root=root, book=encyclopedia.shared())

    def requery_keep(record: dict) -> bool:
        from truth_guardian.rag import learned

        try:
            return learned.keep(shelf(), record, root) is not None
        except HTTPException:
            return False

    def requery_files() -> bool:
        """A file that could not be added, tried once more by itself (D-361): the oldest never tried again. A second
        failure keeps it listed, with why, and it is not tried again."""
        once = [item for item in retry_queue().items() if int(item.get("tries", 1)) == 1]
        found = retry_queue().get(once[-1]["id"]) if once else None
        if found is None:
            return False
        item, raw = found
        try:
            books = shelf()
        except HTTPException:
            return False
        try:
            add_file(lambda event: None, books, item["name"], raw, item.get("languages", []), item.get("describe", True))
        except (ValueError, OSError, RuntimeError) as e:
            retry_queue().failed_again(item["id"], why(e))
            log.record("requery", "file failed again", f"{item['name']}: {why(e)}", "error")
        else:
            retry_queue().drop(item["id"])
            log.record("requery", "file added", item["name"])
        return True

    def requery_bot():
        nonlocal bot
        if bot is None:
            from truth_guardian.rag.requery import Bot

            note = lambda what, text: log.record("requery", what, text, "error" if what in ("error", "offline") else "ok")
            bot = Bot(requery_queue(), requery_ask, requery_keep, models_ready, requery_online, requery_sync, requery_files, note, mend=requery_mend)
        return bot

    app.state.requery = requery_bot  # the bot as this app makes it, for the tests to run one step of it

    # Several samples checked together on Check an answer, each kept with its report on the owner's computer (D-400).
    groups.add_routes(app, root, groups.Checks(look, owner, ready, _stream, lambda: engine.version, Cancelled), log)

    @app.get("/api/improve")
    def improve_report(of: str = "", start: int = 0) -> dict:
        """The Improvement page (rag/improve.py, D-358), which only shows (D-361): the questions the library could not
        answer well, grouped, those asked again online by the bot with each try, the documents that may be out of date,
        and each document's state, versions and the files waiting. All of it to every visitor (D-449): the page is how the
        judges see the questions the team asked and how the loop answered them; nothing of it is hidden. Each list is sent
        fifty at a time, newest first (D-459); of and start page one of them (D-462): "Show 50 more" asks for its next fifty,
        "Back to the newest 50" for its first."""
        starts = {of: max(0, min(start, 10 ** 7))} if of else {}
        from truth_guardian.rag import improve, learned

        try:
            books = shelf()
        except HTTPException:
            books = None  # no multilingual E5 here: the lists are empty
        kept = memory() if books is not None else None
        asked, live = requery_queue(), live_people()
        if kept is not None:
            asked.sync(kept)  # the questions failed since the bot last looked are listed at once
        return improve.report(kept, books, retry_queue(), True, learned.with_bots(learned.items(books, root) if books is not None else [], asked.kept()), asked.report(True, starts.get("requery", 0)), starts,
                              asked.bots(), asked.states(), root=root, people=live["groups"])

    @app.get("/api/improve/growth")
    def improve_growth() -> dict:
        """How many joined each list of the Improvement page in each hour (rag/improve.py's growth, D-461): About's candles
        under How the models got better, read every 30 seconds while they are shown, so the judges see the library grow."""
        from truth_guardian.rag import improve, learned

        try:
            books = shelf()
        except HTTPException:
            books = None
        kept = memory() if books is not None else None
        live = live_people()
        online = learned.with_bots(learned.items(books, root) if books is not None else [], requery_queue().kept())
        return improve.growth(kept, books, retry_queue(), online, requery_queue().growth(), requery_queue().bots(), live["groups"])

    @app.get("/api/contact")
    def contact_status() -> dict:
        return {"configured": contact.settings(root) is not None}

    @app.post("/api/contact")
    def send_message(body: ContactIn, request: Request) -> dict:
        config = contact.settings(root)
        if config is None:
            raise HTTPException(503, "sending email is not set up on this computer")
        if not contact.one_line(body.name) or not contact.one_line(body.subject) or not body.message.strip():
            raise HTTPException(422, "a name, a subject and a message are needed")
        if not limit.allow(request.client.host if request.client else "unknown"):
            raise HTTPException(429, "too many messages; try again later")
        try:
            mailer(config, contact.compose(config.user, body.name, body.email, body.subject, body.message, body.lang))
        except smtplib.SMTPAuthenticationError:
            raise HTTPException(502, "the mail server refused the account; check TG_SMTP_USER and the app password") from None
        except (OSError, smtplib.SMTPException) as e:
            raise HTTPException(502, f"the mail server could not be reached ({type(e).__name__})") from None
        return {"sent": True}

    @app.get("/api/activity")
    def activity_rows(after: int = 0) -> dict:
        """The engine's rows newer than `after`, for the page's activity log to follow live (D-210)."""
        return {"rows": log.since(after)}

    @app.get("/api/activity/download")
    def activity_download(format: Literal["csv", "json"] = "csv") -> Response:
        """Every row the engine's log holds, earlier runs included, as a file."""
        rows = log.everything()
        stamp = datetime.now().strftime("%Y%m%d-%H%M")
        if format == "json":
            return Response(json.dumps(rows, ensure_ascii=False, indent=1), media_type="application/json",
                            headers={"Content-Disposition": f'attachment; filename="truth-guardian-engine-{stamp}.json"'})
        return Response(activity.to_csv(rows), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="truth-guardian-engine-{stamp}.csv"'})

    @app.get("/api/activity/history")
    def activity_history() -> dict:
        """The project's history: its decisions (docs/DECISIONS.md) and its commits."""
        return {"decisions": activity.decisions(root), "commits": activity.commits(root)}

    @app.get("/{path:path}", include_in_schema=False)
    def static(path: str, request: Request) -> Response:
        if path.startswith("api/"):
            raise HTTPException(404, "no such endpoint")
        file = (STATIC / path).resolve()
        if path and file.is_file() and STATIC.resolve() in file.parents:
            # D-316: every file of the site is checked with the server before it is used (a "not modified" answer when it
            # is the same), as the page itself is. Without it the browser kept a script or a style by its own guess, so an
            # old ui.js could run beside a new i18n.js: the tour showed 28 steps whose words were gone.
            sent = FileResponse(file, headers={"Cache-Control": "no-cache"}, stat_result=os.stat(file))
            if request.headers.get("if-none-match") == sent.headers.get("etag"):
                return Response(status_code=304, headers={"ETag": sent.headers["etag"], "Cache-Control": "no-cache"})
            return sent
        if "." in path.rsplit("/", 1)[-1]:
            raise HTTPException(404, f"no file {path!r}; reload the page if the app was rebuilt")
        index = STATIC / "index.html"
        if not index.exists():
            raise HTTPException(404, "the web app is missing; restore src/truth_guardian/web/static_html from the repository")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
