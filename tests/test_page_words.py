"""D-403: the report says only what was found. A quote with words left out, or with a number's sign or unit changed, is not
"word for word"; what the sources disagree about is not simply "in a source"; a question alone is no source; and TG5's card
tells, whatever its word, what of the run it did not read."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from truth_guardian.card import build_card
from truth_guardian.diagnosis import MESSAGES, diagnose
from truth_guardian.evidence import misquotes, quoted_from, same_words
from truth_guardian.pipeline import analyze, make_sample
from truth_guardian.rag import agentjudge
from truth_guardian.report import ALONE, ClaimReport, ConflictReport, Evidence, GivenPiece, Report, given_report, with_given

from test_agentjudge import on, reply, run  # noqa: F401  (on: a fixture)
from test_diagnosis import fake_encode
from test_report_and_pipeline import trained_model

JS = Path(__file__).resolve().parents[1] / "src" / "truth_guardian" / "web" / "static_html" / "js"
OPENED, LATER = "The Port Alder bridge opened in 1998.", "The Port Alder bridge opened in 2001."
SUNDAYS = "The bridge is not open on Sundays."


def told(sample, status: str | None, evidence: str | None = None):
    """given_report with a check that gives every sentence this status (None: no check reads its language)."""
    read = []

    def check(s):
        read.append(s.answer)
        claims, at = [], 0
        for line in s.answer.split("\n"):
            shown = Evidence(text=evidence or s.documents[0].text, document_id="source1")
            claims.append(ClaimReport(start=at, end=at + len(line), text=line, status=status, risk=0.1 if status in ("supported", "contested") else 0.9, explanation="x", action="keep", evidence=shown))
            at += len(line) + 1
        return Report(id=s.id, verdict="grounded", risk=0.1, response_threshold=0.4, sentence_threshold=0.3, claims=claims)

    return given_report(sample, check if status else lambda s: read.append(s.answer)), read


def piece(given: str, source: str, status: str | None = "supported") -> GivenPiece:
    return told(make_sample("x", [source], evidence=[given]), status)[0].pieces[0]


# ---- 1. Words left out of a quote ----

def test_a_quote_with_words_left_out_is_read_and_shown_beside_the_whole_sentence():
    sample = make_sample("x", [SUNDAYS], evidence=["The bridge is … open on Sundays."])
    for status, shown in (("contradicted", "changed"), ("unsupported", "cut"), ("supported", "cut"), (None, "cut")):
        found, read = told(sample, status)
        assert (found.pieces[0].status, found.pieces[0].source.text) == (shown, SUNDAYS), status
        assert read == ["The bridge is open on Sundays."]  # read as it would be without its dots
    only = piece("Entry is free [...] for children.", "Entry is free only on Tuesdays for children. The shop is closed.")
    assert only.status == "cut" and only.source.text == "Entry is free only on Tuesdays for children."


@pytest.mark.parametrize("dots", ["...", "…", "[...]", "[…]", "(...)", "(…)", "[ ... ]", ". . .", "[. . .]", "。。。", "⋯"])
def test_dots_are_known_however_they_are_written(dots):
    found, read = told(make_sample("x", [SUNDAYS], evidence=[f"The bridge is {dots} open on Sundays."]), "supported")
    assert [p.status for p in found.pieces] == ["cut"] and read == ["The bridge is open on Sundays."], dots


def test_dots_that_leave_nothing_out_change_nothing():
    for given in ("The bridge is … not open on Sundays.", "… the bridge is not open on Sundays.", "The bridge is not open on Sundays…"):
        found, read = told(make_sample("x", [SUNDAYS], evidence=[given]), "contradicted")
        assert found.pieces[0].status == "quoted" and not read, given


def test_the_closest_place_of_the_parts_is_taken_and_far_ones_are_shown_apart():
    source = "The bridge is old. It is red. It has two lanes. It is long. The bridge is open on Mondays. It is lit."
    assert quoted_from("The bridge is ... open on Mondays", make_sample("x", [source])) == (0, "The bridge is open on Mondays.", False)
    far = quoted_from("The bridge is old ... It is lit.", make_sample("x", ["No.", source]))
    assert (far.document, far.text, far.cut) == (1, "The bridge is old. … It is lit.", True)
    near = quoted_from("The bridge is old ... two lanes.", make_sample("x", [source]))
    assert near.text == "The bridge is old. It is red. It has two lanes."


def test_the_source_that_leaves_least_out_is_the_one_told():
    open_, old = "The bridge is open on Sundays.", "The bridge is old. The museum is open on Sundays."
    for first in (SUNDAYS, old):
        assert quoted_from("The bridge is … open on Sundays.", make_sample("x", [first, open_])) == (1, open_, False)
    assert quoted_from("The bridge … opened in 1998.", make_sample("x", ["The bridge is old. The museum opened in 1998.", "The bridge, designed by Helen Ward, opened in 1998."])).document == 1


def test_a_quote_of_very_many_parts_is_not_looked_for():
    from time import perf_counter

    sample, start = make_sample("x", ["a " * 10_000]), perf_counter()
    assert quoted_from("a…" * 2_499, sample) is None and quoted_from("a … " * 19 + "b", sample) is None and quoted_from("a … a … a", sample).cut is False
    assert perf_counter() - start < 2


WRAPPED = ("The harbour board decided in March that the north pier will not\nbe opened to fishing boats before the repairs are finished, and that\n"
           "no boat may be moored there at night unless the harbour master has\ngiven written leave. The south\npier stays open.")


def test_a_sentence_over_several_lines_is_shown_whole():
    first = WRAPPED[:WRAPPED.index(" The south")]
    whole = quoted_from(" ".join(first.split()), make_sample("x", [WRAPPED]))
    assert (whole.text, whole.cut) == (first, False)  # no dots that nobody wrote
    assert quoted_from("be opened to fishing boats before the repairs are finished", make_sample("x", [WRAPPED])).text == first  # with its "will not"
    assert quoted_from("pier stays open", make_sample("x", [WRAPPED])).text == "The south\npier stays open."
    facts = "Rooms: 40\nParking: 12 places\nPool: closed in winter"
    assert quoted_from("Parking: 12 places", make_sample("x", [facts])).text == "Parking: 12 places"  # a fact a line stays one


@pytest.mark.parametrize("source, given, whole", [
    ("بازدید از این پل برای عموم آزاد\nنیست و باید از پیش نامه گرفت.", "بازدید از این پل برای عموم آزاد", None),
    ("该桥在修复工程全部完成之前将不\n对渔船开放，也不允许夜间停泊。", "对渔船开放", None),
    ("The drug was approved for use in patients over\n65 only, and never for children.", "The drug was approved for use in patients", None),
    ("The new drug was approved for use in patients\n(only those over 65).", "The new drug was approved for use in patients", None),
    ("The rules of the harbour are given to every boat\n2. Boats leave by noon.", "Boats leave by noon", "Boats leave by noon."),
])
def test_the_not_on_the_next_line_is_shown(source, given, whole):
    assert quoted_from(given, make_sample("x", [source])).text == (whole or source)


def test_the_place_that_says_it_best_is_the_one_shown():
    hours = "The museum is small. Parking is free on Sundays. The museum, run by volunteers of the old harbour society, is free on Sundays."
    assert quoted_from("The museum … is free on Sundays.", make_sample("x", [hours])).text == hours[hours.index("The museum, run"):]
    said = "Nobody said that admission is free. The shop is closed. Admission is free."
    assert quoted_from("Admission is free.", make_sample("x", [said])).text == "Admission is free."


def test_every_sentence_shown_of_a_pdf_keeps_its_page():
    from truth_guardian.pages import pages_of
    from truth_guardian.schema import Document, Pages

    text = "The bridge is old. It is red.\n\nIt has two lanes. It is long. The bridge is lit."
    document = Document(id="source1", text=text, pages=Pages(starts=[(0, 1), (text.index("It has"), 2)]))
    far = quoted_from("The bridge is old ... The bridge is lit.", make_sample("x", [text])).text
    assert far == "The bridge is old. … The bridge is lit." and pages_of(document, far) == [1, 2] and pages_of(document, "It is red.\n\nIt has two lanes.") == [1, 2]


def test_a_part_of_a_source_sentence_is_shown_with_the_whole_of_it():
    part = piece("Admission is free for children", "Admission is free for children under 12 on Tuesdays only. Adults pay.")
    assert part.status == "quoted" and part.source.text == "Admission is free for children under 12 on Tuesdays only."
    whole = piece("the bridge is NOT open on Sundays", SUNDAYS)
    assert whole.status == "quoted" and whole.source.text == SUNDAYS  # always the source's own words


# ---- 2. A number with its sign and its unit ----

@pytest.mark.parametrize("given, source", [
    ("The low was 5 degrees.", "The low was -5 degrees."),
    ("The low was −5 degrees.", "The low was 5 degrees."),
    ("5 mg was given.", "0.5 mg was given."),
    ("The ticket costs €5.", "The ticket costs $5."),
    ("Sales rose by 15 in May.", "Sales rose by 15% in May."),
    ("Levels were <5 in March.", "Levels were >5 in March."),
    ("دمای شب ۵ درجه بود.", "دمای شب -۵ درجه بود."),
    ("دمای شب ۵ درجه بود.", "دمای شب ۵- درجه بود."),
    ("دمای شب ۵ درجه بود.", "دمای شب ۵- درجه بود."),
    ("۵- درجه کمترین دمای شب بود.", "گفتند ۵ درجه کمترین دمای شب بود."),
    ("气温为5度。", "气温为-5度。"),
    ("5度", "气温为15度。"),
    ("Keep the vaccine at 20C.", "Keep the vaccine at -20C."),
    ("The net result was $5 million.", "The net result was -$5 million."),
    ("The net result was $5m.", "The net result was $-5m."),
    ("The fund changed by 3bn euros.", "The fund changed by -3bn euros."),
    ("5kg of salt is added.", "0.5kg of salt is added."),
    ("5mm of rain fell.", "12.5mm of rain fell."),
    ("500 people came.", "12,500 people came."),
    ("2杯糖。", "加入1/2杯糖。"),
    ("30分出发。", "火车10:30分出发。"),
    ("比分是3", "比分是3:0。"),
    ("温度为5度", "温度为－5度。"),
    ("增长了5。", "增长了5％。"),
    ("The patient received 5 mg.", "The patient received .5 mg."),
    ("It was significant (p < .05).", "It was significant (p > .05)."),
    ("They were related (r = .45).", "They were related (r = -.45)."),
    ("Il faisait 5 °C à Paris.", "Il faisait - 5 °C à Paris."),
    ("Ночью было 5 °C.", "Ночью было − 5 °C."),
    ("The margin was -3 points.", "The margin was +/-3 points."),
    ("The patient's blood type is O+.", "The patient's blood type is O-."),
    ("The call starts at 10:00 UTC+5.", "The call starts at 10:00 UTC-5."),
    ("The rate was 3.2e-05 per year.", "The rate was 3.2e+05 per year."),
    ("Profit = revenue + costs.", "Profit = revenue − costs."),
    ("Applicants need 5 years.", "Applicants need 5+ years."),
    ("If supply > demand, prices fall.", "If supply < demand, prices fall."),
    ("The two groups differ (x = 5).", "The two groups differ (x ≠ 5)."),
    ("The patient's blood type is O-.", "The patient's blood type is O+."),
    ("Parking ✓ Pool ✗", "Parking ✗ Pool ✓"),
    ("The ticket costs ₺500.", "The ticket costs ₩500."),
    ("Salinity was 35 in May.", "Salinity was 35‰ in May."),
    ("كانت الحرارة ٥ درجات ليلا.", "كانت الحرارة ٥- درجات ليلا."),
    ("دمای شب 5 درجه بود.", "دمای شب 5- درجه بود."),
    ("سود شرکت ۵ میلیارد تومان بود.", "سود شرکت ۵- میلیارد تومان بود."),
    ("Net result 2022 1450 thousand", "Net result 2022 -1450 thousand"),
    ("1/2 cups of sugar are needed.", "1 1/2 cups of sugar are needed."),
    ("½ cups of sugar are needed.", "1 ½ cups of sugar are needed."),
    ("最低气温为-10至5℃。", "最低气温为-10至-5℃。"),
    ("气温从5降至3度。", "气温从5降至-3度。"),
    ("北京1月5℃。", "北京1月-5℃。"),
    ("The learning rate was 1e5 in all runs.", "The learning rate was 1e-5 in all runs."),
    ("سود شرکت ٪۵ بود.", "سود شرکت ٪۵- بود."),
    ("رشد اقتصادی به ۵٪ رسید.", "رشد اقتصادی به ۵٪- رسید."),
    ("رشد اقتصادی به ٪۵ رسید.", "رشد اقتصادی به -٪۵ رسید."),
    ("The pipe is 6″ wide.", "The pipe is 6′ wide."),
])
def test_another_number_is_not_the_same_words(given, source):
    assert quoted_from(given, make_sample("x", [source])) is None and not same_words(given, source)


@pytest.mark.parametrize("given, source", [
    ("The low was −5 degrees.", "The low was -5 degrees."),
    ("Between 1998 and 2004 it grew 15 %.", "Between 1998 and 2004, it grew 15%!"),
    ("It ran in 1998-2004.", "It ran in 1998–2004."),
    ("It ran in 1998-2004.", "It ran in 1998 -2004."),
    ("COVID-19 spread in 24 hours", "COVID-19 spread in 24 hours."),
    ("پل در سال ۱۹۹۸ باز شد", "۱- پل در سال ۱۹۹۸ باز شد."),
    ("1998年开放", "该桥于1998年开放。"),
    ("气温为-5度", "当天气温为-5度。"),
    ("Keep it in the freezer (36° - 46°F) at all times.", "Keep it in the freezer (36°-46°F) at all times."),
    ("Store at 2-8°C in the dark.", "Store at 2°-8°C in the dark."),
    ("It helped 5% - 10% of the patients.", "It helped 5%-10% of the patients."),
    ("It helped 5-10% of the patients.", "It helped 5%-10% of the patients."),
    ("Inflation was around 0 – 1.0% then.", "Inflation was around 0–1.0% then."),
    ("2019年—2020年，人口增长了。", "2019年-2020年，人口增长了。"),
    ("La torre, 324 metros, es la más alta.", "La torre –324 metros– es la más alta."),
    ("در سال ۱۳۵۷ انقلاب ایران پیروز شد.", "در سال ۱۳۵۷- انقلاب ایران پیروز شد."),
    ("۱- کارت ملی ۲- عکس پرسنلی", "مدارک: ۱- کارت ملی ۲- عکس پرسنلی و رسید."),
    ("۲- عکس پرسنلی", "مدارک: ۱- کارت ملی ۲- عکس پرسنلی و رسید."),
    ("> The pool is open on Sundays.", "The pool is open on Sundays."),
    ("The city has 1 200 schools in all.", "The city has 1,200 schools in all."),
    ("The city has 1200 schools in all.", "The city has 1,200 schools in all."),
    ("The city has 100\u202f000 people in all.", "The city has 100,000 people in all."),
    ("The price was -$5", "The price was -$5 in May."),
    ("رشد ٪۵ بود", "رشد ۵٪ بود."),
    ("رشد ٪۵-٪۱۰ بود", "رشد ٪۵ - ٪۱۰ بود."),
    ("3月-5月开放。", "3月—5月开放。"),
    ("The learning rate was 1e−5 here.", "The learning rate was 1e-5 here."),
    ("The 3rd floor has 1,200 seats", "The 3rd floor has 1,200 seats."),
    ("The museum is open 9 a.m. - 5 p.m. on weekdays.", "The museum is open 9 a.m.-5 p.m. on weekdays."),
    ("The museum is open 9 am - 5 pm on weekdays.", "The museum is open 9 am–5 pm on weekdays."),
    ("The low was - 5 degrees.", "The low was -5 degrees."),
    ("The margin was ± 3 points.", "The margin was +/-3 points."),
    ("It was significant (p < 0.05).", "It was significant (p < .05)."),
    ("The bag holds 5 kg of salt.", "The bag holds 5kg of salt."),
    ("پل بزرگ در سال 1998 باز شد.", "پل بزرگ در سال ۱۹۹۸ باز شد."),
    ("افتتح الجسر عام ۱۹۹۸.", "افتتح الجسر عام ١٩٩٨."),
    ("كانت الحرارة -٥ درجات ليلا.", "كانت الحرارة ٥- درجات ليلا."),
    ("كتابي قديم است.", "کتابی قدیم است."),
    ("- 40 rooms are free.", "40 rooms are free."),
    ("# Opening hours", "Opening hours"),
    ("It is _not_ open.", "It is *not* open."),
])
def test_the_same_words_are_still_found(given, source):
    assert quoted_from(given, make_sample("x", [source])).document == 0 and same_words(given, source)


def test_a_sign_turned_round_differs_from_the_source_whatever_the_models_say():
    assert misquotes("The low was 5 degrees.", "The low was -5 degrees.") and misquotes("The low was -5 degrees.", "The low was 5 degrees.")
    assert not misquotes("The low was −5 degrees.", "The low was -5 degrees.") and not misquotes("It ran in 1998-2004.", "It ran in 1998 - 2004.")
    assert piece("The low was 5 degrees.", "The low was -5 degrees.").status == "changed"
    assert not misquotes("2019 the bridge was opened to traffic for the first time.", "-2019 the bridge was opened to traffic for the first time.")  # a dash that may only begin a line


@pytest.mark.parametrize("piece_, sentence", [
    ("The museum is open from 9 a.m. to 5 p.m. on weekdays.", "The museum is open from 9 a.m.–5 p.m. on weekdays."),
    ("COVID-19 spread quickly through the city in the spring.", "COVID -19 spread quickly through the city in the spring."),
    ("The error rate is 3 × 10^-5 per base in this machine.", "The error rate is 3 × 10-5 per base in this machine."),
    ("The lowest temperature in Oslo on Monday night was minus 5 degrees.", "The lowest temperature in Oslo on Monday night was -5 degrees."),
    ("کمترین دمای شهر در شب دوشنبه منفی ۵ درجه بود.", "کمترین دمای شهر در شب دوشنبه -۵ درجه بود."),
    ("The last train of the evening leaves the station at 10.30.", "The last train of the evening leaves the station at 10:30."),
    ("Le taux est de 3,5 % en mai selon la banque.", "Le taux est de 3.5 % en mai selon la banque."),
    ("La ciudad tiene 1.200 escuelas en total.", "La ciudad tiene 1,200 escuelas en total."),
    ("پل بزرگ شهر سرانجام در سال 1998 باز شد.", "پل بزرگ شهر بالاخره در سال ۱۹۹۸ باز شد."),
    ("نرخ بیکاری در پاییز سال گذشته به ۸/۵ درصد رسید.", "نرخ بیکاری در پاییز سال گذشته به ۸٫۵ درصد رسید."),
    ("بیماری کووید ۱۹ در سال ۱۳۹۸ به ایران رسید.", "بیماری کووید -۱۹ در سال ۱۳۹۸ به ایران رسید."),
    ("Type 2 diabetes affects millions of people.", "Type -2 diabetes affects millions of people."),
    ("The old city has 12 000 people living in it today.", "The old city has 12,000 people living in it now."),
])
def test_the_same_number_written_otherwise_is_left_to_the_models(piece_, sentence):
    assert not misquotes(piece_, sentence) and not misquotes(sentence, piece_)


def test_a_number_with_another_separator_is_another_number():
    assert misquotes("The average mass of the stones is 35 kg in all.", "The average mass of the stones is 3.5 kg in all.")
    assert misquotes("Low: 5 degrees.", "Low: -5 degrees.")  # however short


# ---- 3. What the sources disagree about ----

def conflict() -> ConflictReport:
    return ConflictReport(first=OPENED, first_document="source1", second=LATER, second_document="source2", first_value="1998", second_value="2001")


def report_with(conflicts) -> Report:
    claim = ClaimReport(start=0, end=1, text="x", status="supported", risk=0.1, explanation="x", action="keep", evidence=Evidence(text=OPENED, document_id="source1"))
    return Report(id="x", verdict="grounded", risk=0.1, response_threshold=0.4, sentence_threshold=0.3, claims=[claim], conflicts=conflicts)


def test_a_sentence_the_sources_disagree_about_says_so_and_shows_both():
    for given, status in ((OPENED, "supported"), ("The bridge of Port Alder was opened in 1998.", "supported"), ("The bridge of Port Alder was opened in 1998.", "contested")):
        sample = make_sample("x", [OPENED, LATER], evidence=[given, "The bridge is red."])
        found = with_given(report_with([conflict()]), told(sample, status, OPENED)[0])
        first = found.given.pieces[0]
        assert (first.status, first.source.document_id, first.other.text, first.other.document_id) == ("contested", "source1", LATER, "source2"), given
        assert found.claims[0].evidence.given is True and (found.verdict, found.risk) == ("grounded", 0.1)
    second = with_given(report_with([conflict()]), told(make_sample("x", [OPENED, LATER], evidence=[LATER]), "supported")[0]).given.pieces[0]
    assert (second.status, second.source.document_id, second.other.text) == ("contested", "source2", OPENED)


def test_a_part_that_both_sources_say_is_not_in_dispute():
    lanes = ["The bridge has 5 lanes and is 5 m wide in Port Alder.", "The bridge has 6 lanes and is 5 m wide in Port Alder."]
    differ = ConflictReport(first=lanes[0], first_document="source1", second=lanes[1], second_document="source2", first_value="5", second_value="6")
    for given, status in (("is 5 m wide in Port Alder", "quoted"), ("The bridge has 5 lanes", "contested")):
        found = with_given(report_with([differ]), told(make_sample("x", lanes, evidence=[given]), "supported")[0])
        assert found.given.pieces[0].status == status, given


def test_the_disagreement_the_evidences_own_check_found_is_told_too():
    """The answer's check may look for none: the multilingual one does not."""
    sample = make_sample("x", [OPENED, LATER], evidence=["The bridge of Port Alder was opened in 1998."])

    def check(s):
        return report_with([conflict()]).model_copy(update={"claims": [ClaimReport(start=0, end=len(s.answer), text=s.answer, status="contested", risk=0.1, explanation="x", action="verify",
                                                                                  evidence=Evidence(text=OPENED, document_id="source1"))]})

    only = with_given(report_with([]), given_report(sample, check)).given.pieces[0]
    assert (only.status, only.source.text, only.other.text) == ("contested", OPENED, LATER)


def test_another_fact_with_the_same_number_is_not_in_dispute():
    parking, first = "The Port Alder bridge won a prize in 1998.", OPENED + " The Port Alder bridge won a prize in 1998."
    for given, status, shown in ((parking, "supported", "quoted"), ("The Port Alder bridge … a prize in 1998.", "supported", "cut"), ("In 1998 the bridge of Port Alder won a prize.", "supported", "supported")):
        sample = make_sample("x", [first, LATER], evidence=[given])
        found = with_given(report_with([conflict()]), told(sample, status, parking)[0])
        only = found.given.pieces[0]
        assert (only.status, only.source.text, only.other) == (shown, parking, None), given
        assert found.claims[0].evidence.given is False  # the claim rests on the opening, which this evidence does not hold
    listed = "The Port Alder bridge opened in 1998 after eleven years of work\nThe Port Alder bridge won a prize in 1998 for its design"  # shown as one
    for source, given in ((listed, "The Port Alder bridge won a prize in 1998"), (OPENED + " It won a prize in 1998.", "The Port Alder bridge … won a prize in 1998.")):
        found = with_given(report_with([conflict()]), told(make_sample("x", [source, LATER], evidence=[given]), "supported")[0])
        assert found.given.pieces[0].status in ("quoted", "cut"), given


def test_evidence_that_holds_only_a_part_of_a_sentence_is_not_said_to_hold_it():
    source = "Admission is free for children under 12 on Tuesdays only."
    for given, holds in (("Admission is free for children", False), (source, True), ("Tickets: " + source, True)):
        claim = ClaimReport(start=0, end=1, text="x", status="supported", risk=0.1, explanation="x", action="keep", evidence=Evidence(text=source, document_id="source1"))
        sample = make_sample("x", ["Tickets: " + source], evidence=[given])
        found = with_given(report_with([]).model_copy(update={"claims": [claim]}), told(sample, "supported")[0])
        assert found.given.pieces[0].status == "quoted" and found.claims[0].evidence.given is holds, given


def held(source: str, given: list[str], conflicts=(), shown: str | None = None, status="supported") -> bool:
    """Whether the report says that this evidence holds the source sentence shown for the claim."""
    claim = ClaimReport(start=0, end=1, text="x", status="supported", risk=0.1, explanation="x", action="keep", evidence=Evidence(text=shown or source, document_id="source1"))
    found = told(make_sample("x", [source, LATER], evidence=given), status, source)[0]
    return with_given(report_with(list(conflicts)).model_copy(update={"claims": [claim]}), found).claims[0].evidence.given


def test_evidence_pasted_over_several_lines_holds_the_whole_sentence():
    source = "The north pier will not be opened to fishing boats before the repairs are finished, and no boat may be moored there at night."
    assert held(source, [source.replace("boats ", "boats\n").replace("may be ", "may be\n")]) and held(source, [source[:70], source[70:]])
    assert not held(source, [source[:70], "It is red.", source[95:]], status="unsupported")


def test_a_quote_with_words_left_out_never_holds_the_sentence():
    source = "The Port Alder bridge was not yet finished when it opened in 1998."
    disputed = conflict().model_copy(update={"first": source})
    for conflicts in ((), (disputed,)):
        assert held(source, ["The Port Alder bridge was … finished when it opened in 1998."], conflicts) is False
        assert held(source, ["… the Port Alder bridge was not yet finished when it opened in 1998."], conflicts) is True


def test_a_piece_that_rests_on_a_shorter_sentence_does_not_hold_the_longer_one():
    longer = "The pool is open only for hotel guests with a key card."
    assert held("The pool is open.", ["You can use the pool."]) is True and held("The pool is open.", ["You can use the pool."], shown=longer) is False


def test_only_the_sentence_that_takes_a_side_is_in_dispute():
    sample = make_sample("x", [OPENED + " It is 650 metres long.", LATER], evidence=["It is 650 metres long.", "The Port Alder bridge opened in 1850."])
    found, _ = told(sample, "contradicted", OPENED)
    assert [p.status for p in with_given(report_with([conflict()]), found).given.pieces] == ["quoted", "changed"]
    assert [p.status for p in with_given(report_with([]), found).given.pieces] == ["quoted", "changed"]


def test_a_doubtful_part_is_told_before_one_in_dispute_and_that_before_a_sure_one():
    claims = lambda *statuses: [ClaimReport(start=0, end=1, text="The bridge opened in 1998.", status=s, risk=r, explanation="x", action="keep", evidence=Evidence(text=OPENED, document_id="source1"))
                                for s, r in statuses]
    from truth_guardian.report import _given_piece

    assert _given_piece("x", claims(("supported", 0.3), ("contested", 0.1))).status == "contested"
    assert _given_piece("x", claims(("contested", 0.3), ("contradicted", 0.2))).status == "changed"


# ---- 4. A question alone is no source ----

def test_without_a_source_nothing_is_said_of_the_sources():
    sample = make_sample("The bridge is 650 m long.", [], "How long is the North Bridge?")
    for wrong in (True, False):
        d = diagnose(sample, wrong, fake_encode)
        assert (d.blame, d.message, d.relevance) == ("no_sources", MESSAGES["no_sources"], None)
    for answer in ("The bridge is 650 m long [1].", "Paris is the capital of France."):  # the second shares no word with the question
        report = analyze(make_sample(answer, [], "How long is the North Bridge?"), trained_model(), encode=fake_encode)
        assert report.diagnosis.blame == "no_sources" and report.completeness is None
        assert report.warnings == [MESSAGES["no_sources"]]
        notes = {d.name: (d.score, d.note) for d in report.card.dimensions}
        assert notes["source relevance"] == (None, MESSAGES["no_sources"])
        for name in ("claims supported", "completeness", "certainty", "source agreement", "citations"):
            assert notes[name] == (None, "needs a source"), name
        assert report.cited_answer is None and {c.explanation for c in report.claims} == {ALONE}


def test_with_a_source_or_a_tools_output_the_question_is_weighed_as_before():
    steps = [{"step": 1, "kind": "action", "content": "search", "observation": "The bridge is 650 m long."}]
    for sample in (make_sample("It is 650 m long.", ["The bridge is 650 m long."], "How long is the bridge?"), make_sample("It is 650 m long.", [], "How long is the bridge?", steps),
                   make_sample("It is 650 m long.", [], "How long is the bridge?", evidence=["The bridge is 650 m long."])):
        assert diagnose(sample, False, fake_encode).blame in ("none", "weak_sources")
    assert diagnose(make_sample("It is 650 m long.", ["The bridge is 650 m long."]), False, fake_encode).blame == "unknown"
    plain = analyze(make_sample("The bridge is 650 m long.", ["The bridge is 650 m long."]), trained_model(), encode=fake_encode)
    assert {d.name: d.note for d in build_card(plain).dimensions}["completeness"] == "needs a question"


def test_a_persian_answer_beside_a_question_alone_is_told_so_too(monkeypatch):
    from truth_guardian import persian, pipeline
    from truth_guardian.report import LanguageReport

    monkeypatch.setattr(persian, "rows", lambda sample, sentences: [{"det_max": 0.1, "det_tokens": [], "det_threshold": 0.5} for _ in sentences])
    monkeypatch.setattr(persian, "thresholds", lambda: {"answer": 0.5, "word": 0.5})
    monkeypatch.setattr(persian, "version", lambda: "x")
    language = LanguageReport(check="persian", answer="fa", sources=["fa"], measured=True)
    alone = pipeline.analyze_persian(make_sample("طول پل ۶۵۰ متر است.", [], "طول پل چقدر است؟"), language)
    assert alone.warnings == [MESSAGES["no_sources"]] and alone.diagnosis.blame == "no_sources" and alone.cited_answer is None
    assert {d.name: d.note for d in alone.card.dimensions}["completeness"] == "needs a source"
    beside = pipeline.analyze_persian(make_sample("طول پل ۶۵۰ متر است.", ["طول پل ۶۵۰ متر است."], "طول پل چقدر است؟"), language)
    assert beside.warnings == [] and beside.diagnosis is None and beside.cited_answer
    assert {d.name: d.note for d in beside.card.dimensions}["completeness"] == "not judged"  # the question is there; this check does not weigh it


def test_a_question_alone_changes_no_verdict_and_a_wrong_calculation_is_still_told(monkeypatch):
    from truth_guardian import report as module
    from truth_guardian.evaluation import Prediction, SentenceScore
    from truth_guardian.text import split_sentences

    sample = make_sample("2 + 2 = 5. Paris is far.", [], "How much is 2 + 2?")
    sentences = split_sentences(sample.answer)
    rows = [{"calc_wrong": 1, "calc_detail": "2 + 2 = 4", "calc_evidence": "How much is 2 + 2?"}, {}]
    prediction = Prediction(id=sample.id, score=0.9, sentences=[SentenceScore(start=s.start, end=s.end, score=0.9) for s in sentences])
    build = lambda: module.build_report(sample, sentences, prediction, rows, [[], []], {"response": 0.4, "sentence": 0.3})
    told_ = build()
    assert [c.explanation for c in told_.claims] == ["the calculation does not hold: 2 + 2 = 4", ALONE]
    monkeypatch.setattr(module, "without_source", lambda s: False)  # as it would be told beside a source
    same = lambda r: (r.verdict, r.risk, [(c.status, c.risk, c.action) for c in r.claims])
    assert same(build()) == same(told_) and told_.claims[0].status == "contradicted"


def test_an_answer_beside_its_question_alone_gets_no_grade_and_no_guarantee():
    """The grade, the triage lane and the conformal guarantee were measured on answers with sources (D-405)."""
    from truth_guardian import adapt
    from truth_guardian.conformal import Calibration, calibrate
    from truth_guardian.triage import Policy

    calibration = Calibration(model_version="m", data="unit", pooled=calibrate([0.9, 0.8, 0.7, 0.2, 0.1, 0.05] * 5, [1, 1, 1, 0, 0, 0] * 5), by_task={})
    policy = Policy(model_version="m", data="unit", pass_below=0.2, block_from=0.8)
    profile = adapt.fit("unit-domain", [0.1, 0.2, 0.3, 0.7, 0.8, 0.9] * 5, [0, 0, 0, 1, 1, 1] * 5, "m")
    asked, said = "How long is the North Bridge?", "The bridge is 650 m long."
    steps = [{"step": 1, "kind": "action", "content": "search", "observation": said}]
    for options in ({"calibration": calibration, "triage_policy": policy}, {"profile": profile}):
        read = lambda *a, **k: analyze(make_sample(said, *a, **k), trained_model(), encode=fake_encode, **options)
        blank = read([], asked, [steps[0] | {"observation": " \n"}])  # a tool that gave nothing back is no source either
        alone = read([], asked)
        assert (alone.guarantee, alone.triage, alone.card.grade) == (None, None, None) == (blank.guarantee, blank.triage, blank.card.grade)
        notes = {d.name: (d.score, d.note) for d in alone.card.dimensions}
        assert notes["grounding"] == (None, "needs a source")  # the grade's own number
        assert alone.card.risk == (alone.domain.calibrated_risk if alone.domain else alone.risk) and alone.verdict  # the model's word stays
        for beside in (read([said], asked), read([], asked, steps), read([], asked, evidence=[said])):
            assert beside.guarantee and beside.triage and beside.card.grade
            assert next(d for d in beside.card.dimensions if d.name == "grounding").score == 1 - beside.card.risk


def test_healing_beside_a_question_alone_names_no_source():
    from truth_guardian.heal import corrections
    from truth_guardian.report import Fix

    asked = Evidence(text="Did the bridge open in 1998?", document_id="task")
    claim = lambda status, fixes=(): ClaimReport(start=0, end=27, text="The bridge opened in 2001.", status=status, risk=0.9, explanation=ALONE, action="replace", evidence=asked, fixes=list(fixes))
    fix = Fix(start=21, end=25, original="2001", replacement="1998", confidence=1.0)
    report = report_with([]).model_copy(update={"claims": [claim("contradicted", [fix]), claim("contradicted"), claim("unsupported")], "diagnosis": None})
    beside = [c.reason for c in corrections(report)]
    assert beside == ["replaced with the value in the sources", "replaced with the source sentence it contradicts", "removed: the sources do not support it"]
    from truth_guardian.report import DiagnosisReport

    alone = corrections(report.model_copy(update={"diagnosis": DiagnosisReport(blame="no_sources", message="x")}))
    assert [(c.new, c.reason) for c in alone] == [("1998", "replaced with the value in the question"), ("", "removed: no source was given for it"), ("", "removed: no source was given for it")]


# ---- 5. What TG5 did not read ----

LONG = "word " * 1500


def test_tg5_tells_what_of_the_run_reached_it_shortened(on):  # noqa: F811
    ask = lambda sample: agentjudge.judge(sample, on, lambda body, model: reply(0.8, 0.2))
    short = ask(run())
    assert (short.shortened, short.texts, short.unread) == (0, 5, 0)  # the question, two steps' words, an output, and the last step, which is the answer
    steps = [{"step": i, "kind": "action", "content": f"read {i}", "observation": f"{i} {LONG}"} for i in range(1, 13)]
    many = ask(run("It is 650 m long.", [*steps, {"step": 13, "kind": "answer", "content": "It is 650 m long."}]))
    assert (many.shortened, many.texts) == (12, 26)  # the question, 25 of the steps and their outputs; the answer is the last step
    one = ask(run(steps=[{"step": 1, "kind": "action", "content": "read", "observation": LONG}, {"step": 2, "kind": "answer", "content": "Done."}]))
    assert one.shortened == 1


def test_a_final_answer_or_steps_it_never_got_are_counted():
    same = "Y" * 200
    sample = run(same + " 900 m", [{"step": 1, "kind": "thought", "content": "look"}, {"step": 2, "kind": "answer", "content": same + " 650 m"}])
    assert agentjudge.run_text(sample).endswith(same + " 650 m\n[Final answer]\n" + same + " 900 m") and agentjudge.shortened(sample) == (0, 4)  # D-407
    sample = run("It is 650 m long.", [{"step": i, "kind": "thought", "content": f"{i} " + "w " * 200} for i in range(1, 700)] + [{"step": 700, "kind": "answer", "content": "done"}])
    cut, texts = agentjudge.shortened(sample)
    assert texts == 702 and cut == 700  # the question and the final answer are whole
    sample = run("It is 650 m long.", [{"step": i, "kind": "thought", "content": f"{i} " + "w " * 200} for i in range(1, 1500)] + [{"step": 1500, "kind": "answer", "content": "done"}])
    text = agentjudge.run_text(sample)
    assert text.endswith("[Final answer]\nIt is 650 m long.") and "steps left out" in text and len(text) <= agentjudge.MAX_CHARS


def test_tg5_gets_how_a_long_answer_ends():
    long = "The survey went on for a year. " * 300
    text = agentjudge.run_text(run(long + "The road is 900 m long.", [{"step": 1, "kind": "thought", "content": "look"}, {"step": 2, "kind": "answer", "content": long + "The road is 650 m long."}]))
    assert text.endswith("The road is 900 m long.") and agentjudge.MAX_CHARS >= len(text) < 11_000


def test_a_text_cut_out_is_counted_also_when_its_words_stand_elsewhere():
    steps = [{"step": i, "kind": "action", "content": f"look {i} " + "x" * 1_190, "observation": ("42", "No result")[i % 2]} for i in range(1, 31)]
    sample = run("It is 42.", steps)
    text = agentjudge.run_text(sample)
    assert text.count("Observation: [cut]") == 30 and agentjudge.shortened(sample) == (60, 62)
    page = [{"step": i, "kind": "action", "content": f"read {i}", "observation": LONG + LONG} for i in range(1, 6)]
    assert agentjudge.shortened(run("It is 42.", page)) == (5, 12)  # the same page five times, cut each time


def test_a_final_answer_that_only_tidies_the_last_steps_citations_was_read():
    words = "The bridge was measured by the harbour office. " * 5 + "It is 650 metres long"
    tidy = lambda said, last: agentjudge.shortened(run(said, [{"step": 1, "kind": "action", "content": "read", "observation": "650"}, {"step": 2, "kind": "answer", "content": last}]))
    assert tidy(f"{words} [1].", f"{words}[1].") == (0, 4) and tidy(f"{words}.", f"{words}[7].") == (0, 4)
    assert tidy(f"{words} [1].", f"{words.replace('650', '900')}[1].") == (0, 5)  # written out since D-407


def test_the_text_tg5_gets_is_the_one_it_was_measured_with():
    """The plain way to write it, as training/p5-agents wrote it; a change here is a new reader to measure again (0.666).
    Since D-407 only the end of the final answer differs, where it is cut (2 of the 451 runs kept for development)."""
    clip = lambda text, n: (text or "").strip() if len((text or "").strip()) <= n else ((text or "").strip()[: max(0, n - 20)] + " [... cut ...]" if n > 0 else "[cut]")

    def plain(s, seen, words):
        out = f"Question: {clip(s.question, 5000)}\n"
        for x in s.agent_log or []:
            out += f"\n[Step {x.step} | {x.kind}{' | tool: ' + x.tool if x.tool else ''}]\n" + (clip(x.content, min(5000, words)) or "(no words)")
            out += f"\nObservation: {clip(x.observation, min(5000, seen))}" if x.observation else ""
        answer = (s.answer or "").strip()
        return out + ("\n[Final answer]\n" + clip(answer, 5000) if answer and s.agent_log and answer[:200] not in (s.agent_log[-1].content or "") else "")

    for size in (0, 1, 30, 400, 1_300, 5_200, 40_000):
        steps = [{"step": i, "kind": "action", "tool": "search" if i % 2 else None, "content": " look " * (size % 37) + str(i), "observation": "o" * size if i % 3 else None} for i in range(1, 12)]
        sample = run("It is 650 m long. " * min(size // 40 + 1, 200), steps)
        for seen, words in ((5_000, 5_000), (600, 5_000), (0, 120), (0, 0)):
            assert agentjudge.serialize(sample, seen, words) == plain(sample, seen, words)


def test_tg5_counts_the_documents_and_the_evidence_it_was_not_given(on):  # noqa: F811
    steps = [{"step": 1, "kind": "action", "content": "search", "observation": "Nothing."}, {"step": 2, "kind": "answer", "content": "It is 5."}]
    ask = lambda **k: agentjudge.judge(make_sample("It is 5.", k.pop("sources", []), "How many?", steps, **k), on, lambda body, model: reply(0.8, 0.2)).unread
    assert [ask(), ask(sources=["A", "B"]), ask(evidence=["C"]), ask(sources=["A"], evidence=["C"])] == [0, 2, 1, 2]
    bare = [{"step": 1, "kind": "answer", "content": "It is 5."}]
    alone = lambda **k: agentjudge.judge(make_sample("It is 5.", [], "How many?", bare, **k), on, lambda body, model: reply(0.8, 0.2)).unread
    assert (alone(), alone(evidence=["C"])) == (0, 1)  # evidence that stands in for the sources is counted once


# ---- The page ----

NODE = shutil.which("node")


def drawn(lang: str = "en", **calls) -> dict:
    """What the page's own scripts draw (report_page.js), as plain text: {name: [the function, its arguments]}."""
    done = subprocess.run([NODE, str(Path(__file__).with_name("report_page.js")), str(JS), lang], input=json.dumps(calls), capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def given(*pieces) -> dict:
    report = report_with([]).model_dump()
    return report | {"given": {"pieces": [p.model_dump() for p in pieces], "left": 0, "as_source": False}}


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_the_page_shows_both_sides_and_the_whole_sentence_of_a_part():
    say = lambda text, document="source1": Evidence(text=text, document_id=document)
    whole = "Admission is free for children under 12 on Tuesdays only."
    page = drawn(
        both=["givenHTML", [given(GivenPiece(text=OPENED, status="contested", source=say(OPENED), other=say(LATER, "source2")))]],
        part=["givenHTML", [given(GivenPiece(text="Admission is free for children", status="quoted", source=say(whole)))]],
        same=["givenHTML", [given(GivenPiece(text="“the bridge is NOT open on Sundays”", status="quoted", source=say(SUNDAYS)))]],
        sign=["givenHTML", [given(GivenPiece(text="It was 5 degrees.", status="changed", source=say("It was -5 degrees.")))]],
        cut=["givenHTML", [given(GivenPiece(text="The bridge is … open on Sundays.", status="cut", source=say(SUNDAYS)))]],
    )
    assert "The sources disagree about this" in page["both"] and f"The source says: {OPENED}" in page["both"] and f"Another source says: {LATER}" in page["both"]
    assert "Word for word in a source" in page["part"] and f"The source says: {whole}" in page["part"]
    assert "Word for word in a source" in page["same"] and "The source says" not in page["same"]  # case, quotation marks and a full stop aside, the same
    assert "The source says: It was -5 degrees." in page["sign"]
    assert "Quoted with words left out" in page["cut"] and f"The source says: {SUNDAYS}" in page["cut"]


@pytest.mark.skipif(not NODE, reason="node is not installed")
@pytest.mark.parametrize("lang, left, many", [("en", "It reads the run alone", "12 reached it shortened or not at all"), ("fa", "فقط خود اجرا", "۱۲")])
def test_tg5s_card_tells_what_it_did_not_read_whatever_its_word(lang, left, many):
    told = lambda **k: agentjudge.RunJudgement(state="answered", probability=0.8, texts=26, **k).model_dump()
    page = drawn(
        lang, wrong=["judgeHTML", [told(went_wrong=True, shortened=12, unread=2), {}]], fine=["judgeHTML", [told(went_wrong=False, shortened=12, unread=2), {}]],
        whole=["judgeHTML", [told(went_wrong=True), {}]],
    )
    for name in ("wrong", "fine"):
        assert left in page[name] and many in page[name], page[name]
    assert left not in page["whole"] and many not in page["whole"]
    if lang == "en":
        assert "of its 26 texts" in page["wrong"]
        assert page["fine"].index("not proof") < page["fine"].index("It reads the run alone")  # "That" still points at the score


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_a_report_without_a_source_speaks_of_none_in_every_language():
    report = analyze(make_sample("The bridge is 650 m long.", [], "How long is the North Bridge?"), trained_model(), encode=fake_encode).model_dump(mode="json")
    page = drawn(claim=["claimHTML", [report["claims"][0], report]], side=["sideHTML", [report]])
    for words in page.values():
        assert "by the sources" not in words.lower() and "the sources support" not in words.lower(), words
    assert "No source was given, so only the question was read beside this claim" in page["claim"] and "No source given" in page["side"]
    far = analyze(make_sample("Paris is the capital of France.", [], "How long is the North Bridge?"), trained_model(), encode=fake_encode).model_dump(mode="json")
    fixed = [report["claims"][0] | {"action": a} for a in ("replace", "verify")]
    page = drawn(claim=["claimHTML", [far["claims"][0], far]], replace=["claimHTML", [fixed[0], report]], verify=["claimHTML", [fixed[1], report]], map=["claimMap", [far, 0, 900]])
    assert "No source sentence matches" not in page["claim"] and "No source given" in page["claim"]
    assert "in the sources" not in page["replace"] and "against the sources" not in page["verify"] and "find a source" in page["replace"] and "find a source" in page["verify"].lower()
    assert "backs any claim" not in page["map"] and "No source given" in page["map"]
    for lang in ("ar", "zh", "fr", "ru", "es", "fa"):  # no sentence is left in English
        other = drawn(lang, claim=["claimHTML", [report["claims"][0], report]], side=["sideHTML", [report]])
        assert "source was given" not in other["claim"] + other["side"] and "needs a source" not in other["side"], lang


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_the_light_check_without_a_source_doubts_no_sentence():
    claims = [{"text": "Die Brücke wurde 1932 eröffnet.", "status": "doubtful", "reasons": ["a number is not in the documents"]}]
    light = lambda left: {"claims": claims, "language": "de", "left_out": left, "given": None}
    page = drawn(alone=["lightReportHTML", ["Die Brücke wurde 1932 eröffnet.", light([])]], beside=["lightReportHTML", ["Die Brücke wurde 1932 eröffnet.", light([{"document_id": "source1", "language": "de"}])]])
    assert "Doubtful" in page["beside"] and "No source was given" not in page["beside"]
    assert "Doubtful" not in page["alone"] and "not in the sources" not in page["alone"] and "checked against" not in page["alone"] and "No source was given" in page["alone"]


def test_the_page_has_every_new_word_in_seven_languages():
    i18n = (JS / "i18n.js").read_text(encoding="utf-8")
    keys = ("given.cut", "given.contested", "given.other", "blame.no_sources", "html.sv.dx.no_sources", "html.sv.d.needsSource", "html.sv.alone", "agent.judgeShortened", "agent.judgeNoDocuments",
            "agent.finalTitle.alone", "html.sv.alone.replace", "html.sv.alone.verify", "html.full.lightAlone", "agent.finalTitle.encyclopedia", "agent.finalTitle.plain",
            "agent.judgeOtherPassages", "panels.alone")
    for key in keys + tuple(f"given.{s}" for s in GivenPiece.model_fields["status"].annotation.__args__):
        assert len(re.findall(rf'^  "{re.escape(key)}": ".+",$', i18n, re.M)) == 7, key
    for line in re.findall(r'^  "agent.judgeShortened": "(.+)",$', i18n, re.M):
        assert "{k}" in line and "{n}" in line
    for key in ("agent.judgeTitle", "agent.judgeAsk", "agent.judgeAsking", "agent.read.button", "agent.read.note", "about.s6.sub", "html.ch.d4.b", "html.chx.d4", "html.gd.d4", "html.gd.s6", "html.ag.d_p5"):
        words = re.findall(rf'^  "{re.escape(key)}": "(.+)",$', i18n, re.M)
        assert len(words) == 7 and not any(re.search(r"whole|كله|كامل|整个|整条|toute l'|весь|entera|toda la|کل اجرا", x) for x in words), key  # it may not get the whole of it
    assert (JS / "about.js").read_text(encoding="utf-8").count("words left out · in other words · in dispute") == 1


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_the_agents_last_card_names_what_its_answer_was_read_beside():
    agent = (JS / "agent.js").read_text(encoding="utf-8")
    titles = [x for x in agent.splitlines() if "const finalTitle = " in x or "const liveTitle = " in x]
    given_ = {"given": {"as_source": True}, "left_out": [{"document_id": "source1"}]}
    ready = (({"steps": [{"observation": None}]}, "agent.finalTitle.alone"), ({"steps": [{"observation": "x"}]}, "agent.finalTitle"), ({"steps": [], "given": ["a"]}, "agent.finalTitle.given"),
             ({"steps": [{"observation": "x"}], "given": ["a"]}, "agent.finalTitle.both"), ({"steps": [], "report": {"given": {"as_source": True}}}, "agent.finalTitle.evidence"),
             ({"steps": [], "report": None, "light": given_}, "agent.finalTitle.evidence"), ({"steps": [], "report": None, "light": {"left_out": []}}, "agent.finalTitle.plain"))  # nothing was read beside it
    live = (([{}, 2, False, False], "agent.finalTitle"), ([{}, 0, False, False], "agent.finalTitle.given"), ([{}, 2, True, False], "agent.finalTitle.given"),  # the ordinary answer from the documents
            ([{}, 2, False, True], "agent.finalTitle.encyclopedia"), ([None, 2, False, False], "agent.finalTitle.plain"))
    calls = [f"finalTitle({json.dumps(run_)})" for run_, _ in ready] + [f"liveTitle({json.dumps({'report': report})}, {', '.join(json.dumps(x) for x in rest)})" for (report, *rest), _ in live]
    done = subprocess.run([NODE, "-e", "\n".join(titles) + f"\nconsole.log(JSON.stringify([{', '.join(calls)}]))"], capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [key for _, key in (*ready, *live)]


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_tg5_tells_that_it_did_not_read_the_passages_a_live_answer_was_written_from():
    judged = agentjudge.RunJudgement(state="answered", probability=0.8, texts=5, went_wrong=True).model_dump()
    page = drawn(elsewhere=["judgeHTML", [judged, {"elsewhere": True}]], own=["judgeHTML", [judged, {}]])
    assert "not the passages this answer was written from" in page["elsewhere"] and "passages this answer" not in page["own"]


@pytest.mark.skipif(not NODE, reason="node is not installed")
@pytest.mark.parametrize("lang, line", [("en", "No grade and no guarantee are shown"), ("fa", "نمره و تضمین")])
def test_the_verdict_card_tells_why_a_question_alone_has_no_grade(lang, line):
    card = lambda grade: {"grade": grade, "risk": 0.1, "dimensions": []}
    plain = report_with([]).model_dump() | {"card": card("A")}
    alone = plain | {"card": card(None), "diagnosis": {"blame": "no_sources", "message": MESSAGES["no_sources"]}}
    page = drawn(lang, plain=["verdictHTML", [plain]], alone=["verdictHTML", [alone]], older=["verdictHTML", [alone | {"card": card("A")}]])
    assert page["plain"].startswith("A ") and line not in page["plain"]
    assert not page["alone"].startswith("A ") and line in page["alone"]
    assert page["older"].startswith("A ") and line not in page["older"]  # a report kept from before D-405 stays as it was


def test_a_group_does_not_call_an_answer_read_that_nothing_read():
    group = (JS / "group.js").read_text(encoding="utf-8")
    assert 'r.result.light.left_out?.length ? t("light") : tr("blame.no_sources")' in group
