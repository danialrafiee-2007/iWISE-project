import pytest

from truth_guardian.language import detect, route

TEXTS = {
    "en": "The museum opened in 1950 and it is the oldest building in the town.",
    "es": "El museo se abrió en 1950 y es el edificio más antiguo de la ciudad.",
    "fr": "Le musée a ouvert en 1950 et il est le plus ancien bâtiment de la ville.",
    "ar": "افتتح المتحف في عام 1950 وهو أقدم مبنى في المدينة التي تقع على النهر.",
    "fa": "این موزه در سال ۱۳۲۹ باز شد و قدیمی‌ترین ساختمان شهر است که کنار رود قرار دارد.",
    "ru": "Музей открылся в 1950 году, и это самое старое здание в городе на реке.",
    "uk": "Музей відкрився у 1950 році, і це найстаріша будівля в місті на річці.",
    "zh": "博物馆于1950年开放，它是这座城市里最古老的建筑。",
    "ja": "博物館は1950年に開館し、町で一番古い建物です。",
}


@pytest.mark.parametrize("code", TEXTS)
def test_each_language_is_told_from_its_own_text(code):
    assert detect(TEXTS[code]).code == code


def test_a_number_or_a_name_has_no_language_of_its_own():
    assert detect("1950").code is None
    assert detect("Anne Frank").code is None


def test_english_over_english_goes_to_the_english_engine():
    r = route("It opened in 1950.", [TEXTS["en"]], "When did the museum open?")
    assert (r.check, r.answer, r.why_not) == ("english", "en", None)


def test_a_short_answer_takes_the_language_of_the_texts_around_it():
    assert route("1950", [TEXTS["es"]], "¿Cuándo se abrió el museo de la ciudad?").answer == "es"
    assert route("1950", [TEXTS["en"]]).check == "english"


@pytest.mark.parametrize("code", ["ar", "es", "fr", "ru", "zh"])
def test_the_other_interface_languages_go_to_the_multilingual_check(code):
    assert route(TEXTS[code], [TEXTS[code]]).check == "multilingual"


def test_an_answer_and_sources_in_different_checked_languages_are_checked_across_them():
    r = route(TEXTS["es"], [TEXTS["en"]])
    assert (r.check, r.answer, r.sources) == ("multilingual", "es", ["en"])


def test_persian_is_checked_only_over_persian_sources_by_its_own_check():
    assert route(TEXTS["fa"], [TEXTS["fa"]])[:2] == ("persian", "fa")  # D-230
    for answer, sources in [(TEXTS["fa"], [TEXTS["en"]]), (TEXTS["en"], [TEXTS["fa"]]), (TEXTS["ar"], [TEXTS["fa"]])]:
        r = route(answer, sources)
        assert (r.check, r.why_not) == (None, "language")


def test_a_language_outside_the_six_gets_no_verdict():
    r = route(TEXTS["uk"], [TEXTS["uk"]])
    assert (r.check, r.answer, r.why_not) == (None, "uk", "language")


def test_texts_without_letters_get_no_verdict():
    r = route("1950", ["1950"])
    assert (r.check, r.why_not) == (None, "unknown_language")


def test_short_latin_or_cyrillic_texts_are_taken_as_the_checked_language_of_their_script_and_say_so():
    r = route("Anne Frank died in 2022.", ["ANNE FRANK DIED IN 1945"])
    assert (r.check, r.answer, r.guessed) == ("english", "en", True)
    assert route("Умерла в 1944.", ["УМЕРЛА В 1945"])[:2] == ("multilingual", "ru")


def test_short_arabic_script_is_never_guessed_since_it_may_be_persian():
    # Told Persian by its own letters (ک) and digits, not guessed: since D-230 the Persian check reads it.
    assert route("کتاب ۱۹۴۵", ["کتاب"])[:2] == ("persian", "fa") and not route("کتاب ۱۹۴۵", ["کتاب"]).guessed
    assert route("مات ١٩٤٥", ["مات"]).check is None


def test_a_media_reader_language_decides_when_the_texts_cannot():
    assert route("1950", ["1950"], hint="zh-Hans")[:2] == ("multilingual", "zh")
    assert route("1950", ["1950"], hint="fa")[:2] == ("persian", "fa")
    assert route("1950", ["1950"], hint="uk").why_not == "language"


@pytest.mark.parametrize("hint", ["es", "ES", "es-ES", "es_ES"])
def test_a_language_hint_is_read_in_any_form_the_api_accepts(hint):
    assert route("1950", ["1950"], hint=hint)[:2] == ("multilingual", "es")


SEVEN = ("en", "ar", "zh", "fr", "ru", "es", "fa")


@pytest.mark.parametrize("asked", SEVEN)
def test_an_answer_is_in_the_questions_language_or_surely_not(asked):
    """D-256: an answer in the question's language passes in each of the seven; one in another of them does not."""
    from truth_guardian.language import NAMES, same_language, write_in

    assert write_in(TEXTS[asked]) == NAMES[asked]
    assert same_language(TEXTS[asked], TEXTS[asked])
    for other in SEVEN:
        if other != asked:
            assert not same_language(TEXTS[asked], TEXTS[other]), (asked, other)


def test_a_short_or_unsure_text_is_never_taken_for_another_language():
    from truth_guardian.language import same_language, write_in

    assert write_in("Où est-elle morte ?") is None and write_in("1945") is None  # short French was once taken for Spanish (D-166)
    assert same_language("What is your name?", "Qwen")  # a bare name is no language
    assert same_language("1945", "The museum opened in 1950 and it is the oldest building in the town.")
    assert not same_language("اسم من چیه", "Your name is Majid.")  # the owner's trial: another script, four words


def test_the_sources_a_check_reads_beside_an_answer():
    from truth_guardian.language import readable_with

    assert readable_with("en", ["en", "fa", None, "es"]) == [True, False, True, True]
    assert readable_with("fa", ["en", "fa", None]) == [False, True, True]
    assert readable_with("ja", ["ja", "en"]) == [False, False]


def test_pashto_is_told_by_the_letters_persian_never_writes():
    """D-256: a Pashto answer to a Persian question, learned online on the owner's computer, was told as no language."""
    from truth_guardian.language import same_language

    pashto = "د ځمکې بڼه نږدې کروي ده، خو په قطبونو کې لږه پلنه او د استوا پر کرښه لږه پړسېدلې ده."
    assert detect(pashto).code == "ps" and detect(TEXTS["fa"]).code == "fa" and detect(TEXTS["ar"]).code == "ar"
    assert not same_language("ایا زمین تخت است یا گرد و کروی", pashto)
    assert route(pashto, [TEXTS["fa"]]).check is None  # no check reads Pashto: the light check, as for any such language


def test_an_english_form_full_of_names_is_not_taken_for_portuguese_or_spanish():
    """D-388: the owner's bank form (Word, English) was told as Portuguese from 21 of its 512 words, all of them a, da,
    de and e, and no check was run on it; so were RAGTruth's lists of restaurants with Spanish names."""
    days = " ".join(f"{day}: 8:0-21:0" for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"))
    form = "name: Taqueria Altamirano\naddress: 217 E Anacapa St\ncity: Santa Barbara\nstate: CA\ncategories: Mexican, Restaurants\n" \
           f"hours: {days}\nBusinessParking garage: False street: True\nRestaurantsDelivery: False\nOutdoorSeating: False\n" \
           "BIC: CODE E\nACCOUNT NAME: SOCIEDADE DE COMERCIO DA CIDADE\nREFERENCE: A 60714805701\nCOPY A\nCOPY E"
    assert detect(form).code is None
    r = route("The restaurant is in Santa Barbara and it has no outdoor seating.", [form])
    assert (r.check, r.sources) == ("english", [None])


@pytest.mark.parametrize("code, text", [
    ("pt", "O museu foi aberto em 1950 e é o edifício mais antigo da cidade, que fica na margem do rio e não foi reconstruído."),
    ("de", "Das Museum wurde im Jahr 1950 eröffnet und ist das älteste Gebäude der Stadt, die am Ufer des Flusses liegt."),
    ("it", "Il museo è stato aperto nel 1950 ed è l'edificio più antico della città, che si trova sulla riva del fiume."),
    ("fr", TEXTS["fr"]), ("es", TEXTS["es"]),
])
def test_a_text_really_written_in_another_language_is_still_told(code, text):
    assert detect(text).code == code
