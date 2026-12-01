"""The online answer with the conversation it belongs to, and the last look when the online model has none (D-252).

The owner's order (2026-12-01): a question the documents do not answer goes to the free online model with the
conversation it belongs to (rag/memory.py, rag/free.py). When that model has no answer, or does not answer at all (busy,
no connection), the Guardian looks again on this computer: the person's own words earlier in the conversation, and the
documents and what it learned online a little under their usual line (MARGIN); the local model answers from what is
there, and the Guardian checks that answer as any other. Only when nothing anywhere holds an answer does it say so, in
the question's language (seven, as the site), and its report lists every place it looked and what each gave, so the gap
is never filled with an answer made up.

    documents (rag/answer.py) -> online, with the conversation -> answered: checked against the web and the person's words
                                                               -> no answer, or no connection: the person's words and the
                                                                  documents again -> the local model answers, checked
                                                                                  -> nothing: "no answer was found", said
"""

import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

from truth_guardian.language import detect, script
from truth_guardian.rag import free, memory as memories
from truth_guardian.rag.answer import Answer, Step, answer
from truth_guardian.rag.generators import NotAvailable
from truth_guardian.rag.library import LEARNED, MINE, PROJECT
from truth_guardian.rag.words import terms

# How far under the documents' own line a passage still counts in the last look: about one step of the lines the library
# keeps by language (0.806 to 0.858), so only near misses come in; the local model is told to say when they hold no
# answer, and the Guardian checks what it writes.
MARGIN = 0.03
SAID_PASSAGES = 5  # of the person's own words given to the local model
NO_DATA = {
    "en": "No answer was found: not in your documents, nor in what Truth Guardian has learned, nor in this conversation, and the online model had none. So none is given, rather than one made up.",
    "fa": "پاسخی پیدا نشد: نه در اسناد شما، نه در آموخته‌های Truth Guardian، نه در این گفتگو، و مدل آنلاین هم پاسخی نداشت. پس به‌جای ساختن پاسخ، پاسخی داده نمی‌شود.",
    "ar": "لم يُعثر على إجابة: لا في مستنداتك، ولا فيما تعلّمه Truth Guardian، ولا في هذه المحادثة، ولم يكن لدى النموذج على الإنترنت إجابة. لذلك لا تُقدَّم إجابة بدلًا من اختلاق واحدة.",
    "fr": "Aucune réponse n'a été trouvée : ni dans vos documents, ni dans ce que Truth Guardian a appris, ni dans cette conversation, et le modèle en ligne n'en avait pas. Aucune n'est donc donnée, plutôt que d'en inventer une.",
    "ru": "Ответ не найден: ни в ваших документах, ни в том, что узнал Truth Guardian, ни в этом разговоре, а у онлайн-модели его не было. Поэтому ответ не даётся, чтобы не выдумывать его.",
    "es": "No se encontró ninguna respuesta: ni en sus documentos, ni en lo que Truth Guardian ha aprendido, ni en esta conversación, y el modelo en línea no tenía ninguna. Por eso no se da ninguna, en lugar de inventarla.",
    "zh": "没有找到答案：您的文档、Truth Guardian 学到的内容和本次对话中都没有，在线模型也没有答案。因此不给出答案，而不是编造一个。",
}
NO_DATA_OFFLINE = {
    "en": "The online model did not answer just now, and nothing on this computer holds an answer: not your documents, nor what Truth Guardian has learned, nor this conversation. Ask again in a moment.",
    "fa": "مدل آنلاین همین حالا پاسخ نداد، و در این رایانه هم پاسخی نیست: نه در اسناد شما، نه در آموخته‌های Truth Guardian و نه در این گفتگو. کمی بعد دوباره بپرسید.",
    "ar": "لم يُجب النموذج على الإنترنت الآن، ولا يوجد على هذا الحاسوب ما يجيب: لا في مستنداتك، ولا فيما تعلّمه Truth Guardian، ولا في هذه المحادثة. أعد السؤال بعد قليل.",
    "fr": "Le modèle en ligne n'a pas répondu à l'instant, et rien sur cet ordinateur ne contient de réponse : ni vos documents, ni ce que Truth Guardian a appris, ni cette conversation. Reposez la question dans un moment.",
    "ru": "Онлайн-модель сейчас не ответила, и на этом компьютере ответа нет: ни в ваших документах, ни в том, что узнал Truth Guardian, ни в этом разговоре. Спросите ещё раз чуть позже.",
    "es": "El modelo en línea no respondió ahora mismo, y nada en este equipo contiene una respuesta: ni sus documentos, ni lo que Truth Guardian ha aprendido, ni esta conversación. Vuelva a preguntar en un momento.",
    "zh": "在线模型刚才没有回答，这台电脑上也没有答案：您的文档、Truth Guardian 学到的内容和本次对话中都没有。请稍后再问一次。",
}
LOOKED_AGAIN = (
    "the online model had no answer, so Truth Guardian looked again on this computer, in this conversation and the "
    "documents, and the local model answered from what is there"
)
LOOKED_AGAIN_OFFLINE = (
    "the online model did not answer, so Truth Guardian looked again on this computer, in this conversation and the "
    "documents, and the local model answered from what is there"
)
NOTHING = (
    "no answer was found in the documents, in what Truth Guardian learned online, in this conversation or from the "
    "online model, so none is given rather than one made up"
)
SAID_ONLINE = "the online model replied: "
# The small local model, told to answer NOT_IN_DOCUMENTS when the passages hold no answer, sometimes says so in its own
# words instead ("در این متن از شماره‌ی پلاک خانه‌ی شما صحبت نشده است", in the owner's trial): such a short answer, in
# any of the seven languages, is no answer either.
NOT_SAID = re.compile(
    r"\b(?:not (?:mentioned|stated|given|said)|(?:does|do) not (?:say|mention|contain|state|give)|no information)\b"
    r"|صحبت نشده|اشاره(?:‌|\s)?(?:ای)? نشده|ذکر نشده|نیامده|اطلاعاتی (?:وجود ندارد|نیست|نیامده)"
    r"|لم ي[ُ]?ذكر|لا ي?تذكر|لا يذكر|لا توجد معلومات|لا تتضمن"
    r"|n'est pas (?:mentionné|indiqué|précisé)|ne (?:mentionne|dit|précise|contient) pas|aucune information"
    r"|не упоминается|не указан|не сказано|нет (?:информации|сведений)"
    r"|no se (?:menciona|indica|dice)|no (?:dice|menciona|indica|contiene)\b|no hay información"
    r"|没有提到|未提及|没有提及|没有相关信息|没有说明|未说明",
    re.I,
)


# Its ways are many ("در این متن وجود شماره‌ی پلاک خانه‌ی شما نیست", the next trial), so also: a short answer that speaks
# of the text, the documents or the conversation with a "not" in it and cites none of them. An answer from the documents
# cites the passage it rests on; one that only says the passages lack it has nothing to cite.
OF_THE_TEXT = re.compile(
    r"\b(?:text|texts|documents?|passages?|conversation|sources?)\b|متن|اسناد|سند|منابع|منبع|گفتگو|گفت‌وگو"
    r"|النص|النصوص|المستندات|الوثائق|المحادثة|المصادر|\b(?:texte|textes|passages?|conversation)\b"
    r"|текст|документ|разговор|источник|\b(?:texto|textos|documentos?|pasajes?|conversación|fuentes?)\b|文本|文档|文件|段落|对话|来源|文中",
    re.I,
)
NEGATED = re.compile(
    r"\b(?:not|no|none|nothing)\b|n't|نیست|نیامده|نشده|ندارد|نمی|هیچ|\b(?:لا|لم|ليس|ليست)\b|\b(?:ne|pas|aucun|aucune)\b|n'"
    r"|\b(?:не|нет|ни)\b|\b(?:no|ningún|ninguna|nada)\b|没有|未|不",
    re.I,
)
_MARKS = re.compile(r"\[[\d,\s]+\]")  # the citation marks [1], [1, 2]


def says_nothing(text: str) -> bool:
    """An answer that only says it has none: the online model's ways of saying so (rag/free.py), or the documents', or a
    short answer citing nothing that says the text, the documents or the conversation do not hold it."""
    if free.no_answer(text):
        return True
    if len(text) > free.REFUSAL_CHARS or free.STILL_ANSWERS.search(text):
        return False
    return bool(NOT_SAID.search(text)) or (not _MARKS.search(text) and bool(OF_THE_TEXT.search(text)) and bool(NEGATED.search(text)))


ECHO_SHARE = 0.8  # an answer holding this share of the question's words, and no other word, is the question written back


def no_answer_in(text: str, question: str) -> bool:
    """A model's answer that is none: it only says it has none (says_nothing), or is the question written back (no word
    the question does not hold, and most of its words: "In 1950 [1]." to "When did the museum open in 1950?" is an answer).
    Used by the last look here and by the documents' own answer (rag/answer.py)."""
    said, asked = set(terms(_MARKS.sub(" ", text))), set(terms(question))
    return says_nothing(text) or (said <= asked and len(said) >= ECHO_SHARE * len(asked))


def _code(question: str, language: str | None) -> str:
    """The question's language; one too short to tell takes the interface's, except Cyrillic, which of the seven only
    Russian writes."""
    code = detect(question).code or ("ru" if script(question)[0] == "Cyrillic" else None) or language or "en"
    code = code.replace("_", "-").split("-")[0].lower()
    return code if code in NO_DATA else "en"


def ask_online(
    question: str,
    engine,
    memory: memories.Memory | None = None,
    library=None,
    writer=None,
    language: str | None = None,
    local: str | None = None,
    emit: Callable[[dict], None] | None = None,
    cancelled: threading.Event | None = None,
    root: Path = free.ROOT,
    **network,
) -> Answer:
    """The free model's answer with the conversation, or, when it has none, the last look on this computer, or the
    sentence that nothing holds an answer; each with its trail. local: why the question came online ("not_in_documents"
    or "untrusted", from the page). network: free.answer_free's fetch and sleep, for tests."""
    emit = emit or (lambda event: None)
    started = time.perf_counter()
    trail = [Step(place="documents", outcome="untrusted" if local == "untrusted" else "nothing")] if local else []
    told = memories.context(memory, question)
    try:
        found = free.answer_free(question, engine, emit, cancelled, root=root, history=told.messages, earlier=told.earlier, told=told.said, **network)
    except NotAvailable as down:
        trail.append(Step(place="online", outcome="unreachable", detail=str(down)))
        return look_again(question, engine, memory, library, writer, language, trail, emit, cancelled, offline=True, started=started)
    model = str(getattr(found, "generator", "") or "").split(":", 1)[-1]
    if getattr(found, "status", None) != "no_answer":
        trail.append(Step(place="online", outcome="answered", detail=model))
        theirs = [c for c in getattr(found, "citations", []) or [] if getattr(c, "found_by", None) == "conversation"]
        if told.messages or told.said:
            trail.append(Step(place="conversation", outcome="found" if theirs else "nothing", detail=str(len(theirs)) if theirs else ""))
        found.trail = trail
        return found
    trail.append(Step(place="online", outcome="no_answer", detail=model))
    return look_again(question, engine, memory, library, writer, language, trail, emit, cancelled, said=getattr(found, "original", None) or "", started=started)


def look_again(
    question: str, engine, memory, library, writer, language: str | None, trail: list[Step], emit: Callable[[dict], None],
    cancelled: threading.Event | None, offline: bool = False, said: str = "", started: float | None = None,
) -> Answer:
    """The person's words and the documents again, the local model answering from them, checked; or the sentence that
    nothing holds an answer. said: the online model's own words when it said it does not know."""
    emit({"type": "stage", "stage": "recall"})
    theirs = memories.said_hits(memory, question, SAID_PASSAGES)
    trail.append(Step(place="conversation", outcome="found" if theirs else "nothing", detail=str(len(theirs)) if theirs else ""))
    heard = [f"{SAID_ONLINE}{said}"] if said else []
    kept = None
    if library is None or writer is None or not writer.available():
        trail.append(Step(place="local", outcome="unavailable"))
    else:
        try:
            kept = answer(question, library, engine, writer, (MINE, PROJECT, LEARNED), [], language, emit, cancelled, remembered=theirs, margin=MARGIN)
        except NotAvailable as e:
            trail.append(Step(place="local", outcome="unavailable", detail=str(e)))
        else:
            # An answer that only says it has none, or holds no word the question does not (the question written back):
            # no answer either.
            if kept.status == "not_in_documents" or no_answer_in(kept.text, question):
                trail.append(Step(place="local", outcome="no_answer"))
                kept = None
            else:
                used = sorted({c.collection for c in kept.citations})
                trail.append(Step(place="local", outcome="answered", detail=", ".join(used)))
    if kept is not None:
        kept.trail = trail
        kept.seconds = round(time.perf_counter() - started, 2) if started is not None else kept.seconds  # since it came online
        kept.notes = [LOOKED_AGAIN_OFFLINE if offline else LOOKED_AGAIN, *heard, *kept.notes]
        return kept
    code = _code(question, language)
    return Answer(status="no_data", question=question, searched_for=question, text=(NO_DATA_OFFLINE if offline else NO_DATA)[code],
                  notes=[NOTHING, *heard], trail=trail, original=said or None, seconds=round(time.perf_counter() - started, 2) if started is not None else 0.0)


