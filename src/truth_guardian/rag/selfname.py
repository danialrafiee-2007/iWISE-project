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
