"""The brain behind the web app: loads the saved models once, warms them up, and runs one check at a time.

The models are not thread-safe and the laptop CPU is the bottleneck, so every check takes one lock: requests queue
instead of competing. A check whose client has gone away (its `cancelled` event is set) is dropped when its turn comes,
so quick clicks never leave a backlog. `FakeEngine`-style test doubles only need the same methods.
"""

import random
import threading
import time
from collections.abc import Callable
from pathlib import Path

from truth_guardian import adapt, conformal, fusion, language, models, persian, triage
from truth_guardian.heal import Healing
from truth_guardian.heal import heal as heal_answer
from truth_guardian.media import models_dir, multilingual
from truth_guardian.multicheck import MEASURED
from truth_guardian.perturb import KINDS, entity_pool, perturb
from truth_guardian.pipeline import analyze, analyze_multilingual, analyze_persian, make_sample
from truth_guardian.report import LanguageReport, Report
from truth_guardian.schema import Sample, read_jsonl
from truth_guardian.signals import p4_suits

ROOT = Path(__file__).resolve().parents[3]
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
    def __init__(self, root: Path = ROOT):
        self.root = root
        self.state = "loading"
        self.error: str | None = None
        self.warm_seconds: float | None = None
        self._lock = threading.Lock()
        self._pool: dict[str, list[str]] | None = None

    def load(self) -> None:
        """Load every saved model and calibration, then run one check so later checks are warm."""
        try:
            started = time.perf_counter()
            # The latest fusion model, or an earlier one when this computer lacks the P3 or P4 model it reads (D-229, D-231).
            fusion_dir = self.root / "models" / "fusion"
            self.model, self.manifest = fusion.load(fusion_dir, fusion.usable_version(fusion_dir))
            self.version = self.manifest["version"]
            folder = fusion_dir / self.version
            self.calibration = conformal.load(folder, self.version)
            self.triage = triage.load(folder, self.version)
            # P4 reads short sources poorly (D-231): answers over sources under P4_MIN_WORDS words get the newest model
            # without P4, with its own guarantee and triage, as before P4.
            self.short = None
            short = fusion.usable_version(fusion_dir, avoid=("p4",)) if "p4" in self.manifest["signals"] else None
            if short:
                model, manifest = fusion.load(fusion_dir, short)
                self.short = {"model": model, "version": manifest["version"], "calibration": conformal.load(fusion_dir / short, short),
                              "triage": triage.load(fusion_dir / short, short)}
                models._p4()  # loaded now, so the first long answer is not slower
            self.tracer, self.tracer_manifest = fusion.load(self.root / "models" / "tracer")
            self.profiles = {
                p.name: p for p in (adapt.load(path, self.version) for path in sorted((self.root / "models" / "profiles").glob("*.json"))) if p is not None
            }
            # The multilingual check needs its fusion model and the two models it reads with (runtime/multimodal), which
            # the Docker image leaves out; without them answers outside English get NotChecked("not_installed").
            self.multilingual, self.multilingual_manifest = None, None
            readers = [models_dir() / multilingual.E5, models_dir() / multilingual.NLI]
            if (self.root / "models" / "fusion-multilingual" / "LATEST").exists() and all(p.is_dir() for p in readers):
                self.multilingual, self.multilingual_manifest = fusion.load(self.root / "models" / "fusion-multilingual")
            # The Persian check (D-230) needs the detector trained for it and its thresholds (models/detector/persian).
            self.persian = persian.available(self.root / "models" / "detector" / "persian")
            self.state = "warming"
            self.analyze(WARM_UP)
            if self.persian:
                self.analyze(WARM_UP_FA)
            self.warm_seconds = time.perf_counter() - started
            self.state = "ready"
        except Exception as e:
            self.state, self.error = "failed", f"{type(e).__name__}: {e}"
            raise

    def busy(self) -> bool:
        return self._lock.locked()

    def info(self) -> dict:
        ready = self.state == "ready"
        return {
            "state": self.state,
            "error": self.error,
            "warm_seconds": self.warm_seconds,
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
        so it applies to the English engine only."""
        with self._lock:
            _proceed(cancelled)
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
        """on_check(i) is called before the i-th check (0 = the original answer); hint: as in analyze."""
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
            found = self.route(sample, hint)
            report = LanguageReport(check=found.check, answer=found.answer, sources=found.sources, guessed=found.guessed, measured=found.answer in MEASURED or found.check == "persian")
            self._options(profile, "strict")  # an unknown profile is refused before any check
            return heal_answer(sample, check)

    def edit(self, sample: Sample, kind: str, seed: int, pool_from: list[Sample]) -> Sample | None:
        """One Fool-the-Guardian edit of a grounded answer; entity swaps draw names from the other answers."""
        if kind not in KINDS:
            raise KeyError(f"unknown edit kind {kind!r}")
        with self._lock:
            if self._pool is None:
                self._pool = entity_pool(pool_from)
            return perturb(sample, kind, random.Random(f"{sample.id}:{kind}:{seed}"), self._pool)


def read_samples(path: Path) -> list[Sample]:
    return list(read_jsonl(path)) if path.exists() else []
