"""Several samples checked together, kept apart and compared (web/groups.py, D-400)."""

import inspect
import json
import re
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_web_api import EN, FA, FakeEngine, events

from truth_guardian.web import groups
from truth_guardian.web.app import create_app
from truth_guardian.web.engine import ROOT, Cancelled
from truth_guardian.web.examples import ExampleStore

ANNE = "Anne Frank was a German-born Jewish girl who kept a diary while hiding in Amsterdam. She died in Bergen-Belsen in 1945."
BRIDGE = "The Old Harbour Bridge was opened in 1932. Its steel arch spans 503 metres across the bay."


@pytest.fixture
def engine():
    return FakeEngine()


@pytest.fixture
def client(engine, tmp_path, monkeypatch):
    """The app as its owner opens it, on this computer; the groups go to the test's own folder."""
    monkeypatch.setattr(groups, "FOLDER", tmp_path / "groups")
    with TestClient(create_app(engine, ExampleStore(ROOT), load=False), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as c:
        yield c


def file(text, name=None, own=True):
    return {"name": name, "own": own, "parts": [text]}


def sample(key, answer, *files, **more):
    return {"key": key, "answer": answer, "files": list(files), **more}


def check(client, files, samples, run=None, **more):
    body = {"files": files, "samples": samples, "run": [s["key"] for s in samples] if run is None else run, **more}
    response = client.post("/api/groups/check", json=body)
    assert response.status_code == 200, response.text
    return events(response)


def jsonl(*lines):
    return "\n".join(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in lines)


# ---- The file of samples ----

def test_a_whole_sample_is_read_from_a_line_whatever_its_parts_are_called():
    read = groups.read(jsonl(
        {"question": "When did she die?", "documents": [{"title": "diary", "text": ANNE}], "answer": "She died in 1945.", "evidence": "She died in Bergen-Belsen in 1945.", "label": "grounded"},
        "",
        {"query": "When?", "context": ANNE, "response": "She died in 2022.", "hallucinated": True, "type": "wrong year"},
        {"prompt": "How long is it?", "retrieved_documents": [BRIDGE, ANNE], "ai_answer": "It is 503 metres long."},
    ))
    first, second, third = read["samples"]
    assert read["faults"] == [] and [s["line"] for s in read["samples"]] == [1, 3, 4] and [s["key"] for s in read["samples"]] == [0, 1, 2]
    assert first["evidence"] == ["She died in Bergen-Belsen in 1945."] and first["label"] == "grounded"
    assert (second["question"], second["answer"], second["label"], second["kind"]) == ("When?", "She died in 2022.", "hallucinated", "wrong year")
    assert [read["files"][i]["parts"] for i in third["files"]] == [[BRIDGE], [ANNE]] and third["label"] is None
    assert [f["name"] for f in read["files"]] == ["diary", None, None] and second["files"] == [third["files"][1]]  # one text, kept once


def test_the_project_s_own_samples_are_read_with_their_agent_log():
    line = {"id": "x", "question": "When?", "documents": [{"id": "step1", "text": EN, "source": "step 1 tool output"}], "answer": "In 1950.",
            "agent_log": [{"step": 1, "kind": "action", "content": "search('museum')", "tool": "search", "observation": EN}, {"step": 3, "kind": "answer", "content": "In 1950."}],
            "labels": {"response": "hallucinated", "spans": [], "category": "Retrieval"}, "meta": {"dataset": "x"}}
    read = groups.read(jsonl(line))
    found = read["samples"][0]
    assert [(s["step"], s["kind"], s["observation"]) for s in found["steps"]] == [(1, "action", EN), (3, "answer", None)]
    assert found["files"] == [] and read["files"] == []  # the tool's output is the step's own, not told twice
    assert (found["label"], found["kind"]) == ("hallucinated", "Retrieval")


def test_an_agent_s_chat_log_gives_its_tools_outputs_as_sources_and_its_last_answer():
    log = [{"role": "assistant", "content": "I look it up."}, {"role": "tool", "content": EN}, {"role": "final", "content": "It opened in 1950."}]
    found = groups.read(jsonl({"logs": log}))["samples"][0]
    assert found["answer"] == "It opened in 1950." and [s["kind"] for s in found["steps"]] == ["thought", "observation", "answer"]
    made = groups.sample_of(groups.SampleOf.model_validate({k: found[k] for k in groups.SampleOf.model_fields}), [])
    assert [d.text for d in made.documents] == [EN]


def test_a_line_that_is_no_sample_says_why_and_the_others_are_read():
    read = groups.read(jsonl(
        "{not json", [1, 2], {"question": "When?"}, {"answer": "!!!"}, {"answer": "a " * 3_000}, {"answer": "Yes it is.", "steps": [1]},
        {"answer": "Yes it is.", "evidence": ["x"] * 11}, {"answer": "The museum opened.", "context": EN},
    ))
    assert [(f["line"], f["code"]) for f in read["faults"]] == [(1, "json"), (2, "object"), (3, "answer"), (4, "words"), (5, "long_answer"), (6, "steps"), (7, "long_evidence")]
    assert [s["line"] for s in read["samples"]] == [8]


@pytest.mark.parametrize("line, label, odd", [
    ({"label": "Hallucinated"}, "hallucinated", False), ({"label": "supported"}, "grounded", False), ({"hallucination": "no"}, "grounded", False),
    ({"is_hallucination": 1}, "hallucinated", False), ({"labels": {"response": "grounded"}}, "grounded", False), ({}, None, False),
    ({"label": 1}, None, True), ({"label": 0}, None, True), ({"label": "maybe"}, None, True), ({"hallucination": "a long story", "label": "wrong"}, "hallucinated", False),
])
def test_the_right_answer_is_read_and_a_bare_number_is_never_guessed(line, label, odd):
    found = groups.read(jsonl({"answer": "It opened in 1950.", "context": EN, **line}))["samples"][0]
    assert (found["label"], found["odd_label"]) == (label, odd)


def test_a_json_list_is_read_as_lines_are_and_a_hundred_samples_are_the_most():
    one = {"answer": "It opened in 1950.", "context": EN}
    assert len(groups.read("﻿" + json.dumps([one, one], indent=1))["samples"]) == 2
    read = groups.read(jsonl(*[one] * 103))
    assert (len(read["samples"]), read["left"], read["most"], len(read["files"])) == (100, 3, 100, 1)


def test_a_file_named_in_a_line_is_looked_for_among_the_files_given_beside_it():
    read = groups.read(jsonl({"answer": "It opened in 1950.", "document": "museum.pdf"}, {"answer": "She died in 1945.", "file": "anne.docx"},
                             {"answer": "She died in 1945.", "context": "See anne.docx for the year of her death, which was 1945 in the camp."}))
    assert [s["named"] for s in read["samples"]] == [["museum.pdf"], ["anne.docx"], []]
    assert [len(s["files"]) for s in read["samples"]] == [0, 0, 1]


# ---- Which file an answer is about ----

def test_each_answer_finds_its_own_file_by_the_words_they_share():
    answers = [("When did Anne Frank die?", "She died in Bergen-Belsen in 1950."), (None, "The steel arch of the bridge spans 503 metres.")]
    assert groups.match(answers, [BRIDGE, ANNE]) == [1, 0] and groups.match(answers, [ANNE, EN, BRIDGE]) == [0, 2]


def test_an_answer_that_fits_no_file_or_two_alike_is_left_to_the_person():
    assert groups.match([(None, "Bananas are yellow."), (None, "It was opened.")], [BRIDGE, ANNE]) == [None, None]
    assert groups.match([(None, "She died in Bergen-Belsen in 1945.")], [ANNE, ANNE + " More."]) == [None]
    assert groups.match([(None, "Bananas are yellow.")], [BRIDGE]) == [0] and groups.match([(None, "Yes.")], []) == [None]


def test_the_match_reads_persian_with_arabic_letters_and_digits_and_chinese():
    persian = "پل قدیمی بندر در سال ۱۹۳۲ باز شد و قوس فولادی آن ۵۰۳ متر است."
    assert groups.match([(None, "قوس فولادي پل ٥٠٣ متر است.")], [FA, persian]) == [1]
    assert groups.match([(None, "大桥的钢拱长五百零三米。")], ["安妮弗兰克在日记中写道她住在阿姆斯特丹。", "这座大桥的钢拱横跨海湾，长五百零三米。"]) == [1]


# ---- The score ----

def test_the_score_counts_right_wrong_and_unsure_against_the_labels():
    row = lambda key, label, verdict, kind=None: groups.RowOf(key=key, label=label, verdict=verdict, kind=kind)
    found = groups.score([
        row(0, "hallucinated", "hallucinated", "year"), row(1, "hallucinated", "grounded", "year"), row(2, "hallucinated", "uncertain"),
        row(3, "grounded", "grounded"), row(4, "grounded", "hallucinated"), row(5, None, "hallucinated"), row(6, "grounded", None),
    ])
    assert (found["samples"], found["checked"], found["grounded"], found["hallucinated"], found["uncertain"]) == (7, 6, 2, 3, 1)
    assert (found["labelled"], found["right"], found["wrong"], found["unsure"], found["accuracy"]) == (5, 2, 2, 1, 0.4)
    assert (found["precision"], found["recall"], found["f1"]) == (0.5, pytest.approx(1 / 3), pytest.approx(0.4))
    assert found["missed"] == [1] and found["alarms"] == [4] and found["kinds"] == [{"kind": "year", "samples": 2, "caught": 1}]


def test_without_labels_there_is_no_accuracy_and_without_hallucinations_no_f1():
    found = groups.score([groups.RowOf(key=0, verdict="grounded")])
    assert found["accuracy"] is None and found["f1"] is None and found["labelled"] == 0
    found = groups.score([groups.RowOf(key=0, label="grounded", verdict="grounded")])
    assert found["accuracy"] == 1 and found["recall"] is None and found["f1"] is None


# ---- The check of a group ----

def test_each_sample_is_checked_with_its_own_source_and_told_as_it_ends(client, engine):
    found = check(client, [file(ANNE, "anne.pdf", own=False), file(BRIDGE)], [sample(0, "She died in 2022.", 0, question="When?"), sample(1, "It opened in 1932.", 1)])
    told = [(e["type"], e.get("key"), e.get("state")) for e in found if e["type"] != "stage"]
    assert told == [("group", None, None), ("sample", 0, "checking"), ("sample", 0, "done"), ("sample", 1, "checking"), ("sample", 1, "done"), ("result", None, None)]
    assert all("key" in e for e in found if e["type"] == "stage")
    assert [e["result"]["report"]["verdict"] for e in found if e.get("state") == "done"] == ["hallucinated", "grounded"]
    assert [[d.text for d in call[0].documents] for call in engine.calls] == [[ANNE], [BRIDGE]]
    assert engine.calls[0][0].documents[0].origin == "anne.pdf" and [c[0].meta.task for c in engine.calls] == ["qa", "summary"]


def test_a_group_is_kept_with_each_report_and_comes_back_whole(client):
    files, samples = [file(ANNE), file(BRIDGE)], [sample(0, "She died in 2022.", 0, label="hallucinated"), sample(1, "It opened in 1932.", 1)]
    group = check(client, files, samples)[0]["group"]
    listed = client.get("/api/groups").json()
    assert listed["keeps"] is True and [(g["id"], g["samples"], g["checked"], g["hallucinated"]) for g in listed["groups"]] == [(group, 2, 2, 1)]
    kept = client.get(f"/api/groups/{group}").json()
    assert [f["parts"] for f in kept["files"]] == [[ANNE], [BRIDGE]]
    assert [(s["answer"], s["label"], s["result"]["report"]["verdict"], s["version"]) for s in kept["samples"]] == [
        ("She died in 2022.", "hallucinated", "hallucinated", "fake-1"), ("It opened in 1932.", None, "grounded", "fake-1")]
    assert all(s["checked"] for s in kept["samples"])


def test_a_kept_report_goes_when_its_sample_has_another_file(client):
    """The page lets a person change a sample's file and check only the others: the old report must not stay beside the new file."""
    files, samples = [file(ANNE, "a", own=False), file(BRIDGE, "b", own=False)], [sample(0, "She died in 1945.", 0), sample(1, "It opened in 1932.", 1)]
    group = check(client, files, samples)[0]["group"]
    samples[0]["files"] = []
    check(client, files, samples, run=[1], group=group, gone=[0])
    kept = client.get(f"/api/groups/{group}").json()["samples"]
    assert [bool(s["result"]) for s in kept] == [False, True] and kept[0]["files"] == []
    # A kept group whose other samples were taken out stays the same group.
    client.delete(f"/api/groups/{group}/samples/0")
    assert check(client, files, samples[1:], group=group)[0]["group"] == group


def test_one_sample_alone_is_never_kept(client):
    assert check(client, [file(ANNE)], [sample(0, "She died in 1945.", 0)])[0]["group"] is None
    assert client.get("/api/groups").json()["groups"] == []


def test_a_visitor_of_a_hosted_demo_gets_the_reports_and_nothing_is_kept(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(groups, "FOLDER", tmp_path / "groups")
    files, samples = [file(ANNE)], [sample(0, "She died in 1945.", 0), sample(1, "She died in 2022.", 0)]
    with TestClient(create_app(engine, ExampleStore(ROOT), load=False)) as visitor:
        found = check(visitor, files, samples)
        assert found[0]["group"] is None and sum(e.get("state") == "done" for e in found) == 2
        assert visitor.get("/api/groups").json() == {"keeps": False, "groups": [], "most": 100}
        assert visitor.get("/api/groups/1").status_code == 404 and visitor.delete("/api/groups/1").status_code == 404
    assert not (tmp_path / "groups").exists()


def test_the_report_the_group_began_with_is_kept_without_checking_it_again(client, engine):
    first = events(client.post("/api/analyze", json={"sources": [ANNE], "answer": "She died in 2022."}))[-1]
    ready = {k: first[k] for k in ("report", "seconds", "task", "profile")}
    found = check(client, [file(ANNE)], [sample(0, "She died in 2022.", 0), sample(1, "She died in 1945.", 0)], run=[1], ready={"0": ready})
    assert len(engine.calls) == 2 and [e["key"] for e in found if e.get("state") == "done"] == [1]
    kept = client.get(f"/api/groups/{found[0]['group']}").json()["samples"]
    assert [s["result"]["report"]["verdict"] for s in kept] == ["hallucinated", "grounded"]


def test_a_sample_whose_check_fails_says_why_and_the_next_goes_on(client):
    found = check(client, [file(ANNE)], [sample(0, "She died in 1945."), sample(1, "!!!", 0), sample(2, "She died in 1945.", 0), sample(3, "She died.", 7)])
    ends = {e["key"]: e for e in found if e.get("state") in ("done", "failed")}
    assert [ends[k]["state"] for k in range(4)] == ["failed", "failed", "done", "failed"] and "at least one source" in ends[0]["error"]
    assert (found[-1]["checked"], found[-1]["failed"]) == (1, 3)


def test_a_sample_with_an_agent_log_is_checked_as_a_run(client, engine):
    steps = [{"step": 1, "kind": "action", "content": "search('museum')", "observation": EN}, {"step": 2, "kind": "answer", "content": EN}]
    check(client, [file(ANNE)], [sample(0, EN, 0, question="When?", steps=steps)])
    read = engine.calls[0][0]
    assert [s.kind for s in read.agent_log] == ["action", "answer"] and [d.text for d in read.documents] == [ANNE, EN]


def test_an_answer_in_a_language_no_check_reads_beside_its_source_is_lightly_checked(client, monkeypatch):
    import numpy as np

    from truth_guardian import multicheck

    monkeypatch.setattr(multicheck, "_embed", lambda texts, kind: np.ones((len(texts), 1)))
    found = check(client, [file(EN)], [sample(0, FA, 0), sample(1, EN, 0)])
    done = [e["result"] for e in found if e.get("state") == "done"]
    assert done[0]["report"] is None and done[0]["light"]["claims"] and done[1]["report"]["verdict"] == "grounded"
    kept = client.get(f"/api/groups/{found[0]['group']}").json()["samples"]
    assert kept[0]["result"]["light"]["claims"] == done[0]["light"]["claims"]


def test_a_group_changed_and_checked_again_keeps_the_reports_not_asked_for(client, engine):
    files = [file(ANNE)]
    samples = [sample(0, "She died in 1945.", 0), sample(1, "She died in 2022.", 0), sample(2, "She kept a diary.", 0)]
    group = check(client, files, samples)[0]["group"]
    changed = [samples[0], {**samples[2], "answer": "She kept a diary in 2022."}, sample(3, "She hid in Amsterdam.", 0)]
    found = check(client, files, changed, run=[2, 3], group=group)
    assert found[0]["group"] == group and len(engine.calls) == 5
    kept = client.get(f"/api/groups/{group}").json()["samples"]
    assert [(s["key"], s["result"]["report"]["verdict"]) for s in kept] == [(0, "grounded"), (2, "hallucinated"), (3, "grounded")]


def test_a_group_stopped_halfway_keeps_what_is_done(client, engine, tmp_path):
    """The store is told of each sample before the next begins, so a stop, or the page closed, loses only the one running."""
    plain, seen = engine.analyze, []

    def analyze(one, *args, **kwargs):
        seen.append(one.id)
        if len(seen) == 2:
            raise Cancelled
        return plain(one, *args, **kwargs)

    engine.analyze = analyze
    found = check(client, [file(ANNE)], [sample(0, "She died in 1945.", 0), sample(1, "She died in 1945.", 0), sample(2, "She died in 1945.", 0)])
    assert seen == ["sample-1", "sample-2"] and found[-1]["type"] != "result"
    kept = client.get(f"/api/groups/{found[0]['group']}").json()["samples"]
    assert [bool(s["result"]) for s in kept] == [True, False, False]


def test_a_label_given_after_the_check_is_kept_and_scored(client):
    group = check(client, [file(ANNE)], [sample(0, "She died in 1945.", 0), sample(1, "She died in 2022.", 0)])[0]["group"]
    rows = [{"key": 0, "label": "grounded", "verdict": "grounded"}, {"key": 1, "label": None, "verdict": "hallucinated"}]
    assert client.post("/api/groups/score", json={"group": group, "rows": rows}).json()["accuracy"] == 1
    assert [s["label"] for s in client.get(f"/api/groups/{group}").json()["samples"]] == ["grounded", None]


def test_a_deleted_sample_or_group_leaves_nothing_of_its_text_in_the_file(client, tmp_path):
    secret = "The vault code of the Zanzibar branch is kept by Mrs Quillfeather."
    files, samples = [file(secret)], [sample(0, "Mrs Quillfeather keeps it.", 0), sample(1, "Mr Oddsocks keeps it.", 0), sample(2, "She keeps it.", 0)]
    group = check(client, files, samples)[0]["group"]
    path = tmp_path / "groups" / groups.FILE
    assert b"Oddsocks" in path.read_bytes()
    assert client.delete(f"/api/groups/{group}/samples/1").json() == {"deleted": True}
    assert b"Oddsocks" not in path.read_bytes() and len(client.get(f"/api/groups/{group}").json()["samples"]) == 2
    assert client.delete(f"/api/groups/{group}").json() == {"deleted": True} and client.get(f"/api/groups/{group}").status_code == 404
    assert b"Quillfeather" not in path.read_bytes() and client.delete(f"/api/groups/{group}").json() == {"deleted": False}


def test_two_samples_with_one_key_are_refused(client):
    body = {"files": [], "samples": [sample(0, "Yes.", question="?"), sample(0, "No.", question="?")], "run": [0]}
    assert client.post("/api/groups/check", json=body).status_code == 422


def test_the_store_serves_several_threads(tmp_path):
    store = groups.Store(tmp_path / "g.sqlite")
    made = [groups.SampleOf(key=k, answer="Yes.") for k in range(2)]
    threads = [threading.Thread(target=lambda: store.save(None, [], made, [0, 1])) for _ in range(8)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert len(store.groups()) == 8 and all(g["samples"] == 2 for g in store.groups())
    store.close()


# ---- The page (js/group.js) ----

HTML = Path(__file__).resolve().parents[1] / "src" / "truth_guardian" / "web" / "static_html"
JS = {name: (HTML / "js" / f"{name}.js").read_text(encoding="utf-8") for name in ("group", "check", "i18n", "agent")}


def test_every_word_of_the_group_is_in_the_seven_languages_with_the_same_places():
    js = JS["group"] + JS["check"]
    used = {f"html.group.{k}" for k in re.findall(r'\bt\("([\w.]+)"', JS["group"])} | set(re.findall(r'"(html\.group\.[\w.]+)"', js))
    used |= {f"html.group.{k}.{n}" for k in re.findall(r'\btn\("([\w.]+)"', JS["group"]) for n in ("one", "other")}
    used |= {f"html.group.fault.{code}" for code in re.findall(r'Fault\("(\w+)"', inspect.getsource(groups))}
    used |= {f"html.group.col.{c}" for c in ("sample", "files", "truth", "verdict", "risk", "errors")} | {f"html.group.judged.{j}" for j in ("right", "wrong", "unsure")}
    assert len(used) > 80
    for key in used:
        words = re.findall(rf'^  "{re.escape(key)}": "(.*)",$', JS["i18n"], re.M)
        assert len(words) == 7, (key, len(words))
        assert len({tuple(sorted(re.findall(r"\{\w+\}", w))) for w in words}) == 1, (key, words)


def test_one_answer_with_several_files_is_still_one_answer():
    """The group wakes for several answers, not for several files (D-400): only a list of samples opens it from the file box."""
    add = JS["check"][JS["check"].index("async function addFiles("):]
    assert "if (window.TGGroup && (await window.TGGroup.take(files))) return;" in add[:400]
    take = JS["group"][JS["group"].index("async function take("):JS["group"].index("async function addFiles(")]
    assert r"/\.jsonl$/i" in take and "read.samples.length > 1 && !read.faults.length" in take and "if (!lists.length) return false;" in take


def test_the_next_sample_button_is_under_the_form_and_under_a_report_and_the_report_becomes_the_first_row():
    check = JS["check"]
    assert 'data-act="next"' in check and 'data-act="next-of"' in check and 'if (act === "next-of") toGroup(view);' in check
    assert "!view.chat && !view.group && !inGroup()" in check  # not under the chat's answer, nor under a group's own report
    to = check[check.index("function toGroup("):check.index("// The report of one sample of a group")]
    assert "window.TGGroup.add(value, found, gold?.gold ?? null)" in to and "input = blank();" in to


def test_the_sites_guess_is_told_before_anything_is_checked_and_can_be_changed():
    js = JS["group"]
    assert "r.guess && !r.result" in js and 't("guessNote")' in js and "r.guess = place != null && files.length > 1;" in js
    assert 'type="checkbox" data-file=' in js and "chosen: true, guess: false, result: null" in js
    # A check starts from a button, never from a file that was added.
    starts = re.findall(r"\bcheck\((?:true)?\)", js)
    assert starts == ["check()", "check(true)"] and "const toCheck = () => ready().filter((r) => !r.result);" in js


def test_the_page_tells_what_is_kept_where_and_a_kept_report_tells_its_date():
    js = JS["group"]
    assert 'group.opened ? t("savedOn", { d: day(group.opened), v: group.version ?? "" }) : group.saved ? t("saved") : keeps ? t("willSave") : t("notSaved")' in js
    assert 't("deleteSure")' in js and 'method: "DELETE"' in js


def test_a_downloaded_cell_is_never_a_formula():
    cell = JS["group"][JS["group"].index("const csvCell"):JS["group"].index("const errorsOf")]
    assert r"/^[=+\-@\t\r]/" in cell and "\\ufeff" in JS["group"]


def test_the_groups_styles_do_not_touch_the_agents_path():
    """The path of Check an agent has its own gp- styles; the group's are gs-."""
    css = (HTML / "css" / "style.css").read_text(encoding="utf-8")
    mine = css[css.index("Several samples checked together (D-400"):]
    assert ".gs-table" in mine and ".gp-" not in mine and "gp-" not in JS["group"] and "gs-" not in JS["agent"]


def test_the_example_file_is_a_group_with_every_label_known():
    found = groups.read((HTML / "samples" / "truth-guardian-samples.jsonl").read_text(encoding="utf-8"))
    assert len(found["samples"]) == 6 and not found["faults"] and not found["left"]
    assert {s["label"] for s in found["samples"]} == {"grounded", "hallucinated"} and not any(s["odd_label"] for s in found["samples"])
    assert any(s["steps"] for s in found["samples"]) and "/samples/truth-guardian-samples.jsonl" in JS["check"]
