"""The language of each text the engine is given, so that every text goes to a check that can read it (D-137).

The language comes from the texts themselves, never from the interface's language: a page in Spanish may be checking an
English answer. English answers over English sources go to the English engine. Arabic, Chinese, French, Russian and
Spanish (the interface's other languages, Persian aside) go to the multilingual check, also when the answer and its
sources are in different ones of these. Persian answers over Persian sources go to the Persian check (persian.py,
D-230: the exact-word detector trained on PsiloQA on Kaggle); a Persian answer over sources in another language, or
another language over Persian sources, gets no verdict, since the detector was trained and measured on question,
passage and answer in one language, and the multilingual NLI model was not trained on Persian (XNLI has none). Every
other language gets no verdict either.

Told without a model: the script of the letters first; where several languages share a script, function words (the OCR
reader's lists, with question words and Cyrillic lists added here) and letters only one of them writes. A text too short
to tell, such as a number or a name, has no language of its own and takes the question's or the sources'. On XQuAD
(English, Arabic, Spanish, Russian, Chinese; the data these lists were tuned on, so a fresh set must confirm it) the
contexts are named right 99.6 to 100% of the time and the answers, told with their question, 99.9 to 100%.
"""

import re
import unicodedata
from collections import Counter
from typing import Literal, NamedTuple

from truth_guardian.media.contract import bcp47
from truth_guardian.media.ocr import FUNCTION_WORDS, OWN_LETTERS, SHARED_SCRIPTS, WORD

ENGLISH = "en"
MULTILINGUAL = ("ar", "es", "fr", "ru", "zh")
PERSIAN = "fa"  # its own check, over Persian sources only (D-230)
CHECKED = (ENGLISH, *MULTILINGUAL)
MIN_LETTERS = 4  # fewer letters than this say nothing about a language
MIN_WORDS = 4  # fewer words than this say nothing about which of a script's languages it is
# Below this many words, a short answer's own words may pick a neighbouring language ("a Portuguese king" read as
# Portuguese), so its language is told together with the question's words.
SURE_WORDS = 8
# A text in another language of the Latin script writes that language's small words all through it; an English form, table
# or list of names holds only a few that look like them ("217 E Anacapa St", "De La Vina", "Copy A"). Told by a smaller
# share of its words than this, a text has no language of its own (D-388): the owner's English bank form was told as
# Portuguese from 21 of its 512 words, and of RAGTruth train's 13,584 answers 342 got no check and 498 the multilingual
# one for a restaurant with a Spanish name; now 6 and 18 (dev's 18 and 66: none). On PsiloQA train the passages told
# right go from 78% to 84% in French and 84% to 89% in Italian, 88% to 78% in German, and stay 99% in Spanish and English.
CLEAR_SHARE = 0.2

# Unicode's name for a letter's script (the first word of the character's name) to a script.
SCRIPT_OF = {"LATIN": "Latin", "ARABIC": "Arabic", "CYRILLIC": "Cyrillic", "CJK": "Han", "HIRAGANA": "Kana", "KATAKANA": "Kana",
             "HANGUL": "Hangul", "GREEK": "Greek", "HEBREW": "Hebrew", "DEVANAGARI": "Devanagari", "THAI": "Thai"}
ONE_LANGUAGE = {"Hangul": "ko", "Greek": "el", "Hebrew": "he", "Thai": "th"}
# A Chinese or Japanese character carries about a word, a Hangul block a syllable: counted as this many letters, so a
# Chinese question with a Latin name in it ("Internet2与谁达成合作伙伴关系") stays Chinese.
WEIGHT = {"Han": 3, "Kana": 3, "Hangul": 2}
MORE_WORDS = {
    "eng": "what who when where which how did does do at from has have were an not or but its their there had his her they",
    "spa": "qué quién cuándo dónde cuál cómo lo al su sus más fue son pero le les este esta ha a o no",
    "fra": "qui quoi quand où quel quelle comment ce il elle sont ont été mais se ne son sa ses plus par d l été au aux ou leur "
           "cette ces deux sous entre après comme être",
    "por": "não são foi qual quem quando onde seu sua mais ao pelo pela é se das em por como à ou ser seus",
    "deu": "im dem des als für auch es aus er dass wurde bei nach einer um sind wie zum oder zur bis durch sein "
           "wurden einem eines über sie wird",
    "ita": "è al dal nel alla lo si da anche più ha dei delle nella sono stato stata dalla nei",
    "rus": "и в не на что с он я как это по но к из у за то от же так все она был для бы о кто где когда какой каком какое "
           "какая какие сколько почему его их том было были который которые также при после",
    "ukr": "і в не на що з як це та до у за від але так він вона був для або хто де коли який яка які скільки чому його їх "
           "було також після",
    "bul": "и в не на да е се за от че с са по като това той тя беше със кой къде кога какво колко защо ще",
    # Pashto's own words, none of them Persian's (D-256).
    "pus": "د په کې ده دی چې یې لپاره سره دا دې پر وي شوي ته",
}
ORDINAL = re.compile(r"\d+[-‑–]\w+")  # "99-й", "19-го": a number's ending, not a word of its own
WORDS = {code: set(f"{FUNCTION_WORDS.get(code, '')} {MORE_WORDS.get(code, '')}".split()) for code in {*FUNCTION_WORDS, *MORE_WORDS}}
# Letters one language of a shared script writes and its neighbours here do not. Typed Persian uses its own forms of
# yeh and kaf (ی ک), typed Arabic the Arabic ones (ي ك) and the closed taa (ة), which Persian keeps only in loanwords.
# Pashto writes letters Persian, Arabic and Urdu never do: a Pashto answer to a Persian question, learned online on the
# owner's computer, was told as no language at all (D-256).
OWN = {**OWN_LETTERS, "fas": OWN_LETTERS["fas"] + "یک", "ara": "يكة", "pus": "ټډړږښځڅڼۍې", "rus": "ыэё", "ukr": "іїєґ",
       "spa": "ñ¿¡", "por": "ãõ", "fra": "œ", "deu": "ß", "tur": "ğış"}
SHARED = {**SHARED_SCRIPTS, "Arabic": ["ara", "fas", "urd", "pus"], "Cyrillic": ["rus", "ukr", "bul"]}

Check = Literal["english", "multilingual", "persian"]


class Language(NamedTuple):
    code: str | None  # BCP 47 (en, ar, zh); None when the text is too short or the evidence ties
    script: str | None
    confidence: float  # the share of letters in that script, times the share of words that told the language


class Route(NamedTuple):
    check: Check | None  # None: no check reads these texts
    answer: str | None
    sources: list[str | None]
    why_not: str | None = None  # "language" (one is not checked) or "unknown_language" (the answer's could not be told)
    guessed: bool = False  # the language could not be told and was taken as the checked one its script most likely is


# A text too short to tell, in a script only one checked language writes among the likely ones, is taken as that one;
# Arabic script is never guessed, since it may be Persian.
GUESS = {"Latin": ENGLISH, "Cyrillic": "ru"}


def script(text: str) -> tuple[str | None, float]:
    """The script most letters are written in (by weight) and its share of them; None with fewer than MIN_LETTERS."""
    counts = Counter()
    for ch in text:
        if ch.isalpha():
            name = SCRIPT_OF.get(unicodedata.name(ch, "").split(" ")[0])
            counts[name] += WEIGHT.get(name, 1)
    letters = sum(counts.values())
    counts.pop(None, None)
    if letters < MIN_LETTERS or not counts:
        return None, 0.0
    best, n = counts.most_common(1)[0]
    if best == "Han" and counts["Kana"]:
        best, n = "Kana", n + counts["Kana"]  # Japanese writes Chinese characters among its kana
    return best, round(n / letters, 3)


def _shared(script_name: str, text: str) -> tuple[str | None, float]:
    """Function words plus letters only one language writes; None when the evidence is thin or tied."""
    words = [w.lower() for w in WORD.findall(ORDINAL.sub(" ", text))]
    if script_name == "Latin" and len(words) < MIN_WORDS:
        return None, 0.0
    scores = {}
    for code in SHARED[script_name]:
        hits = sum(w in WORDS.get(code, ()) for w in words)
        scores[code] = hits + 2 * min(3, sum(text.count(letter) for letter in OWN.get(code, "")))
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    (best, top), (_, second) = ranked[0], ranked[1]
    if top < 2 or top == second:
        return None, 0.0
    sure = round(min(1.0, top / max(1, len(words))), 3)
    if script_name == "Latin" and best != "eng" and sure < CLEAR_SHARE:
        return None, 0.0
    return best, sure


def detect(text: str) -> Language:
    name, share = script(text)
    if name is None:
        return Language(None, None, 0.0)
    if name == "Han":
        return Language("zh", name, share)
    if name == "Kana":
        return Language("ja", name, share)
    if name in ONE_LANGUAGE:
        return Language(ONE_LANGUAGE[name], name, share)
    if name not in SHARED:
        return Language(None, name, 0.0)
    code, sure = _shared(name, text)
    return Language(bcp47(code) if code else None, name, round(share * sure, 3) if code else 0.0)


def _sure(text: str) -> str | None:
    """The language of a text long enough for its words to tell it from its script's other languages."""
    found = detect(text)
    if found.script in SHARED and len(WORD.findall(text)) < SURE_WORDS:
        return None
    return found.code


def _source(text: str) -> str | None:
    """A source's language; none for a few Latin words, since a title in an English line ("Thomas Christensen wrote Como
    agua para chocolate") made it Portuguese, and no check was run (D-388)."""
    found = detect(text)
    short = found.script == "Latin" and found.code != ENGLISH and len(WORD.findall(text)) < SURE_WORDS
    return None if short else found.code


# The seven languages of the site, by name, for a model told which one to write in (D-256).
NAMES = {"en": "English", "ar": "Arabic", "zh": "Chinese", "fr": "French", "ru": "Russian", "es": "Spanish", "fa": "Persian"}


def told(text: str) -> str | None:
    """A question's language when it is sure: its script alone, or Arabic and Cyrillic told by their letters and words,
    Latin only with SURE_WORDS words, since function words alone took short French questions for Spanish (D-166)."""
    found = detect(text)
    if found.script == "Latin" and len(WORD.findall(text)) < SURE_WORDS:
        return None
    return found.code


def write_in(question: str) -> str | None:
    """The name of the language to tell a model to answer in: the question's, when it is sure and one of the site's (D-256)."""
    return NAMES.get(told(question) or "")


def same_language(question: str, answer: str) -> bool:
    """False only when the answer is surely in another language than the question (D-256): written in another script
    (with MIN_WORDS words, so a bare name or number is no language), or both told surely and differently. Asked in
    Persian after an English answer, the local model wrote that English answer again."""
    asked, said = detect(question), detect(answer)
    if asked.script and said.script and asked.script != said.script and len(WORD.findall(answer)) >= MIN_WORDS:
        return False
    question_is, answer_is = told(question), told(answer)
    return question_is is None or answer_is is None or question_is == answer_is


def readable_with(answer: str | None, sources: list[str | None]) -> list[bool]:
    """Which sources a check reads together with an answer in this language, as route() decides (D-256): English and
    the multilingual languages with each other, Persian with Persian alone; a source too short to tell goes with any."""
    if answer in CHECKED:
        return [code is None or code in CHECKED for code in sources]
    if answer == PERSIAN:
        return [code is None or code == PERSIAN for code in sources]
    return [False for _ in sources]


def route(answer: str, sources: list[str], question: str | None = None, hint: str | None = None) -> Route:
    """Which check reads these texts. The answer's language decides; a short answer is told together with the
    question, then with all the texts, then from `hint` (the language a media reader found in the file), and last
    guessed from the script (GUESS). Sources too short to tell on their own are left out of the decision."""
    found = [_source(s) for s in sources]
    language = _sure(answer) or (_sure(f"{question}\n{answer}") if question else None)
    everything = "\n".join([question or "", answer, *sources])
    if language is None:
        language = detect(everything).code or (hint.replace("_", "-").split("-")[0].lower() if hint else None)
    guessed = language is None
    if guessed:
        language = GUESS.get(script(everything)[0])
    if language is None:
        return Route(None, None, found, "unknown_language")
    every = {language, *(code for code in found if code)}
    if every <= {ENGLISH}:
        return Route("english", language, found, guessed=guessed)
    if every <= set(CHECKED):
        return Route("multilingual", language, found, guessed=guessed)
    if every == {PERSIAN}:
        return Route("persian", language, found, guessed=guessed)
    return Route(None, language, found, "language", guessed)
