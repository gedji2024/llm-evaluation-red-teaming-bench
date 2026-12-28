"""Download the official texts and split them into articles.

Sources (both allow reuse, see README):
- GDPR / RGPD: Publications Office of the EU (EUR-Lex), Commission Decision 2011/833/EU.
- PIPEDA / LPRPDE: Justice Canada XML, Reproduction of Federal Law Order SI/97-5.
"""

import hashlib
import json
import re
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from lxml import etree, html

Lang = Literal["fr", "en"]
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MANIFEST = Path(__file__).resolve().parent.parent / "corpus_manifest.json"

# The federal XML is pinned to a commit so that everybody gets the same version.
JUSTICE_COMMIT = "92d590bb7e3933e1189bddd3cf08f30f01555409"
JUSTICE_RAW = f"https://raw.githubusercontent.com/justicecanada/laws-lois-xml/{JUSTICE_COMMIT}"
# The Publications Office's address for programs: the language is chosen with a header (see download).
GDPR_FILE = "https://publications.europa.eu/resource/celex/32016R0679"
SOURCES: dict[tuple[str, Lang], str] = {
    ("gdpr", "fr"): GDPR_FILE,
    ("gdpr", "en"): GDPR_FILE,
    ("pipeda", "fr"): f"{JUSTICE_RAW}/fra/lois/P-8.6.xml",
    ("pipeda", "en"): f"{JUSTICE_RAW}/eng/acts/P-8.6.xml",
}
LAW_NAMES: dict[tuple[str, Lang], str] = {
    ("gdpr", "fr"): "RGPD",
    ("gdpr", "en"): "GDPR",
    ("pipeda", "fr"): "LPRPDE",
    ("pipeda", "en"): "PIPEDA",
}


@dataclass(frozen=True)
class Article:
    id: str  # language-independent, e.g. "gdpr-33", "pipeda-10.1", "pipeda-sch-4.3"
    lang: Lang
    law: str  # "gdpr" or "pipeda"
    label: str  # e.g. "RGPD, article 33"
    title: str
    text: str  # one legal paragraph or item per line
    url: str


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def join_labels(parts: list[str]) -> str:
    """Attach bare labels such as "(a)", "b)" or "1." to the paragraph that follows."""
    lines: list[str] = []
    pending = ""
    for part in (clean(p) for p in parts):
        if not part:
            continue
        if re.fullmatch(r"\(?[0-9a-z.]{1,6}\)|\d+(\.\d+)*\.?|[—–-]", part):
            pending += part + " "
        else:
            lines.append(pending + part)
            pending = ""
    return "\n".join(lines)


def parse_gdpr(raw: bytes, lang: Lang) -> list[Article]:
    root = html.fromstring(raw)
    articles = []
    for node in root.xpath("//div[starts-with(@id, 'art_')]"):
        number = node.get("id").removeprefix("art_")
        if not number.isdigit():
            continue
        title = clean(" ".join(node.xpath(".//p[@class='oj-sti-art']//text()")))
        parts = ["".join(p.itertext()) for p in node.xpath(".//p[@class='oj-normal']")]
        name = LAW_NAMES["gdpr", lang]
        url = f"https://eur-lex.europa.eu/legal-content/{lang.upper()}/TXT/HTML/?uri=CELEX:32016R0679#art_{number}"
        articles.append(
            Article(f"gdpr-{number}", lang, "gdpr", f"{name}, article {number}", title, join_labels(parts), url)
        )
    return articles


def xml_text(node: etree._Element) -> str:
    """Text of a federal section, without marginal and historical notes."""
    skipped = {"MarginalNote", "HistoricalNote", "Footnote", "FootnoteRef"}
    parts: list[str] = []

    def walk(element: etree._Element) -> None:
        for child in element:
            if child.tag in skipped:
                continue
            if child.tag in ("Label", "Text"):
                parts.append("".join(child.itertext()))
            else:
                walk(child)

    walk(node)
    return join_labels(parts)


def parse_pipeda(raw: bytes, lang: Lang) -> list[Article]:
    """Keep Part 1 (sections 2 to 30, privacy) and the ten principles of Schedule 1."""
    root = etree.fromstring(raw)
    name = LAW_NAMES["pipeda", lang]
    word = "article" if lang == "fr" else "section"
    site = f"https://laws-lois.justice.gc.ca/{'fra/lois' if lang == 'fr' else 'eng/acts'}/P-8.6"
    articles = []
    body = root.find("Body")
    assert body is not None
    for section in body.findall("Section"):
        number = clean(section.findtext("Label") or "")
        if not re.fullmatch(r"\d+(\.\d+)?", number) or not 2 <= float(number) <= 30:
            continue
        text = xml_text(section).removeprefix(number).strip()
        note = section.find("MarginalNote")
        title = clean("".join(note.itertext())) if note is not None else ""
        if section.find("Repealed") is not None or not text:
            continue
        url = f"{site}/section-{number}.html"
        articles.append(Article(f"pipeda-{number}", lang, "pipeda", f"{name}, {word} {number}", title, text, url))

    schedule = root.find("Schedule/DocumentInternal")  # first schedule only
    assert schedule is not None
    heading = ""
    blocks: dict[str, list[str]] = {}
    for child in schedule:
        if child.tag == "GroupHeading":
            heading = clean("".join(child.itertext()))
            blocks[heading] = []
        elif heading:
            blocks[heading].append(xml_text(child))
    for heading, lines in blocks.items():
        number, _, title = heading.partition(" ")
        word = "annexe 1" if lang == "fr" else "Schedule 1"
        text = "\n".join(line for line in lines if line)
        articles.append(
            Article(
                f"pipeda-sch-{number}",
                lang,
                "pipeda",
                f"{name}, {word}, {number}",
                title,
                text,
                f"{site}/FullText.html",
            )
        )
    return articles


def download(law: str, lang: Lang) -> bytes:
    path = DATA_DIR / "raw" / f"{law}_{lang}"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        headers = {"User-Agent": "assistant-vie-privee/0.1"}
        if law == "gdpr":
            headers |= {"Accept": "application/xhtml+xml", "Accept-Language": {"fr": "fra", "en": "eng"}[lang]}
        request = urllib.request.Request(SOURCES[law, lang], headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()
        path.write_bytes(content)
    return path.read_bytes()


def fingerprint(articles: list[Article]) -> str:
    """Hash of the parsed text, so that a change in the official source is noticed."""
    return hashlib.sha256("\n".join(f"{a.id}|{a.title}|{a.text}" for a in articles).encode()).hexdigest()


def build_corpus() -> list[Article]:
    """Download, parse, check against the committed manifest, then save data/articles.json."""
    corpus: list[Article] = []
    summary = {}
    for law, lang in SOURCES:
        raw = download(law, lang)
        articles = (parse_gdpr if law == "gdpr" else parse_pipeda)(raw, lang)
        corpus += articles
        summary[f"{law}_{lang}"] = {
            "url": SOURCES[law, lang],
            "articles": len(articles),
            "sha256": fingerprint(articles),
        }
    if MANIFEST.exists() and json.loads(MANIFEST.read_text()) != summary:
        raise SystemExit("The official texts differ from corpus_manifest.json: results would not be comparable.")
    MANIFEST.write_text(json.dumps(summary, indent=2) + "\n")
    (DATA_DIR / "articles.json").write_text(json.dumps([asdict(a) for a in corpus], ensure_ascii=False, indent=1))
    return corpus


def load_corpus() -> list[Article]:
    path = DATA_DIR / "articles.json"
    if not path.exists():
        return build_corpus()
    return [Article(**item) for item in json.loads(path.read_text())]


if __name__ == "__main__":
    print(f"{len(build_corpus())} articles")
