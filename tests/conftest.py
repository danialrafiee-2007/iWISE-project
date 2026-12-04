# Imported before any test module, so the project picks the model cache (HF_HOME) before a test imports transformers
import truth_guardian  # noqa: F401

import os  # noqa: E402

# Tests never reach the internet: the free online services' keys in free.local.env are for the app, not for the tests.
# A test that wants a second opinion stands one in itself (rag/second.py, D-200).
os.environ["TG_SECOND_OPINION"] = "0"
os.environ["TG_AGENT_JUDGE"] = "0"  # nor is P5's 13 GB offline reader of an agent run started (rag/agentjudge.py, D-273)
os.environ["TG_ACTIVITY_FILES"] = "0"  # the activity log stays in memory: tests never write to runtime/logs

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _conversation_apart(tmp_path, monkeypatch):
    """Tests never keep a conversation in data/web/memory: the chat's memory (rag/memory.py, D-252) goes to each test's
    own folder, also for an app made on the project's folder."""
    from truth_guardian.rag import memory

    monkeypatch.setattr(memory, "FOLDER", tmp_path / "conversation")
