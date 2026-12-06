"""An answer from the local model's own memory, for a task no document and no encyclopedia article holds (the
offline agent's no-source path, in the style of SelfCheckGPT; the owner's word, 2026-12-06).

It is offered only under the lenient policy ("the agent may use its own knowledge"): the strict one says every fact
must come from a tool. The model answers once as it always does (temperature 0) and then twice more with sampling;
TG3 (models.p3_risk, "is this sentence unsupported by its evidence?") reads each sentence of the first answer against
each other answer. A model that knows a fact tends to say it the same way each time, and one that makes it up tends
not to, so sentences the other answers do not bear out are likely invented. Nothing here was checked against a
source: such an answer never gets the status "checked", only a label that it came from the model's memory.
"""

import time
from collections.abc import Callable, Sequence

from pydantic import BaseModel, Field

from truth_guardian.rag.answer import NO_ANSWER
from truth_guardian.text import split_sentences

SAMPLES = 2  # answers drawn besides the first
TEMPERATURE = 0.8
AGREE_BELOW = 0.5  # TG3's mean risk under which the answers count as agreeing
MAX_SENTENCES = 5
SYSTEM = (
    "No document or encyclopedia article holds the answer to this task, so answer from what you know, in at most three "
    f"short sentences of plain facts. If you do not know, reply exactly {NO_ANSWER}."
)
NOTE = "no document or encyclopedia article holds this, so the local model answered from its own memory; nothing in it was checked against a source"


class Sentence(BaseModel):
    text: str
    risk: float | None = None  # TG3's mean risk against the other answers


class Unsourced(BaseModel):
    text: str  # empty when the model does not know either
    samples: list[str] = Field(default_factory=list)  # the other answers
    sentences: list[Sentence] = Field(default_factory=list)
    risk: float | None = None  # the mean over the sentences; None when TG3 is not here or there was nothing to compare
    agree: bool | None = None
    seconds: float = 0.0


def _score() -> Callable[[list[tuple[str, str]]], Sequence[float]] | None:
    from truth_guardian import models

    return models.p3_risk if models.p3_available() else None


def remember(task: str, generator, language_name: str | None = None, score=None, stage: Callable[[str], None] | None = None) -> Unsourced:
    """The model's own answer to the task, its other answers, and how far TG3 finds them agreeing. score: (evidence,
    sentence) pairs to risks; TG3 when it is on this computer."""
    started = time.perf_counter()
    if stage:
        stage("memory")
    system = f"{SYSTEM} Write in {language_name}." if language_name else SYSTEM
    ask = [{"role": "user", "content": task}]
    first = generator.write(system, ask).text.strip()
    if not first or NO_ANSWER in first:
        return Unsourced(text="", seconds=round(time.perf_counter() - started, 2))
    samples = []
    for seed in range(1, SAMPLES + 1):
        said = generator.write(system, ask, temperature=TEMPERATURE, seed=seed).text.strip()
        if said and NO_ANSWER not in said:
            samples.append(said)
    sentences = [s.text.strip() for s in split_sentences(first) if s.text.strip()][:MAX_SENTENCES]
    score = score if score is not None else _score()
    if score is None or not samples:
        return Unsourced(text=first, samples=samples, sentences=[Sentence(text=s) for s in sentences], seconds=round(time.perf_counter() - started, 2))
    if stage:
        stage("agreement")
    pairs = [(sample, sentence) for sentence in sentences for sample in samples]
    risks = [float(r) for r in score(pairs)]
    per = [sum(risks[i * len(samples) : (i + 1) * len(samples)]) / len(samples) for i in range(len(sentences))]
    mean = sum(per) / len(per) if per else None
    return Unsourced(
        text=first,
        samples=samples,
        sentences=[Sentence(text=s, risk=round(r, 3)) for s, r in zip(sentences, per)],
        risk=None if mean is None else round(mean, 3),
        agree=None if mean is None else mean < AGREE_BELOW,
        seconds=round(time.perf_counter() - started, 2),
    )
