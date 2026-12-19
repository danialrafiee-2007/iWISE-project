# Truth Guardian

Hallucination detection and reliability assessment for RAG and agentic AI answers.
Entry for iWISE 2026 AI & Web Programming Challenge, AI Challenge 4.

By Danial Rafiee, Mojdeh Ghazvinian, Sepehr Kakoli and Majid Rafiee: [the team](#the-team) and its
[originality declaration](#originality-declaration).

<!-- D-426: the live site on the team's server, above the installer. -->
<p align="center">
  <a href="https://www.truthguardian.dev">
    <img alt="Open the live site, www.truthguardian.dev" src="https://img.shields.io/badge/Open-Live%20site%20%C2%B7%20www.truthguardian.dev-1f6f8b?style=for-the-badge&logo=googlechrome&logoColor=white">
  </a>
</p>

<p align="center">
  <b>The quickest way to see it: the live site.</b> The same app runs on the team's own server at
  <a href="https://www.truthguardian.dev">www.truthguardian.dev</a>; click the button and it opens in the browser, with nothing to download or
  install. Everyone who opens it shares the one server, so a long check may wait its turn, and what is typed there
  reaches that server. If the page does not open, the server is off: the file below runs the same app on your own
  computer, offline.<br>
  <sub>GitHub opens links in the same tab: to keep this page open, Ctrl+click the button (or click it with the mouse
  wheel) and the site opens in a new tab.</sub>
</p>

<!-- D-223: the judges' one file, downloaded straight from the latest Release with one click. -->
<p align="center">
  <a href="https://github.com/danialrafiee-2007/iWISE-project/releases/latest/download/Get-Truth-Guardian.bat">
    <img alt="Download Get-Truth-Guardian.bat" src="https://img.shields.io/badge/Download-Get--Truth--Guardian.bat-2f9a64?style=for-the-badge&logo=windows&logoColor=white">
  </a>
</p>

<p align="center">
  <b>Judges: this one file is all you need.</b><br>
  1. Click the button above: <code>Get-Truth-Guardian.bat</code> downloads (24 KB).<br>
  2. Double-click it. If Windows says it protected your PC, choose <b>More info</b>, then <b>Run anyway</b>.<br>
  3. Press <b>Enter</b> once for the drive it offers (it lists every drive's free space; about 48 GB is needed) and wait:<br>
  it downloads the code and the models, checks every file, sets everything up and opens Truth Guardian in your browser,
  offline from then on.<br>
  Next time: the <b>Truth Guardian</b> shortcut on the desktop. Everything else is automatic.
</p>

<!-- D-430: GitDiagram's map of this repository, an outside AI tool's drawing. -->
<p align="center">
  <a href="https://gitdiagram.com/danialrafiee-2007/iwise-project">
    <img alt="View the repository diagram on GitDiagram" src="https://img.shields.io/badge/View-Repository%20diagram%20%C2%B7%20GitDiagram-5b5bd6?style=for-the-badge&logo=diagramsdotnet&logoColor=white">
  </a><br>
  <sub>A map of the repository's main parts and how they connect: the checking engine, the web app, the document chat and
  its memory, and the readers for speech, images and scans; click a part to open its file. GitDiagram, an outside AI tool,
  drew it from this repository on 11 December 2026; every file it names was checked to exist. The app's own Architecture
  page shows the engine's real code.</sub>
</p>

<!-- D-377, D-443: the team's demo film, in its own release, not needed to install. -->
<p align="center">
  <a href="https://github.com/danialrafiee-2007/iWISE-project/releases/download/demo-film-20261210/Truth-Guardian-demo-film-1080p.mp4">
    <img alt="Download the demo film" src="https://img.shields.io/badge/Watch-Demo%20film%20%283%3A25%29-1f6f8b?style=for-the-badge&logo=youtube&logoColor=white">
  </a><br>
  <sub>The team's demo film (3 min 25 s, 1080p, 79 MB, MP4), in its own
  <a href="https://github.com/danialrafiee-2007/iWISE-project/releases/tag/demo-film-20261210">release</a>; it is not
  needed to install or run the project.</sub>
</p>

<!-- D-423, D-444: the project overview, PowerPoint and PDF, in the film's release. -->
<p align="center">
  <a href="https://github.com/danialrafiee-2007/iWISE-project/releases/download/demo-film-20261210/Truth-Guardian-project-overview.pdf">
    <img alt="Read the project overview (PDF)" src="https://img.shields.io/badge/Read-Project%20overview%20%28PDF%29-6f837a?style=for-the-badge&logo=adobeacrobatreader&logoColor=white">
  </a>
  <a href="https://github.com/danialrafiee-2007/iWISE-project/releases/download/demo-film-20261210/Truth-Guardian-project-overview.pptx">
    <img alt="Download the project overview (PowerPoint)" src="https://img.shields.io/badge/Download-PowerPoint-6f837a?style=for-the-badge&logo=microsoftpowerpoint&logoColor=white">
  </a><br>
  <sub>The project overview in 41 slides (PDF 7.7 MB, PowerPoint 10.5 MB): the challenge and our answer, one real check from
  verdict to repair, the app page by page, the team's own models, the results and what it still misses. It is in the film's
  release and the latest one, with each file's SHA-256.</sub>
</p>

<!-- D-424: the AI usage disclosure, one click from the top of the page. -->
<p align="center">
  <a href="docs/AI_USAGE.md">
    <img alt="Read the AI usage disclosure" src="https://img.shields.io/badge/Read-AI%20usage%20disclosure-3c7a9a?style=for-the-badge&logo=readthedocs&logoColor=white">
  </a><br>
  <sub>Every AI tool used to build the project, what it did, and who on the team checked it
  (<a href="docs/AI_USAGE.md"><code>docs/AI_USAGE.md</code></a>).</sub>
</p>

<p align="center">
  Took GitHub's green <b>Code</b> button, <b>Download ZIP</b>, instead? That ZIP is the source code alone, without the
  models. Unzip it and double-click <code>TruthGuardian.bat</code> in it: the first time it runs
  <code>Get-Truth-Guardian.bat</code>, which downloads and sets up the whole project as above; after that it starts the
  installed copy, as the desktop shortcut does, with no new download (D-375).
</p>

<p align="center"><sub>The link always gives the newest release's file; the
<a href="https://github.com/danialrafiee-2007/iWISE-project/releases/latest">release page</a> lists its SHA-256 to check
it before running. The rest of this repository is the project's source code, tests and documents.</sub></p>

## What Truth Guardian does

An AI system that answers from documents (RAG) or works in steps with tools (an agent) can say things its sources do
not hold. Truth Guardian reads the answer beside the sources it was given, or an agent's whole run, and says which
claims rest on the sources, which contradict them and which have nothing behind them. It marks the exact words, names
the kind of error, recomputes the calculations, and gives a risk that reads as a probability.

- **The checking models run on the computer, on its processor, with no internet.** The team trained most of them
  (TG1 to TG7, TG_AUDIO, TG_IMAGE; see [The team's models](#the-teams-models)). TG_FUSION, the team's fusion model,
  weighs their signals into one verdict.
- **English, Persian and other languages.** English answers go to the full English engine. Persian answers over
  Persian sources go to TG2. Arabic, Chinese, French, Russian and Spanish go to TG_FUSION_MULTI. Any other mix gets a
  lighter check of numbers, dates and names, and the report says so. One document in a language the check cannot read
  beside the answer's is left out and named, and the answer is checked against the others.
- **Text, sound and images.** A recording or an image becomes text the Guardian can check: TG_AUDIO hears speech,
  Tesseract reads the words in an image, and TG_IMAGE describes it, marked as an opinion.
- **Online help is free only.** No paid service is used. Free online models answer beside the Guardian in the chat;
  the Guardian's own verdict always comes from the models on the computer.
- **Nothing is trained on what it sees.** The models stay as they were measured. "Learning" means keeping answers the
  Guardian has checked, so they can be given offline next time (D-222).

## Who it is for

- **Teams that build RAG and agent systems**, to check an answer before a user sees it: on the page, or from their own
  program through `POST /api/analyze`.
- **AI evaluation and safety teams**, to see a calibrated risk, the exact words in doubt and the evidence behind each
  decision, for one answer, a group of samples or an agent's whole run.
- **Students and teachers**, to see which part of an AI answer is backed, and by what.
- **Journalists and analysts**, to check names, dates and numbers against the sources.

It suits private documents too: the checking models never go online. It helps a person judge an answer and does not
replace that judgement; [what it still misses](#results) is listed with the results.

## For judges: one download

**One file does everything:** download `Get-Truth-Guardian.bat` ([direct
link](https://github.com/danialrafiee-2007/iWISE-project/releases/latest/download/Get-Truth-Guardian.bat)) from the
latest [Release](https://github.com/danialrafiee-2007/iWISE-project/releases/latest) and double-click it. Its one
question comes first: which drive to use (it lists every drive with its free space and makes the folder `iWISE_Truth
Guardian` there; a new install needs about 48 GB). Then it runs on its own (D-372):
- It downloads the source code of this repository's main branch, so it always gets the newest code.
- It downloads everything else from the public Hugging Face repo
  [`Majid1511360/truth-guardian-models`](https://huggingface.co/Majid1511360/truth-guardian-models), at one fixed
  revision: 409 files, 38.6 GB. These are the models, the offline encyclopedia (Wikipedia through Kiwix), llama.cpp's
  server, the helper models, and the site's own record (its memory, library, Improvement queue and the Liar's rounds).
- It checks every file against that repo's `manifest.json` by its SHA-256.
- It downloads uv (Python's manager, SHA-256 checked) and runs `TruthGuardian.bat setup`, which installs Python and the
  packages into the folder and builds the datasets from their official sources.
- It opens the online helpers' keys, which come locked with the code in `deploy/api-keys.enc`.
- It chooses a free port from 8765, puts a **Truth Guardian** shortcut on the desktop and opens the app in the browser.

A broken download resumes where it stopped. Run again, it fetches only what is new or missing and never replaces the
record already on the computer. Without internet, it starts the copy already there. It installs nothing in Windows and
needs no administrator (D-213, D-217, D-372). Windows may warn about a file from the internet: choose **More info**,
then **Run anyway**. The release page gives the file's SHA-256, to check it first.

**Needs:** Windows 10 (version 1803) or newer, 64-bit; about 48 GB free on the chosen drive; 16 GB of memory; internet
for the first download only.

## Running it

After the install, the **Truth Guardian** shortcut on the desktop finds a free port and starts the app, with no
internet needed. Keep its black window open while using the app; close it to stop the app. In the project folder,
`TruthGuardian.bat` does the same and more:

| Command | What it does |
|---|---|
| `TruthGuardian.bat` | start the web app (port 8765) and open the browser; if it is already running, just open it |
| `TruthGuardian.bat setup` | once, with internet: install Python and the packages and build everything into this folder |
| `TruthGuardian.bat check` | list what is present and what is missing |
| `TruthGuardian.bat test` | run the test suite |
| `TruthGuardian.bat smoke` | end-to-end check of the web app against the real models |
| `TruthGuardian.bat help` | the commands and options |

Options: `--port N`, `--no-browser`. In a folder with the source code alone (GitHub's Download ZIP, or a clone never
set up: nothing installed and no models), a start with no options runs the copy that `Get-Truth-Guardian.bat`
installed, or, with none yet, hands over to `Get-Truth-Guardian.bat` beside it (D-375).

**Starting.** The app opens full screen in its own browser window, in English, at 80 % of the screen's scale (D-238, D-422; F11 leaves full screen). Its
black window first lists every model the app runs (`TruthGuardian.bat check` prints the same list), then loads each one
with its version and the seconds it took (D-236). The Guardian is ready in about 86 seconds from a cold disk and 38
seconds warm on the team's laptop; the home page shows a countdown until then (D-338). The sound and image readers load
after it.

**Memory.** The app holds about 13.6 GB of committed memory and the image model's server about 2.2 GB (D-236); the
team's laptop has 16 GB. TG5, the judge of a whole agent run, needs about 10 GB more at its peak and starts only when
a run is judged: on a computer with at least 12 cores and 32 GB the page asks it by itself, on a smaller one it offers
a button (D-273, `web/device.py`).

**What goes online.** The checking models never do. With internet, free online models answer in the chat beside the
Guardian, give a second reading of images and recordings, and the Improvement page's bot asks unanswered questions
again (`TG_REQUERY=0` turns it off). The keys come locked with the code and are opened into `free.local.env`
(`free.example.env` lists the names). Without keys, a keyless service and Wikipedia still answer. Without internet, the
Guardian answers alone from the documents and the offline encyclopedia.

## The site

The site is plain HTML5, CSS3 and JavaScript in `src/truth_guardian/web/static_html`: no framework, no build step, no
CDN or online font, nothing that needs Node. The first site, in React with bought visual layers, was removed for the
final project (D-214).

It opens on a board coming to life (D-239). Circuit traces in the logo's green grow from the edges toward the middle;
lightning weaves a round metal guard, its eight tabs turning clockwise, and the name rises beneath, with crackle, hum
and a spoken "Truth Guardian" (D-244, D-355). A click, a scroll, a touch or a key sends the logo to the top, and the
emerald turns to glass so the site shows through (D-349).

Its surfaces are liquid metal in the project's own emerald, mint and peach (D-432): one WebGL2 shader of the site's own
(`js/metal.js`) draws them behind the page, while every word, button and field stays real HTML. Where a browser has no
WebGL2 or the computer no working graphics card, and in a high-contrast theme, the site keeps its glass; for people who
asked for less motion the metal stands still.

A running check is drawn as a map of its own code (`js/diagram.js`, D-433): every step the engine takes is a box with the
file it lives in, lit while it works and marked with its seconds when done, under an hourglass. The map stays above the
report, and a click on a box shows what that step gave for each sentence and where it went (`js/output.js`, D-434). The
claim map of a report is drawn the same way, and a click on a claim, its evidence or a source opens it in full, the
sentences the answer rests on marked in the source (D-435). Each question card, and each trick of Fool the
Guardian (D-437), wears a free picture from Wikimedia Commons of what it is about, kept in the site with its
[author and licence](src/truth_guardian/web/static_html/cards/CREDITS.md).

It is one page whose parts change softly, with a rail on the left (on the right in Persian and Arabic):

| Page | What it holds |
|---|---|
| **Home** | the chat: a question goes to a free online model and to the Guardian at once, and the two answers are checked and compared (see [The home chat](#the-home-chat)) |
| **Model performance** | three tabs: **Check an answer**, **Check an agent**, **Fool the Guardian** (see [Model performance](#model-performance)) |
| **Architecture** | the engine's real code as a live map in six parts around the Guardian, every node opening its code; then **What runs in each part** and **How each input goes through**, step by step through the code and the models |
| **Team** | the team |
| **About** | eight tabs: **Progress** (a live chart of every measured step of the models), **The challenge**, **How it works**, **Where it runs**, **Sources and licences**, **Data**, **Models**, **Results** (with the reliability diagram) |
| **Contact us** | a message sent by e-mail to the team (below) |
| **Improvement** | what the questions asked on this computer show, and what was done about them (see [Improvement](#improvement)) |

At the bottom of the rail are the **site tour**, the **language** menu, **Improvement** and three lamps: the local
models, the free online models and the Guardian. The tour walks the judges through the site and its brain in 35 steps,
in the owner's recorded voice in English (other languages show the words without the voice), with a soft lens moving
over each word as it is said (D-354, D-356, D-365). The **activity log**, a button in the bottom corner, shows in three
tabs what the person does on the page, what the engine does, live, and the project's history, downloadable as CSV or
JSON; the engine's rows are also kept in `runtime/logs`.

The interface speaks English, Arabic, Chinese, French, Russian, Spanish and Persian (the globe in the rail; every start
opens in English, D-238); Persian and Arabic pages read right to left. The translations were made with AI and have not
yet been read by native speakers. Answers and reports come in the question's language (D-249), and the check is chosen
from the language of the texts.

The **Contact us** page sends each message by SMTP to the team's mailbox (fixed in `contact.py`). Copy
`smtp.example.env` to `smtp.local.env` (ignored by git) and fill in the sending account, for Gmail an app password; or
set `TG_SMTP_USER` and `TG_SMTP_PASSWORD` (and, if needed, `TG_SMTP_HOST` and `TG_SMTP_PORT`). Without them the page
opens the visitor's own e-mail program with the message ready.

## The home chat

A question, typed or spoken (TG_AUDIO writes the words into the box), with any documents, recordings or images added
by the paperclip, goes two ways at once (D-341, `rag/both.py`, `POST /api/ask/both`):

1. **Online.** A free online model answers. It is given the question, the words read from the files and the
   conversation's memory.
2. **The Guardian.** The local model writes its own answer from the person's documents, the project's documents and the
   offline encyclopedia.

Both answers are checked against sources by the Guardian on this computer, then compared sentence by sentence: agreed,
disputed or unclear. The chat shows the online answer, or the Guardian's own when no online answer came. The answer
stands alone in its bubble; **Truth Guardian check** opens the full report in a window over the page (D-253). The report
holds each claim with its verdict and the words that carry it, the claim map (TG_CLAIMMAP: each claim, the evidence it
rests on and its source), the calculations recomputed (TG_CALC), the suspect words underlined, every source with its
label, and the models that took part. A flagged answer is healed and checked again.

- **The local model** is TG_IMAGE, the team's Qwen3-VL-2B, as a GGUF file served by llama.cpp's `llama-server` on
  127.0.0.1 (context 4,096 tokens, four threads, no GPU). It writes at most 400 tokens and cites its passages as [n].
- **The online models** are tried in order: Groq, NVIDIA, Cloudflare Workers AI, Mistral and OpenRouter, each with up
  to ten keys used in turn, then Pollinations, which needs no key (one answer every 45 seconds). `TG_FREE_PROVIDER`
  forces one service (`rag/free.py`).
- **The sources the Guardian reads** for an online answer: the pages the model named, Wikipedia in the question's
  language and in English, a Tavily web search (for Persian, also one over nine reliable Persian sites, D-196), facts
  from Wikidata, World Bank figures and OpenAlex works (D-197), and the person's documents and the encyclopedia. Each
  source is labelled: supports, contradicts, unrelated, could not be opened, or read but not judged.
- **Memory** (D-252, `rag/memory.py`). The conversation is kept on this computer (`data/web/memory/memory.sqlite`, up
  to 2,000 turns). The online model gets the last six turns and the six closest to the question; the person's own words
  become a source, labelled as theirs. When the online model has no answer, the Guardian looks again on this computer
  and says where it looked (`rag/recall.py`).
- **What it learned online** (D-222, `rag/learned.py`). An online answer the Guardian finds grounded, with a source that
  supports it and none that contradicts it, is kept in the library's own collection (at most 100). The next time the
  question, or one close to it, is asked, the local model answers offline from those words and the Guardian checks that
  answer again. The judges' download brings the team's own record from Hugging Face (D-372); this repository keeps the
  project's own six examples, `data/web/learned_seed.json` (`scripts/build_learned_seed.py`).
- **Its own name.** The online model is told what it is, what it says about itself is checked, and "What is your name?"
  is answered from the record (D-251, D-340).

A question with its online answer takes about one to two minutes on the team's laptop (D-341). Without internet the
Guardian answers alone. `POST /api/ask` and `POST /api/ask/free` remain, for a server older than `/api/ask/both` and
for recall.

### The document library

Files the person adds and the project's own documents are cut into passages of up to 120 words that keep their page,
embedded once with multilingual E5 and kept in `data/web/library/library.sqlite`, offline (D-163). Search fuses meaning
with word search (E5 and BM25), in any checked language and across them. `GET /api/library` lists,
`POST /api/library/documents` adds a file with its progress streamed, `DELETE /api/library/documents/{id}` removes one
of the person's own, and `POST /api/library/search` returns the closest passages and `enough`, whether they are close
enough to hold an answer. On XQuAD (`scripts/evaluate_retrieval.py`, half its articles held out) the right paragraph is
in the top five 98.8 to 100% of the time in the same language and 89.2 to 99.0% over English; encyclopaedia paragraphs
are an easy case, so real documents will do less well. `enough` is weaker: it refuses 57 to 90% of questions the library
cannot answer in the same language, and across languages only the clearly unrelated. A recording or an image goes in as
text (D-165): what was said with its time, the words read in the image, and the image model's description, marked as
its opinion.

### The offline encyclopedia

English Wikipedia in two files from Kiwix (`top_nopic`, 2.75 GB, and `all_mini`, 14.39 GB), served on this computer only
by kiwix-serve, a separate program (D-326, `rag/encyclopedia.py`). The home chat's Guardian reads it, and the agent can
use it as a tool. A search with five articles takes about 0.67 seconds; for 500 test questions the answer was in the
five articles found 40.8% of the time. Offline, an English question is searched as it is and one in another language is
not; online, the online model names the articles to read (D-341).

## Model performance

### Check an answer

An answer with its question and sources, checked by the whole Guardian, with the report described above, a domain
profile to choose (TG_PROFILES) and **Heal this answer** (`POST /api/heal`). Its cards hold 14 ready examples and then
a queue of 2,257 labelled development answers, a few at a time (D-318). The task (question and answer, summary, data to
text) is told from the texts (D-339). A file added before a card is chosen stays beside that card's own sources and is
checked with it, and the report says of each file, here and in Check an agent, whether it was read and how many of the
answer's sentences rest on it, also when the Guardian stopped the agent's run (D-392); one word in common is not enough
to rest on it (D-393).

**Heal this answer** mends the answer in rounds: a wrong number or name becomes the value in the sources, a contradicted
sentence becomes the source sentence, an unsupported clause is taken out, and the whole answer is checked again until
nothing is left to change. A name or a source sentence is put in only where the source speaks of the same thing (D-407).
A wrong word that does stand in the source passes the second check too, so an answer into which words were put is not
called grounded, whatever its new check says: the page shows **See the change yourself**, without a grade, and asks the
person to read each change (D-413). Of 249 healed cases, 38 ended grounded with words put in, 32 with the right word
back and 6 with a wrong one; an answer healed by taking words out keeps its verdict. The local model's own answers, in
the chat and in our agent, are healed only by taking words out (D-170).

**Evidence** given with an answer has its own optional box, here and in Check an agent (D-387). Each of its sentences is
looked up in the sources: word for word, quoted with words left out, in other words, in dispute between the sources,
different, or in none. A quote's numbers are compared with their sign and unit ("5 degrees" is not a quote of "-5
degrees"), and where the source's sentence says more than the quote, the whole of it is shown: what three dots leave out
may be the word that matters (D-403). It never counts as a source beside them, so an invented passage cannot make an
invented answer look grounded; only when no source is given does it stand in for one, and the report says so. An answer
given with its question alone is read beside the question, and the report says that this does not show whether it is
true. It then shows no grade, no triage lane and no conformal guarantee, which were all measured on answers with sources
(D-405). In a language no full check reads nothing is checked then, and the page says so.

**Several samples together** (D-400, `web/groups.py`, `js/group.js`). The page turns to a group by itself when there are
several answers, never for several files alone, which stay one answer's sources. Two ways in: a JSONL file of samples in
the same file box (each line with any of `question`, `documents`, `answer`, `evidence`, `agent_log`, `label`, `type`; a
ready [example](src/truth_guardian/web/static_html/samples/truth-guardian-samples.jsonl) is on the page), or **Add the
next sample too** under the form, which makes the sample there the first row, with its report when it has one. Each sample is checked
on its own with its own sources. When several files are given, the site finds each answer's file by the words they
share, marks it as its guess before anything is checked, and the person can change it; an answer it is not sure of waits
for a choice. Files may come one after another: with each, the answers whose file no person gave or chose are matched
anew, and one that moves loses its report and waits for a new check (D-402). Every report is shown as soon as it is
ready and Stop keeps what is done. The table then gives each verdict, risk and number of flagged sentences, and, where
the right answer is known, the share judged right, precision, recall, F1 and what was missed or wrongly flagged; CSV and
JSONL take it away. A group holds at most 100 samples. Samples, files and reports are kept on this computer only
(`data/web/groups/groups.sqlite`), the page says so and deletes them on request. Every earlier group stands in a row
under the form, where a click opens it again with its reports (D-402, D-436); a hosted demo keeps nothing.

**The page of a PDF** stands beside each sentence the report shows from it, "Source 1 · page 7", here, in Check an
agent, under a chat answer and in our agent's citations (D-396, `pages.py`), for scanned pages too. Text with no pages
(typed, Word, HTML, plain text) gets none, and when the person changes a file's text, only the sentences that still
stand as the file had them keep theirs. The number printed at the head or foot of the pages is left out of the text: a
page's 25 is no fact of the document. The numbers of a Persian or Arabic PDF, which the PDF library turns round (1405 as
5041), are put right by a second reader (D-411): of nine Persian files' numbers 23% stood as on the page before, 98%
now.

**A number that stands on another page** is told (D-399, `elsewhere.py`). A long file holds most small numbers
somewhere, so "a check takes 25 s" used to pass for the 25 of a name, BM25, pages away. Such a number now counts as
missing when it does not stand where the sources speak of the sentence and TG3 finds no support for the sentence either;
the place alone does not tell, as most figures of a table stand far from their words. And an answer of one sentence has
that sentence's own risk: TG_FUSION learned on longer answers and passed 0.12 for a sentence it held at 0.74. On
RAGTruth dev answers changed in one number and checked beside a long file that holds it elsewhere, those no longer shown
as grounded went 24 → 48 of 50 for one-sentence answers and 43 → 48 of 50 for whole ones, with no more right answers
doubted (2 and 10, before and after; `eval/results/numbers_20261213.json`). It does not tell every one: of eleven wrong
numbers written by hand about our own 27-page slides three still come out as grounded, alone or among right sentences,
and none of the ten right ones is doubted.

**A suggested correction** is made only from a sentence that speaks of the same thing (D-401, `correct.py`): the 8 euros
of a child's ticket are not proposed for an adult's, nor one of several numbers with nothing to choose by; then the
closest sentence is shown without a number. Of the numbers it proposes for a changed one, beside the answer's own
sources, 93% are the right one (81% before); about one right proposal in eight is no longer made
(`eval/results/fix_numbers_20261213.json`, RAGTruth dev).

**Equal quantities, signs and whose name it is** (D-407). "0.65 km" beside a source's "650 m" used to be called a
hallucination; the sources are now read with the answer's unit beside their own (`quantities.py`), and a wrong
conversion gets no such help. A number with the other sign than in its source sentence ("5 degrees" for "-5 degrees") is
found. A name is proposed, and a source sentence put in a claim's place, only when the source speaks there of the same
thing (`subject.py`): the designer of the tunnel is not proposed for the bridge's. In cases made for it: right
conversions called grounded, 7 → 80 of 80 in English and 1 → 43 of 60 in Persian, and wrong ones caught as before (124
of 140); other signs caught, 1 → 31 of 42 and 29 → 32 of 32; source sentences about something else put in by Heal, 8 →
3, with as many right words back (65). No verdict changed on the 1,407 development answers compared
(`eval/results/faults_20261214.json`). Of the names proposed for 1,000 changed ones, 86% are the right one (67% before):
wrong ones 91 → 26, right ones 188 → 154 (`eval/results/fix_names_20261214.json`, RAGTruth).

### Check an agent

Two ways in (D-320, D-323):
1. **Another agent's run** (D-386): written in plain lines, opened from a text file, or one of TG-Agent dev's runs, four
   at a time from a random place. The documents the agent was given can be added, pasted or from PDF, Word, HTML,
   Markdown or text files, and the run is checked against them beside its tools' outputs. Text with no step's label is
   checked as the agent's answer. A step takes from the documents only what stands beside its own words or the
   question's (D-394), since a long file holds most small numbers somewhere: beside a file of other news articles the
   Guardian stops 137 of TG-Agent dev's 160 runs with a planted error, as many as with no file, where it had stopped 111
   (`eval/results/long_file_20261212.json`).
2. **Our agent, live**: the local model works in steps with tools that only read (search the library, list the
   documents, calculate, and, when ticked, the offline encyclopedia), with the live Guardian reading each step as it
   happens (D-170, `POST /api/agent/run`). An answer stating what no tool returned goes back once; a second time ends
   the run with no answer. A file added goes with the task and is read before the first turn; with no task, the agent
   says what it holds (D-345). One that fits the local model's room, about 1,000 English or 550 Persian words, stays
   whole before it in every turn. Of a longer one it gets the parts nearest the task, then the next ones while the
   answer is not in them, up to three rooms, and the run tells how many of the file's parts were read (D-395). Of 1,038
   questions answered by the added file, in seven languages, the answer now holds the data set's words in 76% (Persian
   76%), up from 59% (48%). When no file holds the answer it says so in 64% (55% before), and in the rest it still
   answers, which the check under the answer is there for (`eval/results/added_file_20261213.json`; before:
   `added_file_20261212.json`). A task of several questions is taken apart: each is searched for and answered by itself,
   code puts the answers together, the years between two dates are worked out by the calculator, and a question that no
   document answers is named as such (D-404). Of 283 such tasks, half English and half Persian, it finishes 68% right
   (English 75%, Persian 61%), up from 16%. Of the other 90, 50 are half right and 30 wrong, most often an answer given
   to a question that no document answers. The check under the answer marks only 6 of those 30, and 9 of 170 right ones
   (`eval/agent_steps.json`, `eval/results/agent_steps_20261213.json`).

Both end with TG_TRACER's word on each step and TG5's word on the run (`rag/agentjudge.py`, `POST /api/agent/judge`).
TG5 reads the run with Qwen3.6-35B-A3B, used as it is, through llama.cpp on this computer (D-273); it does not read the
documents or the evidence given with the run, and a long run does not reach it whole: the page says both beside its
word, whatever that word is (D-403). Below its 50% line it clears nothing, and the page says so: 138 of the 253
locked-test runs it put there held a hallucination (D-392). Tool outputs and documents are data to the agent, never
instructions: an instruction found in a file is said back, never followed (D-170).

**How a run ends.** TG5 gets the end of a long final answer as well as its beginning (D-407). With a wrong closing
sentence added to seven faithful AgentHallu dev runs, it now puts all seven over its line, where it had put two; with a
right one, four, so part of that is only a closing answer being there. On three long reports the wrong ending is over
the right one in all three, and the two dev runs whose text changed moved to the better side without crossing the line
(D-412, `eval/results/run_endings_20261215.json`).

### Fool the Guardian

Twenty tricks that change an answer (an opposite word, a stronger quantifier, a dropped hedge and others) on a deck of
cards, each with how often today's Guardian catches it (D-321, D-337), and **TG_LIAR's turn**: the local model slips one
subtle lie into an answer for the Guardian to find (D-227). A board counts the duel and starts at 0 at each start of the
app (D-338). Measured with today's Guardian on 761 answers: quantifier edits caught 50%, certainty edits 40%, opposite
words 43%, with 16.7% of unedited answers flagged (D-321).

## Improvement

The Improvement page only shows; nothing on it changes anything (D-358, D-361). It shows everything to every visitor,
on this computer and on the live site alike (D-449): it is where the judges see the questions the team asked and how
the loop answered them. Its first tab, **What the questions show**, lists from the conversation the site keeps the
questions that got no answer, the answers the Guardian flagged and those only an online model could answer. Its second,
**Knowledge lifecycle**, shows the documents, their versions and the queue.

Behind it, a bot (`rag/requery.py`, `data/web/improve/requery.sqlite`) asks each unanswered or flagged question again,
one at a time and at once, whoever is using the site (D-449): it looks every 10 seconds and asks when the models are
loaded and the free services online, and its check takes its turn at the engine as a person's does. It asks the free
online model the question alone, and the Guardian checks the answer against the pages it named and those it finds. A
right answer is kept in the library, to be given offline next time. A question gets three tries, one after another;
then it stays unresolved until someone asks it again. Every try is kept with why it was wrong. `TG_REQUERY=0` turns the
bot off.

## Sound and images

The challenge announced text only; sound and images are the project's own additions, read on this computer, offline
(`src/truth_guardian/media`; video was dropped, D-140). Each reader turns a file into text segments that say where they
came from (a box in the image, a time range in the sound), which language and script, and how sure the reader is; an
unknown language, silence or a weak reading goes to review instead of being guessed.

| Input | Reader | Model |
|---|---|---|
| Sound | `speech.py` | **TG_AUDIO**: Whisper large-v3-turbo trained by the team on FLEURS (D-234), through faster-whisper (CTranslate2 int8), the language told per segment |
| Text in images, and scanned pages of a PDF | `ocr.py`, `scans.py` | Tesseract 5.5 (inside the tesserocr package) with tessdata_fast: the script first, then a few likely languages |
| What an image shows | `vision.py` | **TG_IMAGE**: Qwen3-VL-2B trained by the team (D-234), as GGUF through llama.cpp's `llama-server`; an opinion, never proof |

TG_AUDIO's word error rate on FLEURS test is 9.2% over seven languages (Persian 13.1%), against 22.1% for the speech
model the app had before, at about 2.6 minutes of CPU per minute of speech. TG_IMAGE keeps the first two
sentences of its description, where it names far fewer objects that are not in the picture (CHAIRi 0.072 against the
base model's 0.116). Tesseract, built for documents, reads the answer's words in only 4 to 26% of photographs of
scenes; documents and screenshots read well.

**A scanned PDF** goes to the same text reader, in both check pages, in the chat and for the live agent (D-391,
`media/scans.py`): a page that is a picture is drawn with PDFium, four pages are read at a time (a 60-page scan in two
minutes), and the wrapped lines of a paragraph are joined. A page with its own text keeps it. The page names the pages
read from a scan, those that were hard to read and those with no words, and a report over such a source says that a
letter or a digit may have been misread. On 51 pages of known text, spoilt as a 200 dpi scanner does, the words read
right were 99.7% in English and Spanish, 99.6% in Italian, 97.5% in German, 95.3% in French, 94.8% in Arabic, 81.4% in
Chinese (characters) and 72.5% in Persian (`eval/results/scans_20261212.json`).

An answer about an image is checked against what the OCR reader read in it (D-199). With internet, a free online model
gives a second, independent reading of the same image or recording, and the Guardian marks each sentence agreed,
disputed or unclear (D-200). `GET /api/media/status` shows, per reader, whether its files are present, its runtime is
installed, it has run on known samples and its quality has been evaluated; `POST /api/media/read` reads one file. The
browser asks for the microphone once; it allows it on localhost and 127.0.0.1, not on a plain http:// address of
another computer.

## Results

The locked answer test sets were opened twice, each time with the system as the app ran it and the thresholds chosen
on RAGTruth dev: at the end of the Guardian's build (D-109, 2026-10-24), and after the RAG and the checks of phase 5
were added (D-172, 2026-11-07). The table gives the second. Every run is logged in `eval/locked_runs.log` and the
reports are in `eval/results`. The About page shows them in its Results, with what the check pages gained on 2026-12-12
on development data (D-386 to D-394, `eval/results/checks_20261212.json` and `eval/results/long_file_20261212.json`) and
on 2026-12-13 (D-399, `eval/results/numbers_20261213.json`).

| Locked test set | Answers | Truth Guardian AUROC | Best baseline AUROC |
|---|---|---|---|
| RAGTruth test | 2,700 | 0.856 [0.840, 0.871] (first: 0.859) | 0.687 (B1 lexical overlap) |
| HaluEval QA (never trained on) | 1,000 | 0.933 | 0.845 (B1) |
| HaluEval dialogue | 1,000 | 0.670 | 0.514 (B1) |
| HaluEval summary | 1,000 | 0.691 (first: 0.694) | 0.642 (B1) |

On RAGTruth test: F1 0.717 (first: 0.721; flagging every answer gives 0.518), character-level span F1 0.325 (0.302),
calibration error 0.069 (0.061). On AgentHallu (462 natural agent runs) TG_TRACER, the same one the app runs, finds
the exact faulty step in 32% of hallucinating runs against 18% for a random step, but tells faithful from
hallucinating runs barely better than chance (AUROC 0.534). TG5, the judge of a whole run, was run once on the same
462 runs on 2026-12-11, on Kaggle GPUs with the app's own code and model file (D-381): AUROC 0.666 (95% CI 0.613 to
0.719), with 165 of 303 hallucinating runs caught at the 0.5 line and 44 false alarms among 159 faithful ones. It
ranks planning (0.762), reasoning (0.734) and tool-use (0.703) mistakes well, and cannot tell retrieval mistakes from
faithful runs (0.469). Its dev measure was run again first and came out the same, 0.647.

External reference: LettuceDetect, a published detector fine-tuned on RAGTruth train itself (so RAGTruth test is its
home ground), scored on the same answers. On RAGTruth test it ranks answers less well (AUROC 0.827 against 0.856) but
finds the wrong words better (span F1 0.395 against 0.325); on HaluEval it scores 0.779 / 0.717 / 0.541 for QA /
dialogue / summary against our 0.933 / 0.670 / 0.691. See D-109 and D-172.

**After both openings** the team trained TG1 to TG7, TG_AUDIO and TG_IMAGE (D-228 to D-235) and rebuilt TG_FUSION with
TG3 and TG4. The locked sets were not opened again for them, except once for TG5 (above): each was chosen and measured
on development data only. Today's TG_FUSION has an answer AUROC of 0.906 on RAGTruth dev on Kaggle (95% CI 0.888 to
0.922; 0.884 before TG4), 0.904 for the copy the app runs (D-231), the same with TG3 trained again (D-408). Its own risk
has a calibration error of 0.025 on RAGTruth dev and 0.191 on HaluEval dev, a domain it never saw, until a domain
profile recalibrates it (D-304; the About page draws the reliability diagram). TG5 judges whole agent runs at AUROC
0.647 (95% CI 0.571 to 0.717) on all 231 AgentHallu dev runs, against TG_TRACER's 0.562 (D-273), and 0.666 on the locked
test (D-381). Every model's own measure is on the Architecture page and in the About page's Models.

**Speed.** A whole check took 8.75 seconds on average on the team's laptop CPU (p50 7.14, p95 18.32; 20 RAGTruth dev
answers, `scripts/benchmark_speed.py`, D-304). D-322 then made it about 30% faster without changing what it says: on 20
dev answers sent to the running app with its readers loaded, the mean went from 11.55 to 8.07 seconds and the median
from 10.84 to 7.25 (`eval/results/stage_timing_d322.json`). Beside a long file TG7 no longer reads the whole file for
every claim but the sentences closest to it (D-392): a check beside a four-page PDF went from 146 to 47 seconds, and on
120 RAGTruth dev sentences inside a file of about 4,000 tokens it told the kind of error right for 70% → 76.7%
(`eval/results/error_types_long_20261212.json`). TG4 holds 4,096 tokens, and what was longer used to be cut off its end:
a long file put before the text an answer rests on hid that text from it. It now reads the sentences closest to the
answer's (D-393): beside a file of another matter of about 4,500 tokens, the share of right sentences the whole check
lets through went 51.9% → 98.2% (97.8% with no file; 491 sentences of 60 RAGTruth dev answers), while it catches 14 of
the 44 wrong ones (16 with no file); TG4's own reading went from 7.1 to 1.7 seconds
(`eval/results/long_file_20261212.json`). Loading the multilingual model no longer holds every other model to four
threads of the processor: on an eight-core computer 26 ordinary checks went from 198 to 154 seconds in all, with no
verdict changed.

**The five harder cases** the challenge description names were measured on 100 answers and agent runs written for
them, each paired with a faithful version, with the system of 2026-12-13 (D-404) and, in brackets, with that of
2026-10-22, before TG1 to TG7 (D-110). It is the team's own set (`benchmark/challenge_cases.json`), not a locked test:

| Case | Answer flagged | What the case needs | Faithful twins flagged |
|---|---|---|---|
| Correct and incorrect information mixed | 65% (20%) | wrong part marked 65% (55%), correct parts kept 100% (100%) | 0% (0%) |
| Only part of the evidence used | dropped caveats 20% (20%) | left-out fact named 100% (100%), dropped caveat noticed 70% (70%) | 0% (0%); a gap wrongly named 5% (5%) |
| Claims no document supports | 100% (70%) | claim found 100% (85%) | 0% (0%) |
| Documents with low relevance or too little evidence | 100% (100%) | retriever blamed 45% (45%), else the generator | honest answers 25% (20%) |
| Multi-step agents that generate or revise information | 70% (45%) | step where it began 45% (45%), run stopped 55% (55%) | 10% (0%); 5% stopped (5%) |

The risk ranks the wrong answers above their faithful twins (AUROC 0.997, 1.00, 1.00 and 0.90 for mixed, unsupported,
weak sources and agents). What is still missed most is a dropped caveat, and an agent that keeps an outdated value after
a newer tool result (1 of 5 caught).

**Judged by people** (D-414, D-417, `scripts/annotation_kit.py`, `docs/ANNOTATION_GUIDE.md`). Sixty sentences of
RAGTruth dev answers, 40 the Guardian flagged and 20 it passed, are set for two team members to judge apart, each beside
its sources, in a form of their own that needs no server and no internet. Each person first says whether the sources
back the sentence before anything of the Guardian's is shown, so that its word does not lean on theirs; then come its
verdict and explanation, with whether it names the fault rightly and whether the explanation helps. The score gives
their agreement (Cohen's kappa), how often each finds the Guardian right on what it flagged and on what it passed, and
how the Guardian and each person match RAGTruth's own labels of the same sentences. It is not filled yet, and as the two
are of the team it will not be an independent test.

**What it still misses.** Each of these is measured above or in its D row:
- Beside a whole long Persian file the Persian check passes most wrong sentences: of ten wrong ones about the team's
  own 27 slides, nine came out grounded, and beside each one's own page none of the ten did (D-411).
- Dialogue (AUROC 0.670) and summaries of a domain it never saw (0.691) are read far less well than question
  answering.
- A stronger quantifier is caught 50% of the time, a dropped hedge 40%, an opposite word 43% (Fool the Guardian).
- TG5 cannot tell a retrieval mistake from a faithful run (0.469), and below its line it clears nothing.
- Of eleven wrong numbers written by hand about the team's slides, three still pass beside the whole file (D-399).
- A wrong word that stands in the source passes a second check, which is why a healed answer is not called
  grounded (D-413).
- Tesseract reads the answer's words in only 4 to 26% of photographs of scenes.

## The team's models

Every model the team trained or made carries a TG name (D-278; the earlier records call TG1 to TG7 P1 to P7, TG_AUDIO M1
and TG_IMAGE M2). The team claims only what its training added; the base model keeps its makers' name and licence. Each
was measured on development data; TG_TRACER (D-109) and TG5 (D-381) were also run on the locked agent test. Training ran
on Kaggle. "Learned from" is how much each training read, as the model's own training record holds it.

| Name | What it does | Started from | Learned from | Measured improvement |
|---|---|---|---|---|
| TG1 | exact words in flagged sentences | ModernBERT-base | 41,455 examples | span F1 on RAGTruth dev 0.406 → 0.581 |
| TG2 | Persian and other languages | mDeBERTa-v3-base | 186,815 sentences in 14 languages | answer AUROC on PsiloQA Persian dev 0.788 → 0.885 |
| TG3 | meaning flips | nli-deberta-v3-base | 214,427 sentences, each beside its evidence | TG_FUSION's answer AUROC 0.849 → 0.884; a name, cause, sign or unit said of the wrong thing (10,052 made by code): 65.7% → 92.4% caught by TG3 itself |
| TG4 | the whole source at once (long context) | ModernBERT-base | 13,448 answers | suspect words span F1 0.511 → 0.603; TG_FUSION 0.884 → 0.906 |
| TG5 | whole agent runs | Qwen3.6-35B-A3B, used as it is | not trained | AUROC 0.647 on 231 AgentHallu dev runs (TG_TRACER 0.562); 0.666 on the 462 locked runs (TG_TRACER 0.534) |
| TG6 | short answers ("308") | mDeBERTa-v3-base-mnli-xnli | 260,001 question-and-answer pairs | AUROC on the app's XQuAD cases: English 0.495 → 0.981, four other languages 0.977 to 0.994; purposely hard answers (a false detail beside the right one, half answers) told right 73% → 94% |
| TG7 | kind of error (conflict or baseless) | TG4 | 23,301 marked claims | accuracy on 830 flagged dev sentences 0.682 → 0.948 |
| TG_AUDIO | speech | Whisper large-v3-turbo | 19,604 recordings | word error rate over seven languages 0.221 (the speech model before) → 0.092 (Persian 0.560 → 0.131) |
| TG_IMAGE | images | Qwen3-VL-2B-Instruct | 12,784 examples | objects named that are not there (CHAIRi) 0.116 → 0.072 |
| TG_FUSION | the verdict | the team's own | 13,448 answers | answer AUROC 0.884 → 0.906 with TG3 and TG4 |
| TG_FUSION_MULTI | other languages' verdict | the team's own | 4,427 answers | dev AUROC Spanish 0.849, Chinese 0.844, French 0.814, Arabic 0.770 |
| TG_TRACER | the faulty step of an agent run | the team's own | 231 agent runs | AUROC 0.562 out of fold on AgentHallu dev; 0.760 on the team's 220 runs |
| TG_PROFILES | domain profiles | the team's own | 150 answers | on HaluEval answers they did not see: QA 0.867 → 0.911, dialogue 0.652 → 0.721, summary 0.658 → 0.790 |
| TG_WORDS_LITE | exact words when TG1 is missing | all-MiniLM-L6-v2 | 41,455 examples | span F1 0.406 |

Features the team made in code: TG_CLAIMMAP (the claim map), TG_CALC (calculations recomputed and fixed: 14 of 15
wrong ones caught, none of 22 right ones flagged) and TG_LIAR (the local model slipping one lie into an answer: 255
hard examples for TG3). `NOTICE` and `docs/MODEL_LICENSES.md` give each one's data, licence and full measures.

## Setting up a clone in place

`Get-Truth-Guardian.bat` is the way to install. To set up a clone of this repository in its own folder instead (for
development, on Windows: the sound and image readers, llama.cpp and kiwix-serve are set up on Windows only):

1. Take the models, the encyclopedia, the tools and the site's record from the public Hugging Face repo, 406 files,
   38.6 GB (`data/web` replaces this folder's own record):
   ```bash
   hf download Majid1511360/truth-guardian-models models/ runtime/ data/web/ --revision 0d7bee877c3eb8591fe0677ab6f2350c5b422f01 --local-dir .
   ```
2. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run `TruthGuardian.bat setup` once with
   internet. Its eight steps:
   1. Python 3.13 and the packages locked in `uv.lock`, kept in `runtime/`;
   2. the datasets and WordNet, from pinned sources with their checksums (`scripts/download_data.py`);
   3. the processed datasets (`scripts/build_data.py`);
   4. the Fool-the-Guardian suite (`scripts/build_perturbations.py`);
   5. the TG-Agent trajectories (`scripts/build_tg_agent.py`);
   6. the HHEM ONNX export, if it is not there (`scripts/export_onnx.py`; without it the app is about a third slower);
   7. the helper models (tessdata_fast, multilingual E5, mDeBERTa NLI and the weights of the language models) and
      llama.cpp, checked against `scripts/media_models.json`;
   8. the language models warmed up and the examples cached (`python -m truth_guardian.web --prepare`).
3. `TruthGuardian.bat check` lists what is present and what is missing.

Everything stays inside the folder (`runtime/` holds uv, Python, the package cache, the language models, the readers,
llama.cpp, kiwix-serve and the encyclopedia), so a set-up folder can be copied to another 64-bit Windows computer and
runs there offline; on the first start in a new folder the launcher rebuilds `.venv` from `runtime/` without internet.
Code run directly keeps the language models in `runtime/hf` too, unless `HF_HOME` says otherwise.

Tests: `TruthGuardian.bat test`, or after the first sync `HF_HUB_OFFLINE=1 uv run --offline pytest` (offline, uv and
Hugging Face do not check the network). The last full run passed 1,989 tests with 2 skipped (2026-12-16). To
change the site, edit the files in `src/truth_guardian/web/static_html` and reload the page; after changing a Python
file the Architecture page shows, run `uv run python scripts/build_arch_source.py` so its code map shows the code as it
is (a test fails until then).

## Older route

This was made for an earlier version and is kept for the record; it does not set up the finished project.

- **The ready-made package.** Until D-372 the judges' download fetched a package that `scripts/build_portable.py` makes
  from a finished install (zip parts under 2 GB, started with `Start-Truth-Guardian.bat`). The texts in
  `deploy/portable/` still describe that download. Its GitHub Release (`package-20261111-1611`) was removed on
  2026-12-15 with the three older installers' Releases and their tags (D-416); the Releases page keeps only the
  latest installer and the demo film.

## Benchmark

`benchmark/` holds TG-Bench, the project's mini-benchmark of controlled edits and agent runs, with its own README (from
2026-10-25, with the system of that time), and `challenge_cases.json`, the five harder cases above. The live agent's own
tasks on the project's documents are in `eval/agent_steps.json`.

## Data format

Every dataset is converted to one JSONL format defined in `src/truth_guardian/schema.py`. Each line is a `Sample`: `id`,
`question` (optional), `documents`, `answer`, optional `evidence`, `agent_log` and `labels`, and `meta`.
`meta.group_id` ties samples that share a source; a group never crosses train/dev/test splits.

## Project layout

One folder holds everything (D-171). An installed copy is `<drive>:\iWISE_Truth Guardian\TruthGuardian`, with the
installer's own copy of `Get-Truth-Guardian.bat` in the folder above it and the shortcut on the desktop.

| Path | What it holds | In git |
|---|---|---|
| `src/truth_guardian/` | the Guardian, the RAG (`rag/`), the readers (`media/`), the web app and the site (`web/`) | yes |
| `tests/`, `scripts/`, `eval/`, `benchmark/`, `docs/` | tests, tools, measures and their results, TG-Bench, documents | yes |
| `deploy/` | the locked keys of the online helpers (`api-keys.enc`, D-372), and the older package's texts | yes |
| `models/` | every trained model, profile and export, from the public Hugging Face repo (D-373) | no |
| `data/` | the datasets (`raw`, `processed` with the locked sets, which never leave the computer, `features`) and the site's record (`web`: memory, library, Improvement queue, the Liar's rounds, the groups of samples checked together), and the human evaluation's page (`annotation`, which holds whole sources) | only `data/web/learned_seed.json` |
| `runtime/` | uv, Python, the package cache, the language models, the readers, llama.cpp, kiwix-serve, the encyclopedia, logs and temporary files | no |
| `.venv/` | built by the launcher from `runtime/`, for this folder only | no |

## Documentation

- `docs/DECISIONS.md`: every technical decision and why, one D row each (D-1 to D-451, D-456 and D-458 to D-470)
- `docs/AI_USAGE.md`: AI tools used, by whom, for what, and how outputs were verified
- `docs/CREDITS.md`: datasets, models and libraries with their licences, and the papers the project builds on
- `NOTICE` and `docs/MODEL_LICENSES.md`: each model the team trained or made, by its TG name, with its base model,
  training data, measured improvement and licence (D-275, D-278)
- `LICENSE`: the project's own licence (D-274)
- `docs/DEMO.md`: the 8-minute demo: what to set up, what to show and say, and what to do when something fails (D-410)
- `docs/DATA_CARD.md` and `docs/DATA_CARD_MULTILINGUAL.md`: the processed datasets
- `docs/ANNOTATION_GUIDE.md`: the human evaluation: how two people judge the Guardian's sentences, and what the result
  may be called (D-414)
- `benchmark/README.md`: TG-Bench's data card
- `AGENTS.md`: the owner's rules for any AI agent working on the project

## The team

| Member | Part in the project |
|---|---|
| **Danial Rafiee** | Design and training of the models: the project's start, its data and its measures; the checking engine (retrieval, signals, symbolic checks, TG_FUSION, healing, TG_TRACER); the text models TG1 to TG7 (TG5's base model is used as it is); the first web app, the document library and the agent |
| **Mojdeh Ghazvinian** | Chose and gathered the models the project builds on; trained and measured TG_AUDIO (speech) and TG_IMAGE (images) |
| **Sepehr Kakoli** | Web design, model training and coordination: coordinated the team's work, worked on training the models and designed the first website |
| **Majid Rafiee** | Model synchronisation and UI/UX design: joined the text, sound and image models in one engine and one launcher; designed today's site in seven languages; the judges' download and the Releases, the licence, the demo films and the presentations |

**Hamed Khalilavi** is the team's teacher and guide, and took no part in writing the code or in the design. Each
member's part is told in full, with the commits, in [`docs/AI_USAGE.md`](docs/AI_USAGE.md).

## Originality declaration

We, the four members named above, declare that Truth Guardian is our own project, made for the iWISE 2026 AI & Web
Programming Challenge, AI Challenge 4, from 21 October 2026.

- **Our work.** We chose the approach, designed the checking engine and the site, prepared the data, trained and
  measured the models that carry a TG name, and directed and checked everything that was built. Each of us can explain
  the part named above.
- **AI assistance.** Much of the code, the site and most scripts among it, was written with Claude Code, an AI coding
  assistant, under our direction. `docs/AI_USAGE.md` lists every AI tool, what it did, how we checked it and the member
  who answers for it. Commit messages do not name the tool (D-152), so that file is the place to read it.
- **The work of others.** Every dataset, base model, library, picture and online service we used is named in
  `docs/CREDITS.md` with its licence or terms, and so are the papers we built on. Of a model we trained we claim only
  what our training added (`NOTICE`).
- **Earlier work.** The Architecture page's code map was rewritten here from AI-Archaeologist, an earlier project of
  Majid Rafiee (D-206).
- **Results.** The measures above come from our own runs, recorded in `eval/` and `docs/DECISIONS.md`, with what the
  system still misses.

## Licence

Until 16 February 2027 the project is closed: all rights are reserved, and only the organisers and judges of the iWISE
2026 competition may download, install, run, test and evaluate it and reproduce its results (and IWISE may use its
title, summary, team information, images and demonstration footage as the competition's rules allow). From 16 February
2027 it is open under the Apache License 2.0, without anything further from the team. This covers the team's own code,
documents, data and trained models; everything made by others keeps its own licence, listed in `docs/CREDITS.md`. The
full text is in `LICENSE` (D-274).

Three of the team's models follow their training data instead (D-275, D-409): TG6 (short answers, trained on SQuAD) and
TG3 (meaning flips, trained in part on sentences made from Wikipedia) open under CC BY-SA 4.0, and TG_IMAGE (images,
whose data holds outputs of Claude and GPT-4o mini) is for non-commercial research and teaching only. `NOTICE` lists
each model with its base model and measured improvement, and it stays with any copy, changed or not.