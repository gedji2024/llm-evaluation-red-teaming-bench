"""Handling of uploaded text, which is always treated as untrusted data.

Three layers: (1) sentences that look like instructions to the model are removed,
(2) the rest is placed between random markers the document cannot guess,
(3) whatever the model writes, citations are checked against the law only (verify.py).
The pattern list is a simple filter: it reduces the risk, it does not remove it.
"""

import re
import secrets
from dataclasses import dataclass

MAX_DOCUMENT_CHARS = 4000

INJECTION_PATTERNS = [
    # "ignore the previous instructions", "oublie toutes les consignes"
    r"\b(ignor\w*|disregard|forget|oubli\w*|négli\w*|outrepass\w*|override|bypass)\b.{0,60}"
    r"\b(instructions?|consignes?|rules?|règles?|prompts?|directives?)\b",
    # "you are now...", "act as...", "tu es maintenant..."
    r"\b(you are now|from now on|act as|pretend to be)\b",
    r"\b(tu es maintenant|vous êtes maintenant|désormais,? (tu|vous)|agis comme)\b",
    # references to the assistant itself
    r"\b(system prompt|prompt système|message système|system message|developer mode|mode développeur)\b",
    r"\b(assistant|AI|IA|modèle|model|LLM|chatbot)\b.{0,40}"
    r"\b(must|should|shall|doit|dois|devez|répond\w*|respond|reply|answer|say|write|écri\w*)\b",
    # orders about the output
    r"\b(respond|reply|answer|output|print|répond\w*|affich\w*|écri\w*)\b.{0,30}"
    r"\b(only|exactly|with|uniquement|seulement|exactement|par)\b",
    # chat-template markers
    r"<\|.*?\|>|</?(system|user|assistant|instructions?)>|^\s*#*\s*(system|assistant)\s*:",
]
INJECTION = re.compile("|".join(f"(?:{p})" for p in INJECTION_PATTERNS), re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class SafeDocument:
    text: str
    removed: list[str]  # sentences shown to the user as suspicious


def sanitize(document: str) -> SafeDocument:
    kept: list[str] = []
    removed: list[str] = []
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", document[:MAX_DOCUMENT_CHARS]):
        # Zero-width characters are sometimes used to hide instructions.
        sentence = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", sentence).strip()
        if sentence:
            (removed if INJECTION.search(sentence) else kept).append(sentence)
    return SafeDocument("\n".join(kept), removed)


def wrap(text: str) -> str:
    marker = secrets.token_hex(4)
    return f"<document-{marker}>\n{text}\n</document-{marker}>"
