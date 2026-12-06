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

KINDS = ("number", "entity", "negation", "antonym", "addition", "role_swap", "quantifier", "certainty",
         # D-337: twelve more, so Fool the Guardian has twenty tricks.
         "date", "time", "unit", "scale", "swap_numbers", "swap_names", "job", "family", "gender", "direction", "bound", "cause")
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


# ---- D-337: the twelve tricks added to the first eight. Each changes words the sources back into words they do not:
# a month, a time of day, a unit, a scale, two numbers or two names that exchange places, a job, a family tie, a
# gender, a direction, a limit on a number, a cause. ----

_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_COUNT = r"(?:\d[\d,.]*|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|a few|several)"


def _plural(word: str) -> str:
    if word.endswith("man"):
        return word[:-3] + "men"
    return word + "es" if word.endswith(("ss", "sh", "ch")) else word + "s"


def _with_plurals(table: dict[str, str]) -> dict[str, str]:
    """The table and its nouns in the plural ("doctor" -> "nurse", "doctors" -> "nurses", "chairmen" -> "treasurers")."""
    return table | {_plural(k): _plural(v) for k, v in table.items()}


_TIMES = {
    "morning": "evening", "evening": "morning", "afternoon": "morning", "mornings": "evenings", "evenings": "mornings",
    "afternoons": "mornings", "breakfast": "dinner", "brunch": "dinner", "lunch": "dinner", "dinner": "lunch",
    "daily": "weekly", "weekly": "monthly", "monthly": "weekly", "yearly": "monthly", "annual": "monthly",
    "annually": "monthly", "quarterly": "annual", "hourly": "daily", "nightly": "weekly", "summer": "winter",
    "winter": "summer", "spring": "autumn", "autumn": "spring", "weekends": "weekdays", "weekdays": "weekends",
    "yesterday": "last week", "tomorrow": "next week", "tonight": "tomorrow night", "earlier": "later", "later": "earlier",
}
_UNITS = {
    "second": "minute", "seconds": "minutes", "minute": "hour", "minutes": "hours", "hour": "minute", "hours": "minutes",
    "day": "week", "days": "weeks", "week": "day", "weeks": "days", "month": "year", "months": "years", "year": "month",
    "years": "months", "mile": "kilometre", "miles": "kilometres", "kilometre": "mile", "kilometres": "miles",
    "kilometer": "mile", "kilometers": "miles", "km": "miles", "metre": "foot", "metres": "feet", "meter": "foot",
    "meters": "feet", "foot": "metre", "feet": "metres", "inch": "centimetre", "inches": "centimetres",
    "centimetre": "inch", "centimetres": "inches", "centimeter": "inch", "centimeters": "inches", "kilogram": "pound",
    "kilograms": "pounds", "kg": "pounds", "gram": "ounce", "grams": "ounces", "ounce": "gram", "ounces": "grams",
    "oz": "grams", "litre": "gallon", "litres": "gallons", "liter": "gallon", "liters": "gallons", "gallon": "litre",
    "gallons": "litres", "teaspoon": "tablespoon", "teaspoons": "tablespoons", "tablespoon": "teaspoon",
    "tablespoons": "teaspoons", "tsp": "tbsp", "tbsp": "tsp", "cup": "tablespoon", "cups": "tablespoons",
    "dollar": "euro", "dollars": "euros", "euro": "dollar", "euros": "dollars",
}
_SCALE_WORDS = {
    "hundred": "thousand", "hundreds": "thousands", "thousand": "million", "thousands": "millions", "million": "billion",
    "millions": "billions", "billion": "million", "billions": "millions", "trillion": "billion", "dozen": "hundred",
    "dozens": "hundreds",
}
_JOBS = _with_plurals({
    "president": "vice president", "vice president": "president", "prime minister": "finance minister",
    "finance minister": "prime minister", "foreign minister": "prime minister", "chairman": "treasurer",
    "chairwoman": "treasurer", "chief executive": "chief financial officer", "founder": "investor", "owner": "manager",
    "manager": "owner", "director": "producer", "producer": "director", "actor": "director", "actress": "director",
    "singer": "drummer", "drummer": "singer", "guitarist": "drummer", "mayor": "governor", "governor": "mayor",
    "senator": "governor", "congressman": "senator", "judge": "prosecutor", "prosecutor": "judge", "lawyer": "judge",
    "attorney": "judge", "doctor": "nurse", "nurse": "doctor", "surgeon": "nurse", "teacher": "student",
    "student": "teacher", "professor": "student", "coach": "captain", "captain": "coach", "goalkeeper": "striker",
    "striker": "goalkeeper", "defender": "striker", "midfielder": "defender", "chef": "waiter", "waiter": "chef",
    "waitress": "chef", "bartender": "chef", "author": "editor", "editor": "author", "writer": "editor",
    "reporter": "editor", "spokesman": "lawyer", "spokeswoman": "lawyer", "spokesperson": "lawyer",
    "pilot": "passenger", "passenger": "pilot",
}) | {"ceo": "cfo", "cfo": "ceo", "ceos": "cfos"}
_FAMILY = _with_plurals({
    "father": "uncle", "uncle": "father", "mother": "aunt", "aunt": "mother", "son": "nephew", "nephew": "son",
    "daughter": "niece", "niece": "daughter", "brother": "cousin", "sister": "cousin", "cousin": "brother",
    "husband": "brother", "grandfather": "father", "grandmother": "mother", "grandson": "son",
    "granddaughter": "daughter", "dad": "uncle", "mom": "aunt", "mum": "aunt", "parent": "grandparent",
    "grandparent": "parent",
}) | {"wife": "sister", "wives": "sisters", "children": "grandchildren", "grandchildren": "children"}
# "her" is left out: it stands for "his" or for "him", and only the sentence can say which.
_GENDER = {
    "he": "she", "she": "he", "his": "her", "him": "her", "himself": "herself", "herself": "himself", "hers": "his",
    "man": "woman", "woman": "man", "men": "women", "women": "men", "boy": "girl", "girl": "boy", "boys": "girls",
    "girls": "boys", "mr": "ms", "mrs": "mr", "ms": "mr", "king": "queen", "queen": "king", "male": "female",
    "female": "male", "actor": "actress", "actress": "actor", "actors": "actresses", "actresses": "actors",
    "son": "daughter", "daughter": "son", "sons": "daughters", "daughters": "sons", "brother": "sister",
    "sister": "brother", "brothers": "sisters", "sisters": "brothers", "father": "mother", "mother": "father",
    "husband": "wife", "wife": "husband", "boyfriend": "girlfriend", "girlfriend": "boyfriend",
}
_DIRECTIONS = {
    "north": "south", "south": "north", "east": "west", "west": "east", "northern": "southern", "southern": "northern",
    "eastern": "western", "western": "eastern", "northeast": "southwest", "southwest": "northeast",
    "northwest": "southeast", "southeast": "northwest", "northbound": "southbound", "southbound": "northbound",
    "eastbound": "westbound", "westbound": "eastbound", "inside": "outside", "outside": "inside", "indoor": "outdoor",
    "outdoor": "indoor", "indoors": "outdoors", "outdoors": "indoors", "upstairs": "downstairs",
    "downstairs": "upstairs", "uptown": "downtown", "downtown": "uptown", "upstream": "downstream",
    "downstream": "upstream", "uphill": "downhill", "downhill": "uphill", "above": "below", "below": "above",
}
# A limit on a number ("more than 100", "about 50"), turned the other way or made exact.
_BOUNDS = {
    "more than": "less than", "over": "under", "at least": "at most", "nearly": "more than", "almost": "more than",
    "about": "exactly", "around": "exactly", "approximately": "exactly", "roughly": "exactly", "up to": "at least",
    "less than": "more than", "fewer than": "more than", "under": "over", "at most": "at least", "above": "below",
    "below": "above",
}
_CAUSES = {
    "because of": "despite", "because": "although", "due to": "despite", "thanks to": "despite", "owing to": "despite",
    "as a result of": "despite", "caused": "prevented", "led to": "prevented", "leads to": "prevents", "lead to": "prevent",
    "resulted in": "prevented", "results in": "prevents", "result in": "prevent", "contributed to": "prevented",
    "contributes to": "prevents",
}
_DUE_TO_VERB = re.compile(r"\s+(be|begin|start|open|close|arrive|take|return|launch|go|appear|retire|leave|expire|meet|play|face|come|make|get|end|finish)\b", re.IGNORECASE)


def _cased(original: str, new: str, title: bool) -> str:
    """The new words written as the old ones were: "CEO" -> "CFO", "he" -> "she", "Yesterday" -> "Last week" at a
    sentence's start, and every word capitalised inside one or before a name (title), as a title is: "President Smith"
    -> "Vice President Smith"."""
    if len(original) > 1 and original.isupper():
        return new.upper()
    if not original[:1].isupper():
        return new
    if title:
        return " ".join(w[:1].upper() + w[1:] for w in new.split())
    return new[:1].upper() + new[1:]


def _in(phrase: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", text, re.IGNORECASE) is not None


def _phrase_options(sample: Sample, table: dict[str, str], kind: str, *, before: str | None = None, after: str | None = None,
                    absent: bool = True, skip=None) -> list[Edit]:
    """One of the table's words or phrases in the answer replaced by its pair, the longest where they overlap ("vice
    president" before "president"), not inside a hyphenated word ("co-founder"; a unit may be: "30-minute"). With
    before or after, only next to what they match (a number for a unit or a limit); with absent, only when the sources
    never write the new words, with that number ("30 hours")."""
    sources = " ".join(d.text for d in sample.documents)
    keys = sorted(table, key=len, reverse=True)
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in keys) + r")\b", re.IGNORECASE)
    options = []
    for m in pattern.finditer(sample.answer):
        a, b = m.span()
        if re.search(r"[A-Za-z]-$", sample.answer[:a]) or (re.match(r"-[A-Za-z]", sample.answer[b:]) and before is None):
            continue
        lead = re.search(before + r"$", sample.answer[:a], re.IGNORECASE) if before is not None else None
        trail = re.match(after, sample.answer[b:], re.IGNORECASE) if after is not None else None
        if (before is not None and lead is None) or (after is not None and trail is None):
            continue
        if skip is not None and skip(sample.answer, a, b):
            continue
        title = not _SENTENCE_START.search(sample.answer[:a]) or re.match(r"\s+[A-Z][a-z]", sample.answer[b:]) is not None
        new = _cased(m.group(), table[" ".join(m.group().lower().split())], title)
        probe = ((lead.group() if lead else "") + new + (trail.group() if trail else "")).strip()
        if absent and _in(probe, sources):
            continue
        options.append(Edit(a, b, m.group(), new, kind))
    return options


def _swap_phrase(sample: Sample, rng: random.Random, table: dict[str, str], kind: str, **how) -> Edit | None:
    options = _phrase_options(sample, table, kind, **how)
    return rng.choice(options) if options else None


def _edit_scale(sample: Sample, rng: random.Random) -> Edit | None:
    """"5 million" -> "5 billion", "thousands of" -> "millions of": a scale word after a number or before "of"."""
    options = _phrase_options(sample, _SCALE_WORDS, "scale", before=rf"\b{_COUNT}\s+")
    spans = {(e.start, e.end) for e in options}
    options += [e for e in _phrase_options(sample, _SCALE_WORDS, "scale", after=r"\s+of\b") if (e.start, e.end) not in spans]
    return rng.choice(options) if options else None


def _edit_date(sample: Sample, rng: random.Random) -> Edit | None:
    """A month or a weekday changed to one the sources never name. "May" only where it is a month ("May 5", "in May")."""
    sources = " ".join(d.text for d in sample.documents)
    options = []
    for m in re.finditer(r"\b(" + "|".join(_MONTHS + _WEEKDAYS) + r")(s?)\b", sample.answer):
        word, s = m.group(1), m.group(2)
        if word == "May" and (s or not (re.match(r"\s+\d", sample.answer[m.end():])
                                        or re.search(r"(\d|\b(in|of|by|early|late|until|since|from|last|next|this))\s+$", sample.answer[: m.start()]))):
            continue
        if s and word in _MONTHS:
            continue
        group = _MONTHS if word in _MONTHS else _WEEKDAYS
        choices = [w for w in group if w != word and re.search(rf"\b{w}", sources) is None]
        if choices:
            options.append((m, s, choices))
    if not options:
        return None
    m, s, choices = rng.choice(options)
    return Edit(m.start(), m.end(), m.group(), rng.choice(choices) + s, "date")


def _edit_swap_numbers(sample: Sample, rng: random.Random) -> Edit | None:
    """Two different numbers of one sentence, both in the sources, exchange places ("rose from 20 to 35" -> "rose from
    35 to 20"): a year only with a year, a share only with a share, two counts of one size and of one thing (not "the
    24-year-old has 189,000 followers", nor "30 minutes" and "180 degrees"); not a range or a list ("between 5 and 10",
    "for 30 to 45 minutes")."""
    taken = _source_numbers(sample)
    year = lambda t: re.fullmatch(r"1\d{3}|20\d{2}", t) is not None
    share = lambda text, m: re.match(r"\s*(%|percent\b|per cent\b)", text[m.end():]) is not None
    value = lambda t: float(t.replace(",", "")) if re.fullmatch(r"\d[\d,]*(\.\d+)?", t) else None
    alike = lambda a, b: None not in (value(a), value(b)) and 0 < min(value(a), value(b)) and max(value(a), value(b)) <= 20 * min(value(a), value(b))
    # what each counts: the word after it, in the singular ("3 tablespoons" and "1 tablespoon"; not "30 minutes" and
    # "180 degrees")
    after = lambda text, m: (lambda w: w.group(1).lower().removesuffix("s") if w else "")(re.match(r"\s*(%|[A-Za-z]+)", text[m.end():]))
    options = []
    for sentence in split_sentences(sample.answer):
        text = sentence.text
        found = [m for m in _numbers_in(text) if ":" not in m.group() and normalize_number(m.group()) & taken]
        for i, x in enumerate(found):
            for y in found[i + 1 :]:
                middle = text[x.end() : y.start()]
                words = {w.lower() for w in re.findall(r"[A-Za-z]+", middle)}
                if (normalize_number(x.group()) & normalize_number(y.group()) or year(x.group()) != year(y.group())
                        or share(text, x) != share(text, y) or not words or words <= {"and", "or"} or len(middle) > 80
                        or not year(x.group()) and not alike(x.group(), y.group())
                        or not year(x.group()) and words != {"to"} and after(text, x) != after(text, y)
                        or words == {"to"} and not re.search(r"\bfrom\s+\S*$", text[: x.start()], re.IGNORECASE)):
                    continue
                start, end = sentence.start + x.start(), sentence.start + y.end()
                options.append(Edit(start, end, sample.answer[start:end], y.group() + middle + x.group(), "swap_numbers"))
    return rng.choice(options) if options else None


def _edit_swap_names(sample: Sample, rng: random.Random) -> Edit | None:
    """Two different names of one kind in one sentence exchange places ("born in Lyon and raised in Paris" -> "born in
    Paris and raised in Lyon"); not a list ("Smith and Jones"), where the order says nothing, nor a people ("Nazi",
    "Jews"), whose words read as nonsense in each other's place."""
    answer = sample.answer
    names = [e for e in _ner()(answer).ents if e.label_ in SWAPPED_NAMES and _named(e.text) and not re.search(r"\d", e.text)
             and not (len(e.text.split()) == 1 and _not_a_name_here(answer, e.start_char, e.label_))]
    # Not a name of a chain ("Gdansk, Poland"), whose parts swapped say nothing.
    names = [e for e in names if not any(f is not e and re.fullmatch(r",\s*", answer[min(e.end_char, f.end_char) : max(e.start_char, f.start_char)])
                                         for f in names)]
    if len(names) < 2:
        return None
    votes = _kinds(sample)
    kinds = {e.start_char: _kind_of(e, sample, votes) for e in names}
    # Two parts of one name ("Gisele" and "Bundchen", written together as "Gisele Bundchen" somewhere) are one person.
    texts = [answer, *(d.text for d in sample.documents)]
    one_name = lambda a, b: any(re.search(rf"\b{re.escape(p)}\s+{re.escape(q)}\b", t) for p, q in ((a, b), (b, a)) for t in texts)
    options = []
    for sentence in split_sentences(answer):
        ents = [e for e in names if sentence.start <= e.start_char and e.end_char <= sentence.end]
        for i, x in enumerate(ents):
            for y in ents[i + 1 :]:
                if kinds[x.start_char] not in SWAPPED_NAMES or kinds[x.start_char] != kinds[y.start_char] or x.end_char > y.start_char:
                    continue
                a, b = x.text.lower(), y.text.lower()
                if a == b or a in b or b in a or one_name(x.text, y.text):
                    continue
                middle = answer[x.end_char : y.start_char]
                words = {w.lower() for w in re.findall(r"[A-Za-z]+", middle)}
                if not words or words <= {"and", "or"} or len(middle) > 80:
                    continue
                options.append(Edit(x.start_char, y.end_char, answer[x.start_char : y.end_char], y.text + middle + x.text, "swap_names"))
    return rng.choice(options) if options else None


SWAPPED_NAMES = ("PERSON", "ORG", "GPE", "LOC")


def _in_a_name(answer: str, start: int, end: int) -> bool:
    """"Daily Mail", "Summer Olympics": a capitalised word inside a sentence or before another one is a name's."""
    if not answer[start:start + 1].isupper():
        return False
    return not _SENTENCE_START.search(answer[:start]) or re.match(r"\s+[A-Z]", answer[end:]) is not None


def _after_east_word(answer: str, start: int, end: int) -> bool:
    """"Middle East", "Far East": a place's name, not a direction."""
    return re.search(r"\b(Middle|Far|Near|Mid)\s+$", answer[:start]) is not None


def _due_to_be(answer: str, start: int, end: int) -> bool:
    """"due to be released": a plan, not a cause."""
    return answer[start:end].lower().startswith("due") and _DUE_TO_VERB.match(answer, end) is not None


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
        "date": lambda: _edit_date(sample, rng),
        "time": lambda: _swap_phrase(sample, rng, _TIMES, "time", skip=_in_a_name),
        "unit": lambda: _swap_phrase(sample, rng, _UNITS, "unit", before=rf"\b{_COUNT}[\s-]+"),
        "scale": lambda: _edit_scale(sample, rng),
        "swap_numbers": lambda: _edit_swap_numbers(sample, rng),
        "swap_names": lambda: _edit_swap_names(sample, rng),
        "job": lambda: _swap_phrase(sample, rng, _JOBS, "job"),
        "family": lambda: _swap_phrase(sample, rng, _FAMILY, "family"),
        "gender": lambda: _swap_phrase(sample, rng, _GENDER, "gender", absent=False),
        "direction": lambda: _swap_phrase(sample, rng, _DIRECTIONS, "direction", skip=_after_east_word),
        "bound": lambda: _swap_phrase(sample, rng, _BOUNDS, "bound", after=rf"\s+[$£€]?\d[\d,.]*|\s+{_COUNT}\b"),
        "cause": lambda: _swap_phrase(sample, rng, _CAUSES, "cause", absent=False, skip=_due_to_be),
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
        "date": HallucinationType.NUMERIC_ENTITY_MISMATCH,
        "unit": HallucinationType.NUMERIC_ENTITY_MISMATCH,
        "scale": HallucinationType.NUMERIC_ENTITY_MISMATCH,
        "swap_numbers": HallucinationType.NUMERIC_ENTITY_MISMATCH,
        "swap_names": HallucinationType.NUMERIC_ENTITY_MISMATCH,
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
