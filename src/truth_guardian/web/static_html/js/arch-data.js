// The Architecture page's graphs (D-206): Truth Guardian's code as a map, after the AI Engine section of the owner's
// earlier project. Each graph has a root (the entry point), hubs (modules) and leaves (their functions); the closer a
// leaf is to the centre, the heavier its part (w). `src` names the real code shown when a node is clicked, read from
// the source files into js/arch-src.js by scripts/build_arch_source.py ("file:name" a function or class, "file" a
// module's overview). What each node does is in the seven languages, as html.ag.<id> in js/i18n.js; the inputs and
// outputs are the code's own terms and stay as they are. `model` (D-240) names a model the team trained on Kaggle (P1 to
// P7, M1, M2): the graph tags that node with it in gold. The fourth graph, `trained`, gathers those models as
// web/lineup.py loads them, each with its code and what it feeds.

window.TG_ARCH = {
  guardian: {
    nodes: [
      { id: "g0", type: "root", title: "Engine.check", w: 1, src: "web/engine.py:Engine", in: ["question", "answer", "sources"], out: ["Report"] },
      { id: "g_lang", type: "hub", title: "language.py", w: 0.7, src: "language.py", in: ["answer", "sources"], out: ["Route"] },
      { id: "g_detect", type: "leaf", group: "g_lang", title: "detect()", w: 0.5, src: "language.py:detect", in: ["text"], out: ["Language"] },
      { id: "g_route", type: "leaf", group: "g_lang", title: "route()", w: 0.7, src: "language.py:route", in: ["answer", "sources", "question"], out: ["Route"] },
      { id: "g_ret", type: "hub", title: "retrieval.py", w: 0.75, src: "retrieval.py", in: ["sentence", "source sentences"], out: ["top-5 evidence"] },
      { id: "g_rrf", type: "leaf", group: "g_ret", title: "retrieve()", w: 0.7, src: "retrieval.py:retrieve", in: ["BM25 ranks", "embedding ranks"], out: ["evidence indices"] },
      { id: "g_bm25", type: "leaf", group: "g_ret", title: "Bm25", w: 0.5, src: "retrieval.py:Bm25", in: ["source sentences"], out: ["scores"] },
      { id: "g_sig", type: "hub", title: "signals.py", w: 0.9, src: "signals.py", in: ["sentences", "evidence"], out: ["per-sentence signals"] },
      { id: "g_hhem", type: "leaf", group: "g_sig", title: "hhem()", w: 0.8, src: "signals.py:hhem", in: ["evidence", "sentence"], out: ["consistency"] },
      { id: "g_detsig", type: "leaf", group: "g_sig", title: "detector()", w: 0.65, model: "P1", src: "signals.py:detector", in: ["answer sentences", "evidence"], out: ["token probabilities"] },
      { id: "g_p3", type: "leaf", group: "g_sig", title: "p3()", w: 0.85, model: "P3", src: "signals.py:p3", in: ["evidence", "sentence"], out: ["p3_risk"] },
      { id: "g_p4", type: "leaf", group: "g_sig", title: "p4()", w: 0.85, model: "P4", src: "signals.py:p4", in: ["question", "whole sources", "whole answer"], out: ["p4_risk", "p4_tokens"] },
      { id: "g_sym", type: "hub", title: "symbolic.py", w: 0.75, src: "symbolic.py", in: ["answer", "sources"], out: ["unmatched numbers, names"] },
      { id: "g_check", type: "leaf", group: "g_sym", title: "check_sample()", w: 0.7, src: "symbolic.py:check_sample", in: ["Sample"], out: ["SentenceChecks"] },
      { id: "g_unm", type: "leaf", group: "g_sym", title: "unmatched_atoms()", w: 0.6, src: "symbolic.py:unmatched_atoms", in: ["text", "EvidenceIndex"], out: ["Atom[]"] },
      { id: "g_fus", type: "hub", title: "fusion.py", w: 0.95, src: "fusion.py", in: ["signals"], out: ["calibrated risk"] },
      { id: "g_ens", type: "leaf", group: "g_fus", title: "EnsembleModel", w: 0.9, src: "fusion.py:EnsembleModel", in: ["features"], out: ["risk"] },
      { id: "g_platt", type: "leaf", group: "g_fus", title: "PlattCalibrator", w: 0.6, src: "fusion.py:PlattCalibrator", in: ["raw score"], out: ["probability"] },
      { id: "g_pipe", type: "hub", title: "pipeline.py", w: 0.9, src: "pipeline.py", in: ["Sample"], out: ["Report"] },
      { id: "g_an", type: "leaf", group: "g_pipe", title: "analyze()", w: 0.95, src: "pipeline.py:analyze", in: ["Sample", "models"], out: ["Report"] },
      { id: "g_contrib", type: "leaf", group: "g_pipe", title: "contributions()", w: 0.5, src: "pipeline.py:contributions", in: ["sentences", "model"], out: ["risk drop per sentence"] },
      { id: "g_apers", type: "leaf", group: "g_pipe", title: "analyze_persian()", w: 0.6, model: "P2", src: "pipeline.py:analyze_persian", in: ["Persian answer", "Persian sources"], out: ["Report"] },
      { id: "g_short", type: "hub", title: "shortanswer.py", w: 0.65, model: "P6", src: "shortanswer.py", in: ["question", "answer of a few words", "sources"], out: ["risk on the model's scale"] },
      { id: "g_srisk", type: "leaf", group: "g_short", title: "risk()", w: 0.7, src: "shortanswer.py:risk", in: ["Sample"], out: ["probability it does not answer"] },
      { id: "g_sapply", type: "leaf", group: "g_short", title: "apply()", w: 0.5, src: "shortanswer.py:apply", in: ["Prediction", "probability", "thresholds"], out: ["Prediction"] },
      { id: "g_kind", type: "hub", title: "errortype.py", w: 0.65, model: "P7", src: "errortype.py", in: ["flagged claims", "question", "sources"], out: ["kind of error"] },
      { id: "g_kinds", type: "leaf", group: "g_kind", title: "kinds()", w: 0.7, src: "errortype.py:kinds", in: ["Sample", "claim ranges"], out: ["four probabilities per claim"] },
      { id: "g_klabel", type: "leaf", group: "g_kind", title: "label()", w: 0.5, src: "errortype.py:label", in: ["probabilities"], out: ["evident or subtle conflict, evident or subtle baseless"] },
      { id: "g_multi", type: "hub", title: "multicheck.py", w: 0.65, src: "multicheck.py", in: ["answer in ar, zh, fr, ru, es"], out: ["signals"] },
      { id: "g_msig", type: "leaf", group: "g_multi", title: "signal()", w: 0.6, src: "multicheck.py:signal", in: ["Sample"], out: ["per-sentence signals"] },
      { id: "g_mnli", type: "leaf", group: "g_multi", title: "nli()", w: 0.5, src: "multicheck.py:nli", in: ["premise", "hypothesis"], out: ["probabilities"] },
      { id: "g_exp", type: "hub", title: "explain.py", w: 0.6, src: "explain.py", in: ["flagged sentence"], out: ["type, spans, reason"] },
      { id: "g_expl", type: "leaf", group: "g_exp", title: "explain_sentence()", w: 0.6, src: "explain.py:explain_sentence", in: ["signals row"], out: ["Explanation"] },
      { id: "g_split", type: "leaf", group: "g_exp", title: "split_claims()", w: 0.5, src: "claims.py:split_claims", in: ["sentence"], out: ["Claim[]"] },
      { id: "g_rep", type: "hub", title: "report.py", w: 0.8, src: "report.py", in: ["rows", "verdict"], out: ["Report"] },
      { id: "g_build", type: "leaf", group: "g_rep", title: "build_report()", w: 0.8, src: "report.py:build_report", in: ["rows", "fixes"], out: ["Report"] },
      { id: "g_conf", type: "leaf", group: "g_rep", title: "calibrate()", w: 0.5, src: "conformal.py:calibrate", in: ["risks", "labels"], out: ["Thresholds"] },
      { id: "g_heal", type: "hub", title: "heal.py", w: 0.55, src: "heal.py", in: ["Report"], out: ["corrected answer"] },
      { id: "g_healf", type: "leaf", group: "g_heal", title: "heal()", w: 0.6, src: "heal.py:heal", in: ["Report"], out: ["Healing"] },
      { id: "g_attr", type: "leaf", group: "g_heal", title: "attributed()", w: 0.4, src: "heal.py:attributed", in: ["claims", "risks"], out: ["claim to remove"] },
      { id: "g_trace", type: "hub", title: "tracer.py", w: 0.6, src: "tracer.py", in: ["agent steps"], out: ["origin step", "alerts"] },
      { id: "g_tr", type: "leaf", group: "g_trace", title: "LearnedTracer", w: 0.6, src: "tracer.py:LearnedTracer", in: ["step features"], out: ["origin step"] },
      { id: "g_live", type: "leaf", group: "g_trace", title: "AgentGuardian", w: 0.5, src: "guardian.py:AgentGuardian", in: ["each new step"], out: ["Alert"] },
    ],
    flow: [
      ["g0", "g_lang"], ["g0", "g_pipe"], ["g0", "g_trace"], ["g0", "g_heal"],
      ["g_lang", "g_ret"], ["g_lang", "g_multi"], ["g_ret", "g_sig"], ["g_sym", "g_sig"], ["g_sig", "g_fus"],
      ["g_multi", "g_fus"], ["g_fus", "g_pipe"], ["g_pipe", "g_exp"], ["g_exp", "g_rep"], ["g_pipe", "g_rep"],
      ["g_rep", "g_heal"], ["g_heal", "g_pipe"], ["g_trace", "g_rep"], ["g_rrf", "g_hhem"], ["g_ens", "g_an"],
      ["g_rrf", "g_p3"], ["g_p3", "g_ens"], ["g_p4", "g_ens"], ["g_route", "g_apers"], ["g_short", "g_pipe"],
      ["g_kind", "g_exp"], ["g_detsig", "g_expl"],
    ],
  },

  answers: {
    nodes: [
      { id: "a0", type: "root", title: "answer()", w: 1, src: "rag/answer.py:answer", in: ["question", "history"], out: ["Answer"] },
      { id: "a_lib", type: "hub", title: "library.py", w: 0.85, src: "rag/library.py", in: ["files"], out: ["passages", "Hit[]"] },
      { id: "a_library", type: "leaf", group: "a_lib", title: "Library", w: 0.8, src: "rag/library.py:Library", in: ["question"], out: ["Found"] },
      { id: "a_fuse", type: "leaf", group: "a_lib", title: "fuse()", w: 0.6, src: "rag/library.py:fuse", in: ["word ranks", "meaning ranks"], out: ["fused ranks"] },
      { id: "a_chunks", type: "hub", title: "chunks.py", w: 0.5, src: "rag/chunks.py", in: ["document"], out: ["Passage[]"] },
      { id: "a_pass", type: "leaf", group: "a_chunks", title: "passages()", w: 0.5, src: "rag/chunks.py:passages", in: ["pages"], out: ["Passage[]"] },
      { id: "a_gen", type: "hub", title: "generators.py", w: 0.8, src: "rag/generators.py", in: ["passages"], out: ["written answer"] },
      { id: "a_local", type: "leaf", group: "a_gen", title: "LocalGenerator", w: 0.8, model: "M2", src: "rag/generators.py:LocalGenerator", in: ["messages", "images"], out: ["Written"] },
      { id: "a_rep", type: "leaf", group: "a_gen", title: "repeat_starts()", w: 0.4, src: "rag/generators.py:repeat_starts", in: ["text"], out: ["cut point"] },
      { id: "a_check", type: "hub", title: "answer.py", w: 0.9, src: "rag/answer.py", in: ["written answer", "passages"], out: ["checked Answer"] },
      { id: "a_cw", type: "leaf", group: "a_check", title: "check_written()", w: 0.85, src: "rag/answer.py:check_written", in: ["answer", "passages"], out: ["verdict, citations"] },
      { id: "a_light", type: "leaf", group: "a_check", title: "light_check()", w: 0.5, src: "rag/answer.py:light_check", in: ["answer in an unchecked language"], out: ["LightClaim[]"] },
      { id: "a_free", type: "hub", title: "free.py", w: 0.85, src: "rag/free.py", in: ["question"], out: ["checked online answer"] },
      { id: "a_af", type: "leaf", group: "a_free", title: "answer_free()", w: 0.9, src: "rag/free.py:answer_free", in: ["question", "language"], out: ["Answer", "sources"] },
      { id: "a_genf", type: "leaf", group: "a_free", title: "generate()", w: 0.6, src: "rag/free.py:generate", in: ["prompt"], out: ["Groq, OpenRouter or Pollinations reply"] },
      { id: "a_src", type: "hub", title: "sources", w: 0.75, in: ["question", "answer"], out: ["passages with addresses"] },
      { id: "a_wiki", type: "leaf", group: "a_src", title: "wikipedia()", w: 0.7, src: "rag/free.py:wikipedia", in: ["question"], out: ["articles"] },
      { id: "a_wd", type: "leaf", group: "a_src", title: "wikidata()", w: 0.5, src: "rag/free.py:wikidata", in: ["articles"], out: ["facts as sentences"] },
      { id: "a_tav", type: "leaf", group: "a_src", title: "tavily()", w: 0.5, src: "rag/free.py:tavily", in: ["question"], out: ["web pages"] },
      { id: "a_wb", type: "leaf", group: "a_src", title: "world_bank()", w: 0.4, src: "rag/free.py:world_bank", in: ["question"], out: ["latest figures"] },
      { id: "a_lab", type: "hub", title: "labels", w: 0.6, in: ["claims", "sources"], out: ["a label per source"] },
      { id: "a_st", type: "leaf", group: "a_lab", title: "stances()", w: 0.6, src: "rag/free.py:stances", in: ["Report", "sources"], out: ["supports, contradicts, unrelated"] },
      { id: "a_je", type: "leaf", group: "a_lab", title: "judge_each()", w: 0.5, src: "rag/free.py:judge_each", in: ["unrelated sources"], out: ["labels"] },
      { id: "a_seen", type: "hub", title: "seen.py", w: 0.55, src: "rag/seen.py", in: ["answer about an image", "OCR reading"], out: ["SeenCheck"] },
      { id: "a_cs", type: "leaf", group: "a_seen", title: "check_seen()", w: 0.6, src: "rag/seen.py:check_seen", in: ["answer", "reading"], out: ["SeenCheck"] },
      { id: "a_fi", type: "leaf", group: "a_seen", title: "found_in()", w: 0.4, src: "rag/seen.py:found_in", in: ["quoted piece", "reading"], out: ["found or not"] },
      { id: "a_sec", type: "hub", title: "second.py", w: 0.6, src: "rag/second.py", in: ["image or recording"], out: ["SecondOpinion"] },
      { id: "a_look", type: "leaf", group: "a_sec", title: "look()", w: 0.55, src: "rag/second.py:look", in: ["question", "picture"], out: ["second answer"] },
      { id: "a_hear", type: "leaf", group: "a_sec", title: "hear()", w: 0.5, src: "rag/second.py:hear", in: ["recording"], out: ["second transcript"] },
      { id: "a_agree", type: "leaf", group: "a_sec", title: "agree()", w: 0.6, src: "rag/second.py:agree", in: ["answer", "second opinion"], out: ["agreed, disputed, unclear"] },
      { id: "a_agent", type: "hub", title: "agent.py", w: 0.55, src: "rag/agent.py", in: ["task"], out: ["steps with the Guardian's word"] },
      { id: "a_run", type: "leaf", group: "a_agent", title: "run_agent()", w: 0.7, src: "rag/agent.py:run_agent", in: ["task", "library"], out: ["AgentRun"] },
      { id: "a_calc", type: "leaf", group: "a_agent", title: "calculate()", w: 0.4, src: "rag/agent.py:calculate", in: ["expression"], out: ["number"] },
    ],
    flow: [
      ["a0", "a_lib"], ["a0", "a_gen"], ["a0", "a_check"], ["a0", "a_free"], ["a0", "a_sec"], ["a0", "a_agent"],
      ["a_chunks", "a_lib"], ["a_lib", "a_gen"], ["a_gen", "a_check"], ["a_check", "a_free"], ["a_free", "a_src"],
      ["a_src", "a_lab"], ["a_lab", "a_free"], ["a_seen", "a_check"], ["a_sec", "a_check"], ["a_agent", "a_lib"],
    ],
  },

  readers: {
    nodes: [
      { id: "m0", type: "root", title: "status()", w: 1, src: "media/status.py:status", in: ["model files", "runtimes"], out: ["state per reader"] },
      { id: "m_sp", type: "hub", title: "speech.py", w: 0.85, model: "M1", src: "media/speech.py", in: ["recording"], out: ["timed text segments"] },
      { id: "m_tr", type: "leaf", group: "m_sp", title: "transcribe()", w: 0.9, src: "media/speech.py:transcribe", in: ["sound file"], out: ["segments with language"] },
      { id: "m_dec", type: "leaf", group: "m_sp", title: "decode()", w: 0.5, src: "media/speech.py:decode", in: ["any sound format"], out: ["16 kHz samples"] },
      { id: "m_ocr", type: "hub", title: "ocr.py", w: 0.85, src: "media/ocr.py", in: ["image"], out: ["text with boxes"] },
      { id: "m_rt", type: "leaf", group: "m_ocr", title: "read_text()", w: 0.9, src: "media/ocr.py:read_text", in: ["image", "languages"], out: ["text segments"] },
      { id: "m_sw", type: "leaf", group: "m_ocr", title: "sweep()", w: 0.6, src: "media/ocr.py:sweep", in: ["image"], out: ["script"] },
      { id: "m_bs", type: "leaf", group: "m_ocr", title: "best_scale()", w: 0.4, src: "media/ocr.py:best_scale", in: ["image"], out: ["resized image"] },
      { id: "m_vis", type: "hub", title: "vision.py", w: 0.75, model: "M2", src: "media/vision.py", in: ["image", "question"], out: ["description"] },
      { id: "m_desc", type: "leaf", group: "m_vis", title: "describe()", w: 0.8, src: "media/vision.py:describe", in: ["image"], out: ["description segment"] },
      { id: "m_srv", type: "leaf", group: "m_vis", title: "VisionServer", w: 0.6, src: "media/vision.py:VisionServer", in: ["model files"], out: ["llama-server process"] },
      { id: "m_ml", type: "hub", title: "multilingual.py", w: 0.65, src: "media/multilingual.py", in: ["text in other languages"], out: ["ranks", "entailment"] },
      { id: "m_rank", type: "leaf", group: "m_ml", title: "rank()", w: 0.6, src: "media/multilingual.py:rank", in: ["query", "passages"], out: ["passage order"] },
      { id: "m_judge", type: "leaf", group: "m_ml", title: "judge()", w: 0.6, src: "media/multilingual.py:judge", in: ["premise", "hypothesis"], out: ["probabilities"] },
    ],
    flow: [["m0", "m_sp"], ["m0", "m_ocr"], ["m0", "m_vis"], ["m0", "m_ml"], ["m_ocr", "m_vis"], ["m_sp", "m_ml"], ["m_ocr", "m_ml"]],
  },

  // The models the team trained on Kaggle (D-240), as web/lineup.py lists and loads them: P1 to P7 for the Guardian
  // (P5, below its target, is not connected), M1 and M2 for sound and images; each with the code that runs it and,
  // as arrows, what it was trained from or what it feeds.
  trained: {
    nodes: [
      { id: "t0", type: "root", title: "parts()", w: 1, src: "web/lineup.py:parts", in: ["models folder", "local Hugging Face cache"], out: ["Part per model, in load order"] },
      { id: "t_p1", type: "hub", title: "P1 · detector.py", w: 0.8, model: "P1", src: "detector.py", in: ["answer sentence", "evidence"], out: ["probability per token"] },
      { id: "t_p1det", type: "leaf", group: "t_p1", title: "Detector", w: 0.75, src: "detector.py:Detector", in: ["(evidence, sentence) pairs"], out: ["token probabilities"] },
      { id: "t_p1sus", type: "leaf", group: "t_p1", title: "suspects()", w: 0.5, src: "detector.py:suspects", in: ["detector rows"], out: ["suspect word ranges"] },
      { id: "t_p2", type: "hub", title: "P2 · persian.py", w: 0.7, model: "P2", src: "persian.py", in: ["Persian answer", "Persian sources"], out: ["probability per token"] },
      { id: "t_p2rows", type: "leaf", group: "t_p2", title: "rows()", w: 0.7, src: "persian.py:rows", in: ["Sample", "sentences"], out: ["risk and tokens per sentence"] },
      { id: "t_p2win", type: "leaf", group: "t_p2", title: "windows()", w: 0.45, src: "persian.py:windows", in: ["question", "long sources", "sentence"], out: ["overlapping windows"] },
      { id: "t_p3", type: "hub", title: "P3 · consistency", w: 0.85, model: "P3", src: "models.py:_p3", in: ["evidence", "sentence"], out: ["probability it is unsupported"] },
      { id: "t_p3risk", type: "leaf", group: "t_p3", title: "p3_risk()", w: 0.8, src: "models.py:p3_risk", in: ["(evidence, sentence) pairs"], out: ["probabilities"] },
      { id: "t_p3sig", type: "leaf", group: "t_p3", title: "p3()", w: 0.55, src: "signals.py:p3", in: ["Sample", "sentences"], out: ["p3_risk per sentence"] },
      { id: "t_p4", type: "hub", title: "P4 · whole source", w: 0.85, model: "P4", src: "models.py:_p4", in: ["question", "whole sources", "whole answer"], out: ["probability per token"] },
      { id: "t_p4tok", type: "leaf", group: "t_p4", title: "p4_tokens()", w: 0.8, src: "models.py:p4_tokens", in: ["premise", "answer"], out: ["(start, end, probability)"] },
      { id: "t_p4suit", type: "leaf", group: "t_p4", title: "p4_suits()", w: 0.45, src: "signals.py:p4_suits", in: ["Sample"], out: ["100 words or more"] },
      { id: "t_p4words", type: "leaf", group: "t_p4", title: "p4_words()", w: 0.55, src: "signals.py:p4_words", in: ["p4 rows"], out: ["suspect word ranges"] },
      { id: "t_p6", type: "hub", title: "P6 · shortanswer.py", w: 0.7, model: "P6", src: "shortanswer.py", in: ["question", "answer of a few words", "sources"], out: ["probability it does not answer"] },
      { id: "t_p6app", type: "leaf", group: "t_p6", title: "applies()", w: 0.45, src: "shortanswer.py:applies", in: ["Sample"], out: ["a short answer the sources hold"] },
      { id: "t_p6risk", type: "leaf", group: "t_p6", title: "risk()", w: 0.75, src: "shortanswer.py:risk", in: ["Sample"], out: ["probability"] },
      { id: "t_p6on", type: "leaf", group: "t_p6", title: "on_scale()", w: 0.4, src: "shortanswer.py:on_scale", in: ["probability", "model's line"], out: ["risk on the model's scale"] },
      { id: "t_p7", type: "hub", title: "P7 · errortype.py", w: 0.7, model: "P7", src: "errortype.py", in: ["flagged claim", "question", "sources"], out: ["kind of error"] },
      { id: "t_p7kinds", type: "leaf", group: "t_p7", title: "kinds()", w: 0.75, src: "errortype.py:kinds", in: ["Sample", "claim ranges"], out: ["four probabilities per claim"] },
      { id: "t_p7suit", type: "leaf", group: "t_p7", title: "suits()", w: 0.4, src: "errortype.py:suits", in: ["Sample"], out: ["100 words or more"] },
      { id: "t_p7label", type: "leaf", group: "t_p7", title: "label()", w: 0.5, src: "errortype.py:label", in: ["probabilities"], out: ["kind"] },
      { id: "t_m1", type: "hub", title: "M1 · speech.py", w: 0.75, model: "M1", src: "media/speech.py", in: ["recording"], out: ["timed text with its language"] },
      { id: "t_m1model", type: "leaf", group: "t_m1", title: "model()", w: 0.5, src: "media/speech.py:model", in: ["models/m1"], out: ["WhisperModel, int8 on the CPU"] },
      { id: "t_m1tr", type: "leaf", group: "t_m1", title: "transcribe()", w: 0.8, src: "media/speech.py:transcribe", in: ["sound file"], out: ["Reading"] },
      { id: "t_m2", type: "hub", title: "M2 · vision.py", w: 0.75, model: "M2", src: "media/vision.py", in: ["image", "request"], out: ["description or answer"] },
      { id: "t_m2desc", type: "leaf", group: "t_m2", title: "describe()", w: 0.8, src: "media/vision.py:describe", in: ["image", "question", "page language"], out: ["Reading"] },
      { id: "t_m2first", type: "leaf", group: "t_m2", title: "first_sentences()", w: 0.45, src: "media/vision.py:first_sentences", in: ["description"], out: ["its first two sentences"] },
      { id: "t_fus", type: "hub", title: "fusion.py", w: 0.8, src: "fusion.py", in: ["six signals per sentence"], out: ["calibrated risk"] },
      { id: "t_fens", type: "leaf", group: "t_fus", title: "EnsembleModel", w: 0.8, src: "fusion.py:EnsembleModel", in: ["features with p3_risk and p4_risk"], out: ["risk"] },
    ],
    flow: [
      ["t0", "t_p1"], ["t0", "t_p2"], ["t0", "t_p3"], ["t0", "t_p4"], ["t0", "t_p6"], ["t0", "t_p7"], ["t0", "t_m1"], ["t0", "t_m2"],
      ["t_p1", "t_p2"], ["t_p4", "t_p7"], ["t_p3", "t_fus"], ["t_p4", "t_fus"], ["t_fus", "t_p7"],
      ["t_p3sig", "t_fens"], ["t_p4tok", "t_fens"],
    ],
  },

  // The map that explains this map: js/arch-graph.js, opened by its corner button (D-257).
  meta: {
    nodes: [
      { id: "x0", type: "root", title: "makeGraph()", w: 1, src: "js/arch-graph.js:makeGraph", in: ["parts", "nodes", "flow"], out: ["the map"] },
      { id: "x_data", type: "hub", title: "data", w: 0.7, in: ["js/arch-data.js", "js/arch-src.js"], out: ["nodes, links, code"] },
      { id: "x_links", type: "leaf", group: "x_data", title: "buildLinks()", w: 0.5, src: "js/arch-graph.js:buildLinks", in: ["nodes", "flow"], out: ["links"] },
      { id: "x_code", type: "leaf", group: "x_data", title: "codeOf()", w: 0.5, src: "js/arch-graph.js:codeOf", in: ["node"], out: ["real code"] },
      { id: "x_colors", type: "leaf", group: "x_data", title: "colorize()", w: 0.45, src: "js/arch-graph.js:colorize", in: ["code", "language"], out: ["coloured, numbered lines"] },
      { id: "x_sim", type: "hub", title: "layout", w: 0.85, in: ["parts", "modules"], out: ["positions"] },
      { id: "x_tick", type: "leaf", group: "x_sim", title: "layout()", w: 0.85, src: "js/arch-graph.js:layout", in: ["the scene shown"], out: ["positions"] },
      { id: "x_rest", type: "leaf", group: "x_sim", title: "ring()", w: 0.5, src: "js/arch-graph.js:ring", in: ["count", "oval"], out: ["places on the oval"] },
      { id: "x_rad", type: "leaf", group: "x_sim", title: "radius()", w: 0.3, src: "js/arch-graph.js:radius", in: ["node"], out: ["size"] },
      { id: "x_draw", type: "hub", title: "drawing", w: 0.75, in: ["positions", "zoom"], out: ["SVG"] },
      { id: "x_paint", type: "leaf", group: "x_draw", title: "paint()", w: 0.7, src: "js/arch-graph.js:paint", in: ["positions"], out: ["SVG scene"] },
      { id: "x_tags", type: "leaf", group: "x_draw", title: "tags()", w: 0.4, src: "js/arch-graph.js:tags", in: ["nodes with a model"], out: ["gold tags (P1 to P7, M1, M2)"] },
      { id: "x_classes", type: "leaf", group: "x_draw", title: "applyClasses()", w: 0.4, src: "js/arch-graph.js:applyClasses", in: ["hovered or chosen node"], out: ["lit and dimmed nodes"] },
      { id: "x_act", type: "hub", title: "interaction", w: 0.7, in: ["pointer", "keyboard"], out: ["side panel, code window, zoom"] },
      { id: "x_select", type: "leaf", group: "x_act", title: "select()", w: 0.6, src: "js/arch-graph.js:select", in: ["click"], out: ["code window"] },
      { id: "x_hover", type: "leaf", group: "x_act", title: "hover()", w: 0.4, src: "js/arch-graph.js:hover", in: ["pointer"], out: ["side panel"] },
      { id: "x_drag", type: "leaf", group: "x_act", title: "zoomTo()", w: 0.6, src: "js/arch-graph.js:zoomTo", in: ["a part clicked"], out: ["the part, open"] },
      { id: "x_zoom", type: "hub", title: "zoom and meta", w: 0.6, in: ["back", "corner button"], out: ["the whole map, this part"] },
      { id: "x_wheel", type: "leaf", group: "x_zoom", title: "back()", w: 0.5, src: "js/arch-graph.js:back", in: ["the arrow, Escape"], out: ["the whole map"] },
      { id: "x_meta", type: "leaf", group: "x_zoom", title: "openMeta()", w: 0.5, src: "js/arch-graph.js:openMeta", in: ["corner button"], out: ["this part"] },
    ],
    flow: [
      ["x0", "x_data"], ["x0", "x_sim"], ["x0", "x_draw"], ["x0", "x_act"], ["x0", "x_zoom"],
      ["x_data", "x_sim"], ["x_sim", "x_draw"], ["x_act", "x_draw"], ["x_zoom", "x_draw"], ["x_tick", "x_paint"],
    ],
  },
};

// The map's parts (D-257): the Guardian in the centre and six parts around it, in the order an answer passes through
// them, each made of the nodes above by their ids. They are named by what the Guardian does, not by the models that do
// it, so the parts stay when the team's models become one Truth Guardian model: then only the gold tags change.
// `angle` places a part on the upright oval around the Guardian (0 at the right, 90 at the bottom); `skills` names a
// module of the Detection part by the capability it gives (html.ag.skill.<id>); `src`, `in` and `out` are the code that
// runs a part, opened from its centre (D-259). The last part, `meta`, is the map explaining itself, opened from its
// corner button.
window.TG_ARCH_PARTS = [
  { key: "input", angle: -120, src: "language.py:route", in: ["answer", "sources", "question"], out: ["Route"], modules: ["m0", "g_lang", "m_sp", "m_ocr", "m_vis"] },
  { key: "evidence", angle: -60, src: "retrieval.py:retrieve", in: ["BM25 ranks", "embedding ranks"], out: ["evidence indices"], modules: ["g_ret", "a_lib", "a_chunks", "m_ml"] },
  { key: "detect", angle: 0, skills: true, src: "signals.py", in: ["sentences", "evidence"], out: ["per-sentence signals"], modules: ["t_p1", "t_p4", "t_p3", "t_p2", "t_p6", "t_p7", "g_sym", "g_multi", "g_trace", "t0"] },
  { key: "verdict", angle: 60, src: "pipeline.py:analyze", in: ["Sample", "models"], out: ["Report"], modules: ["g_fus", "g_pipe", "g_rep", "g_exp", "g_heal"] },
  { key: "online", angle: 120, src: "rag/free.py:answer_free", in: ["question", "language"], out: ["Answer", "sources"], modules: ["a_free", "a_src", "a_lab", "a_sec", "a_seen"] },
  { key: "answers", angle: 180, src: "rag/answer.py:answer", in: ["question", "history"], out: ["Answer"], modules: ["a0", "a_gen", "a_check", "a_agent"] },
  { key: "meta", hidden: true, src: "js/arch-graph.js:makeGraph", in: ["parts", "nodes", "flow"], out: ["the map"], modules: ["x0", "x_data", "x_sim", "x_draw", "x_act", "x_zoom"] },
];
// The way an answer goes between the parts, drawn as the flow on the map.
window.TG_ARCH_FLOW = [["answers", "input"], ["online", "input"], ["input", "evidence"], ["evidence", "detect"], ["detect", "verdict"]];
