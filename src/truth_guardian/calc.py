"""Calculations an answer makes from numbers, recomputed (C2).

An answer often states a number it worked out: "revenue grew 12% to $134 million" when the sources give $120 million
and $134 million, "a total of 57 people" when they list 25, 20 and 12, "two years after the 2012 attack", "6 x 10 =
60". Such a number is usually not in the sources, so the symbolic check calls it unsupported whether it is right or
wrong. This module recomputes it. A calculation the numbers bear out is verified, with its formula; one they do not is
flagged, with the right value as its Fix-it.

Only explicit calculation statements are read (a percent change, a total, a gap in years, written arithmetic), and
the operands are taken only from the answer sentence itself or from the source sentences it restates (word overlap of
MIN_OVERLAP, as in values.py). A calculation is called wrong only when its operands are unambiguous: written in the
answer sentence, or the only two (a change) or the only two to MAX_PARTS (a total) numbers of that kind in the one
source sentence it restates that has any. A change is read in the direction the answer states (from the smaller to the
larger value for a rise), so only its size is judged. Anything less clear is left alone: a finding is rare and precise
rather than a guess. A number the sources state is never treated as computed.
"""

import itertools
import re
from typing import NamedTuple

from truth_guardian.correct import Suggestion, _singular
from truth_guardian.polarity import _index
from truth_guardian.symbolic import _NUMBER_WORD, _SCALE, _SCALES, _SIMPLE_NUMBERS, _TEN_WORDS, _numbers_in, number_forms
from truth_guardian.text import Sentence
from truth_guardian.values import _kind, _words

MIN_OVERLAP = 0.5
TOP_SOURCES = 3
MAX_PARTS = 4
TOTALS_FROM_SOURCES = True  # a total may be checked against its restated source sentence (chosen on train)
HEDGE_SLACK = 0.1  # "about 12%": within 10% of the stated value, and at least one unit

_UP = r"increas\w*|ris(?:e|es|en|ing)|rose|gr[eo]w(?:s|n|ing)?|growth|gain\w*|jump\w*|climb\w*|surg\w*|soar\w*|up|higher|boost\w*"
_DOWN = r"decreas\w*|declin\w*|f[ae]ll(?:s|en|ing)?|drop\w*|down|cut|reduc\w*|lower|plung\w*|shr[iu]nk\w*|slump\w*|dipp?\w*"
_FILLER = r"(?:\s+(?:by|of|about|around|nearly|almost|roughly|some|more\s+than|over|less\s+than|under|just|only|an?|estimated))*"
_CHANGE_BEFORE = re.compile(rf"\b(?P<dir>{_UP}|{_DOWN}){_FILLER}\s*$", re.I)
_CHANGE_AFTER = re.compile(rf"^\s*(?:%|per\s?cent)\s+(?P<dir>{_UP}|{_DOWN})\b", re.I)
_LEVEL_AFTER = re.compile(r"^\s*(?:%|per\s?cent)?\s*(?:of\b|,?\s*(?:up|down)\s+from\b)", re.I)
_TOTAL_BEFORE = re.compile(
    r"\b(?:a\s+(?:combined\s+)?total\s+of|total(?:l?ing|l?ed)|in\s+all|altogether)\s*(?:about|around|nearly|almost|over|more\s+than|some)?\s*[$€£¥]?\s*$", re.I
)
_TOTAL_AFTER = re.compile(r"^\s*(?:[A-Za-z]+\s+){0,2}(?:in\s+total|in\s+all|altogether|combined)\b", re.I)
_YEARS_GAP = re.compile(r"\b(?P<n>\d{1,3}|[a-z]+(?:-[a-z]+)?)\s+years?\s+(?P<rel>later|after|afterwards|before|earlier|prior)\b", re.I)
_OPERAND = r"\d[\d,]*(?:\.\d+)?"
_OPERATOR = r"[x×*/÷+]|(?<=\s)[-−](?=\s)"
_ARITHMETIC = re.compile(
    rf"(?P<expr>{_OPERAND}(?:(?:\s+[A-Za-z]+){{0,3}}\s*(?:{_OPERATOR})\s*{_OPERAND})+)"
    rf"(?:\s+[A-Za-z]+){{0,4}}\s*(?:=|equals)\s*(?P<c>{_OPERAND})"
)
_TERM = re.compile(rf"(?P<op>{_OPERATOR})?\s*(?P<n>{_OPERAND})")
_CONTINUES = re.compile(rf"^(?:\s+[A-Za-z]+){{0,3}}\s*(?:{_OPERATOR}|[-−]\s)")  # "= 60 miles / 60 minutes": a rate, not a result
_HEDGE = re.compile(r"\b(?:about|around|nearly|almost|approximately|roughly|some|close\s+to|an?\s+estimated|estimated)\s*[$€£¥]?\s*$", re.I)
_AT_LEAST = re.compile(r"\b(?:more\s+than|over|above|at\s+least|upwards\s+of)\s*[$€£¥]?\s*$", re.I)
_AT_MOST = re.compile(r"\b(?:less\s+than|under|below|at\s+most|up\s+to|fewer\s+than)\s*[$€£¥]?\s*$", re.I)


class Num(NamedTuple):
    start: int
    end: int  # end of the digits: a fix replaces the digits only, keeping "%", "$" and the scale word
    value: float  # with its scale word applied ("2.1 million" -> 2100000)
    kind: str  # time, money, percent, year or amount (values._kind)
    decimals: int
    scale: float
    forms: frozenset[str]


class Finding(NamedTuple):
    kind: str  # change, total, years or arithmetic
    span: tuple[int, int]  # within the sentence
    stated: str
    verified: bool
    expected: str = ""  # the right value as the answer would write it, when wrong
    detail: str = ""  # the formula, in words
    evidence: str = ""  # the source sentence the operands come from; "" when they are in the answer itself


class CalcCheck(NamedTuple):
    findings: list[Finding]

    @property
    def wrong(self) -> list[Finding]:
        return [f for f in self.findings if not f.verified]

    @property
    def verified(self) -> list[Finding]:
        return [f for f in self.findings if f.verified]


def numbers(text: str) -> list[Num]:
    out = []
    for m in _numbers_in(text):
        digits = m.group().replace(",", "")
        if ":" in digits or digits.count(".") > 1:
            continue
        try:
            value = float(digits)
        except ValueError:
            continue
        scale = _SCALE.match(text, m.end())
        factor = float(_SCALES[scale.group(1).lower()]) if scale else 1.0
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        out.append(Num(m.start(), m.end(), value * factor, _kind(text, m, bool(scale)), decimals, factor, frozenset(number_forms(text, m))))
    return out


def _word_value(word: str) -> float | None:
    if word.isdigit():
        return float(word)
    m = _NUMBER_WORD.fullmatch(word.lower())
    if not m:
        return None
    if m.group(1):
        return float(_TEN_WORDS[m.group(1).lower()] + (_SIMPLE_NUMBERS[m.group(2).lower()] if m.group(2) else 0))
    return float(_SIMPLE_NUMBERS[m.group(3).lower()])


def _fmt(value: float, decimals: int, scale: float = 1.0) -> str:
    shown = value / scale
    return f"{shown:,.{decimals}f}" if abs(shown) >= 10_000 else f"{shown:.{decimals}f}"


def _show(n: Num) -> str:
    return _fmt(n.value, n.decimals, n.scale)


def _accepts(text: str, at: int, stated: float, decimals: int, actual: float) -> bool:
    """Does the value as written (rounded to its decimals, hedged or bounded) hold for the actual one?"""
    before = text[max(0, at - 25) : at]
    tolerance = 0.5 * 10 ** -decimals + 1e-9
    if _AT_LEAST.search(before):
        return actual >= stated - tolerance
    if _AT_MOST.search(before):
        return actual <= stated + tolerance
    if _HEDGE.search(before):
        tolerance = max(tolerance, 1.0, HEDGE_SLACK * abs(stated))
    return abs(actual - stated) <= tolerance


def _nearest(sentence: str, sources: list[str], bm25) -> list[str]:
    scores = bm25.scores(_singular(sentence))
    return [sources[i] for i in sorted(range(len(sources)), key=lambda i: -scores[i]) if scores[i] > 0][:TOP_SOURCES]


def _restated(sentence: str, nearest: list[str]) -> list[str]:
    words = _words(sentence)
    return [s for s in nearest if len(words & _words(s)) / max(len(words), 1) >= MIN_OVERLAP]


def _of_kind(nums: list[Num], kinds: set[str], skip: Num | None = None) -> list[Num]:
    return [n for n in nums if n.kind in kinds and n != skip and n.value > 0]


def _only_source(restated: list[str], kinds: set[str], low: int, high: int) -> tuple[str, list[Num]] | None:
    """The numbers of the one restated source sentence that has any of these kinds, when there are low to high."""
    holding = [(s, _of_kind(numbers(s), kinds)) for s in restated]
    holding = [(s, found) for s, found in holding if found]
    if len(holding) == 1 and low <= len(holding[0][1]) <= high:
        return holding[0]
    return None


def _change(text: str, x: Num, own: list[Num], restated: list[str]) -> Finding | None:
    before, after = text[max(0, x.start - 45) : x.start], text[x.end :]
    if _LEVEL_AFTER.match(after):
        return None  # "18 percent of Americans", "18%, up from 14%": a level, not a change
    cue = _CHANGE_BEFORE.search(before) or _CHANGE_AFTER.match(after)
    if not cue:
        return None
    rise = bool(re.fullmatch(_UP, cue.group("dir"), re.I))
    kinds = {"money", "amount"}
    inside = _of_kind(own, kinds, x)
    groups = [(inside, "")] + [(_of_kind(numbers(s), kinds), s) for s in restated]
    for found, source in groups:
        for a, b in itertools.permutations(found, 2):
            change = (b.value - a.value) / a.value * 100
            if (change > 0) == rise and _accepts(text, x.start, x.value, x.decimals, abs(change)):
                return Finding("change", (x.start, x.end), text[x.start : x.end], True, detail=f"{_show(a)} to {_show(b)} is {abs(change):.1f}%", evidence=source)
    if len(inside) == 2:
        pair, source = inside, ""
    elif (only := _only_source(restated, kinds, 2, 2)) and all(any(n.value == o.value for o in only[1]) for n in inside):
        source, pair = only  # the answer writes none of the two values, or only ones the source sentence also gives
    else:
        return None
    a, b = sorted(pair, key=lambda n: n.value, reverse=not rise)
    change = abs(b.value - a.value) / a.value * 100
    if a.value == b.value:
        return None
    detail = f"{_show(a)} to {_show(b)} is a {'rise' if rise else 'fall'} of {change:.{max(x.decimals, 1)}f}%"
    return Finding("change", (x.start, x.end), text[x.start : x.end], False, _fmt(change, x.decimals), detail, source)


def _total(text: str, x: Num, own: list[Num], restated: list[str]) -> Finding | None:
    phrased = _TOTAL_BEFORE.search(text[max(0, x.start - 30) : x.start]) or _TOTAL_AFTER.match(text[x.end : x.end + 40])
    if x.kind in {"year", "percent", "time"} or not phrased:
        return None
    smaller = lambda nums: [n for n in nums if n.value < x.value]  # a total is larger than each of its parts
    inside = smaller(_of_kind(own, {x.kind}, x))
    groups = ([(inside, "")] if len(inside) >= 2 else []) + (
        [(found, s) for s in restated if len(found := smaller(_of_kind(numbers(s), {x.kind}))) >= 2] if TOTALS_FROM_SOURCES else []
    )
    for parts, source in groups:
        for k in range(2, min(len(parts), MAX_PARTS) + 1):
            for combo in itertools.combinations(parts, k):
                total = sum(n.value for n in combo)
                if _accepts(text, x.start, x.value, x.decimals, total):
                    return Finding("total", (x.start, x.end), text[x.start : x.end], True,
                                   detail=f"{' + '.join(_show(n) for n in combo)} = {_fmt(total, x.decimals, x.scale)}", evidence=source)
    if 2 <= len(inside) <= MAX_PARTS:
        parts, source = inside, ""
    elif not inside and TOTALS_FROM_SOURCES and (only := _only_source(restated, {x.kind}, 2, MAX_PARTS)):
        source, parts = only
        if any(n.value >= x.value for n in parts):
            return None
    else:
        return None
    total = sum(n.value for n in parts)
    right = _fmt(total, x.decimals, x.scale)
    return Finding("total", (x.start, x.end), text[x.start : x.end], False, right, f"{' + '.join(_show(n) for n in parts)} = {right}", source)


def _years(text: str, nearest: list[str]) -> list[Finding]:
    """nearest: the source sentences most about this one (BM25), whatever their overlap, since the event a gap counts
    from ("two years after the attack") may share only its name with the sentence."""
    out = []
    here = [n for n in numbers(text) if n.kind == "year"]
    for m in _YEARS_GAP.finditer(text):
        stated = _word_value(m.group("n"))
        if stated is None:
            continue
        if len(here) == 2:
            pair, source = here, ""
        elif len(here) == 1:
            others = [(s, {n.value for n in numbers(s) if n.kind == "year"} - {here[0].value}) for s in nearest]
            years = set().union(*(ys for _, ys in others)) if others else set()
            if len(years) != 1:
                continue  # the event's year must be the one other year the nearest source sentences give
            source, pair = next(s for s, ys in others if ys), [here[0].value, next(iter(years))]
        else:
            continue
        a, b = (p.value if isinstance(p, Num) else p for p in pair)
        gap = abs(a - b)
        hedged = _HEDGE.search(text[max(0, m.start() - 25) : m.start()])
        ok = abs(gap - stated) <= (1 if hedged else 0)
        out.append(Finding("years", (m.start("n"), m.end("n")), m.group("n"), ok, "" if ok else str(int(gap)),
                           f"{int(min(a, b))} and {int(max(a, b))} are {int(gap)} years apart", source))
    return out


def _evaluate(expr: str) -> tuple[float, str] | None:
    """A chain of numbers and + - x / written in an answer ("32 + 80 + 40", "370 miles x 0.8571"), evaluated with the
    usual precedence; unit words between the terms are skipped. None for division by zero."""
    terms = [(m.group("op") or "", float(m.group("n").replace(",", "")), m.group("n")) for m in _TERM.finditer(expr)]
    sums, product, op_sum = [], terms[0][1], "+"
    for op, value, _ in terms[1:]:
        op = {"×": "x", "*": "x", "÷": "/", "−": "-"}.get(op.strip(), op.strip())
        if op == "x":
            product *= value
        elif op == "/":
            if not value:
                return None
            product /= value
        else:
            sums.append((op_sum, product))
            product, op_sum = value, op
    sums.append((op_sum, product))
    total = sum(v if o == "+" else -v for o, v in sums)
    shown = " ".join(f"{op.strip()} {written}" if op else written for op, _, written in terms)
    return total, shown


def _arithmetic(text: str) -> list[Finding]:
    out = []
    for m in _ARITHMETIC.finditer(text):
        if _CONTINUES.match(text[m.end("c") :]):
            continue  # one side of an equation of rates ("100 miles / 1 hour = 100 miles / 60 minutes")
        evaluated = _evaluate(m.group("expr"))
        if evaluated is None:
            continue
        result, shown = evaluated
        c = float(m.group("c").replace(",", ""))
        digits = m.group("c").replace(",", "")
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        ok = abs(result - c) <= 0.5 * 10 ** -decimals + 1e-9
        right = _fmt(result, decimals)
        out.append(Finding("arithmetic", (m.start("c"), m.end("c")), m.group("c"), ok, "" if ok else right, f"{shown} = {right}", ""))
    return out


def check(sentence: Sentence, sources: list[str], bm25, known: frozenset[str]) -> CalcCheck:
    """Every calculation statement of one answer sentence, verified or not."""
    text = sentence.text
    own = numbers(text)
    nearest = _nearest(text, sources, bm25) if sources else []
    restated = _restated(text, nearest)
    findings = _arithmetic(text) + _years(text, nearest)
    taken = {f.span for f in findings}
    for x in own:
        if (x.start, x.end) in taken or known & x.forms:
            continue  # already read, or the sources state it: nothing was computed
        found = (_change(text, x, own, restated) if x.kind == "percent" else None) or _total(text, x, own, restated)
        if found:
            findings.append(found)
    return CalcCheck(findings)


def check_sample(sample, sentences: list[Sentence]) -> list[CalcCheck]:
    texts = tuple(d.text for d in sample.documents)
    sources, bm25 = _index(texts) if texts else ([], None)
    known = frozenset().union(*(n.forms for s in sources for n in numbers(s))) if sources else frozenset()
    return [check(s, sources, bm25, known) for s in sentences]


def fixes(row: dict) -> list[Suggestion]:
    """A wrong calculation of a sentence's signal row as a Fix-it replacement (the right value), when there is one."""
    if not row.get("calc_wrong") or not row.get("calc_replacement"):
        return []
    start, end = row["calc_spans"][0]
    return [Suggestion(start, end, row["calc_original"], row["calc_replacement"], row.get("calc_evidence") or row.get("calc_detail", ""), "number", 0.95)]
