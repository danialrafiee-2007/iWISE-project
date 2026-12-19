"""D-433: a running check and a report's claim map are drawn like a code map (js/diagram.js): framed groups, boxes with a
name and a file, lines that end in an arrow. The steps are the engine's own, so a step the engine gains needs its box."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "src" / "truth_guardian"
STATIC = CODE / "web" / "static_html"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="Node.js is not installed")


def run(expression, lang="en"):
    done = subprocess.run([NODE, str(Path(__file__).with_name("diagram_page.js")), str(STATIC / "js"), lang, expression], capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def engine_steps():
    """Every step the engine tells the page about: pipeline.py's own progress("...") calls and the names it loops over."""
    code = (CODE / "pipeline.py").read_text(encoding="utf-8")
    steps = set(re.findall(r'progress\("(\w+)"\)', code))
    for names in re.findall(r"for (?:name|later)\b[^\n]*", code):
        steps |= set(re.findall(r'"(\w+)"', names))
    return steps


PLAN = ["lexical", "symbolic", "dense", "hhem", "p3", "polarity", "shifts", "flips", "values", "calc", "mismatch", "detector", "nearly", "score", "claims", "checks", "verdict"]  # sources too short for TG4


def check(reached, done=False, plan=PLAN, **outputs):
    """A check as js/check.js holds it, its steps half a second apart up to the one named."""
    stages = [{"stage": s, "t": i / 2} for i, s in enumerate(plan[: plan.index(reached) + 1])]
    return json.dumps({"stages": stages, "plan": plan, "done": done, "seconds": len(stages) / 2, "outputs": outputs})


def report(**changed):
    claims = [
        {"i": 0, "text": "The tower is 330 metres tall.", "status": "supported", "risk": 0.04, "evidence": {"text": "It is 330 metres tall.", "document_id": "tower.pdf"}},
        {"i": 1, "text": "It opened in 1920.", "status": "contradicted", "risk": 0.96, "evidence": {"text": "It opened in 1889.", "document_id": "tower.pdf"}},
        {"i": 2, "text": "<b>It is red.</b>", "status": "unsupported", "risk": 0.8, "evidence": None},
    ]
    return {"claims": claims, "documents": ["tower.pdf"], "contradictions": [], **changed}


@needs_node
def test_every_step_the_engine_takes_has_its_box_its_file_and_its_name_in_seven_languages():
    steps = engine_steps()
    assert {"score", "claims", "checks", "verdict", "multilingual", "persian"} <= steps
    boxes = run("Object.keys(TGDiagram.plan(true).place)")
    assert steps <= set(boxes), steps - set(boxes)
    files = dict(re.findall(r'(\w+): "(\w+\.py)"', (STATIC / "js" / "diagram.js").read_text(encoding="utf-8")))
    strings = (STATIC / "js" / "i18n.js").read_text(encoding="utf-8")
    for box in boxes:
        assert (CODE / files[box]).is_file(), (box, files.get(box))  # the file under the name is really the project's
        assert strings.count(f'"stage.{box}":') == 7, box


@needs_node
def test_no_box_of_the_running_check_lies_on_another_and_every_line_meets_boxes_that_are_there():
    for given in ("false", "true"):
        plan = run(f"TGDiagram.plan({given})")
        boxes = list(plan["place"].items())
        for i, (name, a) in enumerate(boxes):
            assert 0 <= a["x"] and a["x"] + a["w"] <= plan["w"] and 0 <= a["y"] and a["y"] + a["h"] <= plan["h"], name
            for other, b in boxes[i + 1 :]:
                apart = a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]
                assert apart, (name, other)
        ends = {end for edge in plan["edges"] for end in (edge["from"], edge["to"])}
        assert ends == set(plan["place"]) | {"answer", "sources"}


@needs_node
def test_a_step_is_lit_while_it_works_and_a_finished_one_tells_its_time():
    told = run("""(() => { const s = TGDiagram.states([{ stage: "lexical", t: 0 }, { stage: "symbolic", t: 1.5 }, { stage: "hhem", t: 2 }]);
        return [["lexical", "dense", "hhem", "verdict", "persian"].map(s.of), s.took("lexical"), s.took("hhem"), s.line({ from: "dense", to: "hhem" }), s.line({ from: "claims", to: "checks" })]; })()""")
    assert told == [["is-done", "is-passed", "is-active", "is-next", "is-off"], 1.5, None, "is-live", ""]
    persian = run("""(() => { const s = TGDiagram.states([{ stage: "persian", t: 0 }, { stage: "verdict", t: 3 }]); return ["persian", "verdict", "lexical"].map(s.of); })()""")
    assert persian == ["is-done", "is-active", "is-off"]


@needs_node
@pytest.mark.parametrize("lang", ["en", "fa"])
def test_the_claim_map_draws_each_claim_its_evidence_and_its_source_once(lang):
    drawn = run(f"TGClaimMap.html({json.dumps(report())}, 1, 1100)", lang)
    claims = re.findall(r'<div class="tgd-node cm-node cm-claim[^>]*role="button"[^>]*data-claim="(\d+)"', drawn)
    assert claims == ["0", "1", "2"] and drawn.count("tgd-node cm-node cm-ev") == 2 and drawn.count("tgd-node cm-node cm-src") == 1
    assert drawn.count('class="tgd-group') == 3  # claims, evidence, sources
    assert "&lt;b&gt;It is red.&lt;/b&gt;" in drawn and "<b>It is red" not in drawn  # an answer's words are never read as HTML
    assert "It opened in 1889." in drawn and "tower.pdf" in drawn


def test_the_wait_shows_the_hourglass_and_the_diagram_and_the_old_rows_are_gone():
    check = (STATIC / "js" / "check.js").read_text(encoding="utf-8")
    assert "TGDiagram.stand(" in check and "TGReport.progress" not in check
    diagram = (STATIC / "js" / "diagram.js").read_text(encoding="utf-8")
    assert "${hourglass()}" in diagram and "flow(card, check," in diagram
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    assert page.index("/js/diagram.js") < page.index("/js/claimmap.js") and page.index("/css/diagram.css") < page.index("/css/metal.css")
    css = (STATIC / "css" / "diagram.css").read_text(encoding="utf-8")
    assert "@media (prefers-reduced-motion: reduce)" in css and "@media print" in css
    for old in (".ck-stages", ".ck-pulse", ".cm-node"):
        assert old not in (STATIC / "css" / "style.css").read_text(encoding="utf-8"), old


@needs_node
def test_the_boxes_say_what_the_engine_really_does_when_tg1_reads_before_the_score():
    """D-434: beside short sources TG4 does not read, and TG1 runs among the signals. The score was then drawn as passed
    over while it had not been reached."""
    of = lambda where, *steps, **more: run(f"(() => {{ const c = {check(where, **more)}; const s = TGDiagram.states(c.stages, c); return {json.dumps(steps)}.map(s.of); }})()")
    assert of("nearly", "detector", "nearly", "score", "claims", "p4") == ["is-done", "is-active", "is-next", "is-next", "is-off"]
    assert of("lexical", "p4", "persian", "symbolic") == ["is-off", "is-off", "is-next"]  # told from the start, not found out on the way
    lit = run(f"(() => {{ const c = {check('nearly')}; const s = TGDiagram.states(c.stages, c); return [['nearly', 'score'], ['score', 'detector'], ['detector', 'claims'], ['p3', 'p4'], ['p4', 'polarity']].map(([from, to]) => s.line({{ from, to }})); }})()")
    assert lit == ["", "", "", "is-done", "is-done"]


@needs_node
def test_when_the_check_is_over_every_step_taken_is_done_and_one_not_needed_is_faint():
    long = [s for s in PLAN if s != "detector"]
    long[long.index("polarity"):long.index("polarity")] = ["p4"]
    long.insert(long.index("claims"), "detector")  # beside long sources TG1 is asked only when a sentence is flagged
    went = json.loads(check("verdict", done=True, plan=[s for s in long if s != "detector"]))
    went["plan"] = long
    told = run(f"(() => {{ const c = {json.dumps(went)}; const s = TGDiagram.states(c.stages, c); return [['verdict', 'detector', 'p4', 'multilingual'].map(s.of), s.took('verdict')]; }})()")
    assert told == [["is-done", "is-passed", "is-done", "is-off"], 0.5]
    own = run(f"(() => {{ const c = {check('p3', hhem={'took': 1.25}, lexical={'took': 0.004})}; const s = TGDiagram.states(c.stages, c); return [s.took('hhem'), s.took('symbolic'), TGDiagram.seconds(s.took('lexical')), TGDiagram.seconds(1.25)]; }})()")
    assert own == [1.25, 0.5, "<0.1 s", "1.3 s"]  # a step's own time, not how long the page waited for it


@needs_node
def test_every_box_tells_where_its_output_goes_and_it_goes_to_steps_this_check_takes():
    for plan in (PLAN, [*PLAN, "given"], ["multilingual", "score", "claims", "verdict"], ["persian", "verdict"]):
        told = run(f"(() => {{ const c = {check(plan[-1], done=True, plan=plan)}; return Object.fromEntries(['answer', 'sources', ...c.plan].map((s) => [s, [TGOutput.comes(s, c), TGOutput.goes(s, c)]])); }})()")
        for step, (comes, goes) in told.items():
            assert goes and set(goes) <= {*plan, "report"}, (step, goes)
            assert comes or step in ("answer", "sources"), step
        assert told["verdict"][1] == ["report"]
    assert "detector" not in run(f"TGOutput.goes('score', {check('verdict', done=True)})")  # it ran before the score


@needs_node
@pytest.mark.parametrize("lang", ["en", "fa"])
def test_what_a_step_gave_is_shown_in_words_and_never_read_as_html(lang):
    said = ["It opened in <b>1920</b>.", "It is 330 metres tall."]
    given = {
        "answer": {"out": {"sentences": said, "question": None}},
        "symbolic": {"out": {"rows": [{"numbers": [1, 1], "names": [0, 0], "words": [["1920", 16, 20]]}, {"numbers": [1, 0], "names": [0, 0], "words": []}]}},
        "mismatch": {"out": {"rows": [{"found": True, "words": [["1920", 16, 20]], "from": "1920", "to": "<i>1889</i>", "evidence": "It opened in 1889."}, {"found": False}]}},
        "score": {"out": {"rows": [{"before": 0.2, "value": 0.96, "flagged": True}, {"before": 0.1, "value": 0.1, "flagged": False}], "answer": {"before": 0.2, "value": 0.96}, "lines": {"answer": 0.45, "sentence": 0.39}, "short": None}},
    }
    show = lambda step: run(f"(() => {{ const c = {check('verdict', done=True, **given)}; return TGOutput.gaveHTML('{step}', c.outputs.{step}.out, c); }})()", lang)
    numbers = show("symbolic")
    assert '&lt;b&gt;<mark class="out-mark">1920</mark>&lt;/b&gt;' in numbers and "<b>1920" not in numbers
    changed = show("mismatch")
    assert "&lt;i&gt;1889&lt;/i&gt;" in changed and "It opened in 1889." in changed and "→" in changed
    assert show("score").count('<tr') == 4  # its head, two sentences and the whole answer
    assert all("html.out" not in show(s) and "undefined" not in show(s) for s in given)


@needs_node
def test_a_box_with_nothing_to_show_says_why():
    why = lambda step, state, where="verdict", plan=PLAN: run(f"TGOutput.whyNot('{step}', {check(where, plan=plan)}, '{state}')")
    assert "100 words" in why("p4", "is-off") and "other languages" in why("persian", "is-off")
    assert "its own language" in why("hhem", "is-off", plan=["persian", "verdict"])
    assert "No sentence was flagged" in why("detector", "is-passed") and "not started" in why("claims", "is-next", "score") and "at work" in why("score", "is-active", "score")
    from truth_guardian.signals import P4_MIN_WORDS

    strings = (STATIC / "js" / "i18n.js").read_text(encoding="utf-8")
    assert P4_MIN_WORDS == 100 and len(re.findall(r'"html\.out\.off\.p4": "[^"]*(?:100|۱۰۰)', strings)) == 7


def test_the_window_s_words_are_in_seven_languages_and_every_step_has_its_own():
    strings = (STATIC / "js" / "i18n.js").read_text(encoding="utf-8")
    output = (STATIC / "js" / "output.js").read_text(encoding="utf-8")
    used = set(re.findall(r'html\.out\.[\w.]+(?=")', (STATIC / "index.html").read_text(encoding="utf-8"))) | {f"html.out.{k}" for k in re.findall(r'\bt\("([\w.]+)"', output)}
    used |= {f"html.out.about.{s}" for s in ("lexical", "nearly", "given")} | {f"html.ag.{n}" for n in re.findall(r': "((?:g|d|e)_\w+)"', output)}
    assert len(used) > 40
    for key in used:
        assert strings.count(f'"{key}":') == 7, key


def test_the_diagram_stays_above_the_report_with_its_tools_and_the_reliability_card_is_under_the_checks():
    """D-434, the owner's word: the diagram is not taken away when the check ends, the report comes under it."""
    js = {name: (STATIC / "js" / f"{name}.js").read_text(encoding="utf-8") for name in ("check", "report", "diagram", "claimmap", "metal")}
    assert '<div id="ck-head"></div><div id="ck-progress" hidden></div><div id="ck-after"></div>' in js["check"] and "const on = check.running || check.done," in js["diagram"]
    assert "${tools()}" in js["diagram"] and "window.TGDiagram.tools()" in js["claimmap"] and js["diagram"].count('data-zoom="${act}"') == 1
    main = js["report"][js["report"].index('<div class="rp-main">'):js["report"].index('el.querySelectorAll(".rp-answer [data-claim]")')]
    assert main.index("claimHTML(") < main.index("r.cited_answer") < main.index('tr("html.r.stages")') < main.index("reliabilityHTML(r)")
    assert "reliability" not in js["report"][js["report"].index("function sideHTML("):js["report"].index("function reliabilityHTML(")].replace("// ", "")
    assert re.search(r"""\['\.page\[data-page="models"\] \.tab-panel, \.tgd-card, \.out-dialog \.rp-claim', "still"\]""", js["metal"])  # no waves behind it


@needs_node
def test_every_box_of_the_claim_map_opens_what_it_stands_for():
    """D-435: a claim with its verdict and its evidence, a piece of evidence at its place in its source, the whole source
    with every sentence the answer rests on marked; words of a source are never read as HTML."""
    drawn = run(f"TGClaimMap.html({json.dumps(report())}, 1, 1100)")
    assert re.findall(r'role="button" tabindex="0" aria-haspopup="dialog" data-box="(\w+)-', drawn) == ["claim"] * 3 and len(re.findall(r'data-box="(?:evidence|source)-\d+"', drawn)) == 3
    found = report()
    docs = {c["evidence"]["document_id"] for c in found["claims"] if c["evidence"]}
    said = list(dict.fromkeys(c["evidence"]["text"] for c in found["claims"] if c["evidence"]))
    texts = {doc: "<i>Before.</i> " + "\n".join(said).replace(" ", "\n", 1) + " After." for doc in docs}
    of = json.dumps({"report": found, "texts": texts})
    proof, source, claim = (run(f"TGClaimMap.boxView('{at}', {of})") for at in ("evidence-0", "source-0", "claim-0"))
    assert proof["gave"].count("<mark") == 1 and source["gave"].count("<mark") == len(said) and "<i>" not in source["gave"] and "&lt;i&gt;" in source["gave"]
    assert [at for at, _ in source["from"]] == [f"evidence-{i}" for i in range(len(said))] and claim["from"][0][0] == "evidence-0" and claim["to"][0][0] == "source-0"
    assert claim["back"] is None and claim["next"][0] == "claim-1" and found["claims"][0]["text"] in claim["gave"]
    alone = run(f"TGClaimMap.boxView('source-0', {json.dumps({'report': found})})")  # a page that does not send the sources
    assert alone["gave"].count("<blockquote") == len(said) and "<mark" not in alone["gave"]


def test_check_an_answer_begins_anew_and_its_download_stands_over_the_diagram():
    """D-435, the owner's word: Reset as in Check an agent; one button for the next sample, which takes the report along."""
    check = (STATIC / "js" / "check.js").read_text(encoding="utf-8")
    reset = check[check.index("  function reset() {"):check.index("  function wire() {")]
    for part in ("check.abort?.abort();", "view = null;", "input = blank();", "stopHeal();", "picking++;"):
        assert part in reset, part
    assert check.count('data-act="reset"') == 1 and check.count("${resetHTML()}") == 2  # alone and in a group
    head = check[check.index("  function headHTML() {"):check.index("  function resultsHTML() {")]
    assert 'data-act="json"' in head and check.count('data-act="json"') == 1
    deck = (STATIC / "js" / "deck.js").read_text(encoding="utf-8")
    assert '<div class="ex-stage" title=' in deck and "${opts.after ||" in deck  # no hint over the buttons, New questions beside them


@needs_node
def test_a_heal_that_changed_nothing_says_so_and_shows_no_button_that_does_nothing():
    """D-436: with no fix in the sources there is no round to turn to and no healed answer to copy."""
    check = (STATIC / "js" / "check.js").read_text(encoding="utf-8")
    drawn = check[check.index("  const toLook = "):check.index("  function healingHTML() {")]
    stubs = """const tr = (k) => k, tp = tr, esc = String, int = String, num = String, pct = String, label = (_, v) => v, card = null, diffHTML = () => "", riskHTML = () => "",
        healWhy = () => ({ kind: "fixed", source: null, verbatim: true }), givenTexts = () => [];  // D-470's helpers, drawn by report.js
        const one = (verdict, changes) => ({ answer: "It opened in 1932.", changes, report: { verdict, risk: 0.9, card: null } });
        const play = (...rounds) => { heal = { result: { answer: "It opened in 1932.", rounds }, round: rounds.length - 1 }; return healHTML(); };
        let heal;"""
    code = f"{stubs}\n{drawn}\nconst fix = [{{ original: '1933', new: '1932', reason: 'the source says so' }}];" \
        "console.log(JSON.stringify([play(one('hallucinated')), play(one('hallucinated'), one('grounded', fix))]));"
    done = subprocess.run([NODE, "-"], input=code, capture_output=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    none, healed = json.loads(done.stdout)
    assert "data-round" not in none and 'data-act="copy"' not in none and "heal.stopped" in none and 'data-act="heal-json"' in none
    assert len(re.findall('role="tab" data-round', healed)) == 2 and 'data-act="copy"' in healed and "heal.stopped" not in healed


@needs_node
def test_a_word_is_marked_at_its_own_place_also_after_an_emoji():
    mark = lambda text, *words: run(f"TGOutput.marked({json.dumps(text)}, {json.dumps(words)})").replace('<mark class="out-mark">', "[").replace("</mark>", "]")
    assert mark("In 2010 the museum had 10 rooms.", ["10", 23, 25]) == "In 2010 the museum had [10] rooms."
    assert mark("\U0001f600 It has 10 rooms.", ["10", 9, 11]) == "\U0001f600 It has [10] rooms."
    assert mark("one two three", ["two three", 4, 13], ["one two", 0, 7]) == "[one two][ three]"


def test_every_part_a_page_script_calls_is_there():
    """js/fool.js went on calling TGReport.progress after D-433 took it away, and its check stopped before it began."""
    js = {p.stem: p.read_text(encoding="utf-8") for p in (STATIC / "js").glob("*.js") if p.stem not in ("arch-src", "i18n")}
    whole = "\n".join(js.values())
    for name in ("TGReport", "TGDiagram", "TGOutput", "TGClaimMap"):
        given = re.search(rf"window\.{name} = \{{(.*?)\}};", whole, re.S)
        assert given, name
        parts = {part.split(":")[0].strip() for part in re.sub(r"\([^()]*\)", "", given[1]).split(",")}
        called = set(re.findall(rf"\b{name}\??\.(\w+)", whole))
        assert called and called <= parts, (name, called - parts)


def test_what_runs_in_each_part_is_drawn_as_the_other_diagrams():
    """D-439, the owner's word: the Architecture page's rows in the design of Model performance's diagrams, across the whole
    width, and the light under the pointer kept."""
    graph = (STATIC / "js" / "arch-graph.js").read_text(encoding="utf-8")
    assert "window.TGDiagram.bend(points)" in graph and "window.TGDiagram.arrow(points)" in graph  # the diagrams' own lines
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    assert page.index("/js/diagram.js") < page.index("/js/arch-graph.js")
    css = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
    columns = re.search(r"\.ch-group \{[^}]*grid-template-columns: ([^;]+);", css).group(1)
    assert columns.count("fr)") == 2  # what it takes and what it gives share the width that is left
    metal = (STATIC / "js" / "metal.js").read_text(encoding="utf-8")
    for kind, tone in (("trained", "gold"), ("online", "sky"), ("code", "mint")):
        assert f'[".ch-group .ch-item.kind-{kind}", "{tone}", {{ shape: "plate" }}]' in metal
    tour = (STATIC / "js" / "ui.js").read_text(encoding="utf-8")
    assert 'if (el.matches(".ch-group, .arch-paths")) return 1;' in tour[tour.index("function zoomCap(") :][:130]  # boxes enlarged without their lines
    light = graph[graph.index("function light(on)") : graph.index("const pick = (sel)")]
    assert ".ch-item, .ch-fns, .ch-take, .ch-out" in light and 'svg.append(...svg.querySelectorAll(".on"))' in light
    assert ":is(.ch-item, .ch-take, .ch-out, .ch-part).on" in css  # with the metal and without it
    assert ":is(.ch-item, .ch-take, .ch-out, .ch-part).on" in (STATIC / "css" / "metal.css").read_text(encoding="utf-8")


def test_how_each_input_goes_through_is_drawn_as_the_list_above_it():
    """D-441, the owner's word: the same design for the paths, by the same code: one drawing of the lines and of their current."""
    graph = (STATIC / "js" / "arch-graph.js").read_text(encoding="utf-8")
    assert "const chain = chainBox && wired(chainBox," in graph and "const paths = pathsBox && wired(pathsBox," in graph
    assert graph.count("currentFrame(ctx, wires, embers, now, dt, hot,") == 1
    draw = graph[graph.index("  function pathNode(") : graph.index("  function wirePaths(")]
    for part in ('class="pa-node ch-item kind-', 'class="ch-take ', 'class="ch-out ', 'class="ch-group pa-step', 'class="ch-group pa-flow', "fieldNames()", "KINDS()", "sr-only"):
        assert part in draw, part
    css = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
    wide, narrow = re.findall(r"--pa-columns: ([^;]+);", css)
    for columns in (wide, narrow):
        assert len(re.findall(r"minmax\([^)]*\)|\S+", columns)) == 9  # number, when, what runs, takes, gives, and the lines between
    assert ".pa-fields { " in css and css.count("grid-template-columns: var(--pa-columns)") == 3  # the fields lie in the steps' own columns
    metal = (STATIC / "js" / "metal.js").read_text(encoding="utf-8")
    assert '[".pa-when", "copper", { shape: "plate" }]' in metal and ".pa-in, .pa-shown" in metal


def test_the_fields_names_come_from_one_line_in_every_language():
    words = re.findall(r'"html\.ag\.ch\.gives": "([^"]+)"', (STATIC / "js" / "i18n.js").read_text(encoding="utf-8"))
    assert len(words) == 7
    for line in words:
        both, note = line.split(" · ")
        assert len(re.split(r" [→←] ", both)) == 2 and note, line
