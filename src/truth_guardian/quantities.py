"""Numbers with their units and signs (D-407): "0.65 km" is "650 m", and "5 degrees" is not "-5 degrees".

The models read the words: "0.65 km" beside a source's "650 m" was called a hallucination (risk 0.68 to 1.00), in English
and in Persian. So an equal quantity is worked out here, by a table of units, and while the answer is read the source
says it the answer's way first: "0.65 km (650 m)" (`beside`). A wrong conversion gets no such help. The report shows the
source as it was written (`Reading.shown`).

The other way round, no rule looked at the sign: a source's "-5 degrees" let "5 degrees" pass. `turned` finds a number of
the answer that its source sentence has with the other sign. It speaks only when both signs are sure: a dash may join two
numbers or set off a phrase (evidence.py reads it), and "fell 3.2%" says what "-3.2%" says. English and Persian.
"""

import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple

from truth_guardian.evidence import _minus
from truth_guardian.schema import Sample

_DIGITS = str.maketrans({**{chr(zero + n): str(n) for zero in (0x660, 0x6F0, 0xFF10) for n in range(10)}, "٫": ".", "٬": ",", "،": ","})
_HALVES = "½¼¾⅓⅔⅛"
_NUMBER = rf"\d+(?:[.,]\d+)*(?:\s?[{_HALVES}])?|[{_HALVES}]"
_WORDS = {
    **{w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(), 1)},
    "a": 1, "an": 1, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "half an": 0.5, "half a": 0.5, "half": 0.5,
    **{w: n for n, w in enumerate("یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده بیست".split(), 1)},
    "سی": 30, "چهل": 40, "پنجاه": 50, "شصت": 60, "هفتاد": 70, "هشتاد": 80, "نود": 90, "صد": 100, "نیم": 0.5,
}
_SCALES = {"hundred": 1e2, "thousand": 1e3, "million": 1e6, "billion": 1e9, "هزار": 1e3, "میلیون": 1e6, "میلیارد": 1e9}

# family: {factor to the family's base: names}. An imperial unit is marked by its system: between two systems a value is rounded.
_UNITS: dict[tuple[str, str], dict[float, str]] = {
    ("length", "metric"): {
        1e-3: "mm millimetre millimetres millimeter millimeters میلی‌متر میلیمتر میلی متر milímetro milímetros millimètre millimètres мм миллиметр миллиметра миллиметров 毫米 مليمتر",
        1e-2: "cm centimetre centimetres centimeter centimeters سانتی‌متر سانتیمتر سانتی متر سانت centímetro centímetros centimètre centimètres см сантиметр сантиметра сантиметров 厘米 سنتيمتر",
        1: "m metre metres meter meters متر metro metros mètre mètres м метр метра метров 米 مترا متراً أمتار",
        1e3: "km kms kilometre kilometres kilometer kilometers کیلومتر کیلو‌متر کیلو متر kilómetro kilómetros kilomètre kilomètres км километр километра километров 公里 千米 كيلومتر كيلومترا كيلومتراً كيلومترات",
    },
    ("length", "imperial"): {0.0254: "inch inches", 0.3048: "ft foot feet", 0.9144: "yd yard yards", 1609.344: "mi mile miles مایل"},
    ("mass", "metric"): {
        1e-6: "mg milligram milligrams میلی‌گرم میلیگرم میلی گرم miligramo miligramos milligramme milligrammes мг миллиграмм миллиграмма миллиграммов 毫克 مليغرام",
        1e-3: "g gram grams gramme grammes گرم gramo gramos г грамм грамма граммов 克 غرام جرام",
        1: "kg kgs kilo kilos kilogram kilograms کیلوگرم کیلو گرم کیلو kilogramo kilogramos kilogramme kilogrammes кг килограмм килограмма килограммов 公斤 千克 كيلوغرام كيلوجرام",
        1e3: "tonne tonnes تن tonelada toneladas тонна тонны тонн 吨",
    },
    ("mass", "imperial"): {0.028349523125: "oz ounce ounces", 0.45359237: "lb lbs pound pounds پوند"},
    ("time", ""): {
        1e-3: "ms millisecond milliseconds میلی‌ثانیه",
        1: "s sec secs second seconds ثانیه segundo segundos seconde secondes секунда секунды секунд 秒 ثانية",
        60: "min mins minute minutes دقیقه minuto minutos минута минуты минут 分钟 دقيقة دقائق",
        3600: "h hr hrs hour hours ساعت hora horas heure heures час часа часов 小时 ساعة ساعات",
        86400: "day days روز día días jour jours день дня дней 天 يوم أيام",
        604800: "week weeks هفته semana semanas semaine semaines неделя недели недель",
    },
    ("calendar", ""): {1: "month months ماه mes meses mois месяц месяца месяцев 个月 شهر", 12: "year years سال año años an ans год года лет 年 سنة", 120: "decade decades دهه", 1200: "century centuries قرن"},
    ("volume", "metric"): {1e-3: "ml millilitre millilitres milliliter milliliters میلی‌لیتر", 1e-2: "cl centilitre centilitres centiliter centiliters", 1: "l litre litres liter liters لیتر litro litros литр литра литров 升 لتر"},
    ("area", "metric"): {1: "m² square metres square meters square metre square meter متر مربع", 1e4: "ha hectare hectares هکتار", 1e6: "km² square kilometres square kilometers square kilometre square kilometer کیلومتر مربع"},
    ("area", "imperial"): {4046.8564224: "acre acres", 2589988.110336: "square mile square miles مایل مربع"},
    ("speed", "metric"): {1: "km/h kph kmh kilometres per hour kilometers per hour کیلومتر بر ساعت کیلومتر در ساعت", 3.6: "m/s metres per second meters per second متر بر ثانیه"},
    ("speed", "imperial"): {1.609344: "mph miles per hour"},
    ("power", "metric"): {1: "w watt watts وات", 1e3: "kw kilowatt kilowatts کیلووات", 1e6: "mw megawatt megawatts مگاوات", 1e9: "gw gigawatt gigawatts گیگاوات"},
}
_MANY = ("square", "metres per", "meters per", "kilometres per", "kilometers per", "miles per", "متر مربع", "کیلومتر مربع", "مایل مربع", "بر", "در", "میلی متر", "سانتی متر", "کیلو متر", "میلی گرم", "کیلو گرم")
_DEGREES = {"C": r"°\s?c|℃|degrees?\s+(?:celsius|centigrade)|درجه[ٔ‌]*\s*[یء]?\s*(?:سانتی[‌ ]?گراد|سلسیوس)", "F": r"°\s?f|℉|degrees?\s+fahrenheit|درجه[ٔ‌]*\s*[یء]?\s*فارنهایت"}
_INTO_C = {"C": lambda v: v, "F": lambda v: (v - 32) * 5 / 9}
ROUGH = 0.03  # a rounded conversion may be this far off at most ("a mile" is not "2 km")
MAX_PLACES = 50  # source quantities written the answer's way, at most


def _names(text: str) -> list[str]:
    """The names in a cell of the table; one of several words stands there as it is written."""
    words, out = text.split(" "), []
    while words:
        n = next((n for n in (3, 2) if len(words) >= n and any(" ".join(words[:n]).startswith(m) or f" {m} " in f" {' '.join(words[:n])} " and m in ("بر", "در") for m in _MANY)
                  and (n == 2 or any(p in words[:n] for p in ("per", "بر", "در")))), 1)
        out.append(" ".join(words[:n]))
        words = words[n:]
    return out


@lru_cache(maxsize=1)
def _table() -> tuple[dict[str, tuple[str, str, float]], re.Pattern]:
    units = {name: (family, system, factor) for (family, system), rows in _UNITS.items() for factor, names in rows.items() for name in _names(names)}
    latin = sorted((n for n in units if not _CJK.search(n)), key=len, reverse=True)
    cjk = sorted((n for n in units if _CJK.search(n)), key=len, reverse=True)
    numbers = "|".join(sorted(map(re.escape, _WORDS), key=len, reverse=True))
    scales = "|".join(_SCALES)
    return units, re.compile(
        rf"(?<![\w.,/])(?P<number>{_NUMBER}|(?:{numbers})(?![\w\u200c]))(?P<half>\s+(?:and\s+a\s+half|و\s+نیم)(?!\w))?(?:[\s\u200c-]?\s?(?P<scale>{scales})(?!\w))?"
        rf"(?:[\s\u200c-]?\s?(?P<unit>(?:{'|'.join(map(re.escape, latin))})(?:[\u200c]?(?:ای|ی|ه))?(?![\w²]))|\s?(?P<cjk>{'|'.join(map(re.escape, cjk))})"
        rf"|\s?(?P<celsius>{_DEGREES['C']})(?!\w)|\s?(?P<fahrenheit>{_DEGREES['F']})(?!\w))(?P<later>\s+(?:and\s+a\s+half|و\s+نیم)(?!\w))?", re.IGNORECASE)


_CJK = re.compile("[\u3400-\u9fff]")
_MONEY = re.compile(r"[$£€¥﷼]\s?$")
_HEDGE = re.compile(r"(?:\b(?:about|around|nearly|almost|approximately|roughly|some|close to|just (?:over|under)|over|under|more than|less than)|~|≈|حدود|تقریباً|تقریبا|نزدیک به|بیش از|کمتر از)\s*$", re.IGNORECASE)
_ONE = re.compile(r"(?:^|\b(?:in|for|within|after|about|nearly|almost|last(?:s|ed)?|took|takes?|than|is|was|of|over|under|by|exactly|roughly|around|and)\s)$")
_JOINS = re.compile(r"\s*,?\s*(?:and|و|et|y|и)?\s*", re.IGNORECASE)


class Quantity(NamedTuple):
    start: int
    end: int
    text: str  # as written
    value: float  # in its own unit
    decimals: int
    family: str
    system: str
    factor: float  # one of its unit, in the family's base unit
    base: float
    hedged: bool
    sign: str  # "-", "+" or "?", as `sign` reads it


def _value(raw: str) -> tuple[float, int] | None:
    """A number as written, and its decimals. A comma before three digits parts thousands, else it is a decimal comma."""
    raw = raw.strip()
    extra = sum(unicodedata.numeric(c) for c in raw if c in _HALVES)
    raw = "".join(c for c in raw if c not in _HALVES).strip()
    if not raw:
        return extra, 2
    if raw.count(".") > 1 or re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?", raw):
        raw = raw.replace(",", "") if raw.count(".") <= 1 else raw.replace(".", "")
    elif raw.count(",") == 1 and "." not in raw:
        raw = raw.replace(",", ".")
    try:
        return float(raw) + extra, 2 if extra else len(raw.partition(".")[2])
    except ValueError:
        return None


def _plain(text: str) -> str:
    """The text with plain digits and lower case, each character in its place."""
    plain = text.translate(_DIGITS)
    return plain.lower() if len(plain.lower()) == len(plain) else plain


def read(text: str) -> list[Quantity]:
    """The quantities of a text; "1 hour 30 minutes" is one."""
    units, pattern = _table()
    plain, found = _plain(text), []
    for m in pattern.finditer(plain):
        word = m["number"]
        got = (_WORDS[word], 0) if word in _WORDS else _value(word)
        name = m["unit"] or m["cjk"]
        if word in ("a", "an") and not _ONE.search(plain[: m.start()]):  # "seven days a week", "$5 an hour"
            continue
        if got is None or name and _MONEY.search(plain[: m.start()]):  # "$650 m" is money
            continue
        value, decimals = got
        if m["half"] or m["later"]:
            value, decimals = value + 0.5, 1
        if m["scale"]:
            value, decimals = value * _SCALES[m["scale"]], 0
        if name:
            if name not in units:
                name = re.sub(r"\u200c?(?:ای|ی|ه)$", "", name)
            family, system, factor = units[name]
            base = value * factor
        else:
            system = "C" if m["celsius"] else "F"
            family, factor, base = "temperature", 1.0, _INTO_C[system](value)
        found.append(Quantity(m.start(), m.end(), text[m.start():m.end()], value, decimals, family, system, factor, base, bool(_HEDGE.search(plain[: m.start()])), sign(text, m.start(), m.end("number"))))
    joined: list[Quantity] = []
    for q in found:
        last = joined[-1] if joined else None
        if last and q.family == last.family != "temperature" and q.factor < last.factor and q.base < last.factor and _JOINS.fullmatch(plain[last.end:q.start]) and last.value == int(last.value):
            joined[-1] = last._replace(end=q.end, text=text[last.start:q.end], base=last.base + q.base, value=(last.base + q.base) / q.factor, factor=q.factor, decimals=q.decimals, system="mixed")
        else:
            joined.append(q)
    return joined


def same(said: Quantity, source: Quantity) -> bool:
    """One quantity in two units. Within one system it is exact, unless the answer says "about"; between two it is rounded."""
    if said.family != source.family or (said.factor, said.system) == (source.factor, source.system):
        return False
    if said.family == "temperature":
        if "?" in (said.sign, source.sign):
            return False
        other = _INTO_C[source.system](source.value if source.sign != "-" else -source.value)
        there = other if said.system == "C" else other * 9 / 5 + 32
        return abs(there - (said.value if said.sign != "-" else -said.value)) <= 0.5 * 10 ** -said.decimals + 1e-9
    if "-" in (said.sign, source.sign) and said.sign != source.sign:
        return False
    if abs(said.base - source.base) <= 1e-6 * abs(source.base):
        return True
    if said.system == source.system and not said.hedged or not source.base:
        return False
    there = source.base / said.factor
    return abs(there - said.value) <= 0.5 * 10 ** -said.decimals + 1e-9 and abs(there - said.value) <= ROUGH * abs(there)


class Reading(NamedTuple):
    """An answer's sample as the models read it, and how to show what they found as the sources were written."""

    sample: Sample
    written: dict[str, str]  # "0.65 km (650 m)": "650 m"

    def shown(self, report):
        return type(report).model_validate(self.back(report.model_dump())) if self.written else report

    def back(self, value):
        """The same value with each quantity as its source has it."""
        if not self.written:
            return value
        ours = {as_read[: -len(source) - 2].rstrip(): source for as_read, source in self.written.items()}

        def back(value, of_source: bool = False):
            if isinstance(value, str):
                for as_read, source in self.written.items():
                    value = value.replace(as_read, source)
                if of_source:  # a passage cut between the two
                    for said, source in ours.items():
                        value = value.removeprefix(f"({source})").lstrip() if value.startswith(f"({source})") else value
                        if value.endswith(said) and not any(value in d.text for d in self.sample.documents if not d.text.count(as_read)):
                            value = value[: -len(said)] + source
                return value
            if isinstance(value, dict):
                return {k: back(v, of_source or k in ("evidence", "more_evidence", "key_evidence", "missing")) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return type(value)(back(v, of_source) for v in value)
            return value

        return back(value)


def beside(sample: Sample) -> Reading:
    """The sample with each quantity of the sources that the answer gives in another unit written the answer's way first."""
    ours = read(sample.answer)
    written: dict[str, str] = {}
    if not ours:
        return Reading(sample, written)
    documents = []
    for d in sample.documents:
        places = []
        if d.source != "question":
            theirs = read(d.text)
            for q in theirs:
                alike = lambda a, b: (a.factor, a.system, a.value) == (b.factor, b.system, b.value)
                # not one the source says both ways itself, nor one the answer gives as the source does
                said = None if any(alike(a, q) for a in ours) else next((a for a in ours if same(a, q) and not any(alike(t, a) and abs(t.start - q.start) < 60 for t in theirs)), None)
                if said is None:
                    continue
                as_read = f"{said.text} ({q.text})"
                if as_read not in sample.answer:
                    places.append((q, as_read))
        text = d.text
        for q, as_read in reversed(places[:MAX_PLACES]):
            text = text[: q.start] + as_read + text[q.end :]
            written[as_read] = q.text
        documents.append(d if text == d.text else d.model_copy(update={"text": text}))
    return Reading(sample.model_copy(update={"documents": documents}) if written else sample, written)


# --- signs ----------------------------------------------------------------------------------------------------------

_SIGNED_BEFORE = re.compile(r"(?:\b(?:minus|negative)|منفی[ِی]?)\s*(?:[$£€¥]\s?)?$", re.IGNORECASE)
_BELOW_AFTER = re.compile(r"^[^.;؛!?\d]{0,30}?(?:below\s+(?:zero|freezing)|زیر\s+صفر)", re.IGNORECASE)
# Words that say the minus themselves, or that a number is a size, not a place on a scale: beside one no sign is sure.
_OTHERWISE = re.compile(
    r"\b(?:f[ae]ll\w*|decreas\w*|declin\w*|drop\w*|down\w*|los[est]\w*|lower\w*|below|under|less|fewer|reduc\w*|shr[iau]nk\w*|cut\w*|deficit\w*|cold\w*|cool\w*|bc|bce|south\w*|west\w*|short\w*|behind|"
    r"depth\w*|deep\w*|debt\w*|owe\w*|chang\w*|differ\w*|gap\w*|margin\w*|within|between|rang\w*|apart|swing\w*|mov\w*|worse\w*|slump\w*|plung\w*|contract\w*|weak\w*|negativ\w*|minus|freezing|write-?down\w*|deduct\w*|penalt\w*|"
    r"subtract\w*|off|absolute|magnitude|from)\b|±|°\s?[sw]\b|کاهش|افت|کم‌?تر|پایین|زیر|زیان|ضرر|کسر|بدهی|منفی|نزول|سقوط|ریزش|اختلاف|تفاوت|تغییر|فاصله|بین|سردتر|خنک|عمق|جنوب|غرب|پیش از میلاد|قبل از میلاد|از دست",
    re.IGNORECASE)
_A_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_KIND = [("%", re.compile(r"^\s?(?:%|٪|per\s?cent\b|percent\b|درصد)", re.I)), ("°", re.compile(r"^\s?(?:°|℃|℉|degrees?\b|درجه)", re.I)), ("point", re.compile(r"^\s(?:points?\b|واحد)", re.I))]
MIN_SHARED = 0.5  # share of the claim's other words that its source sentence must hold
CANDIDATES = 5
MAX_LONGER = 3.0  # a source sentence this many times as long says much else


def sign(text: str, start: int, end: int) -> str:
    """The sign a number carries: "-", "+" (none), or "?" where a dash beside it may be something else."""
    plain = _plain(text)
    before = plain[:start]
    if _SIGNED_BEFORE.search(before):
        return "?" if re.search(r"\d\s*(?:minus|negative)\s*$", before) else "-"
    if _BELOW_AFTER.match(plain[end:]):
        return "-"
    money = re.search(r"[$£€¥]\s?$", before)
    at = money.start() if money else start
    for place in (start, at):  # "$-5" and "-$5"
        dash = re.search(r"[-−–]\s?$", plain[:place])
        if dash:
            minus, sure = _minus(plain, dash.start(), end)
            return "-" if minus and sure else "+" if sure else "?"
    return "?" if plain[end : end + 1] in ("-", "−", "–") and not re.match(r"[-−–]\s?\w", plain[end:]) or plain[max(0, start - 2):start].strip().endswith("±") else "+"


class Turned(NamedTuple):
    start: int  # in the sentence
    end: int
    original: str
    replacement: str  # "" where the source says the sign in words after the number
    there: str  # the source's number with its sign
    evidence: str


class _Signed(NamedTuple):
    start: int
    end: int
    value: float
    sign: str
    kind: str
    before: str
    after: str


def _signed(text: str) -> list[_Signed]:
    plain, out = _plain(text), []
    for m in _A_NUMBER.finditer(plain):
        got = _value(m.group())
        if got is None or not got[0] or plain[max(0, m.start() - 1):m.start()].isalpha():
            continue
        money = re.search(r"[$£€¥]\s?$", plain[: m.start()])
        kind = next((k for k, after in _KIND if after.match(plain[m.end():])), "$" if money else "")
        words = lambda part: re.findall(r"[^\W\d_]+", part)
        bare = _SIGNED_BEFORE.sub("", plain[: m.start()])
        out.append(_Signed(m.start(), m.end(), got[0], sign(text, m.start(), m.end()), kind, (words(bare) or [""])[-1], (words(plain[m.end():]) or [""])[0]))
    return out


def _as_written(text: str, n: _Signed) -> tuple[int, int]:
    """The number with its sign and currency, as far as they stand before it."""
    head = re.search(r"(?:(?:\b(?:minus|negative)|منفی[ِی]?)\s*|[-−–]\s?)?(?:[$£€¥]\s?)?(?:[-−–]\s?)?$", _plain(text)[: n.start])
    return (head.start() if head and n.sign == "-" else n.start), n.end


def turned(sentence: str, sources: list[str], order: list[int] | None = None) -> Turned | None:
    """A number of the sentence that the source sentence it restates has with the other sign, where no source sentence
    about as close has it the answer's way. order: the sources by closeness, when the caller has ranked them."""
    from truth_guardian.multicheck import content_words

    ours = [n for n in _signed(sentence) if n.sign != "?"]
    if not ours:
        return None
    words = {w for w in content_words(_SIGNED_BEFORE.sub("", sentence)) if not any(c.isdigit() for c in w)} - {"minus", "negative", "منفی"}
    if not words:
        return None
    holding = lambda values, text: any(n.value in values for n in _signed(text))
    values = {n.value for n in ours}
    near = []
    for i in order if order is not None else range(len(sources)):
        theirs = content_words(sources[i])
        shared = len(words & theirs) / len(words)
        if shared >= MIN_SHARED and len(theirs) <= MAX_LONGER * max(len(words), 4) and holding(values, sources[i]):
            near.append((shared, i))
    near = sorted(near, key=lambda n: -n[0])[:CANDIDATES]
    for n in ours:
        if n.sign == "+" and _OTHERWISE.search(sentence):
            continue
        other = None
        for shared, i in near:
            for s in _signed(sources[i]):
                if s.value != n.value or n.kind and s.kind and n.kind != s.kind or not (n.kind and n.kind == s.kind or n.before and n.before == s.before or n.after and n.after == s.after):
                    continue
                if s.sign == n.sign or s.sign == "?" or s.sign == "+" and _OTHERWISE.search(sources[i]):
                    other = None
                    break  # a source says it this way, or may
                if other is None:
                    other = (sources[i], s)
            else:
                continue
            break
        if other:
            source, s = other
            a, b = _as_written(sentence, n)
            c, d = _as_written(source, s)
            below = None if s.sign == "+" or c != s.start else _BELOW_AFTER.match(source[d:])
            return Turned(a, b, sentence[a:b], "" if below else source[c:d], source[c : d + below.end()] if below else source[c:d], source)
    return None
