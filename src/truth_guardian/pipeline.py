"""Live analysis of one answer: compute signals, score with a saved fusion model, apply overrides, build the report.

Around the score it adds the atomic claim carrying each error, meaning shifts (swapped roles override the score;
overclaims become cautions), values of the sources put on the wrong subject (values.py), calculations recomputed (calc.py), a detail of a source
sentence changed or two exchanged (mismatch.py), conflicts between sources, citation checks, the key evidence the answer leaves out,
who is to blame (retriever, generator or conflicting sources), the conformal guarantee, the triage lane, the
reliability card, each claim's contribution to the answer's risk and, for agent trajectories, the step timeline
with the guardian's alerts. A domain profile (adapt.py) replaces the RAGTruth calibration for another domain.
`heal` corrects an answer and re-checks it.

This is what the web app and API call. Signals are computed on the fly (nothing is read from the cache),
so any question, sources and answer can be checked.
"""

import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import wraps

from truth_guardian import calc, citations, completeness, conflicts, diagnosis, errortype, mismatch, models, multicheck, persian, shortanswer, steps, values
from truth_guardian.card import build_card
from truth_guardian.claims import localize
from truth_guardian.correct import suggest
from truth_guardian.elsewhere import misplaced
from truth_guardian.evidence import GIVEN, Encoder
from truth_guardian.evaluation import Prediction, SentenceScore
from truth_guardian.fusion import EnsembleModel, FusionModel, build_table
from truth_guardian.adapt import DomainProfile, domain_features
from truth_guardian.conformal import Calibration
from truth_guardian.guardian import Policy, replay
from truth_guardian.heal import Healing
from truth_guardian.heal import heal as heal_answer
from truth_guardian.detector import available as detector_available, merged as merged_tokens, suspects
from truth_guardian.overrides import apply_calc, apply_flips, apply_mismatch, apply_polarity, apply_shifts, apply_values, whole_answer, with_words
from truth_guardian.report import DomainReport, LanguageReport, Report, ShortAnswerReport, SuspectWord, agent_report, build_report, completeness_report, verdict, with_diagnosis, with_guarantee, with_triage
from truth_guardian.triage import BLOCK_FALSE_ALARM
from truth_guardian.triage import Policy as TriagePolicy
from truth_guardian.quantities import beside
from truth_guardian.schema import AgentStep, Document, Meta, Pages, Sample
from truth_guardian.signals import SIGNALS, p4_words, premises, sentences_read
from truth_guardian.steps import Steps
from truth_guardian.text import Sentence, split_sentences
from truth_guardian.tracer import LearnedTracer

SignalFn = Callable[[Sample, list], list[dict]]
NO_WORDS = "the answer has no words to check"
# D-322: the check's three heavy models and HHEM, each reading the answer with its own weights, run side by side
# (D-319 timed TG4, TG3 and TG1 at 73% of a check, one after another); the rest one after another as before.
# TG_PARALLEL_SIGNALS=0 runs them all one after another.
SIDE_BY_SIDE = ("p4", "p3", "detector", "hhem")


def _side_by_side() -> bool:
    return os.environ.get("TG_PARALLEL_SIGNALS", "1") != "0"


def forget() -> None:
    """Drops all a check keeps from earlier inputs (D-353), so the next one reads its texts afresh: the models' readings
    (models.forget), P7's, the source sentences with their embeddings and the sources' word indexes. The loaded models
    stay. The web app calls it before each check: a question asked again is thought through again, never answered
    from memory."""
    from truth_guardian import correct, evidence, polarity, signals

    models.forget()
    for kept in (errortype._probabilities, evidence._evidence, evidence._read, signals._bm25, correct._source_index, polarity._index):
        kept.cache_clear()


def make_sample(
    answer: str,
    sources: list[str],
    question: str | None = None,
    agent_steps: list[dict] | None = None,
    sample_id: str = "input",
    origins: list[str | None] | None = None,
    evidence: list[str] | None = None,
    pages: list[Pages | None] | None = None,
) -> Sample:
    """agent_steps: dicts with step, kind, content and optionally observation; tool outputs also become sources.
    origins[i] names the file source i came from (parts of one long document share it). evidence: the passages the answer
    is said to rest on (D-387): checked against the sources (report.given_report), and the source only when there is none.
    pages[i] tells where the pages of the PDF source i came from begin (pages.py, D-396)."""
    steps = [AgentStep.model_validate(s) for s in agent_steps or []]
    origins, pages = origins or [], pages or []
    documents = [
        Document(id=f"source{i}", text=t, origin=origins[i - 1] if i - 1 < len(origins) else None, pages=pages[i - 1] if i - 1 < len(pages) else None)
        for i, t in enumerate(sources, 1) if t.strip()
    ]
    documents += [Document(id=f"step{s.step}", text=s.observation, source=f"step {s.step} tool output") for s in steps if s.observation and s.observation.strip()]
    evidence = [t for t in evidence or [] if t.strip()]
    if not documents:
        documents = [Document(id=f"source{i}", text=t, source=GIVEN) for i, t in enumerate(evidence, 1)]
    if not documents and question:
        documents = [Document(id="task", text=question, source="question")]
    return Sample(
        id=sample_id,
        question=question,
        documents=documents,
        answer=answer,
        evidence=evidence or None,
        agent_log=steps or None,
        meta=Meta(dataset="live", task="live", split="test", group_id=sample_id),
    )


def _risk(sample: Sample, model, per_signal: dict[str, list[dict]], keep: list[int], use_polarity: bool, use_shifts: bool, whole: bool = False) -> float:
    """The answer's risk from a subset of its sentences, reusing their signal rows."""
    rows = {name: {sample.id: [per_signal[name][i] for i in keep]} for name in model.signals}
    prediction = model.predictions([sample], build_table([sample], rows, model.signals, model.structure))[0]
    if whole:
        prediction = whole_answer(prediction, model.thresholds)
    if use_polarity and "polarity" in per_signal:
        prediction = apply_polarity(prediction, [per_signal["polarity"][i] for i in keep])
    if use_shifts and "shifts" in per_signal:
        prediction = apply_shifts(prediction, [per_signal["shifts"][i] for i in keep])
    if "flips" in per_signal:
        prediction = apply_flips(prediction, [per_signal["flips"][i] for i in keep])
    if "values" in per_signal:
        prediction = apply_values(prediction, [per_signal["values"][i] for i in keep])
    if "calc" in per_signal:
        prediction = apply_calc(prediction, [per_signal["calc"][i] for i in keep])
    if "mismatch" in per_signal:
        prediction = apply_mismatch(prediction, [per_signal["mismatch"][i] for i in keep])
    return prediction.score


def contributions(sample: Sample, model, per_signal: dict[str, list[dict]], risk: float, use_polarity: bool, use_shifts: bool, whole: bool = False) -> list[float | None]:
    """Leave-one-out attribution: how much the answer's risk falls without each sentence (None for one sentence).

    The answer-level model reads all sentences together, so an answer can be risky without any single sentence
    crossing the sentence threshold; this shows which sentences carry that risk.
    """
    n = len(next(iter(per_signal.values()), []))
    if n < 2:
        return [None] * n
    return [risk - _risk(sample, model, per_signal, [j for j in range(n) if j != i], use_polarity, use_shifts, whole) for i in range(n)]


def _timed(signal: SignalFn, sample: Sample, sentences: list[Sentence]) -> tuple[list[dict], float]:
    started = time.perf_counter()
    return signal(sample, sentences), time.perf_counter() - started


def _given_out(report: Report, progress: Steps) -> Report:
    """The report with its reliability card, the last thing a check does."""
    report = report.model_copy(update={"card": build_card(report)})
    progress.gave("verdict", lambda: steps.verdict(report))
    return report


def _in_its_units(check):
    """A check that reads the sources' quantities in the answer's units ("0.65 km (650 m)", quantities.py, D-407) and shows
    them as the sources have them, in the report and in what its steps tell."""

    @wraps(check)
    def read(sample: Sample, *args, **kwargs) -> Report:
        reading = beside(sample)
        told = lambda x: x.through(reading.back, sample) if isinstance(x, Steps) else x
        return reading.shown(check(reading.sample, *map(told, args), **{k: told(v) for k, v in kwargs.items()}))

    return read


@_in_its_units
def analyze(
    sample: Sample,
    model: FusionModel | EnsembleModel,
    use_polarity: bool = True,
    signal_fns: dict[str, SignalFn] | None = None,
    model_version: str | None = None,
    tracer: LearnedTracer | None = None,
    consistency=None,
    encode: Encoder | None = None,
    guardian_policy: Policy = "strict",
    use_shifts: bool = True,
    use_flips: bool = True,
    use_values: bool = True,
    use_calc: bool = True,
    use_mismatch: bool = True,
    use_short: bool = True,
    use_kind: bool = True,
    use_detector: bool = True,
    use_nearly: bool = True,
    classify=None,
    calibration: Calibration | None = None,
    alpha: float = 0.1,
    triage_policy: TriagePolicy | None = None,
    profile: DomainProfile | None = None,
    progress: Callable[[str], None] | None = None,
) -> Report:
    """consistency, encode and classify override HHEM, the sentence encoder and NLI in the tracer, claim, citation,
    omission, blame and conflict checks (tests); calibration adds the conformal guarantee at error rate alpha and
    triage_policy the triage lane, both from RAGTruth; a domain profile replaces them with its own calibration. Both were
    measured on answers with sources, so an answer read beside its question alone gets neither (D-405).
    progress is told the name of each stage as it starts (each signal, then "score", "claims", "checks", "verdict"); a
    steps.Steps is told the stages to come and what each one gave as well."""
    sentences = split_sentences(sample.answer)
    if not sentences:
        raise ValueError(NO_WORDS)
    consistency = consistency or models.hhem_consistency
    encode = encode or models.encode
    classify = classify or models.nli_probabilities
    progress = Steps.of(progress)
    overrides = [*(["polarity"] if use_polarity else []), *(["shifts"] if use_shifts else []), *(["flips"] if use_flips else [])]
    overrides += ["values"] if use_values else []
    overrides += ["calc"] if use_calc else []
    overrides += ["mismatch"] if use_mismatch else []
    overrides += ["detector"] if use_detector and detector_available() else []
    overrides += ["nearly"] if use_nearly else []  # a caution only: it changes no score (D-331)
    signal_fns = signal_fns or {name: SIGNALS[name][1] for name in [*model.signals, *overrides]}
    # D-322: when P4 reads the answer, it gives the suspect words and TG1 (the detector) only the exact words of a
    # flagged claim (report.claim_report); TG1 then runs after the score, and only when a sentence is flagged or a
    # contradiction is confirmed. Over shorter sources (no P4) its words are the suspect words, so it runs as before.
    later = "detector" if "detector" in signal_fns and "p4" in signal_fns else None
    names = [name for name in signal_fns if name != later]
    heavy = [name for name in names if name in SIDE_BY_SIDE] if _side_by_side() else []
    per_signal, seconds = {}, {}
    progress.plan([*names, "score", *([later] if later else []), "claims", "checks", "verdict"])
    progress.given(sample, sentences)
    with ThreadPoolExecutor(max_workers=max(1, len(heavy))) as pool:
        if len(heavy) > 1:
            if any(signal_fns[name] is SIGNALS[name][1] for name in heavy if name in ("p3", "hhem", "detector")):
                premises(sample, sentences)  # the evidence found once, before the models that read it start side by side
            running = {name: pool.submit(_timed, signal_fns[name], sample, sentences) for name in heavy}
        else:
            running = {}
        for name in names:
            progress(name)
            rows, seconds[name] = running[name].result() if name in running else _timed(signal_fns[name], sample, sentences)
            per_signal[name] = [{"start": s.start, "end": s.end, **row} for s, row in zip(sentences, rows)]
            progress.gave(name, lambda: steps.rows(name, sample.answer, sentences, rows), seconds[name])
    progress("score")
    if "symbolic" in per_signal and "p3" in per_signal:  # a number that stands only elsewhere in the sources (D-399)
        per_signal["symbolic"] = misplaced(sample, sentences, per_signal["symbolic"], per_signal["p3"])
        if any(row.get("sym_elsewhere") for row in per_signal["symbolic"]):  # what the score reads is told anew
            progress.gave("symbolic", lambda: steps.rows("symbolic", sample.answer, sentences, per_signal["symbolic"]), seconds["symbolic"])
    table = build_table([sample], {name: {sample.id: per_signal[name]} for name in model.signals}, model.signals, model.structure)
    prediction = fused = model.predictions([sample], table)[0]
    if profile is None:  # a domain profile was fitted on the answer level's own risk
        prediction = whole_answer(prediction, model.thresholds)
    if use_polarity and "polarity" in per_signal:
        prediction = apply_polarity(prediction, per_signal["polarity"])
    if use_shifts and "shifts" in per_signal:
        prediction = apply_shifts(prediction, per_signal["shifts"])
    if use_flips and "flips" in per_signal:
        prediction = apply_flips(prediction, per_signal["flips"])
    if use_values and "values" in per_signal:
        prediction = apply_values(prediction, per_signal["values"])
    if use_calc and "calc" in per_signal:
        prediction = apply_calc(prediction, per_signal["calc"])
    if use_mismatch and "mismatch" in per_signal:
        prediction = apply_mismatch(prediction, per_signal["mismatch"])
    short = shortanswer.read(sample) if use_short and shortanswer.applies(sample) else None
    if short is not None:  # an answer of a few words with a question: the short-answer check decides (D-232)
        found = [{k: v for name in per_signal for k, v in per_signal[name][i].items()} for i in range(len(sentences))]
        prediction = shortanswer.apply(prediction, short.risk, model.thresholds, found)
    scored = prediction
    progress.gave("score", lambda: steps.score(fused, scored, model.thresholds, short.risk if short else None))
    if later is not None:
        needed = any(s.score >= model.thresholds["sentence"] for s in prediction.sentences) or any(r.get("pol_confirmed") for r in per_signal.get("polarity", []))
        if needed:
            progress(later)
            per_signal[later] = [{"start": s.start, "end": s.end, **row} for s, row in zip(sentences, signal_fns[later](sample, sentences))]
            marked = lambda: [{**row, "flagged": s.score >= model.thresholds["sentence"]} for s, row in zip(scored.sentences, per_signal[later])]
            progress.gave(later, lambda: steps.rows("exact", sample.answer, sentences, marked()))
    if "detector" in per_signal:
        prediction = with_words(prediction, per_signal["detector"])

    progress("claims")
    merged = [{k: v for name in per_signal for k, v in per_signal[name][i].items()} for i in range(len(sentences))]
    flagged = {(s.start, s.end) for s in prediction.sentences if s.score >= model.thresholds["sentence"]}
    if use_kind and flagged and errortype.available() and errortype.suits(sample):  # the kind of error of each flagged claim (D-233, P7)
        rows_of = {(s.start, s.end): row for s, row in zip(sentences, merged)}
        spans = [(s.start, s.end) for s in sentences if (s.start, s.end) in flagged]
        for span, probabilities in zip(spans, errortype.kinds(sample, spans)):
            rows_of[span]["p7_kind"] = probabilities
    read = sentences_read(sample, sentences, encode)
    for s, row, found in zip(sentences, merged, read):
        row["read"] = found
        unmatched = row.get("sym_numbers_unmatched", 0) or row.get("sym_entities_unmatched", 0)
        if use_kind and unmatched and (s.start, s.end) in flagged and "p7_kind" not in row:  # sources too short for P7 (D-387)
            row["differs"] = errortype.differs(s.text, [sample.answer[a:b] for a, b in row.get("sym_spans", [])], found, classify)
    fixes = [calc.fixes(row) + values.fixes(row) + mismatch.fixes(row) + suggest(sample, s, row.get("sym_elsewhere", ())) if (s.start, s.end) in flagged else [] for s, row in zip(sentences, merged)]
    premise_for = lambda text: premises(sample, [Sentence(0, len(text), text)])[0]
    focus = [localize(s, row, premise_for, consistency) if (s.start, s.end) in flagged else [] for s, row in zip(sentences, merged)]
    agent = None
    if tracer is not None and sample.agent_log:
        agent = agent_report(sample, *tracer.analyse(sample, consistency), alerts=replay(sample, guardian_policy))
    progress.gave("claims", lambda: steps.claims(sample.answer, sentences, flagged, merged, fixes, focus))
    progress("checks")
    omissions = None if diagnosis.without_source(sample) else completeness_report(completeness.check(sample, encode))
    found = conflicts.find_conflicts(sample, classify)
    sides = [conflicts.contested(s, found) for s in sentences]
    citation_checks = citations.check_sample(sample, sentences, consistency)
    shares = contributions(sample, model, per_signal, prediction.score, use_polarity, use_shifts, profile is None)
    progress.gave("checks", lambda: steps.checks(omissions, found, citation_checks, shares))
    progress("verdict")
    report = build_report(sample, sentences, prediction, merged, fixes, model.thresholds, model_version, agent, focus, omissions, found, sides, citation_checks, shares)
    if short is not None:
        report = report.model_copy(update={"short_answer": ShortAnswerReport(probability=round(short.risk, 4), model_version=shortanswer.version(), unanswered=short.unanswered)})
    if "p4" in per_signal:  # P4's words over the whole answer, beside the verdict (D-231; cross-fitted span F1 0.597)
        report = report.model_copy(update={"suspect_words": suspect_words(sample.answer, p4_words(per_signal["p4"]))})
    elif "detector" in per_signal:  # the detector's words on their own, beside the verdict (D-228)
        report = report.model_copy(update={"suspect_words": suspect_words(sample.answer, suspects(per_signal["detector"]))})
    if profile is not None:
        risk = profile.domain_risk(report.risk, domain_features(report.risk, merged))
        report = report.model_copy(update={
            "verdict": verdict(risk, profile.decision, report.claims),
            "domain": DomainReport(name=profile.name, examples=profile.examples, calibrated_risk=risk, model_risk=report.risk, decision=profile.decision),
        })
    report = with_diagnosis(report, diagnosis.diagnose(sample, report.verdict != "grounded", encode))
    if not diagnosis.without_source(sample):
        if profile is not None:
            report = with_guarantee(report, profile.calibration(), alpha, risk=report.domain.calibrated_risk)
            report = _domain_lane(report, profile, report.domain.calibrated_risk)
        else:
            if calibration is not None:
                report = with_guarantee(report, calibration, alpha, sample.meta.task)
            if triage_policy is not None:
                report = _lane(report, triage_policy)
    return _given_out(report, progress)


@_in_its_units
def analyze_multilingual(
    sample: Sample,
    model: FusionModel | EnsembleModel,
    language: LanguageReport,
    model_version: str | None = None,
    progress: Callable[[str], None] | None = None,
) -> Report:
    """The multilingual check (D-138) of an answer in Arabic, Chinese, French, Russian or Spanish, or of one whose sources
    are in another of these or in English: its signals (multicheck.py) scored by its own fusion model, each claim with
    the closest source passage as evidence, and Fix-it for numbers. Left out, because they read English only: the
    negation, role and quantifier rules, the word-level detector, atomic claims, the citation, omission, conflict and
    blame checks, and the RAGTruth guarantee and triage, which were calibrated on English."""
    progress = Steps.of(progress)
    sentences = split_sentences(sample.answer)
    if not sentences:
        raise ValueError(NO_WORDS)
    progress.plan(["multilingual", "score", "claims", "verdict"])
    progress.given(sample, sentences)
    progress("multilingual")
    rows = [{"start": s.start, "end": s.end, **row} for s, row in zip(sentences, multicheck.signal(sample, sentences))]
    progress.gave("multilingual", lambda: steps.rows("multilingual", sample.answer, sentences, rows))
    per_signal = {"multilingual": rows}
    progress("score")
    prediction = model.predictions([sample], build_table([sample], {"multilingual": {sample.id: rows}}, model.signals, model.structure))[0]
    fused = prediction
    short = shortanswer.risk(sample) if shortanswer.applies(sample) else None
    if short is not None:  # an answer of a few words with a question: the short-answer check decides (D-232)
        prediction = shortanswer.apply(prediction, short, model.thresholds)
    progress.gave("score", lambda: steps.score(fused, prediction, model.thresholds, short))
    progress("claims")
    merged = [{**row, **extra} for row, extra in zip(rows, multicheck.explain(sample, sentences))]
    flagged = {(s.start, s.end) for s in prediction.sentences if s.score >= model.thresholds["sentence"]}
    fixes = [multicheck.fixes(s, row) if (s.start, s.end) in flagged else [] for s, row in zip(sentences, merged)]
    shares = contributions(sample, model, per_signal, prediction.score, False, False)
    progress.gave("claims", lambda: steps.claims(sample.answer, sentences, flagged, merged, fixes))
    progress("verdict")
    report = build_report(sample, sentences, prediction, merged, fixes, model.thresholds, model_version, contributions=shares)
    report = report.model_copy(update={"language": language})
    if short is not None:
        report = report.model_copy(update={"short_answer": ShortAnswerReport(probability=round(short, 4), model_version=shortanswer.version())})
    return _given_out(report, progress)


def suspect_words(answer: str, found: list[tuple[int, int, float]]) -> list[SuspectWord]:
    """The detector's words on their own (D-228). Its tokens may carry the space before them: the word starts after
    it. A mark without a letter or a digit (a lone full stop) is left out. On RAGTruth dev both raise the cross-fitted
    span F1 a little (0.5095 to 0.5114)."""
    words = []
    for a, b, p in found:
        text = answer[a:b]
        a, b = a + len(text) - len(text.lstrip()), b - len(text) + len(text.rstrip())
        if b > a and any(ch.isalnum() for ch in answer[a:b]):
            words.append(SuspectWord(start=a, end=b, text=answer[a:b], probability=p))
    return words


@_in_its_units
def analyze_persian(sample: Sample, language: LanguageReport, progress: Callable[[str], None] | None = None) -> Report:
    """The Persian check (D-230, persian.py) of a Persian answer over Persian sources: each sentence's risk is the
    highest probability the Persian detector gives one of its tokens, the answer's the highest of its sentences, and
    a flagged sentence's exact words are its tokens at the word line, which also mark the suspect words of every
    sentence. A number with the other sign than in its source sentence is found by a rule (mismatch.other_sign, D-407).
    Left out, because they read English only or were calibrated on it: the other English rules, HHEM, Fix-it, atomic
    claims, the citation, omission, conflict and blame checks, and the RAGTruth guarantee and triage."""
    progress = Steps.of(progress)
    sentences = split_sentences(sample.answer)
    if not sentences:
        raise ValueError(NO_WORDS)
    progress.plan(["persian", "verdict"])
    progress.given(sample, sentences)
    progress("persian")
    rows = [{"start": s.start, "end": s.end, **row} for s, row in zip(sentences, persian.rows(sample, sentences))]
    line = persian.thresholds()
    prediction = Prediction(
        id=sample.id, score=max(r["det_max"] for r in rows), sentences=[SentenceScore(start=r["start"], end=r["end"], score=r["det_max"]) for r in rows]
    )
    source_sentences = [s.text for d in sample.documents if d.source != "question" for s in split_sentences(d.text)]
    for s, row in zip(sentences, rows):  # the detector reads "5" for "-5" as the same word (D-407)
        found = mismatch.other_sign(s.text, source_sentences)
        if found.confirmed:
            row |= {"mis_confirmed": 1, "mis_kind": found.kind, "mis_spans": [[s.start + a, s.start + b] for a, b in found.spans], "mis_original": found.original,
                    "mis_replacement": found.replacement, "mis_evidence": found.evidence, "mis_detail": found.detail}
    prediction = apply_mismatch(prediction, rows)
    progress.gave("persian", lambda: steps.rows("persian", sample.answer, sentences, [{**row, "risk": s.score} for s, row in zip(prediction.sentences, rows)]))
    progress("verdict")
    thresholds = {"response": line["answer"], "sentence": line["answer"]}
    report = build_report(sample, sentences, prediction, rows, [mismatch.fixes(row) for row in rows], thresholds, persian.version())
    found = []
    for r in rows:
        tokens = [tuple(t) for t in r["det_tokens"]]
        found += [(a, b, round(max(p for x, y, p in tokens if a <= x and y <= b), 4)) for a, b in merged_tokens(tokens, line["word"])]
    report = report.model_copy(update={"language": language, "suspect_words": suspect_words(sample.answer, found)})
    return _given_out(report, progress)


def _lane(report: Report, policy: TriagePolicy) -> Report:
    lane = policy.lane(report.risk)
    reason = {
        "pass": f"risk below {policy.pass_below:.2f}: at most {policy.pass_error:.0%} of such answers are hallucinated ({policy.confidence:.0%} confidence)",
        "block": f"risk above {policy.block_from:.2f}: at most {policy.block_false_alarm:.0%} of grounded answers are blocked",
        "review": "risk between the pass and block lines: a person should check it",
    }[lane]
    return with_triage(report, lane, reason)


def _domain_lane(report: Report, profile: DomainProfile, risk: float) -> Report:
    """No pass lane on a domain profile: a few dozen labels cannot back one; blocking uses the domain's alarm line."""
    t = next((x for x in profile.thresholds if abs(x.alpha - BLOCK_FALSE_ALARM) < 1e-9), None)
    if t is not None and risk > t.alarm:
        return with_triage(report, "block", f"risk above this domain's alarm line {t.alarm:.2f}: at most {BLOCK_FALSE_ALARM:.0%} of its grounded answers are blocked")
    return with_triage(report, "review", f"domain profile {profile.name}: answers go to review unless blocked")


def heal(sample: Sample, model: FusionModel | EnsembleModel, strategy: dict | None = None, **options) -> Healing:
    """Correct the answer from its own report and check it again (heal.py); strategy goes to heal.heal, options to analyze."""
    return heal_answer(sample, lambda s: analyze(s, model, **options), **(strategy or {}))
