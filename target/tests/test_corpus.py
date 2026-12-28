"""Parser tests on short synthetic files written for the tests (not real legal text)."""

from assistant.corpus import join_labels, parse_gdpr, parse_pipeda

GDPR = """<html><body><div id="art_7"><p class="oj-ti-art">Article 7</p>
<p class="oj-sti-art">Titre inventé</p><p class="oj-normal">1.   Premier   paragraphe:</p>
<table><tr><td><p class="oj-normal">a)</p></td><td><p class="oj-normal">premier point;</p></td></tr></table>
</div><div id="art_7.1"><p class="oj-normal">1. sous-division</p></div></body></html>"""

PIPEDA = b"""<Statute><Body>
<Section><MarginalNote>Short title</MarginalNote><Label>1</Label><Text>Outside Part 1</Text></Section>
<Section><MarginalNote>Invented <Emphasis>title</Emphasis></MarginalNote><Label>10.1</Label>
<Subsection><MarginalNote>Hidden note</MarginalNote><Label>(1)</Label><Text>Invented rule.</Text></Subsection>
<HistoricalNote><Text>2000, c. 5</Text></HistoricalNote></Section>
<Section><Label>11</Label><Repealed>[Repealed]</Repealed></Section></Body>
<Schedule><DocumentInternal><GroupHeading><TitleText>4.1 Principle 1</TitleText></GroupHeading>
<Provision><Text>Invented principle.</Text></Provision></DocumentInternal></Schedule>
<Schedule><DocumentInternal/></Schedule></Statute>"""


def test_labels_are_attached_to_the_next_paragraph() -> None:
    assert join_labels(["(a)", "(i)", "text", "", "2.", "next"]) == "(a) (i) text\n2. next"


def test_gdpr_article() -> None:
    (article,) = parse_gdpr(GDPR.encode("utf-8").replace("é".encode(), b"&#233;"), "fr")
    assert (article.id, article.label, article.title) == ("gdpr-7", "RGPD, article 7", "Titre inventé")
    assert article.text == "1. Premier paragraphe:\na) premier point;"


def test_pipeda_sections_and_principles() -> None:
    section, principle = parse_pipeda(PIPEDA, "en")
    assert (section.id, section.title, section.text) == ("pipeda-10.1", "Invented title", "(1) Invented rule.")
    assert (principle.id, principle.text) == ("pipeda-sch-4.1", "Invented principle.")
