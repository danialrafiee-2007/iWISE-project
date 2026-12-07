"""What an online answer says of the model that wrote it, against the model that did (D-251).

Truth Guardian knows which model answered: it asked it, through one service, with one model name. The model speaks as
Truth Guardian (D-253), so that name is right too. When the answer speaks
of itself ("My name is ChatGPT", "من یک مدل زبانی ساخته‌شده توسط OpenAI هستم"), each model, maker or service it names
is compared with the one that answered: a sentence naming only the right ones is right, one naming another is wrong
("ChatGPT" from gpt-oss-120b on Groq: ChatGPT is OpenAI's chat app, not this model). A sentence that does not speak of
the model itself, or names none, is left to the other checks; a name it denies ("I am not ChatGPT") is not counted.

Plain matching of the names and of first-person words in the site's seven languages; no model. The names are the ones
a model is likely to give itself; a name not in the list is not judged.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field

from truth_guardian.text import split_sentences

_ = r"[\s‌ \-‐-–]*"  # what may stand between the parts of a name: a space, a zero-width non-joiner, a hyphen of any kind
# Each name, as it may be written in Latin, Persian or Arabic letters.
NAMES: dict[str, tuple[str, ...]] = {
    "Truth Guardian": (f"truth{_}guardian", f"تروث{_}گاردین", f"نگهبان{_}حقیقت", f"حارس{_}الحقيقة", "真相守护者", f"gardien{_}de{_}la{_}vérité", f"guardián{_}de{_}la{_}verdad", f"страж{_}истины"),
    "ChatGPT": (f"chat{_}gpt", f"چت{_}جی{_}پی{_}تی", f"(?:ت)?شات{_}جي{_}بي{_}تي"),
    "GPT": (rf"gpt{_}\d+(?:\.\d+)?o?", f"جی{_}پی{_}تی{_}[۰-۹0-9]"),  # GPT-4, GPT-4o, GPT-6 (not gpt-oss)
    "gpt-oss": (f"gpt{_}oss",),
    "Claude": ("claude", "کلود", "كلود"),
    "Gemini": ("gemini", "bard", "جمینای", "جمنای", "جيميني"),
    "Gemma": ("gemma",),
    "Llama": ("llama", "لاما"),
    "Mistral": ("mistral", "mixtral", "میسترال", "ميسترال"),
    "Qwen": ("qwen", "کوئن", "كوين"),
    "DeepSeek": (f"deep{_}seek", f"دیپ{_}سیک", f"ديب{_}سيك"),
    "Grok": ("grok", "گراک"),
    "Nemotron": ("nemotron", "نموترون"),
    "Copilot": ("copilot", "کوپایلت"),
    "OpenAI": (f"open{_}ai", f"اوپن{_}ای{_}آی", f"اپن{_}ای{_}آی", f"أوبن{_}إيه{_}آي"),
    "Anthropic": ("anthropic", "آنتروپیک", "أنثروبيك"),
    "Google": ("google", "گوگل", "جوجل", "غوغل"),
    "Meta": ("meta", "facebook", "متا", "ميتا"),
    "Alibaba": ("alibaba", f"علی{_}بابا"),
    "NVIDIA": ("nvidia", "انویدیا", "إنفيديا"),
    "xAI": (r"x\.?ai",),
    "Microsoft": ("microsoft", "مایکروسافت"),
    "Groq": ("groq",),
    "Cloudflare": ("cloudflare", "کلادفلر"),
    "Pollinations": ("pollinations",),
    "OpenRouter": (f"open{_}router",),
}
# A name stands alone among Latin, Persian and Arabic letters ("metadata" is not Meta); Chinese writes words together.
_LETTER = r"A-Za-z0-9؀-ۿ"
_NAME = {name: re.compile(rf"(?<![{_LETTER}.])(?:{'|'.join(forms)})(?![{_LETTER}])", re.I) for name, forms in NAMES.items()}
# A sentence in which the model speaks of itself: "I am", "my name", "من ... هستم", "اسم من", "أنا", "je suis", "soy",
# "меня зовут", "我是".
SELF = re.compile(
    r"\b(?:i am|i'm|my name|call me|i was (?:made|built|created|developed|trained))\b"
    r"|(?<!\w)(?:اسمم|نامم|اسم من|نام من|هستم|ساخته شده‌ام|ساخته‌شده‌ام)(?!\w)"
    r"|(?<!\w)(?:أنا|اسمي|طورتني|صنعتني|تم تطويري|دربتني)(?!\w)"
    r"|\b(?:je suis|je m'appelle|mon nom)\b|\b(?:soy|me llamo|mi nombre)\b"
    r"|(?<!\w)(?:меня зовут|я являюсь|я —|я -|я модель|я языковая)|我是|我叫|我的名字",
    re.I,
)
# A sentence that denies a name ("I am not ChatGPT", "من ChatGPT نیستم"): the names it gives are not counted as wrong.
DENIES = re.compile(r"\bnot\b|n't\b|(?<!\w)(?:نیستم|نیست|ليس|لست|لا)(?!\w)|\bne\b.*\bpas\b|\bno\b|(?<!\w)не(?!\w)|不是", re.I)


class SelfClaim(BaseModel):
    start: int
    end: int
    text: str
    status: Literal["right", "wrong"]
    named: list[str] = Field(description="the models, makers and services the sentence gives itself")
    wrong: list[str] = Field(default_factory=list, description="those that are not the model that answered")


class Identity(BaseModel):
    model: str = Field(description="the name of the model that wrote the answer")
    maker: str | None = Field(default=None, description="who made that model")
    service: str = Field(description="the service it was reached through")
    claims: list[SelfClaim] = Field(default_factory=list, description="each sentence in which the answer speaks of itself and names a model, maker or service")

    @property
    def written_by(self) -> str:
        return " · ".join(part for part in (self.model, self.maker, self.service) if part)


def names_in(text: str) -> list[str]:
    """The names of the list written in a text, in the list's order."""
    return [name for name, pattern in _NAME.items() if pattern.search(text)]


def check(text: str, model: str, maker: str | None, service: str, also: tuple[str, ...] = ()) -> Identity:
    """Each sentence of the answer in which it speaks of itself and names a model, maker or service: right when every
    name it gives is the model that answered, its maker or the service; wrong otherwise. also: names that are right too
    (a model the service does not name exactly, such as Pollinations' GPT)."""
    right = set(names_in(f"{model} {maker or ''} {service}")) | {"Truth Guardian"} | set(also)
    claims = []
    for sentence in split_sentences(text):
        if not SELF.search(sentence.text):
            continue
        named = names_in(sentence.text)
        if not named:
            continue
        wrong = [] if DENIES.search(sentence.text) else [name for name in named if name not in right]
        claims.append(SelfClaim(start=sentence.start, end=sentence.end, text=sentence.text, status="wrong" if wrong else "right", named=named, wrong=wrong))
    return Identity(model=model, maker=maker, service=service, claims=claims)


def mark(report, identity: Identity):
    """The full check's report with each sentence the answer says of itself judged by the identity check: contradicted
    when it names another model, supported when it names the one that answered; and not grounded when one is wrong."""
    if not identity.claims:
        return report
    claims, wrong = [], False
    for claim in report.claims:
        said = next((c for c in identity.claims if c.start < claim.end and claim.start < c.end), None)
        if said is None:
            claims.append(claim)
        elif said.status == "wrong":
            wrong = True
            claims.append(claim.model_copy(update={
                "status": "contradicted", "action": "verify", "fixes": [],
                "explanation": f"it names another model as itself: {', '.join(said.wrong)}; the answer was written by {identity.written_by}",
            }))
        else:
            claims.append(claim.model_copy(update={
                "status": "supported", "action": "keep", "type": None, "spans": [], "fixes": [],
                "explanation": f"it names the model that wrote it: {identity.written_by}",
            }))
    update = {"claims": claims}
    if wrong and report.verdict == "grounded":
        update["verdict"] = "hallucinated"
    return report.model_copy(update=update)


def mark_light(claims: list, identity: Identity) -> list:
    """The light check's sentences (rag/answer.py's LightClaim) with those the answer says of itself judged likewise:
    doubtful when it names another model, close when it names the one that answered."""
    marked = []
    for claim in claims:
        said = next((c for c in identity.claims if c.start < claim.end and claim.start < c.end), None)
        if said is None:
            marked.append(claim)
        elif said.status == "wrong":
            marked.append(claim.model_copy(update={"status": "doubtful", "reasons": ["it names another model as itself"]}))
        else:
            marked.append(claim.model_copy(update={"status": "close", "reasons": []}))
    return marked


# ---- Asked its name (D-340): Truth Guardian answers from its own record, in the question's language ----
# The record: how it was trained and how it works, from the About page and the README (D-338). The online model is given
# the English one (rag/free.py); asked its name in the chat, the Guardian answers with the record itself and checks that
# answer against it, so the question never reaches the documents, where the local model once answered "What is your name?"
# in Persian with a line of a Persian document ("Is the Earth flat or round?"). It names no other model or maker, so the
# identity check above never takes it as another model's name. The six translations are the AI assistant's (AI_USAGE).
RECORD_TITLE = "Truth Guardian: how it was trained and how it works"
NAME_LINE = {
    "en": "My name is Truth Guardian.",
    "fa": "اسم من Truth Guardian است.",
    "ar": "اسمي Truth Guardian.",
    "fr": "Je m'appelle Truth Guardian.",
    "es": "Me llamo Truth Guardian.",
    "ru": "Меня зовут Truth Guardian.",
    "zh": "我叫 Truth Guardian。",
}
ABOUT = {
    "en": (
        "Truth Guardian is a team's entry to the iWISE 2026 AI Challenge 4 on hallucination detection: it checks an AI's answer "
        "against its sources before anyone relies on it. The team trained its own models, TG1 to TG7, on a Kaggle GPU with "
        "public hallucination data such as RAGTruth, PsiloQA for Persian and SQuAD, and its own readers of speech and images, "
        "TG_AUDIO and TG_IMAGE. It works in five stages on the computer it runs on: it finds the best evidence for each "
        "sentence, measures independent signals, combines them into one calibrated risk, applies rules for difficult cases, "
        "and writes a report that marks the exact words at fault, says why, and corrects them from the sources."
    ),
    "fa": (
        "Truth Guardian طرح یک تیم برای چالش ۴ مسابقهٔ هوش مصنوعی iWISE 2026 دربارهٔ تشخیص توهم است: پاسخ یک هوش مصنوعی را "
        "پیش از آنکه کسی به آن تکیه کند با منابعش می‌سنجد. تیم مدل‌های خودش، TG1 تا TG7، را روی GPU کگل با داده‌های عمومی "
        "توهم مانند RAGTruth، PsiloQA برای فارسی و SQuAD آموزش داد و خواننده‌های گفتار و تصویرش، TG_AUDIO و TG_IMAGE، را هم. "
        "در پنج مرحله روی همان رایانه کار می‌کند: برای هر جمله بهترین شاهد را پیدا می‌کند، نشانه‌های مستقل را می‌سنجد، آن‌ها را "
        "به یک ریسک کالیبره‌شده تبدیل می‌کند، برای موارد دشوار قاعده به کار می‌برد و گزارشی می‌نویسد که کلمات نادرست را نشان "
        "می‌دهد، دلیلش را می‌گوید و آن‌ها را از روی منابع اصلاح می‌کند."
    ),
    "ar": (
        "Truth Guardian هو مشاركة فريق في التحدي الرابع من مسابقة iWISE 2026 للذكاء الاصطناعي حول كشف الهلوسة: يتحقق من إجابة "
        "الذكاء الاصطناعي مقابل مصادرها قبل أن يعتمد عليها أحد. درّب الفريق نماذجه الخاصة، من TG1 إلى TG7، على وحدة معالجة رسومات "
        "في Kaggle باستخدام بيانات هلوسة عامة مثل RAGTruth و PsiloQA للفارسية و SQuAD، وكذلك قارئيه الخاصين للكلام والصور، "
        "TG_AUDIO و TG_IMAGE. يعمل على خمس مراحل على الحاسوب الذي يعمل عليه: يجد أفضل دليل لكل جملة، ويقيس إشارات مستقلة، "
        "ويجمعها في خطر واحد معايَر، ويطبق قواعد على الحالات الصعبة، ويكتب تقريرًا يحدد الكلمات الخاطئة بالضبط ويشرح السبب "
        "ويصححها من المصادر."
    ),
    "fr": (
        "Truth Guardian est la participation d'une équipe au défi 4 du concours d'IA iWISE 2026 sur la détection des "
        "hallucinations : il vérifie la réponse d'une IA par rapport à ses sources avant que quiconque s'y fie. L'équipe a "
        "entraîné ses propres modèles, TG1 à TG7, sur un GPU Kaggle avec des données publiques sur les hallucinations comme "
        "RAGTruth, PsiloQA pour le persan et SQuAD, ainsi que ses propres lecteurs de la parole et des images, TG_AUDIO et "
        "TG_IMAGE. Il travaille en cinq étapes sur l'ordinateur où il s'exécute : il trouve les meilleures preuves pour chaque "
        "phrase, mesure des signaux indépendants, les combine en un seul risque calibré, applique des règles aux cas difficiles "
        "et rédige un rapport qui marque les mots fautifs exacts, explique pourquoi et les corrige à partir des sources."
    ),
    "es": (
        "Truth Guardian es la participación de un equipo en el reto 4 del concurso de IA iWISE 2026 sobre la detección de "
        "alucinaciones: comprueba la respuesta de una IA frente a sus fuentes antes de que alguien confíe en ella. El equipo "
        "entrenó sus propios modelos, de TG1 a TG7, en una GPU de Kaggle con datos públicos de alucinaciones como RAGTruth, "
        "PsiloQA para el persa y SQuAD, y también sus propios lectores de voz e imágenes, TG_AUDIO y TG_IMAGE. Trabaja en cinco "
        "etapas en el ordenador donde se ejecuta: encuentra la mejor evidencia para cada frase, mide señales independientes, "
        "las combina en un único riesgo calibrado, aplica reglas a los casos difíciles y redacta un informe que marca las "
        "palabras exactas erróneas, explica por qué y las corrige a partir de las fuentes."
    ),
    "ru": (
        "Truth Guardian — это работа команды для задания 4 конкурса ИИ iWISE 2026 по обнаружению галлюцинаций: он проверяет "
        "ответ ИИ по его источникам, прежде чем кто-либо на него положится. Команда обучила собственные модели, от TG1 до TG7, "
        "на GPU Kaggle на открытых данных о галлюцинациях, таких как RAGTruth, PsiloQA для персидского языка и SQuAD, а также "
        "собственные модели чтения речи и изображений, TG_AUDIO и TG_IMAGE. Он работает в пять этапов на том компьютере, где "
        "запущен: находит лучшие доказательства для каждого предложения, измеряет независимые сигналы, объединяет их в один "
        "откалиброванный риск, применяет правила к трудным случаям и пишет отчёт, который отмечает именно ошибочные слова, "
        "объясняет почему и исправляет их по источникам."
    ),
    "zh": (
        "Truth Guardian 是一个团队参加 iWISE 2026 人工智能挑战赛第 4 项（幻觉检测）的作品：在任何人依赖 AI 的回答之前，它会对照"
        "回答的来源进行核查。团队在 Kaggle 的 GPU 上，用 RAGTruth、用于波斯语的 PsiloQA 和 SQuAD 等公开的幻觉数据，训练了自己的"
        "模型 TG1 至 TG7，以及自己的语音和图像读取模型 TG_AUDIO 和 TG_IMAGE。它在运行它的电脑上分五个阶段工作：为每个句子找到最佳"
        "证据，测量相互独立的信号，把它们合并为一个经过校准的风险，对疑难情况应用规则，并写出报告，标出出错的确切词语、说明原因，"
        "并依据来源加以更正。"
    ),
}
# A short question that asks the Guardian's name or who it is, in the site's seven languages. Longer questions that only
# mention "your name" (a form, a story) are left to the documents and the online model.
ASKS_NAME = re.compile(
    r"\b(?:what(?:'s| is) your name|who are you|what should i call you|introduce yourself|tell me about yourself)\b"
    r"|(?:اسمت|نامت|اسم\s*(?:تو|شما)|نام\s*(?:تو|شما))(?:\s|$|؟|\?|\s*چ)|(?:تو|شما)?\s*(?:کی|چه\s*کسی)\s*(?:هستی|هستید)"
    r"|خود(?:ت|تو|تان)\s*(?:را|رو)?\s*معرفی"
    r"|(?:ما\s*(?:هو\s*)?اسمك|من\s*أنت|عرّ?ف\s*(?:نفسك|بنفسك))"
    r"|\b(?:comment (?:tu t'appelles|t'appelles-tu|vous appelez-vous)|quel est (?:ton|votre) nom|qui (?:es-tu|êtes-vous)|présente-toi)"
    r"|(?:c[oó]mo te llamas|cu[aá]l es tu nombre|qui[eé]n eres|qui[eé]n es usted|c[oó]mo se llama usted|pres[eé]ntate)"
    r"|(?:как тебя зовут|как вас зовут|кто ты|кто вы|как тво[её] имя|представься)"
    r"|你叫什么|你叫啥|你的名字|你是谁|您是谁|介绍一下你自己",
    re.I,
)
ASKS_NAME_CHARS = 60


def asks_name(question: str) -> bool:
    """Whether a short question asks the Guardian's name or who it is."""
    question = question.strip()
    return len(question) <= ASKS_NAME_CHARS and bool(ASKS_NAME.search(question))


def record(code: str) -> str:
    """The Guardian's answer to its name, in a language of the site (English for any other)."""
    code = code if code in ABOUT else "en"
    return f"{NAME_LINE[code]} {ABOUT[code]}"
