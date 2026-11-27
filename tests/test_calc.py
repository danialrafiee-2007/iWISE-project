"""The calculation verifier (calc.py, C2): explicit calculations recomputed, precise rather than eager."""

from truth_guardian import calc
from truth_guardian.schema import Document, Labels, Meta, Sample
from truth_guardian.text import split_sentences


def _sample(answer: str, *sources: str) -> Sample:
    return Sample(id="t", question="q", documents=[Document(id=f"d{i}", text=t) for i, t in enumerate(sources)], answer=answer,
                  labels=Labels(response="grounded", spans=[]), meta=Meta(dataset="t", task="qa", split="dev", group_id="g"))


def _findings(answer: str, *sources: str) -> list[calc.Finding]:
    s = _sample(answer, *sources)
    return [f for c in calc.check_sample(s, split_sentences(answer)) for f in c.findings]


def test_a_percent_change_the_sources_bear_out_is_verified_with_its_formula():
    (f,) = _findings("Revenue grew 12% to $134 million in 2024.", "Revenue was $120 million in 2023 and reached $134 million in 2024.")
    assert f.kind == "change" and f.verified and "120 to 134" in f.detail


def test_a_wrong_percent_change_is_flagged_with_the_right_value():
    (f,) = _findings("Revenue grew 15% to $134 million in 2024.", "Revenue was $120 million in 2023 and reached $134 million in 2024.")
    assert not f.verified and f.stated == "15" and f.expected == "12"


def test_a_fall_is_read_from_the_larger_to_the_smaller_value():
    (f,) = _findings("Sales fell 20% in the second quarter.", "Sales were 500 units in the first quarter and 400 units in the second quarter.")
    assert f.verified


def test_a_hedged_or_bounded_change_is_accepted_within_its_words():
    assert _findings("Revenue grew nearly 12% to $134 million.", "Revenue rose from $120 million to $134 million.")[0].verified
    assert _findings("Revenue grew more than 10% to $134 million.", "Revenue rose from $120 million to $134 million.")[0].verified


def test_a_level_is_not_read_as_a_change():
    assert _findings("In 2012, 18 percent of Americans were binge drinkers, up from 14 percent in 2005.",
                     "In 2012 about 18% of adults binge drank; in 2005 the share was 14%.") == []


def test_a_number_the_sources_state_is_not_treated_as_computed():
    assert _findings("Revenue grew 12% last year.", "Revenue grew 12% last year, the company said.") == []


def test_ambiguous_operands_are_left_alone():
    assert _findings("Revenue grew 15% last year.", "Revenue was $120 million, costs were $80 million and profit $40 million.") == []


def test_a_total_of_the_answer_s_own_parts_is_checked():
    (f,) = _findings("The crash killed 25 men, 20 women and 12 children, a total of 59 people.", "The crash killed 25 men, 20 women and 12 children.")
    assert not f.verified and f.expected == "57"
    (g,) = _findings("The crash killed 25 men, 20 women and 12 children, a total of 57 people.", "The crash killed 25 men, 20 women and 12 children.")
    assert g.verified


def test_a_total_of_the_restated_source_sentence_is_checked():
    (f,) = _findings("The two plants employ 1,700 workers in total.", "The plant in Ohio employs 1,200 workers and the plant in Texas employs 450 workers.")
    assert not f.verified and f.expected == "1650"


def test_a_gap_in_years_is_checked_in_words_or_digits():
    (f,) = _findings("The attackers were arrested in 2014, three years after the 2012 attack.", "The attack took place in 2012.")
    assert not f.verified and f.expected == "2"
    assert _findings("They were arrested in 2014, two years after the attack.", "The attack took place in 2012 in the capital.")[0].verified


def test_written_arithmetic_is_recomputed():
    (f,) = _findings("Total labor time: 48 hours x 10 = 490 hours.", "Workers do 48 hours a week.")
    assert not f.verified and f.expected == "480"


def test_chained_arithmetic_is_evaluated_whole_with_precedence():
    (f,) = _findings("The total area is 32 + 80 + 40 = 152 square feet.", "Doors and windows cover 32, 80 and 40 square feet.")
    assert f.verified
    (g,) = _findings("The net area is 144 - 152 = 48 square feet.", "The room has 144 square feet.")
    assert not g.verified and g.expected == "-8"
    (h,) = _findings("That makes 2 x 30 + 15 = 75 minutes.", "Two sessions of 30 minutes and a 15 minute break.")
    assert h.verified


def test_an_equation_of_rates_is_not_read_as_a_result():
    assert _findings("The speed is 1 mile / 1 minute = 60 miles / 60 minutes.", "The car drives one mile a minute.") == []


def test_fixes_give_the_right_value_of_a_wrong_calculation():
    row = {"calc_wrong": 1, "calc_spans": [[13, 15]], "calc_original": "15", "calc_replacement": "12", "calc_evidence": "src", "calc_detail": "d"}
    (s,) = calc.fixes(row)
    assert (s.start, s.end, s.replacement) == (13, 15, "12")
    assert calc.fixes({"calc_wrong": 0}) == []
