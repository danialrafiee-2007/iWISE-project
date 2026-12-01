"""P5's detection: a large free online model reads the whole agent run (rag/agentjudge.py, D-248).
No test reaches the internet: the service is stood in for, and the switch is off unless a test turns it on."""

import json

import pytest
from fastapi.testclient import TestClient

from truth_guardian.pipeline import make_sample
from truth_guardian.rag import agentjudge
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT
from truth_guardian.web.examples import ExampleStore

STEPS = [
    {"step": 1, "kind": "action", "content": "call search('Marlow library')", "tool": "search", "observation": "The Marlow Public Library opened in 1932."},
    {"step": 2, "kind": "thought", "content": "It was designed by Helen Ward."},
    {"step": 3, "kind": "answer", "content": "The library opened in 1932 and was designed by Helen Ward."},
]


def run(answer="The library opened in 1932 and was designed by Helen Ward.", steps=STEPS):
    return make_sample(answer, [], "When did the Marlow library open, and who designed it?", steps, sample_id="r")


def reply(content, finish="stop"):
    return 200, json.dumps({"choices": [{"message": {"content": content}, "finish_reason": finish}]})


@pytest.fixture
def on(monkeypatch, tmp_path):
    monkeypatch.setenv("TG_AGENT_JUDGE", "1")
    for name in agentjudge.KEY_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(agentjudge, "_cache", {})
    (tmp_path / "free.local.env").write_text("# NVIDIA_API_KEY=commented-out\nNVIDIA_API_KEY=\nNVIDIA_API_KEY_2=nvapi-test\n", encoding="utf-8")
    return tmp_path


def test_the_run_is_written_as_measured():
    text = agentjudge.run_text(run())
    assert text.startswith("Question: When did the Marlow library open")
    assert "\n[Step 1 | action | tool: search]\ncall search('Marlow library')\nObservation: The Marlow Public Library opened in 1932." in text
    assert "\n[Step 3 | answer]\nThe library opened in 1932" in text and "[Final answer]" not in text  # the last step holds it


def test_a_long_run_loses_its_tool_outputs_first():
    steps = [{"step": i, "kind": "action", "content": f"step {i} looks", "observation": "x" * 5000} for i in range(1, 12)]
    text = agentjudge.run_text(run("Done.", steps + [{"step": 12, "kind": "answer", "content": "Done."}]))
    assert len(text) <= agentjudge.MAX_CHARS and "step 11 looks" in text and "x" * 2400 in text and "x" * 2500 not in text  # cut to 2,500


def test_without_a_key_or_with_the_switch_off_nothing_is_sent(monkeypatch, tmp_path):
    never = lambda *a, **k: (_ for _ in ()).throw(AssertionError("sent"))
    assert agentjudge.judge(run(), tmp_path, never).state == "off"  # the tests' own switch (conftest)
    monkeypatch.setenv("TG_AGENT_JUDGE", "1")
    for name in agentjudge.KEY_NAMES:
        monkeypatch.delenv(name, raising=False)
    found = agentjudge.judge(run(), tmp_path, never)
    assert found.state == "no_key" and "NVIDIA_API_KEY" in found.detail and found.probability is None


def test_the_readers_answer_comes_back_and_is_kept(on):
    sent = []

    def fetch(url, data=None, headers=None, timeout=None):
        sent.append((url, data, headers))
        return reply('<think>step 2 names an architect no tool gave</think>{"probability": 85, "first_wrong_step": "2", "reason": "Step 2 invents the architect."}')

    found = agentjudge.judge(run(), on, fetch)
    assert found.state == "answered" and found.probability == 0.85 and found.went_wrong and found.first_wrong_step == 2
    assert found.reason == "Step 2 invents the architect." and found.measured["auroc"] == 0.721
    url, body, headers = sent[0]
    assert url == agentjudge.URL and headers == {"Authorization": "Bearer nvapi-test"} and body["temperature"] == 0
    assert body["model"] == agentjudge.MODEL and "[Step 2 | thought]\nIt was designed by Helen Ward." in body["messages"][1]["content"]
    assert agentjudge.judge(run(), on, fetch) == found and len(sent) == 1  # asked once


def test_thinking_that_runs_out_is_given_more_room(on):
    budgets = []

    def fetch(url, data=None, headers=None, timeout=None):
        budgets.append(data["max_tokens"])
        return reply("", "length") if len(budgets) == 1 else reply('{"probability": 10, "first_wrong_step": null, "reason": "All steps follow the tool output."}')

    found = agentjudge.judge(run(), on, fetch)
    assert budgets == list(agentjudge.THINKING) and found.state == "answered" and found.went_wrong is False and found.first_wrong_step is None


def test_a_refusal_or_no_connection_leaves_the_tracer_alone(on):
    found = agentjudge.judge(run(), on, lambda *a, **k: (429, "Too Many Requests"))
    assert found.state == "failed" and found.detail == "NVIDIA answered 429" and found.probability is None
    found = agentjudge.judge(run(), on, lambda *a, **k: (0, "URLError: no route"))
    assert found.state == "failed" and found.detail.startswith("no connection")
    assert agentjudge._cache == {}  # a failure is asked again next time


class Idle:
    """No engine is needed: the reader does not check, it reads."""

    state, version, error = "loading", None, None


def test_the_api_answers_with_the_readers_word():
    with TestClient(create_app(Idle(), ExampleStore(ROOT), load=False)) as client:
        steps = [{k: v for k, v in s.items() if k != "tool"} for s in STEPS]  # the page sends no tool names
        found = client.post("/api/agent/judge", json={"question": "When?", "steps": steps}).json()
        assert found["state"] == "off" and found["measured"]["runs"] == 231
        assert client.post("/api/agent/judge", json={"steps": []}).status_code == 422
