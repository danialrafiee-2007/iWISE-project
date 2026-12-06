"""What an image shows, from Qwen3-VL-2B (GGUF, Q4_K_M with its Q8_0 vision part) run by llama.cpp's llama-server:
M2, the model trained for Truth Guardian on Kaggle (models/m2, D-234), or the base model when M2's files are not there.

The server is started on demand on 127.0.0.1 only, with the model files from runtime/multimodal and no GPU layers, and is
stopped by stop() (the web app calls it when it shuts down); on Windows it also ends with this process, however that
ends, such as when its window is closed. Images go in the request itself as base64, never as a
public URL. The model is asked to state only what is visible, to keep any text in the image in its own language and to
call unreadable details unclear; its description is an opinion, so a reading from here always goes to review and is
never treated as proof of a claim on its own.
"""

import base64
import io
import json
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from truth_guardian.media import ONE_MODEL, ROOT, llama_server, make_room, one_at_a_time
from truth_guardian.media.contract import Place, Reading, Segment

# M2 (D-234): Qwen3-VL-2B with its language and vision parts trained on Kaggle (LoRA, merged, GGUF Q4_K_M with its vision
# part in Q8_0), in models/m2. The base model it replaced was removed (D-237); without M2's files images are not described.
TRAINED = ROOT / "models" / "m2"
TRAINED_MODEL = "Qwen3VL-2B-Instruct-TG-M2-lm_vision-Q4_K_M.gguf"
TRAINED_PROJECTOR = "mmproj-Qwen3VL-2B-Instruct-TG-M2-lm_vision-Q8_0.gguf"
HOST, PORT, ALIAS = "127.0.0.1", 8081, "tg-vision"
THREADS = 4
START_TIMEOUT = 180
ASK_TIMEOUT = 300
PROMPT = (
    "Describe only what is visible in this image: objects, people, actions, numbers and any written text. "
    "Copy written text exactly, in its original language and script; do not translate it. "
    "If a detail cannot be read or seen clearly, say it is unclear instead of guessing. Do not add anything that is not shown."
)
# The system prompt M2 was trained with, word for word (training/m2-vision/m2_kaggle_train.py); the image comes first in the
# person's message, then the request, if any.
SYSTEM = (
    "You are the image assistant of Truth Guardian. Read the person's request about the image and do exactly what it asks: copy or extract the "
    "text, answer the question, translate what is written, or say whether something is there. With no request, describe and analyse what the "
    "image shows. Say only what is visible: if something cannot be seen or read clearly, or is not in the image, say so instead of guessing. "
    "Copy text from the image exactly, in its own script. Reply in the language of the request unless it asks for another; with no request, "
    "reply in {ui}."
)
NAMES = {"en": "English", "fa": "Persian", "ar": "Arabic", "zh": "Chinese", "fr": "French", "ru": "Russian", "es": "Spanish"}
# A description with no request keeps its first two sentences. M2's own description runs to about 120 words and names
# more objects that are not there toward its end: on its 300 COCO dev images (never trained on) CHAIRi 0.152 and CHAIRs
# 0.280 for the whole description, 0.072 and 0.093 for the first two sentences (the base model: 0.116 and 0.093), while
# it still names 57% of the objects there (the base: 33%). Answers to a request are not cut.
DESCRIPTION_SENTENCES = 2
DESCRIPTION_TOKENS = 200
_SENTENCE_END = re.compile(r"(?<=[.!?؟])\s+|(?<=[。！？])")


def first_sentences(text: str, n: int = DESCRIPTION_SENTENCES) -> str:
    """The first n sentences of text; a last sentence cut off by the token limit is dropped, unless it is the only one."""
    parts = [p.strip() for p in _SENTENCE_END.split(text.strip()) if p.strip()]
    whole = [p for p in parts[:n] if p[-1] in ".!?؟。！？"]
    return "".join(p if p[-1] in "。！？" else p + " " for p in whole).strip() if whole else text.strip()


def trained() -> bool:
    return (TRAINED / TRAINED_MODEL).is_file() and (TRAINED / TRAINED_PROJECTOR).is_file()


def model_files() -> tuple[Path, Path]:
    """M2 and its vision projector."""
    return TRAINED / TRAINED_MODEL, TRAINED / TRAINED_PROJECTOR


KILL_ON_JOB_CLOSE = 0x2000
EXTENDED_LIMIT_INFORMATION = 9
_job = None


def tie_to_this_process(process: subprocess.Popen) -> None:
    """On Windows, puts the process in a job object that ends it when the last handle closes, which is when this process
    ends. Without this, closing the app's window leaves the server running, the model in memory and its port taken."""
    global _job
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class Limits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", Limits), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    if _job is None:
        job = kernel32.CreateJobObjectW(None, None)
        limits = ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
        if job and kernel32.SetInformationJobObject(job, EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)):
            _job = job
    if _job:
        kernel32.AssignProcessToJobObject(_job, int(process._handle))


class VisionServer:
    def __init__(self, port: int = PORT):
        self.port = port
        self.process: subprocess.Popen | None = None
        self.output = None
        self.lock = threading.Lock()
        self.log = ROOT / "runtime" / "logs" / "llama-server.log"

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}"

    def command(self) -> list[str]:
        model, projector = model_files()
        return [
            str(llama_server()), "-m", str(model), "--mmproj", str(projector), "--host", HOST, "--port", str(self.port),
            "--alias", ALIAS, "--ctx-size", "4096", "--threads", str(THREADS), "--n-gpu-layers", "0", "--no-mmproj-offload", "--parallel", "1",
        ]

    def healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=2) as r:
                return r.status == 200 and json.load(r).get("status") == "ok"
        except (OSError, ValueError):
            return False

    def running(self) -> bool:
        return bool(self.process and self.process.poll() is None)

    def start(self) -> None:
        with ONE_MODEL, self.lock:
            if self.process and self.process.poll() is None and self.healthy():
                return
            self.stop()
            make_room("writer")  # TG5's reader is never up beside it (media.ONE_MODEL): its 13 GB go before these 2 GB load
            self.log.parent.mkdir(parents=True, exist_ok=True)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self.output = open(self.log, "ab")
            self.process = subprocess.Popen(self.command(), stdout=self.output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
            tie_to_this_process(self.process)
            deadline = time.monotonic() + START_TIMEOUT
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise RuntimeError(f"llama-server stopped while starting (code {self.process.returncode}); see {self.log}")
                if self.healthy():
                    return
                time.sleep(0.5)
            self.stop()
            raise TimeoutError(f"llama-server was not ready after {START_TIMEOUT} s; see {self.log}")

    def stop(self) -> None:
        process, self.process = self.process, None
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
        if self.output:
            self.output.close()
            self.output = None

    def ask(self, image_png: bytes, prompt: str | None = PROMPT, max_tokens: int = 256, system: str | None = None) -> str:
        """With a system prompt (M2), the person's message is the image and then the request, as M2 was trained;
        without one (the base model), the prompt and then the image."""
        with ONE_MODEL:
            return self._ask(image_png, prompt, max_tokens, system)

    def _ask(self, image_png: bytes, prompt: str | None, max_tokens: int, system: str | None) -> str:
        self.start()
        image = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(image_png).decode()}}
        if system is not None:
            messages = [{"role": "system", "content": system}, {"role": "user", "content": [image, *([{"type": "text", "text": prompt}] if prompt else [])]}]
        else:
            messages = [{"role": "user", "content": [{"type": "text", "text": prompt or PROMPT}, image]}]
        body = {"model": ALIAS, "temperature": 0, "max_tokens": max_tokens, "stream": False, "messages": messages}
        request = urllib.request.Request(f"{self.url}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=ASK_TIMEOUT) as r:
            return json.load(r)["choices"][0]["message"]["content"].strip()


_server = VisionServer()
one_at_a_time("writer", lambda: _server.stop())


def server() -> VisionServer:
    return _server


def reader_name() -> str:
    build = version_file().read_text(encoding="utf-8").split()[0] if version_file().is_file() else "build unknown"
    return f"Qwen3-VL-2B-Instruct trained for Truth Guardian (TG_IMAGE) Q4_K_M + mmproj Q8_0, llama.cpp {build}"


def describe(image_or_path, question: str | None = None, ui: str = "en") -> Reading:
    """What the image shows, as one description segment, or the answer to `question` about it. `ui`: the language of a
    description with no question (M2 answers a question in the question's language)."""
    from PIL import Image

    started = time.perf_counter()
    image = image_or_path if isinstance(image_or_path, Image.Image) else Image.open(image_or_path)
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    system = SYSTEM.format(ui=NAMES.get(ui, "English"))
    if question:
        text = server().ask(buffer.getvalue(), question, system=system)
    else:
        text = first_sentences(server().ask(buffer.getvalue(), None, max_tokens=DESCRIPTION_TOKENS, system=system))
    reading = Reading(kind="image", reader=reader_name(), segments=[Segment(text=text, role="description", place=Place(box=(0, 0, image.width, image.height)))])
    reading.review("an image description is the model's opinion, not proof on its own")
    reading.seconds = round(time.perf_counter() - started, 2)
    return reading


def stop() -> None:
    _server.stop()


def files_present() -> bool:
    model, projector = model_files()
    return llama_server().is_file() and model.is_file() and projector.is_file()


def version_file() -> Path:
    """Written when llama.cpp is unpacked: the release tag and the zip's SHA-256."""
    return llama_server().parent / "VERSION.txt"
