# The team's models: their names, what each learned from, and their licences (stage R, 2026-12-04, D-275)

`LICENSE` (D-274) keeps the work closed until 16 February 2027 (the Change Date) and opens it then. This page checks
every model the app ships, from its manifest, `docs/DECISIONS.md` and `docs/CREDITS.md`, and records how each is named
and licensed after that date. The dataset licences were read on their official pages on the dates CREDITS.md gives;
PixMo's dataset cards were read again on 2026-12-04. It is a careful reading, not legal advice.

**Result:** no model the app ships was trained on data that forbids commercial use. Non-commercial data was used only
where nothing ships: for measuring (MTVQA, CC BY-NC 4.0) and in TG5's closed training attempts (APIGen-MT-5k,
CC BY-NC 4.0).

## The owner's decisions (2026-12-04)

1. **The cautious choice for the two open questions.** From the Change Date, TG6 is under **CC BY-SA 4.0**, following
   the ShareAlike term of SQuAD, its training data; TG_IMAGE is for **non-commercial research and teaching only**, because
   part of its training data (PixMo) holds outputs of Claude and GPT-4o mini, which their datasets say stay subject to
   Anthropic's and OpenAI's terms, and the team cannot waive those. Every other team model is under Apache-2.0.
2. **The project's name and the model's progress go with every team model.** Each model the team trained or made is
   named by its **TG name** (TG for Truth Guardian; D-278, the owner's names: TG1 to TG7, TG_AUDIO, TG_IMAGE, TG_FUSION,
   TG_FUSION_MULTI, TG_TRACER, TG_WORDS_LITE, TG_PROFILES; the earlier records' P1 to P7, M1 and M2), and its card states what the
   team's training improved, as measured (the table below). The team claims only that improvement: the base model it
   started from belongs to its makers, is named beside it with its makers and licence, and keeps that licence.
3. **The credit stays when a model is passed on.** Anyone who passes on a team model, changed or not, keeps the name
   TG name and the credit in `NOTICE`: for the Apache-2.0 models this is section 4(d) of that licence (a
   `NOTICE` file's attribution notices must be kept), for TG6 the attribution term of CC BY-SA 4.0, and for TG_IMAGE its
   research-only terms in `LICENSE`.

**Still open (2026-12-14, D-408):** TG3's second training also read sentences made from English Wikipedia's text
(CC BY-SA 4.0). Whether TG3 then follows its ShareAlike term from the Change Date, as TG6 follows SQuAD's (decision 1),
is the owner's to decide; `LICENSE` is unchanged until then, and `NOTICE` credits the source.

## The models

| Name | Folder in `models/` | Started from (makers, licence) | Trained on (licence) | What the team's training improved (measured) | From 16 Feb 2027 |
|---|---|---|---|---|---|
| TG1, exact words | `detector/modernbert` | ModernBERT-base (Answer.AI and LightOn, Apache-2.0) | RAGTruth train (MIT) and the team's own edits of it | the exact words in flagged sentences, span F1 on RAGTruth dev: 0.406 before TG1, 0.581 (D-228, D-235) | Apache-2.0 |
| TG_WORDS_LITE, the first exact-word detector | `detector/full` | all-MiniLM-L6-v2 (sentence-transformers, Apache-2.0) | RAGTruth train (MIT) and the team's edits, 41,455 examples | the app's first word-level detector, read when TG1 is missing (D-082): exact words in flagged sentences, cross-fitted span F1 on RAGTruth dev 0.406 | Apache-2.0 |
| TG2, Persian and other languages | `detector/persian` | mDeBERTa-v3-base (Microsoft, MIT) | RAGTruth train (MIT), then PsiloQA train (CC BY 4.0; its wrong words were marked by GPT-4o) | Persian answers, answer AUROC on PsiloQA Persian dev (164 answers): 0.788 before, 0.885 (D-230) | Apache-2.0, crediting PsiloQA |
| TG3, meaning flips | `p3` | nli-deberta-v3-base (cross-encoder, from Microsoft's DeBERTa-v3, Apache-2.0) | RAGTruth train sentences (MIT) and the team's edits (`perturb.py`); then sentences the team's code made from English Wikipedia (CC BY-SA 4.0), RAGTruth train and PsiloQA train (CC BY 4.0) (D-408) | TG_FUSION's answer AUROC on RAGTruth dev: 0.849 without TG3, 0.884 with it (D-229); a name, cause, sign or unit said of the wrong thing, caught by TG3 itself: 65.7% before its second training, 92.4% of 10,052 sentences made by code (D-408) | Apache-2.0, crediting Wikipedia and PsiloQA |
| TG4, long context | `p4` | ModernBERT-base (Answer.AI and LightOn, Apache-2.0) | RAGTruth train (MIT) | the suspect words, span F1 on RAGTruth dev: 0.511 before, 0.603; TG_FUSION's dev AUROC 0.884 to 0.906 with it (D-231) | Apache-2.0 |
| TG6, short answers | `p6` | mDeBERTa-v3-base-mnli-xnli (Moritz Laurer, MIT) | SQuAD v1.1 train (CC BY-SA 4.0) | short answers, AUROC on the app's XQuAD cases, 60 a language: English 0.495 before, 0.981; four other languages 0.977 to 0.994 (D-232, D-390); 2,053 purposely hard short answers told right: 73% before its second training and the rules beside it, 94% (D-390) | **CC BY-SA 4.0**, crediting SQuAD |
| TG7, kind of error | `p7` | TG4 (from ModernBERT-base, Apache-2.0) | RAGTruth train span labels (MIT) | conflict or not on 830 flagged RAGTruth dev sentences: accuracy 0.682 with the rules before, 0.948; macro F1 0.405 to 0.940 (D-233) | Apache-2.0 |
| TG_AUDIO, speech | `m1/whisper-turbo-tg-ct2` | Whisper large-v3-turbo (OpenAI, MIT) | FLEURS train (CC BY 4.0) | word error rate on FLEURS test, 25 recordings a language, on a computer's processor, mean of seven languages: 0.221 with the Whisper Small the app had, 0.092; Persian 0.560 to 0.131 (D-234) | Apache-2.0, crediting FLEURS |
| TG_IMAGE, images | `m2` | Qwen3-VL-2B-Instruct (Qwen team, Alibaba Cloud, Apache-2.0) | PixMo-Cap, PixMo-AMA, PixMo-Docs (ODC-BY-1.0, holding outputs of Claude and GPT-4o mini that stay subject to Anthropic's and OpenAI's terms); TextVQA (annotations CC BY 4.0, OpenImages photos CC BY 2.0); COCO (annotations CC BY 4.0, Flickr photos under their own terms); FLEURS sentences drawn in OFL fonts (CC BY 4.0, OFL); targets translated with MADLAD-400-3B-MT (Apache-2.0) | on 300 COCO dev images, objects named that are not in the picture (CHAIRi, lower is better): 0.116 in the base model's whole description, 0.072 in the first two sentences the app keeps (0.152 in its whole description), which name 57% of the objects there instead of 33% (D-234) | **non-commercial research and teaching only**, with the PixMo notice |
| TG_FUSION, the fusion model | `fusion` | none: the team's own (logistic regression and gradient boosting) | the signals on RAGTruth train (MIT) | the whole model is the team's: answer AUROC on RAGTruth dev 0.884 to 0.906 with TG3 and TG4 on Kaggle (95% CI 0.888 to 0.922, D-231), 0.904 for the copy the app runs, rebuilt here; on the locked sets, the Guardian of 2026-11-07, with the fusion model before TG3 and TG4: RAGTruth test 0.856 (D-172; first opening 0.859, D-109), HaluEval QA 0.933, dialogue 0.670, summary 0.691 | Apache-2.0 |
| TG_FUSION_MULTI, the multilingual fusion model | `fusion-multilingual` | none: the team's own | RAGTruth machine-translated into Spanish, French and Chinese (MIT) and PsiloQA (CC BY 4.0) | the whole model is the team's (2026-10-28): answers in other languages, dev AUROC Spanish 0.849 (480 answers), Chinese 0.844 (587), French 0.814 (455), Arabic 0.770 (106) | Apache-2.0, crediting PsiloQA |
| TG_TRACER, the tracer | `tracer` | none: the team's own | AgentHallu dev (CC BY 4.0, attribution required) | the whole model is the team's (2026-10-22): whether an agent run went wrong, AUROC out of fold 0.562 on AgentHallu dev (231 runs); 0.760 on the team's agent runs (220), the step within one of the right one in 83%; 0.534 on the locked AgentHallu test (D-109) | Apache-2.0, crediting AgentHallu |
| TG_PROFILES, the domain profiles | `profiles` | none: the team's own | HaluEval (MIT) | the whole model is the team's: fitted again for the current TG_FUSION (D-279, D-408) on 50 labelled HaluEval dev answers a domain, on the 450 it did not see AUROC QA 0.867 to 0.911, dialogue 0.652 to 0.721, summary 0.658 to 0.790; calibration error 0.320, 0.165, 0.251 to 0.119, 0.054, 0.068 | Apache-2.0 |

"Before" is what the app had before that training, or the base model where the table says so; each number and its
data are in the decision row named beside it.

Not the team's, so under their own licence before and after the date: HHEM-2.1-Open (`onnx`, Vectara, Apache-2.0,
only exported to ONNX by the team) and TG5's reader (`p5-agent-judge`, Qwen3.6-35B-A3B by the Qwen team, Apache-2.0,
bartowski's GGUF file unchanged).

**TG5, agent runs (the owner, 2026-12-04).** The team did not train TG5's reader and claims none of its weights; what
the team did is stated under the name TG5: the model and its data synced (the file copied unchanged, with
its checksum, to the team's Hugging Face repo beside every judge's answers on AgentHallu dev, and connected to the app
offline through llama.cpp) and a strong measurement: AUROC 0.647 (95% CI 0.571-0.717) on all 231 AgentHallu dev runs,
chosen after the team measured the other judges it tried on the same runs (0.544 to 0.721; the 0.721 one needs an
online service) and its tracer (0.562). Run once on the locked AgentHallu test (462 runs, 2026-12-11, D-381), it reached
AUROC 0.666 (95% CI 0.613-0.719), against the tracer's 0.534 there. `NOTICE` says the same.

## What the release has to carry

- `NOTICE`: the name "Truth Guardian", each team model with its base model, makers and licence and what the team's
  training improved, and the credits below. It ships with the code, the ready-made package and the Hugging Face repo.
- Every base model's licence and, for Apache-2.0 ones that ship a NOTICE, that notice: ModernBERT, MiniLM,
  nli-deberta, Qwen3-VL, Qwen3.6, HHEM (Apache-2.0); mDeBERTa, mDeBERTa-mnli-xnli, Whisper (MIT).
- Credit to the CC BY and CC BY-SA datasets the models learned from: PsiloQA, FLEURS, TextVQA, COCO annotations,
  AgentHallu, SQuAD; and to RAGTruth and HaluEval (MIT, their copyright notice kept).
- For TG_IMAGE, the note that PixMo holds outputs of Claude and GPT-4o mini, subject to Anthropic's and OpenAI's terms.

## Left for later

- Each model folder's own card (on the Hugging Face repo and in the package) to carry its name and improvement as in the
  table above; for now the repo's main card and `NOTICE` do.
- Have a lawyer read `LICENSE`, `NOTICE` and this page before the first public release, if one is available.
