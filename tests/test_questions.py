"""What a task asks, taken apart (D-404): rag/questions.py. The seven languages of the site."""

import pytest

from truth_guardian.rag.questions import about_the_others, asks_for, asks_which, asks_years_between, handed_back, in_another_language, is_how_far, is_worked_out, is_yes_or_no, leans, nameless, respelled, split, spoken_of


def questions(task: str) -> list[str]:
    return split(task).questions


@pytest.mark.parametrize(
    "task, asked",
    [
        ("Answer both questions. When did the museum open? What does a ticket cost?", ["When did the museum open?", "What does a ticket cost?"]),
        ("به هر دو پرسش جواب بده. چه کسی رمان مردم عادی را نوشت؟ دروک اهل کدام کشور بود؟", ["چه کسی رمان مردم عادی را نوشت؟", "دروک اهل کدام کشور بود؟"]),
        ("متى افتتح المتحف الكبير؟ كم ثمن التذكرة؟", ["متى افتتح المتحف الكبير؟", "كم ثمن التذكرة؟"]),
        ("谁写了这本书？它是哪年出版的？", ["谁写了这本书？", "它是哪年出版的？"]),
        ("¿Quién escribió el Quijote? ¿Cuándo nació? ¿Dónde murió?", ["¿Quién escribió el Quijote?", "¿Cuándo nació?", "¿Dónde murió?"]),
        ("Qui a écrit Candide ? « Zadig » date de quelle année ?", ["Qui a écrit Candide ?", "« Zadig » date de quelle année ?"]),
        ("Кто написал «Идиот»? «Бесы» вышли в каком году?", ["Кто написал «Идиот»?", "«Бесы» вышли в каком году?"]),
        ('Who wrote "Dune"? "Emma" was written by whom?', ['Who wrote "Dune"?', '"Emma" was written by whom?']),
    ],
)
def test_a_task_is_taken_apart_into_its_questions_in_seven_languages(task, asked):
    assert questions(task) == asked


@pytest.mark.parametrize(
    "task, asked",
    [
        ("Что произошло в 1812 г. в Москве? Кто командовал русской армией?", ["Что произошло в 1812 г. в Москве?", "Кто командовал русской армией?"]),
        ("Who was Dr. John H. Watson? Where did he live?", ["Who was Dr. John H. Watson?", "Where did he live?"]),
        ("مستند «حق مردن؟» به کارگردانی کدام فرد است؟ هارولد شارپ در چه سالی متولد شد؟", ["مستند «حق مردن؟» به کارگردانی کدام فرد است؟", "هارولد شارپ در چه سالی متولد شد؟"]),
        ("“生存还是毁灭？”是谁说的？", []),  # one question with another in it
        ("Is 8.86 m right?", []),
        ("Can you help me? When did the Riverside Museum open?", []),  # a courtesy is no question of the task
        ("سلام، می‌تونی کمکم کنی؟ پایتخت فرانسه کجاست؟", []),
        ("Can you help me find the door? When did the museum open?", ["Can you help me find the door?", "When did the museum open?"]),
        ("One is red? Two is blue? Three is green? Four is black? Five is white?", []),  # more than are taken apart: all of it is the agent's
    ],
)
def test_a_question_is_not_cut_in_two_and_only_a_task_of_two_to_four_is_taken_apart(task, asked):
    assert questions(task) == asked


def test_what_a_task_says_besides_its_questions_is_kept_apart():
    two = "When did the Riverside Museum open? What does a ticket cost?"
    for plain in (two, f"Answer both questions. {two}", f"{two} Thank you very much.", f"Please answer the following questions: {two}", f"I need to know two things. {two}"):
        assert split(plain).more == [] and not split(plain).to_work_out, plain
    for plain in ("دو چیز را می‌خواهم بدانم. موزه کی باز شد؟ بلیت چند است؟", "请回答这两个问题。谁写了这本书？它是哪年出版的？", "Réponds aux deux questions. Qui a écrit Candide ? Qui a peint la porte ?"):
        assert split(plain).more == [] and not split(plain).to_work_out, plain
    assert split(f"{two} Also tell me who founded it.").more == ["Also tell me who founded it."]
    assert split(f"This is about the Town Hall. {two}").more == ["This is about the Town Hall."] == split(f"This is about the Town Hall. {two}").before
    assert split("موزه کی باز شد؟ بلیت موزه چند است؟ نشانی موزه را هم بگو.").more == ["نشانی موزه را هم بگو."]
    sums = (f"Find both years and work out how many years apart they are. {two}", f"{two} How many years are there between the two?", "هر دو سال را پیدا کن و بگو چند سال با هم فاصله دارند. موزه کی باز شد؟ پل کی ساخته شد؟", "پاسخ این دو پرسش چند سال با هم فاصله دارد؟ موزه کی باز شد؟ پل کی ساخته شد؟")
    for task in sums:
        assert split(task).to_work_out and split(task).more == [] and len(split(task).questions) == 2, task


def test_a_question_about_the_other_answers_is_told_from_one_that_only_says_two():
    for left in ("بین این دو تاریخ چند سال فاصله است؟", "¿Cuántos años hay entre los dos?", "Combien d'années séparent ces deux dates ?", "Сколько лет между этими двумя событиями?", "كم سنة تفصل بينهما؟", "这两件事相隔多少年？", "How many years are there between the two?", "Which of the two is older?", "How far apart are the answers to these two questions?"):
        assert about_the_others(left), left
    for own in ("When did Obama finally visit Kenya?", "هیوندای ایکوئس با کدام خودرو پلتفرم مشترک دارد؟", "Who were the two architects of the Riverside Museum?", "Can both adults and children buy a ticket?", "What did the two sides sign in 1648?", "Qui sont les deux fondateurs du musée ?", "¿Quiénes son los dos arquitectos del museo?", "هر دو معمار موزه چه کسانی بودند؟", "Что подписали обе стороны?", "What are both Branko Milanovic and Joseph Stiglitz?", "جمعیت شهر دو میلیون نفری کرج چقدر است؟"):
        assert not about_the_others(own), own


def test_a_question_that_leans_on_what_was_said_before_is_known():
    for leaning in ("When was he born?", "When was it published?", "When?", "Which is older?", "Which came first?", "How many years apart are they?", "What is the difference in years?", "او کی به دنیا آمد؟", "کدام یک قدیمی‌تر است؟", "چند سال با هم فاصله دارند؟", "¿Cuándo nació?", "Où est-il né ?", "Когда он родился?", "متى ولد هو؟", "它是哪年出版的？"):
        assert leans(leaning), leaning
    for whole in ("When did the Riverside Museum open?", "What does a ticket to the museum cost for one adult?", "چه کسی رمان مردم عادی را نوشت؟", "Quand Victor Hugo a publié Les Misérables ?"):
        assert not leans(whole), whole
    assert nameless("What does a ticket cost?") and not nameless("Who founded the Riverside Museum?") and not nameless("What happened in 1812?")
    assert nameless("قیمت بلیت چند است؟") and not nameless("رمان مردم عادی را چه کسی در سال‌های گذشته نوشته است؟")


def test_words_handed_back_are_no_answer_but_a_question_said_as_a_statement_is_one():
    task = "When did the Riverside Museum open? What does a ticket cost?"
    for back in ("Riverside Museum ticket [1].", "When did the Riverside Museum open?", "When did the Riverside Museum open [1]?", "What does a ticket cost"):
        assert handed_back(back, task, ["Riverside Museum ticket"]), back
    assert not handed_back("It opened in 1950 [1].", task, ["Riverside Museum ticket"])
    for asked, said in (("حافظ در شیراز به دنیا آمد؟", "حافظ در شیراز به دنیا آمد [1]."), ("¿París es la capital de Francia?", "París es la capital de Francia [1]."), ("Пушкин родился в Москве?", "Пушкин родился в Москве [1].")):
        assert not handed_back(said, asked, [asked]) and handed_back(said.replace(" [1]", ""), asked, []), said
    choices = "What is the capital of Australia?\nSydney\nCanberra\nMelbourne"
    assert not handed_back("Canberra [1].", choices, ["capital of Australia"])
    assert not handed_back("Trump [1].", "Who was president first, Barack H. Obama or Donald J. Trump?", [])
    # A name that was looked up stands in the passages; words only put together for the search do not.
    assert not handed_back("Ed Wood [1].", "Who was born first, Scott Derrickson or Ed Wood?", ["Ed Wood"], "Ed Wood (1924) was an American film director.")


def test_an_answer_in_another_language_is_told_from_one_that_holds_latin_names():
    persian = "موزه ریورساید در چه سالی گشایش یافت و چه کسانی از آن دیدن می‌کنند؟"
    assert in_another_language(persian, "The Riverside Museum opened in 1950 next to the old bridge in the town [1].")
    for right in ("آن کتاب Harry Potter and the Cursed Child است [1].", "رمان Normal People را Sally Rooney نوشت [1].", "Polonia Warsaw", "۱۹۵۰", "موزه ريورسايد در سال ۱۹۵۰ در كنار پل قديمى شهر گشايش يافت و مردم از آن ديدن مى‌كنند، چون زیباست."):
        assert not in_another_language(persian, right), right
    assert in_another_language("When did the Riverside Museum in the old town open, and who goes there?", "موزه ریورساید در سال ۱۹۵۰ در کنار پل قدیمی شهر گشایش یافت [1].")
    assert not in_another_language("به انگلیسی بنویس موزه ریورساید در چه سالی باز شد و کنار چیست؟", "The Riverside Museum opened in 1950 next to the old bridge in the town [1].")  # as asked


def test_latin_words_no_passage_holds_are_told_in_an_answer_of_another_script():
    asked, told = "بولسواو دروک اهل کدام کشور بود؟", "بولسواو دروک، عضو BBC Radio، اهل لهستان بود."
    assert respelled(asked, "bolswawa drok اهل لهستان بود", told)
    assert not respelled(asked, "او اهل لهستان بود و در BBC radio ساز می‌نواخت [1].", told)
    assert not respelled(asked, "او کیلومتر را km می‌نوشت.", told)  # a unit or a sign
    assert not respelled("Where was Boleslaw Drok from?", "Bolswawa Drok was from Poland.", "Boleslaw Drok was from Poland.")  # the Guardian's to see


# ---- What the second reading of the code found (13 December) ----
@pytest.mark.parametrize("opening, first, second", [
    ("Please answer these two questions:", "when did the museum open?", "how much is a ticket?"),
    ("Answer these two questions:", "When did the museum open?", "What does a ticket cost?"),
    ("به هر دو پرسش جواب بده:", "موزه ریورساید کی باز شد؟", "بلیت موزه ریورساید چند است؟"),
    ("أجب عن هذين السؤالين:", "ما عاصمة فرنسا؟", "ما عاصمة إسبانيا؟"),
    ("请回答这两个问题：", "谁写了《红楼梦》？", "谁写了《西游记》？"),
    ("Réponds à ces deux questions :", "quand le musée a-t-il ouvert ?", "combien coûte un billet ?"),
    ("Responde a estas dos preguntas:", "¿cuándo abrió el museo?", "¿cuánto cuesta la entrada?"),
    ("Ответь на эти два вопроса:", "когда открылся музей?", "сколько стоит билет?"),
])
def test_an_opening_before_a_colon_is_no_part_of_the_first_question(opening, first, second):
    asked = split(f"{opening} {first} {second}")
    assert asked.questions == [first, second] and not asked.left and not asked.more


def test_list_marks_are_no_part_of_the_questions():
    for one, two in (("1) ", "2) "), ("1. ", "2. "), ("Q1: ", "Q2: "), ("(a) ", "(b) "), ("۱- ", "۲- "), ("- ", "- ")):
        asked = split(f"{one}Who founded the Riverside Museum?\n{two}When was she born?")
        assert asked.questions == ["Who founded the Riverside Museum?", "When was she born?"] and not asked.more and not asked.before, one
    whole = ["What is 17 * 23?", "Who won the match (b) in 1914 - 1918?"]
    assert split(" ".join(whole)).questions == whole  # inside a question nothing is a list's mark
    assert split("1、谁写了《红楼梦》？\n2、他是哪年出生的？").questions == ["谁写了《红楼梦》？", "他是哪年出生的？"]
    assert split("When did it open in 1950. 1950 tickets or more? Who paid?").questions[0].endswith("1950 tickets or more?")  # a number of its own


def test_a_greeting_or_a_polite_request_is_no_question_of_the_task():
    two = "When did the Riverside Museum open? What does a ticket cost?"
    for before in ("Can you answer these two questions?", "Could you please answer my questions?", "Hi, how's it going?", "Can you help me with my homework?"):
        assert split(f"{before} {two}").questions == ["When did the Riverside Museum open?", "What does a ticket cost?"] and not split(f"{before} {two}").left, before
    for task in ("سلام چطوری؟ موزه ریورساید کی باز شد؟", "你好吗？谁写了《红楼梦》？", "¿Qué tal? ¿Cuándo abrió el museo?", "Bonjour, ça va ? Quand le musée a-t-il ouvert ?", "كيف الحال؟ متى افتتح المتحف؟", "Привет, как ты? Когда открылся музей?"):
        assert split(task).questions == [], task  # one question is left, and one is the agent's as it is
    persian = split("می‌توانی به این دو پرسش جواب بدهی؟ موزه ریورساید کی باز شد؟ بلیت موزه ریورساید چند است؟")
    assert len(persian.questions) == 2 and not persian.left


def test_a_question_is_whole_at_an_abbreviation_and_at_a_mark_inside_a_title():
    for task in ("¿Qué pasó en EE. UU. en 1929? ¿Quién era el presidente?", "Que s'est-il passé en 52 av. J.-C. à Alésia ? Qui a gagné ?", "Кто такой проф. Преображенский? Кто его создал?", "What does art. 155 say? Who wrote it?"):
        assert len(split(task).questions) == 2 and split(task).questions[0] == task[: task.index("?") + 1], task
    assert split("《谁动了我的奶酪？》是谁写的？").questions == []
    assert split("When did the Riverside Museum\nopen? What does a ticket\ncost?").questions == ["When did the Riverside Museum open?", "What does a ticket cost?"]


def test_a_pronoun_leans_whatever_else_the_question_names():
    for leaning in ("What did he publish in 1862?", "Was she born in London?", "And Amazon?", "Est-il mort à Paris ?", "Он родился в Москве?", "و آمازون؟", "¿Y Amazon?"):
        assert leans(leaning), leaning
    for alone in ("تیم ملی ایران و تیم ملی آرژانتین چند بار با هم بازی کرده‌اند؟", "ما هي عاصمة إسبانيا؟", "من هو مخترع الهاتف؟", "土耳其的首都是哪里？", "吉他是谁发明的？", "那不勒斯在哪个国家？", "Quand le musée a-t-il ouvert ?", "When did Victor Hugo publish his first novel?"):
        assert not leans(alone), alone


def test_what_is_asked_of_the_answers_is_worked_out_or_looked_for():
    for sums in ("How many years are there between the two?", "Which of the two is older?", "بین این دو چند سال فاصله است؟", "¿Cuántos años hay entre los dos?", "这两件事相隔多少年？", "What is the sum of the two?", "Combien d'années séparent ces deux dates ?", "Сколько лет между этими двумя событиями?", "كم سنة تفصل بينهما؟"):
        assert is_worked_out(sums), sums
    for looked_for in ("Who designed both?", "What happened in those two years?", "Do the two have the same owner?", "这两个人是哪个朝代的？", "این دو از کدام کشور آمده‌اند؟", "¿De qué país son ambas?"):
        assert not is_worked_out(looked_for), looked_for


def test_the_words_asking_for_a_number_from_the_answers_are_kept():
    assert split("When did it open? Who painted its door? Also say how many years lie between the two.").wanted == ["Also say how many years lie between the two."]


def test_what_was_spoken_of_is_what_names_something_and_the_last_answer():
    """"When did the Town Hall open? What does a ticket cost?": with "It opened in 1962." alone before it, the second was
    answered with another place's price."""
    hall = ["When did the Town Hall open?", "It opened in 1962 [1]."]
    assert spoken_of(hall) == "When did the Town Hall open? It opened in 1962."
    assert spoken_of(["Who founded the museum?", "Ada Byron founded the museum [1]."]) == "Ada Byron founded the museum."
    assert spoken_of(["¿Quién escribió el Quijote?", "Miguel de Cervantes escribió el Quijote [1].", "¿Cuándo nació?", "1547 [1]"]) == "Miguel de Cervantes escribió el Quijote. 1547"
    assert spoken_of(["This is about the Town Hall."]) == "This is about the Town Hall." and spoken_of([]) == ""
    # A script without capitals: the last question that can be understood alone goes with the answer.
    assert spoken_of(["شاهنامه را چه کسی سرود؟", "فردوسی [1]", "او کی به دنیا آمد؟", "سال ۹۴۰ [1]"]) == "شاهنامه را چه کسی سرود؟ سال ۹۴۰"


def test_what_a_question_asks_for():
    assert asks_which("Which of the two is larger?") and asks_which("کدام یک بلندتر است؟") and not asks_which("How far apart are the two?")
    for when in ("When was it published?", "In what year did it open?", "کی باز شد؟", "متى افتتح؟", "Quand ?", "¿Cuándo nació?", "Когда?", "它是哪年开放的？"):
        assert asks_for("a date", when), when
    for not_when in ("Who wrote it?", "What does it cost?", "چه کسی آن را نوشت؟"):
        assert not asks_for("a date", not_when), not_when
    for other in ("What is 17 * 23?", "What documents are in the library?", "در کتابخانه چه سندهایی هست؟", "¿Qué documentos hay?"):
        assert asks_for("another tool", other), other
    assert not asks_for("another tool", "When did the Riverside Museum open?")
    for distance in ("How far apart are the two numbers?", "Say how many years apart they are.", "بین این دو چند سال فاصله است؟", "两者相差多少？", "Quelle est la différence entre les deux ?"):
        assert is_how_far(distance), distance
    assert not is_how_far("How much profit is left between the two?")


def test_a_yes_or_a_no_is_heard_in_the_seven_languages():
    for said in ("Yes, it did.", "No, it opened later.", "بله، باز شد.", "خیر، نشد.", "نعم، افتتح.", "Sí, abrió.", "Oui, il a ouvert.", "Да, открылся.", "是的，开放了。", "不，没有。"):
        assert is_yes_or_no(said), said
    for said in ("Nobody knows.", "It opened.", "لازم است", "Notre-Dame", "Dans la ville", "نهاوند شهری است"):
        assert not is_yes_or_no(said), said


def test_how_many_years_lie_between_two_answers_is_told_from_every_other_question_about_them():
    yes = ("How many years lie between the answers to these two questions?", "How many years are there between the two?", "work out how many years apart they are.",
           "بین این دو چند سال فاصله است؟", "بگو چند سال با هم فاصله دارند.", "كم سنة بينهما؟", "Combien d'années les séparent ?", "¿Cuántos años hay entre los dos?", "Сколько лет между ними?", "两者相隔多少年？")
    no = ("Which of them is older, and by how many years?", "How many years did both last?", "How many metres higher is the first?", "How many days lie between the two?", "Are they the same age?", "چند سال طول کشیدند؟")
    assert [each for each in yes if not asks_years_between(each)] == [] and [each for each in no if asks_years_between(each)] == []


def test_a_persian_question_for_a_day_or_a_date_asks_for_a_date():
    for question in ("چه روزی به دنیا آمده است؟", "روزی که او به دنیا آمده است کدام تاریخ است؟", "در چه سالی تأسیس شد؟", "کدام سال رخ داد؟"):
        assert asks_for("a date", question), question
