"""Source sentences and their embeddings, computed once per unique document set and encoder (the last CACHED_SETS are kept);
and the evidence a person gives with an answer (D-387), cut into sentences and looked up word for word in the sources."""

import re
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
_WORDS = re.compile(r"\w+")
_ELLIPSIS = re.compile(r"\[?(?:\.{3,}|…)\]?")
_UNSPACED = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")  # scripts that write no space between words


class Evidence(NamedTuple):
    sentences: list[str]
    embeddings: np.ndarray


@lru_cache(maxsize=CACHED_SETS)
def _evidence(encode: Encoder, texts: tuple[str, ...]) -> Evidence:
    sentences = [s.text for t in texts for s in split_sentences(t)]
    return Evidence(sentences, encode(sentences) if sentences else np.zeros((0, 0)))


def evidence_for(sample: Sample, encode: Encoder) -> Evidence:
    return _evidence(encode, tuple(d.text for d in sample.documents))


def given_sentences(passages: list[str]) -> list[str]:
    """The sentences of the evidence given with an answer, each once."""
    return list(dict.fromkeys(s.text.strip() for passage in passages for s in split_sentences(passage)))


def _folded(text: str) -> str:
    return " ".join(_WORDS.findall(text.casefold()))


def _within(part: str, whole: str) -> int:
    """Where the words of part stand in whole, one after another, or -1 (both folded)."""
    return whole.find(part) if _UNSPACED.search(part) else f" {whole} ".find(f" {part} ")


def same_words(a: str, b: str) -> bool:
    """One of two texts holds the other, word for word; case, spaces and punctuation aside."""
    a, b = _folded(a), _folded(b)
    return bool(a and b) and (_within(a, b) >= 0 or _within(b, a) >= 0)


def misquotes(piece: str, sentence: str) -> bool:
    """The piece is the source sentence almost word for word, with a number or name that sentence does not have. The
    models read so small a change as the same thing (a year changed in a long sentence)."""
    from truth_guardian.symbolic import unmatched_atoms

    a, b = _folded(piece).split(), _folded(sentence).split()
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= SAME_SENTENCE and bool(unmatched_atoms(piece, sentence))


def quoted_from(piece: str, sample: Sample) -> int | None:
    """The position of the document that holds a given sentence word for word. An ellipsis may leave words out: its parts
    must then stand in one document, in order."""
    parts = [f for f in (_folded(x) for x in _ELLIPSIS.split(piece)) if f]
    for i, document in enumerate(sample.documents):
        rest, found = _folded(document.text), bool(parts)
        for part in parts:
            at = _within(part, rest)
            if at < 0:
                found = False
                break
            rest = rest[at + len(part):].lstrip() if _UNSPACED.search(part) else rest[at + len(part):].strip()
        if found:
            return i
    return None
