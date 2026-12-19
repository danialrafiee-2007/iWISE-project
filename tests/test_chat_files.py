"""The chat's files, D-472: several files chosen at once are read one after another, for the server reads one image,
recording or scan at a time and refused the others (another media file is being read); and a question asked with files
of which none was added is not sent without them. Runs the page's own js/chat.js in Node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
NODE = shutil.which("node")
LANGS = ["en", "ar", "zh", "fr", "ru", "es", "fa"]


def add(files, fail=()):
    done = subprocess.run([NODE, str(Path(__file__).with_name("chat_page.js")), str(STATIC / "js")],
                          input=json.dumps({"files": files, "fail": list(fail)}), capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(not NODE, reason="Node.js is not installed")
def test_files_chosen_together_are_read_one_after_another():
    names = ["majid_org.jpg", "danial_org.jpg", "Khalilavi_org.jpg", "mojdeh_org.jpg", "sepehr_org.jpg"]
    seen = add(names)
    assert seen["most"] == 1, seen
    assert seen["order"] == names and seen["added"] == names
    assert not any(kind == "bad" for _, kind in seen["notes"]), seen["notes"]


@pytest.mark.skipif(not NODE, reason="Node.js is not installed")
def test_a_file_that_fails_does_not_stop_the_next():
    seen = add(["a.jpg", "b.jpg", "c.jpg"], fail=["b.jpg"])
    assert seen["most"] == 1 and seen["added"] == ["a.jpg", "c.jpg"]
    assert sum(kind == "bad" for _, kind in seen["notes"]) == 1


def test_a_question_whose_files_were_all_refused_is_not_sent_without_them():
    chat = (STATIC / "js" / "chat.js").read_text(encoding="utf-8")
    wait = chat[chat.index("if (uploads.size) {"):chat.index('bubble("user").textContent = question;')]
    assert "added.length" in wait and 'tr("html.chat.noneAdded")' in wait and "input.value = question" in wait
    assert "busy = false" in wait and "send.disabled = false" in wait and "return;" in wait


def test_the_new_words_are_in_the_seven_languages():
    i18n = (STATIC / "js" / "i18n.js").read_text(encoding="utf-8")
    assert i18n.count('"html.chat.noneAdded":') == len(LANGS)
