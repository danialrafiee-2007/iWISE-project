"""A sentence that nearly repeats a source sentence with a word or two changed, which the source contradicts (D-331).

The Liar (C3) lies by changing a word or two of a sentence the sources hold: "warm" to "cold", "install" to "uninstall",
"350" to "360", "Boston" to "Maine", "prevent" to "cause". The polarity check (polarity.py) only proposes such a pair
when WordNet knows the two words as antonyms, which it does not for most of these, and the fusion model reads the
changed sentence as close to its source. Here the rule proposes any small difference and NLI decides: the answer
sentence shares at least MIN_SHARED of its content words with one source sentence, has at most MAX_NEW words the source
sentence lacks, and NLI finds the source sentence contradicting it with at least CONFIRM. Two kinds of noise are taken
out first: list markers and passage references ("* ", "4  ", "Step 1:", "(Passage 2)", "[1]"), which NLI read as a
difference, and a pairing with the wrong one of several similar source sentences: when another source sentence holds
every word the answer adds, the answer may follow that one, and nothing is said ("blanch for 2 minutes" in a second
recipe, "tighten the screws" in a later step).

A finding is a caution on the claim, with the source sentence beside it; the answer's risk is not changed. On RAGTruth
dev the rule flags as many answers people marked grounded as hallucinated (natural errors are rarely a source sentence
with a word changed), so raising the risk would cost the verdict there; as a caution it shows what it finds and costs
nothing. Settings from the confirmed Liar lies (training/LIAR_REVIEW_FA.md) and RAGTruth dev.
"""

import re
from typing import NamedTuple

from truth_guardian import models
from truth_guardian.correct import _singular
from truth_guardian.polarity import _index, _is_negation
from truth_guardian.schema import Sample
from truth_guardian.text import Sentence, content_words

MIN_SHARED = 0.6  # the share of the answer sentence's content words its source sentence has
MAX_NEW = 3  # the most content words the answer sentence has that its source sentence lacks
MIN_WORDS = 3  # shorter sentences say too little to compare
MAX_LENGTH_RATIO = 2.5  # a source sentence much longer than the answer sentence is not a restatement of it
CANDIDATES = 3  # the source sentences, by BM25, tried as the one restated
CONFIRM = 0.9  # NLI's contradiction probability that confirms a finding
# A list marker: a bullet, "3." or "2)", a number before two spaces ("4  Secure"), one digit before a capital ("1 Cooked
# squash"), "Step 1:"; not "12 eggs", whose number is the claim.
_MARKER = re.compile(r"^\s*(?:[*•·\-–—]+|\d{1,2}[.)](?=\s)|\d{1,2}(?=\s{2,})|\d(?=\s+[A-Z])|[Ss]tep\s*\d+\s*[:.)-]?)\s*")
_REFERENCE = re.compile(r"\s*\((?:passages?|sources?|documents?|docs?)\s*\d[^)]*\)|\s*\[\d+(?:\s*[,-]\s*\d+)*\]", re.IGNORECASE)


class NearlyCheck(NamedTuple):
    candidate: bool
    evidence: str  # the source sentence nearly repeated, as the source writes it
    contradiction: float | None = None

    @property
    def confirmed(self) -> bool:
        return self.candidate and (self.contradiction or 0.0) >= CONFIRM


def plain(text: str) -> str:
    """Without list markers and passage references, which differ between an answer and its sources but say nothing."""
    previous = None
    while previous != text:
        previous, text = text, _MARKER.sub("", text, count=1)
    return _REFERENCE.sub("", text).strip()


def _words(text: str) -> set[str]:
    return {w for w in content_words(plain(text)) if not _is_negation(w)}


def check_sentence(sentence: Sentence, source_texts: tuple[str, ...]) -> NearlyCheck:
    sources, bm25 = _index(source_texts)
    words = _words(sentence.text)
    if not sources or len(words) < MIN_WORDS:
        return NearlyCheck(False, "")
    scores = bm25.scores(_singular(plain(sentence.text)))
    ranked = sorted(range(len(sources)), key=lambda i: -scores[i])[:CANDIDATES]
    for i in ranked:
        if scores[i] <= 0:
            continue
        own = _words(sources[i])
        new = words - own
        if len(words & own) < MIN_SHARED * len(words) or len(new) > MAX_NEW or len(own) > MAX_LENGTH_RATIO * len(words):
            continue
        if new and any(new <= _words(other) for j, other in enumerate(sources) if j != i):
            return NearlyCheck(False, "")  # another source sentence holds what the answer adds
        return NearlyCheck(True, sources[i])
    return NearlyCheck(False, "")


def check_sample(sample: Sample, sentences: list[Sentence], classify=models.nli_probabilities) -> list[NearlyCheck]:
    """Candidates are confirmed with one NLI call on the (source sentence, answer sentence) pairs, both plain."""
    texts = tuple(d.text for d in sample.documents if d.source != "question")
    checks = [check_sentence(s, texts) for s in sentences]
    pending = [i for i, c in enumerate(checks) if c.candidate]
    if pending:
        probs = classify([(plain(checks[i].evidence), plain(sentences[i].text)) for i in pending])
        for i, row in zip(pending, probs):
            checks[i] = checks[i]._replace(contradiction=float(row[models.NLI_LABELS.index("contradiction")]))
    return checks


def caution(evidence: str) -> str:
    return f'a source sentence it nearly repeats says otherwise: "{evidence}"'

