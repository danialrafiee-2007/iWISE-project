"""Whether a source sentence speaks of what a claim speaks of (D-407), before its name or its words go into an answer.

Fix-it and Heal took the nearest source sentence with the right kind of value. "Who designed the bridge?" got the
designer of the tunnel, "Who leads the hospital?" the head of the university next to it, and the check then found the new
answer grounded, for its words do stand in the source. So the subject of the value's own verb is compared: a name by its
words, a thing by its noun, a pronoun by what it stands for in the sentence before. Where the value is the subject itself
("John Miller designed the bridge"), what the verb acts on is compared. Two whole sentences that name the same two people
or places speak of one thing too. No subject found: every noun of the claim must be in the source sentence. English is
parsed (spaCy); in the other languages the words of the two sentences are compared (`by_words`).
"""

from functools import lru_cache
from itertools import groupby

_SUBJECTS = {"nsubj", "nsubjpass", "csubj"}
_OBJECTS = {"dobj", "attr", "nsubjpass", "agent", "dative", "oprd"}
_POINTS_BACK = {"he", "she", "it", "they", "him", "her", "them", "his", "its", "their", "this", "that", "these", "those", "who", "which"}
SHARED = 0.6  # by_words: share of the claim's words that the source sentence must hold


@lru_cache(maxsize=256)
def _parsed(text: str):
    from truth_guardian.shifts import _parser

    return _parser()(text)


def _token(doc, at: int):
    return next((t for t in doc if t.idx <= at < t.idx + len(t.text)), None)


def _subject_of(verb):
    """The subject of a verb: its own, the noun a clause describes, or that of the verb it is joined to."""
    while verb is not None:
        own = next((c for c in verb.children if c.dep_ in _SUBJECTS), None)
        if own is not None:
            return verb.head if own.lower_ in ("who", "which", "that") and verb.dep_ == "relcl" else own
        if verb.dep_ in ("acl", "relcl"):
            return verb.head
        if verb.dep_ not in ("conj", "xcomp", "advcl", "ccomp", "aux", "auxpass") or verb.head is verb:
            return None
        verb = verb.head
    return None


def _things(doc, start: int, end: int) -> list:
    """What the value at [start, end) is said of: the subject of its verb, or what the verb acts on when it is the subject."""
    token = _token(doc, start)
    if token is None:
        return []
    inside = lambda t: t.idx < end and t.idx + len(t.text) > start
    verb = token
    while verb.head is not verb and not (verb.pos_ in ("VERB", "AUX") or verb.dep_ == "ROOT"):
        verb = verb.head
    subject = _subject_of(verb)
    if subject is not None and not any(inside(t) for t in subject.subtree if t is subject or t.dep_ in ("compound", "flat")):
        return [subject]
    found = []
    for child in verb.children:
        if child.dep_ in _OBJECTS and not any(inside(t) for t in child.subtree):
            found += [next((g for g in child.children if g.dep_ == "pobj"), child)] if child.dep_ == "agent" else [child]
    return found


def _whole(doc):
    """The subject of the sentence."""
    root = next((t for t in doc if t.dep_ == "ROOT"), None)
    return _subject_of(root) if root is not None else None


def _meant(token, before: list[str]):
    """A pronoun's noun, from the subjects of the sentences before it, nearest first; None when none tells."""
    if token.lower_ not in _POINTS_BACK:
        return token
    for text in reversed(before[-3:]):
        subject = _whole(_parsed(text))
        if subject is not None and subject.lower_ not in _POINTS_BACK:
            return subject
    return None


def _own(token) -> set[str]:
    """Whose it is: "his wife" is no "wife of the mayor"."""
    return {c.lower_ for c in token.children if c.dep_ == "poss"}


def _one_thing(a, b) -> bool:
    from truth_guardian.correct import _another_of_its_kind, _fold, _same_thing

    if a is None or b is None:
        return False
    names = [{t.lower_ for t in (x, *(c for c in x.children if c.dep_ in ("compound", "flat"))) if t.pos_ == "PROPN"} for x in (a, b)]
    if a.pos_ == b.pos_ == "PROPN":
        return bool(names[0] & names[1])
    if a.lower_ in _POINTS_BACK or b.lower_ in _POINTS_BACK or a.pos_ == "PRON" or b.pos_ == "PRON":
        return a.lower_ == b.lower_
    if not _same_thing(_fold(a.lower_), _fold(b.lower_)):
        return False
    described = [{_fold(c.lower_) for c in x.children if c.dep_ in ("amod", "compound", "nummod")} for x in (a, b)]
    apart = described[0] - described[1], described[1] - described[0]
    return not any(_another_of_its_kind(x, y) for x in apart[0] for y in apart[1])


def _nouns(doc, start: int, end: int) -> set[str]:
    from truth_guardian.correct import _fold

    return {_fold(t.lower_) for t in doc if t.pos_ in ("NOUN", "PROPN") and not (t.idx < end and t.idx + len(t.text) > start)}


def _named(doc) -> set[str]:
    """The people, places and bodies a sentence names."""
    runs = groupby(doc, lambda t: t.pos_ == "PROPN")
    return {" ".join(t.lower_ for t in run) for proper, run in runs if proper}


def of_the_same(claim: str, at: tuple[int, int] | None, before: list[str], source: str, there: tuple[int, int] | None, source_before: list[str]) -> bool:
    """Whether the value there in a source sentence is said of what the value at `at` is said of in the claim (English).
    None in place of both: whether the two sentences have one subject. before, source_before: the sentences before each."""
    a, b = _parsed(claim), _parsed(source)
    if at is None or there is None:
        if len(_named(a) & _named(b)) >= 2:  # a list of the same people, with one of them wrong
            return True
        ours, theirs = [t for t in [_whole(a)] if t is not None], [t for t in [_whole(b)] if t is not None]
    else:
        ours, theirs = _things(a, *at), _things(b, *there)
    if ours and theirs:
        theirs = [_meant(t, source_before) for t in theirs]
        return all(any(_one_thing(one, other) for other in theirs) for one in [_meant(t, before) for t in ours])
    ours = _nouns(a, *(at or (0, 0)))
    return bool(ours) and ours <= _nouns(b, *(there or (0, 0)))


def of_another(claim: str, at: tuple[int, int], before: list[str], source: str, there: tuple[int, int], source_before: list[str]) -> bool:
    """Whether the source's value is plainly said of something else: of another thing ("the tunnel" for "the bridge"), where
    neither the source sentence nor the ones before it speak of the claim's. Names tell nothing: "Nigalidze" may be "the grandmaster"."""
    from truth_guardian.correct import _fold

    ours, theirs = ([t for t in (_meant(t, earlier) for t in _things(_parsed(text), *place)) if t is not None and t.pos_ == "NOUN"]
                    for text, place, earlier in ((claim, at, before), (source, there, source_before)))
    if not ours or not theirs or any(_one_thing(a, b) for a in ours for b in theirs):
        return False
    said = {_fold(t.lower_) for text in (source, *source_before) for t in _parsed(text)}
    return not any(_fold(t.lower_) in said for t in ours)


def by_words(claim: str, source: str) -> bool:
    """The same by words alone, for the languages no parser reads here: most of the claim's words stand in the source
    sentence, and the two do not differ by one word that is no number ("the museum opened in" and "the library opened in")."""
    from truth_guardian.multicheck import content_words

    ours, theirs = ({w for w in content_words(text) if not any(c.isdigit() for c in w)} for text in (claim, source))
    return bool(ours) and len(ours & theirs) >= SHARED * len(ours) and not (len(ours - theirs) == 1 and len(theirs - ours) == 1)
