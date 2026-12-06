"""The encyclopedia's downloader (scripts/fetch_encyclopedia.py) against a small server on this computer that breaks the
connection part way, hangs, or has not got the file: it resumes from the last byte, drops a hung connection, moves on
from a source without the file, and checks the whole file before it is kept."""

import hashlib
import importlib.util
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fetch_encyclopedia", ROOT / "scripts" / "fetch_encyclopedia.py")
fe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fe)

BODY = bytes(range(256)) * 4096  # 1 MiB


class Server:
    """Serves BODY at /file.zim with Range; the first `breaks` answers stop after `cut` bytes; `hang` answers wait."""

    def __init__(self, breaks=0, cut=300_000, hang=0, missing=False, trickle=False):
        self.breaks, self.cut, self.hang, self.missing, self.trickle, self.ranges = breaks, cut, hang, missing, trickle, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.endswith(".sha256"):
                    body = f"{hashlib.sha256(BODY).hexdigest()}  file.zim\n".encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if outer.missing:
                    self.send_error(404)
                    return
                start = int(self.headers.get("Range", "bytes=0-").split("=")[1].split("-")[0])
                outer.ranges.append(start)
                if outer.hang:
                    outer.hang -= 1
                    time.sleep(2)
                    return
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(BODY) - start))
                self.end_headers()
                if outer.trickle:  # a few bytes at a time, never stopping long enough to time out
                    for i in range(start, len(BODY), 2048):
                        try:
                            self.wfile.write(BODY[i:i + 2048])
                            self.wfile.flush()
                        except OSError:
                            return
                        time.sleep(0.05)
                    return
                if outer.breaks:
                    outer.breaks -= 1
                    self.wfile.write(BODY[start:start + outer.cut])
                    return  # the connection closes short
                self.wfile.write(BODY[start:])

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/file.zim"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def plan():
    return {"hf_repo": "x/y", "hf_folder": "encyclopedia", "files": []}


def entry(*urls):
    return {"name": "file.zim", "folder": "encyclopedia", "bytes": len(BODY), "check": "sha256", "urls": list(urls)}


def test_a_broken_connection_is_resumed_from_its_last_byte_and_the_file_checked(tmp_path, plan):
    server = Server(breaks=2)
    try:
        path = fe.get(entry(server.url), plan, tmp_path, None, sleep=lambda s: None)
    finally:
        server.close()
    assert path.read_bytes() == BODY and not (tmp_path / "encyclopedia" / "file.zim.part").exists()
    assert server.ranges == [0, 300_000, 600_000]  # each try asks from the last byte it has


def test_a_hung_connection_is_dropped_and_resumed(tmp_path, plan):
    server = Server(hang=1)
    try:
        path = fe.get(entry(server.url), plan, tmp_path, None, stall=0.5, sleep=lambda s: None)
    finally:
        server.close()
    assert path.read_bytes() == BODY and len(server.ranges) == 2


def test_a_source_without_the_file_is_left_for_the_next(tmp_path, plan):
    gone, good = Server(missing=True), Server()
    try:
        path = fe.get(entry(gone.url, good.url), plan, tmp_path, None, sleep=lambda s: None)
    finally:
        gone.close()
        good.close()
    assert path.read_bytes() == BODY


def test_a_file_that_does_not_match_its_checksum_is_downloaded_again(tmp_path, plan):
    server = Server()
    part = tmp_path / "encyclopedia" / "file.zim.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(b"\0" * len(BODY))  # a whole but wrong part left from before
    try:
        path = fe.get(entry(server.url), plan, tmp_path, None, sleep=lambda s: None)
    finally:
        server.close()
    assert path.read_bytes() == BODY


def test_a_whole_file_is_not_downloaded_again(tmp_path, plan):
    (tmp_path / "encyclopedia").mkdir()
    (tmp_path / "encyclopedia" / "file.zim").write_bytes(BODY)
    assert fe.get(entry("http://127.0.0.1:9/never"), plan, tmp_path, None).read_bytes() == BODY


def test_the_list_names_the_two_files_hugging_face_first_and_kiwix_serve_from_kiwix():
    plan = json.loads((ROOT / "scripts" / "encyclopedia.json").read_text(encoding="utf-8"))
    names = [e["name"] for e in plan["files"]]
    assert names == ["kiwix-tools_win-x86_64-3.8.1.zip", "wikipedia_en_top_nopic_2026-09.zim", "wikipedia_en_all_mini_2026-09.zim"]
    zims = [e for e in plan["files"] if e["name"].endswith(".zim")]
    assert all(fe.sources(e, plan, None)[0][0][0].startswith("https://huggingface.co/Majid1511360/truth-guardian/resolve/main/encyclopedia/") for e in zims)
    assert all(e["urls"][0].startswith("https://download.kiwix.org/") for e in plan["files"])
    assert all(len(fe.sources(e, plan, None)[1][0]) == 4 for e in zims)  # Kiwix's redirector and three of its servers, in turn
    kiwix = plan["files"][0]
    assert not kiwix.get("hf") and kiwix["urls"][0].startswith("https://download.kiwix.org/release/kiwix-tools/")
    from truth_guardian.rag import encyclopedia

    assert tuple(e["name"] for e in zims) == encyclopedia.FILES


def test_a_trickle_counts_as_a_break_and_the_next_server_is_taken(tmp_path, plan):
    slow, good = Server(trickle=True), Server()
    try:
        path = fe.get(entry(slow.url, good.url), plan, tmp_path, None, sleep=lambda s: None, window=0.4, min_rate=200_000)
    finally:
        slow.close()
        good.close()
    assert path.read_bytes() == BODY and slow.ranges == [0] and len(good.ranges) == 1 and good.ranges[0] > 0
