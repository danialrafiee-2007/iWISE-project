"""Units and signs (quantities.py, D-407)."""

import pytest

from truth_guardian.quantities import Reading, beside, read, same, sign, turned
from truth_guardian.schema import Document, Sample


def sample(answer, *sources, question=None):
    return Sample(id="s", question=question, documents=[Document(id=f"d{i}", text=t) for i, t in enumerate(sources)], answer=answer,
                  meta=dict(dataset="t", task="qa", split="dev", group_id="s"))


def equal(said, source):
    (a,), (b,) = read(said), read(source)
    return same(a, b)


@pytest.mark.parametrize("said, source", [
    ("0.65 km", "650 m"), ("0.65 kilometres", "650 metres"), ("2,500 g", "2.5 kg"), ("3 hours", "180 minutes"), ("one and a half hours", "90 minutes"),
    ("half an hour", "30 minutes"), ("1 hour 30 minutes", "90 minutes"), ("2 hours and 15 minutes", "135 min"), ("two years", "24 months"), ("8 km", "5 miles"),
    ("the 23 °F", "the -5 °C"), ("45 thousand metres", "45 km"), ("90-minute", "1.5 hours"), ("41 °F", "5 °C"), ("5 degrees Celsius", "41 degrees Fahrenheit"),
    ("6 feet 2 inches", "188 cm"), ("1.2 km²", "120 hectares"), ("36 km/h", "10 m/s"), ("0,65 km", "650 m"), ("2½ hours", "150 minutes"),
    ("۰٫۶۵ کیلومتر", "۶۵۰ متر"), ("۰٫۶۵ کیلومتری", "۶۵۰ متری"), ("۲۵۰۰ گرم", "۲٫۵ کیلوگرم"), ("دو ساعت", "۱۲۰ دقیقه"), ("یک ساعت و نیم", "۹۰ دقیقه"),
    ("۲ ساعت و ۱۵ دقیقه", "۱۳۵ دقیقه"), ("۴۵ هزار متر", "۴۵ کیلومتر"), ("۱۲۰۰ سانتی‌متر", "۱۲ متر"), ("0,65 км", "650 метров"), ("1.5公里", "1500米"),
])
def test_one_quantity_in_two_units_is_the_same(said, source):
    assert equal(said, source) and equal(source, said)


@pytest.mark.parametrize("said, source", [
    ("6.5 km", "650 m"), ("650 km", "650 m"), ("650 m", "650 m"), ("0.7 km", "690 m"), ("2 km", "1 mile"), ("-5 °C", "41 °F"), ("2 hours", "2 kg"), ("۶٫۵ کیلومتر", "۶۵۰ متر"),
    ("3 years", "24 months"),
])
def test_a_wrong_conversion_or_the_same_unit_is_not(said, source):
    assert not equal(said, source)


def test_a_rounded_value_is_the_same_where_the_answer_says_about():
    assert equal("about 0.7 km", "690 m") and not equal("690 m", "about 0.7 km")


def test_one_of_two_ways_the_source_says_it_in_is_converted():
    one = sample("The stream is 8 mi (13000 m) long.", "The stream is 8 mi (13 km) long.")
    assert beside(one).written == {"13000 m (13 km)": "13 km"}


def test_a_rate_is_no_quantity():
    assert [q.text for q in read("It is open seven days a week and pays $5 an hour. It took a week.")] == ["seven days", "a week"]


def test_what_is_no_quantity_is_not_read():
    assert read("It cost $650 m and 3 men saw it in 1998.") == [] and read("Chapter 5 my notes") == []


def test_the_source_is_read_the_answers_way_and_shown_as_it_was_written():
    s = sample("The tower is 0.65 km away.", "The tower is 650 m away. It is open.", "Nothing here.")
    reading = beside(s)
    assert [d.text for d in reading.sample.documents] == ["The tower is 0.65 km (650 m) away. It is open.", "Nothing here."]
    assert reading.sample.answer == s.answer and s.documents[0].text == "The tower is 650 m away. It is open."


def test_the_report_shows_the_source_as_it_was_written():
    from truth_guardian.report import Evidence

    reading = Reading(sample("x", "y"), {"0.65 km (650 m)": "650 m"})
    assert reading.shown(Evidence(text="The tower is 0.65 km (650 m) away.")).text == "The tower is 650 m away."


@pytest.mark.parametrize("answer, source", [
    ("The tower is 6.5 km away.", "The tower is 650 m away."), ("The tower is 650 m away.", "The tower is 650 m away."), ("It is tall.", "The tower is 650 m away."),
    ("The tower is 0.65 km away.", "The tower is 650 m (0.65 km) away."),
])
def test_nothing_is_written_where_the_answer_gives_no_other_unit_of_the_same(answer, source):
    s = sample(answer, source)
    assert beside(s).sample is s


@pytest.mark.parametrize("text, expected", [
    ("It was -5 degrees.", "-"), ("It was −5 degrees.", "-"), ("It was minus 5 degrees.", "-"), ("It was 5 degrees.", "+"), ("It was 5 degrees below zero.", "-"),
    ("From 1998-5 on", "+"), ("دما منفی ۵ درجه بود", "-"), ("دما ۵ درجه بود", "+"), ("دما ۵ درجه زیر صفر بود", "-"), ("دما -۵ درجه بود", "-"), ("a loss of -$5", "-"), ("10 minus 5", "?"),
])
def test_the_sign_of_a_number(text, expected):
    at = max(text.rfind("5"), text.rfind("۵"))
    assert sign(text, at, at + 1) == expected


NIGHT = "On Monday night the temperature in the village was {} degrees Celsius."
FA = "دوشنبه شب دمای هوا در روستا {} درجهٔ سانتی‌گراد بود."


@pytest.mark.parametrize("said, source, original, replacement", [
    (NIGHT.format("5"), NIGHT.format("-5"), "5", "-5"), (NIGHT.format("5"), NIGHT.format("minus 5"), "5", "minus 5"), (NIGHT.format("-5"), NIGHT.format("5"), "-5", "5"),
    ("Sales growth in the quarter was 3.2%.", "Sales growth in the quarter was -3.2%, after a strong start.", "3.2", "-3.2"),
    ("The company made $12 million that year.", "The company made -$12 million that year.", "12", "-$12"),
    (FA.format("۵"), FA.format("منفی ۵"), "۵", "منفی ۵"), (FA.format("منفی ۵"), FA.format("۵"), "منفی ۵", "۵"),
])
def test_a_number_with_the_other_sign_is_found(said, source, original, replacement):
    found = turned(said, ["The road was closed until morning.", source])
    assert found is not None and (found.original, found.evidence) == (original, source) and said[found.start:found.end] == original
    assert found.replacement == replacement


@pytest.mark.parametrize("said, source", [
    (NIGHT.format("minus 5"), NIGHT.format("-5")), (NIGHT.format("5"), NIGHT.format("5")), ("Sales fell 3.2% in the quarter.", "Sales growth in the quarter was -3.2%."),
    ("The village had 5 degrees below zero on Monday night.", NIGHT.format("-5")), ("Sales changed by 3.2% in the quarter.", "Sales growth in the quarter was -3.2%."),
    ("The village was 5 degrees on Monday night.", "The village was between -5 and 5 degrees on Monday night."), ("The war of 1998-2004 ended.", "The war of 1998 to 2004 ended."),
    ("The team won 5 games in the spring.", "The temperature in the village was -5 degrees."), ("فروش در این فصل ۳٫۲ درصد کاهش یافت.", "رشد فروش در این فصل منفی ۳٫۲ درصد بود."),
    ("Type 2 diabetes is common.", "Type -2 diabetes is common."),
])
def test_the_same_said_otherwise_is_no_other_sign(said, source):
    assert turned(said, [source]) is None


def test_a_source_that_says_it_the_answers_way_settles_it():
    assert turned(NIGHT.format("5"), [NIGHT.format("-5"), "On Tuesday the temperature in the village at night was 5 degrees Celsius on average, Monday -5."]) is None
