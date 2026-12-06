"""Local readers for sound and images (D-125), the project's own additions to the challenge's text (video was dropped, D-140).

Each reader turns a file into text segments with where they came from (a box in the image, a time range in the sound),
the language and script it found and how sure it is, in one contract (contract.py), so the text checks can use them as
evidence later. Nothing here reaches the network: the models sit in runtime/multimodal (TG_MEDIA_MODELS overrides the
folder) and the one program they need, llama.cpp's server for the image model, in runtime/tools (TG_LLAMA_SERVER).

  speech.py        M1, Whisper large-v3-turbo trained by the team (faster-whisper, CTranslate2 int8): speech to text with
                   word times, per-segment language
  ocr.py           Tesseract 5 (tesserocr) with tessdata_fast: text in images, script first, then likely languages
  vision.py        M2, Qwen3-VL-2B trained by the team (GGUF) through llama-server: what an image shows, never proof on its own
  multilingual.py  multilingual E5 (retrieval) and mDeBERTa NLI, not yet part of the fusion model
  status.py        what is installed, what has run, what has been evaluated, kept apart
"""

import os
import threading
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# One large llama.cpp model at a time: the writer (TG_IMAGE's model, about 2 GB, vision.py) and TG5's reader (13 GB, in
# the app's agent page) never run together. Each request to either holds this lock, and each, before it starts its own
# server, stops the others (make_room; Check an agent's device fit, the owner's word 2026-12-06). Reentrant, since a
# request starts its server while holding it.
ONE_MODEL = threading.RLock()
_servers: dict[str, Callable[[], None]] = {}


def one_at_a_time(name: str, stop: Callable[[], None]) -> None:
    """A large model's server, named, with what stops it when another one starts."""
    _servers[name] = stop


def make_room(name: str) -> None:
    """Every other large model's server stopped before `name` starts its own (called with ONE_MODEL held)."""
    for other, stop in list(_servers.items()):
        if other != name:
            stop()


def models_dir() -> Path:
    return Path(os.environ.get("TG_MEDIA_MODELS") or ROOT / "runtime" / "multimodal")


def llama_server() -> Path:
    return Path(os.environ.get("TG_LLAMA_SERVER") or ROOT / "runtime" / "tools" / "llama.cpp" / "llama-server.exe")
