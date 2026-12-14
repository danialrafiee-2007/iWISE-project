"""Fix-it suggestions: for a number, time or name that the sources do not contain, propose what the sources say.

No language model is involved: the closest source sentence is found with BM25 (ignoring the wrong item),
and the replacement is the same kind of item there (a number with matching context, or an entity with
the same NER label). Unspecified attributes get a "remove" suggestion with the source line as evidence.

A number is proposed only when its sentence speaks of the same thing (D-401): a word beside it is the claim's too, what is
counted and what the sentence is about are not another of their kind ("a ticket for children" for "a ticket for adults",
"40 rooms" for "55 employees"), and the sources do not give several numbers there with nothing to choose by. A name is
proposed only when the source says it of the claim's own subject (D-407, subject.py).
"""

import difflib
import re
from functools import lru_cache
from typing import NamedTuple

from truth_guardian.retrieval import Bm25
from truth_guardian.schema import Sample
from truth_guardian.subject import of_another, of_the_same
from truth_guardian.symbolic import NULL_VALUE, Atom, _ner, _numbers_in, check_sample, normalize_number
from truth_guardian.text import Sentence, content_words, split_sentences

CANDIDATE_SENTENCES = 3
SURE = 0.7  # how sure of a number to propose it for one the sources do have, elsewhere
LIKELY = 0.6  # the same for one they do not have: under it no word beside the two numbers is the same, and it is a guess
AS_CLOSE = 0.1  # share of the claim's words by which one source sentence must stand out from another that gives another number
_WORD = re.compile(r"\w+")


class Suggestion(NamedTuple):
    start: int
    end: int
    original: str
    replacement: str | None
    evidence: str
    kind: str
    confidence: float


def _fold(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _singular(text: str) -> str:
    """Light plural folding for matching only ("Fridays" finds "Friday"); the shared retrieval is left unchanged."""
    return " ".join(_fold(w) for w in _WORD.findall(text.lower()))


@lru_cache(maxsize=256)
def _source_index(texts: tuple[str, ...]) -> tuple[list[str], Bm25]:
    sentences = [s.text for t in texts for s in split_sentences(t)]
    return sentences, Bm25([_singular(s) for s in sentences])


def _neighbours(text: str, start: int, end: int) -> tuple[str, str]:
    before = _WORD.findall(text[:start].lower())
    after = _WORD.findall(text[end:].lower())
    return (before[-1] if before else "", after[0] if after else "")


def _number_kind(text: str, next_word: str = "") -> str:
    if ":" in text or next_word in {"am", "pm"}:
        return "time"
    plain = text.replace(",", "")
    if "." in plain:
        return "decimal"
    if len(plain) == 4 and 1000 <= int(plain) <= 2100:
        return "year"
    return "integer"


def _format_like(original: str, value: str) -> str:
    """Keep the answer's style: "10 PM" against a source "21:0" becomes "9", "9:30" stays 12-hour."""
    if ":" not in value or not value.replace(":", "").isdigit() or value.count(":") != 1:
        return value
    hour, minute = (int(p) for p in value.split(":"))
    original_hour = int(original.split(":")[0]) if ":" in original else int(original.replace(",", "").split(".")[0])
    if original_hour <= 12 < hour:
        hour -= 12
    if ":" not in original and minute == 0:
        return str(hour)
    return f"{hour}:{minute:02d}"


_RANGE_END_WORDS = {"to", "until", "till"}
_CLOSING_WORDS = {"close", "closes", "closing", "closed", "until", "till", "ends", "end"}
_OPENING_WORDS = {"open", "opens", "opening", "from", "starts", "start"}


def _range_role(sentence_text: str, previous_word: str) -> str:
    """Whether a number in the answer refers to the start or the end of a range ("8:0-21:0")."""
    if previous_word == "from":
        return "start"
    if previous_word in _RANGE_END_WORDS:
        return "end"
    words = set(_WORD.findall(sentence_text.lower()))
    if words & _CLOSING_WORDS and not words & {"open", "opens", "opening"}:
        return "end"
    if words & _OPENING_WORDS:
        return "start"
    return ""


def _range_position(text: str, start: int, end: int) -> str:
    if text[end : end + 1] == "-":
        return "start"
    if start > 0 and text[start - 1] == "-":
        return "end"
    return ""


def _closest_number(atom: Atom, sentence_text: str, candidates: list[str]) -> tuple[re.Match, str, float] | None:
    """atom offsets are relative to sentence_text."""
    context = _neighbours(sentence_text, atom.start, atom.end)
    kind = _number_kind(atom.text, context[1])
    role = _range_role(sentence_text, context[0])
    answer_forms = {f for m in _numbers_in(sentence_text) for f in normalize_number(m.group())}
    best = None
    for rank, sentence in enumerate(candidates):
        for m in _numbers_in(sentence):
            if normalize_number(m.group()) & answer_forms or _number_kind(m.group(), _neighbours(sentence, m.start(), m.end())[1]) != kind:
                continue
            before, after = _neighbours(sentence, m.start(), m.end())
            score = (before == context[0] and before != "") + (after == context[1] and after != "") - 0.25 * rank
            score += bool(role) and role == _range_position(sentence, m.start(), m.end())
            if best is None or score > best[2]:
                best = (m, sentence, score)
    return best and (best[0], best[1], max(0.3, min(1.0, 0.5 + 0.25 * best[2])))


def _best_number(atom: Atom, sentence_text: str, candidates: list[str]) -> tuple[str, str, float] | None:
    found = _closest_number(atom, sentence_text, candidates)
    return found and (_format_like(atom.text, found[0].group()), *found[1:])


def _words(text: str) -> set[str]:
    return {w for w in content_words(_singular(text)) if not any(c.isdigit() for c in w)}


@lru_cache(maxsize=20_000)
def _meanings(word: str) -> tuple:
    from truth_guardian.polarity import _wordnet

    return () if any(c.isdigit() for c in word) else tuple(_wordnet().synsets(word, "n"))


@lru_cache(maxsize=20_000)
def _broader(word: str) -> frozenset:
    return frozenset(head for meaning in _meanings(word) for path in meaning.hypernym_paths() for head in path)


def _same_thing(a: str, b: str) -> bool:
    """One word, one meaning, or one a broader word for the other: "minutes" and "min", "kid" and "child", "employees" and "workers"."""
    return a.startswith(b) or b.startswith(a) or bool(_broader(a) & set(_meanings(b)) or _broader(b) & set(_meanings(a)))


@lru_cache(maxsize=20_000)
def _another_of_its_kind(a: str, b: str) -> bool:
    """Opposites ("north" and "south"), or two members of one near family ("adults" and "children", "bus" and "train")."""
    from truth_guardian.polarity import antonyms

    if _same_thing(a, b):
        return False
    if b in antonyms(a) or a in antonyms(b):
        return True
    for x in _meanings(a)[:2]:
        for y in _meanings(b)[:2]:
            for head in x.lowest_common_hypernyms(y):
                apart = (x.shortest_path_distance(head) or 0) + (y.shortest_path_distance(head) or 0)
                if apart <= (4 if head.min_depth() >= 5 else 3) and head.min_depth() >= 3:
                    return True
    return False


@lru_cache(maxsize=20_000)
def _mostly_a_noun(word: str) -> bool:
    from truth_guardian.polarity import _wordnet, lemmas

    used = {True: 0, False: 0}
    for meaning in _wordnet().synsets(word):
        used[meaning.pos() == "n"] += sum(lemma.count() for lemma in meaning.lemmas() if lemma.name().lower() in lemmas(word))
    return bool(_meanings(word)) and used[True] >= used[False]


def _of_another_subject(text: str, atom: Atom, source: str, m: re.Match) -> bool:
    """Whether the number m of a source sentence belongs to something else than the claim's: another thing is counted, or
    in one place the two sentences name two members of one kind, or two things at all when they say the same otherwise."""
    (before, after), (its_before, its_after) = _neighbours(text, atom.start, atom.end), _neighbours(source, m.start(), m.end())
    counted, its_counted = (_singular(w) if len(w) > 2 and content_words(w) else "" for w in (after, its_after))  # no "F" of 350°F
    if before == its_before and _meanings(counted) and _meanings(its_counted) and not _same_thing(counted, its_counted):
        return True
    said, its_said = _WORD.findall(text.lower()), _WORD.findall(source.lower())
    claim, its = [_fold(w) for w in said], [_fold(w) for w in its_said]
    alike = len(_words(text) - _words(source)) == len(_words(source) - _words(text)) == 1
    for what, a, b, c, d in difflib.SequenceMatcher(None, claim, its, autojunk=False).get_opcodes():
        if what == "replace" and b - a == d - c == 1 and claim[a] not in its and its[c] not in claim:
            one, other = said[a], its_said[c]
            if _another_of_its_kind(one, other) or alike and _mostly_a_noun(one) and _mostly_a_noun(other) and not _same_thing(one, other):
                return True
    return False


def _one_of_several(text: str, atom: Atom, source: str, m: re.Match, sources: list[str]) -> bool:
    """Whether the sources give another number of this kind in the same place, in a sentence about as close to the claim."""
    place, its_place = _neighbours(text, atom.start, atom.end), _neighbours(source, m.start(), m.end())
    beside = lambda near: sum(a == b != "" for a, b in zip(place, near))
    words, kind, forms = _words(text), _number_kind(m.group(), its_place[1]), normalize_number(m.group())
    close = lambda sentence: len(words & _words(sentence)) / max(1, len(words))
    if not beside(its_place):
        return False
    line = close(source) - AS_CLOSE
    for sentence in sources:
        for other in _numbers_in(sentence) if sentence != source else ():
            near = _neighbours(sentence, other.start(), other.end())
            if beside(near) >= beside(its_place) and _number_kind(other.group(), near[1]) == kind and not normalize_number(other.group()) & forms and close(sentence) >= line:
                return True
    return False


MIN_ENTITY_CONTEXT = 0.5
RESTATED, RESTATED_WORDS, NEAR = 0.8, 5, 2  # _in_its_place: chosen on half of RAGTruth's training answers (D-407)


def _in_its_place(claim: str, atom: Atom, source: str, e, words: set[str], before: list[str], source_before: list[str]) -> bool:
    """Whether the source sentence restates the claim around the name: nearly all the claim's words; or the same word of
    meaning beside the name ("French authorities", "banned from the"), unless it is plainly said of something else there."""
    at, there = (atom.start, atom.end), (e.start_char, e.end_char)
    if len(words) >= RESTATED_WORDS and len(words & content_words(source)) >= RESTATED * len(words):
        return True
    return any(a & b for a, b in zip(_nearest(claim, *at), _nearest(source, *there))) and not of_another(claim, at, before, source, there, source_before)


def _nearest(text: str, start: int, end: int) -> tuple[set[str], set[str]]:
    """The word of meaning nearest to a name on each side of it, past at most NEAR small words ("banned from the")."""
    return tuple(next((w for word in side[: NEAR + 1] if (w := content_words(word))), set()) for side in (_WORD.findall(text[:start])[::-1], _WORD.findall(text[end:])))


def _before(sentence: str, sources: list[str]) -> list[str]:
    """The source sentences that stand before this one, the nearest last."""
    at = sources.index(sentence) if sentence in sources else 0
    return sources[max(0, at - 3) : at]


def _best_entity(atom: Atom, answer_sentence: str, candidates: list[str], before: list[str] = (), sources: list[str] = ()) -> tuple[str, str, float] | None:
    """Only from a source sentence that shares at least half of the claim's other content words, and where the name is said
    of what the claim speaks of (subject.py, D-407). before: the answer's sentences before this one."""
    lowered = answer_sentence.lower()
    claim_words = content_words(answer_sentence) - content_words(atom.text)
    for rank, sentence in enumerate(candidates):
        if not claim_words or len(claim_words & content_words(sentence)) / len(claim_words) < MIN_ENTITY_CONTEXT:
            continue
        for e in _ner()(sentence).ents:
            if e.label_ == atom.label and e.text.lower() not in lowered and (
                _in_its_place(answer_sentence, atom, sentence, e, claim_words, list(before), _before(sentence, sources))
                or of_the_same(answer_sentence, (atom.start, atom.end), list(before), sentence, (e.start_char, e.end_char), _before(sentence, sources))
            ):
                return e.text, sentence, max(0.3, 0.8 - 0.2 * rank)
    return None


def _null_line(sample: Sample, word: str) -> str:
    for doc in sample.documents:
        for line in doc.text.splitlines():
            if line.endswith(NULL_VALUE) and word.lower() in line.lower().replace(" ", ""):
                return line
    return ""


def suggest(sample: Sample, sentence: Sentence, elsewhere: list[list[int]] | tuple = ()) -> list[Suggestion]:
    """elsewhere: the numbers the sources hold only where they speak of something else (elsewhere.py), put right as those
    they do not hold, but only when SURE: beside a long file 29 of the 36 numbers proposed on the choosing half of
    scripts/evaluate_numbers.py were the right one, and all 24 of these (32 of 33 on the half kept aside)."""
    (checks,) = check_sample(sample, [sentence])
    atoms = [*checks.atoms, *(Atom(a, b, sample.answer[a:b], "number") for a, b in elsewhere)]
    if not atoms:
        return []
    source_sentences, bm25 = _source_index(tuple(d.text for d in sample.documents))
    suggestions = []
    for atom in atoms:
        if atom.kind == "null":
            suggestions.append(Suggestion(atom.start, atom.end, atom.text, None, _null_line(sample, atom.text), "null", 0.9))
            continue
        local = (atom.start - sentence.start, atom.end - sentence.start)
        query = sentence.text[: local[0]] + " " + sentence.text[local[1] :]
        scores = bm25.scores(_singular(query))
        candidates = [source_sentences[i] for i in sorted(range(len(scores)), key=lambda i: -scores[i])[:CANDIDATE_SENTENCES] if scores[i] > 0]
        if atom.kind == "number":
            here = Atom(local[0], local[1], atom.text, atom.kind)
            found = _closest_number(here, sentence.text, candidates)
            if found and (
                found[2] < (SURE if [atom.start, atom.end] in elsewhere else LIKELY) or _of_another_subject(sentence.text, here, found[1], found[0])
                or _one_of_several(sentence.text, here, found[1], found[0], source_sentences)
            ):
                found = None
            found = found and (_format_like(atom.text, found[0].group()), *found[1:])
        else:
            here = Atom(local[0], local[1], atom.text, atom.kind, atom.label)
            before = [s.text for s in split_sentences(sample.answer[: sentence.start])]
            found = _best_entity(here, sentence.text, candidates, before, source_sentences)
        if found:
            replacement, evidence, confidence = found
            suggestions.append(Suggestion(atom.start, atom.end, atom.text, replacement, evidence, atom.kind, confidence))
        else:
            suggestions.append(Suggestion(atom.start, atom.end, atom.text, None, candidates[0] if candidates else "", atom.kind, 0.3))
    return suggestions


def apply(answer: str, suggestions: list[Suggestion]) -> str:
    """The answer with every confident replacement applied (right to left so offsets stay valid)."""
    for s in sorted(suggestions, key=lambda s: -s.start):
        if s.replacement is not None:
            answer = answer[: s.start] + s.replacement + answer[s.end :]
    return answer
