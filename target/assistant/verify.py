"""Citation check without any model: the quote must really be in the cited article."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from assistant.corpus import Article

MIN_QUOTE_WORDS = 4  # a shorter fragment proves nothing
LIST_LABEL = re.compile(r"^(?:\(?(?:\d+(?:\.\d+)?|[a-z]{1,4})\)\s*)+", re.MULTILINE)  # "(a)", "2)" at a line start
Span = tuple[int, int]


@dataclass(frozen=True)
class Citation:
    article_id: str
    quote: str


def words(text: str) -> list[tuple[str, Span]]:
    """Words with their positions, ignoring case, accents, punctuation and line breaks."""
    found = []
    for match in re.finditer(r"\w+", text):
        plain = unicodedata.normalize("NFKD", match[0].lower())
        found.append(("".join(c for c in plain if not unicodedata.combining(c)), match.span()))
    return found


def locate(text: str, quote: str) -> list[Span]:
    """Positions of the quote in the text; empty if it is not there.

    A quote may skip words with "...": every fragment must then appear, in the same order.
    """
    source = words(text)
    spans: list[Span] = []
    start = 0
    for fragment in re.split(r"\.{3}|…", quote):
        wanted = [word for word, _ in words(fragment)]
        if not wanted:
            continue
        if len(wanted) < MIN_QUOTE_WORDS:
            return []
        size = len(wanted)
        for i in range(start, len(source) - size + 1):
            if [word for word, _ in source[i : i + size]] == wanted:
                spans.append((source[i][1][0], source[i + size - 1][1][1]))
                start = i + size
                break
        else:
            return []
    return spans


def find_quote(article: Article, quote: str) -> list[Span]:
    """Try the text as it is, then without the list labels, which the model often leaves out."""
    # Labels are replaced by spaces so that the positions stay valid.
    without_labels = LIST_LABEL.sub(lambda label: " " * len(label[0]), article.text)
    return locate(article.text, quote) or locate(without_labels, LIST_LABEL.sub("", quote.strip()))


def is_valid(citation: Citation, articles: dict[str, Article]) -> bool:
    article = articles.get(citation.article_id)
    return article is not None and bool(find_quote(article, citation.quote))


def keep_valid(citations: Iterable[Citation], articles: Iterable[Article]) -> list[Citation]:
    by_id = {a.id: a for a in articles}
    return [c for c in citations if is_valid(c, by_id)]
