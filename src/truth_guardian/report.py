"""The report contract: what every interface (web app, API, batch file) receives for one checked answer.

Per claim (sentence): status, risk, error type, exact words, evidence, a plain-language explanation,
a suggested action, Fix-it replacements, the atomic claim that carries the error, cautions (overclaims, wrong
citations, a source sentence nearly repeated that says otherwise) and whether the sources disagree about it. Per answer: verdict, calibrated risk, who is to blame
(retriever, generator or conflicting sources), which key evidence it leaves out, conflicts between sources, the
conformal guarantee, the reliability card and warnings. "Insufficient evidence" and "contested" are kept apart from
"contradicted" and "unsupported", and an answer whose risk sits close to the decision threshold is reported as
"uncertain" instead of forcing a verdict.
"""

from collections.abc import Callable
from itertools import groupby
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from truth_guardian.citations import CitationCheck, cite
from truth_guardian.completeness import Completeness
from truth_guardian.conflicts import Conflict, _mentions, contested
from truth_guardian.conformal import Calibration
from truth_guardian.correct import Suggestion as FixSuggestion
from truth_guardian.correct import _source_index, _singular
from truth_guardian.diagnosis import MESSAGES, Blame, Diagnosis, without_source
from truth_guardian.evaluation import Prediction
from truth_guardian.evidence import GIVEN, MAX_GIVEN, Quote, given_sentences, holds, misquotes, quote_parts, quoted_from, same_words, undotted
from truth_guardian.explain import explain_sentence
from truth_guardian.guardian import Alert
from truth_guardian.language import script
from truth_guardian.schema import HallucinationType, Sample
from truth_guardian.text import Sentence, content_words

UNCERTAIN_BAND = 0.1
# D-387: no single sentence is the right one often enough (RAGTruth dev's conflicts: 37%), three are (77%).
MORE_EVIDENCE = 2
SPREAD_RISK_CONTRIBUTION = 0.05

Status = Literal["supported", "contradicted", "unsupported", "insufficient_evidence", "contested"]
Action = Literal["keep", "replace", "remove", "verify"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(_Strict):
    text: str
    document_id: str | None = None
    rests: bool | None = Field(default=None, description="False when this is only the closest sentence there is: among several documents, too few shared words to say the claim rests on this one; None when it was not found by its words (D-393)")
    given: bool | None = Field(default=None, description="whether the evidence given with the answer holds this sentence; None when none was given (D-387)")
    pages: list[int] = Field(default_factory=list, description="the pages of the PDF it stands on; none for text without pages (pages.py, D-396)")


class GivenPiece(_Strict):
    """One sentence of the evidence given with an answer, beside the sources (D-387): quoted, in a source word for word;
    cut, word for word but with words left out (D-403); supported, in other words; contested, another source says
    otherwise (D-403); changed, a source says otherwise; absent, in no source; unread, in a language no check compares
    with the sources."""

    text: str
    status: Literal["quoted", "cut", "supported", "contested", "changed", "absent", "unread"]
    source: Evidence | None = Field(default=None, description="what the source says there: for a quote, the whole sentences it is taken from")
    other: Evidence | None = Field(default=None, description="for a contested sentence, what the other source says")


class GivenReport(_Strict):
    """The evidence given with an answer. It is checked against the sources and never counts as one of them: an invented
    passage would make an invented answer look grounded. Only when no source was given does it stand in for them."""

    as_source: bool = False
    pieces: list[GivenPiece] = Field(default_factory=list)
    left: int = Field(default=0, description="sentences past the first MAX_GIVEN, which are not checked")


class Fix(_Strict):
    start: int
    end: int
    original: str
    replacement: str | None
    confidence: float


class CitationReport(_Strict):
    cited: list[int]
    supported: bool
    better_document: int | None = None


class ClaimReport(_Strict):
    start: int
    end: int
    text: str
    status: Status
    risk: float
    type: HallucinationType | None = None
    spans: list[tuple[int, int]] = Field(default_factory=list)
    focus: list[tuple[int, int]] = Field(default_factory=list)
    evidence: Evidence | None = None
    more_evidence: list[Evidence] = Field(default_factory=list, description="the next sentences the models read for this claim, closest first (D-387)")
    explanation: str
    action: Action
    fixes: list[Fix] = Field(default_factory=list)
    cautions: list[str] = Field(default_factory=list)
    citation: CitationReport | None = None
    contribution: float | None = None
    calculations: list[str] = Field(default_factory=list, description="calculations of the claim recomputed and borne out (calc.py), as formulas")
    kind: str | None = Field(default=None, description="the kind of error from P7 (errortype.py): evident or subtle conflict, evident or subtle baseless information")


class AgentStepReport(_Strict):
    step: int
    kind: str
    role: str | None = None
    suspicion: float
    reason: str
    unsupported: list[str] = Field(default_factory=list)
    tool_error: bool = False


class AgentAlert(_Strict):
    step: int
    level: Literal["warning", "stop"]
    reason: str


class AgentReport(_Strict):
    """Timeline of an agent trajectory: how suspicious each step is, where the hallucination most likely began,
    and where the live guardian would have warned or stopped the agent."""

    risk: float
    suspected_step: int | None
    steps: list[AgentStepReport]
    alerts: list[AgentAlert] = Field(default_factory=list)
    guardian_stop: int | None = None


class DiagnosisReport(_Strict):
    """Who is to blame: the retriever (sources miss the question) or the generator (answer departs from good sources)."""

    blame: Blame
    message: str
    relevance: float | None = None
    question_similarity: float | None = None
    question_coverage: float | None = None


class CompletenessReport(_Strict):
    """Key evidence for the question that the answer leaves out; dropped caveats are singled out."""

    score: float | None
    key_evidence: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    omitted_caveats: list[str] = Field(default_factory=list)


class ConflictReport(_Strict):
    first: str
    first_document: str
    second: str
    second_document: str
    first_value: str
    second_value: str
    first_pages: list[int] = Field(default_factory=list)
    second_pages: list[int] = Field(default_factory=list)


class GuaranteeReport(_Strict):
    """Split-conformal thresholds: flagging at `catch_threshold` misses at most alpha of hallucinated answers, flagging
    above `alarm_threshold` raises at most alpha false alarms, for answers like the calibration data."""

    alpha: float
    catch_threshold: float
    alarm_threshold: float
    flagged_with_catch_guarantee: bool
    flagged_with_alarm_guarantee: bool
    calibrated_on: str


class TriageReport(_Strict):
    """Which lane the answer goes to: out unchecked, to a person, or blocked, and why."""

    lane: Literal["pass", "review", "block"]
    reason: str


class DomainReport(_Strict):
    """The answer seen through a domain profile: the domain's own risk (recalibrated, and re-weighted when the profile
    has a ranking), the verdict line it is judged against, and the model's RAGTruth risk beside it."""

    name: str
    examples: int
    calibrated_risk: float
    model_risk: float | None = None
    decision: float | None = None


class Dimension(_Strict):
    name: str
    score: float | None
    note: str


class Card(_Strict):
    """Reliability card: a grade from the calibrated risk alone (none without a source, D-405), with the other dimensions shown beside it."""

    grade: Literal["A", "B", "C", "D", "F"] | None
    risk: float
    dimensions: list[Dimension]


class LanguageReport(_Strict):
    """Which check read the answer (language.py): the English engine, the multilingual check or the Persian check (D-230),
    and the languages told."""

    check: Literal["english", "multilingual", "persian"]
    answer: str | None
    sources: list[str | None] = Field(default_factory=list)
    guessed: bool = Field(default=False, description="too short to tell; taken as the checked language its script most likely is")
    measured: bool = Field(default=True, description="False for a language the multilingual check has no labelled data in")


class LeftOut(_Strict):
    """A document no check reads beside the answer, by its language: the answer was checked against the others (D-388)."""

    document_id: str
    origin: str | None = None
    language: str | None = None


class ShortAnswerReport(_Strict):
    """An answer of a few words with a question, decided by the short-answer check (D-232, P6): its probability that the
    answer does not answer the question by the sources; the report's risk is this, on the model's scale."""

    probability: float
    model_version: str
    unanswered: list[str] = Field(default_factory=list)  # the parts of the question it leaves out, when it answers another


class SuspectWord(_Strict):
    """Words the exact-word detector marks on its own, in any sentence (D-228); they do not change the verdict."""

    start: int
    end: int
    text: str
    probability: float


class Report(_Strict):
    id: str
    verdict: Literal["grounded", "hallucinated", "uncertain"]
    risk: float
    response_threshold: float
    sentence_threshold: float
    claims: list[ClaimReport]
    suspect_words: list[SuspectWord] = Field(default_factory=list)
    agent: AgentReport | None = None
    diagnosis: DiagnosisReport | None = None
    completeness: CompletenessReport | None = None
    conflicts: list[ConflictReport] = Field(default_factory=list)
    guarantee: GuaranteeReport | None = None
    domain: DomainReport | None = None
    triage: TriageReport | None = None
    card: Card | None = None
    cited_answer: str | None = None
    warnings: list[str] = Field(default_factory=list)
    model_version: str | None = None
    language: LanguageReport | None = None
    short_answer: ShortAnswerReport | None = None
    given: GivenReport | None = None
    left_out: list[LeftOut] = Field(default_factory=list)


_STATUS = {
    HallucinationType.CONTRADICTED: "contradicted",
    HallucinationType.NUMERIC_ENTITY_MISMATCH: "contradicted",
    HallucinationType.PARTIAL: "unsupported",
    HallucinationType.UNSUPPORTED: "unsupported",
    HallucinationType.WEAK_EVIDENCE: "insufficient_evidence",
    HallucinationType.AGENT_INTRODUCED: "unsupported",
    HallucinationType.OVERCLAIM: "unsupported",
}


# The content words a claim and the source sentence closest to it share before it is told to rest on that document, when
# there are several (D-393). On 300 RAGTruth dev answers beside a long file of another matter, 2 keeps 90% of the right
# sentences whose evidence is in their own source, and 6 of the 229 whose only match was in that file.
RESTS_ON = 2


def best_evidence(sample: Sample, sentence: Sentence) -> Evidence | None:
    """The source sentence closest to the claim (BM25 with plural folding over the sentences of every document, so
    scores from different documents are comparable), with the document it came from, and whether the claim rests on it:
    with several documents, RESTS_ON words they share, for one common word is found in any long file. A letter or a single
    figure is no word here: "3" and the "s" of home's are in any long file too."""
    sentences, bm25 = _source_index(tuple(d.text for d in sample.documents))
    if not sentences:
        return None
    owners = [d.id for d in sample.documents for _ in _source_index((d.text,))[0]]
    scores = bm25.scores(_singular(sentence.text))
    i = int(scores.argmax())
    if scores[i] <= 0:
        return None
    shared = {w for w in content_words(_singular(sentence.text)) & content_words(_singular(sentences[i])) if len(w) > 1}
    return Evidence(text=sentences[i], document_id=owners[i], rests=len(shared) >= RESTS_ON or len({d.origin or d.id for d in sample.documents}) == 1)


def _owner(sample: Sample, text: str) -> str | None:
    """The document a source sentence came from: the checks that find a changed detail give the sentence alone, and the
    page shows its source's number only with the document (D-385)."""
    plain = " ".join(text.split())
    return next((d.id for d in sample.documents if plain and plain in " ".join(d.text.split())), None)


def _cautions(row: dict, citation: CitationCheck | None) -> list[str]:
    cautions = []
    if row.get("near_confirmed") and row.get("near_evidence"):  # D-331: shown, the risk unchanged
        from truth_guardian.nearly import caution

        cautions.append(caution(row["near_evidence"]))
    if citation is not None and citation.wrong:
        cited = ", ".join(str(n) for n in citation.cited)
        cautions.append(f"cites document {cited}, but the passage that matches this claim is in document {citation.best_other}")
    return cautions


ALONE = "no source was given, so only the question was read beside this claim"


def claim_report(
    sample: Sample,
    sentence: Sentence,
    risk: float,
    threshold: float,
    row: dict,
    fixes: list[FixSuggestion],
    focus: list[tuple[int, int]] | None = None,
    side: tuple[Conflict, str] | None = None,
    citation: CitationCheck | None = None,
    contribution: float | None = None,
) -> ClaimReport:
    """focus: the claim spans that carry the error, kept only when narrower than the whole sentence; side: the source
    conflict this claim takes a side in and the document it follows; citation: the check of its cited documents;
    contribution: how much the answer's risk falls without this claim."""
    extras = {
        "contribution": contribution,
        "calculations": list(row.get("calc_verified_detail", [])),
        "cautions": _cautions(row, citation),
        "citation": CitationReport(cited=citation.cited, supported=not citation.wrong, better_document=citation.best_other if citation.wrong else None) if citation else None,
    }
    if side is not None:
        conflict, document = side
        followed = conflict.first if document == conflict.first_document else conflict.second
        explanation = f'the sources disagree: {conflict.first_document} says "{conflict.first_value}", {conflict.second_document} says "{conflict.second_value}"; the answer follows {document}'
        return ClaimReport(
            start=sentence.start, end=sentence.end, text=sentence.text, status="contested", risk=risk,
            evidence=Evidence(text=followed, document_id=document), explanation=explanation, action="verify", **extras,
        )
    if row.get("pol_confirmed") and row.get("pol_evidence"):
        evidence = Evidence(text=row["pol_evidence"])
    elif row.get("shift_overrides") and row.get("shift_evidence"):
        evidence = Evidence(text=row["shift_evidence"])
    elif row.get("val_confirmed") and row.get("val_evidence"):
        evidence = Evidence(text=row["val_evidence"])
    elif row.get("calc_wrong") and row.get("calc_evidence"):
        evidence = Evidence(text=row["calc_evidence"])
    elif row.get("mis_confirmed") and row.get("mis_evidence"):  # the source sentence whose detail it changed (D-342)
        evidence = Evidence(text=row["mis_evidence"])
    elif row.get("near_confirmed") and row.get("near_evidence"):  # the source sentence it nearly repeats (D-331)
        evidence = Evidence(text=row["near_evidence"])
    elif row.get("differs"):  # the source sentence that says it with another number or name (D-387)
        evidence = Evidence(text=row["differs"])
    elif row.get("m_evidence"):  # the multilingual check's closest passage: word matching fails across languages
        evidence = Evidence(text=row["m_evidence"])
    else:
        evidence = best_evidence(sample, sentence)
    if evidence is not None and evidence.document_id is None:
        evidence = evidence.model_copy(update={"document_id": _owner(sample, evidence.text)})
    others = [text for text in row.get("read", []) if evidence is not None and text != evidence.text]
    extras["more_evidence"] = [Evidence(text=text, document_id=_owner(sample, text)) for text in others[:MORE_EVIDENCE]]
    if risk < threshold and not row.get("pol_confirmed"):
        return ClaimReport(start=sentence.start, end=sentence.end, text=sentence.text, status="supported", risk=risk, evidence=evidence, explanation="the sources support this claim", action="keep", **extras)
    explanation = explain_sentence(row, sentence.start, sentence.end)
    if explanation.spans == [(sentence.start, sentence.end)] and row.get("det_tokens"):
        from truth_guardian.detector import merged, word_threshold

        # The Persian check gives its own word line with its tokens (D-230); the English detector's is read from its folder.
        words = merged([tuple(t) for t in row["det_tokens"]], row["det_threshold"] if "det_threshold" in row else word_threshold())
        explanation = explanation._replace(spans=words or explanation.spans)
    status: Status = _STATUS[explanation.type]
    if explanation.type is HallucinationType.NUMERIC_ENTITY_MISMATCH and row.get("differs") == "":
        status = "unsupported"  # no source sentence says it otherwise: the number or name is only absent (D-387)
    replacements = [Fix(start=f.start, end=f.end, original=f.original, replacement=f.replacement, confidence=f.confidence) for f in fixes]
    if any(f.replacement for f in replacements):
        action: Action = "replace"
    elif status == "insufficient_evidence" or status == "contradicted":
        action = "verify"
    else:
        action = "remove"
    if row.get("p7_kind") is not None:
        from truth_guardian import errortype

        extras["kind"] = errortype.label(row["p7_kind"])
    return ClaimReport(
        start=sentence.start, end=sentence.end, text=sentence.text, status=status, risk=risk,
        type=explanation.type, spans=explanation.spans, evidence=evidence,
        focus=[f for f in focus or [] if f != (sentence.start, sentence.end)],
        explanation=explanation.reason, action=action, fixes=replacements, **extras,
    )


def verdict(risk: float, threshold: float, claims: list[ClaimReport]) -> Literal["grounded", "hallucinated", "uncertain"]:
    # A number or name that is in no source settles it as a contradiction does, whatever the claim is called (D-387).
    if any(c.status == "contradicted" or c.type is HallucinationType.NUMERIC_ENTITY_MISMATCH for c in claims) and risk >= threshold:
        return "hallucinated"
    if abs(risk - threshold) < UNCERTAIN_BAND:
        return "uncertain"
    flagged = [c for c in claims if c.status != "supported"]
    if flagged and all(c.status in ("insufficient_evidence", "contested") for c in flagged):
        return "uncertain"
    return "hallucinated" if risk >= threshold else "grounded"


def agent_report(sample: Sample, traces: list, probabilities, risk: float, alerts: list[Alert] = ()) -> AgentReport:
    """traces and probabilities come from LearnedTracer.analyse, in step order; alerts from guardian.replay."""
    steps = [
        AgentStepReport(
            step=t.step, kind=s.kind, role=s.role, suspicion=float(p), reason=t.reason(),
            unsupported=sorted({a.text for a in t.unsupported})[:5], tool_error=t.tool_error,
        )
        for s, t, p in zip(sample.agent_log or [], traces, probabilities)
    ]
    suspected = max(steps, key=lambda s: (s.suspicion, -s.step)).step if steps else None
    stop = next((a.step for a in alerts if a.level == "stop"), None)
    return AgentReport(
        risk=risk, suspected_step=suspected, steps=steps,
        alerts=[AgentAlert(step=a.step, level=a.level, reason=a.reason) for a in alerts], guardian_stop=stop,
    )


def completeness_report(c: Completeness) -> CompletenessReport | None:
    if c.score is None and not c.key_evidence:
        return None
    return CompletenessReport(score=c.score, key_evidence=c.key_evidence, missing=c.missing, omitted_caveats=c.omitted_caveats)


def with_diagnosis(report: Report, d: Diagnosis) -> Report:
    """Diagnosis needs the verdict, so it is attached after the report is built; doubtful sources also become a warning.
    When every flagged claim is contested, the sources themselves are to blame."""
    flagged = [c for c in report.claims if c.status != "supported"]
    if flagged and all(c.status == "contested" for c in flagged):
        d = d._replace(blame="conflicting_sources", message=MESSAGES["conflicting_sources"])
    diagnosis = DiagnosisReport(
        blame=d.blame, message=d.message, relevance=d.relevance, question_similarity=d.question_similarity, question_coverage=d.question_coverage,
    )
    warnings = report.warnings + ([d.message] if d.blame in ("retrieval", "weak_sources") else [])
    return report.model_copy(update={"diagnosis": diagnosis, "warnings": warnings})


def with_guarantee(report: Report, calibration: Calibration, alpha: float, task: str | None = None, risk: float | None = None) -> Report:
    """risk: the score the calibration's thresholds were set on, when it is not the model's (a domain profile's)."""
    t = calibration.get(alpha, task)
    risk = report.risk if risk is None else risk
    guarantee = GuaranteeReport(
        alpha=alpha, catch_threshold=t.catch, alarm_threshold=t.alarm,
        flagged_with_catch_guarantee=risk >= t.catch, flagged_with_alarm_guarantee=risk > t.alarm,
        calibrated_on=f"{calibration.data} ({t.hallucinated} hallucinated, {t.grounded} grounded answers)",
    )
    return report.model_copy(update={"guarantee": guarantee})


def with_triage(report: Report, lane: str, reason: str) -> Report:
    return report.model_copy(update={"triage": TriageReport(lane=lane, reason=reason)})


def cited_answer(sample: Sample, claims: list[ClaimReport]) -> str | None:
    """The answer with [n] after each supported claim that rests on a document, n being its position."""
    numbers = {d.id: i for i, d in enumerate(sample.documents, 1)}
    marks = [(c.start, c.end, numbers.get(c.evidence.document_id)) for c in claims if c.status == "supported" and c.evidence and c.evidence.rests is not False]
    return cite(sample.answer, marks) if any(n for _, _, n in marks) else None


def build_report(
    sample: Sample,
    sentences: list[Sentence],
    prediction: Prediction,
    rows: list[dict],
    fixes: list[list[FixSuggestion]],
    thresholds: dict[str, float],
    model_version: str | None = None,
    agent: AgentReport | None = None,
    focus: list[list[tuple[int, int]]] | None = None,
    completeness: CompletenessReport | None = None,
    conflicts: list[Conflict] = (),
    sides: list[tuple[Conflict, str] | None] | None = None,
    citations: list[CitationCheck | None] | None = None,
    contributions: list[float | None] | None = None,
) -> Report:
    """rows[i] merges every signal's output for sentence i; fixes[i] are its Fix-it suggestions; focus[i] its error
    claims; sides[i] the source conflict it takes a side in; citations[i] the check of the documents it cites;
    contributions[i] how much the answer's risk falls without it."""
    sentence_scores = {(s.start, s.end): s.score for s in prediction.sentences}
    empty = [None for _ in sentences]
    claims = [
        claim_report(sample, s, sentence_scores.get((s.start, s.end), 0.0), thresholds["sentence"], row, fix, f, side, citation, contribution)
        for s, row, fix, f, side, citation, contribution in zip(
            sentences, rows, fixes, focus or [[] for _ in sentences], sides or empty, citations or empty, contributions or empty
        )
    ]
    alone = without_source(sample)
    if alone:  # the question stands where the sources would: nothing is then supported, or denied, by a source (D-403)
        claims = [c if row.get("calc_wrong") else c.model_copy(update={"explanation": ALONE}) for c, row in zip(claims, rows)]
    warnings = [MESSAGES["no_sources"]] if alone else []
    if not warnings and claims and all(c.evidence is None for c in claims):
        warnings.append("the sources share almost no words with the answer; they may not be about this question")
    for caveat in (completeness.omitted_caveats if completeness else [])[:2]:
        warnings.append(f'the answer leaves out a condition stated in the sources: "{caveat}"')
    answer_verdict = verdict(prediction.score, thresholds["response"], claims)
    carriers = [c for c in claims if (c.contribution or 0.0) >= SPREAD_RISK_CONTRIBUTION]
    if answer_verdict != "grounded" and carriers and all(c.status == "supported" for c in claims):
        top = max(carriers, key=lambda c: c.contribution)
        warnings.append(f'no single claim is flagged; the answer\'s risk comes mostly from "{top.text[:80]}" (+{top.contribution:.2f})')
    return Report(
        id=sample.id,
        verdict=answer_verdict,
        risk=prediction.score,
        response_threshold=thresholds["response"],
        sentence_threshold=thresholds["sentence"],
        claims=claims,
        agent=agent,
        completeness=completeness,
        conflicts=[
            ConflictReport(first=c.first, first_document=c.first_document, second=c.second, second_document=c.second_document, first_value=c.first_value, second_value=c.second_value)
            for c in conflicts
        ],
        cited_answer=None if alone else cited_answer(sample, claims),
        diagnosis=DiagnosisReport(blame="no_sources", message=MESSAGES["no_sources"]) if alone else None,
        warnings=warnings,
        model_version=model_version,
    )


ABOUT_IT = 0.6  # the share of a given sentence's words a source sentence holds when it is the one that was changed


def given_report(sample: Sample, check: Callable[[Sample], Report | None]) -> GivenReport | None:
    """The evidence given with the answer, beside the sources (D-387). A sentence that stands in a source word for word needs
    no model; the others are read as an answer is, by check (the whole Guardian; None when no check reads their language),
    and so is a quote whose dots leave words out (D-403).
    The question is left out: evidence need not answer it (TG6 would judge a short sentence by that), nor is it a source."""
    if not sample.evidence:
        return None
    if any(d.source == GIVEN for d in sample.documents):
        return GivenReport(as_source=True)
    sample = sample.model_copy(update={"question": None, "documents": [d for d in sample.documents if d.source != "question"]})
    found = given_sentences(sample.evidence)
    texts = found[:MAX_GIVEN]
    quotes = [quoted_from(text, sample) for text in texts]
    groups: dict[str | None, list[tuple[str, str]]] = {}  # by script: one English line must not leave the Persian ones beside it unread
    for text, quote in zip(texts, quotes):
        if quote is None or quote.cut:
            groups.setdefault(script(text)[0], []).append((text, text if quote is None else undotted(text)))
    read: dict[str, list[ClaimReport]] = {}
    conflicts: list[ConflictReport] = []  # the evidence's own check finds them also when the answer's looks for none
    for letters, lines in groups.items():
        report = check(sample.model_copy(update={"id": f"{sample.id}-evidence", "answer": "\n".join(line for _, line in lines), "evidence": None, "agent_log": None, "labels": None}))
        if report and report.language and report.language.check == "persian" and letters != "Arabic":
            report = None  # a few words in another language over Persian sources are taken as Persian, which they are not
        conflicts += report.conflicts if report else []
        at = 0
        for text, line in lines:
            read[text] = [c for c in report.claims if c.start < at + len(line) and c.end > at] if report else []
            at += len(line) + 1
    pieces = [_given_piece(text, read[text]) if quote is None else _quoted_piece(text, quote, sample, read.get(text, [])) for text, quote in zip(texts, quotes)]
    pieces = [_in_dispute(p, conflicts) for p in pieces]
    return GivenReport(pieces=pieces, left=len(found) - len(texts)) if pieces else None


def _worst(claims: list[ClaimReport]) -> ClaimReport:
    """The claim a given sentence is told by: a flagged one first, then one the sources disagree about."""
    return max(claims, key=lambda c: (c.status not in ("supported", "contested"), c.status == "contested", c.risk))


def _quoted_piece(text: str, quote: Quote, sample: Sample, claims: list[ClaimReport]) -> GivenPiece:
    """A sentence that stands in a source, with the whole of what the source says there. Of one with words left out the
    claims tell whether what is left says otherwise; it is never absent, since its words do stand there."""
    changed = quote.cut and claims and _worst(claims).status == "contradicted"
    status = "changed" if changed else "cut" if quote.cut else "quoted"
    return GivenPiece(text=text, status=status, source=Evidence(text=quote.text, document_id=sample.documents[quote.document].id))


def _given_piece(text: str, claims: list[ClaimReport]) -> GivenPiece:
    if not claims:
        return GivenPiece(text=text, status="unread")
    worst = _worst(claims)
    if worst.evidence is None:
        return GivenPiece(text=text, status="absent")  # no sentence of a source to show for it
    if worst.status in ("supported", "contested"):
        misquoted = misquotes(worst.text, worst.evidence.text)
        return GivenPiece(text=text, status="changed" if misquoted else worst.status, source=worst.evidence)
    words = content_words(worst.text)
    near = bool(words) and len(words & content_words(worst.evidence.text)) / len(words) >= ABOUT_IT
    if worst.status == "contradicted" or near:
        return GivenPiece(text=text, status="changed", source=worst.evidence)
    return GivenPiece(text=text, status="absent")


def _in_dispute(piece: GivenPiece, conflicts: list[ConflictReport]) -> GivenPiece:
    """The piece with the other side beside it when the source sentence it rests on is one that another source denies, and
    it states that value: a quote, too, is then not settled (D-403). Another fact with the same number is not in dispute."""
    if piece.status not in ("quoted", "cut", "supported", "contested") or piece.source is None or piece.other:
        return piece
    # What a quote says of the value is told by its own part that names it: its source sentences may say more.
    parts = quote_parts(piece.text) if piece.status in ("quoted", "cut") else [piece.source.text]
    for c in conflicts:
        taken = contested(Sentence(0, len(piece.text), piece.text), [c])
        for own, document, value, other, elsewhere in ((c.first, c.first_document, c.first_value, c.second, c.second_document), (c.second, c.second_document, c.second_value, c.first, c.first_document)):
            if taken and taken[1] == document == piece.source.document_id and any(_mentions(x, value) and same_words(own, x) and not holds(other, x) for x in parts):
                return piece.model_copy(update={"status": "contested", "other": Evidence(text=other, document_id=elsewhere)})
    return piece


def with_given(report: Report, given: GivenReport | None) -> Report:
    """The report with its given evidence, and each sentence shown for a claim marked as in that evidence or not. The risk
    and the verdict stay: they rest on the sources. The sources' own disagreements, found for the answer, are told of the
    evidence as well."""
    if given is None or given.as_source:
        return report.model_copy(update={"given": given})
    given = given.model_copy(update={"pieces": [_in_dispute(p, report.conflicts) for p in given.pieces]})
    # A sentence of the evidence, or several that follow one another, may hold the one shown; so does a sentence in other
    # words that rests on it. A quote with words left out never does.
    whole = lambda p: p.status in ("quoted", "supported") or p.status == "contested" and (undotted(p.text) == " ".join(p.text.split()) or holds(p.source.text, p.text))
    runs = [list(pieces) for said, pieces in groupby(given.pieces, whole) if said]
    texts = [" ".join(p.text for p in run) for run in runs]
    rests = [p.source.text for run in runs for p in run if p.source and not holds(p.source.text, p.text)]
    mark = lambda e: e.model_copy(update={"given": any(holds(x, e.text) for x in (*texts, *rests))})
    claims = [
        c.model_copy(update={"evidence": mark(c.evidence) if c.evidence else None, "more_evidence": [mark(e) for e in c.more_evidence]})
        for c in report.claims
    ]
    return report.model_copy(update={"given": given, "claims": claims})
