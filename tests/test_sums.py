"""rag/sums.py: the agent's arithmetic, and the sums an answer writes out (D-404)."""

import pytest

from truth_guardian.rag.sums import apart, as_written, bare_sum, calculate, right_way_round, sums, values_of, with_its_result


@pytest.mark.parametrize(("asked", "result"), [
    ("12 * 3", "36"), ("1945 - 1900", "45"), ("8,848.86 - 8,516", "332.86"), ("8848,86 - 8516", "332.86"), ("8 848,86 - 8 516", "332.86"), ("۱۹۴۵ − ۱۹۰۰", "45"),
    ("12 x 2", "24"), ("0,125 * 8", "1"), ("1,5 + 2,125", "3.625"), ("1.250.000 - 250.000,50", "999999.5"),
    ("45% - 30%", "15"), ("45% - 30", "15"), ("200 * 5%", "10"), ("17 % 5", "2"),
])
def test_a_sum_is_read_as_a_person_writes_it(asked, result):
    assert calculate(asked) == result


def test_spanish_writes_its_thousands_with_a_dot():
    assert calculate("1.250 + 300", "es") == "1550" and calculate("8.848,86 - 8.516", "es") == "332.86" and calculate("12.500 / 2", "es") == "6250"
    assert calculate("0.125 * 8", "es") == "1" and calculate("1.5 + 1", "es") == "2.5"
    assert calculate("1.250 + 300") == "301.25"  # in English it is a decimal


@pytest.mark.parametrize("asked", ["(12 - 5610) ** 0.5", "1e308*10", "1 / 0", "12.05.1950", "three", ""])
def test_a_sum_with_no_result_is_refused_in_words(asked):
    with pytest.raises(ValueError):
        calculate(asked)


def test_a_result_is_also_given_as_the_tasks_language_writes_it():
    assert as_written("1800", "en") == "1800" and as_written("33.333333", "en") == "33.333333 (33.33)"
    assert as_written("1800", "ru") == "1800 (1 800)" and as_written("37.5", "fr") == "37.5 (37,5; 37,50)" and as_written("1550", "es") == "1550 (1.550)"
    assert as_written("332.86", "en", commas=True) == "332.86 (332,86)"


def test_the_sums_an_answer_gets_right_are_found_whole():
    assert sums("La différence est 8 849 - 8 516 = 333 mètres.") == [("8 849 - 8 516", "333")]
    assert sums("They cost 12 x 2 = 24 euros.") == [("12 x 2", "24")] and sums("It was -5 + 12 = 7 degrees.") == [("-5 + 12", "7")]
    assert sums("Each gets 100 / 3 = 33.33 euros.") == [("100 / 3", "33.33")] and sums("- 1964 - 1945 = 19") == [("1964 - 1945", "19")]
    assert sums("They are 45% - 30% = 15% apart.") == [("45% - 30%", "15")] and sums("That is 1520 - 2015 = -495.") == [("1520 - 2015", "-495")]


@pytest.mark.parametrize("text", ["1 500 - 200 = 300 billets en juin", "It was -5 + 12 = 17 degrees.", "(8 - 3) * 2 - 1 = 1", "2^3 + 1 = 4", "12 + 5 = 18"])
def test_the_tail_of_a_sum_is_no_sum(text):
    assert sums(text) == []


def test_a_number_that_is_how_far_apart_two_others_are_is_found_and_a_tail_is_not():
    assert ("1986 - 1950", "36") in apart("It opened in 1950 and closed in 1986, 36 years later.")
    assert apart("Entre 8 849 et 7 516 il y a 333 mètres.") == [] and ("8 849 - 7 516", "1 333") in apart("Entre 8 849 et 7 516 il y a 1 333 mètres.")
    assert apart("It ran from 12.05.1950 at 09:30.") == []
    assert list(values_of("It is 8,848.86 m, or 5.5 miles [3].")) == [8848.86, 5.5]


def test_an_answer_that_is_only_a_sum_is_told_from_a_range_a_date_and_a_score():
    log = [{"tool": "search", "observation": "[1] (war.txt)\nIt was fought in the years 1914–1918 and ended 3–1."}]
    for said in ("1914-1918", "1914-1918.", "۱۹۱۴-۱۹۱۸", "1914 – 1918 [1]", "3-1", "2020-12-10"):
        assert bare_sum(said, log) == "", said
    assert bare_sum("2015 - 1520", log) == "2015 - 1520" and bare_sum("12 * 3 [1]", log) == "12 * 3" and bare_sum("24 / 2.", log) == "24 / 2"


def test_two_numbers_are_turned_round_only_where_how_far_apart_they_are_is_asked():
    assert with_its_result("300 - 500") == "300 - 500 = -200" and with_its_result("300 - 500", distance=True) == "500 - 300 = 200"
    assert with_its_result("1520 - 2015") == "2015 - 1520 = 495"  # two years
    assert with_its_result("12 * 3") == "12 * 3 = 36"
    assert right_way_round("They are 1964 - 2015 = 51 years apart.") == "They are 2015 - 1964 = 51 years apart."
    assert right_way_round("It lost 300 - 500 = -200.") == "It lost 300 - 500 = -200."
