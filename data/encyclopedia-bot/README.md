# What the encyclopedia bot asked on the live site

From 19 to 21 December 2026 a bot on the live site's server (https://www.truthguardian.dev) opened random articles of the
offline Wikipedia, made a question of each, and put it in the Improvement page's queue. A free online model answered it and
the Guardian checked the answer, as it does for a person's question. Nothing was trained.

One file a day, with 3,655 questions in all: 3,562 got an answer the Guardian took as right and 93 did not in three tries.
"Right" is the Guardian's own verdict; no person has checked them.

Each question has the article it came from (`article`), the article's opening words (`reference`), its tries with the model,
the answer (cut at 600 characters), the sources, the verdict and the risk, and, where the Guardian mended the answer, the
mended words (`healed`) and each change. The bot's own files were completed on 21 December from the live site's record: the
changes, the last answers of three questions, and the article's address on Wikipedia. A new copy of the project puts these questions in its Improvement page the first time the page is
opened (`rag/requery.py`, D-474).

The `reference` texts are from the English Wikipedia, under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/);
the article named in `article` lists its authors in its history.

`people.json` is what people asked on the live site, read from its public Improvement page on 21 December 2026: the questions
of its three lists (5 unanswered, 17 flagged, 12 answered only online) and the 22 asked again online, with each try. Its
numbers are those of the live site at that hour; the live site goes on. In a new copy the page shows them as "People on the
site", beside the bot's. They are the live site's visitors, not this computer's.
