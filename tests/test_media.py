import base64
import hashlib
import io
import json
import subprocess
import sys
import time
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from truth_guardian.media import contract, multilingual, ocr, speech, status, vision
from truth_guardian.media.evidence import evidence
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

from test_web_api import FakeEngine

have = {row["name"]: row["files_present"] and row["runtime_ready"] for row in status.status()}
needs = lambda name: pytest.mark.skipif(not have.get(name), reason=f"the {name} reader is not installed here")


@pytest.fixture
def client():
    with TestClient(create_app(FakeEngine(), ExampleStore(ROOT), load=False)) as c:
        yield c


def english_page(text: str = "The meeting is in the room of the library at ten") -> Image.Image:
    image = Image.new("RGB", (1300, 160), "white")
    ImageDraw.Draw(image).text((30, 40), text, fill="black", font=ImageFont.truetype("arial.ttf", 54))
    return image


def test_review_reasons_are_kept_once_and_language_codes_map_to_bcp47():
    reading = contract.Reading(kind="image", reader="x")
    reading.review("no text was found")
    reading.review("no text was found")
    assert reading.needs_review and reading.reasons == ["no text was found"]
    assert [contract.bcp47(c) for c in ("fas", "jpn_vert", "chi_sim", "amh", "xyz")] == ["fa", "ja", "zh-Hans", "am", "xyz"]


@needs("ocr")
def test_ocr_tries_only_the_languages_of_the_script_with_the_persons_choice_first():
    assert ocr.candidates("Arabic", [], tall=False) == ["ara", "fas", "urd"]
    assert ocr.candidates("Arabic", ["fas"], tall=False)[0] == "fas"
    assert ocr.candidates("Japanese", [], tall=True) == ["jpn_vert", "jpn"]
    assert ocr.candidates("Ethiopic", [], tall=False) == ["amh", "tir"]
    assert ocr.candidates(None, [], tall=False) == ["eng"]
    assert len(ocr.candidates("Han", ["kor"], tall=True)) <= ocr.MAX_TRIES
    assert ocr.tesseract_codes(["fa", "ja", "zh-Hans", "amh"]) == ["fas", "jpn", "chi_sim", "amh"]


def test_latin_text_is_not_assumed_to_be_english():
    assert ocr.latin_language("Mji mkuu wa Kenya ni Nairobi na ni mji mkubwa wa Afrika")[0] == "swa"
    assert ocr.latin_language("The meeting is in the room of the library")[0] == "eng"
    assert ocr.latin_language("Nairobi Kenya")[0] is None


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_boxes_found_in_a_turned_image_map_back_to_the_original(angle):
    original = Image.new("L", (300, 200), 255)
    ImageDraw.Draw(original).rectangle((40, 30, 119, 69), fill=0)  # x 40, y 30, 80 x 40
    turned = np.array(original.rotate(angle, expand=True)) < 128
    ys, xs = np.nonzero(turned)
    found = (int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))
    assert ocr.unrotate(found, angle, original.size) == (40, 30, 80, 40)


def test_loading_the_multilingual_model_does_not_slow_the_other_models(monkeypatch):
    """D-392: torch's threads are one number for the whole app, so setting them to 4 here held TG7, TG4 and TG3 to half of an
    eight-core processor from the first load on."""
    import torch
    import transformers

    class Model:
        config = type("Config", (), {"id2label": {0: "entailment"}})
        float = eval = lambda self: self

    asked = []
    monkeypatch.setattr(torch, "set_num_threads", asked.append)
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", lambda *a, **k: None)
    monkeypatch.setattr(transformers.AutoModelForSequenceClassification, "from_pretrained", lambda *a, **k: Model())
    monkeypatch.setattr(multilingual, "_nli", None)
    multilingual.nli()
    assert asked == []


def test_a_long_premise_is_read_in_overlapping_windows():
    assert multilingual.windows(list(range(10))) == [list(range(10))]
    chunks = multilingual.windows(list(range(1000)))
    assert all(len(c) <= multilingual.WINDOW for c in chunks) and chunks[-1][-1] == 999
    assert all(a[-1] >= b[0] for a, b in zip(chunks, chunks[1:]))


def test_status_keeps_installed_run_and_evaluated_apart():
    rows = status.status()
    assert [r["name"] for r in rows] == ["speech", "ocr", "vision", "retrieval", "nli"]
    evaluated = set(json.loads(status.EVALUATION.read_text(encoding="utf-8")).get("components", {})) if status.EVALUATION.is_file() else set()
    # D-304: the team's readers' measures (media_tg.json) stand for speech and vision; media_eval.json keeps Tesseract's.
    team = json.loads(status.TEAM.read_text(encoding="utf-8")) if status.TEAM.is_file() else {}
    evaluated |= {name for name, key in (("speech", "speech"), ("vision", "image")) if team.get(key)}
    for row in rows:
        assert {"files_present", "runtime_ready", "run_tested", "quality_evaluated"} <= row.keys()
        # Only what was measured on labelled data counts; the multilingual models are not there.
        assert row["quality_evaluated"] is (row["name"] in evaluated and row["name"] in ("speech", "ocr", "vision"))


def test_media_endpoints_report_status_and_refuse_what_they_cannot_read(client):
    assert len(client.get("/api/media/status").json()["components"]) == 5
    data = base64.b64encode(b"hello").decode()
    assert client.post("/api/media/read", json={"name": "notes.txt", "data": data}).status_code == 422
    assert client.post("/api/media/read", json={"name": "a.png", "data": data, "languages": ["fa; rm -rf"]}).status_code == 422
    assert client.post("/api/media/read", json={"name": "a.png", "data": data, "languages": ["fa", "ja", "am", "en"]}).status_code == 422
    # The type can be overridden (a browser's sound recording comes as .webm), but only for a file type that is read.
    assert client.post("/api/media/read", json={"name": "notes.txt", "data": data, "kind": "audio"}).status_code == 422
    assert client.post("/api/media/read", json={"name": "a.png", "data": data, "question": "x" * 501}).status_code == 422
    assert client.post("/api/media/read", json={"name": "clip.mp4", "data": data}).status_code == 422  # video is not read (D-140)


def test_a_missing_model_is_named_instead_of_blaming_the_file(client, monkeypatch):
    def fails(*args, **kwargs):
        raise RuntimeError("Unable to open file 'model.bin'")

    data = base64.b64encode(b"bytes").decode()
    monkeypatch.setattr(speech, "transcribe", fails)
    monkeypatch.setattr(ocr, "read_text", fails)
    monkeypatch.setattr(speech, "files_present", lambda: False)
    missing = client.post("/api/media/read", json={"name": "a.wav", "data": data})
    assert missing.status_code == 503 and "speech model" in missing.json()["detail"]
    monkeypatch.setattr(speech, "files_present", lambda: True)
    assert client.post("/api/media/read", json={"name": "a.wav", "data": data}).status_code == 422
    monkeypatch.setattr(ocr, "files_present", lambda: False)
    missing = client.post("/api/media/read", json={"name": "a.png", "data": data})
    assert missing.status_code == 503 and "text reader" in missing.json()["detail"]
    monkeypatch.setattr(ocr, "files_present", lambda: True)
    monkeypatch.setattr(vision, "files_present", lambda: False)
    assert client.post("/api/media/read", json={"name": "a.png", "data": data}).status_code == 422
    missing = client.post("/api/media/read", json={"name": "a.png", "data": data, "describe": True})
    assert missing.status_code == 503 and "image model" in missing.json()["detail"]


def test_a_server_that_stopped_answering_is_replaced_not_left_running(tmp_path, monkeypatch):
    class Running:
        returncode, stopped = None, False

        def poll(self):
            return 1 if self.stopped else None

        def terminate(self):
            self.stopped = True

        def wait(self, timeout=None):
            return 0

    server, old, new = vision.VisionServer(), Running(), Running()
    server.log, server.process = tmp_path / "server.log", old
    answers = iter([False, True])
    monkeypatch.setattr(server, "healthy", lambda: next(answers))
    monkeypatch.setattr(vision.subprocess, "Popen", lambda *args, **kwargs: new)
    monkeypatch.setattr(vision, "tie_to_this_process", lambda process: None)
    server.start()
    assert old.stopped and server.process is new
    server.stop()


def test_m2_gets_its_trained_prompt_the_image_first_and_a_description_keeps_two_sentences(monkeypatch):
    sent = []

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=None):
        sent.append(json.loads(request.data))
        return Answer(json.dumps({"choices": [{"message": {"content": "A man rides a wave. He wears a black suit. A pier is behind him. A boat"}}]}).encode())

    monkeypatch.setattr(vision, "trained", lambda: True)
    monkeypatch.setattr(vision.VisionServer, "start", lambda self: None)
    monkeypatch.setattr(vision.urllib.request, "urlopen", fake_urlopen)
    image = Image.new("RGB", (64, 48), "white")
    described = vision.describe(image, ui="fa")
    assert described.text == "A man rides a wave. He wears a black suit."
    system, person = sent[0]["messages"]
    assert system == {"role": "system", "content": vision.SYSTEM.format(ui="Persian")}
    assert [part["type"] for part in person["content"]] == ["image_url"] and sent[0]["max_tokens"] == vision.DESCRIPTION_TOKENS
    answered = vision.describe(image, "What is written on the sign?")
    assert answered.text.endswith("A boat"), "an answer to a request is not cut"
    assert [part["type"] for part in sent[1]["messages"][1]["content"]] == ["image_url", "text"]
    assert sent[1]["messages"][1]["content"][1]["text"] == "What is written on the sign?" and answered.needs_review
    assert vision.first_sentences("一个人在冲浪。他穿着黑色衣服。天空") == "一个人在冲浪。他穿着黑色衣服。"
    assert vision.first_sentences("No sentence ends here") == "No sentence ends here"


@pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows only")
def test_the_image_server_ends_with_the_process_that_started_it():
    parent = (
        "import subprocess\nfrom truth_guardian.media import vision\n"
        "process = subprocess.Popen(['ping', '-n', '120', '127.0.0.1'], stdout=subprocess.DEVNULL)\n"
        "vision.tie_to_this_process(process)\nprint(process.pid, flush=True)\n"
    )
    pid = subprocess.run([sys.executable, "-c", parent], capture_output=True, text=True, timeout=120).stdout.split()[-1]
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            running = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
            if pid not in running:
                return
            time.sleep(0.5)
        pytest.fail(f"process {pid} outlived the process that started it")
    finally:
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)


def test_evidence_keeps_the_words_read_one_per_line_with_their_segments():
    reading = contract.Reading(kind="image", reader="t", language="en", segments=[
        contract.Segment(text="The camp was  liberated\nin April 1945.", role="ocr", place=contract.Place(box=(1, 2, 3, 4))),
        contract.Segment(text="A red circle on white.", role="description"),
        contract.Segment(text="  ", role="ocr"),
        contract.Segment(text="Anne Frank died in 1945.", role="ocr", place=contract.Place(box=(5, 6, 7, 8))),
    ])
    reading.review("an image description is the model's opinion, not proof on its own")
    reading.review("the text is hard to read (mean confidence 0.45)")
    found = evidence(reading, b"x", max_chars=1000, max_parts=10)
    # The image model's description is not evidence, and a segment's own line breaks do not split it.
    assert found.parts == ["The camp was liberated in April 1945.\nAnne Frank died in 1945."]
    assert found.lines == [0, 3] and found.checkable and found.why_not is None
    assert found.concerns == ["the text is hard to read (mean confidence 0.45)"]
    assert found.sha256 == hashlib.sha256(b"x").hexdigest()


def test_evidence_in_a_language_no_check_reads_or_an_unknown_one_is_not_checked():
    said = contract.Segment(text="جلسه ساعت ده است", role="transcript")
    assert evidence(contract.Reading(kind="audio", reader="t", language="fa", segments=[said]), b"", 100, 10).why_not == "language"
    assert evidence(contract.Reading(kind="audio", reader="t", segments=[said]), b"", 100, 10).why_not == "unknown_language"
    assert evidence(contract.Reading(kind="audio", reader="t", language="en"), b"", 100, 10).why_not == "empty"
    written = contract.Segment(text="博物馆于1950年开放", role="ocr")
    assert evidence(contract.Reading(kind="image", reader="t", language="zh-Hans", segments=[written]), b"", 100, 10).checkable


def test_long_evidence_is_split_into_sources_the_check_accepts():
    segments = [contract.Segment(text=f"line {i} " + "x" * 40, role="transcript") for i in range(10)]
    found = evidence(contract.Reading(kind="audio", reader="t", language="en", segments=segments), b"", max_chars=100, max_parts=3)
    assert len(found.parts) == 3 and all(len(p) <= 100 for p in found.parts)
    assert len("\n".join(found.parts).split("\n")) == len(found.lines) == 6
    assert found.lines == list(range(6))


def test_the_script_of_the_letters_read_is_told_by_their_unicode_names():
    assert ocr.written_script("FIRST SLIDE ONE") == "Latin"
    assert ocr.written_script("שלום עולם") == "Hebrew"
    assert ocr.written_script("سلام دنیا") == "Arabic"
    assert ocr.written_script("カタカナとひらがな") == "Japanese"
    assert ocr.written_script("12 / 34") is None


@needs("ocr")
def test_capital_latin_on_a_frame_is_not_read_as_another_script():
    # Hebrew, Devanagari, Hangul, Arabic and Thai script models read these words as well as the Latin one does.
    image = Image.new("RGB", (960, 540), "white")
    ImageDraw.Draw(image).text((120, 230), "FIRST SLIDE ONE", fill="black", font=ImageFont.truetype("arial.ttf", 64))
    assert ocr.read_text(image).text == "FIRST SLIDE ONE"


@needs("ocr")
def test_ocr_reads_an_english_page_and_names_its_language():
    reading = ocr.read_text(english_page())
    assert "meeting" in reading.text.lower() and "library" in reading.text.lower()
    assert reading.language == "en" and reading.segments[0].script == "Latin"
    box = reading.segments[0].place.box
    assert box and box[0] >= 0 and box[0] + box[2] <= 1300


@needs("ocr")
def test_reading_an_image_through_the_api(client):
    buffer = io.BytesIO()
    english_page().save(buffer, format="PNG")
    response = client.post("/api/media/read", json={"name": "page.png", "data": base64.b64encode(buffer.getvalue()).decode()})
    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "image" and "library" in " ".join(s["text"] for s in body["reading"]["segments"]).lower()
    # What the claim check gets from it: the words read, checkable since they are English.
    assert body["evidence"]["checkable"] and "library" in body["evidence"]["parts"][0].lower()


@needs("speech")
def test_silence_is_not_turned_into_words(tmp_path):
    from truth_guardian.media import speech

    path = tmp_path / "quiet.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16_000)
        w.writeframes((np.random.default_rng(1).integers(-5, 6, 16_000 * 3)).astype("<i2").tobytes())
    reading = speech.transcribe(path)
    assert reading.segments == [] and reading.needs_review and "no speech was found" in reading.reasons


@needs("nli")
def test_multilingual_nli_reads_its_labels_by_name():
    judged = multilingual.judge("会議は午前十時に始まります。", "会議は正午に始まります。")
    assert judged["label"] == "contradiction"
    assert {"entailment", "neutral", "contradiction"} <= judged.keys()
