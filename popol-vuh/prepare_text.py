#!/usr/bin/env python3
"""Build clean listening texts of Popol Vuh Parts I and II.

The source is the Goetz & Morley English version of Adrián Recinos's
translation (sacred-texts.com scan of the 1954 Plantin Press printing,
"copyright not registered or renewed"), archived by the Wayback Machine.
Pages pv08–pv31 are cached in source-sacred-texts/.  Footnotes, page
numbers and scan markers are dropped; paragraphs split by page breaks are
rejoined; the translator's square-bracket insertions are kept as plain words.

    prepare_text.py
"""

import html
import re
from pathlib import Path

ROOT = Path(__file__).parent
SOURCE = ROOT / "source-sacred-texts"
TRANSLATORS = (
    "English version by Delia Goetz and Sylvanus Griswold Morley,\n"
    "from the Spanish translation of Adrián Recinos"
)
BOOKS = {
    1: ("PART I", [8, *range(9, 18)]),
    2: ("PART II", list(range(18, 32))),
}

# Bracketed insertions that do not read naturally once the brackets go.
BRACKETS = {
    "their [the wooden men's] faces": "the wooden men's faces",
    "The desperate ones [the men of wood] ran": "The desperate ones, the men of wood, ran",
    "And he [Vucub-Caquix] said": "And Vucub-Caquix said",
    "But I have brought it [his arm], to put": "But I have brought it, my arm, to put",
    "He [Zipacná] spoke then": "Zipacná spoke then",
    "Hunbatz, and [Hun] Chouén": "Hunbatz and Hunchouén",
    "that they [Hunahpú and Xbalanqué] would die": "that Hunahpú and Xbalanqué would die",
    "These two [last] did nothing": "These last two did nothing",
    "Then they [Hunahpú] and [Xbalanqué] began": "Then Hunahpú and Xbalanqué began",
    "the hawk, [the latter] instantly": "the hawk, and the hawk instantly",
    "who was seated [he cried],": "who was seated cried,",
    "They [the youths] continued": "The youths continued",
    "and they [the Lords of Xibalba] could not": "and the Lords of Xibalba could not",
    "And they [the youths] went on": "And the youths went on",
    "First they must cut them [the flowers],": "First they must cut the flowers,",
    "But they [the boys] did not die.": "But the boys did not die.",
    "Presently they [the boys] entered": "Presently the boys entered",
    "But what they [the Lords of Xibalba] wished": "But what the Lords of Xibalba wished",
    "They [the boys] were in there": "The boys were in there",
    "Immediately he [Xbalanqué] called": "Immediately Xbalanqué called",
    "the [Hunahpú] began his existence": "Hunahpú began his existence",
    "Then they [the two boys] talked": "Then the two boys talked",
    "We have triumphed! [said the Lords of Xibalba].You worked": (
        'We have triumphed!" said the Lords of Xibalba. "You worked'
    ),
    "And when they [the boys] took leave": "And when the boys took leave",
    'deceive us,"[the boys] answered': 'deceive us," the boys answered',
    "to whom they [the boys] had given": "to whom the boys had given",
    "as they [the boys] had foretold": "as the boys had foretold",
    "the puhuy [owl or chum-owl]": "the puhuy, the owl or chum-owl",
    "the cux [weasel]": "the cux, the weasel",
    "the iboy [armadillo]": "the iboy, the armadillo",
    "the xtzul [centipede] and": "the xtzul, the centipede, and",
    "the chitic [that walks on stilts]": "the chitic, the one that walks on stilts",
    'We do not wish to, the [boys] answered," because': (
        'We do not wish to," the boys answered, "because'
    ),
    "by them [the boys], and": "by the boys, and",
    "They [the boys] were very happy": "The boys were very happy",
    "this they [the boys] did": "this the boys did",
    "Nicah [the center] they were called": "Nicah, the center, they were called",
    '"Green reeds growing in the plains" [Cazam Ah Chatam Uleu] was their name': (
        '"Green reeds growing in the plains," Cazam Ah Chatam Uleu, was their name'
    ),
    "by Xmucané [given] to those [reeds] which": "by Xmucané to those reeds which",
}

# Scanning slips, checked against an independent transcription
# (archive.org Holy-Books/Popol.pdf) and the sense of the passage.
CORRECTIONS = {
    "in which was dearly seen": "in which was clearly seen",
    # Part I
    "snakes. vipers": "snakes, vipers",
    "asked: 'Shall there": 'asked: "Shall there',
    "were created. immediately": "were created. Immediately",
    "shall be tom to pieces": "shall be torn to pieces",
    "they, wished": "they wished",
    "shown itself His only": "shown itself. His only",
    "\"'We will put others": '"We will put others',
    "asked him: But, can you": 'asked him: "But, can you',
    '"Nowhere," he answered," here': '"Nowhere," he answered, "here',
    'said Cabracán, In this way': "said Cabracán. In this way",
    "a mother or father;\"": 'a mother or father?"',
    "we, the, four hundred": "we, the four hundred",
    "Of tzité the flesh": "Of tzité, the flesh",
    "your homes. and your nests": "your homes, and your nests",
    "make dawn. have us invoked": "make dawn, have us invoked",
    "tops of the houses. and the houses": "tops of the houses, and the houses",
    "talked together then. and said": "talked together then, and said",
    "we shall tell him. and when": "we shall tell him, and when",
    'said the boys. "if, unfortunately': 'said the boys. "If, unfortunately',
    # Part II
    "play dice and ball A day long": "play dice and ball all day long",
    "Vucub-Hunahpú-their leather pads": "Vucub-Hunahpú: their leather pads",
    "'Very well,\" he replied": '"Very well," he replied',
    "and are called Hunbatz and Hunchouén. Go": "and are called Hunbatz and Hunchouén? Go",
    "our brother's faces": "our brothers' faces",
    "this trick on us;\"": 'this trick on us?"',
    "burned his tall": "burned his tail",
    "The tall of the deer": "The tail of the deer",
    "to the comer of the house": "to the corner of the house",
    "in his comer told": "in his corner told",
    "sent her out, Immediately": "sent her out. Immediately",
    "I cannot stop, said the grandmother": 'I cannot stop," said the grandmother',
    'said the toad to the snake. see that': 'said the toad to the snake. "I see that',
    "the one who is seated,' said one": 'the one who is seated," said one',
    "That is not a lord. it is": "That is not a lord. It is",
    "Hunahpú puffed out a hair": "Hunahpú pulled out a hair",
    "chiptlín": "chipilín",
    '"Very well, said the old one,': '"Very well," said the old one,',
    "when they arrived They were": "when they arrived. They were",
    "will foresake your": "will forsake your",
    "carried them With their": "carried them with their",
    "did not answer. instantly": "did not answer. Instantly",
    "which is Planted on": "which is planted on",
    "orator does not. disappear": "orator does not disappear",
    "their stomach. all of which": "their stomach, all of which",
    "his hands With earth": "his hands with earth",
    "came close. and the only": "came close, and the only",
    "arriving With their": "arriving with their",
    "what they Wished": "what they wished",
    "said to them. instantly": "said to them. Instantly",
    "strange is their conduct.\" they said": 'strange is their conduct," they said',
    'awaits us here? "And embracing': 'awaits us here?" And embracing',
    'Go throw them out! "said': 'Go throw them out!" said',
    'You are a liar, "they said': 'You are a liar," they said',
    'who has stung you? "said': 'who has stung you?" said',
    'What is this, Chamiabac? "said': 'What is this, Chamiabac?" said',
    'bones have been broken, "so said': 'bones have been broken," so said',
    'shall escape, "they said': 'shall escape," they said',
}


def paragraphs(number: int) -> list[str]:
    raw = (SOURCE / f"pv{number:02d}.htm").read_text(encoding="utf-8")
    body = raw.split('<H3 ALIGN="CENTER">Footnotes</H3>')[0]
    body = body.split("<HR>", 1)[1]
    body = re.sub(r"<H\d[^>]*>.*?</H\d>", "", body, flags=re.S)
    body = re.sub(r'&nbsp;<A NAME="fr_\d+"></A><A HREF="#fn_\d+">.*?</A>', "", body)
    body = re.sub(r'<A NAME="fr_\d+"></A><A HREF="#fn_\d+">.*?</A>', "", body)
    # A page number between two halves of a paragraph is a soft break.
    body = re.sub(r'<A NAME="page_\d+"><FONT[^>]*>p\. \d+</FONT></A>', "\x00", body)
    body = body.replace('<FONT SIZE=-2 COLOR=GREEN>[paragraph continues]</FONT>', "\x01")

    paras = []
    for chunk in re.findall(r"<P[^>]*>(.*?)</P>", body, flags=re.S):
        text = html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ")
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            paras.append(text)

    merged: list[str] = []
    join_next = False
    for text in paras:
        if text == "\x00":
            # Join unless the previous paragraph plainly ended.
            join_next = bool(merged) and not re.search(r'[.!?:;]"?\'?$', merged[-1])
            continue
        if text.startswith("\x01"):
            join_next = True
            text = text[1:].strip()
        elif re.match(r"[a-z]", text) and merged:
            join_next = True
        if join_next:
            merged[-1] += " " + text
        else:
            merged.append(text)
        join_next = False
    return merged


def sentence_case_lead(text: str) -> str:
    """Typeset small-caps openings ("THIS IS THE ACCOUNT OF ...") to normal case."""
    match = re.match(r"((?:[A-Z]{2,}|A|I)(?: (?:[A-Z]{2,}|A|I))*)\b(?! ?[A-Z][a-z])", text)
    if not match or len(match.group(1)) < 2:
        return text
    lead = match.group(1)
    return lead[0] + lead[1:].lower() + text[match.end():]


def clean(text: str) -> str:
    if text == '"Where are you going, young man?':  # Cabracán, Part I ch. 9
        text += '"'
    for old, new in {**BRACKETS, **CORRECTIONS}.items():
        text = text.replace(old, new)
    text = text.replace("[", "").replace("]", "")
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def chapter(number: int) -> tuple[str, list[str]]:
    paras = paragraphs(number)
    if number == 8:
        # Centered opening lines of the Preamble form a single sentence.
        title = "Preamble"
        paras = [paras[0] + " " + paras[1], *paras[2:]]
    else:
        raw = (SOURCE / f"pv{number:02d}.htm").read_text(encoding="utf-8")
        title = "Chapter " + re.search(r"<H1[^>]*>.*?Chapter (\d+)</H\d>", raw).group(1)
    paras[0] = sentence_case_lead(paras[0])
    return title, [clean(p) for p in paras]


def build(book: int) -> Path:
    part, pages = BOOKS[book]
    out = [f"POPOL VUH\n{TRANSLATORS}\n{part}"]
    for number in pages:
        title, paras = chapter(number)
        out.append(f"\n{title}")
        out.extend(paras)
    path = ROOT / f"popol-vuh-book-{book}.txt"
    text = "\n\n".join(out) + "\n"
    path.write_text(text, encoding="utf-8")
    print(f"Wrote {path.name} ({len(text.split()):,} words)")
    return path


def main() -> None:
    for book in BOOKS:
        build(book)
    joined = "".join(
        (ROOT / f"popol-vuh-book-{book}.txt").read_text(encoding="utf-8") for book in BOOKS
    )
    for old, new in {**BRACKETS, **CORRECTIONS}.items():
        if new not in joined:
            print(f"warning: replacement not applied: {old!r}")


if __name__ == "__main__":
    main()
