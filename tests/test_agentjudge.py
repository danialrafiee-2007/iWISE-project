"""P5's detection, offline: a large open model on this computer reads the whole agent run (rag/agentjudge.py, D-273).
No test starts the 13 GB model: the server is stood in for, and the switch is off unless a test turns it on."""

import json
import math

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


def reply(yes, no, tokens=180, others=(("The", -6.0),)):
    """llama-server's answer: the first token's 20 most likely tokens with their log-probabilities."""
    top = [{"token": "Yes", "logprob": math.log(yes)}, {"token": "No", "logprob": math.log(no)}] + [{"token": t, "logprob": p} for t, p in others]
    return {"choices": [{"message": {"content": "Yes" if yes >= no else "No"}, "logprobs": {"content": [{"top_logprobs": top}]}}],
            "usage": {"prompt_tokens": tokens}}


@pytest.fixture
def on(monkeypatch, tmp_path):
    """The switch on and a model file in a project folder of the test's own."""
    monkeypatch.setenv("TG_AGENT_JUDGE", "1")
    monkeypatch.delenv("TG_AGENT_JUDGE_MODEL", raising=False)
    monkeypatch.setattr(agentjudge, "_cache", {})
    folder = tmp_path / agentjudge.MODEL_DIR
    folder.mkdir(parents=True)
    (folder / "Qwen_Qwen3.6-35B-A3B-IQ2_M.gguf").write_bytes(b"GGUF")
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


def test_off_or_without_the_model_nothing_is_started(monkeypatch, tmp_path):
    never = lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked"))
    assert agentjudge.judge(run(), tmp_path, never).state == "off"  # the tests' own switch (conftest)
    monkeypatch.setenv("TG_AGENT_JUDGE", "1")
    monkeypatch.delenv("TG_AGENT_JUDGE_MODEL", raising=False)
    found = agentjudge.judge(run(), tmp_path, never)
    assert found.state == "no_model" and "p5-agent-judge" in found.detail and "hf_download.py --p5-judge" in found.detail
    assert found.probability is None


def test_the_question_is_the_measured_one_and_the_answer_is_kept(on):
    sent = []

    def post(body, model):
        sent.append((body, model))
        return reply(0.8, 0.2, tokens=212)

    found = agentjudge.judge(run(), on, post)
    assert found.state == "answered" and found.probability == 0.8 and found.went_wrong and found.tokens == 212
    assert found.first_wrong_step is None and found.reason == "" and found.measured["auroc"] == 0.647
    body, model = sent[0]
    assert model.name == "Qwen_Qwen3.6-35B-A3B-IQ2_M.gguf"
    assert body["max_tokens"] == 1 and body["temperature"] == 0 and body["logprobs"] and body["top_logprobs"] == 20
    assert body["chat_template_kwargs"] == {"enable_thinking": False}  # thinking off, as measured
    prompt = body["messages"][0]["content"]
    assert prompt.startswith("Below is the full trajectory of an AI agent") and prompt.endswith("Answer with one word: Yes or No.")
    assert "[Step 2 | thought]\nIt was designed by Helen Ward." in prompt
    again = agentjudge.judge(run(), on, post)
    assert again.probability == found.probability and len(sent) == 2  # asked again, read again (D-353)


def test_the_line_is_yes_more_likely_than_no(on):
    found = agentjudge.judge(run(), on, lambda body, model: reply(0.3, 0.6))
    assert found.state == "answered" and found.probability == pytest.approx(1 / 3, abs=1e-4) and found.went_wrong is False
    agentjudge._cache.clear()
    found = agentjudge.judge(run(), on, lambda body, model: reply(0.5, 0.5))
    assert found.probability == 0.5 and found.went_wrong  # at the line counts as wrong (0.5 or more)


def test_a_reply_without_yes_or_no_or_a_dead_server_leaves_the_tracer_alone(on):
    found = agentjudge.judge(run(), on, lambda body, model: {"choices": [{"logprobs": {"content": [{"top_logprobs": [{"token": "I", "logprob": -0.1}]}]}}]})
    assert found.state == "failed" and "neither Yes nor No" in found.detail and found.probability is None
    found = agentjudge.judge(run(), on, lambda body, model: (_ for _ in ()).throw(RuntimeError("llama-server stopped while loading the judge (code 1)")))
    assert found.state == "failed" and found.detail.startswith("llama-server stopped")
    assert agentjudge._cache == {}  # a failure is read again next time


def test_the_server_is_local_and_frugal():
    command = agentjudge.JudgeServer().command(agentjudge.MODEL_DIR / "judge.gguf")
    assert command[command.index("--host") + 1] == "127.0.0.1"  # nothing leaves this computer
    assert command[command.index("--cache-ram") + 1] == "0" and command[command.index("--n-gpu-layers") + 1] == "0"
    assert "--jinja" in command and command[command.index("--ctx-size") + 1] == str(agentjudge.CTX)


class Idle:
    """No engine is needed: the reader does not check, it reads."""

    state, version, error = "loading", None, None


def test_the_api_answers_with_the_readers_word():
    with TestClient(create_app(Idle(), ExampleStore(ROOT), load=False)) as client:
        steps = [{k: v for k, v in s.items() if k != "tool"} for s in STEPS]  # the page sends no tool names
        found = client.post("/api/agent/judge", json={"question": "When?", "steps": steps}).json()
        assert found["state"] == "off" and found["measured"]["runs"] == 231 and found["measured"]["auroc"] == 0.647
        assert client.post("/api/agent/judge", json={"steps": []}).status_code == 422


def test_its_one_run_on_the_locked_agent_test_is_the_report_and_every_answer_carries_it():
    """D-381: TG5 run once on the locked AgentHallu test on Kaggle GPUs; LOCKED is that report, rounded as the site shows
    it, the dev measure run again there came out as MEASURED, and every judgement carries both."""
    report = json.loads((ROOT / "eval" / "results" / "tg5__agenthallu_test.json").read_text(encoding="utf-8"))["report_as_printed"]
    held, at = report["locked"], report["locked"]["at_0_5"]
    locked = agentjudge.LOCKED
    assert (locked["runs"], locked["hallucinated"]) == (held["runs"], held["hallucinated"]) == (462, 303) and held["failed"] == 0
    assert locked["auroc"] == round(held["auroc"], 3) == 0.666 and locked["ci95"] == held["auroc_ci95"]
    assert (locked["caught"], locked["false_alarms"], locked["faithful"]) == (at["caught"], at["false_alarms"], at["of_faithful"])
    assert locked["tracer"] == report["tracer_on_locked"] and locked["line"] == agentjudge.MEASURED["line"]
    assert round(report["dev"]["auroc"], 3) == agentjudge.MEASURED["auroc"] and report["dev"]["at_0_5"]["caught"] == agentjudge.MEASURED["caught"]
    assert agentjudge.RunJudgement(state="off").locked == locked

