# Annotation guide: is the Guardian right?

Two team members judge the same 60 sentences of AI answers **independently**: no talk about them until both are done. The
Guardian flagged 40 of them and passed 20. It takes each person about two hours and can be done in parts.

1. Open `data/annotation/form.html` in a browser on the computer that holds the project and say whether you are person A or B.
   (The page holds the whole sources, so it is made on that computer and is not in git. To send it to the other person,
   send the file itself.)
2. Read the sentence, then the sources beside it. The sentence the Guardian shows from them is marked.
3. Answer by the buttons. The page keeps the answers in that browser, so it can be closed and opened again.
4. Press **Save my file** at the end and put `claims_A.csv` or `claims_B.csv` in `eval/annotation/`, in place of the empty one.

Judge only against the sources, never by what you know of the world.

| Question | Answers | Meaning |
|---|---|---|
| `verdict_right` | `yes` / `no` / `unsure` | Is the Guardian's word on the sentence right? For a flagged one: the sources really contradict it or do not say it. For a passed one: the sources really bear the whole of it out |
| `type_right` | `yes` / `no` / `na` | Only for a flagged one: do the verdict and the type name the fault rightly? `na` when there is no fault |
| `explanation_helpful` | `1` to `5` | Only for a flagged one: would the explanation, the source sentence and the suggestion let a person see the fault and mend it? 1 = useless, 5 = fully clear |
| `notes` | free text | Anything surprising; keep it short |

The Guardian's words: **contradicted**, the sources say otherwise (a wrong number, name or a reversed statement);
**unsupported**, the sources say nothing that backs it; **insufficient evidence**, no source passage is even about it;
**passed**, it found no fault.

When both files are in place, run `python scripts/annotation_kit.py score`: it gives Cohen's kappa for each question, how
often both people call the Guardian right on what it flagged and on what it passed, and the sentences they do not agree on,
to talk over. Kappa above 0.6 is usually read as substantial agreement; below 0.4 the questions or this guide need to be clearer.

What it can be called: the sentences come from RAGTruth's development answers, which the project was developed on, and the
people are of the team. So the result is "judged by two team members independently", not an independent test.
