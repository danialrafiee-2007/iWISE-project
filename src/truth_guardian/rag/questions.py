"""What a task asks, taken apart (D-404).

Given a task of two questions, the small local model searched for one of them, or for both at once, and gave one answer
with no word on the other. So the agent (rag/agent.py) takes the questions apart here, in the person's own words, and has
each searched for and answered by itself. The same model hands a question back as its answer, or answers in another
language than it was asked in; both are told here too. All of it is by rule, in the site's seven languages."""

import re
import unicodedata
from collections.abc import Sequence
from typing import NamedTuple

from truth_guardian.language import detect, same_language, script
from truth_guardian.text import split_sentences

MAX_QUESTIONS = 4  # a task of more is left to the agent as it is, so that none of them is lost without a word
CITED = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]")
_ASKS = re.compile(r"[?؟？][»”\"')\]》」』）]*$")


class Asked(NamedTuple):
    questions: list[str]  # each to be searched for by itself
    left: list[str]  # those about the others' answers: "How many years are there between the two?"
    before: list[str]  # what the task says before its first question, such as what it is about
    more: list[str]  # what else it says or asks for, apart from thanks and "answer both questions"
    wanted: list[str]  # what it asks of the answers together in words: "Say how many years apart they are."

    @property
    def to_work_out(self) -> bool:
        return bool(self.left or self.wanted)


NOT_TAKEN_APART = Asked([], [], [], [], [])


# ---- The task's sentences ----
# The sentence splitter leaves an opening mark with the question before it: "¿Quién ...? ¿" and "Cuándo nació?".
_OPENS = re.compile(r"(?<=[?؟？])[ \t]*(?=[¿«“„(]|\"\w)")
_SHORTENED = re.compile(
    r"(?:^|[\s.(-])(?:[^\W\d_]|No|Nr|St|Mr|Mrs|Ms|Dr|Sr|Jr|Prof|approx|Mme|Mlle|av|apr|art|EE|UU|Sra|Dra|Sta|núm|pág|aprox"
    r"|гг|ул|им|проф|тыс|млн|млрд|руб)\.$",
    re.IGNORECASE,
)
# What marks a line of a list: "1)", "2.", "Q1:", "(a)", "۱-", "1、", "-".
_LISTED = re.compile(r"\s*(?:[-•*–]\s+|(?:Q\s*)?\(?\d{1,2}(?:[)、]|[.:](?=\s|[^\W\d]|$)|[-–](?=\s))\s*|\(?[a-dA-D]\)\s*)")
_CLOSED = re.compile(r"[.?!:;…؟؛。？！：；][»”\"')\]》」』）]*$")


def _sentences(task: str) -> list[str]:
    """The task's sentences, one cut at an abbreviation, at a line's end or at a question it only quotes put together again."""
    text = _OPENS.sub("\n", task)
    whole, end = [], 0
    for piece in split_sentences(text):
        said, gap = piece.text.strip(), text[end : piece.start]
        end = piece.end
        quoted = whole and re.search(r"[?؟？][»”\"']$", whole[-1]) and not said[:1].isupper()
        if whole and "\n" not in gap and ((_SHORTENED.search(whole[-1]) and said[:1] != "¿") or said[:1] in "»”)》」』）" or quoted):
            whole[-1] += gap + said
        elif whole and gap.count("\n") == 1 and not _CLOSED.search(whole[-1]) and not _LISTED.match(said) and not _plain(whole[-1]):
            whole[-1] += f" {said}"
        else:
            whole.append(said)
    return whole


_COURTESY = re.compile(
    r"^(?:\W*(?:hi|hello|hey|please|سلام|مرحبا|bonjour|salut|hola|привет|здравствуйте|你好)\b)*\W*(?:"
    r"(?:can|could|will|would) you (?:please )?help(?: me)?(?: with (?:this|something|my \w+))?|how are you|how'?s it going|may i ask(?: you)?(?: something)?|did you know"
    r"|(?:آیا )?(?:می[‌ ]?توان(?:ی|ید)|می[‌ ]?تون(?:ی|ید)) (?:به من )?کمک(?:م| من)? (?:کنی|کنید)|(?:حالت |حال شما )?(?:چطوره?|چطوری|چطور است)|خوبی"
    r"|(?:هل )?(?:يمكنك|تستطيع) مساعدتي|كيف (?:حالك|الحال)|(?:peux-tu|pouvez-vous) m'aider|comment (?:vas-tu|allez-vous)|ça va|(?:puedes|podrías|puede) ayudarme"
    r"|cómo estás|qué tal|(?:можешь|можете|не могли бы вы) (?:мне )?помочь(?: мне)?|как (?:дела|ты|вы)|你?能帮我吗|你好吗)\W*$",
    re.IGNORECASE,
)
_CAN_YOU = re.compile(
    r"\W*(?:(?:can|could|will|would) you|(?:آیا )?(?:می[‌ ]?توان|می[‌ ]?تون)(?:ی|ید)|(?:هل )?(?:يمكنك|تستطيع)|peux-tu|pouvez-vous|pourriez-vous|puedes|puede|podrías"
    r"|(?:ты |вы )?мож(?:ешь|ете)|не могли бы вы|你?能|你?可以)(?!\w*[-'’])",
    re.IGNORECASE,
)
# The words of a sentence that only says to answer the questions, or thanks for it.
_PLAIN = set(
    "please answer answers answering help reply respond both all each every one these those the following two three four my of for me to questions question below briefly shortly in i need want would like know have things thing thank thanks you very much advance and a few "
    "لطفا به هر دو این سه چهار پرسش پرسشها سوال سوالات ها های زیر جواب پاسخ بده دهید بدهید بدهی بدی را همه من کوتاه چیز می میخواهم خواهم بدانم دارم ممنون ممنونم متشکرم مرسی سپاس خیلی و "
    "من فضلك أجب أجيب الإجابة عن على السؤالين الأسئلة هذين هذه كلا التالية التاليين الآتية شكرا جزيلا لك لدي سؤالان "
    "réponds répondez répondre aux à deux les ces mes suivantes s il te plaît vous merci beaucoup j ai "
    "responde responda responder contesta contestar a mis las dos preguntas ambas estas siguientes por favor gracias muchas tengo "
    "ответь ответьте ответить на мои оба эти вопроса вопросы следующие пожалуйста спасибо большое два у меня есть".split()
)
_PLAIN_HAN = set("请回答这些两个下列以下面的所有全部都问题我有想知道谢谢你们非常感吗")


def words_of(text: str) -> str:
    return " ".join(re.findall(r"\w+", CITED.sub("", text).casefold()))


def _plain(sentence: str) -> bool:
    bare = "".join(c for c in unicodedata.normalize("NFC", sentence) if unicodedata.category(c) != "Mn")
    return all(word in _PLAIN or set(word) <= _PLAIN_HAN for word in words_of(bare).split())


def _without_opening(sentence: str) -> str:
    """The sentence without its list mark and without words that only say to answer: "Answer these two questions: when ...?"."""
    unlisted = lambda text: text[mark.end() :] if (mark := _LISTED.match(text)) else text
    sentence = unlisted(sentence)
    opening = re.match(r"([^:：?؟？]+)[:：]\s*(?=\S)", sentence)
    return unlisted(sentence[opening.end() :]) if opening and _plain(opening.group(1)) else sentence


def _asks_nothing(sentence: str) -> bool:
    """A greeting, a polite request ("Can you answer these two questions?") or a list mark left by itself."""
    request = _CAN_YOU.match(sentence)
    return not re.search(r"[^\W\d_]", sentence) or bool(_COURTESY.match(sentence)) or bool(request and _plain(sentence[request.end() :]))


# ---- Questions about the other questions' answers ----
_THE_OTHERS = re.compile(
    r"\b(?:the|these|those) two\b|\bboth\b|\bbetween them\b|\b(?:این|آن|هر) دو\b|بین آن‌?ها|\bهذين\b|\bهاتين\b|\bكلا\b|بينهما|\b(?:los|las|estos|estas|esos|esas) dos\b"
    r"|\bamb[oa]s\b|entre ellos|entre ellas|\b(?:les|ces) deux\b|entre eux|entre elles|\b(?:эти|этих|этими) дв\w+|\bоб[ае]\b|\bобо?их\b|между ними|这两|两者|二者|它们之间",
    re.IGNORECASE,
)
# What may follow such words when they stand for the answers. Any other name after them is a thing of its own, as in "the
# two architects of the museum": that question is for a search.
_THE_ANSWERS = re.compile(
    r"\s*(?:(?:of them|numbers?|years?|dates?|events?|answers?|questions?|values?|is|was|are|were|came|has|have|did"
    r"|années?|événements?|réponses?|questions|est|sont|années|años?|fechas?|eventos?|respuestas?|preguntas|es|son"
    r"|событи\w*|дат\w*|год\w*|ответ\w*|вопрос\w*|تاریخ|سال|عدد|پرسش|پاسخ|جواب|رویداد|چند|کدام|از|با|السؤالين|التاريخين|الحدثين|الرقمين)(?!\w).*"
    r"|(?:件事|个|年|者|相|哪|之).*)?\W*$",
    re.IGNORECASE | re.DOTALL,
)
_NAME = re.compile(r"(?<=[\w,»”\"'] )(?!I(?:\b|['’]))[«“\"'(]?[A-ZÀ-ÖØ-ÞА-ЯЁ]")  # a capital that does not begin the sentence
_OWN_NAME = re.compile(rf"\d|{_NAME.pattern}")  # that, or a number


def about_the_others(sentence: str) -> bool:
    """Whether a sentence of a task is about the answers to its questions ("between the two"), and so for no search."""
    found = None
    for found in _THE_OTHERS.finditer(sentence):
        pass
    return found is not None and not _OWN_NAME.search(sentence) and bool(_THE_ANSWERS.match(sentence[found.end() :]))


def split(task: str) -> Asked:
    """The questions of a task that asks from two to MAX_QUESTIONS; of any other no question, so it stays as it is."""
    sentences = [said for s in _sentences(task) if not _asks_nothing(said := _without_opening(s))]
    asking = [i for i, s in enumerate(sentences) if _ASKS.search(s)]
    if not 1 < len(asking) <= MAX_QUESTIONS:
        return NOT_TAKEN_APART
    questions = [sentences[i] for i in asking if not about_the_others(sentences[i])]
    left = [sentences[i] for i in asking if about_the_others(sentences[i])]
    told = [i for i, s in enumerate(sentences) if i not in asking and not _plain(s)]
    more = [i for i in told if not about_the_others(sentences[i])]
    before = [sentences[i] for i in more if i < asking[0]]
    if not questions:
        return NOT_TAKEN_APART
    return Asked(questions, left, before, [sentences[i] for i in more], [sentences[i] for i in told if i not in more])


# ---- A question that cannot be understood alone ----
_POINTS = re.compile(
    r"\b(?:it|its|he|she|his|hers?|him|they|them|theirs?)\b|\b(?:او|وی|آن|آنها|ایشان)\b|آن‌ها|\b(?:هو|هي|هما|ذلك|تلك)\b|\b(?:il|elle|ils|elles|sa|ses|leurs?|lui|cela|ça)\b"
    r"|\b(?:él|ella|ellos|ellas|sus?|eso|esto)\b|\b(?:он|она|оно|они|его|её|ее|их|ему|ей|им|них|нём|нем|ней)\b|[他她它其]|那(?!些)",
    re.IGNORECASE,
)
# Words that look like one and point at nothing said before: "ما هي عاصمة", "土耳其", and "Quand le musée a-t-il ouvert ?".
_POINTS_AT_NOTHING = re.compile(
    r"\b(?:ما|من|ماذا)\s+(?:هو|هي|هم|هما)\b|其他|其中|土耳其|马其顿|尤其|吉他|那不勒斯|\b(?:le|la|les|un|une|ce|cette|ces)\s+\w[^?]*-(?:t-)?(?:il|elle|ils|elles)\b|\bl['’]\w[^?]*-(?:t-)?(?:il|elle)\b",
    re.IGNORECASE,
)
_SOMEONE = re.compile(r"(?:he|she|they|او|وی|ایشان|هو|هي|هما|il|elle|ils|elles|él|ella|ellos|ellas|он|она|они|他|她)", re.IGNORECASE)
_AND = re.compile(r"\W*(?:(?:and|what about|how about|و|et|y|а|и)\s+|那)", re.IGNORECASE)
_COMPARES = re.compile(
    r"\b(?:older|younger|newer|earlier|later|first|last|longer|shorter|higher|taller|lower|bigger|larger|smaller|apart|difference|sum|total|altogether)\b"
    r"|فاصله|اختلاف|تفاوت|قدیمی[‌ ]?تر|جدید[‌ ]?تر|زودتر|دیرتر|بزرگ[‌ ]?تر|بلند[‌ ]?تر|مجموع|أقدم|أحدث|الفرق|أكبر|أعلى|مجموع"
    r"|\bplus (?:ancien|vieux|vieille|récent|grand|haut|tôt)\w*|\b(?:premier|première|différence|écart|somme)\b|\bmás (?:antigu|viej|nuev|grande|alt)\w*|\b(?:primero|primera|diferencia|suma)\b"
    r"|\b(?:старше|раньше|позже|больше|выше|разниц\w*|сумм\w*)\b|更早|更晚|更高|更大|相差|相隔|总和|差",
    re.IGNORECASE,
)
_HAN = re.compile(r"[㐀-鿿]")


def _length(text: str) -> int:
    """Its words; Chinese, which writes none apart, two characters each."""
    return len(words_of(_HAN.sub(" ", text)).split()) + (len(_HAN.findall(text)) + 1) // 2


def has_capitals(text: str) -> bool:
    """Whether the text's script tells names by a capital."""
    return script(text)[0] in ("Latin", "Cyrillic", "Greek")


def nameless(question: str) -> bool:
    """Whether a question names nothing of its own: no number and no name, or, in a script without capitals, few words."""
    return not _OWN_NAME.search(question) and (has_capitals(question) or _length(question) <= 6)


def leans(question: str) -> bool:
    """Whether a question needs what was said before it to be understood: "When was he born?", "When?", "Which is older?",
    "And Amazon?". A pronoun for a person counts beside a name that comes after it: "Was she born in London?"."""
    asked = _POINTS_AT_NOTHING.sub(" ", question)
    points, named = _POINTS.search(asked), _OWN_NAME.search(asked)
    if points and (not named or (points.start() < named.start() and _SOMEONE.fullmatch(points.group()))):
        return True
    more = _AND.match(question)
    return bool(more and _length(question[more.end() :]) <= 2) or (nameless(question) and (_length(question) <= 2 or bool(_COMPARES.search(question))))


_HOW_LONG = re.compile(
    r"\bhow (?:many|much|far|long)\b.*\b(?:years?|months?|days?|centur\w+|between)\b|چند\s+(?:سال|ماه|روز|قرن)|كم\s+(?:سنة|عام\w*|شهر\w*|يوم\w*)"
    r"|\bcombien (?:d['’]années|de (?:mois|jours|siècles|temps))|\bcuánt[oa]s (?:años|meses|días|siglos)|\bсколько (?:лет|месяцев|дней|веков)|多少[年天]|几[年天]|多久",
    re.IGNORECASE,
)


_YEARS = re.compile(r"\byears?\b|سال|سنة|سنوات|عام|\b(?:ans|années|años|лет|годы?|года)\b|年", re.IGNORECASE)
_BETWEEN = re.compile(r"\b(?:between|entre|lie|passed)\b|بین|بين|\bмежду\b|之间|相隔|相差", re.IGNORECASE)


def asks_years_between(question: str) -> bool:
    """Whether a question about two answers is only how many years lie between them, which is plain arithmetic."""
    return bool(_HOW_LONG.search(question) and _YEARS.search(question) and (_HOW_FAR.search(question) or _BETWEEN.search(question))) and not asks_which(question)


def is_worked_out(question: str) -> bool:
    """Whether a question about the others' answers compares them or counts between them. Any other, like "Who designed
    both?", is for a search."""
    return bool(_COMPARES.search(question) or _HOW_LONG.search(question))


def spoken_of(said: Sequence[str]) -> str:
    """What the questions and answers so far are about, in their own words, for a question that cannot be understood alone:
    the last of them, behind the last that names something when it names nothing itself ("It opened in 1962.")."""
    said = [re.sub(r"\s+(?=[.。]|$)", "", CITED.sub("", text)).strip() for text in said if text]
    names = lambda text: bool(_NAME.search(text)) if has_capitals(text) else bool(_ASKS.search(text)) and not leans(text)
    if not said or names(said[-1]):
        return said[-1] if said else ""
    named = next((text for text in reversed(said) if names(text)), "")
    return f"{named} {said[-1]}".strip()


_WHICH = re.compile(r"\b(?:which|whose|who)\b|کدام|چه کسی|أي(?:هما)?\b|\bمن منهما\b|\b(?:quel|quelle|lequel|laquelle|qui|cuál|quién|qué|кто|котор\w*|како\w*)\b|哪|谁", re.IGNORECASE)
_HOW_FAR = re.compile(
    r"\b(?:apart|differen\w+|distance|older|younger|later|earlier|higher|taller|longer|larger|bigger|more)\b|فاصله|اختلاف|تفاوت|فرق|الفرق|أقدم|أعلى|\b(?:écart|différence|sépar\w+|distance)\b"
    r"|\b(?:diferencia|distancia|separan?)\b|разниц\w*|\bразделя\w*|相差|相隔|差",
    re.IGNORECASE,
)
_ASKED_FOR = {
    "a date": re.compile(r"\bwhen\b|\b(?:what|which) (?:year|date|day)\b|(?<!\w)کی(?!\w)|(?:چه|کدام) (?:سال|زمان|تاریخ|روز)|متى|أي (?:سنة|عام)|\bquand\b|\bquelle année\b|\bcuándo\b|\bqué año\b|\bкогда\b|\bкаком году\b|何时|什么时候|哪一?年", re.IGNORECASE),
    # A sum, or the documents themselves: no passage holds the answer, a tool has it.
    "another tool": re.compile(r"\d\s*[-+*/×÷^]\s*\d|\b(?:documents?|files?|library)\b|اسناد|سند|فایل|کتابخانه|المستندات|الوثائق|ملفات|المكتبة|\b(?:fichiers?|bibliothèque|documentos?|archivos?|biblioteca)\b|документ|файл|библиотек|文档|文件|文库", re.IGNORECASE),
}


def asks_which(question: str) -> bool:
    """Whether what is asked of the answers together is one of them, and not only a number worked out from them."""
    return bool(_WHICH.search(question))


def is_how_far(question: str) -> bool:
    """Whether a question is how far apart two values are, so that their order says nothing."""
    return bool(_HOW_FAR.search(question))


def asks_for(what: str, question: str) -> bool:
    """Whether a question asks for "a date", or for what "another tool" than a search has."""
    return bool(_ASKED_FOR[what].search(question))


_TELL_ME = re.compile(
    r"\W*(?:(?:and|also|then|please|و|همچنین|لطفا|et|aussi|y|también|и|также|还|也|请)\W+)*(?:tell|say|give|list|name|find|explain|describe|write|add|show|بگو|بگویید|بنویس|توضیح|نام|فهرست|پیدا"
    r"|أخبرني|اذكر|اشرح|اكتب|وضح|dis|dites|donne|donnez|explique|expliquez|écris|indique|di|dime|diga|explica|escribe|indica|añade|скажи|скажите|расскажи|объясни|напиши|назови|укажи|告诉我|说明|列出|写出|解释)(?!\w)",
    re.IGNORECASE,
)


def requests(task: Asked) -> list[str]:
    """What a task asks for in words besides its questions: "Also tell me who runs the shop."."""
    return [sentence for sentence in task.more if sentence not in task.before and _TELL_ME.match(sentence)]


# ---- What the small model gives back ----
def stated(answer: str) -> bool:
    """Whether an answer is a statement that cites a passage, so that the question's own words may be the answer to it."""
    return bool(CITED.search(answer)) and not _ASKS.search(CITED.sub("", answer).strip())


def is_yes_or_no(answer: str) -> bool:
    """Whether an answer begins with a yes or a no, so that the question's own words after it are no echo."""
    return bool(re.match(r"\W*(?:(?:yes|no|بله|آره|خیر|نه|نعم|لا|كلا|sí|oui|non|да|нет)(?![\w\u200c'’-])|是的|是[，,。]|不是|不[，,。]|没有[，,。])", answer, re.IGNORECASE))


def handed_back(answer: str, task: str, searched: Sequence[str], told: str = "") -> bool:
    """Whether an answer is only the words the agent searched for, or a question of the task: all of them stand in what the
    tools said or in the task, so no check objects to them. told: what the tools said; a name looked up stands there
    word for word and may be the answer, words put together for a search do not."""
    said, asked = words_of(answer), words_of(task)
    if said and said in {asked, *(words_of(s) for s in _sentences(task) if _ASKS.search(s))}:
        return not stated(answer)
    if said in {words_of(query) for query in searched} and f" {said} " not in f" {words_of(told)} ":
        return True
    return bool(said) and bool(_ASKS.search(CITED.sub("", answer).strip())) and f" {said} " in f" {asked} "


_LATIN_WORD = re.compile(r"[A-Za-zÀ-ɏ][\wÀ-ɏ'’.-]*")
_PERSIAN_ONLY = re.compile(r"[پچژگ]|(?<!\w)(?:است|را|که|از|این|می)(?!\w)")
_NAMED = {  # each language as the seven name it
    "en": "english|انگلیسی|الإنجليزية|英语|英文|anglais|английск|inglés", "fa": "persian|farsi|فارسی|الفارسية|波斯语|persan|персидск|persa",
    "ar": "arabic|عربی|العربية|阿拉伯语|arabe|арабск|árabe", "fr": "french|فرانسه|فرانسوی|الفرنسية|法语|法文|français|французск|francés",
    "es": "spanish|اسپانیایی|الإسبانية|西班牙语|espagnol|испанск|español", "ru": "russian|روسی|الروسية|俄语|俄文|russe|русск|ruso",
    "zh": "chinese|چینی|الصينية|中文|汉语|chinois|китайск|chino",
}


def in_another_language(task: str, answer: str) -> bool:
    """Whether an answer is surely in another language than the task, which the task did not ask for. Names in Latin letters
    in a Persian sentence do not make it another, nor do Persian words typed with the Arabic yeh and kaf."""
    said = CITED.sub("", answer)
    if _PERSIAN_ONLY.search(said):
        said = said.translate(str.maketrans("يىك", "ییک"))
    if same_language(task, said):
        return False
    if script(task)[0] != "Latin":
        rest = _LATIN_WORD.sub(" ", said)
        if _length(rest) >= 3 and script(rest)[0] == script(task)[0] and same_language(task, rest):
            return False
    asked_for = _NAMED.get(detect(said).code or "")
    return not (asked_for and re.search(asked_for, task, re.IGNORECASE))


def respelled(question: str, answer: str, told: str) -> bool:
    """Whether an answer to a question of another script holds a word in Latin letters that neither the question nor the
    passages hold: a name the small model spelled out by its sound."""
    if script(question)[0] == "Latin":
        return False
    words = lambda text: {word.casefold().strip(".'’-") for word in _LATIN_WORD.findall(text)}
    return any(len(word) > 3 for word in words(CITED.sub("", answer)) - words(f"{question} {told}"))
