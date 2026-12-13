"""How much of a file the person added does the live agent read, and is its answer right (D-395)?

    git show e2d869b:src/truth_guardian/rag/agent.py > runtime/tmp/old_agent.py
    python scripts/evaluate_added_file.py --name before --agent runtime/tmp/old_agent.py --folder runtime/tmp/shelf
    python scripts/evaluate_added_file.py --name after --folder runtime/tmp/shelf

The agent (rag/agent.py) runs with the local model on one added file at a time, with the other files of its language on the
shelf it may search. 1,000 English questions, each asked once (XQuAD, and 8 on the project's own documents), and 300 in the
six other languages (Persian 100 and French 40 from PsiloQA's training set, Arabic, Spanish, Russian and Chinese 40 each from
XQuAD), besides the project's own documents in those languages and runs with no task written. The kinds:
    short       the answer is in the added file, of some 500 words
    long        the answer is in the added file, of some 4,000 words
    other file  the answer is in another file on the shelf than the one added
    in no file  the answer is in no file: the right reply is that the documents do not say or, with --encyclopedia, the
                dataset's answer out of the offline Wikipedia, where these questions come from
    document    the project's real documents (eval/rag_documents, eval/rag_questions.json)
    no task     only a file, nothing asked
"seen" is counted from the prompts themselves, not from what the agent says: the parts of the file that stand whole in at
least one prompt the model was given. "right" asks for the words of the dataset's answer in the agent's, so a right answer in
other words counts as wrong, the same for every version. --task-alone sends the task without the file, as the page did until
D-395 (the agent then finds the file only by searching); it has no "no task" tasks. A few wrong answers count as right too: in
8 of the questions the dataset's answer already stands in the question. "from_encyclopedia" counts the runs that say so and
those that cite an article; "encyclopedia_error" is why the encyclopedia could not be read, the run going on without it.

The live Guardian that reads each step is on, as in the app: it may send an answer back or stop the run. The check of the
finished answer is left out unless --check. It does not change what is read, but the app has it: there it gives the answer a
verdict, may shorten it by healing, and on the ordinary way an answer it finds ungrounded may give place to the encyclopedia's.
So "right" is of the answer before that check. scripts/kaggle_added_file.py ran it on two GPUs; --server and --part are for that: there a
run whose llama-server went away meanwhile is done again ("again"), and "failed" is only what the agent itself could not do.
"""

import argparse
import importlib.util
import json
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

from truth_guardian.media import vision
from truth_guardian.rag import encyclopedia
from truth_guardian.rag.generators import LocalGenerator, NotAvailable
from truth_guardian.rag.library import MINE, Library
from truth_guardian.web.engine import NotChecked

from evaluate_answers import has_gold

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS, QUESTIONS = ROOT / "eval" / "rag_documents", ROOT / "eval" / "rag_questions.json"
XQUAD, PSILOQA = ROOT / "data" / "raw" / "xquad", ROOT / "data" / "raw" / "psiloqa" / "train-00000-of-00001.parquet"
OUT = ROOT / "eval" / "results" / "added_file_20261212.json"
PORT = 8091  # its own writer, so a running app keeps its own
PATIENCE, TRIES = 300, 4  # seconds a server that stopped may take to be up again, and how often one task is tried
KINDS = ("short", "long", "document", "other file", "in no file", "no task")
KEPT = ["n", "language", "kind", "right", "status", "parts", "seen", "told", "fell_back", "from_encyclopedia", "turns", "seconds", "again"]
# Of each language: questions on short files, on long files, on another file than the one added, and on no file.
COUNTS = {"en": (350, 392, 128, 122), "fa": (40, 40, 10, 10), "ar": (16, 16, 4, 4), "es": (16, 16, 4, 4), "fr": (16, 16, 4, 4), "ru": (16, 16, 4, 4), "zh": (16, 16, 4, 4)}
SHORT, LONG, EACH = 18, 3, 8  # XQuAD's 48 articles: a short file of each, then eight to a long file; the last six are in no file


class Unchecked:
    """In place of the Guardian, for the runs that only count what is read: the answer is shown unchecked."""

    def analyze(self, sample, cancelled=None):
        raise NotChecked(SimpleNamespace(answer="en"), "length")


class Watched:
    """The local model, keeping what it was given, why it did not answer, and whether its server broke off then (lost)."""

    def __init__(self, server=None):
        self.writer, self.name, self.prompts, self.server, self.lost, self.error = LocalGenerator(), "local", [], server, False, None

    def available(self):
        return self.writer.available()

    def write(self, system, messages, *args, **kwargs):
        try:
            written = self.writer.write(system, messages, *args, **kwargs)
            self.prompts.append("\n".join(m["content"] for m in messages))
            return written
        except NotAvailable as e:
            self.error = str(e)
            refused = isinstance(e.__cause__, urllib.error.HTTPError) and e.__cause__.code < 500  # it read the prompt and said no
            self.lost = self.lost or bool(self.server and not refused)
            raise


class Noting:
    """The offline encyclopedia, keeping why it could not be read: the agent goes on without it and does not always say so."""

    def __init__(self, book):
        self.book, self.error = book, None

    def __getattr__(self, name):
        return getattr(self.book, name)

    def search(self, *args, **kwargs):
        try:
            return self.book.search(*args, **kwargs)
        except (OSError, RuntimeError) as e:
            self.error = f"{type(e).__name__}: {e}"
            raise


class Running:
    """A llama-server already up, on a GPU, in place of the app's own; whoever started it starts it again if it stops."""

    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def start(self):
        pass

    stop = start

    def alive(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=10) as r:
                return json.load(r).get("status") == "ok"
        except (OSError, ValueError):
            return False

    def wait(self) -> None:
        until = time.monotonic() + PATIENCE
        while not self.alive():
            if time.monotonic() > until:
                raise SystemExit(f"the writer at {self.url} did not come back in {PATIENCE} seconds")
            time.sleep(2)


def answered(go, server) -> tuple:
    """go() gives (the agent's run or None, the Watched writer). A run its server broke off in is done again, up to TRIES
    times in all: that is the machine's fault, not the agent's. The last number is how many times it was done again."""
    for again in range(TRIES):
        found, writer = go()
        if not writer.lost or again == TRIES - 1:
            return found, writer, again
        server.wait()


def of_xquad(code: str) -> tuple[list, list, list]:
    """(short files, long files, what is in no file), each a list of (text, [(question, answers)]); the same articles in every language."""
    articles = json.loads((XQUAD / f"xquad.{code}.json").read_text(encoding="utf-8"))["data"]
    order = list(range(len(articles)))
    random.Random(395).shuffle(order)
    least = 2 if code == "zh" else 4  # characters of an answer: a shorter one stands in too many texts by chance

    def file(numbers: list[int]) -> tuple[str, list]:
        paragraphs = [p for n in numbers for p in articles[n]["paragraphs"]]
        asked = [(q["question"], sorted({a["text"] for a in q["answers"]})) for p in paragraphs for q in p["qas"] if len(q["answers"][0]["text"]) >= least]
        return "\n\n".join(p["context"] for p in paragraphs), asked

    cut = SHORT + LONG * EACH
    return [file([n]) for n in order[:SHORT]], [file(order[i : i + EACH]) for i in range(SHORT, cut, EACH)], [file([n]) for n in order[cut:]]


def of_psiloqa(code: str) -> tuple[list, list, list]:
    """The same from PsiloQA's Wikipedia passages: only questions whose short answer stands in its passage word for word."""
    import pyarrow.parquet as pq

    passages: dict[str, tuple[str, list]] = {}
    for row in pq.read_table(PSILOQA, columns=["lang", "wiki_title", "wiki_passage", "question", "golden_answer"]).to_pylist():
        answer = row["golden_answer"].strip(" .")
        if row["lang"] == code and 3 <= len(answer) <= 40 and answer in row["wiki_passage"] and len(row["wiki_passage"].split()) >= 50:
            passages.setdefault(row["wiki_title"], (f"{row['wiki_title']}\n{row['wiki_passage']}", []))[1].append((row["question"], [answer]))
    left = list(passages.values())
    random.Random(395).shuffle(left)

    def file(words: int) -> tuple[str, list]:
        taken = []
        while left and sum(len(text.split()) for text, _ in taken) < words:
            taken.append(left.pop())
        return "\n\n".join(text for text, _ in taken), [q for _, asked in taken for q in asked]

    held = [left.pop() for _ in range(12)]
    long = [file(4_000) for _ in range(2 if code == "fa" else 1)]
    return [file(500) for _ in range(16 if code == "fa" else 8)], long, held


def files_and_tasks() -> tuple[dict[str, str], list[dict]]:
    """{name: text} of every file, and the tasks: kind, language, the file added, the question and the answers that count."""
    files, tasks = {}, []
    project = json.loads(QUESTIONS.read_text(encoding="utf-8"))["languages"]
    for code, (n_short, n_long, n_other, n_none) in COUNTS.items():
        rng = random.Random(f"395 {code}")
        short, long, held = of_psiloqa(code) if code in ("fa", "fr") else of_xquad(code)
        pools = {}
        for kind, some in (("short", short), ("long", long)):
            names = [f"{code}-{kind}-{i}.txt" for i in range(1, len(some) + 1)]
            files |= dict(zip(names, (text for text, _ in some)))
            pools[kind] = [(name, q) for name, (_, asked) in zip(names, some) for q in asked]
        pools["held"] = [(None, q) for _, asked in held for q in asked]
        asked_before = set()
        for kind, pool in pools.items():  # two articles may hold the same question
            pools[kind] = [(name, q) for name, q in pool if not (q[0] in asked_before or asked_before.add(q[0]))]
            rng.shuffle(pools[kind])
        names = {kind: [n for n in files if n.startswith(f"{code}-{kind}-")] for kind in ("short", "long")}

        def add(kind: str, file: str, question: str, gold: list[str]) -> None:
            tasks.append({"kind": kind, "language": code, "file": file, "task": question, "gold": gold})

        for kind, n in (("short", n_short), ("long", n_long)):
            for file, (question, gold) in [pools[kind].pop() for _ in range(n)]:
                add(kind, file, question, gold)
        for i in range(n_other):  # a short file added and the answer in a long one, then the other way round
            added, holds = ("short", "long") if i % 2 == 0 else ("long", "short")
            add("other file", names[added][i // 2 % len(names[added])], *pools[holds].pop()[1])
        for i in range(n_none):
            added = names["short" if i % 2 == 0 else "long"]
            add("in no file", added[i // 2 % len(added)], *pools["held"].pop()[1])
        for path in sorted((DOCUMENTS / code).glob("*.txt")):
            files[f"{code}-{path.name}"] = path.read_text(encoding="utf-8")
        for q in project[code]["answerable"]:
            add("document", f"{code}-{q['document']}", q["question"], q["gold"])
        for file in (f"{code}-short-1.txt", f"{code}-short-2.txt", f"{code}-long-1.txt", f"{code}-everest.txt", f"{code}-declaration.txt")[: None if code in ("en", "fa") else 1]:
            add("no task", file, "", [])
    codes = list(COUNTS)
    tasks.sort(key=lambda t: (codes.index(t["language"]), KINDS.index(t["kind"])))
    return files, [{"n": n, **t} for n, t in enumerate(tasks)]


def shelf(folder: Path, files: dict[str, str]) -> tuple[dict[str, Library], dict[str, int]]:
    """A library for each language with its files (the same article stands in several languages); those already there are kept."""
    folder.mkdir(parents=True, exist_ok=True)
    books, ids = {}, {}
    for code in COUNTS:
        books[code] = Library(folder / f"{code}.sqlite")
        ids |= {e.name: e.id for e in books[code].documents(MINE)}
    for name, text in files.items():
        if name not in ids:
            ids[name] = books[name.split("-")[0]].add(name, text.encode("utf-8")).id
    return books, ids


def agent_of(path: Path | None):
    """run_agent of this code, or of another version's rag/agent.py."""
    if path is None:
        from truth_guardian.rag.agent import run_agent

        return run_agent
    spec = importlib.util.spec_from_file_location("another_agent", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["another_agent"] = module
    spec.loader.exec_module(module)
    return module.run_agent


def summary(rows: list[dict]) -> dict:
    """By language (English, Persian, the other five together) and kind."""
    groups = {}
    for speaks, codes in (("en", ("en",)), ("fa", ("fa",)), ("ar es fr ru zh", ("ar", "es", "fr", "ru", "zh"))):
        for kind in KINDS:
            mine = [r for r in rows if r["language"] in codes and r["kind"] == kind]
            if not mine:
                continue
            count = lambda test: sum(map(test, mine))
            groups[f"{speaks}: {kind}"] = {
                "runs": len(mine), "right": count(lambda r: r["right"]), "said_none": count(lambda r: r["status"] == "not_in_documents"), "stopped": count(lambda r: r["status"] == "stopped"), "failed": count(lambda r: r["status"] == "failed"),
                "parts": count(lambda r: r["parts"]), "seen": count(lambda r: r["seen"]), "read_whole": count(lambda r: r["seen"] == r["parts"]), "told_as_seen": count(lambda r: r["told"] == r["seen"]),
                "fell_back": count(lambda r: r["fell_back"]), "from_encyclopedia": count(lambda r: r["from_encyclopedia"]), "encyclopedia_error": count(lambda r: bool(r["encyclopedia_error"])) if all("encyclopedia_error" in r for r in mine) else None, "median_turns": sorted(r["turns"] for r in mine)[len(mine) // 2], "median_seconds": sorted(r["seconds"] for r in mine)[len(mine) // 2],
            }
    return groups


def brief(results: dict) -> str:
    """Every run on a line of its own, without its texts: the questions, answers and articles are the data sets'."""
    lines = [f' "{name}": {{\n  "summary": {json.dumps(summary(kept["rows"]))},\n  "rows": [\n   ' + ",\n   ".join(json.dumps([r[c] for c in KEPT]) for r in kept["rows"]) + "\n  ]\n }" for name, kept in results.items()]
    return "{\n" + ",\n".join([' "script": "scripts/evaluate_added_file.py"', f' "columns": {json.dumps(KEPT)}', *lines]) + "\n}\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", help="the name these runs are kept under in the results file")
    parser.add_argument("--folder", type=Path, help="holds the shelf with the files")
    parser.add_argument("--brief", type=Path, help="write the runs of this results file to --out without their texts, and stop")
    parser.add_argument("--agent", type=Path, help="another version of rag/agent.py to measure")
    parser.add_argument("--task-alone", action="store_true", help="send a written task without the file")
    parser.add_argument("--encyclopedia", action="store_true", help="the offline encyclopedia may be read too, as the page has it when it is installed")
    parser.add_argument("--check", action="store_true", help="the Guardian checks each answer too")
    parser.add_argument("--languages", nargs="*", choices=COUNTS, help="only these languages")
    parser.add_argument("--kinds", nargs="*", choices=KINDS, help="only these kinds")
    parser.add_argument("--only", type=int, help="only so many tasks of each language and kind")
    parser.add_argument("--part", default="0/1", help="this share of the tasks: 0/2 and 1/2 for two runs side by side")
    parser.add_argument("--server", help="the address of a llama-server already up")
    parser.add_argument("--shelf-only", action="store_true", help="put the files on the shelf and stop")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if args.brief:
        return print(args.out.write_text(brief(json.loads(args.brief.read_text(encoding="utf-8"))), encoding="utf-8", newline="\n"), "characters")
    if not (args.name and args.folder):
        parser.error("--name and --folder are needed")
    share, shares = map(int, args.part.split("/"))
    if shares > 1 and args.out.resolve() == OUT.resolve():
        raise SystemExit("--part needs its own --out: the results file holds whole runs")
    files, tasks = files_and_tasks()
    books, ids = shelf(args.folder, files)
    if args.shelf_only:
        return print(f"{len(files)} files on the shelf, {len(tasks)} tasks")
    if args.encyclopedia and not encyclopedia.shared().installed():
        raise SystemExit("the offline encyclopedia is not here: scripts/fetch_encyclopedia.py fetches it")
    server = Running(args.server) if args.server else None
    if server:
        vision._server, vision.files_present = server, lambda: True
    else:
        vision._server = vision.VisionServer(port=PORT)
    run_agent = agent_of(args.agent)
    tasks = [t for t in tasks if t["language"] in (args.languages or COUNTS) and t["kind"] in (args.kinds or KINDS) and (t["task"] or not args.task_alone)]
    if args.only:
        tasks = [t for i, t in enumerate(tasks) if sum((u["language"], u["kind"]) == (t["language"], t["kind"]) for u in tasks[:i]) < args.only]
    book = encyclopedia._shared = Noting(encyclopedia.shared())
    engine = Unchecked()
    if args.check:
        from truth_guardian.web.engine import ROOT as ENGINE_ROOT
        from truth_guardian.web.engine import Engine

        engine = Engine(ENGINE_ROOT)
        engine.load()
    rows = []
    for case in tasks[share::shares]:
        shelf_of = books[case["language"]]
        parts = shelf_of.passages_of(ids[case["file"]])

        def go():
            writer, since, book.error = Watched(server), time.perf_counter(), None
            try:
                found = run_agent(case["task"], shelf_of, engine, writer, (MINE,), language=case["language"], encyclopedia=args.encyclopedia, documents=[] if args.task_alone else [ids[case["file"]]])
            except NotAvailable:  # a prompt longer than the model holds, for one
                found = None
            writer.seconds = round(time.perf_counter() - since, 2)
            return found, writer

        found, writer, again = answered(go, server)
        rows.append({
            **case, "status": found.status if found else "failed", "verdict": found.report.verdict if found and found.report else None, "text": found.text if found else "",
            "right": bool(found and case["gold"] and has_gold(found.text, case["gold"])),
            "parts": len(parts), "seen": sum(any(p.text in prompt for prompt in writer.prompts) for p in parts),
            "told": next((c.read for c in getattr(found, "coverage", None) or [] if c.document == case["file"]), None),
            "steps": [[s.tool, s.content[:160], s.alert, (s.reason or "")[:160]] for s in found.steps if s.tool or s.alert] if found else [], "notes": found.notes if found else [], "original": found.original if found else None,
            "fell_back": bool(found) and any("could not finish" in note for note in found.notes), "from_encyclopedia": bool(found) and (any(c.collection == "encyclopedia" for c in found.citations) or any(note.startswith("the documents did not hold it") for note in found.notes)),
            "encyclopedia_error": book.error,
            "turns": len(writer.prompts), "seconds": writer.seconds, "error": writer.error, "again": again,
        })
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
        kept = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
        kept[args.name] = {"summary": summary(rows), "rows": rows}
        args.out.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    for shelf_of in books.values():
        shelf_of.close()
    vision.server().stop()
    print(json.dumps(summary(rows), indent=1))


if __name__ == "__main__":
    main()
