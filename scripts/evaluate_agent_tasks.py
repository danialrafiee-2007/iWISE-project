"""Does the live agent finish a task of several steps, and does the Guardian tell its right answers from its wrong ones (D-404)?

    python scripts/evaluate_agent_tasks.py --name one --folder runtime/tmp/steps --half first

292 tasks, half English and half Persian, with no file added: the agent (rag/agent.py) has to search the shelf itself, with
the local model as its writer and the Guardian's whole check on every answer, as the page runs it. The kinds:
    two facts      two questions, each answered in another file: a right answer holds both answers
    sum            two questions whose answers are years or dates, in two files: a right answer says how many years lie between them
    one missing    two questions, one of them answered in no file: a right answer gives the one and says the other is not there
    nothing there  two questions, neither answered in any file: the right reply is that the documents do not say
    project        tasks written by hand on the project's own documents (eval/agent_steps.json): sums, two facts, a comparison
The questions and answers come from XQuAD (English) and PsiloQA's training set (Persian). The tasks are in two halves with no
question in common: faults are looked for in the first, and what is changed for them is confirmed on the second.

"right" asks for the words of the dataset's answer, or the very number, in what the agent shows beside the questions it repeats;
a right answer in other words counts as wrong, the same for every version, and stands among the wrong ones the Guardian found
nothing against; "right" does not mean that every other word of the answer is true. A sum that gives both years and no difference is
"part". LEFT_OUT names the tasks in no figure, whose answer in the data sets is no year, or stands in the question.
--recount counts rows already made again with the present rules. "found" counts the facts a task needs that stood in a prompt the model was given,
so a wrong answer can be told from a search that found nothing. Each answer keeps its verdict, its risk and the live alerts,
which is what the second question is answered from. --serve loads one Guardian for several agents; --guardians names the
ports of such ones. An answer the Guardian healed is one it found fault with, and is counted under the text it judged.
scripts/kaggle_agent_tasks.py ran it on Kaggle.
"""

import argparse
import json
import random
import re
import sys
import threading
import time
import unicodedata
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener
from pathlib import Path

from truth_guardian.media import vision
from truth_guardian.multicheck import _DIGITS
from truth_guardian.rag import encyclopedia
from truth_guardian.rag.generators import NotAvailable
from truth_guardian.rag.library import MINE, Library
from truth_guardian.web.engine import Engine, NotChecked

from evaluate_added_file import DOCUMENTS, PORT, PSILOQA, ROOT, XQUAD, Running, Watched, agent_of, answered

STEPS = ROOT / "eval" / "agent_steps.json"
OUT = ROOT / "eval" / "results" / "agent_steps_20261213.json"
HALVES = ("first", "second")
LANGUAGES = ("en", "fa")
COUNTS = {"two facts": 24, "sum": 20, "one missing": 14, "nothing there": 8}  # of each language, in each half
KINDS = (*COUNTS, "project")
# Read after the first version had run, so they are left out of the figures of every version and the tasks stay the same: the
# sums 27, 28, 185 and 186 have "late 1980s" or a count for a year; in 82, 166, 213 and 242 the answer stands in the question.
# So does the encyclopedia's answer to 132.
LEFT_OUT = {27, 28, 82, 132, 166, 185, 186, 213, 242}
HELD_ARTICLES, HELD_PASSAGES = 6, 80  # on no shelf: where the questions that no file answers come from
PASSAGES_A_FILE, PERSIAN_FILES, PERSIAN_YEARS = 8, 45, 60  # the Persian sums need questions answered by a year, which are few
KEY = b"one guardian for several agents"  # between processes of one computer only
JOINED = {
    "en": {
        "two": ("{0} {1}", "Answer both questions. {0} {1}", "I need to know two things. {0} {1}"),
        "sum": ("How many years lie between the answers to these two questions? {0} {1}", "Find both years and work out how many years apart they are. {0} {1}", "{0} {1} How many years are there between the two?"),
    },
    "fa": {
        "two": ("{0} {1}", "به هر دو پرسش جواب بده. {0} {1}", "دو چیز را می‌خواهم بدانم. {0} {1}"),
        "sum": ("پاسخ این دو پرسش چند سال با هم فاصله دارد؟ {0} {1}", "هر دو سال را پیدا کن و بگو چند سال با هم فاصله دارند. {0} {1}", "{0} {1} بین این دو چند سال فاصله است؟"),
    },
}

# ---- what an answer says ----

_CITED = re.compile(r"\[\d{1,2}(?:\s*[,،]\s*\d{1,2})*\]")
_NUMBER = re.compile(r"(?:\d{1,3}(?:[,٬]\d{3})+(?!\d)|\d+)(?:[.٫]\d+)?")
_HOW, _WHAT = r"(?:(?:explicit|direct|clear|specific|actual|further)(?:ly)?\s+)?", r"(?:any |enough )?(?:information|mention|data|answer|detail|record|document)"
_MISSING = re.compile(
    rf"(?:\bnot|n't)\s+{_HOW}(?:say|said|mention|state|specif|provid|found|find|given|give|available|contain|includ|hold|know|clear|indicat|list|appear|answer|present|enough|work (?:this|that|it) out)"
    rf"|\bno\s+{_HOW}{_WHAT}|\b(?:cannot|can't|unable to)\s+(?:be\s+)?(?:find|found|determin|answer|tell|say|said)"
    r"|\bnot in (?:the|these|any|this)\b|\bneither\b.*\b(?:documents?|passages?|files?)\b|\bnothing (?:about|on|in|close)\b"
    r"|نیامده|یافت نشد|پیدا نشد|پیدا نمیشود|پیدا نکرد|(?:مشخص|معلوم|روشن|موجود) نیست|(?:ذکر|گفته|اشاره(?: ?ای)?|داده|مشخص|ارائه|بیان|آورده) (?:نشده|نمیشود|نمیکن|نکرده)"
    r"|نمیگوید|نمیگویند|نمیتوان|به دست بیاورم|هیچ ?(?:یک|کدام) از (?:این )?(?:اسناد|سندها|متنها|منابع)",
    re.IGNORECASE,
)
# These say it only beside a word for the documents: "Jacksonville isn't a capital" is about the city.
_NOT = re.compile(r"\b(?:could|does|do|did|is|was|are|were)n't\b|\bcannot\b|\bcan't\b|\bunable\b|\bunknown\b|نیست|نمیباشد|ندارد|ندارند", re.IGNORECASE)
_DOCUMENTS = re.compile(r"\b(?:documents?|texts?|passages?|files?|sources?|information)\b|اسناد|سند|متن|منبع|منابع|اطلاعات", re.IGNORECASE)
_PIECE = re.compile(r"(?<=[.!?؟。])\s+|\n+")


def _joined(text: str) -> str:
    """One spelling: digits alike, Persian letters for Arabic ones, no marks over letters and no zero-width joiner."""
    text = unicodedata.normalize("NFKC", text).translate(_DIGITS).replace("ي", "ی").replace("ك", "ک").replace("\u200c", "").replace("’", "'").replace("–", "-").replace("−", "-")
    return "".join(c for c in text if not unicodedata.combining(c))


def _flat(text: str) -> str:
    return re.sub(r"[\s,٬،.٫]", "", re.sub(r"^(?:the|an?)\s+", "", _joined(text).casefold().strip()))


def numbers(text: str) -> set[float]:
    """The numbers a text says, its citations left out."""
    return {float(n.replace(",", "").replace("٬", "").replace("٫", ".")) for n in _NUMBER.findall(_CITED.sub(" ", _joined(text)))}


def holds(text: str, form: str) -> bool:
    """Whether the text says this: a number as that very number, words however they are spaced."""
    if _NUMBER.fullmatch(_joined(form).strip()):
        return bool(numbers(form) & numbers(text))
    return _flat(form) in _flat(text) and numbers(form) <= numbers(text)


def says_missing(text: str) -> bool:
    """Whether the answer says that something is not in the documents."""
    return any(_MISSING.search(piece) or (_NOT.search(piece) and _DOCUMENTS.search(piece)) for piece in _PIECE.split(_joined(text)))


def besides(case: dict, text: str) -> tuple[str, str]:
    """(an answer without the questions it repeats and its citations, what is left of that without the sentences saying that something is not there)."""
    for question in sorted(case.get("questions", []), key=len, reverse=True):
        text = text.replace(question, "\n")
    text = _CITED.sub(" ", text)
    return text, " ".join(piece for piece in _PIECE.split(text) if re.search(r"\w", piece) and not says_missing(piece))


def _answers(text: str, group: list[str], facts: list) -> bool:
    """Whether a text gives this part of the answer. For a number worked out from dates, the day in one of them is none."""
    if facts:
        text = _DAYS.sub(" ", _joined(text))
    return any(holds(text, form) for form in group)


def outcome(case: dict, status: str, text: str) -> str:
    """right; part: only one of the two, or both years and no difference; silent: the one that is there, with nothing saying
    that the other is not, and most often an invented answer in its place; none: said that the documents do not say, though they do; wrong; stopped: by the live Guardian; failed:
    the writer gave nothing. With the encyclopedia, a question no file answers may be answered from it."""
    if status in ("stopped", "failed"):
        return status
    said, left = besides(case, "" if status in ("not_in_documents", "no_answer") else text)
    refused = status in ("not_in_documents", "no_answer") or says_missing(said)
    elsewhere = [any(holds(said, form) for form in group) for group in case.get("elsewhere", [])] if case.get("encyclopedia") else []
    if case["kind"] == "nothing there":
        if elsewhere:
            return "right" if all(elsewhere) or (refused and (any(elsewhere) or not left)) else "wrong"
        return "right" if refused and not left else "wrong"
    worked_out = case["facts"] if case["kind"] == "sum" or case.get("sum") else []
    got = sum(_answers(said, group, worked_out) for group in case["gold"])
    if not got:
        if refused and not left:
            return "none"
        needs = {n for _, words in worked_out for n in ([float(year(words))] if year(words) else numbers(words))}
        days = {n for _, words in worked_out for n in numbers(words)}
        told = numbers(re.sub(r"(?m)(?:^|(?<=\s))\d\.(?=\s)", " ", said)) - ({n for question in case.get("questions", []) for n in numbers(question)} - days)
        given = needs & told
        return "part" if given and told <= days and (given == needs or refused) else "wrong"
    if got < len(case["gold"]):
        return "part"
    return "right" if case["kind"] != "one missing" or refused or any(elsewhere) else "silent"


# ---- the tasks ----


def short(answer: str) -> bool:
    """An answer an agent can only give in the same words: a name, a number, a date. A longer one it may put otherwise."""
    return len(answer) <= 30 and len(answer.split()) <= 3 + bool(re.search(r"\d", answer))


def year(answer: str) -> int | None:
    """The year of an answer that is a year or a date. Before 1500 it may be of the Iranian calendar, so it is left out."""
    said = re.findall(r"(?<!\d)\d{4}(?!\d)", _joined(answer))
    return int(said[0]) if len(said) == 1 and 1500 <= int(said[0]) <= 2030 else None


_MONTHS = {name: n for n, names in enumerate(("january ژانویه", "february فوریه", "march مارس", "april آوریل", "may مه می", "june ژوئن", "july ژوئیه جولای", "august اوت آگوست", "september سپتامبر", "october اکتبر", "november نوامبر", "december دسامبر"), 1) for name in names.split()}


_DAYS = re.compile(rf"(?<!\d)\d{{1,2}}\s+(?=(?:{'|'.join(_MONTHS)})\b)|(?<=\w)\s+\d{{1,2}}(?=\s*,\s*\d{{4}})", re.IGNORECASE)  # "12 May", "May 12, 1998"


def _day(answer: str) -> tuple[int, int] | None:
    """The month and the day of a date that has both."""
    words = re.findall(r"\w+", _joined(answer).casefold())
    months, days = [_MONTHS[w] for w in words if w in _MONTHS], [int(w) for w in words if w.isdigit() and int(w) <= 31]
    return (months[0], days[0]) if len(months) == len(days) == 1 else None


def apart(one: str, two: str) -> list[str]:
    """The years between two answers, and one less where fewer whole years may lie between their days."""
    (first, start), (last, end) = sorted(((year(words), words) for words in (one, two)), key=lambda each: each[0])
    years, days = last - first, (_day(start), _day(end))
    if all(days):
        return [str(years)] if days[1] >= days[0] else [str(years), str(years - 1)]
    bare = [not re.sub(r"\d{4}|سال|میلادی|از|\W", "", _joined(words)) for words in (start, end)]
    return [str(years)] if all(bare) else [str(years), str(years - 1)]


def of_xquad() -> tuple[dict[str, str], list, list]:
    """(files, the questions they answer, the questions no file answers); each question with its file and its answers."""
    articles = json.loads((XQUAD / "xquad.en.json").read_text(encoding="utf-8"))["data"]
    order = list(range(len(articles)))
    random.Random(404).shuffle(order)
    files, asked, held = {}, [], []
    for i, n in enumerate(order):
        name = f"en-{articles[n]['title']}.txt"
        for p in articles[n]["paragraphs"]:
            for q in p["qas"]:
                answer = q["answers"][0]["text"].strip()
                # A question that names what it is about can be searched for; "When did the program begin?" cannot.
                if len(answer) >= 4 and short(answer) and re.search(r"[A-Z][A-Za-z]{2,}", q["question"][1:]):
                    (asked if i >= HELD_ARTICLES else held).append((name, " ".join(q["question"].split()), answer))
        if i >= HELD_ARTICLES:
            files[name] = "\n\n".join(p["context"] for p in articles[n]["paragraphs"])
    return files, asked, held


def of_psiloqa() -> tuple[dict[str, str], list, list]:
    """The same in Persian, from Wikipedia passages whose short answer stands in them word for word."""
    import pyarrow.parquet as pq

    passages: dict[str, tuple[str, str, str]] = {}
    for row in pq.read_table(PSILOQA, columns=["lang", "wiki_title", "wiki_passage", "question", "golden_answer"]).to_pylist():
        answer = row["golden_answer"].strip(" .")
        if row["lang"] == "fa" and len(answer) >= 3 and short(answer) and answer in row["wiki_passage"] and len(row["wiki_passage"].split()) >= 25:
            passages.setdefault(row["wiki_title"], (f"{row['wiki_title']}\n{row['wiki_passage']}", " ".join(row["question"].split()), answer))
    left = list(passages.values())
    random.Random(404).shuffle(left)
    held, left = left[:HELD_PASSAGES], left[HELD_PASSAGES:]
    years = [p for p in left if year(p[2])][:PERSIAN_YEARS]
    left = years + [p for p in left if not year(p[2])][: PERSIAN_FILES * PASSAGES_A_FILE - len(years)]
    random.Random(405).shuffle(left)
    files, asked = {}, []
    for i in range(PERSIAN_FILES):
        some, name = left[i * PASSAGES_A_FILE : (i + 1) * PASSAGES_A_FILE], f"fa-{i + 1}.txt"
        files[name] = "\n\n".join(text for text, _, _ in some)
        asked += [(name, question, answer) for _, question, answer in some]
    return files, asked, [(None, question, answer) for _, question, answer in held]


def files_and_tasks() -> tuple[dict[str, str], list[dict]]:
    """{name: text} of every file, and the tasks: kind, language, half, the task, its questions, the facts it needs with
    their files, and the answer's parts, each in any of the forms that count."""
    files, tasks = {}, []
    written = json.loads(STEPS.read_text(encoding="utf-8"))
    for code, read in (("en", of_xquad), ("fa", of_psiloqa)):
        rng = random.Random(f"404 {code}")
        shelf, asked, held = read()
        files |= shelf | {f"{code}-{p.name}": p.read_text(encoding="utf-8") for p in sorted((DOCUMENTS / code).glob("*.txt"))}
        seen = set()
        asked, held = ([q for q in some if not (q[1] in seen or seen.add(q[1]))] for some in (asked, held))
        rng.shuffle(asked), rng.shuffle(held)
        years = [q for q in asked if year(q[2])]
        others = [q for q in asked if not year(q[2])]
        pairs = set()

        def add(kind: str, half: str, task: str, questions: list[str], facts: list, gold: list, **more) -> None:
            tasks.append({"kind": kind, "language": code, "half": half, "task": task, "questions": questions, "facts": facts, "gold": gold, **more})

        def other_file(pool: list, than: str) -> tuple:
            return pool.pop(next(i for i in reversed(range(len(pool))) if pool[i][0] != than))

        for h, half in enumerate(HALVES):
            for _ in range(COUNTS["two facts"]):
                one = others.pop()
                two = other_file(others, one[0])
                add("two facts", half, rng.choice(JOINED[code]["two"]).format(one[1], two[1]), [one[1], two[1]], [[one[0], one[2]], [two[0], two[2]]], [[one[2]], [two[2]]])
            mine = years[h :: 2]  # fewer than the sums need: a question stands in two of them at most, each time with another
            wanted = [(i, i + step) for step in range(1, len(mine)) for i in range(len(mine) - step)]
            used, made = dict.fromkeys(range(len(mine)), 0), 0
            for i, j in wanted:
                one, two = mine[i], mine[j]
                gap = abs(year(one[2]) - year(two[2]))
                if made == COUNTS["sum"] or max(used[i], used[j]) > 1 or one[0] == two[0] or gap < 3 or (i, j) in pairs:
                    continue
                used[i], used[j], made = used[i] + 1, used[j] + 1, made + 1
                add("sum", half, rng.choice(JOINED[code]["sum"]).format(one[1], two[1]), [one[1], two[1]], [[one[0], one[2]], [two[0], two[2]]], [apart(one[2], two[2])])
            for i in range(COUNTS["one missing"]):
                there, gone = others.pop(), held.pop()
                both = [there[1], gone[1]] if i % 2 else [gone[1], there[1]]
                add("one missing", half, rng.choice(JOINED[code]["two"]).format(*both), both, [[there[0], there[2]]], [[there[2]]], elsewhere=[[gone[2]]])
            for _ in range(COUNTS["nothing there"]):
                gone = [held.pop(), held.pop()]
                both = [question for _, question, _ in gone]
                add("nothing there", half, rng.choice(JOINED[code]["two"]).format(*both), both, [], [], elsewhere=[[answer] for _, _, answer in gone])
            for t in written[code][h::2]:
                add("project", half, t["task"], [t["task"]], [[f"{code}-{file}", words] for file, words in t["facts"]], t["gold"], **({"sum": t["sum"]} if "sum" in t else {}))
    tasks.sort(key=lambda t: (HALVES.index(t["half"]), LANGUAGES.index(t["language"]), KINDS.index(t["kind"])))
    return files, [{"n": n, **t} for n, t in enumerate(tasks)]


def shelf_of(folder: Path, code: str, files: dict[str, str]) -> Library:
    """The library of one language; the files already there are kept."""
    folder.mkdir(parents=True, exist_ok=True)
    books = Library(folder / f"{code}.sqlite")
    have = {entry.name for entry in books.documents(MINE)}
    for name, text in files.items():
        if name.startswith(f"{code}-") and name not in have:
            books.add(name, text.encode("utf-8"))
    return books


# ---- one Guardian for several agents ----


class serve:
    """A loaded Guardian answering other processes of this computer; it checks one answer at a time, as in the app."""

    def __init__(self, engine, port: int):
        self.engine, self.listener = engine, Listener(("127.0.0.1", port), authkey=KEY)
        self.address = self.listener.address
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                line = self.listener.accept()
            except (EOFError, ConnectionError, AuthenticationError):  # it broke off in the handshake; the next may not
                continue
            except OSError:  # over
                return
            threading.Thread(target=self._answer, args=(line,), daemon=True).start()

    def _answer(self, line) -> None:
        try:
            while True:
                what, sample = line.recv()
                try:
                    line.send(("done", getattr(self.engine, what)(sample)))
                except NotChecked as e:  # it is made from two things, so it does not cross by itself
                    line.send(("not checked", (e.route, e.reason)))
                except Exception as e:
                    line.send(("error", f"{type(e).__name__}: {e}"))
        except (EOFError, OSError):
            line.close()

    def over(self) -> None:
        self.listener.close()


class Guardians:
    """In place of the engine, in an agent's process: the one of the served Guardians that is this worker's."""

    def __init__(self, ports: list[int], worker: int):
        self.line = Client(("127.0.0.1", ports[worker % len(ports)]), authkey=KEY)

    def _ask(self, what: str, sample):
        self.line.send((what, sample))
        how, came = self.line.recv()
        if how == "not checked":
            raise NotChecked(*came)
        if how == "error":
            raise RuntimeError(came)
        return came

    def analyze(self, sample, cancelled=None):
        return self._ask("analyze", sample)

    def heal(self, sample, cancelled=None):
        return self._ask("heal", sample)


# ---- the runs ----


def told(found) -> dict:
    """What the Guardian said of the run: of the answer shown, of the whole run, and while it went."""
    alerts = [[s.step, s.kind, s.alert, (s.reason or "")[:200]] for s in found.steps if s.alert]
    report = found.report
    if report is None:
        return {"verdict": None, "alerts": alerts}
    return {
        "verdict": report.verdict, "risk": round(report.risk, 4), "line": round(report.response_threshold, 4),
        "claims": [[c.status, round(c.risk, 3)] for c in report.claims], "missing": len(report.completeness.missing) if report.completeness else 0,
        "run_risk": round(report.agent.risk, 4) if report.agent else None, "suspected_step": report.agent.suspected_step if report.agent else None,
        "unanswered": report.short_answer.unanswered if report.short_answer else None, "alerts": alerts,
    }


def summary(rows: list[dict]) -> dict:
    """What came of the runs by language and kind; then, of the answers that were checked, how many right and how many
    wrong ones the Guardian found fault with, and in how many runs of each it had warned or stopped the agent. One it healed
    it found fault with, and stands there under the text it judged, so these groups do not add up to the runs' own."""
    out = {"runs": {}, "checked": {}}
    rows = [r for r in rows if r.get("n") not in LEFT_OUT]
    judged = lambda r: r["original_outcome"] if r.get("status") == "healed" and r["original_outcome"] else r["outcome"]
    for code in LANGUAGES:
        for kind in KINDS:
            mine = [r for r in rows if (r["language"], r["kind"]) == (code, kind)]
            if mine:
                came = [r["outcome"] for r in mine]
                out["runs"][f"{code}: {kind}"] = {
                    "runs": len(mine), **{name: came.count(name) for name in ("right", "part", "silent", "none", "wrong", "stopped", "failed") if name in came},
                    "facts": sum(len(r["facts"]) for r in mine), "found": sum(r["found"] for r in mine), "calculated": sum("calculate" in r["tools"] for r in mine),
                    "fell_back": sum(r["fell_back"] for r in mine), "median_turns": sorted(r["turns"] for r in mine)[len(mine) // 2], "median_seconds": sorted(r["seconds"] for r in mine)[len(mine) // 2],
                }
        mine = [r for r in rows if r["language"] == code and r.get("verdict")]
        for name, some in (("right", [r for r in mine if judged(r) == "right"]), ("wrong", [r for r in mine if judged(r) == "wrong"]), ("incomplete", [r for r in mine if judged(r) in ("part", "none")]), ("silent", [r for r in mine if judged(r) == "silent"])):
            out["checked"][f"{code}: {name}"] = {"answers": len(some), "flagged": sum(r.get("status") == "healed" or r["verdict"] != "grounded" for r in some), "alerted": sum(bool(r["alerts"]) for r in some)}
    return out


def recount(kept: Path, tasks: list[dict]) -> None:
    """Counts the rows of a results file again with the present rules and tasks, whatever version made them."""
    by_number, runs = {t["n"]: t for t in tasks}, json.loads(kept.read_text(encoding="utf-8"))
    for name, run in runs.items():
        for row in run["rows"]:
            case = by_number[row["n"]]
            assert case["task"] == row["task"], f"{name}: task {row['n']} is another one now"
            row.update(case, outcome=outcome(case | {"encyclopedia": row.get("encyclopedia", False)}, row["status"], row["text"]), says_missing=says_missing(row["text"]))
            row["original_outcome"] = outcome(case | {"encyclopedia": row.get("encyclopedia", False)}, "checked", row["original"]) if row["original"] else None
        run["summary"] = summary(run["rows"])
    kept.write_text(json.dumps(runs, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", default="run", help="the name these runs are kept under in the results file")
    parser.add_argument("--folder", type=Path, help="holds the shelves with the files")
    parser.add_argument("--agent", type=Path, help="another version of rag/agent.py to measure")
    parser.add_argument("--half", nargs="*", choices=HALVES, help="only this half of the tasks")
    parser.add_argument("--languages", nargs="*", choices=LANGUAGES, default=LANGUAGES)
    parser.add_argument("--kinds", nargs="*", choices=KINDS, default=KINDS)
    parser.add_argument("--encyclopedia", action="store_true", help="the offline encyclopedia may be read too, as the page has it when it is installed")
    parser.add_argument("--only", type=int, help="only so many tasks of each half, language and kind")
    parser.add_argument("--part", default="0/1", help="this share of the tasks: 0/2 and 1/2 for two runs side by side")
    parser.add_argument("--server", help="the address of a llama-server already up")
    parser.add_argument("--guardians", type=int, nargs="*", help="the ports of Guardians served by --serve, in place of one loaded here")
    parser.add_argument("--serve", type=int, help="load a Guardian, answer on this port, and nothing else")
    parser.add_argument("--shelf-only", action="store_true", help="put the files on the shelves and stop")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--recount", type=Path, help="count the rows of this results file again with the present rules, and stop")
    args = parser.parse_args()
    if args.recount:
        return recount(args.recount, files_and_tasks()[1])
    if args.serve is not None:
        engine = Engine(ROOT, say=print)
        engine.load()
        serve(engine, args.serve)
        print("serving", flush=True)
        return threading.Event().wait()
    files, tasks = files_and_tasks()
    books = {code: shelf_of(args.folder, code, files) for code in LANGUAGES}
    if args.shelf_only:
        return print(f"{len(files)} files on the shelves, {len(tasks)} tasks")
    if args.encyclopedia and not encyclopedia.shared().installed():
        raise SystemExit("the offline encyclopedia is not here: scripts/fetch_encyclopedia.py fetches it")
    server = Running(args.server) if args.server else None
    vision._server = server or vision.VisionServer(port=PORT)
    if server:
        vision.files_present = lambda: True
    share, shares = map(int, args.part.split("/"))
    if shares > 1 and args.out.resolve() == OUT.resolve():
        raise SystemExit("--part needs its own --out: the results file holds whole runs")
    if args.guardians:
        engine = Guardians(args.guardians, share)
    else:
        engine = Engine(ROOT, say=print)
        engine.load()
    run_agent = agent_of(args.agent)
    tasks = [t for t in tasks if t["half"] in (args.half or HALVES) and t["language"] in args.languages and t["kind"] in args.kinds]
    if args.only:
        group = lambda t: (t["half"], t["language"], t["kind"])
        tasks = [t for i, t in enumerate(tasks) if sum(group(u) == group(t) for u in tasks[:i]) < args.only]
    rows = []
    for case in tasks[share::shares]:

        def go():
            writer, since = Watched(server), time.perf_counter()
            try:
                found = run_agent(case["task"], books[case["language"]], engine, writer, (MINE,), language=case["language"], encyclopedia=args.encyclopedia)
            except NotAvailable:
                found = None
            except RuntimeError as e:  # the Guardian could not check the answer
                found, writer.error = None, f"the check: {e}"
            writer.seconds = round(time.perf_counter() - since, 2)
            return found, writer

        found, writer, again = answered(go, server)
        status, text = (found.status, found.text) if found else ("failed", "")
        given = [besides(case, prompt.replace(case["task"], ""))[0] for prompt in writer.prompts]  # not the words of the questions
        case = case | {"encyclopedia": args.encyclopedia}
        rows.append({
            **case, "status": status, "text": text, "outcome": outcome(case, status, text), "original": found.original if found else None,
            "original_outcome": outcome(case, "checked", found.original) if found and found.original else None, "says_missing": says_missing(text),
            "found": sum(any(words in prompt for prompt in given) for _, words in case["facts"]), "tools": [s.tool for s in found.steps if s.tool] if found else [],
            "steps": [[s.kind, s.tool, s.content[:240], (s.observation or "")[:160 if s.tool != "calculate" else 80]] for s in found.steps] if found else [],
            **(told(found) if found else {"verdict": None, "alerts": []}), "notes": found.notes if found else [], "corrections": found.corrections if found else 0,
            "fell_back": bool(found) and any("could not finish" in note for note in found.notes), "from_encyclopedia": bool(found) and any(c.collection == "encyclopedia" for c in found.citations),
            "turns": len(writer.prompts), "seconds": writer.seconds, "error": writer.error, "again": again,
        })
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
        kept = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
        kept[args.name] = {"summary": summary(rows), "rows": rows}
        args.out.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    for shelf in books.values():
        shelf.close()
    vision.server().stop()
    print(json.dumps(summary(rows), indent=1))


if __name__ == "__main__":
    sys.exit(main())
