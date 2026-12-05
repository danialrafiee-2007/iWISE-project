"""The launcher's list of models (D-236): every connected model has its line, and loading reports each one."""

from truth_guardian.web import lineup
from truth_guardian.web.engine import Engine


def test_every_connected_model_has_a_line():
    names = " | ".join(part.name for part in lineup.parts())
    for model in ("all-MiniLM-L6-v2", "nli-deberta-v3-base", "HHEM", "spaCy", "exact-word detector", "TG3 ", "TG4 ", "TG6 ", "TG7 ", "TG2 Persian",
                  "multilingual-e5-small", "mDeBERTa-v3-base-mnli-xnli"):
        assert model in names, model


def test_only_the_readers_of_sound_and_images_wait_for_the_guardian():
    readers = [part for part in lineup.parts() if part.reader]
    assert all(part.name.split(":")[0] in ("sound reader", "text in images", "image model") for part in readers)
    assert not any(part.required for part in readers)


def test_a_model_the_app_can_do_without_reports_its_failure_and_loading_goes_on():
    lines = []
    engine = Engine(say=lines.append)

    def broken():
        raise OSError("weights missing")

    engine._load(lineup.Part("P9 test model", True, False, "", broken, lambda: "v1"))
    engine._load(lineup.Part("P8 test model", True, False, "", lambda: None, lambda: "v2"))
    assert lines[0].startswith("  FAIL") and "P9 test model: OSError: weights missing" in lines[0]
    assert lines[1].startswith("  ok") and lines[1].endswith("P8 test model  [v2]")
    assert engine.loaded == ["P8 test model"]


def test_a_required_model_that_fails_stops_the_start():
    engine = Engine()

    def broken():
        raise OSError("no cache")

    try:
        engine._load(lineup.Part("sentence encoder", True, True, "", broken, lambda: None))
    except OSError:
        return
    raise AssertionError("a required model's failure must stop the start")
