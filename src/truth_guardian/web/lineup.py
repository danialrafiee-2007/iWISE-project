"""The models the app runs, in one list, so the console names each one and shows it loading (D-236).

TruthGuardian.bat lists them when it checks this computer (--check), and again while the app loads them: one line per
model with its version and the seconds it took. The Guardian's models (the English check, Persian and the other
languages) load before the Guardian is ready; the readers of sound and images load right after, so the page works
sooner and a first file does not wait for its reader. A model replaced by a newer one (later, from the project's
Hugging Face repository) shows its new version on its line with no other change.

Nothing here touches the network: Hugging Face models are looked up in the local cache only.
"""

import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from truth_guardian import detector, errortype, models, persian, shortanswer, signals
from truth_guardian.media import multilingual, status

SETUP = "run TruthGuardian.bat setup once with internet"


class Part(NamedTuple):
    name: str
    present: bool
    required: bool
    hint: str
    load: Callable[[], object]
    version: Callable[[], str | None]
    reader: bool = False  # a reader of sound or images, loaded after the Guardian is ready


def cached(repo: str, revision: str | None = None) -> bool:
    """A snapshot folder appears with its first file, so an interrupted download only counts once it has its config and weights."""
    from huggingface_hub import snapshot_download

    try:
        folder = Path(snapshot_download(repo, revision=revision, local_files_only=True))
    except Exception:
        return False
    return (folder / "config.json").exists() and (any(folder.glob("*.safetensors")) or any(folder.glob("*.bin")))


def _revision(repo: str) -> Callable[[], str]:
    return lambda: f"rev {models.REVISIONS[repo][:7]}"


def _nothing() -> None:
    return None


def parts() -> list[Part]:
    """Every model the app loads, the Guardian's first, in the order they load."""
    onnx = models.HHEM_ONNX.exists() and models.HHEM_ONNX.with_suffix(".json").exists() and models.HHEM_TOKENIZER.exists()
    hhem = onnx or (cached(models.HHEM_MODEL, models.HHEM_REVISION) and cached("google/flan-t5-base"))
    modern = detector.active_path().name == "modernbert"
    readers = {row["name"]: row for row in status.status()}

    def reader(name: str) -> bool:
        return name in readers and readers[name]["files_present"] and readers[name]["runtime_ready"]

    found = [
        Part("sentence encoder (all-MiniLM-L6-v2)", cached(models.EMBEDDING_MODEL, models.REVISIONS[models.EMBEDDING_MODEL]), True, SETUP,
             models._embedder, _revision(models.EMBEDDING_MODEL)),
        Part("NLI model (nli-deberta-v3-base)", cached(models.NLI_MODEL, models.REVISIONS[models.NLI_MODEL]), True, SETUP,
             lambda: models._nli(models.NLI_MODEL), _revision(models.NLI_MODEL)),  # the key nli_probabilities uses
        Part("HHEM consistency model" + (" (fast ONNX)" if onnx else ""), hhem, True, SETUP,
             models._hhem_onnx if onnx else models._hhem, lambda: f"rev {models.HHEM_REVISION[:7]}"),
        Part("spaCy English model (en_core_web_sm)", importlib.util.find_spec("en_core_web_sm") is not None, True, SETUP,
             _spacy, lambda: None),
        Part("TG1 exact-word detector (ModernBERT, trained on Kaggle)" if modern else "TG_WORDS_LITE exact-word detector (MiniLM, used when TG1 is missing)",
             detector.available(), False,
             "copy models/detector from the ready-made package (without it flagged claims mark the whole sentence)",
             detector.shipped, lambda: f"sha {detector.fingerprint()}"),
        Part("TG3 consistency model (TG_FUSION's fifth signal)", models.p3_available(), False,
             "copy models/p3 from the ready-made package (without it the app uses TG_FUSION before TG3, with lower accuracy)",
             models._p3, lambda: signals.P3_VERSION),
        Part("TG4 long-context detector (the sixth signal and the suspect words)", models.p4_available(), False,
             "copy models/p4 from the ready-made package (without it the app uses TG_FUSION before TG4, with lower accuracy)",
             models._p4, lambda: signals.P4_VERSION),
        Part("TG6 short-answer check (a question and an answer of a few words)", shortanswer.available(), False,
             "copy models/p6 from the ready-made package (without it short answers are read by TG_FUSION only)",
             shortanswer._model, shortanswer.version),
        Part("TG7 kind-of-error check (conflict or baseless)", errortype.available(), False,
             "copy models/p7 from the ready-made package (without it the kind of error comes from the rules)",
             errortype._model, errortype.version),
        Part("TG2 Persian check (detector trained for Persian)", persian.available(), False,
             "copy models/detector/persian from the ready-made package (without it Persian answers are not checked)",
             persian._model, persian.version),
        Part("other languages: retrieval (multilingual-e5-small)", status.files_present([multilingual.E5]), False,
             f"{SETUP} (without it answers in other languages are not checked)", multilingual.e5, lambda: None),
        Part("other languages: entailment (mDeBERTa-v3-base-mnli-xnli)", status.files_present([multilingual.NLI]), False,
             f"{SETUP} (without it answers in other languages are not checked)", multilingual.nli, lambda: None),
    ]
    if sys.platform == "win32":  # setup fetches the readers of sound and images on Windows only
        from truth_guardian.media import ocr, speech, vision

        found += [
            Part(f"sound reader: {readers['speech']['model']}", reader("speech"), False,
                 "copy models/m1 from the ready-made package (without it sound files cannot be read)",
                 speech.model, lambda: None, True),
            Part(f"text in images: {readers['ocr']['model']}", reader("ocr"), False, f"{SETUP} (without it images cannot be read)",
                 _nothing, lambda: ocr.reader_name().split(" (")[0], True),
            Part(f"image model: {readers['vision']['model']}", reader("vision"), False,
                 f"copy models/m2 from the ready-made package; llama.cpp comes with {SETUP.removeprefix('run ')} (without them the app cannot say what an image shows)",
                 lambda: vision.server().start(), lambda: "llama.cpp " + vision.reader_name().rsplit("llama.cpp ", 1)[-1], True),
        ]
    return found


def _spacy() -> None:
    from truth_guardian import claims, shifts, symbolic, text

    text._nlp(), claims._parser(), shifts._parser(), symbolic._ner()
