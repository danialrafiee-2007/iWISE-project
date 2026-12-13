"""A number that stands somewhere in the sources, but not where they speak of what the sentence says (D-399).

The symbolic check knows a number that is anywhere in the sources, and a long file holds most small numbers somewhere: beside
a file of twenty-seven pages "a check takes 25 s" passed for the 25 of BM25. The place alone does not tell: of RAGTruth's
answer sentences whose number stands only elsewhere, people marked 17% (dev) and 20% (train) as wrong, for a table does not
repeat its words beside every figure. TG3, which reads the sentence beside its closest passages, tells them apart: where it
finds no support either, 66% and 63% are wrong, and where it finds some, 9% and 10%. So such a number is counted with those
that are in no source only when TG3 says so, and TG_FUSION, the exact words, Fix-it and the explanation then read it as they
read any number the sources do not hold.
"""

import re

from truth_guardian.schema import Sample
from truth_guardian.symbolic import EvidenceIndex, _numbers_in
from truth_guardian.text import Sentence
from truth_guardian.tracer import beside

NO_SUPPORT = 0.5  # TG3's risk from which the sentence is taken to have no support
_IN_A_NAME = re.compile(r"(?<=[^\W\d_])\d[\d.,:]*")  # the 25 of "BM25" is no figure


def misplaced(sample: Sample, sentences: list[Sentence], symbolic: list[dict], p3: list[dict]) -> list[dict]:
    """The symbolic rows, with the numbers that stand only elsewhere in the sources counted as unmatched (sym_elsewhere
    names them) in the sentences TG3 finds no support for."""
    given = "\n".join(d.text for d in sample.documents if d.source != "question")
    question = sample.question or ""
    rows = []
    for s, row, read in zip(sentences, symbolic, p3):
        known = {tuple(span) for span in row["sym_spans"]}
        numbers = [m for m in _numbers_in(s.text) if not s.text[: m.start()][-1:].isalpha() and (s.start + m.start(), s.start + m.end()) not in known]
        if not numbers or read["p3_risk"] < NO_SUPPORT:
            rows.append(row)
            continue
        near = EvidenceIndex(_IN_A_NAME.sub(" ", f"{question}\n{beside(given, s.text, question)}"))
        found = [[s.start + m.start(), s.start + m.end()] for m in numbers if not near.number_known(s.text, m)]
        rows.append({**row, "sym_numbers_unmatched": row["sym_numbers_unmatched"] + len(found), "sym_spans": sorted([*row["sym_spans"], *found]),
                     "sym_elsewhere": found} if found else row)
    return rows
