#!/usr/bin/env python3
"""Build a clean Volsunga Saga text for a range of chapters from Wikisource.

The source is the proofread Wikisource transcription of the 1888 Walter Scott
edition, translated by Eiríkr Magnússon and William Morris.  Each chapter's
rendered HTML is cached in source-wikisource/chNN.json; pass --fetch to
download any that are missing.

    prepare_text.py 21 31 --fetch
"""

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).parent
SOURCE = ROOT / "source-wikisource"
API = "https://en.wikisource.org/w/api.php"

# Elements whose whole subtree is page furniture rather than text.
SKIP_CLASSES = {
    "ws-header",
    "ws-noexport",
    "pagenum",
    "reference",
    "references",
    "reflist",
    "wst-pagebreak",
}
VOID = {"br", "link", "img", "meta", "hr", "wbr", "input"}
DROP_MARK = "\x01"
# Misprints in the transcription, checked against Project Gutenberg #1152.
CORRECTIONS = {
    "Revin’s tale of his Brothers": "Regin’s tale of his Brothers",
    "Ghiuki": "Giuki",
    "Guiki": "Giuki",
    "son of Giles": "son of Giuki",
    "Biynhild": "Brynhild",
    " tor an answer": " for an answer",
    "the goad from the evil": "the good from the evil",
    "bettter": "better",
    "Nor ere shall that deed": "Nor e’er shall that deed",
    # Narration, not speech: stray closing quotation mark.
    "abide in rest and peace.”": "abide in rest and peace.",
}


def fetch(number: int) -> None:
    path = SOURCE / f"ch{number}.json"
    if path.exists():
        return
    query = urllib.parse.urlencode(
        {
            "action": "parse",
            "page": f"Völsunga Saga/Chapter {number}",
            "prop": "text",
            "formatversion": 2,
            "format": "json",
        }
    )
    request = urllib.request.Request(
        f"{API}?{query}", headers={"User-Agent": "audio-book-text-prep/1.0"}
    )
    with urllib.request.urlopen(request) as response:
        data = response.read()
    json.loads(data)  # refuse to cache rate-limit or error pages
    SOURCE.mkdir(exist_ok=True)
    path.write_bytes(data)
    time.sleep(3)


class ChapterParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, set[str], bool]] = []
        self.skip = 0
        self.blocks: list[tuple[str, str]] = []
        self.kind = "prose"
        self.buffer: list[str] = []

    def flush(self) -> None:
        text = "".join(self.buffer)
        self.buffer = []
        if self.kind == "poem":
            lines = [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]
            text = "\n".join(line for line in lines if line)
        else:
            text = re.sub(r"\s+", " ", text).strip()
        if text:
            self.blocks.append((self.kind, text))

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        classes = set((dict(attrs).get("class") or "").split())
        hidden = "display:none" in (dict(attrs).get("style") or "")
        skipping = tag == "style" or hidden or bool(classes & SKIP_CLASSES)
        self.stack.append((tag, classes, skipping))
        if skipping:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "p" or classes & {"wst-heading", "wst-subheading", "ws-poem-stanza"}:
            self.flush()
            if "wst-heading" in classes:
                self.kind = "heading"
            elif "wst-subheading" in classes:
                self.kind = "subheading"
            elif "ws-poem-stanza" in classes:
                self.kind = "poem"
            elif self.kind not in {"heading", "subheading"}:
                self.kind = "prose"

    def handle_endtag(self, tag):
        if tag in VOID or not self.stack:
            return
        while self.stack:
            open_tag, classes, skipping = self.stack.pop()
            if skipping:
                self.skip -= 1
            elif not self.skip:
                if "ws-poem-line" in classes:
                    self.buffer.append("\n")
                elif "dropinitial-initial" in classes:
                    self.buffer.append(DROP_MARK)
                elif open_tag == "p" or classes & {
                    "wst-heading",
                    "wst-subheading",
                    "ws-poem-stanza",
                }:
                    self.flush()
                    self.kind = "prose"
            if open_tag == tag:
                break

    def handle_data(self, data):
        if not self.skip:
            self.buffer.append(data)

    def close(self):
        super().close()
        self.flush()


def roman_to_int(numeral: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50}
    total = 0
    for current, following in zip(numeral, numeral[1:] + " "):
        value = values[current]
        total += -value if values.get(following, 0) > value else value
    return total


def int_to_roman(number: int) -> str:
    numeral = ""
    for value, symbol in [(40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]:
        while number >= value:
            numeral += symbol
            number -= value
    return numeral


def clean(text: str) -> str:
    # Drop capital + small-caps remainder of the word: "N" "OW" -> "Now".
    text = re.sub(
        DROP_MARK + r"([A-Z’']+)", lambda m: m.group(1).lower(), text
    )
    text = text.replace(DROP_MARK, "")
    for wrong, right in CORRECTIONS.items():
        text = text.replace(wrong, right)
    text = text.replace("\u200b", "").replace("\u00a0", " ")
    return re.sub(r" +([,;:.!?])", r"\1", text)


def convert(number: int) -> str:
    html = json.loads((SOURCE / f"ch{number}.json").read_text())["parse"]["text"]
    parser = ChapterParser()
    parser.feed(html)
    parser.close()

    heading = subheading = None
    body: list[str] = []
    for kind, text in parser.blocks:
        text = clean(text)
        if kind == "heading":
            match = re.fullmatch(r"CHAP\. ([IVXL]+)\.", text)
            if not match or roman_to_int(match.group(1)) != number:
                raise ValueError(f"chapter {number}: unexpected heading {text!r}")
            heading = match.group(1)
        elif kind == "subheading":
            subheading = re.sub(r",$", ".", text)
        else:
            body.append(text)
    if not heading or not subheading:
        raise ValueError(f"chapter {number}: missing heading")
    return f"CHAPTER {heading}. {subheading}\n\n" + "\n\n".join(body)


def check(text: str) -> None:
    problems = []
    for pattern, label in [
        (r"\[\d+\]|\(\d+\)|↑", "footnote marker"),
        (r"[<>{}|]|&[a-z#0-9]+;", "markup"),
        (r"\w- \w|\w-\n", "split hyphenation"),
        (r"[^\x00-\x7f‘’“”—–æøÆØáéíóúýðþÁÉÍÓÚÝÐÞöÖœ]", "unexpected character"),
        (r"\b[A-Z]{2,}[a-z]", "small-caps residue"),
    ]:
        for match in re.finditer(pattern, text):
            context = text[max(0, match.start() - 30) : match.end() + 30]
            problems.append(f"{label}: {context!r}")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("first", type=int, nargs="?", default=13, help="first chapter")
    parser.add_argument("last", type=int, nargs="?", default=20, help="last chapter")
    parser.add_argument("--fetch", action="store_true", help="download missing chapters")
    args = parser.parse_args()
    if not 1 <= args.first <= args.last <= 43:
        parser.error("chapters run from 1 to 43")
    chapters = range(args.first, args.last + 1)
    output = ROOT / f"volsungs-chapters-{args.first}-to-{args.last}.txt"
    if args.fetch:
        for number in chapters:
            fetch(number)

    header = (
        "THE STORY OF THE VOLSUNGS\n"
        "Translated by Eiríkr Magnússon and William Morris (1888)\n"
        f"Chapters {int_to_roman(args.first)}–{int_to_roman(args.last)}"
    )
    body = "\n\n\n".join(convert(n) for n in chapters)
    check(body)
    text = header + "\n\n\n" + body + "\n"
    output.write_text(text)
    print(f"Wrote {output} ({len(text.split()):,} words)")


if __name__ == "__main__":
    main()
