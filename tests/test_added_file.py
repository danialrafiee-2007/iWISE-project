"""scripts/evaluate_added_file.py and scripts/kaggle_added_file.py: a writer that stops is the machine's fault, never the agent's (D-395)."""

import json
import sys
import time
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from truth_guardian.rag.generators import NotAvailable

sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))
import evaluate_added_file as measure  # noqa: E402
import kaggle_added_file as kaggle  # noqa: E402

STAND_IN = """
import sys, http.server
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"status": "ok"}')
print("stand-in up", flush=True)
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""


class Server:
    """A llama-server that is always up again by the time anyone looks, or never."""

    def __init__(self, comes_back: bool = True):
        self.comes_back, self.waited = comes_back, 0

    def wait(self) -> None:
        self.waited += 1
        if not self.comes_back:
            raise SystemExit("the writer did not come back")


def broken(why: Exception) -> NotAvailable:
    """As LocalGenerator raises it."""
    try:
        raise NotAvailable(f"the local model did not answer: {why}") from why
    except NotAvailable as e:
        return e


CUT_OFF, TOO_LONG = broken(ConnectionResetError("connection reset")), broken(urllib.error.HTTPError("http://x", 400, "Bad Request", None, None))


def runs(server, says: list):
    def go():
        writer = measure.Watched(server)

        def write(*args, **kwargs):
            said = says.pop(0)
            if isinstance(said, Exception):
                raise said
            return said

        writer.writer = SimpleNamespace(write=write)
        try:
            return writer.write("", [{"content": "a task"}]), writer
        except NotAvailable:
            return None, writer

    return go


def test_a_run_the_writer_died_in_is_done_again_even_when_it_is_up_again_at_once():
    server = Server()
    found, writer, again = measure.answered(runs(server, [CUT_OFF, "the answer"]), server)
    assert (found, again, server.waited, writer.error) == ("the answer", 1, 1, None)


def test_a_prompt_the_writer_refuses_is_the_agents_own_failure():
    server = Server()
    found, writer, again = measure.answered(runs(server, [TOO_LONG]), server)
    assert (found, again, server.waited) == (None, 0, 0)
    assert "400" in writer.error


def test_a_task_that_stops_the_writer_every_time_is_kept_as_failed():
    server = Server()
    found, writer, again = measure.answered(runs(server, [CUT_OFF] * 9), server)
    assert (found, again) == (None, measure.TRIES - 1)
    assert "reset" in writer.error


def test_a_prompt_the_model_did_not_read_is_not_counted_as_seen():
    """seen is counted from the prompts: one the server refused, or broke off in, was read by nobody."""
    for why in (TOO_LONG, CUT_OFF):
        writer = runs(Server(), [why])()[1]
        assert writer.prompts == []
    assert runs(Server(), ["an answer"])()[1].prompts == ["a task"]


def test_an_encyclopedia_that_could_not_be_read_is_noted_beside_the_run():
    """The agent goes on without it, so its row read as one where the encyclopedia held nothing."""

    class Book:
        def search(self, *args):
            raise TimeoutError("timed out")

    book = measure.Noting(Book())
    with pytest.raises(TimeoutError):
        book.search("a task", 5)
    assert book.error == "TimeoutError: timed out"


def test_rows_kept_before_the_encyclopedias_errors_were_noted_say_nothing_of_them():
    row = {"language": "en", "kind": "short", "right": True, "status": "checked", "parts": 1, "seen": 1, "told": 1, "fell_back": False, "from_encyclopedia": False, "turns": 1, "seconds": 1.0}
    assert measure.summary([row])["en: short"]["encyclopedia_error"] is None
    assert measure.summary([row | {"encyclopedia_error": None}])["en: short"]["encyclopedia_error"] == 0


def test_the_results_that_are_kept_hold_every_run_and_no_text_of_the_data_sets(monkeypatch, tmp_path):
    row = {"n": 7, "kind": "short", "language": "en", "file": "a.txt", "task": "Who?", "gold": ["Ada"], "text": "It was Ada.", "right": True, "status": "unchecked", "parts": 2, "seen": 2, "told": 2, "fell_back": False, "from_encyclopedia": False, "turns": 1, "seconds": 1.5, "again": 0}
    whole, brief = tmp_path / "whole.json", tmp_path / "brief.json"
    whole.write_text(json.dumps({"after": {"rows": [row, row | {"n": 8, "right": False}]}}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["evaluate_added_file.py", "--brief", str(whole), "--out", str(brief)])
    measure.main()
    kept = json.loads(brief.read_text(encoding="utf-8"))
    assert [dict(zip(kept["columns"], r))["n"] for r in kept["after"]["rows"]] == [7, 8] and kept["after"]["summary"]["en: short"]["right"] == 1
    assert "Ada" not in brief.read_text(encoding="utf-8") and "Who?" not in brief.read_text(encoding="utf-8")


def test_the_site_and_the_readme_tell_the_figures_as_they_were_measured():
    # What the page did before D-395, and today's agent: measured again with the same tasks after D-404.
    results = json.loads(measure.OUT.read_text(encoding="utf-8"))
    results |= json.loads(measure.OUT.with_name("added_file_20261213.json").read_text(encoding="utf-8"))
    rows = lambda name: [dict(zip(results["columns"], row)) for row in results[name]["rows"]]
    right = lambda name, code=None: [r["right"] for r in rows(name) if r["kind"] in ("short", "long", "document") and code in (None, r["language"])]
    none = lambda name: [r["status"] == "not_in_documents" for r in rows(f"{name}, no encyclopedia")]
    share = lambda told, digits: f"{100 * sum(told) / len(told):.{digits}f}%"
    root = Path(__file__).resolve().parents[1]
    page = lambda name: (root / "src" / "truth_guardian" / "web" / "static_html" / "js" / f"{name}.js").read_text(encoding="utf-8")
    readme = " ".join((root / "README.md").read_text(encoding="utf-8").split())
    every, persian, unsaid = ((of("page before"), of("D-404")) for of in (right, lambda name: right(name, "fa"), none))
    for before, after in (every, persian, unsaid):
        assert len(before) == len(after) and f'"{len(after):,}", "{share(before, 1)}", "{share(after, 1)}"]' in page("credits")
    (before, after), (fa_before, fa_after) = ([share(told, 0) for told in pair] for pair in (every, persian))
    assert f"1,038 questions answered by an added file: {before} → {after} right" in page("about") and f"1,038 in seven languages: {before} → {after} right" in page("arch-data")
    assert f"in {after} (Persian {fa_after}), up from {before} ({fa_before})" in readme and f"says so in {share(unsaid[1], 0)} ({share(unsaid[0], 0)} before)" in readme


def test_every_changed_file_of_the_agent_goes_to_the_notebook():
    """rag/agent.py gives rag/answer.py a word it did not know: with the older one every run that fell back would fail."""
    assert {"agent.py", "answer.py", "chunks.py", "library.py"} <= set(kaggle.CHANGED)


def test_a_share_of_the_tasks_never_takes_the_place_of_the_whole_in_the_results(monkeypatch, tmp_path):
    for out in ([], ["--out", str(measure.OUT)]):
        monkeypatch.setattr(sys, "argv", ["evaluate_added_file.py", "--name", "after", "--folder", str(tmp_path), "--part", "0/2", *out])
        with pytest.raises(SystemExit, match="--out"):
            measure.main()


def test_a_writer_that_never_comes_back_ends_the_measure():
    server = Server(comes_back=False)
    with pytest.raises(SystemExit, match="did not come back"):
        measure.answered(runs(server, [CUT_OFF] * 9), server)


def test_on_the_owners_computer_nothing_is_done_twice():
    assert measure.answered(runs(None, [CUT_OFF]), None)[2] == 0


def test_a_writer_that_stops_is_started_again_and_told(tmp_path, monkeypatch, capsys):
    stand_in = tmp_path / "stand_in.py"
    stand_in.write_text(STAND_IN, encoding="utf-8")
    monkeypatch.setattr(kaggle, "WORK", tmp_path)
    monkeypatch.setattr(kaggle, "FIRST_PORT", 18250)
    monkeypatch.setattr(kaggle, "command_of", lambda exe, n: [sys.executable, str(stand_in), str(kaggle.FIRST_PORT + n)])
    writers = kaggle.Writers("", None, 1)
    try:
        writers.start()
        first = writers.up[0]
        first.kill()
        until = time.monotonic() + 30
        while (writers.up[0] is first or not kaggle.healthy(0)) and time.monotonic() < until:
            time.sleep(0.2)
        assert writers.up[0] is not first and kaggle.healthy(0)
        told = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        stopped = [t for t in told if t.get("step") == "a writer stopped"]
        assert len(stopped) == 1 and stopped[0]["writer"] == 0 and "stand-in up" in stopped[0]["last_lines"]
    finally:
        writers.stop()


def test_the_run_ends_when_too_many_runs_fail():
    rows = [{"status": "failed" if n % 4 == 0 else "unchecked"} for n in range(100)]
    with pytest.raises(SystemExit, match="25 of 100"):
        kaggle.must_go_well({"after": rows})
    kaggle.must_go_well({"after": rows[:8]})  # too few to say
    kaggle.must_go_well({"after": [{"status": "unchecked"}] * 100})


def test_the_writers_do_not_keep_old_prompts_in_the_machines_memory():
    command = kaggle.command_of(["llama-server"], 3)
    assert command[command.index("--cache-ram") + 1] == "0"
    assert command[command.index("--port") + 1] == str(kaggle.FIRST_PORT + 3)


def test_a_machine_with_an_older_system_starts_the_writer_with_its_own_libraries(tmp_path):
    """Version 2 (13 December) got an image whose C library is older than the writer's: it ended before the first task."""
    exe, tried = tmp_path / "llama-server", []

    def devices(command: list[str]) -> str:
        tried.append(command)
        return "CUDA0: Tesla T4" if command[0] == "own-loader" else "libc.so.6: version `GLIBC_2.38' not found (required by libllama.so.1)"

    assert kaggle.opened(exe, devices, lambda exe: ["own-loader", str(exe)]) == ["own-loader", str(exe)] and len(tried) == 2
    assert kaggle.opened(exe, lambda command: "CUDA0: Tesla T4", lambda exe: pytest.fail("not needed")) == [str(exe)]
    with pytest.raises(SystemExit, match="sees no GPU"):
        kaggle.opened(exe, lambda command: "no devices found", lambda exe: pytest.fail("no library is missing"))
    assert kaggle.command_of(["own-loader", str(exe)], 2)[:3] == ["own-loader", str(exe), "-m"]
