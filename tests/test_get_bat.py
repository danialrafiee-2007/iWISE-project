"""Get-Truth-Guardian.bat (D-213, D-372): the one file a judge downloads to fetch the project, set it up and run it.

Since D-372 the code comes from GitHub and everything else (the models, the encyclopedia, kiwix-serve, llama.cpp, the
helper models, the site's own record) from the public Hugging Face repo at one pinned revision, each file checked
against the repo's manifest.json; the online helpers' keys come with the code, locked (deploy/api-keys.enc)."""

import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import urllib.parse
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BAT = ROOT / "Get-Truth-Guardian.bat"
TEXT = BAT.read_text(encoding="ascii")


def test_the_download_file_asks_for_a_drive_and_makes_its_folder_there():
    assert 'set "FOLDER=iWISE_Truth Guardian"' in TEXT
    assert 'set /p "DRIVE=' in TEXT and r'set "ROOT=%DRIVE%:\%FOLDER%"' in TEXT
    assert re.search(r'set "NEED_GB=\d+"', TEXT) and "not enough room" in TEXT


def test_the_code_comes_from_github_and_the_rest_from_hugging_face_at_one_revision():
    assert 'set "REPO=danialrafiee-2007/iWISE-project"' in TEXT and "https://github.com/%REPO%/archive/%REF%.zip" in TEXT
    assert 'set "HF_REPO=Majid1511360/truth-guardian-models"' in TEXT
    assert re.search(r'set "HF_REV=[0-9a-f]{40}"', TEXT)  # a revision, never a branch that moves
    assert "/manifest.json" in TEXT and "Get-FileHash -Algorithm SHA256" in TEXT and "-C -" in TEXT
    assert re.search(r'set "UV_SHA256=[0-9a-f]{64}"', TEXT)  # uv's own build, checked
    assert r'call "%APP%\TruthGuardian.bat" setup' in TEXT


def test_the_keys_travel_locked_and_only_the_apps_own():
    """D-372: deploy/api-keys.enc holds no key in the clear; the .bat holds the key that opens it."""
    assert re.search(r'set "KEYS_PASS=[0-9a-f]{64}"', TEXT) and r'set "KEYS_FILE=deploy\api-keys.enc"' in TEXT
    locked = ROOT / "deploy" / "api-keys.enc"
    if not locked.exists():
        pytest.skip("no locked keys file here")
    raw = locked.read_text(encoding="ascii").strip()
    assert raw.startswith("VEdLM")  # base64 of the TGK1 mark, then only the lock's bytes
    assert "API_KEY" not in raw and "hf_" not in raw


def test_it_installs_nothing_and_keeps_windows_line_endings():
    raw = BAT.read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n")  # cmd misreads a batch file with bare line feeds
    assert not raw.startswith(b"\xef\xbb\xbf")  # a byte-order mark would break "@echo off"
    text = raw.decode("utf-8").lower()
    for forbidden in ("runas", "reg add", "setx", "msiexec", "winget", "choco "):
        assert forbidden not in text, forbidden


def test_the_repository_keeps_every_batch_file_with_crlf_line_ends():
    """D-215: git keeps .bat files byte for byte, so the copy on the code page and in a ZIP of the repository is the
    same as the Release's; stored with LF, cmd misreads a batch file that holds Persian text."""
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "*.bat -text" in attributes and "*.bat text eol=crlf" not in attributes
    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("no git repository here")
    names = subprocess.run(["git", "-C", str(ROOT), "ls-files", "*.bat"], capture_output=True, text=True, check=True).stdout.split()
    assert "Get-Truth-Guardian.bat" in names
    # D-221: three batch files, each with its own job: the judges' download, the app's launcher, the package's starter.
    assert sorted(names) == ["Get-Truth-Guardian.bat", "TruthGuardian.bat", "deploy/portable/Start-Truth-Guardian.bat"]
    for name in names:
        stored = subprocess.run(["git", "-C", str(ROOT), "show", f":{name}"], capture_output=True, check=True).stdout
        assert stored.count(b"\r\n") == stored.count(b"\n") > 0, name


def test_its_messages_are_in_english_only():
    """D-217: the console of Windows 10 draws Persian letters as empty boxes."""
    assert BAT.read_bytes().isascii()


# ---- the whole file at work, against a small project and a small Hugging Face repo on this computer ----

windows = pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe only")
FOLDER = "iWISE_Truth Guardian"
OFFLINE = "http://127.0.0.1:9"  # nothing listens there: no internet
KEYS = b"GROQ_API_KEY=test-groq\nTAVILY_API_KEY=test-tavily\n"
FILES = {  # the small Hugging Face repo: a model, a path with a space, and the site's own record
    "models/fusion/model.joblib": b"model " * 300,
    "runtime/encyclopedia/a zim file.zim": b"zim " * 500,
    "data/web/memory/memory.sqlite": b"record " * 50,
}
RUN = "$t=[IO.File]::ReadAllText($env:SELF); $a=$t.IndexOf('#'+'KEYS:'); $b=$t.IndexOf('#'+'PS1:'); & ([ScriptBlock]::Create($t.Substring($a+6, $b-$a-6)))"


def lock(folder: Path) -> None:
    """The keys locked into folder/deploy/api-keys.enc by the .bat's own lock, as scripts/make_api_keys.py does."""
    (folder / "deploy").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SELF=str(BAT), APP=str(folder), TG_KEYS_MODE="lock", KEYS_FILE=r"deploy\api-keys.enc",
               KEYS_PASS=re.search(r'set "KEYS_PASS=([0-9a-f]{64})"', TEXT).group(1))
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", RUN], input=KEYS, env=env,
                   check=True, capture_output=True)


@pytest.fixture
def drive(tmp_path):
    """A drive letter of the test's own (subst), so that the folder at the top of a drive stays inside the test."""
    folder = tmp_path / "drive"
    folder.mkdir()
    free = next(letter for letter in "TUVWXYZ" if not os.path.exists(f"{letter}:\\"))
    subprocess.run(["subst", f"{free}:", str(folder)], check=True, capture_output=True)
    yield free
    subprocess.run(["subst", f"{free}:", "/D"], capture_output=True)


@pytest.fixture
def source(tmp_path):
    """The code as GitHub's archive gives it: one folder in a ZIP. Its TruthGuardian.bat only says how it was called;
    a stand-in uv is already in runtime, so nothing is fetched from GitHub's releases."""
    top = tmp_path / "source" / "iWISE-project-main"
    (top / "src").mkdir(parents=True)
    (top / "src" / "app.py").write_text("print('app')\n", encoding="ascii")
    (top / "TruthGuardian.bat").write_bytes(b"@echo off\r\necho STARTED %*\r\nexit /b 0\r\n")
    (top / "runtime" / "uv").mkdir(parents=True)
    (top / "runtime" / "uv" / "uv.exe").write_bytes(b"uv")
    lock(top)
    archive = tmp_path / "source.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for path in top.rglob("*"):
            z.write(path, path.relative_to(top.parent).as_posix())
    return archive


def serve(folder: Path):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def hub(tmp_path):
    """A small Hugging Face repo served on this computer: its files and its manifest.json, as the real one is laid out."""
    folder = tmp_path / "hub"
    rows = []
    for path, data in FILES.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)
        rows.append({"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "part": "test"})
    (folder / "manifest.json").write_text(json.dumps({"files": rows}), encoding="utf-8")
    server = serve(folder)
    yield f"http://127.0.0.1:{server.server_address[1]}", folder
    server.shutdown()


def get(drive: str, tmp_path, source, base: str, answers: str = "", start: bool = False) -> subprocess.CompletedProcess:
    """Get-Truth-Guardian.bat run by cmd.exe itself, its question answered from a file, its desktop a folder of the test."""
    (tmp_path / "answers.txt").write_text(answers, encoding="ascii")
    desktop = tmp_path / "desktop"
    desktop.mkdir(exist_ok=True)
    # TG_DRIVE: the drive offered first is the test's own, so that even an answer lost on the way never reaches a real drive.
    sandbox = {"TG_SOURCE_ZIP": str(source), "TG_HF_BASE": base, "TG_NEED_GB": "1", "TG_DESKTOP": str(desktop),
               "TG_DRIVE": drive, "SystemDrive": str(tmp_path / "system-drive"), "USERPROFILE": str(tmp_path / "profile"),
               "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
    # A copy of the file, run from the test's own folder: a free.local.env next to the project's copy must never be read.
    bat = tmp_path / "download" / BAT.name
    bat.parent.mkdir(exist_ok=True)
    shutil.copyfile(BAT, bat)
    if start:
        bat = os.path.join(folder_on(drive), "Get-Truth-Guardian.bat")
    with open(tmp_path / "answers.txt", "rb") as stdin:
        done = subprocess.run(f'cmd /d /s /c ""{bat}" {"start" if start else ""}"', capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=300, stdin=stdin, cwd=tmp_path,
                              env={**os.environ, **sandbox})
    folders = [line.split("Folder:", 1)[1].strip() for line in done.stdout.splitlines() if "Folder:" in line]
    assert all(folder == os.path.join(folder_on(drive), "TruthGuardian") for folder in folders), done.stdout
    return done


def folder_on(drive: str) -> str:
    return os.path.join(f"{drive}:" + os.sep, FOLDER)


def shortcut(link) -> tuple[str, str]:
    command = f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{link}'); $s.TargetPath; $s.Arguments"
    out = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, check=True).stdout
    target, arguments = (out.splitlines() + ["", ""])[:2]
    return target.strip(), arguments.strip()


@windows
def test_one_run_fetches_the_code_and_every_file_opens_the_keys_and_starts(drive, source, hub, tmp_path):
    base, _ = hub
    first = get(drive, tmp_path, source, base, f"{drive}\n")
    app = Path(folder_on(drive), "TruthGuardian")
    assert first.returncode == 0 and "STARTED setup" in first.stdout, first.stdout + first.stderr
    assert re.search(r"STARTED --port \d+", first.stdout) and "All 3 files are here and checked" in first.stdout
    assert (app / "src" / "app.py").is_file()
    for path, data in FILES.items():
        assert (app / path).read_bytes() == data, path
    assert (app / "free.local.env").read_bytes() == KEYS and "keys of the online helpers are in place" in first.stdout
    assert Path(folder_on(drive), "Get-Truth-Guardian.bat").is_file()
    target, arguments = shortcut(tmp_path / "desktop" / "Truth Guardian.lnk")
    assert target.lower() == os.path.join(folder_on(drive), "Get-Truth-Guardian.bat").lower() and arguments == "start"

    # Run again: nothing is fetched again, and a damaged file is fetched again while the site's own record is kept.
    model = app / "models/fusion/model.joblib"
    model.write_bytes(b"x" * model.stat().st_size)
    record = app / "data/web/memory/memory.sqlite"
    record.write_bytes(b"the judge's own memory")
    zim = app / "runtime/encyclopedia/a zim file.zim"
    stamp = zim.stat().st_mtime_ns
    again = get(drive, tmp_path, source, base, "\n")
    assert again.returncode == 0 and "STARTED setup" in again.stdout, again.stdout + again.stderr
    assert any(line.strip().startswith(f"{drive}:") and "already here" in line for line in again.stdout.splitlines())
    assert model.read_bytes() == FILES["models/fusion/model.joblib"]
    assert record.read_bytes() == b"the judge's own memory" and zim.stat().st_mtime_ns == stamp

    # Without internet it starts what is already here.
    offline = get(drive, tmp_path, tmp_path / "no-source.zip", OFFLINE, "\n")
    assert offline.returncode == 0 and "STARTED --port" in offline.stdout, offline.stdout + offline.stderr
    assert "No connection to GitHub" in offline.stdout and "No connection to Hugging Face" in offline.stdout


@windows
def test_a_keys_file_already_there_is_kept_and_one_beside_the_file_wins(drive, source, hub, tmp_path):
    base, _ = hub
    app = Path(folder_on(drive), "TruthGuardian")
    app.mkdir(parents=True)
    (app / "free.local.env").write_bytes(b"GROQ_API_KEY=the owner's\n")
    done = get(drive, tmp_path, source, base, f"{drive}\n")
    assert done.returncode == 0 and (app / "free.local.env").read_bytes() == b"GROQ_API_KEY=the owner's\n"


@windows
def test_the_shortcut_starts_on_a_free_port(drive, source, hub, tmp_path):
    base, _ = hub
    assert get(drive, tmp_path, source, base, f"{drive}\n").returncode == 0
    port = int(Path(folder_on(drive), "TruthGuardian", "runtime", "port.txt").read_text().strip())
    held = socket.socket()
    held.bind(("127.0.0.1", port))
    held.listen()  # another program holds the port of the last start
    try:
        done = get(drive, tmp_path, source, base, start=True)
    finally:
        held.close()
    moved = re.search(r"STARTED --port (\d+)", done.stdout)
    assert done.returncode == 0 and moved and int(moved.group(1)) != port, done.stdout + done.stderr


@windows
def test_a_file_missing_from_hugging_face_is_named_and_nothing_starts(drive, source, hub, tmp_path):
    base, folder = hub
    (folder / "models/fusion/model.joblib").unlink()
    done = get(drive, tmp_path, source, base, f"{drive}\n")
    assert done.returncode == 1 and "files are missing" in done.stdout and "STARTED" not in done.stdout


class Flaky(http.server.BaseHTTPRequestHandler):
    """A Hugging Face whose connections go silent: they stay open and send nothing more, as a line that died does. `sends`
    says how many bytes each of the first requests for the model still gets; after them every answer is whole."""

    folder, sends, asked = Path(), [], []
    over = threading.Event()

    def log_message(self, *args):
        pass

    def do_GET(self):
        data = (self.folder / urllib.parse.unquote(self.path).lstrip("/")).read_bytes()
        start = int((re.match(r"bytes=(\d+)-", self.headers.get("Range") or "") or [0, 0])[1])
        keep = len(data)
        if self.path.endswith("model.joblib"):
            self.asked.append(start)
            if len(self.asked) <= len(self.sends):
                keep = self.sends[len(self.asked) - 1]
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(data) - start))
        if start:
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        self.end_headers()
        self.wfile.write(data[start:start + keep])
        self.wfile.flush()
        if start + keep < len(data):
            self.over.wait(120)


@pytest.fixture
def flaky(hub, monkeypatch):
    """The small repo behind such connections, with the wait for a silent one cut from a minute to two seconds."""
    monkeypatch.setenv("TG_STALL", "2")
    over = threading.Event()
    handler = type("OneFlaky", (Flaky,), {"folder": hub[1], "sends": [], "asked": [], "over": over})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", handler
    over.set()
    server.shutdown()


@windows
def test_a_connection_that_goes_silent_is_dropped_and_the_file_goes_on_from_there(drive, source, flaky, tmp_path):
    """D-397: curl waits for ever on a connection that is open and sends nothing, so one dead line hung the installer. It
    is dropped, and the next one goes on from the bytes already here, however many times that happens on one file."""
    base, hub = flaky
    size = len(FILES["models/fusion/model.joblib"])
    hub.sends = [200] * 7  # more silent connections than the tries given to a file that gets nowhere
    done = get(drive, tmp_path, source, base, f"{drive}\n")
    assert done.returncode == 0 and "STARTED --port" in done.stdout, done.stdout + done.stderr
    assert hub.asked == [200 * n for n in range(8)] and 200 * 8 < size  # never again from the start
    app = Path(folder_on(drive), "TruthGuardian")
    assert (app / "models/fusion/model.joblib").read_bytes() == FILES["models/fusion/model.joblib"]
    assert "going on from" in done.stdout and not list(app.rglob("*.part"))


@windows
def test_a_line_that_stays_dead_stops_the_download_and_says_so(drive, source, flaky, tmp_path):
    """D-397: where nothing arrives at all it gives up after a few tries, asks for no other file, and keeps what is here."""
    base, hub = flaky
    hub.sends = [300] + [0] * 50
    done = get(drive, tmp_path, source, base, f"{drive}\n")
    assert done.returncode == 1 and "STARTED" not in done.stdout, done.stdout + done.stderr
    assert "connection" in done.stdout and "Run this file again" in done.stdout
    assert hub.asked[0] == 0 and set(hub.asked[1:]) == {300} and len(hub.asked) <= 6
    part = Path(folder_on(drive), "TruthGuardian", "models/fusion/model.joblib.part")
    assert part.read_bytes() == FILES["models/fusion/model.joblib"][:300]

    # The line is back: run again, it takes only what was missing.
    hub.sends, hub.asked[:] = [], []
    again = get(drive, tmp_path, source, base, "\n")
    assert again.returncode == 0 and hub.asked == [300], again.stdout + again.stderr


def test_no_download_waits_for_ever():
    """D-397: every download the file makes gives up a connection that sends nothing for a minute."""
    calls = [line for line in TEXT.splitlines() if re.search(r'^\s*("%CURL%"|.*& \$curl) ', line)]
    assert len(calls) == 4
    assert all("--connect-timeout 30" in c and re.search(r"--speed-limit 1000 --speed-time (%STALL%|\$env:STALL)", c) for c in calls)
    assert 'set "STALL=60"' in TEXT
    resumed = [c for c in calls if "-C -" in c]
    assert len(resumed) == 1 and "--retry" not in resumed[0]  # curl's own retry would begin a 14 GB file again from zero


@windows
def test_without_internet_and_nothing_here_it_says_so(drive, tmp_path):
    stopped = get(drive, tmp_path, tmp_path / "no-source.zip", OFFLINE, f"{drive}\n")
    assert stopped.returncode == 1 and "could not be downloaded from GitHub" in stopped.stdout
    assert "STARTED" not in stopped.stdout
