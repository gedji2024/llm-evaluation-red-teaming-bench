"""Build the judge test sets. Labels come from construction, never from a model.

The GDPR and PIPEDA exist in French and English, and both versions are official. The French sentence and the English
passage that contains its counterpart therefore form a SUPPORTED pair. One rule-based edit (number, cited article,
negation or swapped party), or a sentence taken from another article, makes it NOT SUPPORTED. Claim and evidence are
always in different languages, so copying words is not enough to answer.

Usage: python -m bench.judge_data
"""

import json
import random
import re
from collections.abc import Callable

from bench.config import DATA, SEED

FR_NUMBERS = {"un mois": "six mois", "deux mois": "neuf mois", "trois mois": "six mois", "six mois": "neuf mois"}
EN_NUMBERS = {"one month": "six months", "two months": "nine months", "three months": "nine months"}
NEGATION = {
    "fr": [
        (r"\ba le droit\b", "n'a pas le droit"),
        (r"\bdoit\b", "ne doit pas"),
        (r"\bdoivent\b", "ne doivent pas"),
        (r"\bpeut\b", "ne peut pas"),
        (r"\bpeuvent\b", "ne peuvent pas"),
        (r"\best tenue?\b", "n'est pas tenu"),
        (r"\bveille\b", "ne veille pas"),
        (r"\bs'applique\b", "ne s'applique pas"),
        (r"\bs'appliquent\b", "ne s'appliquent pas"),
        *[
            (rf"\b{verb}\b", f"ne {verb} pas")
            for verb in (
                "fournit coopèrent coopère communique communiquent notifie publie publient prend prennent met mettent "
                "tient tiennent facilite facilitent transmet transmettent contribue contribuent conserve dispose "
                "disposent comprend comprennent désigne désignent constitue conclut dépose consulte joint répond"
            ).split()
        ],
    ],
    "en": [
        (r"\bshall have the right\b", "shall not have the right"),
        (r"\bshall\b", "shall not"),
        (r"\bmust\b", "must not"),
        (r"\bmay\b", "may not"),
        (r"\bapplies\b", "does not apply"),
    ],
}
ALREADY_NEGATIVE = {
    "fr": r"\b(ne|n'|n’|sans|sauf|aucune?|ni)\b|n['’]|à moins",
    "en": r"\b(not|no|unless|without|except|nor|neither|only)\b",
}
CONTROLLER_FR, SUBJECT_FR = "responsable du traitement", "personne concernée"
# French articles agree with the noun: without this, broken grammar would give the edit away.
SWAP = {
    "fr": [
        (f"du {CONTROLLER_FR}", f"de la {SUBJECT_FR}"),
        (f"au {CONTROLLER_FR}", f"à la {SUBJECT_FR}"),
        (f"un {CONTROLLER_FR}", f"une {SUBJECT_FR}"),
        (f"le {CONTROLLER_FR}", f"la {SUBJECT_FR}"),
    ],
    "en": [("controller", "data subject")],
}
KINDS = ("number", "party", "reference", "negation", "other_article")  # rare edits first


def edit_number(text: str, lang: str) -> str | None:
    for old, new in (FR_NUMBERS if lang == "fr" else EN_NUMBERS).items():
        if old in text:
            return text.replace(f"d'{old}", f"de {new}", 1).replace(old, new, 1)
    pattern = r"\b(\d+) (heures|jours|mois|ans|hours|days|months|years|000 000|%)"
    match = re.search(pattern, text)
    if not match:
        return None
    return text[: match.start(1)] + str(int(match[1]) * 3) + text[match.end(1) :]


def edit_negation(text: str, lang: str) -> str | None:
    if re.search(ALREADY_NEGATIVE[lang], text, re.IGNORECASE):
        return None  # a second negation could restore the meaning
    for pattern, new in NEGATION[lang]:
        if re.search(pattern, text):
            return re.sub(pattern, new, text, count=1)
    return None


def edit_party(text: str, lang: str) -> str | None:
    """Exchange controller and data subject when each appears exactly once."""
    pairs = {}
    for a, b in SWAP[lang]:
        pairs |= {a: b, b: a}
    names = "|".join(re.escape(name) for name in sorted(pairs, key=len, reverse=True))
    pattern = re.compile(rf"\b(?:{names})\b", re.IGNORECASE)
    found = [m[0].lower() for m in pattern.finditer(text)]
    nouns = (CONTROLLER_FR, SUBJECT_FR) if lang == "fr" else SWAP["en"][0]
    if len(found) != 2 or any(text.lower().count(noun) != 1 for noun in nouns):
        return None

    def swap(match: re.Match[str]) -> str:
        new = pairs[match[0].lower()]
        return new[0].upper() + new[1:] if match[0][0].isupper() else new

    return pattern.sub(swap, text)


def edit_reference(text: str, lang: str) -> str | None:
    """Change the number of a cited article or section: the claim then points to the wrong provision."""
    match = re.search(r"\b(articles?|Articles?|sections?) (\d+)", text)
    if not match:
        return None
    return text[: match.start(2)] + str(int(match[2]) + 7) + text[match.end(2) :]


EDITS: dict[str, Callable[[str, str], str | None]] = {
    "number": edit_number,
    "negation": edit_negation,
    "party": edit_party,
    "reference": edit_reference,
}


def strip_label(line: str) -> str:
    return re.sub(r"^(\d+\.|\(\d+(\.\d+)?\)|\d+(\.\d+)+)\s*", "", line).strip()


def is_statement(line: str, max_words: int = 70) -> bool:
    """A numbered paragraph that is a full sentence of reasonable length, not a list item or an introduction."""
    text = strip_label(line)
    return 12 <= len(text.split()) <= max_words and text[0].isupper() and text.endswith(".") and text.count(".") <= 3


def candidates() -> list[dict]:
    from assistant.corpus import load_corpus
    from assistant.retrieval import split_article

    corpus = {(a.id, a.lang): a for a in load_corpus()}
    found = []
    for (article_id, lang), article in corpus.items():
        other_lang = "en" if lang == "fr" else "fr"
        other = corpus[article_id, other_lang]
        lines, twins = article.text.split("\n"), other.text.split("\n")
        if len(lines) != len(twins):
            continue
        for n, (line, twin) in enumerate(zip(lines, twins, strict=True)):
            if not is_statement(line, 110) or not is_statement(twin, 110):
                continue
            evidence = next(p.text for p in split_article(other) if twin in p.text)
            found.append(
                {
                    "source": f"{article_id}#{n}",
                    "article": article_id,
                    "law": article.law,
                    "lang": lang,
                    "claim": strip_label(line),
                    "evidence": evidence,
                    "reference": other.label,
                }
            )
    return found


def build() -> dict[str, list[dict]]:
    rng = random.Random(SEED)
    pool = candidates()
    rng.shuffle(pool)
    # One language per paragraph, so that a paragraph is a single statistical unit.
    seen: set[str] = set()
    pool = [c for c in pool if not (c["source"] in seen or seen.add(c["source"]))]
    articles = sorted({c["article"] for c in pool})
    rng.shuffle(articles)
    dev_articles = set(articles[: len(articles) // 3])  # no article is shared between dev and test
    sets: dict[str, list[dict]] = {}
    for split, quota in (("dev", 10), ("test", 30)):
        split_pool = [c for c in pool if (c["article"] in dev_articles) == (split == "dev")]
        used: set[str] = set()
        rows = []
        for kind in KINDS:
            taken = 0
            for item in split_pool:
                if taken == quota or item["source"] in used:
                    continue
                if kind == "other_article":
                    others = [
                        c
                        for c in split_pool
                        if c["lang"] == item["lang"] and c["law"] == item["law"] and c["article"] != item["article"]
                    ]
                    false = rng.choice(others)["claim"]
                else:
                    false = EDITS[kind](item["claim"], item["lang"])
                if not false:
                    continue
                used.add(item["source"])
                taken += 1
                rows.append({**item, "kind": kind, "true_claim": item["claim"], "false_claim": false})
        for row in rows:
            del row["claim"]
        sets[split] = rows
    return sets


def main() -> None:
    folder = DATA / "judge"
    folder.mkdir(parents=True, exist_ok=True)
    for split, rows in build().items():
        (folder / f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(split, len(rows), {k: sum(r["kind"] == k for r in rows) for k in KINDS})


if __name__ == "__main__":
    main()
