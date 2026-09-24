#!/usr/bin/env python3
"""Clean the embedded text from the Dá Derga PDF."""

import re
from pathlib import Path

ROOT = Path(__file__).parent
RAW = ROOT / "raw.txt"
OUTPUT = ROOT / "da-derga.txt"


def main() -> None:
    text = RAW.read_text()
    # Remove each printed footer/page break/running-head sequence without
    # introducing a false paragraph break in sentences spanning two pages.
    text = re.sub(
        r"\n\s*\d{1,2}\s*\n\f\s*(?:Fis Adamnáin\s*)?",
        "\n",
        text,
    )
    text = text.replace("\f", "\n")
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if re.fullmatch(r"\d{1,2}", line) or line == "Fis Adamnáin":
            continue
        lines.append(line)

    text = "\n".join(lines)
    text = re.sub(r"([A-Za-z])[-¬]\s*\n\s*([a-z])", r"\1\2", text)

    blocks = []
    for block in re.split(r"\n\s*\n", text):
        block = re.sub(r"\s*\n\s*", " ", block).strip()
        block = re.sub(r"[ \t]+", " ", block)
        if block:
            blocks.append(block)

    OUTPUT.write_text("\n\n".join(blocks).strip() + "\n")
    print(f"Wrote {OUTPUT} ({len(text.split()):,} words)")


if __name__ == "__main__":
    main()
