"""One detail of a source sentence changed into another of its kind, or two of its details exchanged (D-342).

An answer can restate what a source says with all of its words but one: "30 hours" where the source has "30 minutes",
"2 billion" for "2 million", "less than 100" for "more than 100", "she" for "he", "south of the river" for "north of
the river", "despite the rain" for "because of the rain"; or with two of its values or names exchanged ("from 35 to 20"
for "from 20 to 35", "moved from Denver to Toronto" for "from Toronto to Denver"). Every word of such a sentence is in
the sources, so the symbolic check passes it, and the models that read the sentence beside its source see it as close
to it (Fool the Guardian's suite, D-337: 0% to 50% caught). The nearly-repeated check (nearly.py, D-331) proposes any
small difference and lets NLI decide; on RAGTruth dev it flags as many answers people marked grounded as hallucinated,
so it only cautions. This check is narrower: it says something only when

- the word changed and the word in its place are two different members of one closed family: units of one measure,
  scale words, bounds on a number, compass directions and a few opposite places, he and she, family ties, jobs and
  titles, parts of the day, meals, seasons, frequencies, days of the week and months, a cause and a concession;
- the two stand in the same place: the number beside a unit, scale word or bound is the same number, with the same
  word around them ("lasted 30 minutes", not "1/2 cup of water" for "1/2 teaspoon ground turmeric"); otherwise a
  neighbouring content word (right next to it for a family tie, a gender or a job, which depend on whom they are about)
  or both neighbouring words are the same; a family tie also needs the same possessive right before it ("her nephew"
  for "her niece", not "Duggar son" for "her brother" or "41-year-old mother" for "21-year-old son"). A unit beside another number ("a week" for "seven days") or with none
  ("months after" for "weeks after") is left to the other checks;
- a bound or a cause is read in a sentence negated as its source sentence is ("less than" for "did not have more
  than" is no finding); and
- no sentence of the sources may say what the answer says there: its word in the same place or beside the same word,
  a month or a weekday anywhere.

A word for a broader one is no error ("children" for "sons", "doctor" for "surgeon", "southern" for "southwest"), and
words of one meaning are one member ("dad" and "father", "lawyer" and "attorney", "evening" and "night"). These limits
were set on RAGTruth train, from the answers people marked grounded where an earlier version fired, but the possessive
before a family tie, which came from the one answer of RAGTruth dev it fired on. Two values or names of one kind (two years,
two people, two places) are taken as exchanged when the answer sentence with them put back matches a source sentence
around both where it does not around one of them; a coordination ("Smith and Jones", "20 and 30"), in the answer or in
the source, is never a swap.

The word families are general English, but they cover the same ground as the tricks of Fool the Guardian
(perturb.py), so the gain on its suite says more about the tricks than about natural errors. On RAGTruth, whose errors
people marked, such edits are rare: the check fires on 9 of 13,584 train answers (3 marked grounded, each a change the
annotators let pass) and on none of the 1,506 dev answers, so it changes neither false alarms nor catches there (D-342).
A finding raises its sentence to MISMATCH_SCORE (overrides.py).
"""

import difflib
import re
from functools import lru_cache
from typing import NamedTuple

from spacy.lang.en.stop_words import STOP_WORDS

from truth_guardian.correct import Suggestion, _singular
from truth_guardian.polarity import _index
from truth_guardian.quantities import turned
from truth_guardian.schema import Sample
from truth_guardian.text import Sentence, content_words

MISMATCH_SCORE = 0.9  # a detail of the source sentence changed: as sure as a role swap (overrides.ROLE_SWAP_SCORE)
CANDIDATES = 3  # source sentences, by BM25, tried as the one the answer sentence restates
MIN_SHARED = 0.5  # share of the answer sentence's content words its source sentence must hold
MIN_SHARED_NUMBER = 0.3  # the same, when a number ties the two words (a unit, a scale word, a bound)
MIN_WORDS = 3
SIGN_CANDIDATES = 30  # source sentences, by BM25, in which a number may stand with the other sign, or with the answer's
MAX_PHRASE = 4
SWAPPED_NAMES = ("PERSON", "ORG", "GPE", "LOC", "NORP", "FAC")
_TOKEN = re.compile(r"[A-Za-z]+(?:['’][a-z]+)?|\d+(?:[.,/]\d+)*")  # "1/4" is one number
_NEGATIONS = {"not", "no", "never", "nor", "without", "cannot", "none", "nobody", "nothing", "neither"}
_YEAR = re.compile(r"(?:1[5-9]|20)\d\d")
_COORDINATION = {"and", "or", "nor", "with", "vs", "versus", "both", "between", "either", "neither", "amp"}
_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16",
    "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
    "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90", "a": "1", "an": "1",
}


def _plurals(words: tuple[str, ...]) -> tuple[str, ...]:
    out = []
    for w in words:
        out.append(w)
        last = w.split()[-1]
        if last[-1:] == "y" and last[-2:-1] not in "aeiou":
            plural = last[:-1] + "ies"
        elif last.endswith(("s", "sh", "ch", "x")):
            plural = last + "es"
        elif last.endswith("man"):
            plural = last[:-3] + "men"
        else:
            plural = last + "s"
        out.append(" ".join(w.split()[:-1] + [plural]))
    return tuple(out)


# family -> {member: phrases}; "anchor": "before" (a number right before), "after" (a number right after) or None.
# Members of one meaning share a member; BROADER lists the members one may stand for without error.
FAMILIES: dict[str, dict] = {
    "time unit": {"anchor": "before", "members": {
        "second": _plurals(("second", "sec")), "minute": _plurals(("minute", "min")), "hour": _plurals(("hour", "hr")),
        "day": _plurals(("day",)), "week": _plurals(("week",)), "month": _plurals(("month",)), "year": _plurals(("year", "yr")),
        "decade": _plurals(("decade",)), "century": ("century", "centuries")}},
    "length unit": {"anchor": "before", "members": {
        "mm": _plurals(("millimetre", "millimeter")) + ("mm",), "cm": _plurals(("centimetre", "centimeter")) + ("cm",),
        "m": _plurals(("metre", "meter")), "km": _plurals(("kilometre", "kilometer")) + ("km", "kms"),
        "inch": ("inch", "inches"), "foot": ("foot", "feet", "ft"), "yard": _plurals(("yard",)), "mile": _plurals(("mile",))}},
    "weight unit": {"anchor": "before", "members": {
        "g": _plurals(("gram", "gramme")), "kg": _plurals(("kilogram", "kilo")) + ("kg", "kgs"),
        "lb": _plurals(("pound",)) + ("lb", "lbs"), "oz": _plurals(("ounce",)) + ("oz",), "t": _plurals(("ton", "tonne"))}},
    "volume unit": {"anchor": "before", "members": {
        "ml": _plurals(("millilitre", "milliliter")) + ("ml",), "l": _plurals(("litre", "liter")),
        "gallon": _plurals(("gallon",)), "pint": _plurals(("pint",)), "quart": _plurals(("quart",)), "cup": _plurals(("cup",)),
        "tsp": _plurals(("teaspoon",)) + ("tsp",), "tbsp": _plurals(("tablespoon",)) + ("tbsp",)}},
    "currency": {"anchor": "before", "members": {
        "dollar": _plurals(("dollar",)), "euro": _plurals(("euro",)), "yen": ("yen",), "yuan": ("yuan",),
        "rupee": _plurals(("rupee",)), "franc": _plurals(("franc",))}},
    "scale": {"anchor": "before", "members": {
        "hundred": _plurals(("hundred",)), "thousand": _plurals(("thousand",)), "million": _plurals(("million",)) + ("mn",),
        "billion": _plurals(("billion",)) + ("bn",), "trillion": _plurals(("trillion",))}},
    "bound": {"anchor": "after", "negatable": True, "members": {
        "greater": ("more than", "over", "above", "greater than", "upwards of", "in excess of", "exceeding"),
        "less": ("less than", "fewer than", "under", "below", "nearly", "almost", "just under"),
        "at least": ("at least", "no less than", "no fewer than", "a minimum of"),
        "at most": ("at most", "up to", "no more than", "a maximum of"),
        "about": ("about", "around", "approximately", "roughly", "some", "an estimated", "close to"),
        "exactly": ("exactly", "precisely")},
        # (the answer's, the source's): which bounds contradict each other; an exact number for a rough one is a claim
        # the source does not make, a rough one for an exact one is not.
        "contrary": {("greater", "less"), ("less", "greater"), ("at least", "at most"), ("at most", "at least"), ("exactly", "about")}},
    "compass": {"anchor": None, "members": {
        "north": ("north", "northern", "northward", "northwards", "northbound"), "south": ("south", "southern", "southward", "southwards", "southbound"),
        "east": ("east", "eastern", "eastward", "eastwards", "eastbound"), "west": ("west", "western", "westward", "westwards", "westbound"),
        "northeast": ("northeast", "north-east", "northeastern"), "northwest": ("northwest", "north-west", "northwestern"),
        "southeast": ("southeast", "south-east", "southeastern"), "southwest": ("southwest", "south-west", "southwestern")},
        "broader": {"north": {"northeast", "northwest"}, "south": {"southeast", "southwest"}, "east": {"northeast", "southeast"},
                    "west": {"northwest", "southwest"}}},
    "place": {"anchor": None, "members": {
        "inside": ("inside", "indoors", "indoor"), "outside": ("outside", "outdoors", "outdoor"), "upstairs": ("upstairs",),
        "downstairs": ("downstairs",), "uptown": ("uptown",), "downtown": ("downtown",), "upstream": ("upstream",),
        "downstream": ("downstream",), "uphill": ("uphill",), "downhill": ("downhill",)},
        "contrary": {("inside", "outside"), ("outside", "inside"), ("upstairs", "downstairs"), ("downstairs", "upstairs"),
                     ("uptown", "downtown"), ("downtown", "uptown"), ("upstream", "downstream"), ("downstream", "upstream"),
                     ("uphill", "downhill"), ("downhill", "uphill")}},
    "gender": {"anchor": None, "near": True, "members": {
        "male": ("he", "him", "his", "himself", "man", "men", "boy", "boys", "mr", "king", "kings", "male", "males", "son", "sons",
                 "brother", "brothers", "father", "fathers", "husband", "husbands", "boyfriend", "boyfriends", "gentleman",
                 "gentlemen", "actor", "actors", "prince", "princes", "uncle", "uncles", "nephew", "nephews", "grandson",
                 "grandsons", "grandfather", "grandfathers", "dad", "chairman", "spokesman", "businessman"),
        "female": ("she", "her", "hers", "herself", "woman", "women", "girl", "girls", "mrs", "ms", "queen", "queens",
                   "female", "females", "daughter", "daughters", "sister", "sisters", "mother", "mothers", "wife", "wives",
                   "girlfriend", "girlfriends", "lady", "ladies", "actress", "actresses", "princess", "princesses", "aunt",
                   "aunts", "niece", "nieces", "granddaughter", "granddaughters", "grandmother", "grandmothers", "mom",
                   "mum", "chairwoman", "spokeswoman", "businesswoman")}},
    "family": {"anchor": None, "near": True, "members": {
        "father": _plurals(("father", "dad", "daddy")), "mother": _plurals(("mother", "mom", "mum", "mommy", "mummy")),
        "son": _plurals(("son",)), "daughter": _plurals(("daughter",)), "brother": _plurals(("brother",)),
        "sister": _plurals(("sister",)), "husband": _plurals(("husband",)), "wife": ("wife", "wives"),
        "uncle": _plurals(("uncle",)), "aunt": _plurals(("aunt", "auntie")), "nephew": _plurals(("nephew",)),
        "niece": _plurals(("niece",)), "cousin": _plurals(("cousin",)), "grandfather": _plurals(("grandfather", "grandpa")),
        "grandmother": _plurals(("grandmother", "grandma", "granny")), "grandson": _plurals(("grandson",)),
        "granddaughter": _plurals(("granddaughter",)), "parent": _plurals(("parent",)), "child": ("child", "children", "kid", "kids"),
        "sibling": _plurals(("sibling",)), "spouse": _plurals(("spouse", "partner")), "grandparent": _plurals(("grandparent",)),
        "grandchild": ("grandchild", "grandchildren")},
        "broader": {"parent": {"father", "mother"}, "child": {"son", "daughter"}, "sibling": {"brother", "sister"},
                    "spouse": {"husband", "wife"}, "grandparent": {"grandfather", "grandmother"},
                    "grandchild": {"grandson", "granddaughter"}}},
    "job": {"anchor": None, "near": True, "members": {
        "president": _plurals(("president",)), "vice president": _plurals(("vice president", "vice-president")),
        "prime minister": _plurals(("prime minister",)), "finance minister": _plurals(("finance minister", "chancellor of the exchequer")),
        "foreign minister": _plurals(("foreign minister", "foreign secretary")), "chairman": ("chairman", "chairmen", "chairwoman", "chairwomen", "chairperson", "chairpersons"),
        "vice chairman": ("vice chairman", "vice-chairman", "deputy chairman"), "chief executive": ("chief executive", "chief executives", "chief executive officer", "ceo", "ceos", "managing director", "managing directors"),
        "cfo": ("chief financial officer", "cfo", "cfos", "finance director"), "coo": ("chief operating officer", "coo"),
        "founder": _plurals(("founder", "co-founder", "cofounder")), "treasurer": _plurals(("treasurer",)),
        "owner": _plurals(("owner",)), "manager": _plurals(("manager",)),
        "producer": _plurals(("producer",)), "director": _plurals(("director",)), "actor": ("actor", "actors", "actress", "actresses"),
        "singer": _plurals(("singer", "vocalist", "frontman", "frontwoman")), "drummer": _plurals(("drummer",)),
        "guitarist": _plurals(("guitarist",)), "bassist": _plurals(("bassist",)), "mayor": _plurals(("mayor",)),
        "governor": _plurals(("governor",)), "senator": _plurals(("senator",)), "congressman": ("congressman", "congressmen", "congresswoman", "congresswomen"),
        "judge": _plurals(("judge",)), "prosecutor": _plurals(("prosecutor",)), "lawyer": _plurals(("lawyer", "attorney", "solicitor", "barrister")),
        "doctor": _plurals(("doctor", "physician")), "surgeon": _plurals(("surgeon",)), "nurse": _plurals(("nurse",)),
        "teacher": _plurals(("teacher",)), "professor": _plurals(("professor",)), "student": _plurals(("student", "pupil")),
        "coach": ("coach", "coaches"), "captain": _plurals(("captain", "skipper")), "goalkeeper": _plurals(("goalkeeper", "keeper")),
        "striker": _plurals(("striker",)), "defender": _plurals(("defender",)), "midfielder": _plurals(("midfielder",)),
        "chef": _plurals(("chef",)), "waiter": ("waiter", "waiters", "waitress", "waitresses"), "bartender": _plurals(("bartender",)),
        "author": _plurals(("author", "writer")), "editor": _plurals(("editor",)), "reporter": _plurals(("reporter", "journalist", "correspondent")),
        "spokesman": ("spokesman", "spokesmen", "spokeswoman", "spokeswomen", "spokesperson", "spokespeople"),
        "pilot": _plurals(("pilot",)), "passenger": _plurals(("passenger",))},
        # A word for a narrower one, and pairs too close to judge (a football club's manager is its coach).
        "broader": {"doctor": {"surgeon"}, "teacher": {"professor"}, "manager": {"coach", "director"}, "coach": {"manager"},
                    "director": {"manager", "producer"}, "producer": {"director"}, "owner": {"founder"}, "founder": {"owner"}}},
    "part of day": {"anchor": None, "members": {
        "morning": _plurals(("morning",)), "afternoon": _plurals(("afternoon",)), "evening": _plurals(("evening", "night")) + ("tonight",),
        "midnight": ("midnight",), "noon": ("noon", "midday")}},
    "meal": {"anchor": None, "members": {
        "breakfast": _plurals(("breakfast",)), "brunch": ("brunch", "brunches"), "lunch": ("lunch", "lunches", "luncheon"),
        "dinner": _plurals(("dinner", "supper"))}},
    "season": {"anchor": None, "members": {
        "spring": ("spring", "springs", "springtime"), "summer": _plurals(("summer",)) + ("summertime",),
        "autumn": _plurals(("autumn",)), "winter": _plurals(("winter",)) + ("wintertime",)}},
    "frequency": {"anchor": None, "members": {
        "hourly": ("hourly",), "daily": ("daily",), "weekly": ("weekly",), "monthly": ("monthly",), "quarterly": ("quarterly",),
        "yearly": ("yearly", "annual", "annually")}},
    "day": {"anchor": None, "members": {
        "yesterday": ("yesterday",), "today": ("today",), "tomorrow": ("tomorrow",)}},
    "weekday": {"anchor": None, "cased": True, "members": {
        d.lower(): (d, d + "s") for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")}},
    "month": {"anchor": None, "cased": True, "members": {
        m.lower(): (m,) for m in ("January", "February", "March", "April", "May", "June", "July", "August", "September",
                                   "October", "November", "December")}},
    "cause": {"anchor": None, "negatable": True, "members": {
        "because": ("because of", "due to", "thanks to", "owing to", "as a result of", "on account of", "because"),
        "despite": ("despite", "in spite of", "regardless of", "notwithstanding", "although", "even though", "though"),
        "caused": ("caused", "causes", "cause", "led to", "leads to", "lead to", "resulted in", "results in", "result in",
                   "triggered", "triggers", "sparked", "contributed to", "contributes to"),
        "prevented": ("prevented", "prevents", "prevent", "stopped", "stops", "averted", "averts", "avoided", "avoids")},
        "contrary": {("because", "despite"), ("despite", "because"), ("caused", "prevented"), ("prevented", "caused")}},
}


class Token(NamedTuple):
    start: int
    end: int
    text: str  # as written
    norm: str  # lower case; a number's digits without commas or trailing zeros; a number word as its digits


class Phrase(NamedTuple):
    first: int  # token indices [first, last)
    last: int
    family: str
    member: str


class MismatchCheck(NamedTuple):
    kind: str = ""  # the family, or "swap"
    spans: tuple[tuple[int, int], ...] = ()  # in the answer sentence's own offsets
    original: str = ""
    replacement: str = ""
    evidence: str = ""
    detail: str = ""

    @property
    def confirmed(self) -> bool:
        return bool(self.kind)


def _norm(word: str) -> str:
    if word[:1].isdigit():
        value = word.replace(",", "")
        if "." in value:
            value = value.rstrip("0").rstrip(".")
        return value.lstrip("0") or "0"
    word = word.lower().replace("’", "'")
    return word[:-2] if word.endswith("'s") else word  # "the owner's permission": the owner


def tokenize(text: str) -> list[Token]:
    return [Token(m.start(), m.end(), m.group(), _norm(m.group())) for m in _TOKEN.finditer(text)]


def _is_number(token: Token | None) -> bool:
    return token is not None and (token.norm[:1].isdigit() or token.norm in _NUMBER_WORDS and token.norm not in ("a", "an"))


def _number(token: Token) -> str:
    return _NUMBER_WORDS.get(token.norm, token.norm)


@lru_cache(maxsize=1)
def _lookup() -> dict[tuple[str, ...], list[tuple[str, str, bool]]]:
    """Phrase (lower-case words) -> [(family, member, written with a capital)]."""
    table: dict[tuple[str, ...], list[tuple[str, str, bool]]] = {}
    for family, spec in FAMILIES.items():
        for member, phrases in spec["members"].items():
            for phrase in phrases:
                key = tuple(_norm(w) for w in re.findall(r"[A-Za-z]+(?:['’][a-z]+)?", phrase))
                if (family, member, bool(spec.get("cased"))) not in table.get(key, []):
                    table.setdefault(key, []).append((family, member, bool(spec.get("cased"))))
    return table


def phrases(tokens: list[Token]) -> list[Phrase]:
    """Every family word or phrase of the tokens, the longest at each place (so "vice president" is not "president")."""
    table, found, i = _lookup(), [], 0
    while i < len(tokens):
        for n in range(min(MAX_PHRASE, len(tokens) - i), 0, -1):
            key = tuple(t.norm for t in tokens[i : i + n])
            hits = [h for h in table.get(key, []) if not h[2] or tokens[i].text[:1].isupper()]
            if hits:
                found += [Phrase(i, i + n, family, member) for family, member, _ in hits]
                i += n
                break
        else:
            i += 1
    return found


def _contrary(family: str, answer: str, source: str) -> bool:
    spec = FAMILIES[family]
    if answer == source:
        return False
    if "contrary" in spec:
        return (answer, source) in spec["contrary"]
    # A broader word for a narrower one is no error; a narrower one for a broader one is left to the other checks.
    broader = spec.get("broader", {})
    return source not in broader.get(answer, set()) and answer not in broader.get(source, set())


def _content(token: Token | None) -> bool:
    return token is not None and token.norm not in STOP_WORDS and not token.norm.isdigit()


_POSSESSIVES = {"my", "your", "his", "her", "its", "our", "their"}


def _possessive(token: Token) -> bool:
    return token.norm in _POSSESSIVES or token.text.lower().replace("’", "'").endswith("'s")


def _beside(a: list[Token], i: int, b: list[Token], j: int) -> bool:
    """a[i] and b[j] are both there and the same word."""
    return 0 <= i < len(a) and 0 <= j < len(b) and a[i].norm == b[j].norm


def _same_place(a: list[Token], p: Phrase, b: list[Token], q: Phrase) -> bool:
    """The two phrases stand in the same place: for a unit, scale word or bound, the same number beside them and the
    same word around the two; otherwise a content word next to both (one word away at most, on the same side; right
    next to them for a person's tie, gender or job, whose words depend on whom they are about), or the same word right
    before and right after."""
    anchor = FAMILIES[p.family]["anchor"]
    if anchor == "before":
        x, y = (a[p.first - 1] if p.first else None), (b[q.first - 1] if q.first else None)
        if _is_number(x) and _is_number(y):
            # "lasted 30 minutes", not "1/2 cup of water" for "1/2 teaspoon ground turmeric"; a different number is
            # another value, perhaps the same in other units ("a week" for "seven days"), left to the other checks.
            return _number(x) == _number(y) and (_beside(a, p.first - 2, b, q.first - 2) or _beside(a, p.last, b, q.last))
        if p.family != "scale" or _is_number(x) or _is_number(y):
            return False  # a unit without its number ("months after" for "weeks after") says too little
        # A scale word without a number ("thousands of migrants"): its words around, as below.
    if anchor == "after":  # a bound only bounds a number: "over" and "under" are otherwise places
        x, y = (a[p.last] if p.last < len(a) else None), (b[q.last] if q.last < len(b) else None)
        return (_is_number(x) and _is_number(y) and _number(x) == _number(y)
                and (_beside(a, p.first - 1, b, q.first - 1) or _beside(a, p.last + 1, b, q.last + 1)))
    left = lambda s, f, k: s[f - k] if f - k >= 0 else None
    right = lambda s, l, k: s[l + k - 1] if l + k - 1 < len(s) else None
    if p.family == "family":
        # Whose relative: the same possessive right before ("her nephew" for "her niece"), not any same word ("Duggar
        # son" for "her brother"; "41-year-old mother" for "21-year-old son", found on RAGTruth dev, D-342).
        l1, l2 = left(a, p.first, 1), left(b, q.first, 1)
        if None in (l1, l2) or l1.norm != l2.norm or not _possessive(l1):
            return False
    for k in (1,) if FAMILIES[p.family].get("near") else (1, 2):
        x, y = left(a, p.first, k), left(b, q.first, k)
        if _content(x) and y is not None and x.norm == y.norm:
            return True
        x, y = right(a, p.last, k), right(b, q.last, k)
        if _content(x) and y is not None and x.norm == y.norm:
            return True
    # Otherwise the same word right before (or both open their sentence) and the same word right after.
    l1, l2, r1, r2 = left(a, p.first, 1), left(b, q.first, 1), right(a, p.last, 1), right(b, q.last, 1)
    same_left = (l1 is None and l2 is None) or (None not in (l1, l2) and l1.norm == l2.norm)
    return same_left and None not in (r1, r2) and r1.norm == r2.norm


def _said(a: list[Token], p: Phrase, b: list[Token], q: Phrase) -> bool:
    """A source sentence may say what the answer says: its word in the same place or with the same word right before or
    right after it; a month or a weekday anywhere ("in December 2023" from "on December 15, 2023")."""
    if FAMILIES[p.family].get("cased"):
        return True
    return _same_place(a, p, b, q) or _beside(a, p.first - 1, b, q.first - 1) or _beside(a, p.last, b, q.last)


def _negated(tokens: list[Token]) -> bool:
    return any(t.norm in _NEGATIONS or t.norm.endswith("n't") for t in tokens)


def _shared(words: set[str], other: str) -> float:
    return len(words & content_words(other)) / max(len(words), 1)


def _candidates(sentence: str, sources: list[str], scores) -> list[int]:
    return [i for i in sorted(range(len(sources)), key=lambda i: -scores[i])[:CANDIDATES] if scores[i] > 0]


def _text(tokens: list[Token], sentence: str, first: int, last: int) -> str:
    return sentence[tokens[first].start : tokens[last - 1].end]


def changed_word(sentence: Sentence, sources: list[str], scores, source_tokens: list[list[Token]]) -> MismatchCheck:
    """A family word of the answer sentence whose place in a source sentence it restates holds another of the family."""
    a = tokenize(sentence.text)
    words = content_words(sentence.text)
    if len(words) < MIN_WORDS:
        return MismatchCheck()
    own = phrases(a)
    if not own:
        return MismatchCheck()
    source_phrases = [phrases(t) for t in source_tokens]
    for i in _candidates(sentence.text, sources, scores):
        b, theirs, shared = source_tokens[i], source_phrases[i], _shared(words, sources[i])
        for p in own:
            if shared < (MIN_SHARED_NUMBER if FAMILIES[p.family]["anchor"] else MIN_SHARED):
                continue
            if any(q.family == p.family and q.member == p.member for q in theirs):
                continue  # the source sentence says it too, somewhere: an exchange, if anything (swapped)
            if FAMILIES[p.family].get("negatable") and _negated(a) != _negated(b):
                continue  # "less than" for "did not have more than", "to prevent" for "do not ... as this can cause"
            for q in theirs:
                if q.family != p.family or not _contrary(p.family, p.member, q.member) or not _same_place(a, p, b, q):
                    continue
                # No sentence of the sources says what the answer says there.
                if any(r.family == p.family and r.member == p.member and _said(a, p, t, r)
                       for t, found in zip(source_tokens, source_phrases) for r in found):
                    continue
                said, there = _text(a, sentence.text, p.first, p.last), _text(b, sources[i], q.first, q.last)
                return MismatchCheck(
                    p.family, ((a[p.first].start, a[p.last - 1].end),), said, there, sources[i],
                    f'"{said}" where the source sentence it restates has "{there}"',
                )
    return MismatchCheck()


class Item(NamedTuple):
    first: int
    last: int
    kind: str
    key: tuple[str, ...]


def _items(tokens: list[Token], sentence: Sentence, names: list[tuple[int, int, str]]) -> list[Item]:
    """The numbers (years apart, shares apart) and the names of the sentence, as token ranges."""
    items = []
    for i, t in enumerate(tokens):
        if t.norm[:1].isdigit():
            after = sentence.text[t.end : t.end + 8].lower()
            kind = "year" if _YEAR.fullmatch(t.norm) else "share" if after.lstrip().startswith(("%", "per")) else "number"
            items.append(Item(i, i + 1, kind, (t.norm,)))
    for start, end, label in names:
        inside = [i for i, t in enumerate(tokens) if start <= sentence.start + t.start and sentence.start + t.end <= end]
        if inside and not any(tokens[i].norm[:1].isdigit() for i in inside):
            items.append(Item(inside[0], inside[-1] + 1, label, tuple(tokens[i].norm for i in inside)))
    return sorted(items)


def _find(tokens: list[Token], key: tuple[str, ...]) -> list[int]:
    n = len(key)
    return [i for i in range(len(tokens) - n + 1) if tuple(t.norm for t in tokens[i : i + n]) == key]


def _bound(seq: list[str], first: int, last: int, other: list[str], at: int, length: int) -> int:
    """How many of the words right before and right after the item at seq[first:last] are those around the item at
    other[at:at+length]."""
    before = first > 0 and at > 0 and seq[first - 1] == other[at - 1]
    after = last < len(seq) and at + length < len(other) and seq[last] == other[at + length]
    return before + after


def swapped(sentence: Sentence, sources: list[str], scores, source_tokens: list[list[Token]], names: list[tuple[int, int, str]]) -> MismatchCheck:
    """Two values or names of one kind exchanged: put back, each stands where a source sentence has it."""
    a = tokenize(sentence.text)
    words = content_words(sentence.text)
    if len(words) < MIN_WORDS:
        return MismatchCheck()
    items = _items(a, sentence, names)
    if len(items) < 2:
        return MismatchCheck()
    seq = [t.norm for t in a]
    for i in _candidates(sentence.text, sources, scores):
        if _shared(words, sources[i]) < MIN_SHARED_NUMBER:  # the two items tie the sentences, as a number does
            continue
        b = [t.norm for t in source_tokens[i]]
        for x in range(len(items)):
            for y in range(x + 1, len(items)):
                p, q = items[x], items[y]
                if p.kind != q.kind or p.key == q.key or p.last > q.first:
                    continue
                middle = {w for w in seq[p.last : q.first]}
                if not middle or middle <= _COORDINATION:
                    continue  # "20 and 30", "Smith and Jones": no order to get wrong
                at_p, at_q = _find(source_tokens[i], p.key), _find(source_tokens[i], q.key)
                if len(at_p) != 1 or len(at_q) != 1:
                    continue
                first, second = sorted([(at_p[0], len(p.key)), (at_q[0], len(q.key))])
                if set(b[first[0] + first[1] : second[0]]) <= _COORDINATION:
                    continue  # the source names them side by side ("Lauren Spierer and Dulce Alavez"): no order either
                # As written, p stands where the source has q and q where it has p, each by a word next to it, and
                # clearly better than each stands where the source has it ("25 minutes for rare and 22 minutes").
                there = [_bound(seq, p.first, p.last, b, at_q[0], len(q.key)), _bound(seq, q.first, q.last, b, at_p[0], len(p.key))]
                own = _bound(seq, p.first, p.last, b, at_p[0], len(p.key)) + _bound(seq, q.first, q.last, b, at_q[0], len(q.key))
                if 0 in there or sum(there) < own + 2:
                    continue
                back = seq[: p.first] + list(q.key) + seq[p.last : q.first] + list(p.key) + seq[q.last :]
                if _matched(back, b) < _matched(seq, b) + 2:
                    continue
                one, two = _text(a, sentence.text, p.first, p.last), _text(a, sentence.text, q.first, q.last)
                return MismatchCheck(
                    "swap", ((a[p.first].start, a[p.last - 1].end), (a[q.first].start, a[q.last - 1].end)), f"{one} … {two}",
                    f"{two} … {one}", sources[i], f'"{one}" and "{two}" are exchanged: the source sentence it restates has them the other way round',
                )
    return MismatchCheck()


def _matched(seq: list[str], other: list[str]) -> int:
    return sum(block.size for block in difflib.SequenceMatcher(None, seq, other, autojunk=False).get_matching_blocks())


def other_sign(sentence: str, sources: list[str], scores=None) -> MismatchCheck:
    """A number of the sentence that its source sentence has with the other sign: "5 degrees" for "-5 degrees" (quantities.py, D-407)."""
    order = None if scores is None else sorted(range(len(sources)), key=lambda i: -scores[i])[:SIGN_CANDIDATES]
    found = turned(sentence, sources, order)
    if found is None:
        return MismatchCheck()
    return MismatchCheck("sign", ((found.start, found.end),), found.original, found.replacement, found.evidence, f'"{found.original}" where the source sentence it restates has "{found.there}"')


def check_sample(sample: Sample, sentences: list[Sentence]) -> list[MismatchCheck]:
    from truth_guardian.symbolic import _ner

    texts = tuple(d.text for d in sample.documents if d.source != "question")
    sources, bm25 = _index(texts)
    if not sources:
        return [MismatchCheck() for _ in sentences]
    source_tokens = [tokenize(s) for s in sources]
    names = [(e.start_char, e.end_char, e.label_) for e in _ner()(sample.answer).ents if e.label_ in SWAPPED_NAMES]
    out = []
    for s in sentences:
        scores = bm25.scores(_singular(s.text))
        found = changed_word(s, sources, scores, source_tokens)
        if not found.confirmed:
            inside = [n for n in names if s.start <= n[0] and n[1] <= s.end]
            found = swapped(s, sources, scores, source_tokens, inside)
        if not found.confirmed:
            found = other_sign(s.text, sources, scores)
        out.append(found._replace(spans=tuple((s.start + x, s.start + y) for x, y in found.spans)) if found.confirmed else found)
    return out


def fixes(row: dict) -> list[Suggestion]:
    """A changed word as a Fix-it replacement: the source sentence's word in its place."""
    if not row.get("mis_confirmed") or row.get("mis_kind") == "swap" or not row.get("mis_spans"):
        return []
    start, end = row["mis_spans"][0]
    return [Suggestion(start, end, row["mis_original"], row["mis_replacement"] or None, row["mis_evidence"], "word", MISMATCH_SCORE)]
