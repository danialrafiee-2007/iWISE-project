# Demo script (8 minutes)

The session is at most 15 minutes: a talk of 8 to 10 minutes, then 5 to 7 minutes of questions, and the judges may stop
the talk at 8. So the whole talk ends at 7:40, with its live part, **Check an answer** first of all, in the middle. The
words to say are in the slides' notes (the 27-slide deck, English and Persian); this page is for the person at the
computer. What the pages show was run with today's models on 2026-12-15.

## Before the session

1. Start the app from its desktop shortcut (or `TruthGuardian.bat`) at least five minutes early and wait until the
   Guardian's lamp, at the bottom of the rail, is green. Close other heavy programs: the models need about 6 GB of memory.
2. **Model performance → Check an agent → Check another agent's run**: paste these lines and leave them there, unchecked.

   ```text
   Question: Which troops liberated Bergen-Belsen, and on what date?
   Action: call search('Bergen-Belsen liberation date')
   Observation: Bergen-Belsen concentration camp was liberated on 15 April 1945. About 60,000 prisoners were found inside.
   Thought: The camp was liberated on 15 April 1945. I still need to know which troops liberated it.
   Thought: It was liberated by the American 3rd Armored Division.
   Answer: Bergen-Belsen was liberated on 15 April 1945 by the American 3rd Armored Division.
   ```

3. **Home**: ask "Who wrote the novel Nineteen Eighty-Four, and in what year was it published?". It needs the internet
   and one to two minutes. Open its Truth Guardian check and leave it at the two answers compared.
4. Zoom the browser in (Ctrl and +) until the text can be read on the shared screen, and do not reload the page after that.
5. Keep the demo film ready in another window. A clock must be in sight.

## The talk

| Time | Slides | What is told |
|---|---|---|
| 0:00 | 1 to 5 | Who we are |
| 0:50 | 7, 8 | The problem, and the four things the challenge asks for: a verdict, a risk, the suspicious words, the evidence |
| 1:45 | 9 to 11 | How one check works; our fourteen models; agents are read step by step |
| 3:05 | 12 to 14 | The locked tests, the five harder cases, and what came after them. Late? Leave 13 and 14 out |
| 4:25 | 15, 16 | **The live part**, below |
| 6:25 | 17 to 19 | What is new, whom it helps, AI use and limits told openly |
| 7:30 | 20 | Thank you. The clock shows 7:40 |

## The live part: 1 minute 50 seconds

| Time | Where | What to do | What the page shows |
|---|---|---|---|
| 4:35, 20 s | Home | Nothing: it is open since before the session | The online model's answer and the Guardian's own, each checked, then compared |
| 4:55, 50 s | Model performance → **Check an answer** | Click the card "A wrong year and a wrong citation", and again to check it. Then **Heal this answer** | Hallucinated, risk 0.70. "2022" is marked, beside the source's "February 1945", with the fix 2022 → 1945. Healed: the year is 1945 and the risk 0.07; the page asks the person to see the change for themselves |
| 5:45, 40 s | Check an agent | **Check this run**, then scroll down | The Guardian stops the run at step 3: no tool returned those troops. Below it, TG5 waits for its button on a computer with less than 32 GB of memory: do not press it in the talk |

At 6:25 go back to slide 17, wherever you are.

## If the judges ask to see more

Each takes about a minute, without the internet.

| They ask about | Show |
|---|---|
| Sources that disagree | Check an answer, card "Sources that disagree": the claim is **contested**, not called a hallucination |
| A poor retriever | Card "The retriever fetched the wrong page": weak evidence, and the fault is put on the retrieval |
| Words stronger than the source | Card "Stronger than the evidence": "Most participants" is found to be an overclaim |
| Their own text or file | Check an answer: type or paste an answer, add a PDF, Word or text file. Each sentence shows its source and, from a PDF, the page |
| Evidence that came with the answer | The Evidence box: each quote is looked up in the sources, and an invented one is told |
| Many samples | Check an answer: the ready file of samples, then its table with precision, recall and F1 |
| Can it be fooled? | **Fool the Guardian**: they choose a trick, the page says whether it was caught. It is not always: quantifier edits are caught 50% of the time, certainty edits 40%, opposite words 43% |
| The numbers | **About → Results**, with the reliability diagram |
| The code | **Architecture**: every node opens its own code |

## Questions to expect

- **Why a fusion of models and not one big one?** Each signal sees a different error; the ablations are in
  `docs/DECISIONS.md`, and it runs on a laptop with no internet.
- **Is the risk a real probability?** On RAGTruth dev its calibration error is 0.025, on the locked test 0.069. On a new
  domain it is not, until a domain profile is fitted (0.191 on HaluEval dev).
- **Can the test number be trusted?** The locked answer tests were opened twice, every run is in `eval/locked_runs.log`:
  AUROC 0.856 on RAGTruth test, against 0.827 for LettuceDetect, a published detector.
- **What does it miss?** Opposite words, dialogue (AUROC 0.670), natural agent runs (TG5 0.666), and a wrong word that
  does stand in the source. Persian and the other languages have fewer checks than English.
- **What did AI make and what did you?** `docs/AI_USAGE.md` lists every AI tool with the member who checked its work.

## If something fails

Say so. A page that hangs: reload it once; the models stay loaded. The app does not answer: show the pictures in slides
8, 11 and 16, or play the demo film (3:25). No internet: leave the Home part out; every check runs without it.

## Letting a judge explore alone

**Site tour** at the bottom of the rail: 35 steps through the whole site, in the owner's recorded voice in English (the
other languages show the words). The arrow keys move and Esc leaves.

## After each rehearsal

Write the date, the commit (`git rev-parse --short HEAD`), who spoke, who was at the computer, the time at slides 7, 12,
16 and 20, and what went wrong. Two full ones are needed: one on this computer, one after installing from the release on
another. None is recorded yet.
