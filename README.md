# Truth Guardian

Hallucination detection and reliability assessment for RAG and agentic AI answers.
Entry for iWISE 2026 AI & Web Programming Challenge, AI Challenge 4.

<!-- D-223: the judges' one file, downloaded straight from the latest Release with one click. -->
<p align="center">
  <a href="https://github.com/danialrafiee-2007/iWISE-project/releases/latest/download/Get-Truth-Guardian.bat">
    <img alt="Download Get-Truth-Guardian.bat" src="https://img.shields.io/badge/Download-Get--Truth--Guardian.bat-2f9a64?style=for-the-badge&logo=windows&logoColor=white">
  </a>
</p>

<p align="center">
  <b>Judges: this one file is all you need.</b><br>
  1. Click the button above: <code>Get-Truth-Guardian.bat</code> downloads (23 KB).<br>
  2. Double-click it. If Windows says it protected your PC, choose <b>More info</b>, then <b>Run anyway</b>.<br>
  3. Press <b>Enter</b> once for the drive it offers (it lists every drive's free space; about 48 GB is needed) and wait:<br>
  it downloads the code and the models, checks every file, sets everything up and opens Truth Guardian in your browser,
  offline from then on.<br>
  Next time: the <b>Truth Guardian</b> shortcut on the desktop.
</p>

<p align="center">
  <b>Dear judges: download only this one file with the button above and double-click it; everything else is automatic.</b>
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

## For judges: one download

**One file does everything:** download `Get-Truth-Guardian.bat` ([direct link](https://github.com/danialrafiee-2007/iWISE-project/releases/latest/download/Get-Truth-Guardian.bat)) from the latest
[Release](https://github.com/danialrafiee-2007/iWISE-project/releases/latest) and double-click it. Its one question
comes first: which drive to use (it lists every drive with its free space and makes the folder `iWISE_Truth Guardian`
there; a new install needs about 48 GB). Then it runs on its own (D-372):
- It downloads the source code from this repository.
- It downloads everything else from the public Hugging Face repo
  [`Majid1511360/truth-guardian-models`](https://huggingface.co/Majid1511360/truth-guardian-models), at one fixed
  revision: the models, the offline encyclopedia (Wikipedia through Kiwix), llama.cpp's server, the helper models, and
  the site's own record (its memory, library, Improvement queue and the Liar's rounds).
- It checks every file against that repo's `manifest.json` by its SHA-256.
- It installs Python and the packages into the folder with `TruthGuardian.bat setup`, which also builds the datasets
  from their official sources.
- It opens the online helpers' keys, which come locked with the code in `deploy/api-keys.enc`.
- It chooses a free port, puts a **Truth Guardian** shortcut on the desktop and opens the app in the browser, offline
  from then on.

A broken download resumes where it stopped. Run again, it fetches only what is new or missing and never replaces the
record already on the computer. Without internet, it starts the copy already there. It installs nothing in Windows and
needs no administrator (D-213, D-217, D-372). Windows may warn about a file from the internet: choose **More info**,
then **Run anyway**. The release page gives the file's SHA-256, to check it first.

Until D-372 the download fetched a ready-made package. `scripts/build_portable.py` still makes one: it turns a finished
install into one folder with everything the setup steps produce, so whoever receives it has nothing to download or wait
for beyond the first unpacking: they copy the folder, double-click
`Start-Truth-Guardian.bat`, and the app opens in the browser, offline. `README-FIRST.txt` in the folder says this in
English and Persian. To make it, after `TruthGuardian.bat setup`:

```bash
.venv/Scripts/python.exe scripts/build_portable.py --out D:/dist/TruthGuardian-Portable
```

The app is split into zip parts under 2 GB, for GitHub Releases and FAT32 drives. It carries the Visual C++ runtime beside
Python for a clean Windows, and the same data as the Docker image: no raw datasets, training data or locked test sets, so
`scripts/build_data.py` and the evaluation scripts need `TruthGuardian.bat setup` first. No key file or log goes in, and
nothing bought from elsewhere (the first site and its purchased layers left the project in D-214), so the package can be
published in a public Release.

## Quick start (Windows)

Double-click `TruthGuardian.bat`. It checks that everything is in place, starts the web app offline and opens it in
the browser. In a folder with the source code alone (GitHub's Download ZIP, or a clone never set up: nothing installed
and no models), it starts the copy that `Get-Truth-Guardian.bat` installed in `<drive>:\iWISE_Truth Guardian`, as the
desktop shortcut does; with none installed yet, it hands over to `Get-Truth-Guardian.bat` beside it, which sets up the
whole project there, as the judges' download does (D-375). To set up this folder itself, take the
trained models from the public Hugging Face repo first (the `hf download` command under Docker below; they are not in
this repository, D-373), install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run
`TruthGuardian.bat setup` once with internet: it installs Python and the packages, downloads the datasets (checksums
verified) and the language models, builds the processed data and the fast HHEM export, warms up and caches the
examples, and skips whatever is already there.

Setup keeps everything the app needs inside the project folder, in `runtime/`: uv, Python 3.13, the package cache and
the language models (about 2 GB, not committed). After it, **the whole folder can be copied to another 64-bit Windows
computer and runs there offline, with nothing to install**. On the first start in a new folder the launcher rebuilds
`.venv` from `runtime/` without internet (about 20 seconds), so `.venv` itself need not be copied. Other systems use
the Docker image below. Code run directly (tests, scripts, `uv run`) keeps the language models in `runtime/hf` too
unless `HF_HOME` says otherwise, so nothing is downloaded into the user profile.

Setup also fetches the models for sound, images and other languages, and the large weights of the language models, from
their official sources, checking each against `scripts/media_models.json`; a download that breaks resumes where it
stopped. If some could not be fetched, setup says so instead of reporting success, `TruthGuardian.bat check` lists them,
and running setup again fetches only what is missing. Two models do not come from setup: the exact-word detector
(`models/detector/full`, and the ModernBERT detector behind the suspect words, `models/detector/modernbert`; training
the first takes about 7 hours with `scripts/train_detector.py --full`, the second was trained on a Kaggle GPU; without
ModernBERT the first marks words in flagged claims only, and without either flagged claims mark the whole sentence) and the fast HHEM export behind the published numbers (`models/onnx`; without it setup
downloads HHEM's models and rebuilds it). Both are in the public Hugging Face repo with every other model (D-373):
`Get-Truth-Guardian.bat` downloads them, or copy them from there into this folder, keeping their paths, before setup.

| Command | What it does |
|---|---|
| `TruthGuardian.bat` | start the web app (port 8765) and open the browser; if it is already running, just open it |
| `TruthGuardian.bat setup` | once, with internet: install and download everything into this folder |
| `TruthGuardian.bat check` | list what is present and what is missing |
| `TruthGuardian.bat test` | run the test suite |
| `TruthGuardian.bat smoke` | end-to-end check of the web app against the real models |

Options: `--port N`, `--no-browser`. On other systems the same steps are `uv sync` and
`uv run python -m truth_guardian.web --prepare` once, then `uv run --offline python -m truth_guardian.web`
(`--check` prints the checklist).

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
uv run pytest
```

After the first `uv sync` and the first model downloads, run everything offline so no command depends on the network
(uv otherwise re-checks the spaCy model URL, and Hugging Face re-checks model files):

```bash
HF_HUB_OFFLINE=1 uv run --offline pytest
```

Optional, once: export HHEM to ONNX for a faster live pipeline (same scores, about 34% faster per answer):

```bash
HF_HUB_OFFLINE=1 uv run --offline python scripts/export_onnx.py
```

## Web app

`TruthGuardian.bat` starts it on http://127.0.0.1:8765 and opens the page full screen, in English (D-238; F11 leaves
full screen). Its window first lists every model the
app runs (`TruthGuardian.bat check` prints the same list), then loads each one with its version and the seconds it took
(D-236): the Guardian's models, the English, Persian and other-language checks, in about 40 seconds on the project's
CPU, then the readers of sound and images. Together they reserve about 16 GB of memory (13.6 GB the app, 2.2 GB the
image model's server), part of it in Windows' page file:

```bash
uv run --offline python -m truth_guardian.web
```

The site is plain HTML5, CSS3 and JavaScript in `src/truth_guardian/web/static_html`: no framework, no build step, no
CDN or online font, nothing that needs Node. It opens on a board coming to life (D-239): circuit traces in the logo's
green grow from all four edges toward the middle with a spark of lightning, green or red, at each head and sink into
a dark hole there; then lightning weaves a round metal guard as a basket is woven, two strands crossing on every
outline of its ring, its eight lit tabs, its shield plate and the logo until each closes, the name rises beneath, and
current keeps crawling along the traces; a click sends the logo to the top of the page and the site opens there. It is one page whose parts change softly, with a rail on the left: **Home**
(a chat that answers from the person's files and the project's documents and checks every answer before it is shown,
with three lamps for the local models, the free online models and the Guardian), **Model performance** (check an
answer, reliability with the calibration diagram, check an agent, fool the Guardian), **Architecture** (the engine's
real code as a live map, every node opening its code), **Team**, **About**, **Contact** and **Improvement** (D-358,
D-361: the questions kept on this computer that got no answer or whose answer the Guardian flagged, which a bot asks
the free online models again while the site is idle, keeping the answers the Guardian finds grounded; the page only
shows). A 35-step tour, in the owner's recorded voice (D-365), walks the
judges through the site and its brain, and the activity log (bottom corner) shows what the page and the engine do,
live, with the project's history, downloadable as CSV or JSON. The first site, in React with bought visual layers, was
removed for the final project (D-214); its strings live on in `src/truth_guardian/web/i18n`.

The interface speaks English, Arabic, Chinese, French, Russian, Spanish and Persian (the globe in the rail; every start
opens in English, D-238); Persian and
Arabic pages read right to left. English answers over English sources go to the English engine; Arabic, Chinese, French,
Russian and Spanish (also across languages) go to a separate, experimental multilingual check (multilingual E5 and
mDeBERTa NLI, D-137, D-138), which on its dev set ranks answers at 0.77 to 0.85 AUROC by language but sees fewer kinds of
error than the English engine. Persian answers over Persian sources go to the Persian check (D-230): an exact-word
detector trained on a Kaggle GPU for Persian (TG1's multilingual mDeBERTa, then PsiloQA in 14 languages), which on
PsiloQA's Persian dev ranks answers at 0.885 AUROC (0.788 before that training) and finds the wrong words at span F1 0.668,
against labels GPT-4o wrote; any other mix with Persian gets a lighter check of numbers, dates and names, and the page says so.
The language comes from the texts, never from the interface.
On real media, with the first readers (D-139, `scripts/evaluate_media.py`; Whisper Small and the base Qwen3-VL-2B, since
replaced by the team's TG_AUDIO and TG_IMAGE, D-234, whose own measures are in the list below): Whisper hears read
speech with 5.5 to 13% word errors in Spanish,
English, Russian and French (33% Arabic, 22% of Chinese characters) and names the language every time, and the chain
then tells a transcript from one with a changed fact at 0.74 to 0.78 AUROC (0.65 Chinese). Photos of scenes are another
matter: Tesseract, built for documents, reads the answer's words in only 4 to 26% of them, so the check finds little
evidence there and calls most answers unsupported; documents and screenshots read well.

The Contact page is the other part that uses the internet: its server sends each message by SMTP to the team's mailbox
(majidrafiee1404@gmail.com, fixed in `contact.py`). Copy `smtp.example.env` to `smtp.local.env` (ignored by git and
Docker) and fill in the sending account, for Gmail an app password; or set `TG_SMTP_USER` and `TG_SMTP_PASSWORD` in the
environment. Without them the page says that sending is not set up, and everything else stays offline.

### Document library (the RAG's first part, D-163)

Files the person adds and the project's own documents are cut into passages of about 120 words that keep their page,
embedded once with multilingual E5 and kept in `data/web/library/library.sqlite`, offline. Search fuses meaning with word
search, in any checked language and across them. `GET /api/library` lists, `POST /api/library/documents` adds a file with its
progress streamed, `DELETE /api/library/documents/{id}` removes one of the person's own, and `POST /api/library/search`
returns the closest passages and `enough`, whether they are close enough to hold an answer. On XQuAD
(`scripts/evaluate_retrieval.py`, half its articles held out) the right paragraph is in the top five 98.8 to 100% of the time in
the same language and 89.2 to 99.0% over English; encyclopaedia paragraphs are an easy case, so real documents will do
less well. `enough` is weaker: it refuses 57 to 90% of questions the library cannot answer in the same language, and across
languages only the clearly unrelated.

A recording or an image goes in as text (D-165): what was said with its time, the words read in the image, and the image
model's description, marked as its opinion. `POST /api/library/read` shows what was extracted without adding it, and
`POST /api/library/reviewed` adds it as a person corrected it, marked as reviewed (D-167).
Readers make mistakes: speech has 5.5 to 32.7% word errors and text in photographs reads poorly, and Persian is unmeasured.

### Asking the documents (the RAG, D-164, D-168, D-169)

The page `/ask` is where text, sound and images meet. A document, a recording or an image is added from the conversation or the
library's tab; what was read in a recording or an image is shown for review first, beside the file. A question then searches all
of it, the model writes from the closest passages and looks at their images, and every answer carries how it was checked and its
sources. Its other tabs check an answer about a recording or an image (D-135). This is one system of several models, not one
model: the readers turn files into text, which is what the Guardian can check. On made-up files, answers needing two or three
files of different kinds had every part right in 8 of 8 questions (`scripts/evaluate_mixed.py`); real photographs and noisy
recordings are untested.

`POST /api/ask` answers a question from the library and streams its stages, its text and the result. The closest passages go
to the local model (Qwen3-VL-2B), which cites them as [n]. When nothing
is close enough, the answer says the documents do not say, without calling a model. The Guardian checks every answer against
the passages it was given and its verdict is shown beside it; a Persian answer gets the Persian check over Persian passages
and a lighter check, labelled as such, over others, and an answer
resting on the image model's description is marked as an opinion and not checked.

Measured on the local model (`scripts/evaluate_answers.py`, final run of D-172). On held-out XQuAD articles, 90 of 100
questions whose article is left out say the documents do not say and none ends as a grounded answer, and the right article is
shown 95 to 100% of the time. On 28 real documents in seven languages (`eval/rag_documents`, questions written by us), no
answerable question of 56 was stopped, the expected words are in 51, and 19 of 21 without an answer say so. What it does not do:
a verdict says an answer rests on its sources, not that it answers the question; outside English the check calls many right
answers uncertain (of 44 right answers in six languages, 22 were grounded), and neither check can judge a bare short answer
such as "308", so the model is asked for whole sentences (D-172).

When the documents hold no answer, `POST /api/ask/free` (D-191, `rag/free.py`) asks online instead, with no Claude and
nothing paid: a free model answers (Groq or OpenRouter when their keys are in `free.local.env`, see `free.example.env`;
otherwise Pollinations, which needs no key and gives one answer every 45 seconds) and names the pages it relied on. The
Guardian then reads those pages (Wikipedia's API for Wikipedia articles, Jina Reader for the rest, cleaned of markup) and
finds its own sources on Wikipedia in the question's language and in English, never from the model's choice. The local
engine checks every claim against all of them, and each source is labelled: supports, contradicts, unrelated, could not
be opened (a page the model named that does not open may not exist), or read but not judged (the light check of a
language no full check reads, such as Persian over sources in another language). The verdict is the local engine's, not another model's opinion; a
grounded verdict means the answer agrees with what was found, and Wikipedia does not hold everything. The HTML chat calls
it by itself, and its "Truth Guardian check" button shows the last answer's full report under the chat.
`scripts/free_trial.py` runs ten mixed questions through it and keeps every answer with its sources and labels.

**What it learned online (D-222, `rag/learned.py`).** An online answer the Guardian finds grounded, with a source that
supports it and none that contradicts it, is kept in the library's own collection, `learned`: the question, the answer
and the supporting sources' own words. The next time the question, or one close to it, is asked, the library finds it
there, so the local model answers offline from those words, and the Guardian checks that answer again before it is
shown. Nothing is trained: the models stay as measured on the locked test sets, and only the library grows. The keeping
runs in the background and the page no longer shows it (D-238); the API still lists what is kept, removes any of it and
switches the keeping off (`GET /api/learned`, `POST /api/learned/settings`, `DELETE /api/learned/{id}`). A person's questions stay on their
computer. The judges' download brings the team's own record from the public Hugging Face repo (D-372), and this
repository keeps the project's own examples, `data/web/learned_seed.json`, which
`scripts/build_learned_seed.py` made by asking the running app twelve questions of general knowledge online and writing
the six answers the Guardian kept, unchanged.

### The agent (D-170)

On the same page, "Agent, step by step" lets the model decide in several steps what to search for and work out, with the live
Guardian reading each step as it happens. Its tools only read: searching the library, listing the documents, and arithmetic. An
answer stating what no tool returned goes back once, and a second time ends the run with no answer shown; the finished answer is
then checked with the agent's log. `POST /api/agent/run` streams its steps. On made-up files with the local model
(`scripts/evaluate_agent.py`), 7 of 8 English tasks were right, sums among them, and all 3 without an answer said so, in about 30 s
each. In Persian it is much weaker: 3 of 4 held the right words, one with a wrong weekday, which the light check now marks, and
one with a misspelled name, which it cannot see. A name the task writes in Persian no longer draws the live guardian's objection
when the agent thinks in English: 1 of 4 Persian runs drew one, against 3 before (D-172).

### Sound and images (media readers, D-125)

The challenge announced text only; sound and images are the project's own additions, with local readers in
`src/truth_guardian/media`, offline like the rest. Video was dropped (D-140). Each turns a file
into text segments that say where they came from (a box in the image, a time range in the sound), which language and
script, and how sure the reader is; an unknown or uncertain language, silence or a weak reading goes to review instead
of being guessed.

| Input | Reader | Model (the team's trained ones in `models/m1` and `models/m2`; Tesseract's in `runtime/multimodal`, checked against `MODEL_MANIFEST.json`) |
|---|---|---|
| Sound | `speech.py` | TG_AUDIO: Whisper large-v3-turbo trained by the team on FLEURS (D-234; Whisper Small removed, D-237); through faster-whisper (CTranslate2 int8), language per segment |
| Text in images | `ocr.py` | Tesseract 5.5 (inside the `tesserocr` package) with tessdata_fast: the script first, then a few likely languages |
| What an image shows | `vision.py` | TG_IMAGE: Qwen3-VL-2B trained by the team (D-234; the base model removed, D-237); GGUF through llama.cpp's `llama-server` in `runtime/tools`, an opinion, never proof |
| Other languages' text | `multilingual.py` | multilingual E5 (retrieval) and mDeBERTa NLI, read by the multilingual check (D-138) |

Their Python packages come with the default `media` dependency group (`uv sync`), not with the Docker image; setup
fetches the model files (`scripts/fetch_media_models.py`). `GET /api/media/status`
shows, per reader, whether its files are present, its runtime is installed, it has run on known samples and its quality
has been evaluated, four separate things; `POST /api/media/read` reads one file. `uv run python scripts/media_pilot.py`
draws samples with known content, runs every reader on them with the network cut off and records what it read, its time
and its peak memory in `eval/results/media_pilot.json`. Those samples are synthetic: they show the readers work, not how
well they do on real media, which still needs labelled data.

In the chat a recording or an image is added like a document: what was read in it becomes text the Guardian can
check, and an answer about an image is checked against what the OCR reader read in it (D-199). A free online model gives
a second, independent reading of the same image or recording, and the Guardian marks each sentence agreed, disputed or
unclear (D-200). The browser asks for the microphone once; it allows it on `localhost` and `127.0.0.1`, not on a plain
`http://` address of another computer.

To change the site, edit the files in `src/truth_guardian/web/static_html` and reload the page; after changing a Python
file the Architecture page shows, run `uv run python scripts/build_arch_source.py` so its code map shows the code as it
is (a test fails until then).

## Results

The locked test sets were opened twice, each time with the system as the app runs it and the thresholds chosen on RAGTruth
dev: at the end of the Guardian's build (D-109), and after the RAG and the checks of phase 5 were added (D-172). The table
gives the second; the fusion model is the same, only the rules around it grew. Every run is logged in `eval/locked_runs.log`
and the reports are in `eval/results`. The web app's About page shows them in its Results (Model performance's Reliability
tab, which showed them before, was removed in D-304).

| Locked test set | Answers | Truth Guardian AUROC | Best baseline AUROC |
|---|---|---|---|
| RAGTruth test | 2,700 | 0.856 [0.840, 0.871] (first: 0.859) | 0.687 (B1 lexical overlap) |
| HaluEval QA (never trained on) | 1,000 | 0.933 | 0.845 (B1) |
| HaluEval dialogue | 1,000 | 0.670 | 0.514 (B1) |
| HaluEval summary | 1,000 | 0.691 (first: 0.694) | 0.642 (B1) |

On RAGTruth test: F1 0.717 (first: 0.721; flagging every answer gives 0.518), character-level span F1 0.325 (0.302),
calibration error 0.069 (0.061).
On AgentHallu (462 natural agent runs) the learned tracer, TG_TRACER, the same one the app runs, finds the exact faulty
step in 32% of hallucinating runs against 18% for a random step, but tells faithful from hallucinating runs barely better
than chance (AUROC 0.534; on AgentHallu dev 0.562 out of fold, on the team's own 220 runs 0.760). TG5, the offline judge
of a whole run, reaches 0.647 (95% CI 0.571 to 0.717) on all 231 AgentHallu dev runs and was not run on the locked set.

Today's TG_FUSION, with TG3 and TG4 (D-231), came after both openings and was not measured on the locked sets: on
RAGTruth dev its answer AUROC is 0.884 to 0.906 on Kaggle (95% CI 0.888 to 0.922), 0.904 for the copy the app runs,
rebuilt here with the app's scikit-learn. Every model's own measure is on the Architecture page, under the map.

External reference: LettuceDetect, a published detector fine-tuned on RAGTruth train itself (so RAGTruth test is its
home ground), scored on the same answers. On RAGTruth test it ranks answers less well (AUROC 0.827 against 0.856) but
finds the wrong words better (span F1 0.395 against 0.325); on HaluEval it scores 0.779 / 0.717 / 0.541 for QA /
dialogue / summary against our 0.933 / 0.670 / 0.691. See D-109 and D-172

Calibration: a risk reads as a probability on RAGTruth (calibration error 0.034 on dev, 0.069 on the locked test, with
the system of 2026-11-07). On HaluEval, a domain the model never saw, it is 0.188 until a domain profile recalibrates it
(D-111). Today's TG_FUSION, its own risk before the app's routing and rules, has 0.025 on RAGTruth dev and 0.192 on
HaluEval dev (D-304, `scripts/evaluate_calibration.py --today`, no locked set read); the About page's Results draw its
reliability diagram. A whole check takes 8.75 seconds on average on this project's laptop CPU (p50 7.14, p95 18.32,
35 seconds to start cold; 20 RAGTruth dev answers, `scripts/benchmark_speed.py`, D-304).

The five harder cases the challenge description names were measured on 100 answers and agent runs written for them,
each paired with a faithful version (`benchmark/challenge_cases.json`, run once, D-110):

| Case | Answer flagged | What the case needs | Faithful twins flagged |
|---|---|---|---|
| Correct and incorrect information mixed | 20% | wrong part marked 55%, correct parts kept 100% | 0% |
| Only part of the evidence used | 20% (dropped caveats) | left-out fact named 100%, dropped caveat noticed 70% | 0% (a gap wrongly named 5%) |
| Claims no document supports | 70% | claim found 85% | 0% |
| Documents with low relevance or too little evidence | 100% | retriever blamed 45%, else the generator | honest answers 20% |
| Multi-step agents that generate or revise information | 45% | step where it began 45%, run stopped 55% | 0% (5% stopped) |

The risk still ranks the wrong answers above their faithful twins (AUROC 0.94, 1.00, 1.00 and 0.87 for mixed,
unsupported, weak sources and agents); the misses are answers just under the line, and an agent that keeps an
outdated value after a newer tool result is not caught (0 of 5). See D-110 in `docs/DECISIONS.md` for the full record.

### After the first locked test (measured on development data only)

The locked sets were opened twice: first at the end of the Guardian's build (D-109), then once more after phase 5 (D-172),
as the Results above say. Of the changes below, the domain profiles, the exact words, the overclaims and the agent study
(D-113 to D-116) came between the two openings, and the second opening measured the whole system with them; the models
the team trained on Kaggle (D-228 to D-235, TG1 to TG7, TG_AUDIO and TG_IMAGE) came after both, and the locked sets were
not opened for them. Each was chosen and measured on development and external development data only. A second opening makes
the locked numbers somewhat less clean than a single one would be, which is why the table above shows both runs:

- **Domain profiles** (D-113): from 50 labelled answers of a new domain, a profile re-weights the model's evidence and
  recalibrates its risk. On HaluEval answers the profiles did not see: dialogue AUROC 0.683 to 0.723, summary 0.699 to
  0.789, calibration error about 0.24 to 0.07, verdict accuracy 60% to 68% and 58% to 72%. QA ranking was already high
  (0.916). Profiles never use answer length, which on HaluEval alone separates the labels (QA 0.98 AUROC). Fitted
  again for today's TG_FUSION (D-279, TG_PROFILES), on the 450 answers a domain they did not see: QA 0.874 to 0.912,
  dialogue 0.660 to 0.725, summary 0.658 to 0.791.
- **Exact words** (D-115): a token-level detector trained on all of RAGTruth train narrows each flagged sentence to
  its marked words. RAGTruth dev span F1 0.371 to 0.406 (threshold chosen on one half of dev, measured on the other).
- **Suspect words** (D-228): the detector is now ModernBERT-base, fine-tuned on the same examples on a Kaggle GPU. Its
  words narrow a flagged claim as before (dev span F1 0.409) and, on their own in any sentence, are underlined in the
  answer as suspect words, which do not change the verdict: dev span F1 0.511, both cross-fitted as above. With today's
  fusion model (TG3 and TG4), which flags more sentences, its exact words in the flagged sentences reach 0.581 (D-235). The locked
  test sets were not reopened for it. It costs about 4.4 seconds per answer on this computer's CPU, against 0.6 for the
  MiniLM detector it replaces (both timed on the same 60 dev answers).
- **The whole source at once** (D-231, TG4): a second ModernBERT-base, trained on a Kaggle GPU to read the whole answer
  beside the whole sources (up to 4,096 tokens), is the fusion model's sixth signal beside TG3, and its words are now the
  suspect words. RAGTruth dev answer AUROC 0.884 to 0.906 (rebuilt here 0.904), sentence AUROC 0.887 to 0.928,
  calibration error 0.034 to 0.021, summaries 0.748 to 0.773; suspect-word span F1 0.511 to 0.603. It learned on long
  sources and reads short ones poorly, so answers over sources under 100 words keep the model before it. About 1.1
  seconds more per answer.
- **Short answers** (D-232, TG6): an answer of a few words ("308") with a question is decided by a check trained on a
  Kaggle GPU (the multilingual NLI model on SQuAD) to tell whether it answers the question by the sources. On the app's
  own XQuAD cases AUROC rose from about 0.5 to 0.978 in English and 0.974 to 0.996 in Spanish, Arabic, Russian and
  Chinese (trained on English only); right answers not shown as grounded fell from 75–80% to 5–7%. It decides only when
  the sources hold the answer's words; other answers keep the usual checks.
- **Kind of error** (D-233, TG7): a flagged claim is called a conflict with the sources or baseless, evident or subtle, by a check
  trained on a Kaggle GPU on RAGTruth's four labels, where no rule proves it. On the sentences the app flags in RAGTruth dev, telling
  conflicts from other errors went from 0.682 (it never said conflict) to 0.948 accuracy, macro F1 0.405 to 0.940.
- **Speech and images** (D-234, TG_AUDIO, TG_IMAGE): the readers are the team's own. Speech is read by Whisper large-v3-turbo trained on FLEURS: on this project's CPU its word error rate is 0.13 in Persian (Whisper Small 0.56) and 0.09 over seven languages (0.22), at about 2.6 minutes of CPU per minute of speech. Images are described by Qwen3-VL-2B trained to do what the request asks (copy, answer, translate, say whether something is there), and with no request it keeps the first two sentences of its description, where it names far fewer objects that are not there: on 300 COCO dev images, objects named that are not in the picture (CHAIRi) 0.072 in those two sentences, against 0.116 in the base model's whole description (0.152 in its own whole description), and those sentences name 57% of the objects there instead of 33%.
- **Overclaims** (D-114): stronger quantifiers and dropped hedges now count as hallucinations when confirmed, with
  settings chosen on train. Fool the Guardian: quantifier edits caught 37% to 57%, hedge edits 20% to 37%; opposite
  words unchanged at 45%.
- **Agents** (D-116): three fixes tried out of fold on AgentHallu dev made no difference; detection stays near chance.

The exact-word detector (90 MB), like every model, is in the public Hugging Face repo, not in this repository (D-373);
without it the app marks whole sentences. Train it with `uv run python scripts/train_detector.py --full` (about 7 hours
on a laptop CPU) or take `models/detector/full` from there.

## Online demo and Docker

The `Dockerfile` builds the whole app into one CPU-only Linux image (locked packages with the CPU build of PyTorch,
datasets with checksums, the two language models at pinned revisions, the ONNX export and the example cache; internet
needed for the build only) that runs offline on Docker Engine or Docker Desktop. `compose.yaml` runs it on this
computer only, with a health check that waits for the models. The trained models are not in this repository (D-373),
so a fresh clone takes the ones the image needs from the public Hugging Face repo first (6 MB):

```bash
hf download Majid1511360/truth-guardian-models --revision e905eb39705a61a1910b28b47454392a0ab38787 --local-dir . --include "models/fusion/**" "models/fusion-multilingual/**" "models/tracer/**" "models/profiles/**"
docker compose up -d --build     # then http://127.0.0.1:7860; "docker compose ps" shows healthy when ready
```

`docs/DOCKER.md` has every command, the measured requirements (2 GB of memory for the container), what the image holds,
the security settings and the tested setups. `TG_ACCESS_CODE` asks every visitor for that code (any user name); without
it the app is open. `TG_ALLOWED_HOSTS` adds host names the server accepts. To give the judges a link, put it on a Hugging Face Space with your own account:

```bash
hf auth login
uv run python scripts/deploy_space.py --space your-name/truth-guardian --access-code choose-a-code
```

A public Space shows its files and lets anyone pull the image, while until 16 February 2027 the project's licence lets
only the competition's organisers and judges use it (see Licence below); pass `--private` until then.

## Benchmark

`benchmark/` holds TG-Bench, the project's mini-benchmark of controlled edits and agent runs, with its own README.

## Data format

Every dataset is converted to one JSONL format defined in `src/truth_guardian/schema.py`.
Each line is a `Sample`: question, documents, answer, optional evidence and agent log, labels and meta.
`meta.group_id` ties samples that share a source; a group never crosses train/dev/test splits.

## Project layout

One folder holds everything, and nothing that belongs to the project lies beside it (D-171).

| Path | What it holds | In git |
|---|---|---|
| `src/truth_guardian/` | the Guardian, the RAG (`rag/`), the readers (`media/`), the web app (`web/`) | yes |
| `tests/`, `scripts/`, `eval/`, `benchmark/`, `docs/`, `deploy/` | tests, tools, measures and their results, TG-Bench, documents, the package's starter | yes |
| `models/` | every trained model, profile and export, kept in the public Hugging Face repo `Majid1511360/truth-guardian-models`, which the judges' download fetches (D-373) | no |
| `data/` | datasets, cached examples, the document library | no |
| `runtime/` | uv, Python, the package cache, the language models, the readers; `rag-eval/` and `npm-cache/` are working files that stay out of the package | no |
| `.venv/` | built by the launcher from `runtime/`, for this folder only | no |
| `dist/` | the portable package, written by `scripts/build_portable.py` (no longer the judges' download, D-372) | no |

To keep it this way: use a branch, not a second clone or copy; keep lasting working files under `runtime/` and add any new
folder there to `LEFT_OUT` in `scripts/build_portable.py`; test a package in a temporary folder and remove it afterwards.

## Documentation

- `docs/AI_USAGE.md`: AI tools used, by whom, for what, and how outputs were verified
- `docs/CREDITS.md`: datasets, models and libraries with their licenses
- `LICENSE`: the project's own licence (D-274), closed until 16 February 2027 and Apache-2.0 from then
- `NOTICE` and `docs/MODEL_LICENSES.md`: each model the team trained or made, by its TG name (D-278), with its base
  model, training data, measured improvement and licence (D-275)
- `docs/DECISIONS.md`: key technical decisions and why
- `docs/DOCKER.md`: running the app in Docker, its requirements and what was tested
- `benchmark/README.md`: TG-Bench data card

## Licence

Until **16 February 2027** the project is closed: all rights are reserved, and only the organisers and judges of the
iWISE 2026 competition may download, install, run, test and evaluate it and reproduce its results (and IWISE may use
its title, summary, team information, images and demonstration footage as the competition's rules allow). From
16 February 2027 it is open under the **Apache License 2.0**, without anything further from the team. This covers the
team's own code, documents, data and trained models; everything made by others keeps its own licence, listed in
`docs/CREDITS.md`. The full text is in `LICENSE` (D-274).

Two of the team's models follow their training data instead (D-275): **TG6** (short answers, trained on SQuAD) opens
under **CC BY-SA 4.0**, and **TG_IMAGE** (images, whose data holds outputs of Claude and GPT-4o mini) is for
**non-commercial research and teaching only**. Every model the team trained or made carries a **TG name** (TG for Truth
Guardian, D-278): TG1 to TG7 (P1 to P7 in the earlier records), TG_AUDIO (M1), TG_IMAGE (M2), TG_FUSION, TG_FUSION_MULTI,
TG_TRACER, TG_WORDS_LITE and TG_PROFILES, and the features TG_CLAIMMAP, TG_CALC and TG_LIAR; the team claims only what
its training improved, and the base model keeps its makers' name and licence. `NOTICE` lists each one with its base model and measured improvement, and it stays with any copy, changed or
not. Details per model: `docs/MODEL_LICENSES.md`.
