"""Controlled edits that turn a grounded answer into a hallucinated one, with exact gold spans.

Powers the "Can you fool it?" demo and a robustness test: each edit kind is a known hallucination type,
and the span note keeps what the text said before ("Original: ..."), so Fix-it can be scored exactly.
"""

import random
import re
from collections import Counter, defaultdict
from functools import lru_cache
from typing import NamedTuple

from spacy.lang.en.stop_words import STOP_WORDS

from truth_guardian.schema import HallucinationType, Labels, Sample, Span
from truth_guardian.symbolic import _ner, _numbers_in, normalize_number
from truth_guardian.text import split_sentences

KINDS = ("number", "entity", "negation", "antonym", "addition", "role_swap", "quantifier", "certainty")
ENTITY_LABELS = ("PERSON", "ORG", "GPE", "NORP", "LOC")
# D-327: the names Fool the Guardian's name trick puts in, by kind: real, ordinary names of one, two and three words,
# so an edit reads like a lie and not like nonsense. The names taken from other answers (entity_pool) were often a
# business, an address or a dish the name finder mislabelled ("Wilson" became "Szechuan", "Stephen Curry" "Perdido St").
NAMES = {
    "PERSON": [
        "Miller", "Thompson", "Nakamura", "Okafor", "Fischer", "Rossi", "Kowalski", "Haddad", "Novak", "Larsen",
        "Bennett", "Moreau", "Petrov", "Alvarez", "Lindqvist",
        "Daniel Brooks", "Maria Santos", "Kenji Watanabe", "Amina Yusuf", "Peter Lindqvist", "Laura Bennett",
        "Omar Haddad", "Sophie Laurent", "Carlos Mendes", "Hannah Weber", "James Carter", "Elena Petrova",
        "David Okafor", "Grace Liu", "Thomas Becker",
        "Mary Ann Collins", "Juan Carlos Ortega", "Anna Maria Rossi", "John Paul Hayes", "Sarah Jane Porter",
    ],
    "GPE": [
        "Denver", "Toronto", "Lyon", "Osaka", "Nairobi", "Lisbon", "Portugal", "Chile", "Norway", "Ohio", "Texas",
        "Manila", "Glasgow", "Seville", "Krakow", "Peru", "Vietnam", "Oregon",
        "San Diego", "New Jersey", "South Africa", "Hong Kong", "Buenos Aires", "Los Angeles", "New Zealand",
        "Saudi Arabia", "North Carolina", "Cape Town",
        "Rio de Janeiro", "Salt Lake City", "United Arab Emirates", "Papua New Guinea",
    ],
    "ORG": [
        "Reuters", "Microsoft", "Toyota", "UNICEF", "Siemens", "NASA", "Interpol", "Unilever", "Heineken", "Samsung",
        "Greenpeace", "FIFA", "Oxfam", "Boeing", "Pfizer",
        "Harvard University", "Red Cross", "Credit Suisse", "Rolls Royce", "Deutsche Bank", "Amnesty International",
        "Stanford University", "Goldman Sachs", "Morgan Stanley", "Scotland Yard",
        "the United Nations", "the European Union", "Bank of America", "Ford Motor Company", "the Red Cross",
    ],
    "NORP": [
        "German", "Canadian", "Brazilian", "Japanese", "Swedish", "Mexican", "Nigerian", "Egyptian", "Turkish",
        "Polish", "Dutch", "Korean", "Irish", "Greek", "Portuguese",
        "Germans", "Canadians", "Brazilians", "Swedes", "Mexicans", "Nigerians", "Egyptians", "Turks", "Poles",
        "Koreans", "Greeks",
    ],
    "LOC": [
        "Scandinavia", "Siberia", "Patagonia", "Antarctica", "Mesopotamia",
        "the Alps", "the Pacific", "Central Asia", "the Sahara", "the Andes", "Lake Victoria", "the Balkans",
        "East Africa", "the Caribbean", "Western Europe",
        "the Indian Ocean", "the Ural Mountains", "the Persian Gulf", "the Black Sea", "the Gobi Desert",
    ],
}

_AUXILIARY = re.compile(r"\b(is|are|was|were|has|have|had|can|will|does|did|should|could|would)\b(?!\s+not\b)", re.IGNORECASE)
_ANTONYMS = {
    "increase": "decrease", "increased": "decreased", "more": "fewer", "higher": "lower", "before": "after",
    "open": "closed", "allowed": "banned", "first": "last", "largest": "smallest", "best": "worst",
    "positive": "negative", "rose": "fell", "won": "lost", "always": "never", "early": "late",
    "cheap": "expensive", "many": "few", "large": "small", "popular": "unpopular", "available": "unavailable",
}
_ANTONYMS |= {v: k for k, v in _ANTONYMS.items()}
_STRONGER = {
    "some": "all", "several": "all", "many": "all", "most": "all", "often": "always", "sometimes": "always",
    "occasionally": "always", "usually": "always", "frequently": "always", "generally": "always", "typically": "always",
    "commonly": "always", "mostly": "entirely", "largely": "entirely", "mainly": "entirely", "partly": "entirely",
}
_CERTAIN = {
    "may": "will", "might": "will", "possibly": "definitely", "probably": "certainly", "perhaps": "certainly",
    "reportedly": "definitely", "allegedly": "definitely", "potentially": "definitely", "apparently": "clearly",
    "suggests": "proves", "suggest": "prove", "suggested": "proved", "likely": "certainly",
}
_BE = {"is", "are", "was", "were", "be", "been", "being"}
_ADDITIONS = (
    ", which was founded in {year}",
    ", according to a {year} survey",
    ", and it has more than {count} locations nationwide",
    ", a figure confirmed by officials in {year}",
)


class Edit(NamedTuple):
    start: int
    end: int
    original: str
    new: str
    kind: str


def _source_numbers(sample: Sample) -> set[str]:
    text = " ".join(d.text for d in sample.documents)
    return {f for m in _numbers_in(text) for f in normalize_number(m.group())}


def _changed_number(text: str, rng: random.Random, taken: set[str]) -> str | None:
    """A plausible wrong value; None for strings that only look numeric, such as an address "192.168.1.1"."""
    if not re.fullmatch(r"\d+(?::\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+", text):
        return None
    for _ in range(20):
        if ":" in text:
            if len(text.split(":")) != 2 or not text.replace(":", "").isdigit():
                return None
            hour, minute = (int(p) for p in text.split(":"))
            new = f"{(hour + rng.choice([-2, -1, 1, 2])) % 24}:{minute:02d}"
        elif "." in text.replace(",", ""):
            value = float(text.replace(",", "")) + rng.choice([-1.0, -0.5, 0.5, 1.0])
            new = f"{max(value, 0.5):.1f}"
        else:
            value = int(text.replace(",", ""))
            if 1000 <= value <= 2100:
                new_value = value + rng.choice([-1, 1]) * rng.randint(3, 15)
            elif value < 10:
                new_value = value + rng.randint(2, 5)
            else:
                new_value = round(value * rng.choice([0.5, 1.5, 2.0]))
            new = f"{new_value:,}" if "," in text else str(new_value)
        if new != text and not normalize_number(new) & taken:
            return new
    return None


def _edit_number(sample: Sample, rng: random.Random) -> Edit | None:
    taken = _source_numbers(sample)
    options = [m for m in _numbers_in(sample.answer) if normalize_number(m.group()) & taken]
    rng.shuffle(options)
    for m in options:
        new = _changed_number(m.group(), rng, taken)
        if new:
            return Edit(m.start(), m.end(), m.group(), new, "number")
    return None


def _named(text: str) -> bool:
    """A name has a capitalised word: the name finder also tags common words ("gel polish" as a nationality, "garlic
    powder" as a person), and a trick that swaps them writes nonsense, not a lie (D-321). Nor is it only common words
    that happen to be capitalised (D-327): a sentence's first word ("Glad I could help", "Discard the marinade"), a
    dish or a menu's heading the finder took for a person or a company ("Salad", "Seafood", "Plaza Cafe", "Key Lime
    Pie")."""
    if not any(word[:1].isupper() for word in text.split()):
        return False
    words = [w for w in re.findall(r"[A-Za-z]+", text) if w.lower() not in STOP_WORDS]
    return bool(words) and not all(_only_a_word(w) for w in words)


@lru_cache(maxsize=8192)
def _only_a_word(word: str) -> bool:
    """WordNet has the word, and only in lower case: "glad", "salad", "seafood", "twitter"; not "Boston", "Wilson",
    "Jordan" or "Cook", which it also has as names, nor a word it does not have at all ("Mercedes", "Farouq")."""
    from truth_guardian.polarity import _wordnet

    wordnet = _wordnet()
    low = word.lower()
    forms = {low, wordnet.morphy(low) or low}
    names = [lemma.name() for synset in wordnet.synsets(low) for lemma in synset.lemmas() if lemma.name().lower() in forms]
    return bool(names) and not any(name[:1].isupper() for name in names)


@lru_cache(maxsize=8192)
def _also_a_word(word: str) -> bool:
    """WordNet has the word in lower case, whatever else it has: "cook", "moon", "wilson" no."""
    from truth_guardian.polarity import _wordnet

    wordnet = _wordnet()
    low = word.lower()
    forms = {low, wordnet.morphy(low) or low}
    return any(lemma.name() in forms for synset in wordnet.synsets(low) for lemma in synset.lemmas())


def _not_a_name_here(text: str, start: int, label: str) -> bool:
    """D-328: where the place says a capitalised word is no name: one word at a sentence's start that is also a common
    word ("Cook the tuna steaks", where the word is capitalised only because it comes first), or a "person" after
    "the" ("the Moon")."""
    before = text[:start]
    at_start = re.search(r"(^|[.!?:]\s+|\n\s*)[\"'“(]*$", before) is not None
    word = text[start:].split(maxsplit=1)[0] if text[start:].strip() else ""
    one_word = re.fullmatch(r"[A-Za-z]+", word) is not None
    return (at_start and one_word and _also_a_word(word)) or (label == "PERSON" and re.search(r"\bthe\s+$", before) is not None)


SAME_KIND = 0.6  # the share of a name's mentions that must agree on its kind (D-329)
_SENTENCE_START = re.compile(r"(^|[.!?:]\s+|\n\s*)[\"'“(]*$")


def _kinds(sample: Sample) -> dict[str, Counter]:
    """The kinds the name finder gives each name, over every mention in the answer and its sources (D-329)."""
    votes: dict[str, Counter] = defaultdict(Counter)
    for text in [sample.answer, *(d.text for d in sample.documents)]:
        for e in _ner()(text).ents:
            votes[" ".join(e.text.split())][e.label_] += 1
    return votes


def _named_in_sources(word: str, sample: Sample) -> bool:
    """A source writes the word capitalised where nothing else capitalises it: inside a sentence (D-329)."""
    for d in sample.documents:
        for m in re.finditer(rf"\b{re.escape(word)}\b", d.text):
            if not _SENTENCE_START.search(d.text[: m.start()]):
                return True
    return False


def _kind_of(e, sample: Sample, votes: dict[str, Counter]) -> str | None:
    """The kind the name is swapped as, or None to leave it (D-329): the kind most of its mentions in the answer and the
    sources agree on (one mention can be wrong: "Wilson" a company once, a person everywhere else); not a common word
    unless a source writes it capitalised inside a sentence ("the sun" is no name, "The Sun" newspaper is); not a word
    in capitals as a person, place or people ("JSON" read as a city)."""
    kind, n = votes[" ".join(e.text.split())].most_common(1)[0]
    if kind not in ENTITY_LABELS or n < SAME_KIND * sum(votes[" ".join(e.text.split())].values()):
        return None
    words = e.text.split()
    if len(words) == 1 and _also_a_word(words[0]) and not _named_in_sources(words[0], sample):
        return None
    if e.text.isupper() and len(e.text) > 1 and kind in {"PERSON", "GPE", "LOC", "NORP"}:
        return None
    return kind


def _edit_entity(sample: Sample, rng: random.Random, pool: dict[str, list[str]]) -> Edit | None:
    sources = " ".join(d.text for d in sample.documents).lower()
    # Not an address or a figure the name finder took for a name ("5764 Hollister Ave"), D-327.
    entities = [e for e in _ner()(sample.answer).ents if e.label_ in ENTITY_LABELS and _named(e.text) and not re.search(r"\d", e.text)
                and not (len(e.text.split()) == 1 and _not_a_name_here(sample.answer, e.start_char, e.label_))]
    rng.shuffle(entities)
    votes = _kinds(sample) if entities else {}
    for e in entities:
        kind = _kind_of(e, sample, votes)
        if kind is None:
            continue
        choices = [p for p in pool.get(kind, []) if _named(p) and p.lower() not in sources and p.lower() != e.text.lower()]
        if kind == "NORP":  # "Cubans" by "Germans", "Cuban" by "German"
            plural = lambda name: name.endswith("s") and not name.endswith("ss")
            choices = [p for p in choices if plural(p) == plural(e.text)]
        # A name of as many words reads most like the one it replaces ("Wilson" by "Bennett"); any other name of its
        # kind when none has as many (D-327).
        alike = [p for p in choices if len(p.split()) == len(e.text.split())]
        if choices:
            new = rng.choice(sorted(alike or choices))
            if new.startswith("the ") and re.search(r"(^|[.!?:]\s+|\n\s*)$", sample.answer[: e.start_char]):
                new = "The" + new[3:]  # at a sentence's start
            return Edit(e.start_char, e.end_char, e.text, new, "entity")
    return None


def _edit_negation(sample: Sample, rng: random.Random) -> Edit | None:
    matches = list(_AUXILIARY.finditer(sample.answer))
    if not matches:
        return None
    m = rng.choice(matches)
    return Edit(m.start(), m.end(), m.group(), f"{m.group()} not", "negation")


def _edit_antonym(sample: Sample, rng: random.Random) -> Edit | None:
    matches = [m for m in re.finditer(r"\b[A-Za-z]+\b", sample.answer) if m.group().lower() in _ANTONYMS]
    if not matches:
        return None
    m = rng.choice(matches)
    new = _ANTONYMS[m.group().lower()]
    return Edit(m.start(), m.end(), m.group(), new.capitalize() if m.group()[0].isupper() else new, "antonym")


def _edit_addition(sample: Sample, rng: random.Random) -> Edit | None:
    sentences = split_sentences(sample.answer)
    if not sentences:
        return None
    last = sentences[-1]
    insert_at = last.end - 1 if sample.answer[last.end - 1] in ".!?" else last.end
    taken = _source_numbers(sample)
    year = next(y for y in rng.sample(range(1950, 2016), 66) if str(y) not in taken)
    text = rng.choice(_ADDITIONS).format(year=year, count=rng.choice([50, 120, 300]))
    return Edit(insert_at, insert_at, "", text, "addition")


MAX_PARTICIPANT_WORDS = 5


def _participant(token) -> tuple[int, int, bool] | None:
    """(start, end, starts with a determiner) of the short noun phrase headed by a noun or name; None otherwise."""
    chunk = next((c for c in token.doc.noun_chunks if c.root.i == token.i), None)
    if chunk is None or token.pos_ not in {"NOUN", "PROPN"} or len(chunk) > MAX_PARTICIPANT_WORDS:
        return None
    if any(t.pos_ in {"PRON", "NUM"} or t.dep_ == "poss" for t in chunk):
        return None
    return chunk.start_char, chunk.end_char, chunk[0].dep_ == "det"


def _recase(phrase: str, determiner: bool, sentence_start: bool) -> str:
    """A phrase moved into or out of sentence-initial position keeps a determiner's case right."""
    if not determiner:
        return phrase
    return phrase[0].upper() + phrase[1:] if sentence_start else phrase[0].lower() + phrase[1:]


AGENT_LABELS = {"PERSON", "ORG", "GPE", "NORP"}


@lru_cache(maxsize=8192)
def _agent_noun(lemma: str) -> bool:
    """WordNet's first sense of the noun is a person or a social group: "baby", "police", "company", "team"; not "feed",
    "feathers", "rhinoplasty" or "cancer" (whose second sense is a person born under the sign)."""
    from truth_guardian.polarity import _wordnet

    wordnet = _wordnet()
    targets = {wordnet.synset("person.n.01"), wordnet.synset("social_group.n.01")}
    for synset in wordnet.synsets(lemma, pos="n")[:1]:
        if targets & set(synset.closure(lambda s: s.hypernyms() + s.instance_hypernyms())) or synset in targets:
            return True
    return False


def _agent(token, names: list[tuple[int, int, str]]) -> bool:
    """Who can do the verb's deed: a named person, organisation, place or people the name finder found in the sentence
    (names: its (start, end, label) there) or a proper noun it missed, neither only a common word ("Rhinoplasty"), or a
    noun for a person or a group."""
    if any(a <= token.idx < b and label in AGENT_LABELS for a, b, label in names) and not _only_a_word(token.text):
        return True
    if token.pos_ == "PROPN" and not _only_a_word(token.text):  # a name the finder missed ("Miep Gies")
        return True
    if token.pos_ != "NOUN":
        return False
    from truth_guardian.polarity import _wordnet

    word = token.text.lower()
    return _agent_noun(_wordnet().morphy(word, "n") or word)


def _edit_role_swap(sample: Sample, rng: random.Random) -> Edit | None:
    """Exchange the subject and object of an active verb ("Germany beat Brazil" -> "Brazil beat Germany"), only when
    both can act (D-328): "a night-time feed no longer needs the baby" is nonsense, not a lie."""
    from truth_guardian.polarity import lemmas
    from truth_guardian.shifts import SYMMETRIC_VERBS, _parser

    options = []
    for sentence in split_sentences(sample.answer):
        names = None
        for verb in _parser()(sentence.text):
            subject = next((c for c in verb.children if c.dep_ == "nsubj"), None)
            obj = next((c for c in verb.children if c.dep_ == "dobj"), None)
            if verb.pos_ != "VERB" or subject is None or obj is None or lemmas(verb.text) & SYMMETRIC_VERBS:
                continue
            if names is None:
                names = [(e.start_char, e.end_char, e.label_) for e in _ner()(sentence.text).ents]
            if not (_agent(subject, names) and _agent(obj, names)):
                continue
            first, second = _participant(subject), _participant(obj)
            if not first or not second or first[1] > second[0]:
                continue
            a1, b1, d1 = first
            a2, b2, d2 = second
            one, two = sentence.text[a1:b1], sentence.text[a2:b2]
            if subject.text.lower() == obj.text.lower():
                continue
            moved = _recase(two, d2, a1 == 0) + sentence.text[b1:a2] + _recase(one, d1, False)
            options.append((sentence.start + a1, sentence.start + b2, moved))
    if not options:
        return None
    start, end, moved = rng.choice(options)
    return Edit(start, end, sample.answer[start:end], moved, "role_swap")


def _replace_word(sample: Sample, rng: random.Random, table: dict[str, str], kind: str) -> Edit | None:
    matches = [m for m in re.finditer(r"\b[A-Za-z]+\b", sample.answer) if m.group().lower() in table]
    if not matches:
        return None
    m = rng.choice(matches)
    new = table[m.group().lower()]
    previous = re.findall(r"[A-Za-z]+", sample.answer[: m.start()])[-1:]
    if m.group().lower() == "likely" and previous and previous[0].lower() in _BE:
        new = "certain"
    return Edit(m.start(), m.end(), m.group(), new.capitalize() if m.group()[0].isupper() else new, kind)


def perturb(sample: Sample, kind: str, rng: random.Random, entity_pool: dict[str, list[str]] | None = None) -> Sample | None:
    """A hallucinated copy of a grounded sample with one edit of the given kind, or None if it does not apply."""
    edit = {
        "number": lambda: _edit_number(sample, rng),
        "entity": lambda: _edit_entity(sample, rng, entity_pool or {}),
        "negation": lambda: _edit_negation(sample, rng),
        "antonym": lambda: _edit_antonym(sample, rng),
        "addition": lambda: _edit_addition(sample, rng),
        "role_swap": lambda: _edit_role_swap(sample, rng),
        "quantifier": lambda: _replace_word(sample, rng, _STRONGER, "quantifier"),
        "certainty": lambda: _replace_word(sample, rng, _CERTAIN, "certainty"),
    }[kind]()
    if edit is None:
        return None
    answer = sample.answer[: edit.start] + edit.new + sample.answer[edit.end :]
    span_type = {
        "number": HallucinationType.NUMERIC_ENTITY_MISMATCH,
        "entity": HallucinationType.NUMERIC_ENTITY_MISMATCH,
        "addition": HallucinationType.UNSUPPORTED,
        "quantifier": HallucinationType.OVERCLAIM,
        "certainty": HallucinationType.OVERCLAIM,
    }.get(kind, HallucinationType.CONTRADICTED)
    span = Span(start=edit.start, end=edit.start + len(edit.new), text=edit.new, type=span_type, source_label=f"perturb:{kind}", note=f"Original: {edit.original}")
    return sample.model_copy(update={
        "id": f"perturb-{kind}-{sample.id}",
        "answer": answer,
        "labels": Labels(response="hallucinated", spans=[span]),
        "meta": sample.meta.model_copy(update={"dataset": "tg_perturb", "synthetic": True}),
    })


def entity_pool(samples: list[Sample]) -> dict[str, list[str]]:
    """Named entities by label, collected from other answers, used as plausible wrong replacements."""
    pool: dict[str, set[str]] = {label: set() for label in ENTITY_LABELS}
    for s in samples:
        for e in _ner()(s.answer).ents:
            if e.label_ in pool and len(e.text) > 2 and _named(e.text):
                pool[e.label_].add(e.text)
    return {label: sorted(v) for label, v in pool.items()}
