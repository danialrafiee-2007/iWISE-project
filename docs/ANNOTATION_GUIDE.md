# Annotation guide: is the Guardian right?

Two team members judge the same 60 sentences of AI answers **independently**: no talk about them until both are done. The
Guardian flagged 40 of them and passed 20. It takes each person about two hours and can be done in parts.

## Handing the forms out (the person who holds the project)

1. The two forms are `data/annotation/form_A.html` and `form_B.html`, one for each person. They hold the whole sources, so
   they are not in git; on a new install, `python scripts/annotation_kit.py rebuild` makes them again from the sentences in
   `eval/annotation/`, while no answer is in those files.
2. Send `form_A.html` to person A and `form_B.html` to person B as a file (a message, an email or a USB stick; about
   210 KB each). Nothing else is needed: the page runs in a browser with no server, no internet and no project.
3. When a filled file comes back, put it in `eval/annotation/` in place of the empty one of the same name.

## Filling a form (each person)

1. Save the file on a computer (not a phone) and open it in Chrome, Edge or Firefox. It says which person it is for.
2. Read the sentence, then the question and the sources beside it, and answer the first question: **do the sources back
   this sentence?** Nothing of the Guardian's is shown yet, so that its word does not lean on yours.
3. Then the Guardian's word opens: its verdict, the words it marks and the source sentence it shows. Your first answer
   now stays as given; if you pressed the wrong one, say so in the notes. For a sentence it flagged, answer the two
   questions that follow.
4. The page keeps the answers in that browser, so it can be closed and opened again; do not clear the browser's data and
   use the same browser until the end.
5. Press **Save my file** at the end. `claims_A.csv` or `claims_B.csv` comes into the browser's downloads: send it back.

Judge only against the sources, never by what you know of the world.

| Question | Answers | Meaning |
|---|---|---|
| `sources_back` | `yes` / `partly` / `no` / `unsure` | Asked first, before the Guardian's word: do the sources back the sentence? `yes`: the whole of it; `partly`: some of it but not all; `no`: they say otherwise, or nothing that backs it |
| `type_right` | `yes` / `no` / `na` | Only for a flagged one, after the Guardian's word: do the verdict and the type name the fault rightly? `na` when there is no fault |
| `explanation_helpful` | `1` to `5` | Only for a flagged one: would the explanation, the source sentence and the suggestion let a person see the fault and mend it? 1 = useless, 5 = fully clear |
| `notes` | free text | Anything surprising, or a first answer pressed by mistake; keep it short |

The Guardian's words: **contradicted**, the sources say otherwise (a wrong number, name or a reversed statement);
**unsupported**, the sources say nothing that backs it; **insufficient evidence**, no source passage is even about it;
**passed**, it found no fault.

## The result

When both files are in place, run `python scripts/annotation_kit.py score`. A flag counts as right when a person found that
the sources do not back the sentence, or back only part of it; a pass counts as right when they back the whole of it;
`unsure` is left out. It gives:

- Cohen's kappa for each question, between the two people;
- how often each person, and both when they agree, find the Guardian right on what it flagged and on what it passed;
- how often the Guardian and each person match RAGTruth's own labels of the same sentences (a sentence is "not backed"
  there when one of the spans RAGTruth's annotators marked falls in it), which also shows how close the two people come
  to RAGTruth's annotators;
- the sentences on which the two people's first answers differ, to talk over.

Kappa above 0.6 is usually read as substantial agreement; below 0.4 the questions or this guide need to be clearer. The
two filled files hold the sentences and the answers but not the sources, so they are committed with the result.

What it can be called: the sentences come from RAGTruth's development answers, which the project was developed on, and the
people are of the team. So the result is "judged by two team members independently", not an independent test.
