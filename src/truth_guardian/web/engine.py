"""The brain behind the web app: loads the saved models once, warms them up, and runs one check at a time.

The models are not thread-safe and the laptop CPU is the bottleneck, so every check takes one lock: requests queue
instead of competing. A check whose client has gone away (its `cancelled` event is set) is dropped when its turn comes,
so quick clicks never leave a backlog. `FakeEngine`-style test doubles only need the same methods.
"""

import json
import random
import threading
import time
from collections.abc import Callable
from pathlib import Path

from truth_guardian import adapt, conformal, fusion, language, persian, steps, triage
from truth_guardian.heal import Healing
from truth_guardian.heal import heal as heal_answer
from truth_guardian.media import models_dir, multilingual
from truth_guardian.multicheck import MEASURED
from truth_guardian.pages import with_pages
from truth_guardian.perturb import KINDS, NAMES, perturb
from truth_guardian.pipeline import analyze, analyze_multilingual, analyze_persian, forget, make_sample
from truth_guardian.report import LanguageReport, LeftOut, Report, given_report, with_given
from truth_guardian.schema import Sample, read_jsonl
from truth_guardian.signals import P4_MIN_WORDS, p4_suits
from truth_guardian.steps import Steps
from truth_guardian.web import lineup

ROOT = Path(__file__).resolve().parents[3]
# The countdown beside the Guardian's lamp (D-338) expects the last load timed on this computer (TIMELINE, kept by the
# app; data/web is not in git). On a computer that has timed none, the judges' first start, it expects the team laptop's
# load (FIRST_LOAD, in git), at this computer's pace once its first models are in; with neither, FIRST_GUESS seconds.
TIMELINE = ROOT / "data" / "web" / "guardian-load.json"
FIRST_LOAD = Path(__file__).with_name("first-load.json")
FIRST_GUESS = 90.0
WARM_UP = make_sample(
    "Anne Frank died in 1945 at Bergen-Belsen.",
    ["Anne Frank died of typhus in February 1945 at the Bergen-Belsen concentration camp."],
    "When did Anne Frank die?",
    sample_id="warm-up",
)
WARM_UP_FA = make_sample(
    "آنه فرانک در سال ۱۹۴۵ در برگن-بلزن درگذشت.",
    ["آنه فرانک در فوریهٔ ۱۹۴۵ در اردوگاه برگن-بلزن بر اثر تیفوس درگذشت."],
    "آنه فرانک کی درگذشت؟",
    sample_id="warm-up-fa",
)


class Cancelled(Exception):
    """The client went away before its check started."""


class NotChecked(ValueError):
    """No check reads the answer's or the sources' language (language.py), or the multilingual check is not installed.
    A ValueError, so a batch that meets one reports it as its error."""

    def __init__(self, route: language.Route, reason: str):
        super().__init__(f"the answer's language ({route.answer or 'unknown'}) is not checked" if reason != "not_installed" else "the multilingual check is not installed")
        self.route, self.reason = route, reason


def _proceed(cancelled: threading.Event | None) -> None:
    if cancelled is not None and cancelled.is_set():
        raise Cancelled


class Engine:
    def __init__(self, root: Path = ROOT, say: Callable[[str], None] | None = None, readers: bool = False, timeline: Path | None = None):
        """say: where each model's line goes while it loads (the console, D-236); readers: also load the readers of
        sound and images once the Guardian is ready (the app does; tests and setup do not); timeline: the file that keeps
        when each model was loaded, from one start to the next, so the page counts down the next load (D-338)."""
        self.root = root
        self.timeline = timeline
        self.before = self._timeline(timeline) or self._timeline(FIRST_LOAD if timeline else None)  # the last load timed: its seconds and each model's
        self.started: float | None = None
        self.marks: dict[str, float] = {}  # this load: the seconds from its start at which each model was ready
        self.state = "loading"
        self.error: str | None = None
        self.warm_seconds: float | None = None
        self.loaded: list[str] = []
        self.details: dict[str, str] = {}  # each loaded model's version, as its line says it (rag/both.py lists them, D-341)
        self.say = say or (lambda line: None)
        self.readers = readers
        self._lock = threading.Lock()

    def _said(self, name: str, started: float, detail: str | None = None) -> None:
        """One loaded model's line: the seconds it took, its name and its version."""
        self.loaded.append(name)
        if detail:
            self.details[name] = detail
        if self.started is not None:
            self.marks[name] = time.perf_counter() - self.started
        self.say(f"  ok {time.perf_counter() - started:6.1f} s  {name}" + (f"  [{detail}]" if detail else ""))

    def _load(self, part: lineup.Part) -> None:
        """Load one model of the lineup; a model the app can do without reports its failure and the app goes on."""
        started = time.perf_counter()
        try:
            part.load()
            detail = part.version()
        except Exception as e:
            self.say(f"  FAIL        {part.name}: {type(e).__name__}: {e}")
            if part.required:
                raise
            return
        self._said(part.name, started, detail)

    def load(self) -> None:
        """Load every saved model and calibration, then run one check so later checks are warm. Each model is loaded
        here, not on first use, and says its line (D-236); the readers of sound and images follow once the Guardian is ready."""
        try:
            started = self.started = time.perf_counter()
            self.marks = {}
            self.say("Loading the models, one line each (seconds, model, version):")
            # The latest fusion model, or an earlier one when this computer lacks the P3 or P4 model it reads (D-229, D-231).
            fusion_dir = self.root / "models" / "fusion"
            self.model, self.manifest = fusion.load(fusion_dir, fusion.usable_version(fusion_dir))
            self.version = self.manifest["version"]
            folder = fusion_dir / self.version
            self.calibration = conformal.load(folder, self.version)
            self.triage = triage.load(folder, self.version)
            self._said("fusion model, the judge over every signal", started, f"{self.version}; reads {', '.join(self.manifest['signals'])}")
            # P4 reads short sources poorly (D-231): answers over sources under P4_MIN_WORDS words get the newest model
            # without P4, with its own guarantee and triage, as before P4.
            self.short = None
            short = fusion.usable_version(fusion_dir, avoid=("p4",)) if "p4" in self.manifest["signals"] else None
            if short:
                step = time.perf_counter()
                model, manifest = fusion.load(fusion_dir, short)
                self.short = {"model": model, "version": manifest["version"], "calibration": conformal.load(fusion_dir / short, short),
                              "triage": triage.load(fusion_dir / short, short)}
                self._said(f"fusion model for sources under {P4_MIN_WORDS} words", step, short)
            step = time.perf_counter()
            self.tracer, self.tracer_manifest = fusion.load(self.root / "models" / "tracer")
            self._said("tracer, the check of agent runs", step, self.tracer_manifest["version"])
            step = time.perf_counter()
            self.profiles = {
                p.name: p for p in (adapt.load(path, self.version) for path in sorted((self.root / "models" / "profiles").glob("*.json"))) if p is not None
            }
            if self.profiles:
                self._said(f"domain profiles ({len(self.profiles)})", step, ", ".join(sorted(self.profiles)))
            elif any((self.root / "models" / "profiles").glob("*.json")):
                self.say("  --          domain profiles: fitted for an earlier fusion model, not this one (the Domain profile menu is hidden)")
            # The multilingual check needs its fusion model and the two models it reads with (runtime/multimodal); without
            # them answers outside English get NotChecked("not_installed").
            self.multilingual, self.multilingual_manifest = None, None
            readers = [models_dir() / multilingual.E5, models_dir() / multilingual.NLI]
            if (self.root / "models" / "fusion-multilingual" / "LATEST").exists() and all(p.is_dir() for p in readers):
                step = time.perf_counter()
                self.multilingual, self.multilingual_manifest = fusion.load(self.root / "models" / "fusion-multilingual")
                self._said("fusion model for other languages", step, self.multilingual_manifest["version"])
            # The Persian check (D-230) needs the detector trained for it and its thresholds (models/detector/persian).
            self.persian = persian.available(self.root / "models" / "detector" / "persian")
            # Every neural model, loaded now so no check waits for one (lineup.py, D-236).
            parts = lineup.parts()
            for part in parts:
                if part.reader:
                    continue
                if part.present:
                    self._load(part)
                else:
                    self.say(f"  --          {part.name}: not on this computer")
            self.state = "warming"
            step = time.perf_counter()
            self.analyze(WARM_UP)
            if self.persian:
                self.analyze(WARM_UP_FA)
            self.say(f"  ok {time.perf_counter() - step:6.1f} s  warm-up: " + ("an English and a Persian answer checked" if self.persian else "an English answer checked"))
            self.warm_seconds = time.perf_counter() - started
            self.marks["warm-up"] = self.warm_seconds
            self.state = "ready"
            self._keep_timeline()
            self.say(f"Guardian ready in {self.warm_seconds:.0f} s with {len(self.loaded)} models; the page can check answers now.")
        except Exception as e:
            self.state, self.error = "failed", f"{type(e).__name__}: {e}"
            self.say(f"The Guardian could not start: {self.error}")
            raise
        if self.readers:
            self._load_readers(parts)

    def _load_readers(self, parts: list[lineup.Part]) -> None:
        """The readers of sound and images, after the Guardian is ready, so the page works meanwhile; a reader that
        fails says why and loads again when a file needs it."""
        started, before = time.perf_counter(), len(self.loaded)
        self.say("Loading the readers of sound and images:")
        for part in (p for p in parts if p.reader):
            if part.present:
                self._load(part)
            else:
                self.say(f"  --          {part.name}: not on this computer")
        self.say(f"All models loaded: {len(self.loaded)} in all ({len(self.loaded) - before} readers in {time.perf_counter() - started:.0f} s).")

    @staticmethod
    def _timeline(path: Path | None) -> dict:
        """The load kept in a timeline file, or {} when there is none or it cannot be read."""
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            return {"seconds": float(saved["seconds"]), "marks": {str(k): float(v) for k, v in saved.get("marks", {}).items()}}
        except (AttributeError, OSError, ValueError, KeyError, TypeError):
            return {}

    def _keep_timeline(self) -> None:
        """This load's seconds, for the next start's countdown; a file that cannot be written only leaves the next guess."""
        if self.timeline is None:
            return
        try:
            self.timeline.parent.mkdir(parents=True, exist_ok=True)
            row = {"seconds": round(self.warm_seconds, 1), "marks": {name: round(at, 1) for name, at in self.marks.items()}}
            self.timeline.write_text(json.dumps(row, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        except OSError:
            pass

    def countdown(self) -> dict | None:
        """While the Guardian loads, the page's countdown beside its lamp (D-338): the seconds since the load began, those
        it is expected to take in all, and those left. The expectation is the last load timed on this computer, at the
        pace of this one: the model loaded latest is compared with when it was ready last time, so a slower or faster
        start moves the end with it. None once the Guardian is ready or has failed."""
        if self.state not in ("loading", "warming"):
            return None
        elapsed = time.perf_counter() - self.started if self.started is not None else 0.0
        total = self.before.get("seconds") or FIRST_GUESS
        last = self.before.get("marks", {})
        timed = [(name, at) for name, at in list(self.marks.items()) if last.get(name, 0.0) >= 0.5]  # copied: the load adds to it meanwhile
        if timed:
            name, at = timed[-1]
            pace = min(4.0, max(0.3, at / last[name]))
            total = at + max(0.0, total - last[name]) * pace
        return {"elapsed": round(elapsed, 1), "expected": round(total, 1), "left": round(max(0.0, total - elapsed), 1)}

    def busy(self) -> bool:
        return self._lock.locked()

    def info(self) -> dict:
        ready = self.state == "ready"
        return {
            "state": self.state,
            "error": self.error,
            "warm_seconds": self.warm_seconds,
            "countdown": self.countdown(),
            "model_version": self.version if ready else None,
            "tracer_version": self.tracer_manifest["version"] if ready else None,
            "multilingual_version": self.multilingual_manifest["version"] if ready and self.multilingual_manifest else None,
            "persian_version": persian.version() if ready and getattr(self, "persian", False) else None,
            "short_sources_model_version": self.short["version"] if ready and getattr(self, "short", None) else None,
            "profiles": sorted(self.profiles) if ready else [],
        }

    def route(self, sample: Sample, hint: str | None = None) -> language.Route:
        """Which check reads this answer; NotChecked when none does (hint: the language a media reader found)."""
        found = language.route(sample.answer, [d.text for d in sample.documents if d.source != "question"], sample.question, hint)
        if found.check is None:
            raise NotChecked(found, found.why_not or "language")
        if found.check == "multilingual" and getattr(self, "multilingual", None) is None:
            raise NotChecked(found, "not_installed")
        if found.check == "persian" and not getattr(self, "persian", False):
            # Without the Persian detector no check reads Persian, as before D-230 (the chat then gives its light check).
            raise NotChecked(found._replace(check=None, why_not="language"), "language")
        return found

    def readable(self, sample: Sample, hint: str | None = None) -> tuple[Sample, list[LeftOut]]:
        """The answer with the documents its check reads, and the ones left out: a document in a language the check does
        not read beside the answer's no longer refuses the whole check (D-388). It is emptied, not dropped, so the others
        keep their numbers, which the answer may cite. NotChecked when none is left to read, or the answer is unread."""
        try:
            self.route(sample, hint)
            return sample, []
        except NotChecked as refused:
            places = [i for i, d in enumerate(sample.documents) if d.source != "question"]
            reads = language.readable_with(refused.route.answer, refused.route.sources)
            left = {i: code for i, code, reads_it in zip(places, refused.route.sources, reads) if not reads_it}
            if refused.reason != "language" or not left or len(left) == len(places):
                raise
        rest = sample.model_copy(update={"documents": [d.model_copy(update={"text": " "}) if i in left else d for i, d in enumerate(sample.documents)]})
        self.route(rest, hint)
        return rest, [LeftOut(document_id=sample.documents[i].id, origin=sample.documents[i].origin, language=code) for i, code in left.items()]

    def _english(self, sample: Sample) -> dict:
        """The English engine's fusion model for this answer, its version, guarantee and triage: the newest, or the one
        before P4 when the sources are too short for P4 (D-231)."""
        short = getattr(self, "short", None)
        if short and not p4_suits(sample):
            return short
        return {"model": self.model, "version": self.version, "calibration": self.calibration, "triage": self.triage}

    def _options(self, profile: str | None, policy: str, sample: Sample | None = None) -> dict:
        chosen = self._english(sample) if sample is not None else {"version": self.version, "calibration": self.calibration, "triage": self.triage}
        options = {"model_version": chosen["version"], "tracer": self.tracer, "guardian_policy": policy}
        if profile:
            if profile not in self.profiles:
                raise KeyError(f"unknown domain profile {profile!r}")
            return {**options, "profile": self.profiles[profile]}
        return {**options, "calibration": chosen["calibration"], "triage_policy": chosen["triage"]}

    def analyze(
        self, sample: Sample, profile: str | None = None, policy: str = "strict", progress: Callable[[str], None] | None = None,
        cancelled: threading.Event | None = None, hint: str | None = None,
    ) -> Report:
        """Raises NotChecked when no check reads the texts' languages. A domain profile was fitted on English answers,
        so it applies to the English engine only. Each check starts with nothing kept from earlier ones (D-353). Evidence
        given with the answer is checked against the sources after it, as the stage "given" (D-387). A sentence shown from a
        PDF names its page (pages.py, D-396). progress as a steps.Steps is told what each step gave as well (D-434)."""
        progress = Steps.of(progress)
        with self._lock:
            _proceed(cancelled)
            forget()
            progress.then = ("given",) if sample.evidence else ()
            report = self._read(sample, profile, policy, progress, hint)
            if not sample.evidence:
                return with_pages(report, sample)
            _proceed(cancelled)
            progress("given")
            report = with_pages(with_given(report, given_report(sample, self._read_given)), sample)
            progress.gave("given", lambda: steps.given(report))
            return report

    def _read_given(self, sample: Sample) -> Report | None:
        try:
            return self._read(sample, None, "strict", None, None)
        except NotChecked:
            return None

    def _read(self, sample: Sample, profile: str | None, policy: str, progress: Callable[[str], None] | None, hint: str | None) -> Report:
        """One answer read by the check of its language; the caller holds the lock."""
        found = self.route(sample, hint)
        report = LanguageReport(check=found.check, answer=found.answer, sources=found.sources, guessed=found.guessed, measured=found.answer in MEASURED)
        if found.check == "multilingual":
            return analyze_multilingual(sample, self.multilingual, report, self.multilingual_manifest["version"], progress)
        if found.check == "persian":
            return analyze_persian(sample, report.model_copy(update={"measured": True}), progress)
        checked = analyze(sample, self._english(sample)["model"], progress=progress, **self._options(profile, policy, sample))
        return checked.model_copy(update={"language": report.model_copy(update={"measured": True})})

    def heal(
        self, sample: Sample, profile: str | None = None, on_check: Callable[[int], None] | None = None, cancelled: threading.Event | None = None,
        hint: str | None = None,
    ) -> Healing:
        """on_check(i) is called before the i-th check (0 = the original answer); hint: as in analyze. Healing starts
        with nothing kept from earlier checks (D-353); its own rounds share what the first one read."""
        checks = iter(range(1_000))

        def check(s: Sample) -> Report:
            _proceed(cancelled)
            if on_check:
                on_check(next(checks))
            if found.check == "multilingual":
                return analyze_multilingual(s, self.multilingual, report, self.multilingual_manifest["version"])
            if found.check == "persian":
                return analyze_persian(s, report)
            return analyze(s, self._english(s)["model"], **self._options(profile, "strict", s)).model_copy(update={"language": report})

        with self._lock:
            _proceed(cancelled)
            forget()
            found = self.route(sample, hint)
            report = LanguageReport(check=found.check, answer=found.answer, sources=found.sources, guessed=found.guessed, measured=found.answer in MEASURED or found.check == "persian")
            self._options(profile, "strict")  # an unknown profile is refused before any check
            return heal_answer(sample, lambda s: with_pages(check(s), s))

    def edit(self, sample: Sample, kind: str, seed: int) -> Sample | None:
        """One Fool-the-Guardian edit of a grounded answer; the name trick puts in one of perturb.NAMES (D-327)."""
        if kind not in KINDS:
            raise KeyError(f"unknown edit kind {kind!r}")
        with self._lock:
            return perturb(sample, kind, random.Random(f"{sample.id}:{kind}:{seed}"), NAMES)


def read_samples(path: Path) -> list[Sample]:
    return list(read_jsonl(path)) if path.exists() else []
