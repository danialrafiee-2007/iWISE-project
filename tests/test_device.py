"""Check an agent's device fit (web/device.py, media.ONE_MODEL): what this computer has, TG5 by itself on a
strong one and on a button elsewhere, and the writer and TG5 never up together."""

import threading

from fastapi.testclient import TestClient

from truth_guardian import media
from truth_guardian.web import device
from truth_guardian.media import vision
from truth_guardian.rag import agentjudge
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

from test_web_api import FakeEngine


def test_a_strong_computer_has_the_cores_and_the_memory_for_tg5_beside_the_app():
    assert not device.strong(8, 15.7)  # the team's laptop
    assert not device.strong(16, 16) and not device.strong(8, 64)
    assert device.strong(16, 64) and not device.strong(None, None)


def test_tg5s_time_is_scaled_from_the_team_laptop_by_the_cores():
    assert device.estimate_seconds(8) == device.MEASURED["seconds"] == 42
    assert device.estimate_seconds(16) == 21 and device.estimate_seconds(None) == 42


def test_memory_is_read_on_this_computer():
    total, available = device.memory_gb()
    assert total is None or (total > 0 and 0 <= available <= total)


def test_the_api_tells_what_this_computer_has(monkeypatch, tmp_path):
    monkeypatch.setattr(device, "graphics", lambda: ("Some Graphics",))
    monkeypatch.setattr(device, "memory_gb", lambda: (64.0, 40.0))
    monkeypatch.setattr(device.os, "cpu_count", lambda: 16)
    monkeypatch.setattr(agentjudge, "model_file", lambda root: None)
    with TestClient(create_app(FakeEngine(), ExampleStore(ROOT), load=False)) as c:
        got = c.get("/api/device").json()
    assert got["cores"] == 16 and got["ram_gb"] == 64.0 and got["graphics"] == ["Some Graphics"] and got["strong"] is True
    assert got["judge"] == {"present": False, "gb": None, "up": False, "seconds": 21} and got["measured"]["where"] == "the team's laptop"


class Process:
    def __init__(self):
        self.ended = False

    def poll(self):
        return 0 if self.ended else None

    def terminate(self):
        self.ended = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.ended = True


def test_starting_tg5_stops_the_writer_and_starting_the_writer_stops_tg5(monkeypatch, tmp_path):
    writer, judge = vision.VisionServer(port=1), agentjudge.JudgeServer(port=2)
    monkeypatch.setattr(vision, "_server", writer)
    monkeypatch.setattr(agentjudge, "_server", judge)
    monkeypatch.setattr(vision, "model_files", lambda: (tmp_path / "m.gguf", tmp_path / "p.gguf"))
    monkeypatch.setattr(vision, "tie_to_this_process", lambda p: None)
    monkeypatch.setattr(vision.subprocess, "Popen", lambda *a, **k: Process())
    monkeypatch.setattr(agentjudge.subprocess, "Popen", lambda *a, **k: Process())
    monkeypatch.setattr(vision.VisionServer, "healthy", lambda self: True)
    monkeypatch.setattr(agentjudge.JudgeServer, "healthy", lambda self: True)
    monkeypatch.setattr(agentjudge.JudgeServer, "idle_watch", lambda self: None)
    writer.log, judge.log = tmp_path / "writer.log", tmp_path / "judge.log"

    writer.start()
    assert writer.running() and not judge.running()
    judge.start(tmp_path / "judge.gguf")
    assert judge.running() and not writer.running()
    writer.start()
    assert writer.running() and not judge.running()


def test_a_request_to_one_waits_for_the_other_to_finish():
    """Both hold media.ONE_MODEL for a whole request, so a chat answer waits while TG5 reads a run, and the other way round."""
    held, order = threading.Event(), []

    def reader():
        with media.ONE_MODEL:
            held.set()
            order.append("tg5 reads")
            threading.Event().wait(0.2)
            order.append("tg5 done")

    t = threading.Thread(target=reader)
    t.start()
    held.wait(2)
    with media.ONE_MODEL:
        order.append("writer writes")
    t.join()
    assert order == ["tg5 reads", "tg5 done", "writer writes"]
