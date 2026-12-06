"""Download the offline encyclopedia into runtime\\: kiwix-serve into runtime\\kiwix and the two English Wikipedia ZIM
files into runtime\\encyclopedia (scripts/encyclopedia.json lists them).

    python scripts/fetch_encyclopedia.py            everything that is not here yet
    python scripts/fetch_encyclopedia.py --only zim  the two files only

Made for a long download on an unsteady line (the owner's words, 2026-12-06: check the download all the time, and after
a break start again from the same place):
  - a file is written to <name>.part and, after any break, resumed from its last byte (an HTTP Range request);
  - a read that brings nothing for STALL seconds counts as a break, so a connection that hangs is not waited on forever,
    and so does a connection that only trickles, bringing less than MIN_RATE over SLOW_WINDOW seconds;
  - after a break it reconnects to the next of the file's servers in turn (Kiwix's redirector and its mirrors), so one
    slow server does not hold the whole download;
  - it tries again without a limit, waiting a little longer each time up to MAX_WAIT; only a source that answers
    "not there" or "not allowed" is left for the next one;
  - the whole file is checked before it is moved into place: the ZIM files against the SHA-256 Kiwix publishes beside
    them, kiwix-tools against its MD5; a file that does not match is downloaded again;
  - the computer is kept awake while it runs (Windows); it writes its progress every 15 s to the screen and to
    runtime\\encyclopedia\\download_status.json; and running it again at any time skips what is whole.

The ZIM files come from the project's Hugging Face repository first when they are there (with HF_TOKEN from the
environment or free.local.env while the repository is private), else from Kiwix. kiwix-serve always comes from Kiwix's
own release site: it is GPL-3.0 software, kept a separate program, and not passed on by the team. Only the standard library.
"""

import argparse
import hashlib
import http.client
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIST = HERE / "encyclopedia.json"
RUNTIME = ROOT / "runtime"
STALL = 60.0  # seconds without a byte before the connection is dropped and resumed
MAX_WAIT = 60.0
MIN_RATE = 200_000  # bytes a second: slower than this over SLOW_WINDOW is a break
SLOW_WINDOW = 60.0
BLOCK = 1 << 20
REPORT_EVERY = 15.0


class Gone(Exception):
    """The source answers that the file is not there or not allowed: try the next source."""


def keep_awake(on: bool) -> None:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        except (AttributeError, OSError):
            pass


def token() -> str | None:
    """HF_TOKEN for the project's repository while it is private: the environment, else free.local.env. Never printed."""
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"]
    env = ROOT / "free.local.env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("HF_TOKEN=") and line.split("=", 1)[1].strip():
                return line.split("=", 1)[1].strip()
    return None


def digest_of(path: Path, kind: str) -> str:
    h = hashlib.new(kind)
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * BLOCK), b""):
            h.update(block)
    return h.hexdigest()


def listed_digest(url: str, kind: str, opener=urllib.request.urlopen) -> str | None:
    """The checksum Kiwix publishes beside a file (<url>.sha256 or <url>.md5): its first word."""
    try:
        with opener(urllib.request.Request(f"{url}.{kind}", headers={"User-Agent": "truth-guardian-setup"}), timeout=30) as reply:
            return reply.read().decode("ascii", "replace").split()[0].lower()
    except (OSError, IndexError, http.client.HTTPException):
        return None


class Progress:
    def __init__(self, name: str, total: int, status: Path | None):
        self.name, self.total, self.status = name, total, status
        self.started, self.last, self.start_bytes = time.monotonic(), 0.0, None

    def __call__(self, have: int, note: str = "", force: bool = False) -> None:
        now = time.monotonic()
        if self.start_bytes is None:
            self.start_bytes = have
        if not force and now - self.last < REPORT_EVERY:
            return
        self.last = now
        speed = (have - self.start_bytes) / max(now - self.started, 1e-6)
        left = (self.total - have) / speed if speed > 0 and self.total else None
        line = (f"  {self.name}: {have / 1e9:.2f} of {self.total / 1e9:.2f} GB ({100 * have / self.total:.1f}%), "
                f"{speed / 1e6:.1f} MB/s" + (f", about {left / 60:.0f} min left" if left else "") + (f" - {note}" if note else "")) if self.total else f"  {self.name}: {have / 1e9:.2f} GB {note}"
        print(line, flush=True)
        if self.status:
            self.status.parent.mkdir(parents=True, exist_ok=True)
            self.status.write_text(json.dumps({"file": self.name, "have": have, "total": self.total, "mb_per_s": round(speed / 1e6, 2),
                                               "minutes_left": round(left / 60, 1) if left else None, "note": note,
                                               "at": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=1), encoding="utf-8")


def fetch(urls: list[str], part: Path, total: int | None, progress: Progress, headers: dict, opener=urllib.request.urlopen, stall: float = STALL,
          sleep=time.sleep, wait: float = 5.0, min_rate: float = MIN_RATE, window: float = SLOW_WINDOW) -> None:
    """Brings `part` up to the whole file from `urls` (the same file on several servers), resuming after every break from
    the next server in turn, without a limit on tries. A server without the file leaves the turn; Gone when none has it."""
    urls, tries, turn = list(urls), 0, 0
    while True:
        have = part.stat().st_size if part.exists() else 0
        if total and have >= total:
            return
        url = urls[turn % len(urls)]
        request = urllib.request.Request(url, headers={"User-Agent": "truth-guardian-setup", **headers, **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with opener(request, timeout=stall) as reply:
                resumed = have and reply.status == 206
                if have and not resumed:
                    have = 0  # the server sent the whole file again
                length = reply.headers.get("Content-Length")
                if total is None and length is not None:
                    total = have + int(length)
                    progress.total = total
                with part.open("ab" if resumed else "wb") as out:
                    since, got = time.monotonic(), 0
                    # read1: what has arrived, up to BLOCK; read() would wait for a whole block, so a connection that
                    # trickles (a few KB a second, never quite stopping) would not be seen as slow until a whole MB came.
                    read = getattr(reply, "read1", reply.read)
                    while block := read(BLOCK):
                        out.write(block)
                        have += len(block)
                        got += len(block)
                        tries = 0
                        progress(have)
                        if time.monotonic() - since >= window:
                            if got < min_rate * window:
                                raise ConnectionError(f"too slow: {got / window / 1000:.0f} KB/s over {window:.0f} s")
                            since, got = time.monotonic(), 0
            if total is None or have >= total:
                return
            raise ConnectionError(f"the connection closed after {have:,} of {total:,} bytes")
        except urllib.error.HTTPError as e:
            if e.code == 416:  # nothing left to send: the part is whole
                return
            if e.code in (401, 403, 404, 410):
                urls.remove(url)
                if not urls:
                    raise Gone(f"{e.code} {e.reason}") from None
                continue
            note = f"HTTP {e.code}"
        except (OSError, http.client.HTTPException, socket.timeout) as e:
            note = f"{type(e).__name__}: {e}"[:160]
        tries += 1
        turn += 1
        pause = min(wait * 2 ** min(tries - 1, 6), MAX_WAIT)
        progress(part.stat().st_size if part.exists() else 0, f"break ({note}); resuming in {pause:.0f} s, try {tries}", force=True)
        sleep(pause)


def sources(entry: dict, plan: dict, hf_token: str | None) -> list[tuple[list[str], dict]]:
    """Where a file may come from, in order: the project's Hugging Face repository (for the ZIM files), then Kiwix's
    servers, taken in turn after a break."""
    found = []
    if entry.get("hf"):
        url = f"https://huggingface.co/{plan['hf_repo']}/resolve/main/{plan['hf_folder']}/{entry['name']}"
        found.append(([url], {"Authorization": f"Bearer {hf_token}"} if hf_token else {}))
    found.append((list(entry["urls"]), {}))
    return found


def get(entry: dict, plan: dict, runtime: Path, hf_token: str | None, opener=urllib.request.urlopen, **kw) -> Path:
    folder = runtime / entry["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    path, part = folder / entry["name"], folder / f"{entry['name']}.part"
    if path.exists():
        return path
    expected = entry.get(entry["check"]) or listed_digest(entry["urls"][0], entry["check"], opener)
    status = runtime / "encyclopedia" / "download_status.json"
    for urls, headers in sources(entry, plan, hf_token):
        where = "Hugging Face" if "huggingface.co" in urls[0] else "Kiwix"
        print(f"  {entry['name']}: from {where}", flush=True)
        progress = Progress(entry["name"], entry.get("bytes") or 0, status)
        try:
            fetch(urls, part, entry.get("bytes"), progress, headers, opener, **kw)
        except Gone as e:
            print(f"  {entry['name']}: not on {where} ({e}); next source", flush=True)
            continue
        progress(part.stat().st_size, "checking", force=True)
        actual = digest_of(part, entry["check"])
        if expected and actual != expected:
            print(f"  {entry['name']}: {entry['check']} did not match ({actual[:12]} against {expected[:12]}); downloading it again", flush=True)
            part.unlink()
            return get(entry, plan, runtime, hf_token, opener, **kw)
        part.replace(path)
        print(f"  {entry['name']}: whole, {entry['check']} {actual}" + ("" if expected else " (no published checksum to compare)"), flush=True)
        return path
    raise RuntimeError(f"no source has {entry['name']}")


def unzip(archive: Path, needs: str) -> bool:
    folder = archive.parent
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)
    found = next(folder.rglob(needs), None)
    if found and found.parent != folder:  # kiwix-tools zips hold a versioned folder: its files go to runtime\kiwix
        for item in found.parent.iterdir():
            item.replace(folder / item.name)
    return (folder / needs).exists()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", choices=("zim", "kiwix"))
    parser.add_argument("--runtime", default=str(RUNTIME))
    args = parser.parse_args(argv)
    plan = json.loads(LIST.read_text(encoding="utf-8"))
    runtime, hf_token = Path(args.runtime), token()
    keep_awake(True)
    try:
        for entry in plan["files"]:
            is_zim = entry["name"].endswith(".zim")
            if (args.only == "zim" and not is_zim) or (args.only == "kiwix" and is_zim) or (entry.get("windows_only") and os.name != "nt"):
                continue
            if entry.get("unzip") and (runtime / entry["folder"] / entry["needs"]).exists():
                print(f"  {entry['needs']}: already here", flush=True)
                continue
            path = get(entry, plan, runtime, hf_token)
            if entry.get("unzip"):
                if not unzip(path, entry["needs"]):
                    print(f"  {entry['name']} holds no {entry['needs']}", flush=True)
                    return 1
                path.unlink()
    finally:
        keep_awake(False)
    print("  the offline encyclopedia is here", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
