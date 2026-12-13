"""The agent's arithmetic (D-170, D-404): what its calculator works out, and the sums an answer writes out.

Numbers are read as the seven languages write them: in any script's digits, with a decimal comma, with thousands apart by a
space or, in Spanish, by a dot, as a share in percent. A sum is only taken whole: the tail of "1 500 - 200 = 300" is no sum,
or the calculator would vouch for a wrong answer."""

import ast
import math
import operator
import re
import unicodedata
from collections.abc import Sequence

from truth_guardian.rag.questions import CITED
from truth_guardian.text import latin_digits

MAX_EXPRESSION = 100
MAX_POWER = 64
REFUSED = "write the sum as numbers and + - * / ** % ( )"
COMMA_LANGUAGES = ("fr", "es", "ru")  # they write a decimal with a comma, and the local model writes what they write

_SPACE = " \u00a0\u202f"
_VALUE = rf"(?:\d{{1,3}}(?:[{_SPACE}]\d{{3}})+(?!\d)(?:[.,٫]\d+)?|\d+(?:[.,٫٬]\d+)*)"
_SIGNS = "-+*/×÷−–－＋＊／"
_SIGN = rf"(?:[{_SIGNS}]|[xX](?=\s*\d))"
# What may not stand before a sum: another number or sign, or it is the tail of a longer one. A list's dash may.
_WHOLE = rf"(?:(?<=^[-•*–] )|(?<![{_SIGNS}\d.,٫٬)^%٪])(?<![{_SIGNS}\d)^%٪]\s))"
_SUM = re.compile(rf"{_WHOLE}([-−]?{_VALUE}\s*[%٪]?(?:\s*{_SIGN}\s*{_VALUE}\s*[%٪]?)+)\s*[=＝]\s*([-−]?{_VALUE})", re.MULTILINE)
_TAKEN_APART = re.compile(rf"({_VALUE})\s*[-−–－]\s*({_VALUE})")
_VALUES = re.compile(_VALUE)
_BARE_SUM = re.compile(rf"[\d.,٫٬\s()%٪]+(?:{_SIGN}[\d.,٫٬\s()%٪]+)+")
# "8848,86" is a decimal; "12,500" is a thousand, unless the same sum holds a comma that can only be a decimal's.
_DECIMAL_COMMA = re.compile(r"(?<![\d,.])(?:\d+,(?:\d{1,2}|\d{4,})|0,\d+|\d{1,3}(?:\.\d{3})+,\d+)(?![\d,.])")
_ANY_COMMA = re.compile(r"(?<![\d,])(\d+),(\d+)(?![\d,])")
_THOUSANDS = re.compile(rf"(?<=\d)[{_SPACE}](?=\d{{3}}(?!\d))")
_DOTS = re.compile(r"(?<![\d.])([1-9]\d{0,2})((?:\.\d{3})+)(?![\d.])")
_SHARE = re.compile(r"(\d+(?:\.\d+)?)\s*%(?=\s*(?:[-+*/)]|$))")
_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _plainly(expression: str, language: str) -> str:
    """The expression as Python writes one."""
    text = _THOUSANDS.sub("", latin_digits(unicodedata.normalize("NFKC", expression)).strip())
    for written, sign in (("×", "*"), ("÷", "/"), ("−", "-"), ("–", "-"), ("٪", "%")):
        text = text.replace(written, sign)
    text = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", "*", text)
    commas = bool(_DECIMAL_COMMA.search(text))
    text = _DOTS.sub(lambda m: m.group().replace(".", "") if commas or language == "es" or m.group(2).count(".") > 1 else m.group(), text)
    text = (_ANY_COMMA.sub(r"\1.\2", text) if commas else text).replace(",", "")
    return _SHARE.sub(r"(\1/100)" if re.search(r"[*/]", text) else r"\1", text)


def calculate(expression: str, language: str = "") -> str:
    """Arithmetic only, read from the parse tree, so nothing else in the text can run. Raises ValueError in words."""
    text = _plainly(expression, language)
    if not text or len(text) > MAX_EXPRESSION:
        raise ValueError(REFUSED)

    def value(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](value(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > MAX_POWER or abs(left) > 10**6):
                raise ValueError("that power is too large")
            return _OPERATORS[type(node.op)](left, right)
        raise ValueError(REFUSED)

    try:
        result = value(ast.parse(text, mode="eval").body)
    except (SyntaxError, ZeroDivisionError, OverflowError, RecursionError) as e:
        raise ValueError(f"that sum cannot be done: {type(e).__name__}; for two dates take their years alone, as 1945 - 1900") from e
    if isinstance(result, complex) or not math.isfinite(result):
        raise ValueError("that sum has no such result")
    result = round(result, 6)
    return str(int(result) if result == int(result) else result)


def as_written(result: str, language: str, commas: bool = False) -> str:
    """A result, with the other ways an answer in the language writes it, since an answer is read against the tool's words:
    "33.333333 (33.33)", "37.5 (37,5; 37,50)" in French, "1800 (1 800)" in Russian. commas: the sum itself writes decimals so."""
    whole, _, rest = result.partition(".")
    forms = [f"{float(result):.2f}"] if len(rest) > 2 else []
    if rest and (commas or language in COMMA_LANGUAGES):
        forms += [f.replace(".", ",") for f in (result, f"{float(result):.2f}")]
    if language in COMMA_LANGUAGES and len(whole.lstrip("-")) > 3:
        grouped = f"{int(whole):,}".replace(",", "." if language == "es" else " ")
        forms.append(f"{grouped},{rest}" if rest else grouped)
    forms = [form for form in dict.fromkeys(forms) if form != result]
    return f"{result} ({'; '.join(forms)})" if forms else result


def writes_commas(expression: str) -> bool:
    """Whether a sum writes its decimals with a comma."""
    return bool(_DECIMAL_COMMA.search(latin_digits(expression)))


def taken_apart(expression: str) -> tuple[str, str] | None:
    """The two numbers of a difference, as they are written; None for any other sum."""
    pair = _TAKEN_APART.fullmatch(expression.strip())
    return (pair.group(1), pair.group(2)) if pair else None


def sums(text: str, language: str = "") -> list[tuple[str, str]]:
    """The sums a text writes out and gets right, each with its result as written there, rounded or not."""
    found = []
    for m in _SUM.finditer(text):
        written, said = m.group(1).strip(), m.group(2)
        try:
            result, value = float(calculate(written, language)), calculate(said, language)
            if round(result, len(value.partition(".")[2])) == float(value):
                found.append((written, said))
        except ValueError:
            continue
    return found


def right_way_round(text: str, language: str = "") -> str:
    """The text with each difference of two numbers written the wrong way round put right: "1964 - 2015 = 51"."""

    def put_right(m: re.Match) -> str:
        pair = taken_apart(m.group(1))
        try:
            if pair and calculate(m.group(1), language) == f"-{calculate(m.group(2), language)}":
                return f"{pair[1]} - {pair[0]} = {m.group(2)}"
        except ValueError:
            pass
        return m.group()

    return _SUM.sub(put_right, text)


def values_of(text: str, language: str = "") -> dict[float, str]:
    """The numbers of a text, each as it is first written; a date or a version, "12.05.1950", is none."""
    values = {}
    for m in _VALUES.finditer(CITED.sub(" ", text)):
        try:
            values.setdefault(float(calculate(m.group(), language)), m.group())
        except ValueError:
            continue
    return values


def apart(text: str, language: str = "") -> list[tuple[str, str]]:
    """The numbers of a text that are how far apart two others of it are, each as the sum that gives it and as written."""
    values = values_of(text, language)
    return [(f"{values[a]} - {values[b]}", values[a - b]) for a in values for b in values if a > b >= 10 and a - b >= 10 and a - b in values and a - b != b]


def _alike(text: str) -> str:
    """One spelling of digits and dashes, for a range to be found however a document writes it."""
    return re.sub(r"\s*[-−–—－]\s*", "-", latin_digits(text))


def bare_sum(answer: str, log: Sequence[dict]) -> str:
    """The sum an answer is, when it is nothing else; "" for a date and for what stands in a tool's output, as a range of
    years or a score may: "1914-1918"."""
    text = CITED.sub("", answer).strip().rstrip(".。 ")
    range_or_date = re.fullmatch(r"\d+(?:-\d+){2,}", _alike(text)) or any(_alike(text) in _alike(entry.get("observation") or "") for entry in log if entry.get("tool") != "calculate")
    if not _BARE_SUM.fullmatch(text) or range_or_date:
        return ""
    try:
        calculate(text)
    except ValueError:
        return ""
    return text


def with_its_result(asked_for: str, language: str = "", distance: bool = False) -> str:
    """A sum and what it comes to. Two numbers taken apart the wrong way round are put right where the question is how far
    apart they are (distance), or both are years; elsewhere "300 - 500" is a loss."""
    result, pair = calculate(asked_for, language), taken_apart(asked_for)
    if pair and result.startswith("-") and (distance or all(re.fullmatch(r"1\d{3}|20\d{2}", latin_digits(number)) for number in pair)):
        return f"{pair[1]} - {pair[0]} = {result[1:]}"
    return f"{asked_for} = {result}"
