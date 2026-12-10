"""The launcher's setup steps, run by cmd.exe itself: a step's name may hold brackets, as three of them do."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BAT = ROOT / "TruthGuardian.bat"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe only")


def _run_step(tmp_path: Path, command: str) -> subprocess.CompletedProcess:
    text = BAT.read_text(encoding="utf-8").replace("\r\n", "\n")
    step = re.search(r"^:step\n.*?^:skip\n", text, flags=re.M | re.S).group(0).removesuffix(":skip\n")
    script = tmp_path / "steps.bat"
    script.write_text(f'@echo off\r\ncall :step 2 "Datasets (checksums verified)" "{command}" || (echo STOPPED & exit /b 1)\r\necho WENT ON\r\nexit /b 0\r\n'
                      + step.replace("\n", "\r\n"), encoding="ascii")
    return subprocess.run(["cmd", "/d", "/c", str(script)], capture_output=True, text=True, timeout=30)


def test_a_step_that_works_goes_on_whatever_its_name(tmp_path):
    done = _run_step(tmp_path, "ver")
    assert done.returncode == 0 and "WENT ON" in done.stdout and "done" in done.stdout and "failed" not in done.stdout


def test_a_step_that_fails_stops_and_says_so(tmp_path):
    done = _run_step(tmp_path, "cmd /c exit 3")
    assert done.returncode == 1 and "STOPPED" in done.stdout and "Step 2 failed" in done.stdout and "(checksums verified)" in done.stdout


def test_every_step_block_is_flat():
    text = BAT.read_text(encoding="utf-8")
    step = re.search(r"^:step\r?\n(.*?)^:skip", text, flags=re.M | re.S).group(1)
    assert "(" not in step.replace("%~2", "")


def test_setup_steps_do_not_need_the_network_for_uv_itself():
    commands = re.findall(r'call :step \d "[^"]*" "([^"]*)"', BAT.read_text(encoding="utf-8"))
    uv = [c for c in commands if c.startswith("uv ")]
    assert len(uv) == 7 and all(c.startswith("uv run --offline ") for c in uv)


def _folder(tmp_path: Path, *, get: bool = True, have: str = "") -> Path:
    """A folder like GitHub's "Download ZIP": the launcher, a stand-in Get-Truth-Guardian.bat, and maybe one more file."""
    folder = tmp_path / "iWISE-project-main"
    folder.mkdir()
    (folder / "TruthGuardian.bat").write_bytes(BAT.read_bytes())
    if get:
        (folder / "Get-Truth-Guardian.bat").write_bytes(b"@echo off\r\necho GET CALLED [%*]\r\nexit /b 0\r\n")
    if have:
        (folder / have).parent.mkdir(parents=True)
        (folder / have).write_text("x", encoding="ascii")
    return folder


def _launch(folder: Path, *args: str, tmp_path: Path) -> subprocess.CompletedProcess:
    # No uv anywhere: a launcher that does not hand over stops at once, saying uv is missing. TG_FOLDER is a name of the
    # test's own, so that the look for an install never finds one really on this computer.
    env = {**os.environ, "PATH": os.path.join(os.environ["SystemRoot"], "System32"), "USERPROFILE": str(tmp_path / "profile"),
           "TEMP": str(tmp_path), "TMP": str(tmp_path), "TG_FOLDER": f"TG-test-{tmp_path.name}"}
    return subprocess.run(["cmd", "/d", "/c", str(folder / "TruthGuardian.bat"), *args], capture_output=True, text=True,
                          input="", env=env, timeout=60)


@pytest.fixture
def installed(tmp_path):
    """A drive of the test's own (subst) where Get-Truth-Guardian.bat has installed the project: its copy of the file (a
    stand-in) at the top of the folder, and the project inside, set up (.venv) or not yet."""
    drive = tmp_path / "drive"
    root = drive / f"TG-test-{tmp_path.name}"
    (root / "TruthGuardian").mkdir(parents=True)
    (root / "Get-Truth-Guardian.bat").write_bytes(b"@echo off\r\necho INSTALLED COPY [%*]\r\nexit /b 0\r\n")
    free = next(letter for letter in "TUVWXYZ" if not os.path.exists(f"{letter}:\\"))
    subprocess.run(["subst", f"{free}:", str(drive)], check=True, capture_output=True)
    yield root / "TruthGuardian"
    subprocess.run(["subst", f"{free}:", "/D"], capture_output=True)


def test_double_clicked_in_the_code_alone_it_hands_over_to_the_download_file(tmp_path):
    done = _launch(_folder(tmp_path), tmp_path=tmp_path)
    assert done.returncode == 0 and "GET CALLED []" in done.stdout and "Download ZIP" in done.stdout


def test_once_installed_the_code_alone_starts_the_installed_copy_with_no_download(tmp_path, installed):
    # The second double-click in the ZIP's folder: no new install, the copy on the drive starts, as the shortcut does it.
    venv = installed / ".venv" / "Scripts"
    venv.mkdir(parents=True)
    (venv / "python.exe").write_text("x", encoding="ascii")
    done = _launch(_folder(tmp_path), tmp_path=tmp_path)
    assert done.returncode == 0 and "INSTALLED COPY [start]" in done.stdout and "GET CALLED" not in done.stdout


def test_an_install_not_finished_yet_is_finished_by_the_download_file(tmp_path, installed):
    done = _launch(_folder(tmp_path), tmp_path=tmp_path)
    assert "GET CALLED []" in done.stdout and "INSTALLED COPY" not in done.stdout


def test_the_code_alone_without_the_download_file_names_where_to_get_it(tmp_path):
    done = _launch(_folder(tmp_path, get=False), tmp_path=tmp_path)
    assert done.returncode == 1 and "releases/latest/download/Get-Truth-Guardian.bat" in done.stdout


@pytest.mark.parametrize("have", [r".venv\Scripts\python.exe", r"models\fusion\LATEST"])
def test_a_folder_set_up_or_holding_the_models_starts_as_before(tmp_path, have):
    done = _launch(_folder(tmp_path, have=have), tmp_path=tmp_path)
    assert "GET CALLED" not in done.stdout and "uv is not installed" in done.stdout


def test_called_with_options_it_never_hands_over(tmp_path):
    # Get-Truth-Guardian.bat calls the launcher with "setup" or "--port": that call must never come back to it.
    folder = _folder(tmp_path)
    for args in (["setup"], ["--port", "8780"], ["check"]):
        done = _launch(folder, *args, tmp_path=tmp_path)
        assert "GET CALLED" not in done.stdout and "uv is not installed" in done.stdout, args


def test_a_setup_with_models_missing_does_not_say_it_is_complete():
    text = BAT.read_text(encoding="utf-8")
    assert text.index("goto setup_partial") < text.index("Setup complete.")
    assert "exit /b 2" in text[text.index(":setup_partial") :]
