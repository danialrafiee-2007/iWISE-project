# Third-party Resources and Licenses

Licenses marked "verified" were read on the official page on the given date. Those of the datasets and models with a
Hugging Face or GitHub page were read again there on 2026-12-17 and none had changed.

The project's own work (its code, documents and data, and the models the team trained) is under `LICENSE` (D-274):
closed until 16 February 2027 except for the iWISE 2026 organisers and judges, and Apache-2.0 from then, except TG3
and TG6 (CC BY-SA 4.0) and TG_IMAGE (non-commercial research and teaching only), as their training data asks (D-275, D-409). The team's
models are named by their TG names (D-278) and listed in `NOTICE` and `docs/MODEL_LICENSES.md` with the base models they started
from and what the team's training improved. Everything below keeps its own licence, before and after that date.

## Datasets

| Resource | Link | License | Status | Planned use |
|---|---|---|---|---|
| RAGTruth | https://github.com/ParticleMedia/RAGTruth | MIT | verified 2026-10-21 | Main training and test data (span-level labels) |
| HaluEval | https://github.com/RUCAIBox/HaluEval | MIT | verified 2026-10-21 | Cross-dataset test |
| LLM-AggreFact | https://huggingface.co/datasets/lytang/LLM-AggreFact | CC-BY-ND-4.0, gated | verified 2026-10-21 | Optional extra test only. "No derivatives": never redistribute converted copies; access requires accepting terms on Hugging Face (team decision) |
| AgentHallu @ 9ffe8bc8 | https://github.com/liuxuannan/AgentHallu | CC BY 4.0 (repo LICENSE file) | verified 2026-10-21; downloaded with SHA-256 check | Agent-log provenance (Phase 3): one third dev, two thirds locked test; attribution required |
| RAGTruth translated (es @ 39d88100, fr @ 95d0aa3e, zh @ 1f3db52b) | https://huggingface.co/datasets/KRLabsOrg/ragtruth-es-translated (and -fr-, -cn-) | MIT (dataset card) | verified 2026-10-28; train files only, downloaded with SHA-256 check | Multilingual check (D-137): RAGTruth's human labels carried over a machine translation (Gemma 3 27B). Their test files translate our locked RAGTruth test set and are never fetched |
| PsiloQA @ 375c3321 | https://huggingface.co/datasets/s-nlp/PsiloQA | CC BY 4.0 | verified 2026-10-28; downloaded with SHA-256 check | Multilingual check (D-137), Arabic, Chinese, French and Spanish only: Wikipedia contexts, answers of several LLMs, spans labelled by GPT-4o, not by people. Its train split, all 14 languages, trained the Persian check's detector on a Kaggle GPU and its Persian validation measures it (D-230). English passages of its train split are part of TG3's second training (D-408). Its test split becomes a locked test set |
| FLEURS @ 70bb2e84 | https://huggingface.co/datasets/google/fleurs | CC BY 4.0 | verified 2026-10-28; dev split of six languages, downloaded with SHA-256 check (`scripts/download_media_eval.py`) | Stage 2 measurement (D-139): real read speech with human transcripts; Whisper's error rate and the media chain. Its train split in seven languages trained TG_AUDIO, the speech reader (D-234), on Kaggle; its test split measured it |
| TextVQA (lmms-lab copy @ 9c0699cd) | https://textvqa.org, https://huggingface.co/datasets/lmms-lab/textvqa | annotations CC BY 4.0, OpenImages photos CC BY 2.0 (the copy carries no licence tag; the original's applies) | verified 2026-10-28; one third of validation, downloaded with SHA-256 check | Stage 2 measurement (D-139): real photos with text and ten human answers per question. Not used for training |
| MTVQA @ 7cdca63e | https://huggingface.co/datasets/ByteDance/MTVQA | CC BY-NC 4.0, non-commercial only | verified 2026-10-28; test split, downloaded with SHA-256 check | Stage 2 measurement (D-139), Arabic, French and Russian: questions on text in images with expert answers. Non-commercial: fine for the challenge and research, not for sale |
| Wikipedia and Wikisource texts, 28 in seven languages (revisions in `eval/rag_documents/SOURCES.json`) | https://www.wikipedia.org and https://wikisource.org | Wikipedia CC BY-SA 4.0; the Universal Declaration of Human Rights is a United Nations text, kept by Wikisource, whose own contributions are CC BY-SA 4.0 | retrieved 2026-11-04 with SHA-256 | Measuring the RAG on real documents (D-166), never training. Cut to 20,000 characters and stripped of markup. Share-alike: derived copies keep the license |
| XQuAD @ 7d30520c | https://github.com/google-deepmind/xquad | CC BY-SA 4.0 (repo license file) | verified 2026-10-28; downloaded with SHA-256 check | Multilingual check (D-137): the same 1,190 questions in English, Arabic, Spanish, Russian and Chinese, translated by professionals; tuned the language detection; Russian has no labelled hallucination set, so it is checked with controlled edits of these answers. Share-alike: derived copies keep the license |
| English Wikipedia, two ZIM files by Kiwix/openZIM: `wikipedia_en_top_nopic_2026-09.zim` (the most read articles in full, 2.75 GB) and `wikipedia_en_all_mini_2026-09.zim` (every article's opening part, 14.39 GB) | https://download.kiwix.org/zim/wikipedia/ | Wikipedia's text CC BY-SA 4.0 (and GFDL); its contributors are credited on each article's page | downloaded 2026-12-06 with the SHA-256 Kiwix publishes beside each file (`scripts/fetch_encyclopedia.py`); copied unchanged to the team's Hugging Face repo (`encyclopedia/`) | The offline encyclopedia of Check an agent: searched by the agent's encyclopedia tool and used to answer what the documents do not hold, checked against its articles; and, since D-341, of the home page's chat: the articles the online model names are opened for the Guardian's own answer, and the online answer is checked against them; and training data of TG3's second training (D-408): sentences made by the team's code from whole articles taken at random. Chosen on 500 standard questions measured on Kaggle (training/zim-speed, branch train/zim-speed). Share-alike: derived copies keep the license |
| NQ-open (google-research-datasets/nq_open), TriviaQA (mandarjoshi/trivia_qa, unfiltered.nocontext), PopQA (akariasai/PopQA) | https://huggingface.co/datasets/google-research-datasets/nq_open, https://huggingface.co/datasets/mandarjoshi/trivia_qa, https://huggingface.co/datasets/akariasai/PopQA | NQ-open CC BY-SA 3.0; TriviaQA "unknown" on its card; PopQA none stated on its card | read 2026-12-06; fetched on Kaggle only | 500 questions drawn to measure the offline encyclopedia's files (training/zim-speed); not in the repository, not shipped, never training |
| SQuAD v1.1 train @ 7b6d24c4 (rajpurkar/squad) | https://huggingface.co/datasets/rajpurkar/squad | CC BY-SA 4.0 | verified 2026-11-28; fetched on Kaggle with its revision and SHA-256 recorded | Training data of TG6, the short-answer check (D-232): each question's answer, another question's answer from the same paragraph and answers from other paragraphs; train split only (XQuAD's paragraphs come from its dev split). The second training (D-390) read the same file again: sentences, two-part questions and extra details made from its answers. Share-alike: derived copies keep the license |

## Models

| Resource | Link | License | Status | Planned use |
|---|---|---|---|---|
| DeBERTa-v3-large NLI | https://huggingface.co/MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli | MIT | verified 2026-10-21 | NLI signal (accuracy) |
| nli-deberta-v3-base | https://huggingface.co/cross-encoder/nli-deberta-v3-base | Apache-2.0 | verified 2026-10-21 | NLI signal (fast demo); the base of the TG3 consistency model (D-229), fine-tuned by the team on RAGTruth train on a Kaggle GPU and again on Google Colab's (D-408), whose weights are not in the repository |
| HHEM-2.1-Open | https://huggingface.co/vectara/hallucination_evaluation_model | Apache-2.0 | verified 2026-10-21 | Consistency signal and baseline |
| MiniCheck | https://github.com/Liyan06/MiniCheck | Apache-2.0 | verified 2026-10-21 | Fact-check signal and baseline |
| LettuceDetect | https://github.com/KRLabsOrg/LettuceDetect | MIT | verified 2026-10-21 | Span-level baseline |
| all-MiniLM-L6-v2 | https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 | Apache-2.0 | verified 2026-10-21 | B2 embedding baseline, evidence retrieval; the backbone of the exact-word detector, whose fine-tuned weights are in the repository's Releases |
| en_core_web_sm 3.8.0 | https://github.com/explosion/spacy-models | MIT | verified 2026-10-21 | Named entities for symbolic checks |
| ModernBERT-base (answerdotai/ModernBERT-base, revision 8949b909) | https://huggingface.co/answerdotai/ModernBERT-base | Apache-2.0 | verified 2026-11-27 | The backbone of the exact-word detector (D-228) and of TG4, the long-context detector behind the fusion model's sixth signal and the suspect words (D-231), and of TG7, the kind-of-error check (D-233), all fine-tuned by the team on RAGTruth train on a Kaggle GPU; their weights are not in the repository |
| mDeBERTa-v3-base (microsoft/mdeberta-v3-base, revision a0484667) | https://huggingface.co/microsoft/mdeberta-v3-base | MIT | verified 2026-11-28 | The backbone of the Persian check's exact-word detector (D-230): fine-tuned by the team on a Kaggle GPU on RAGTruth train (TG1), then on PsiloQA train in 14 languages with Persian weighted three times (TG2); its weights are not in the repository |
| LettuceDetect base (lettucedect-base-modernbert-en-v1) | https://huggingface.co/KRLabsOrg/lettucedect-base-modernbert-en-v1 | MIT | verified 2026-10-21 | Signal study only (trained on RAGTruth) |
| HHEM-2.1-Open @ de9a5e6 | https://huggingface.co/vectara/hallucination_evaluation_model | Apache-2.0 | verified 2026-10-21; remote code reviewed | Consistency signal; downloads the google/flan-t5-base tokenizer |
| faster-whisper-small @ 536b066 | https://huggingface.co/Systran/faster-whisper-small | MIT (Whisper: openai/whisper) | downloaded 2026-10-27, SHA-256 in runtime/multimodal/MODEL_MANIFEST.json | Speech to text (media readers, D-125) until TG_AUDIO replaced it (D-234); no longer downloaded or kept (D-237) |
| Qwen3-VL-2B-Instruct-GGUF @ 52d6c8f | https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF | Apache-2.0 | downloaded 2026-10-27, SHA-256 in the manifest | What an image shows, through llama.cpp (D-125) until TG_IMAGE replaced it (D-234); no longer downloaded or kept (D-237) |
| Whisper large-v3-turbo (openai/whisper-large-v3-turbo @ 41f01f3f) | https://huggingface.co/openai/whisper-large-v3-turbo | MIT | verified 2026-11-28 | The base of TG_AUDIO, the speech reader (D-234): its decoder fine-tuned by the team on FLEURS train in seven languages on a Kaggle GPU, then converted to CTranslate2 int8; its weights are not in the repository |
| Qwen3-VL-2B-Instruct @ 89644892 | https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct | Apache-2.0 | verified 2026-11-29 | The base of TG_IMAGE, the image reader (D-234): LoRA on its language model and vision encoder trained by the team on a Kaggle GPU, merged and exported to GGUF with llama.cpp; its weights are not in the repository |
| TG_IMAGE's training data: PixMo-Cap, PixMo-AMA, PixMo-Docs (allenai) | https://huggingface.co/collections/allenai/pixmo | ODC-BY | used 2026-11-29 on Kaggle | Captions, questions and documents TG_IMAGE learned from (D-234), with TextVQA (CC BY 4.0), COCO (annotations CC BY 4.0), FLEURS sentences drawn in OFL fonts, and google/madlad400-3b-mt (Apache-2.0) translating the targets into six languages |
| tessdata_fast @ 8741641 | https://github.com/tesseract-ocr/tessdata_fast | Apache-2.0 | downloaded 2026-10-27, SHA-256 in the manifest | Text in images, 163 language, script and orientation models (D-125) |
| multilingual-e5-small @ 614241f | https://huggingface.co/intfloat/multilingual-e5-small | MIT | downloaded 2026-10-27, SHA-256 in the manifest | Multilingual retrieval, not yet in the fusion model (D-125) |
| mDeBERTa-v3-base-mnli-xnli @ 8adb042 | https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli | MIT | downloaded 2026-10-27, SHA-256 in the manifest | Multilingual NLI, not yet in the fusion model (D-125); the base of TG6, the short-answer check (D-232), fine-tuned by the team on SQuAD v1.1 train on a Kaggle GPU; its weights are not in the repository |
| llama.cpp b11923 (llama-server, Windows CPU x64) | https://github.com/ggml-org/llama.cpp/releases/tag/b11923 | MIT | downloaded 2026-10-27; zip SHA-256 matches the release's digest (runtime/tools/llama.cpp/VERSION.txt) | Runs TG_IMAGE, the image model, and TG5's reader of an agent run (D-273), locally |
| kiwix-tools 3.8.1 (kiwix-serve, Windows x86-64) | https://download.kiwix.org/release/kiwix-tools/ | GPL-3.0-or-later | downloaded 2026-12-06 from Kiwix's release site, its MD5 checked (`scripts/fetch_encyclopedia.py`) | Serves the offline encyclopedia's ZIM files on 127.0.0.1 only, as a separate program the app asks over HTTP and that ends with it (`rag/encyclopedia.py`); not linked into Truth Guardian and not passed on by the team: setup fetches it from Kiwix |
| Qwen3.6-35B-A3B (Qwen/Qwen3.6-35B-A3B @ 345d467), GGUF IQ2_M by bartowski (bartowski/Qwen_Qwen3.6-35B-A3B-GGUF @ 5c2410d) | https://huggingface.co/bartowski/Qwen_Qwen3.6-35B-A3B-GGUF | Apache-2.0 | downloaded 2026-12-04; SHA-256 `faae766a…c178` checked against the Hub's; copied unchanged to the team's Hugging Face repo (`p5-agent-judge/`) | TG5's offline reader of a whole agent run (D-273), in models/p5-agent-judge (13 GB, not in git); not trained by the team |

## Lexical resources

| Resource | Link | License | Status | Planned use |
|---|---|---|---|---|
| WordNet 3.0 (via nltk_data @ 550b6625) | https://wordnet.princeton.edu | WordNet 3.0 license (Princeton; free use with notice) | verified 2026-10-22; SHA-256 checked | Antonyms for the polarity check; the copyright notice must ship with any copy |

## Libraries

Read from the installed package metadata on 2026-10-21.

| Library | Version | License |
|---|---|---|
| pydantic | 2.14.1 | MIT |
| pytest | 9.1.1 | MIT |
| numpy | 2.5.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| joblib | 1.6.0 | BSD-3-Clause |
| spaCy | 3.8.16 | MIT |
| PyTorch | 2.14.1 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND MIT |
| sentence-transformers | 6.1.0 | Apache-2.0 |
| transformers | 5.20.2 | Apache-2.0 |
| huggingface-hub | 1.33.0 | Apache-2.0 |
| tokenizers | 0.23.3 | Apache-2.0 (classifier) |
| lettucedetect (study group only) | 0.2.3 | MIT |
| nltk | 3.10.4 | Apache-2.0 (PyPI metadata) |
| onnxruntime | 1.31.0 | MIT |
| onnx | 1.23.2 | Apache-2.0 |
| pypdf | 6.21.2 | BSD-3-Clause |
| fastapi | 0.161.1 | MIT |
| starlette | 1.9.0 | BSD-3-Clause |
| uvicorn | 0.54.0 | BSD-3-Clause |
| httpx (tests) | 0.28.1 | BSD-3-Clause |
| faster-whisper (media group) | 1.2.1 | MIT |
| ctranslate2 (media group) | 4.8.4 | MIT |
| av / PyAV (media group; its wheel carries FFmpeg's libraries, LGPL-2.1-or-later) | 19.0.2 | BSD-3-Clause |
| tesserocr (media group; its wheel carries Tesseract 5.5.3, Apache-2.0, and Leptonica, BSD-2-Clause) | 2.12.0 | MIT |
| pypdfium2 (media group; its wheel carries PDFium, BSD-3-Clause, and the libraries PDFium is built with, their licences in the wheel) | 5.15.2 | Apache-2.0 OR BSD-3-Clause |
| Pillow (media group) | 13.0.0 | MIT-CMU |

## Web app

The site is plain HTML5, CSS3 and JavaScript written for the project (`src/truth_guardian/web/static_html`), with no
JavaScript library. The first site (React, three.js, Tailwind, Vite and visual layers bought from GetLayers) was removed
for the final project, with every layer and every part taken from one (D-214); nothing of it is in the repository or
the package.

| Resource | Version | License |
|---|---|---|
| Fraunces by Undercase Type (headings; `static_html/fonts/fraunces-500.woff2`, served from the site itself) | 500 weight | OFL-1.1 |
| 240 pictures on the question cards and the trick cards, from Wikimedia Commons (`static_html/cards/`, cropped and made smaller; each one's author, licence and page in `static_html/cards/CREDITS.md`) | - | Each its own: public domain, CC0, CC BY or CC BY-SA |
| Microsoft Visual C++ Runtime (ready-made package only, `scripts/build_portable.py`, beside Python) | 14.51 | Microsoft Visual Studio redistributable; check its terms before publishing the package |
| AI-Archaeologist (INNOVERSE), its AI Engine graph (D-206): the owner's earlier project, rewritten for the Architecture page's code map | - | The owner's own work |

## Free online services (the chat's online answer, D-191)

Used only when the documents hold no answer, over the internet; the app works fully without them. Checked from the team's
computer on 2026-11-10 (see `docs/DECISIONS.md` D-191). No Claude and nothing paid.

| Service | Link | Terms | Use |
|---|---|---|---|
| Pollinations text API | https://pollinations.ai | Free without a key: one answer every 45 seconds per address; its own terms | Default free model that answers (GPT-OSS 20B) |
| Groq (optional) | https://console.groq.com | Free tier with an account and key; its own terms | Answers instead, when GROQ_API_KEY is set |
| NVIDIA API Catalog (optional) | https://build.nvidia.com | Free tier with an account and key; its own terms | Answers instead, when NVIDIA_API_KEY is set (Nemotron 3.5 Lightning by default; D-251) |
| Cloudflare Workers AI (optional) | https://developers.cloudflare.com/workers-ai/ | Free daily allowance with an account and token; its own terms | Answers instead, when CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are set (D-251) |
| Mistral AI (optional) | https://console.mistral.ai | Free tier with an account and key; its own terms | Answers instead, when MISTRAL_API_KEY is set (mistral-small-latest; D-251) |
| OpenRouter free models (optional) | https://openrouter.ai | Free models (`:free`): 20 a minute, 50 a day; each model's own licence | Answers instead, when OPENROUTER_API_KEY is set; and NVIDIA's Nemotron VL (`nvidia/nemotron-3.5-super-vl:free`) takes the second look at an image when Groq's vision model does not answer (D-200) |
| Wikipedia API | https://www.mediawiki.org/wiki/API:Main_page | Text CC BY-SA 4.0; the API is free without a key | The Guardian's own sources: short passages shown with their article's link |
| Wikidata API | https://www.wikidata.org/wiki/Wikidata:Data_access | Data CC0; free without a key | Exact facts (population, height, dates, places) for the articles found, as plain sentences |
| Tavily search (D-194) | https://tavily.com | Small daily allowance without a key; free key 1,000 searches a month, no card; its own terms | The Guardian's own web search beyond Wikipedia |
| Persian sites searched through Tavily (D-196) | cgie.org.ir, rch.ac.ir, iranicaonline.org, ganjoor.net, amar.org.ir, irna.ir, isna.ir, noormags.ir, civilica.com | Each site's own terms; only short passages are read and shown with their link | The Guardian's sources for Persian questions |
| World Bank Indicators API (D-197) | https://datahelpdesk.worldbank.org/knowledgebase/articles/889392 | Data CC BY 4.0; free without a key | A country's latest figures for questions that ask them |
| OpenAlex API (D-197) | https://openalex.org | Data CC0; free without a key | Scholarly works for questions about research |
| Groq vision and Whisper large (D-200) | https://console.groq.com | Free tier with the owner's key; its own terms | A second model's look at an image and a second transcript of a recording; the picture or recording is sent to Groq |
| Jina Reader | https://jina.ai/reader | Free without a key at a low rate; its own terms | Reads the pages the model names as plain text |

## Papers

<!-- A list and not a table on purpose: the site's About page shows every table of this file (web/credits.py). -->

The published work the project builds on and what each is used for here. Titles and authors were read on arXiv and
Crossref on 2026-12-17.

**The task: finding hallucinations**

- Cheng Niu et al., *RAGTruth: A Hallucination Corpus for Developing Trustworthy Retrieval-Augmented Language Models*,
  [arXiv:2401.00396](https://arxiv.org/abs/2401.00396). Our main training and test data.
- Junyi Li et al., *HaluEval: A Large-Scale Hallucination Evaluation Benchmark for Large Language Models*,
  [arXiv:2305.11747](https://arxiv.org/abs/2305.11747). Our test outside RAGTruth.
- Xuannan Liu et al., *AgentHallu: Benchmarking Automated Hallucination Attribution of LLM-based Agents*,
  [arXiv:2601.06818](https://arxiv.org/abs/2601.06818). Our development and test data for agent runs.
- Elisei Rykov et al., *When Models Lie, We Learn: Multilingual Span-Level Hallucination Detection with PsiloQA*,
  [arXiv:2510.04849](https://arxiv.org/abs/2510.04849). Trained TG2 and measures the other languages.
- Ádám Kovács and Gábor Recski, *LettuceDetect: A Hallucination Detection Framework for RAG Applications*,
  [arXiv:2502.17125](https://arxiv.org/abs/2502.17125). The published detector we compare with.

**The models ours started from or use**

- Benjamin Warner et al., *Smarter, Better, Faster, Longer: A Modern Bidirectional Encoder for Fast, Memory Efficient,
  and Long Context Finetuning and Inference*, [arXiv:2412.13663](https://arxiv.org/abs/2412.13663). ModernBERT: TG1, TG4 and TG7.
- Pengcheng He et al., *DeBERTaV3: Improving DeBERTa using ELECTRA-Style Pre-Training with Gradient-Disentangled
  Embedding Sharing*, [arXiv:2111.09543](https://arxiv.org/abs/2111.09543). TG2, TG3 and TG6.
- Alec Radford et al., *Robust Speech Recognition via Large-Scale Weak Supervision*, [arXiv:2212.04356](https://arxiv.org/abs/2212.04356). Whisper:
  TG_AUDIO.
- Shuai Bai et al., *Qwen3-VL Technical Report*, [arXiv:2511.21631](https://arxiv.org/abs/2511.21631). TG_IMAGE.
- Edward J. Hu et al., *LoRA: Low-Rank Adaptation of Large Language Models*, [arXiv:2106.09685](https://arxiv.org/abs/2106.09685). How TG_IMAGE was
  trained.
- Nils Reimers and Iryna Gurevych, *Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks*,
  [arXiv:1908.10084](https://arxiv.org/abs/1908.10084), and Wenhui Wang et al., *MiniLM: Deep Self-Attention Distillation for Task-Agnostic Compression
  of Pre-Trained Transformers*, [arXiv:2002.10957](https://arxiv.org/abs/2002.10957). The sentence encoder that finds the evidence, and
  TG_WORDS_LITE.
- Liang Wang et al., *Multilingual E5 Text Embeddings: A Technical Report*, [arXiv:2402.05672](https://arxiv.org/abs/2402.05672). Retrieval in the
  other languages.

**Methods**

- Stephen Robertson and Hugo Zaragoza, *The Probabilistic Relevance Framework: BM25 and Beyond*,
  [doi:10.1561/1500000019](https://doi.org/10.1561/1500000019). The word search, `retrieval.py`.
- Gordon V. Cormack et al., *Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods*,
  [doi:10.1145/1571941.1572114](https://doi.org/10.1145/1571941.1572114). Joins the word search with the meaning search.
- Chuan Guo et al., *On Calibration of Modern Neural Networks*, [arXiv:1706.04599](https://arxiv.org/abs/1706.04599). The calibration error we report.
- Anastasios N. Angelopoulos and Stephen Bates, *A Gentle Introduction to Conformal Prediction and Distribution-Free
  Uncertainty Quantification*, [arXiv:2107.07511](https://arxiv.org/abs/2107.07511). The guarantees on the alarm line, `conformal.py`.
- Anastasios N. Angelopoulos et al., *Learn then Test: Calibrating Predictive Algorithms to Achieve Risk Control*,
  [arXiv:2110.01052](https://arxiv.org/abs/2110.01052). The pass, review and block lanes, `triage.py`.
- George A. Miller, *WordNet*, [doi:10.1145/219717.219748](https://doi.org/10.1145/219717.219748). Opposite words.
- Jacob Cohen, *A Coefficient of Agreement for Nominal Scales*, [doi:10.1177/001316446002000104](https://doi.org/10.1177/001316446002000104). The agreement of
  the two people in the human evaluation.

**Other data**

- Pranav Rajpurkar et al., *SQuAD: 100,000+ Questions for Machine Comprehension of Text*, [arXiv:1606.05250](https://arxiv.org/abs/1606.05250). Trained
  TG6.
- Mikel Artetxe et al., *On the Cross-lingual Transferability of Monolingual Representations*, [arXiv:1910.11856](https://arxiv.org/abs/1910.11856).
  XQuAD: measures the other languages and TG6.
- Alexis Conneau et al., *FLEURS: Few-shot Learning Evaluation of Universal Representations of Speech*,
  [arXiv:2205.12446](https://arxiv.org/abs/2205.12446). Trained and measures TG_AUDIO.
- Matt Deitke et al., *Molmo and PixMo: Open Weights and Open Data for State-of-the-Art Vision-Language Models*,
  [arXiv:2409.17146](https://arxiv.org/abs/2409.17146); Amanpreet Singh et al., *Towards VQA Models That Can Read*, [arXiv:1904.08920](https://arxiv.org/abs/1904.08920) (TextVQA);
  Tsung-Yi Lin et al., *Microsoft COCO: Common Objects in Context*, [arXiv:1405.0312](https://arxiv.org/abs/1405.0312); Sneha Kudugunta et al.,
  *MADLAD-400: A Multilingual And Document-Level Large Audited Dataset*, [arXiv:2309.04662](https://arxiv.org/abs/2309.04662) (the translation model).
  TG_IMAGE's training data.
- Anna Rohrbach et al., *Object Hallucination in Image Captioning*, [arXiv:1809.02156](https://arxiv.org/abs/1809.02156). CHAIR, the measure of objects
  named that are not in the picture.
- Jingqun Tang et al., *MTVQA: Benchmarking Multilingual Text-Centric Visual Question Answering*,
  [arXiv:2405.11985](https://arxiv.org/abs/2405.11985). Measured the reading of text in images.
- Kenton Lee et al., *Latent Retrieval for Weakly Supervised Open Domain Question Answering*, [arXiv:1906.00300](https://arxiv.org/abs/1906.00300)
  (NQ-open); Mandar Joshi et al., *TriviaQA: A Large Scale Distantly Supervised Challenge Dataset for Reading
  Comprehension*, [arXiv:1705.03551](https://arxiv.org/abs/1705.03551); Alex Mallen et al., *When Not to Trust Language Models: Investigating
  Effectiveness of Parametric and Non-Parametric Memories*, [arXiv:2212.10511](https://arxiv.org/abs/2212.10511) (PopQA). The questions that measured
  the offline encyclopedia.
