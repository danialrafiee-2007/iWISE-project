"""Documents cut into passages for retrieval, each with the page it came from.

A passage holds whole sentences up to MAX_WEIGHT and repeats the last sentence of the one before, so a fact split across a
boundary can still be found. Multilingual E5 reads 512 tokens, and MAX_WEIGHT leaves room for languages whose words take
several tokens. A line without sentence marks, such as a table row or a long list, is cut by words. MAX_TOKENS does the same
for what is written without spaces, such as the rows of a CSV file, each of which is one word (D-395).
"""

import re
from typing import NamedTuple

from truth_guardian.text import split_sentences

MAX_WEIGHT = 120
MAX_TOKENS = 600  # more than a passage of words takes in any of the seven languages
# Where a piece may be cut, the best first: a comma can stand inside a number, a dash inside a date.
_CUTS = [re.compile(p) for p in (r"\s+", r"[;|\]})>]", r",(?!\d)|(?<!\d),", r",", r"[^\w.٫٬]")]
OVERLAP = 1
_WIDE = re.compile("[぀-ヿ㐀-鿿]")
# Tokens of the local writer for one character, by script, from its own tokenizer on the project's documents (D-395). It
# takes every digit as a token by itself, and one of Persian, Arabic or another script as two.
_TOKENS = ((re.compile(r"[0-9０-９]"), 1.0), (re.compile(r"\d"), 2.0), (re.compile("[ﭐ-﷿ﹰ-ﻼ]"), 1.6), (re.compile("[A-Za-zÀ-ɏ]"), 0.28), (re.compile("[؀-ۿ‌]"), 0.68), (re.compile("[Ѐ-ӿ]"), 0.4), (_WIDE, 0.75))
_OTHER_TOKENS = 0.8


class Passage(NamedTuple):
    text: str
    page: int | None = None
    place: str | None = None  # where in a recording
    role: str | None = None  # how a media reader got it (media/contract.py)


def weight(text: str) -> int:
    """About how many words: Chinese and Japanese write without spaces, at about two characters a word."""
    return len(text.split()) + len(_WIDE.findall(text)) // 2


def within(piece: str) -> list[str]:
    """A piece of text in halves, and those in halves, until each is within MAX_TOKENS: cut between its words, or with no
    space in it after a semicolon, a bracket or a comma, so that a number is cut only where nothing else is."""
    if tokens(piece) <= MAX_TOKENS:
        return [piece]
    middle = len(piece) // 2
    marks = next(filter(None, ([m.end() for m in cut.finditer(piece, 0, len(piece) - 1)] for cut in _CUTS)), [middle])
    at = min(marks, key=lambda i: abs(i - middle))
    return [part for half in (piece[:at].strip(), piece[at:].strip()) if half for part in within(half)]


def tokens(text: str) -> int:
    """About how many tokens the local writer needs for a text. On pieces of a page or more in the seven languages it is
    between 0.86 and 1.6 times the true count, so a room planned with it needs a margin of one sixth."""
    total, left = 0.0, "".join(text.split())
    for characters, each in _TOKENS:
        without = characters.sub("", left)
        total += (len(left) - len(without)) * each
        left = without
    return round(total + len(left) * _OTHER_TOKENS)


def _pieces(sentence: str) -> list[str]:
    return [part for piece in _by_words(sentence) for part in within(piece)]


def _by_words(sentence: str) -> list[str]:
    if weight(sentence) <= MAX_WEIGHT:
        return [sentence]
    if _WIDE.search(sentence):
        size = (MAX_WEIGHT - 1) * 2
        return [sentence[i : i + size] for i in range(0, len(sentence), size)]
    words = sentence.split()
    return [" ".join(words[i : i + MAX_WEIGHT]) for i in range(0, len(words), MAX_WEIGHT)]


def _join(pieces: list[str]) -> str:
    return ("" if _WIDE.search(pieces[0]) else " ").join(pieces)


def passages(text: str, page: int | None = None) -> list[Passage]:
    out, current, used = [], [], 0
    for sentence in split_sentences(text):
        for piece in _pieces(sentence.text):
            size = weight(piece)
            full = lambda: used + size > MAX_WEIGHT or tokens(_join([*current, piece])) > MAX_TOKENS
            if current and full():
                out.append(Passage(_join(current), page))
                current = current[-OVERLAP:]
                used = sum(map(weight, current))
                if full():
                    current, used = [], 0
            current.append(piece)
            used += size
    if current:
        out.append(Passage(_join(current), page))
    return out
