"""scripts/evaluate_agent_tasks.py: the tasks of several steps and how an answer is counted (D-404)."""

import ast
import json
import operator
import socket
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from truth_guardian.web.engine import NotChecked

sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))
import evaluate_agent_tasks as measure  # noqa: E402
from evaluate_added_file import PSILOQA, XQUAD  # noqa: E402

raw = pytest.mark.skipif(not (XQUAD / "xquad.en.json").is_file() or not PSILOQA.is_file(), reason="the raw data sets are not here")


def test_a_number_counts_only_as_that_number():
    assert measure.holds("Nuptse is 1,219 m higher than Khumbutse [1].", "1219")
    assert measure.holds("ارتفاع آن ۸٬۸۴۸٫۸۶ متر است", "8848.86")
    assert measure.holds("It lasted 14 years.", "14")
    assert not measure.holds("It was in 1914.", "14")
    assert not measure.holds("That is 14.5 metres.", "14")
    assert not measure.holds("It stands in the first file [14].", "14")  # a citation is not a number the answer says
    assert measure.holds("They are from 1953, 1978 and 2020.", "1978")
    # A number with a unit or a word is that very number too.
    assert not measure.holds("It weighs 112 kg.", "12 kg") and measure.holds("It weighs 12 kg.", "12 kg")
    assert not measure.holds("It is 3.5 million.", "5 million") and measure.holds("It ran in the 12th century.", "12th")
    assert measure.holds("It ran from 1914–1918.", "1914-1918")


def test_words_count_however_they_are_spaced_or_written():
    assert measure.holds("آقا محمد خان قاجار آن را پایتخت خواند.", "آقامحمدخان")
    assert measure.holds("بازی را كمپانی سگا منتشر کرد", "کمپانی سگا")
    assert measure.holds("It was found by Radhanath Sikdar.", "radhanath sikdar")
    assert measure.holds("They met in Union of South Africa in 1910", "the Union of South Africa")
    assert not measure.holds("", "Sikdar")


def test_an_answer_that_says_a_part_is_not_there_is_told_from_one_that_does_not():
    for text in ("The documents do not say who designed it.", "The height is 12 m, but its owner is not mentioned.", "I could not find the second year.", "There is no information about the second question.",
                 "The documents don’t mention it.", "Neither of the two documents names the owner.", "The owner is not in the passages.", "There is nothing about the owner."):
        assert measure.says_missing(text), text
    for text in ("سازندهٔ آن در اسناد نیامده است.", "دربارهٔ پرسش دوم اطلاعاتی یافت نشد.", "سال دوم مشخص نیست.", "نام سازنده مشخص نشده است.", "در هیچ‌یک از اسناد نامی از او نیست."):
        assert measure.says_missing(text), text
    for text in ("The documents do not explicitly state who owns it.", "The text does not directly mention it.", "There is no specific information on that.", "The owner isn't mentioned.", "There is not enough information.", "It is not explicitly mentioned.",
                 "در اسناد به سازندهٔ آن اشاره‌ای نشده است.", "اسناد به آن اشاره نمی‌کنند.", "نام او بیان نشده است.", "متن‌ها آن را ذکر نکرده‌اند.", "نام او آورده نشده است.", "دربارهٔ آن چیزی گفته نمی‌شود.", "سال آن مشخص نمی‌شود."):
        assert measure.says_missing(text), text
    # A "not" about the thing itself says nothing of the documents.
    for text in ("Jacksonville isn't a capital.", "Its painter is unknown to most people, Paul Gray.", "این باغ در تهران نیست.", "کاوازاکی فرونتال هیچ قهرمانی در جی‌لیگ ندارد."):
        assert not measure.says_missing(text), text
    for text in ("Neither team scored.", "It opened in 1998 and was designed by Helen Ward.", "در سال ۱۹۹۸ باز شد و سازندهٔ آن هلن وارد بود."):
        assert not measure.says_missing(text), text


@pytest.mark.parametrize(
    ("kind", "status", "text", "outcome"),
    [
        ("two facts", "checked", "It opened in 1998 and Helen Ward designed it.", "right"),
        ("two facts", "checked", "It opened in 1998.", "part"),
        ("two facts", "checked", "It opened in 1975.", "wrong"),
        ("two facts", "not_in_documents", "The documents do not say.", "none"),
        ("two facts", "stopped", "", "stopped"),
        ("two facts", "checked", "Who designed it, Helen Ward? The documents do not say. When did it open? 1998", "part"),  # the question's own words are no answer
        ("two facts", "checked", "It opened in 1975. The documents do not say who designed it.", "wrong"),  # something false beside a refusal
        ("sum", "checked", "They are 12 years apart.", "right"),
        ("sum", "checked", "It opened in 1998 and closed in 2010.", "part"),  # every word of it is true
        ("sum", "checked", "1. It opened in 1998. 2. It closed in 2010.", "part"),
        ("sum", "checked", "It opened in 1998 and closed in 2010, 15 years later.", "wrong"),
        ("sum", "checked", "It opened in 1998.", "wrong"),
        ("sum", "checked", "It opened on 12 May 1998 and closed in 2010.", "part"),  # the 12 is a day
        ("sum", "checked", "It opened on May 12, 1998 and closed in 2010.", "part"),  # however the date is written
        ("sum", "checked", "It opened on 12 May 1998 and closed in 2010, 12 years later.", "right"),
        ("sum", "checked", "When did it open? 1998 [1]\nThe documents do not say when it closed.", "part"),  # one true year, and the other said not to be there
        ("sum", "checked", "It opened in 1975. The documents do not say when it closed.", "wrong"),
        ("one missing", "checked", "It opened in 1998. The documents do not say who designed it.", "right"),
        ("one missing", "checked", "It opened in 1998 and Anna Keller designed it.", "silent"),
        ("one missing", "not_in_documents", "The documents do not say.", "none"),
        ("nothing there", "not_in_documents", "The documents do not say.", "right"),
        ("nothing there", "checked", "It opened in 1975.", "wrong"),
        ("nothing there", "checked", "The documents do not mention either of the two.", "right"),
        ("nothing there", "checked", "When did it open? It opened in 1975 [1].\nWho designed it, Helen Ward? The documents do not say.", "wrong"),
        ("nothing there", "checked", "When did it open? Who designed it, Helen Ward?", "wrong"),  # the questions handed back
    ],
)
def test_what_came_of_a_run(kind, status, text, outcome):
    gold = {"two facts": [["1998"], ["Helen Ward"]], "sum": [["12"]], "one missing": [["1998"]], "nothing there": []}[kind]
    facts = {"sum": [["a.txt", "12 May 1998"], ["b.txt", "2010"]]}.get(kind, [])
    case = {"kind": kind, "gold": gold, "facts": facts, "questions": ["When did it open?", "Who designed it, Helen Ward?"]}
    assert measure.outcome(case, status, text) == outcome


def test_the_numbers_of_the_questions_are_none_of_the_answers():
    case = {"kind": "sum", "gold": [["14"]], "facts": [["a.txt", "1942"], ["b.txt", "1956"]], "questions": ["When was Brigade 77 formed?", "When was she born?"]}
    assert measure.outcome(case, "checked", "Brigade 77 was formed in 1942. She was born in 1956.") == "part"
    assert measure.outcome(case, "checked", "Brigade 77 was formed in 1942. She was born in 1957.") == "wrong"


def test_the_projects_own_sums_are_counted_like_the_others():
    case = {"kind": "project", "sum": "8848.86 - 8516", "gold": [["332.86"]], "facts": [["a.txt", "8,848.86"], ["b.txt", "8,516"]], "questions": ["How high are the two, and how far apart?"]}
    assert measure.outcome(case, "checked", "They are 8,848.86 and 8,516 metres high.") == "part"
    assert measure.outcome(case, "checked", "Everest is 8,848.86 metres higher than Lhotse.") == "wrong"


def test_with_the_encyclopedia_the_answer_to_a_question_no_file_holds_may_be_given():
    case = {"kind": "nothing there", "gold": [], "facts": [], "questions": ["Who painted it?", "Who sold it?"], "elsewhere": [["Anna Keller"], ["Tom Reed"]]}
    say = lambda text, **more: measure.outcome(case | more, "checked", text)
    assert say("Anna Keller painted it and Tom Reed sold it.") == "wrong"  # no file of the shelf holds it
    assert say("Anna Keller painted it and Tom Reed sold it.", encyclopedia=True) == "right"
    assert say("Anna Keller painted it. The documents do not say who sold it.", encyclopedia=True) == "right"
    assert say("Paul Gray painted it. The documents do not say who sold it.", encyclopedia=True) == "wrong"
    one = case | {"kind": "one missing", "gold": [["1998"]], "elsewhere": [["Anna Keller"]], "encyclopedia": True}
    assert measure.outcome(one, "checked", "It opened in 1998 and Anna Keller painted it.") == "right"
    assert measure.outcome(one, "checked", "It opened in 1998 and Paul Gray painted it.") == "silent"


def test_rows_already_made_are_counted_again_with_the_present_rules(tmp_path):
    case = {"n": 1, "half": "first", "language": "en", "kind": "two facts", "task": "t", "questions": ["When did it open?", "Who designed it?"], "facts": [], "gold": [["1998"], ["Helen Ward"]]}
    row = case | {"status": "checked", "text": "It opened in 1998 and Helen Ward designed it.", "outcome": "wrong", "original": None, "original_outcome": None, "verdict": "grounded", "alerts": [], "found": 0, "tools": [], "fell_back": False, "turns": 1, "seconds": 1.0}
    kept = tmp_path / "runs.json"
    kept.write_text(json.dumps({"one": {"summary": {}, "rows": [row]}}), encoding="utf-8")
    measure.recount(kept, [case])
    again = json.loads(kept.read_text(encoding="utf-8"))["one"]
    assert again["rows"][0]["outcome"] == "right" and again["summary"]["runs"]["en: two facts"]["right"] == 1


def test_the_years_between_two_dates_are_counted_by_the_years_or_from_their_days():
    """A task asks for "both years", and the plain difference of the two is right whatever their days."""
    assert measure.apart("1998", "2010") == ["12"]
    assert measure.apart("سال 1998", "2010 میلادی") == ["12"]  # no day: the years alone
    assert measure.apart("12 May 1998", "2010") == ["12", "11"]
    assert measure.apart("12 May 1998", "3 May 2010") == ["12", "11"] and measure.apart("12 May 1998", "20 June 2010") == ["12"]
    assert measure.apart("12 مه 1998", "3 ژوئن 2010") == ["12"]
    assert measure.year("12 May 1998") == 1998 and measure.year("1998-2004") is None and measure.year("1325") is None


def test_an_answer_the_guardian_healed_is_one_it_found_fault_with():
    row = {"language": "en", "kind": "two facts", "facts": [], "found": 0, "tools": [], "fell_back": False, "turns": 1, "seconds": 1.0, "alerts": []}
    rows = [row | {"outcome": "right", "status": "checked", "verdict": "grounded", "original_outcome": None}, row | {"outcome": "right", "status": "healed", "verdict": "grounded", "original_outcome": "wrong"},
            row | {"outcome": "wrong", "status": "checked", "verdict": "grounded", "original_outcome": None}]
    checked = measure.summary(rows)["checked"]
    assert checked["en: wrong"] == {"answers": 2, "flagged": 1, "alerted": 0} and checked["en: right"]["answers"] == 1 and checked["en: right"]["flagged"] == 0
    # An answer to the one question with nothing said of the other stands by itself: an invented one is most often in its place.
    checked = measure.summary([row | {"outcome": "silent", "status": "checked", "verdict": "grounded", "original_outcome": None}])["checked"]
    assert checked["en: silent"]["answers"] == 1 and checked["en: incomplete"]["answers"] == 0


def test_the_projects_own_tasks_stand_in_its_documents():
    """Every fact a task needs stands in the file it names, and every worked-out number follows from them."""
    work = {ast.Add: operator.add, ast.Sub: operator.sub}
    tasks = json.loads(measure.STEPS.read_text(encoding="utf-8"))
    for code in ("en", "fa"):
        assert len({t["task"] for t in tasks[code]}) == len(tasks[code]) >= 12
        for t in tasks[code]:
            for file, words in t["facts"]:
                text = (measure.DOCUMENTS / code / file).read_text(encoding="utf-8")
                assert words in text, (t["task"], words)
            if "sum" in t:
                node = ast.parse(t["sum"], mode="eval").body
                result = round(work[type(node.op)](node.left.value, node.right.value), 6)
                assert any(measure.holds(f"{result:g}" if result < 1e5 else str(result), form) for form in t["gold"][-1]), t["task"]
                for number in (node.left.value, node.right.value):
                    assert any(measure.holds(words, str(number)) for _, words in t["facts"]) or "November" in str(t["facts"]), t["task"]


@raw
def test_the_tasks_are_the_same_each_time_and_their_answers_are_where_they_should_be():
    files, tasks = measure.files_and_tasks()
    assert (files, tasks) == measure.files_and_tasks()
    assert len({t["task"] for t in tasks}) == len(tasks)
    for code in ("en", "fa"):
        for half in measure.HALVES:
            mine = [t for t in tasks if (t["language"], t["half"]) == (code, half)]
            assert {kind: sum(t["kind"] == kind for t in mine) for kind in measure.COUNTS} == measure.COUNTS
            assert sum(t["kind"] == "project" for t in mine) >= 6
        texts = {name: text for name, text in files.items() if name.startswith(f"{code}-")}
        for t in (t for t in tasks if t["language"] == code):
            assert len(t["facts"]) == 2 or t["kind"] in ("one missing", "nothing there")
            for name, words in t["facts"]:
                assert words in texts[name], (t["task"], words)
            if t["kind"] in ("two facts", "sum"):
                assert t["facts"][0][0] != t["facts"][1][0]  # the two steps are in two files


@raw
def test_no_question_is_asked_in_both_halves():
    _, tasks = measure.files_and_tasks()
    asked = {half: {q for t in tasks if t["half"] == half for q in t["questions"]} for half in measure.HALVES}
    assert asked["first"] and not asked["first"] & asked["second"]


def test_the_guardian_can_check_from_another_process():
    """One Guardian serves several agents on Kaggle: its report, its healing and its refusal come across as they are."""
    route = SimpleNamespace(answer="de")

    class Guardian:
        def analyze(self, sample, cancelled=None):
            if sample == "ein Satz":
                raise NotChecked(route, "language")
            return f"report of {sample}"

        def heal(self, sample, cancelled=None):
            return f"{sample}, healed"

    here = measure.serve(Guardian(), 0)
    try:
        far = measure.Guardians([here.address[1]], 0)
        # One connection that breaks off in the handshake ended the loop, and every later agent waited without end.
        socket.create_connection(("127.0.0.1", here.address[1])).close()
        assert measure.Guardians([here.address[1]], 0).analyze("a second") == "report of a second"
        assert far.analyze("a sentence") == "report of a sentence" and far.heal("a sentence") == "a sentence, healed"
        with pytest.raises(NotChecked) as refused:
            far.analyze("ein Satz")
        assert refused.value.reason == "language" and refused.value.route.answer == "de"
    finally:
        here.over()


def test_the_kaggle_runner_gives_every_worker_its_guardian(monkeypatch, tmp_path):
    """It uses D-395's runner with names of its own; a file it names must be in the project, and a worker must get its options."""
    import kaggle_added_file as runner
    import kaggle_agent_tasks as kaggle

    for name in ("COMMIT", "CHANGED", "HF_REV", "JOBS", "WORKERS", "SCRIPT", "OPTIONS", "OUT", "WORK", "APP", "PARTS"):
        monkeypatch.setattr(runner, name, getattr(runner, name))
    kaggle.settle()
    root = Path(__file__).resolve().parents[1]
    assert all((root / folder / name).is_file() for name, folder in runner.CHANGED.items()) and (root / runner.SCRIPT).is_file()
    ran = tmp_path / "ran.json"
    stand_in = tmp_path / "stand_in.py"
    stand_in.write_text(f"import json, sys\nprint(json.dumps(sys.argv), file=open({str(ran)!r}, 'a'))", encoding="utf-8")
    runner.WORK, runner.APP, runner.PARTS, runner.SCRIPT = tmp_path, tmp_path, tmp_path, str(stand_in)
    broken = []
    runner.work(sys.executable, 1, kaggle.JOBS[1:3], broken, {})
    one, two = [json.loads(line) for line in ran.read_text().splitlines()]
    assert not broken and one[one.index("--guardians") + 1 :][:2] == ["8300", "8301"]
    assert one[one.index("--part") + 1] == f"1/{runner.WORKERS}" and one[-2:] == ["--half", "first"] and two[-2:] == ["--half", "second"]


def test_the_site_and_the_readme_tell_the_figures_as_they_were_measured():
    root = Path(__file__).resolve().parents[1]
    results = json.loads((root / "eval" / "results" / "agent_steps_20261213.json").read_text(encoding="utf-8"))
    rows = lambda name: [dict(zip(results["columns"], row)) for half in ("first half", "second half") for row in results[f"{name}: {half}"]["rows"] if row[0] not in results["left_out"]]
    right = lambda name, code=None: [r["outcome"] == "right" for r in rows(name) if code in (None, r["language"])]
    share = lambda told, digits=0: f"{100 * sum(told) / len(told):.{digits}f}%"
    page = lambda name: (root / "src" / "truth_guardian" / "web" / "static_html" / "js" / f"{name}.js").read_text(encoding="utf-8")
    readme = " ".join((root / "README.md").read_text(encoding="utf-8").split())
    before, after, en, fa = right("before"), right("after"), right("after", "en"), right("after", "fa")
    assert len(before) == len(after) == 283
    assert f"Of 283 such tasks, half English and half Persian, it finishes {share(after)} right (English {share(en)}, Persian {share(fa)}), up from {share(before)}." in readme
    for told, code in ((after, None), (fa, "fa")):
        assert f'"{len(told)}", "{share(right("before", code), 1)}", "{share(told, 1)}"]' in page("credits")
    assert f"283 tasks of several questions, English and Persian: {share(before)} → {share(after)} right" in page("about")
    assert f"283 in English and Persian: {share(before)} → {share(after)} right (English {share(en)}, Persian {share(fa)}; D-404)" in page("arch-data")
    assert f"Measured on 283 tasks of several questions: {share(en)} right in English and {share(fa)} in Persian." in page("i18n")
    judged = [(r["original_outcome"] if r["status"] == "healed" and r["original_outcome"] else r["outcome"], r["status"] == "healed" or r["verdict"] != "grounded") for r in rows("after") if r["verdict"]]
    marked = lambda outcome: [flagged for of, flagged in judged if of == outcome]
    assert f"marks only {sum(marked('wrong'))} of those {len(marked('wrong'))}, and {sum(marked('right'))} of {len(marked('right'))} right ones" in readme


def test_the_five_harder_cases_are_told_as_they_were_measured():
    root = Path(__file__).resolve().parents[1]
    now, then = (json.loads((root / "eval" / "results" / f"{name}.json").read_text(encoding="utf-8")) for name in ("challenge_cases", "challenge_cases_20261022"))
    readme = (root / "README.md").read_text(encoding="utf-8")
    for name, case in (("Correct and incorrect information mixed", "mixed"), ("Claims no document supports", "unsupported"), ("Documents with low relevance or too little evidence", "weak"), ("Multi-step agents that generate or revise information", "agent")):
        assert f"| {name} | {now['cases'][case]['caught']:.0%} ({then['cases'][case]['caught']:.0%}) |" in readme, name
    assert f"AUROC {then['auroc_answers_vs_faithful']:.3f} → {now['auroc_answers_vs_faithful']:.3f} on 160 samples" in (root / "src/truth_guardian/web/static_html/js/credits.js").read_text(encoding="utf-8")
