"""Source sentences and their embeddings, computed once per unique document set and encoder (the last CACHED_SETS are kept);
and the evidence a person gives with an answer (D-387), cut into sentences and looked up word for word in the sources."""

import re
import unicodedata
from bisect import bisect_right
from collections.abc import Callable
from difflib import SequenceMatcher
from functools import lru_cache
from typing import NamedTuple

import numpy as np

from truth_guardian.schema import Sample
from truth_guardian.text import split_sentences

Encoder = Callable[[list[str]], np.ndarray]
CACHED_SETS = 64
MAX_GIVEN = 30  # sentences of given evidence that are checked
SAME_SENTENCE = 0.8  # how alike two sentences are, word by word, when one is the other with a detail changed
GIVEN = "evidence given"  # Document.source of evidence that stands in for the sources, when a person gives none
QUOTE_SENTENCES = 3  # a quote that spans more sentences of its source than this is shown with those that hold its parts alone
QUOTE_PARTS = 20  # a text with more dots than this is no quote
SHOWN_CHARS = 1_000  # a source's sentence grows over its line breaks up to this
WRAPPED_LINE = 40  # a line at least this long, with no full stop, may run on into the next (shorter in scripts without capitals)
_ELLIPSIS = re.compile(r"[\[(]?\s*(?:\.{3,}|…)\s*[\])]?")
_OTHER_DOTS = re.compile(r"\.(?:[ \u00a0]\.){2,}|。{2,}|⋯+")
_SCRIPTS = "\u3040-\u30ff\u3400-\u9fff"  # those that write no space between words
_UNSPACED = re.compile(f"[{_SCRIPTS}]")
_LETTER = rf"[^\W_{_SCRIPTS}]"
# The same character typed another way: full width, Persian and Arabic digits and letters, vowel marks, soft hyphens.
_TYPED = str.maketrans({
    **{chr(c): chr(c - 0xFEE0) for c in range(0xFF01, 0xFF5F)}, **{chr(zero + n): str(n) for zero in (0x660, 0x6F0) for n in range(10)},
    **dict.fromkeys([0xAD, 0x640, 0x670, *range(0x64B, 0x656)]), **dict(zip("￥‐‑×٪٫٬يك", "¥--x%.,یک")),
})
_MONEY = "$¢£¤¥؋฿﷼\u20a0-\u20cf"
_NUMBER = (r"(?<!\d)(?<!\d\s)(?:\d{1,2}(?: \d{3})+|\d{1,3}(?:[\u00a0\u202f]\d{3})+)(?:[.,]\d+)?(?!\s?\d)"  # 1 200
           r"|\d+\s\d/\d\d?(?![\d/])|\d+\s?[¼½¾⅐-⅞]|(?<![\w.)\]])\.\d+|\d+(?:[.,:/،]\d+)*(?:e[-−–+]\d+(?!\w))?")  # 1 1/2, .5, 1e-5
_COUNTED = r"درج[هةا]|درصد|سانتی|هزار|میلیون|میلیارد|تومان|ریال|دلار|یورو|بالم|ملیون|ملیار|ألف|دولار|[%°](?!\s?\d)"  # what a minus after its number stands before
# A number that may well be negative: of "Type -2" or "Covid -19" the dash is a hyphen with a space too many.
_MEASURE = re.compile(rf"\s?(?:{_COUNTED}|[{_MONEY}℃℉度点元万亿]|deg|[cfk]\b|celsius|fahrenheit|per ?cent|points?\b|thousand|mil|bil|tril|grados?\b|градус|процент|тыс|млн|млрд)")
_AFTER = r"(?=\s+[\u0600-\u06ff]|\s*[.،؛]|\s*$)"  # Persian words, or the end
# A number is one word with its sign and its percent sign, and every symbol (a currency, "+", "<", a tick) is a word: "5 degrees"
# is not what "-5 degrees" or "0.5 degrees" says (D-403). Persian and Arabic may write the minus after the number.
_WORDS = re.compile(
    rf"(?P<first>[-−–]?%\s?(?=[-−–]?\.?\d))?(?:(?P<dash>[-−–])[ \u00a0\u202f]?)?(?:(?P<money>[{_MONEY}])\s?(?P<dash2>[-−–])?)?(?P<number>{_NUMBER})"
    rf"(?P<unit>(?:(?!\d){_LETTER})*)(?P<percent>\s?%|(?=\s?[-–]\s?\d+(?:[.,]\d+)*\s?%))?(?P<after>[-−–](?=\s*(?:{_COUNTED}))|(?<=%)[-−–]{_AFTER}|(?(first)[-−–]{_AFTER}|(?!)))?"
    rf"|[{_SCRIPTS}]+|{_LETTER}+|={{3,}}|[!<>=]=|(?<=[^\W\d_])(?<![^\W\d_]{{5}})(?P<ends>[-−])(?=[\s.,;:!?)]|$)|[^\w\s]"
)
_SAME_SIGN = {"!=": "≠", "<=": "≤", ">=": "≥", "==": "="}
_NO_WORD = set("|°©®™◦■□▪▫●○◆◇►▶▸➢➤\ufffd")  # symbols that only set a text out
_QUOTED_LINE = re.compile(r"^[ \t]*(?:>[ \t]+|>(?=[^\s\d.$]))+", re.MULTILINE)  # an e-mail's or markdown's
_THOUSANDS = re.compile(r"\d{1,3}(?:[,،\s]\d{3})+(?!\d)")
_UNIT = r"(?:[ap]\.?m|[kcmnµ]?m|[kmµ]?g|m?l|km/?h|mph|ft|in|lbs?|oz|yd|mi|hrs?|h|min|s(?:ec)?|[ckf]|bn|mn|[kmg]?w|[kmgt]b|usd|eur|gbp)\.?"
_MEASURED = re.compile(rf"(?:[\d%°℃℉{_MONEY}]|°[cfk]|\d\s?{_UNIT})$")  # a number, with its unit, that a dash joins to the next


class Evidence(NamedTuple):
    sentences: list[str]
    embeddings: np.ndarray


class Quote(NamedTuple):
    """Where a given sentence stands word for word."""

    document: int  # the position of its source
    text: str  # the source's own sentences that hold it
    cut: bool  # its dots stand for words the source has there


@lru_cache(maxsize=CACHED_SETS)
def _evidence(encode: Encoder, texts: tuple[str, ...]) -> Evidence:
    sentences = [s.text for t in texts for s in split_sentences(t)]
    return Evidence(sentences, encode(sentences) if sentences else np.zeros((0, 0)))


def evidence_for(sample: Sample, encode: Encoder) -> Evidence:
    return _evidence(encode, tuple(d.text for d in sample.documents))


def given_sentences(passages: list[str]) -> list[str]:
    """The sentences of the evidence given with an answer, each once."""
    return list(dict.fromkeys(s.text.strip() for passage in passages for s in split_sentences(_OTHER_DOTS.sub("…", passage))))


def _minus(text: str, at: int, end: int) -> tuple[bool, bool]:
    """Whether the dash at this place, before a number that ends at end, is its minus sign, and whether that is sure.
    After another number or its unit it joins the two, after a letter it belongs to the word, and one whose fellow closes
    the phrase sets it off; one that begins a line may only count it, and one with a space after it may be a dash."""
    dash, spaced, before = text[at], text[at + 1].isspace(), text[max(0, at - 16):at]
    close = before.rstrip(" \t\u00a0\u202f")
    unit = re.search(rf"\d\s?([{_SCRIPTS}]{{1,2}})$", close)
    measured = _MEASURED.search(close) or unit and text[end:].startswith(unit[1])  # 3月-5月, but not 1月-5℃
    if not close or close.endswith("\n"):
        return dash == "−" or not spaced, dash == "−"
    if close == before:
        if close[-1] in "-−–":
            return bool(_MEASURED.search(close[:-1])), True
        if measured or not _UNSPACED.match(close[-1]) and (close[-1].isalnum() or close[-1] in "_)]}»”’"):
            return False, True
    elif measured:  # "1998 -2004" joins, but "-5 -3" stands in a table's row
        years = re.search(r"(?<!\d)\d{4}$", close) and re.match(r"\d{4}(?!\d)", text[at + 1:at + 6])
        return not (spaced or years and 1000 <= int(close[-4:]) < int(years[0]) <= 2100), False
    if re.match(rf"[^\n{dash}]{{0,60}}?\w{' ?' if spaced else ''}{dash}(?=[\s,.;:)]|$)", text[end:end + 80]):
        return dash != "–" and not spaced, False
    return True, dash == "−" or not spaced and bool("." in text[at:end] or _MEASURE.match(text, end) or text[at + 1] in _MONEY)


def _words(text: str) -> list[tuple[str, bool]]:
    """The words of a text, case and punctuation aside; beside each number, whether it is sure that it has the sign it
    carries, or none."""
    text, words = re.sub(r"\+\s?/\s?[-−–]", "±", _QUOTED_LINE.sub("", text.casefold().translate(_TYPED))), []
    for m in _WORDS.finditer(text):
        word = "−" if m["ends"] else _SAME_SIGN.get(m.group(), m.group())  # O-, HIV-
        if not m["number"]:
            if word[0].isalnum() or word in "‰′″" or len(word) == 1 and unicodedata.category(word) in ("Sm", "Sc", "So") and word not in _NO_WORD:
                words.append((word, True))
            continue
        if m["dash2"] or m["dash"] and m["first"]:
            minus, sure = True, True
        elif m["first"] and m["first"][0] != "%":
            minus, sure = _minus(text, m.start("first"), m.end())
            sure = sure and minus
        elif m["dash"]:
            minus, sure = _minus(text, m.start("dash"), m.end())
            sure = sure and minus
        else:
            listed = not text[text.rfind("\n", 0, m.start()) + 1:m.start()].strip()  # "5- " may only count a line
            minus, sure = bool(m["after"]), not m["after"] or not listed and bool(_MEASURE.match(text, m.end("after")))
        if m["money"]:
            words.append((m["money"], True))
        number = _THOUSANDS.sub(lambda n: re.sub(r"\D", "", n.group()), m["number"], count=1) if _THOUSANDS.match(m["number"]) else m["number"]
        number = re.sub(r"\s?(?=[¼½¾⅐-⅞])|\s", "_", re.sub("[−–]", "-", "0" + number if number[0] == "." else number))
        words.append((f"{'-' if minus else ''}{number}{'%' if m['first'] or m['percent'] is not None else ''}", sure))
        if m["unit"]:
            words.append((m["unit"], True))
    return words


def _folded(text: str) -> str:
    return " ".join(word for word, _ in _words(text))


def _within(part: str, whole: str, start: int = 0) -> int:
    """Where the words of part stand in whole from start on, one after another, or -1 (both folded). A word is taken whole;
    where words have no space between them, part may begin or end inside a run of them."""
    if not part:
        return -1
    head, tail = _UNSPACED.match(part[0]), _UNSPACED.match(part[-1])
    while (at := whole.find(part, start)) >= 0:
        after = at + len(part)
        if (head or at == 0 or whole[at - 1] == " ") and (tail or whole[after:after + 1] in ("", " ")):
            return at
        start = at + 1
    return -1


def holds(whole: str, part: str) -> bool:
    """A text holds another word for word; case, spaces and punctuation aside."""
    return _within(_folded(part), _folded(whole)) >= 0


def same_words(a: str, b: str) -> bool:
    """One of two texts holds the other, word for word."""
    return holds(a, b) or holds(b, a)


def _sign_turned(a: list[tuple[str, bool]], b: list[tuple[str, bool]]) -> bool:
    """The words of one text stand in the other but for the sign of a number, where both are sure of it."""
    a, b = sorted((a, b), key=len)
    bare = lambda words: [word.removeprefix("-") for word, _ in words]
    ours, theirs = bare(a), bare(b)
    places = [list(zip(a, b[i:])) for i in range(len(b) - len(a) + 1) if theirs[i:i + len(a)] == ours] if a else []
    differ = [[x[1] and y[1] for x, y in place if x[0] != y[0]] for place in places]
    return bool(differ) and all(differ) and any(all(signs) for signs in differ)


def misquotes(piece: str, sentence: str) -> bool:
    """The piece is the source sentence with the sign of a number turned round, or almost word for word that sentence, with
    a number or name it does not have. The models read so small a change as the same thing (a year changed in a long
    sentence)."""
    from truth_guardian.symbolic import unmatched_atoms

    a, b = _words(piece), _words(sentence)
    if _sign_turned(a, b):
        return True
    if SequenceMatcher(None, [word for word, _ in a], [word for word, _ in b], autojunk=False).ratio() < SAME_SENTENCE:
        return False
    piece, sentence = piece.translate(_TYPED), sentence.translate(_TYPED)
    # 10.30 and 10:30, 3,5 and 3.5, or the 8/5 and 8٫5 of Persian, may be one number: the models say.
    figures = lambda text: {m.span(): re.split(r"[.,:/\s]", m.group()) for m in re.finditer(r"(?<!\d)\d{1,3}(?:\s\d{3})+(?!\d)|\d+(?:[.,:/]\d+)+", text)}
    ours, theirs = figures(piece), list(figures(sentence).values())
    written = lambda atom: any(start <= atom.start < end and number in theirs for (start, end), number in ours.items())
    return any(atom.kind != "number" or not written(atom) for atom in unmatched_atoms(piece, sentence))


def quote_parts(text: str) -> list[str]:
    """What stands between the dots of a quote."""
    return [x.strip() for x in _ELLIPSIS.split(text) if x.strip()]


def undotted(text: str) -> str:
    """A quote without its dots, as a sentence to be read."""
    return " ".join(" ".join(quote_parts(text)).split())


@lru_cache(maxsize=CACHED_SETS)
def _read(text: str) -> tuple[str, list[int], list[tuple[int, int]]]:
    """A source as one folded text, where each of its sentences begins there, and each one's place in the source."""
    folded, starts, places, at = [], [], [], 0
    for s in split_sentences(text):
        if words := _folded(s.text):
            folded.append(words)
            starts.append(at)
            places.append((s.start, s.end))
            at += len(words) + 1
    return " ".join(folded), starts, places


def _left_out(parts: list[str], found: list[int], whole: str) -> bool:
    """Words stand between the parts where they were found."""
    return any(whole[a + len(part):b].strip() for part, a, b in zip(parts, found, found[1:]))


class _Place(NamedTuple):
    """How near one another the parts of a quote stand, the nearest first."""

    cut: bool  # words are left out between them
    sentences: int  # how many sentences' ends lie between them
    inside: bool  # they stand inside a sentence that says more
    length: int


def _closest(parts: list[str], whole: str, starts: list[int]) -> tuple[_Place, list[int]] | None:
    """Where the parts stand in whole, in order and as near one another as they ever come; None when they do not."""
    best, start = None, 0
    while True:
        found, at = [], start
        for part in parts:
            at = _within(part, whole, at)
            if at < 0:
                return best
            found.append(at)
            at += len(part)
        for i in range(len(parts) - 2, -1, -1):  # each part as late as the one after it lets it
            while 0 <= (later := _within(parts[i], whole, found[i] + 1)) and later + len(parts[i]) <= found[i + 1]:
                found[i] = later
        first, last, end = bisect_right(starts, found[0]) - 1, bisect_right(starts, found[-1]) - 1, found[-1] + len(parts[-1])
        alone = starts[first] == found[0] and (end == len(whole) or end + 1 in starts[last:last + len(parts[-1]) + 2])
        place = _Place(_left_out(parts, found, whole), last - first, not alone, found[-1] - found[0])
        if best is None or place < best[0]:
            best = place, found
        if not place.cut and alone:
            return best  # nothing is nearer
        start = found[0] + 1


def quoted_from(piece: str, sample: Sample) -> Quote | None:
    """Where a given sentence stands word for word in the sources. An ellipsis may leave words out: its parts must then
    stand in one document, in order, and the one that leaves least out is told. What is left out may be the word that
    matters ("is … open" of "is not open"), so the quote says when words are missing, and brings the source's own
    sentences (D-403)."""
    parts = [f for f in (_folded(x) for x in quote_parts(piece)) if f]
    best = None
    for i, document in enumerate(sample.documents if 0 < len(parts) <= QUOTE_PARTS else []):
        whole, starts, _ = _read(document.text)
        place = _closest(parts, whole, starts)
        if place and (best is None or place[0] < best[0]):
            best = (*place, i)
    if best is None:
        return None
    place, found, i = best
    return Quote(i, _shown(sample.documents[i].text, parts, found), place.cut)


def _shown(text: str, parts: list[str], found: list[int]) -> str:
    """The source's own sentences that hold the parts, as they stand there; far ones with dots between them."""
    _, starts, places = _read(text)
    sentence = lambda at: bisect_right(starts, at) - 1
    runs: list[list[int]] = []
    for part, at in zip(parts, found):
        first, last = _unwrapped(text, places, sentence(at), sentence(at + len(part) - 1))
        if runs and first <= runs[-1][1] + 1:
            runs[-1][1] = max(last, runs[-1][1])
        else:
            runs.append([first, last])
    if runs[-1][1] - runs[0][0] < QUOTE_SENTENCES:
        runs = [[runs[0][0], runs[-1][1]]]
    return " … ".join(text[places[a][0]:places[b][1]].strip() for a, b in runs)


def _unwrapped(text: str, places: list[tuple[int, int]], first: int, last: int) -> tuple[int, int]:
    """These sentences with the lines they run on from and into: a PDF breaks a sentence at each line's end, and the line
    above may hold its "not"."""

    def runs_on(i: int) -> bool:
        (_, end), (below, _) = places[i], places[i + 1]
        line, ahead = text[text.rfind("\n", 0, end) + 1:end].rstrip(), text[below:below + 8]
        if text[end:below].count("\n") != 1 or line.endswith(tuple(".!?。！？؟:;؛")) or re.match(r"\d+[.)\-]\s|[^\w(\[\"“«]", ahead):
            return False
        long = WRAPPED_LINE * 0.3 if _UNSPACED.search(line) else WRAPPED_LINE * 0.7 if re.search("[\u0590-\u08ff]", line) else WRAPPED_LINE
        return len(line) >= long or ahead.lstrip('([“«"')[:1].islower()

    while first > 0 and places[last][1] - places[first][0] < SHOWN_CHARS and runs_on(first - 1):
        first -= 1
    while last + 1 < len(places) and places[last][1] - places[first][0] < SHOWN_CHARS and runs_on(last):
        last += 1
    return first, last
