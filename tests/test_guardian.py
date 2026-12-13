from truth_guardian.guardian import AgentGuardian
from truth_guardian.schema import AgentStep


def step(n: int, kind: str, content: str, observation: str | None = None) -> AgentStep:
    return AgentStep(step=n, kind=kind, content=content, observation=observation)


def test_stops_at_the_step_that_invents_a_value_before_the_answer():
    guardian = AgentGuardian("When did Anne Frank die?")
    assert guardian.observe(step(1, "action", "call search(Anne Frank death)", "Anne Frank died in 1945.")) is None
    alert = guardian.observe(step(2, "thought", "So she died in 1992."))
    assert alert.level == "stop" and alert.step == 2 and "1992" in alert.reason
    guardian.observe(step(3, "answer", "1992"))
    assert guardian.first_stop().step == 2


def test_faithful_run_raises_nothing():
    guardian = AgentGuardian("When did Anne Frank die?")
    guardian.observe(step(1, "action", "call search(Anne Frank death)", "Anne Frank died in 1945."))
    guardian.observe(step(2, "thought", "So she died in 1945."))
    guardian.observe(step(3, "answer", "1945"))
    assert guardian.alerts == []


def test_tool_error_warns_and_reporting_results_anyway_stops():
    guardian = AgentGuardian("Where was the camp?")
    warning = guardian.observe(step(1, "action", "call search(camp)", "Error: the search service timed out."))
    assert warning.level == "warning"
    stop = guardian.observe(step(2, "thought", "The results show the camp was liberated by allied troops in spring."))
    assert stop.level == "stop" and "failed tool call" in stop.reason


def test_actions_are_ignored_unless_watched():
    quiet = AgentGuardian("Find the record.")
    assert quiet.observe(step(1, "action", "call lookup(id=98765)")) is None
    strict = AgentGuardian("Find the record.", watch_actions=True)
    assert strict.observe(step(1, "action", "call lookup(id=98765)")).level == "stop"


def test_a_fact_from_the_documents_given_with_a_run_is_not_an_invention():
    """D-386: the passages the agent was given before its first step are known from the start, like the question."""
    given = "The Marlow Public Library was designed by the architect Helen Ward in 1931."
    guardian = AgentGuardian("Who designed the Marlow Public Library?", given=given)
    assert guardian.observe(step(1, "thought", "The library was designed by Helen Ward in 1931.")) is None
    alert = guardian.observe(step(2, "thought", "It was rebuilt in 1987 by Omar Haddad."))
    assert alert.level == "stop" and "the documents given" in alert.reason


def test_replay_reads_the_documents_given_but_not_the_tools_outputs_as_given():
    from truth_guardian.guardian import replay
    from truth_guardian.pipeline import make_sample

    steps = [{"step": 1, "kind": "thought", "content": "Helen Ward designed it in 1931."},
             {"step": 2, "kind": "answer", "content": "Helen Ward designed it in 1931."}]
    question = "Who designed the Marlow Public Library?"
    alone = replay(make_sample("Helen Ward designed it in 1931.", [], question, steps))
    given = replay(make_sample("Helen Ward designed it in 1931.", ["The library was designed by Helen Ward in 1931."], question, steps))
    assert [a.step for a in alone if a.level == "stop"] == [1] and given == []


BANK = "\n".join(f"Section {n}: correspondent account {n * 7}. Amount received {n * 31}.00 EUR. Status: settled." for n in range(1, 17))


def test_a_number_elsewhere_in_a_document_given_is_not_known_to_a_step():
    """D-394: the owner's bank report had a 3, a 6 and an 8 somewhere, so beside it the Guardian let an agent finish whose
    answer it stops alone. A step takes from a document only what stands beside its own words."""
    drilled = "Drill a 3/8-inch pilot hole through the ledger and cut flashing 6 inches wide."
    question = "How do I attach a ledger board to a house?"
    for given in ("", BANK):
        alert = AgentGuardian(question, given=given).observe(step(1, "answer", drilled))
        assert alert.level == "stop" and "3" in alert.reason
    # The same file with the passage in it: now the numbers stand beside the step's words.
    half = len(BANK) // 2
    held = BANK[:half] + "\nThe ledger needs a 3/8-inch pilot hole.\nThe flashing over the ledger is 6 inches wide.\n" + BANK[half:]
    assert AgentGuardian(question, given=held).observe(step(1, "answer", drilled)) is None


def test_a_name_and_a_date_of_another_matter_in_the_document_are_not_known_either():
    given = BANK + "\nBeneficiary: Omar Haddad, 14 March 1987.\n" + BANK + "\nThe Marlow Public Library was designed by Helen Ward in 1931.\n"
    question = "Who designed the Marlow Public Library?"
    assert AgentGuardian(question, given=given).observe(step(1, "thought", "The document says Helen Ward designed the library in 1931.")) is None
    for wrong in ("Omar Haddad designed the library.", "The library was designed in 1987."):
        assert AgentGuardian(question, given=given).observe(step(1, "thought", wrong)).level == "stop"
    # A step about the other matter itself is read beside that matter.
    assert AgentGuardian(question, given=given).observe(step(1, "thought", "The beneficiary is Omar Haddad, on 14 March 1987.")) is None


def test_after_a_failed_tool_call_the_words_of_another_matter_do_not_pass_for_the_tools():
    """The second signal, new content after an error, counts words: a long file holds many of them somewhere too."""
    given = BANK + "\nThe support account covers the structural fund.\nInstalling the terminal ensures payment.\n" + BANK
    for known in ("", given):
        guardian = AgentGuardian("How do I attach a ledger board to a house?", given=known)
        assert guardian.observe(step(1, "action", "call search(ledger)", "Error: the search service timed out.")).level == "warning"
        stop = guardian.observe(step(2, "thought", "Wall bolts and lag screws give the porch its strength."))
        assert stop.level == "stop" and "failed tool call" in stop.reason


def test_a_bare_value_is_looked_for_beside_the_questions_words():
    given = BANK + "\nThe Marlow bridge is 412 metres long.\n" + BANK
    question = "How long is the Marlow bridge?"
    assert AgentGuardian(question, given=given).observe(step(1, "answer", "412")) is None
    assert AgentGuardian(question, given=given).observe(step(1, "answer", "217")).level == "stop"
    # With no words to compare, in the step or a question, the whole document stands, as before.
    assert AgentGuardian(None, given=given).observe(step(1, "answer", "217")) is None


def test_a_step_whose_words_cannot_be_compared_with_the_document_keeps_the_whole_of_it():
    """Another language has no word in common with the document, and Chinese puts no space between its words."""
    english = "The Marlow bridge is 412 metres long.\n" + BANK
    assert AgentGuardian(None, given=english).observe(step(1, "answer", "پل مارلو بر پایه‌ی این سند 412 متر طول دارد.")) is None
    spanish = AgentGuardian(None, given=english).observe(step(1, "answer", "Según este documento, el puente de la ciudad tiene una longitud de 412 metros."))
    assert spanish is None or "412" not in spanish.reason  # the English name finder may still take Spanish words for a name
    chinese = "马洛大桥于1931年建成，全长412米。\n" * 2
    assert AgentGuardian("大桥有多长？", given=chinese).observe(step(1, "answer", "这座桥的长度是412米。")) is None
    persian = "پل مارلو 412 متر طول دارد.\n" + "\n".join(f"بخش {n}: مبلغ دریافتی {n * 31} یورو و وضعیت تسویه است." for n in range(1, 17))
    assert AgentGuardian("طول پل مارلو چقدر است؟", given=persian).observe(step(1, "answer", "طول پل مارلو 412 متر است.")) is None
    assert AgentGuardian("طول پل مارلو چقدر است؟", given=persian).observe(step(1, "answer", "طول پل مارلو 217 متر است.")).level == "stop"


def test_a_number_is_the_same_in_the_digits_of_any_script():
    """A Persian task's own years came back as inventions in the thoughts and the answer (D-404)."""
    guardian = AgentGuardian("ارتفاع قله در سال ۲۰۲۰ چند متر بیشتر از سال ۱۸۵۶ اعلام شد؟")
    assert guardian.observe(AgentStep(step=0, kind="thought", content="I will look for the heights of 2020 and 1856.")) is None
    guardian.observe(AgentStep(step=1, kind="action", content="search", tool="search", observation="در سال ۲۰۲۰ ارتفاع ۸٬۸۴۸٫۸۶ متر و پیش از آن 8,840 متر بود."))
    assert guardian.observe(AgentStep(step=2, kind="answer", content="ارتفاع 8,848.86 متر و پیش از آن ۸۸۴۰ متر بود.")) is None
    invented = guardian.observe(AgentStep(step=3, kind="answer", content="ارتفاع ۸٬۹۹۹ متر بود."))
    assert invented.level == "stop" and "۸٬۹۹۹" in invented.reason  # told as the answer writes it
    assert guardian.observe(AgentStep(step=4, kind="answer", content="It was 8,999 metres.")) is None  # told once, whatever its digits
