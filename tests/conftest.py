# Imported before any test module, so the project picks the model cache (HF_HOME) before a test imports transformers
import truth_guardian  # noqa: F401

import os  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

# Temporary files stay on the project's own drive, in runtime/tmp (git and the package leave it out, D-214), never in the
# system's temp folder: each test's tmp_path, tempfile, and the programs a test starts. Get-Truth-Guardian.bat's tests
# make their test drive there, and the file asks for about 9 GB free on it (D-335).
TMP = Path(__file__).resolve().parents[1] / "runtime" / "tmp"
TMP.mkdir(parents=True, exist_ok=True)
os.environ["TEMP"] = os.environ["TMP"] = str(TMP)
tempfile.tempdir = str(TMP)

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
