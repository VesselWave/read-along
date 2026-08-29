#!/usr/bin/env python3
"""Extract the story from the supplied two-page-spread PDF and clean it for TTS."""

import re
import subprocess
import tempfile
from pathlib import Path

PDF = Path.home() / "Downloads/Gilgamesh PT 1-ocr.pdf"
OUTPUT = Path(__file__).parent / "gilgamesh-part-1.txt"


def ocr_page(image: Path) -> str:
    result = subprocess.run(
        ["tesseract", str(image), "stdout", "-l", "eng", "--psm", "6"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def clean_page(text: str) -> str:
    lines = text.replace("\f", "").splitlines()

    # Printed page headers and isolated line numbers are not part of the story.
    while lines and (not lines[0].strip() or re.fullmatch(r"\d+", lines[0].strip())):
        lines.pop(0)
    if lines and re.search(r"GILGAMESH(?:\. PART \d+)?", lines[0], re.I):
        lines.pop(0)
    lines = [line for line in lines if not re.fullmatch(r"\s*\d+\s*", line)]

    # Footnotes begin with a numbered note near the foot of a page.
    for index, line in enumerate(lines):
        if index > len(lines) * 0.58 and re.match(r"\s*\d+\.\s+", line):
            lines = lines[:index]
            break

    text = "\n".join(lines)
    text = text.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    text = text.replace("—", "-").replace("–", "-")
    # Join words broken at the right edge of the printed page.
    text = re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)
    # A newline inside a paragraph is only a line wrap.
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # OCR mistakes that are both common here and safe to correct.
    replacements = {
        "[ will proclaim": "I will proclaim",
        "1s it not": "is it not",
        "O Gilgamesh": "O Gilgamesh",
        "lrkalla": "Irkalla",
    }
    for wrong, right in replacements.items():
        text = text.replace(wrong, right)
    # Remove superscript footnote marks that Tesseract reads as symbols after names.
    text = re.sub(r"(?<=[A-Za-z])[®*?](?=[ ,.;:'\"\n])", "", text)
    return text.strip()


def main() -> None:
    if not PDF.exists():
        raise SystemExit(f"Missing PDF: {PDF}")

    pages: list[str] = []
    with tempfile.TemporaryDirectory(prefix="gilgamesh-") as temp:
        prefix = Path(temp) / "spread"
        subprocess.run(
            ["pdftoppm", "-png", "-r", "300", "-f", "2", "-l", "11", str(PDF), str(prefix)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        images = sorted(Path(temp).glob("spread-*.png"))
        for spread_index, image in enumerate(images, start=2):
            size = subprocess.check_output(["identify", "-format", "%wx%h", str(image)], text=True)
            width, height = map(int, size.split("x"))
            # The scan's gutter is left of the image midpoint. Leave a little
            # blank gutter on both crops so no first or last letters disappear.
            # Page 12 on the left has unusually wide introduction text. The
            # story starts on the right side of that spread, so cut at the true
            # midpoint there to keep the introduction out.
            right_start = width // 2 if spread_index == 2 else round(width * 0.453)
            left_end = round(width * 0.478)
            sides = ("right",) if spread_index == 2 else ("left", "right")
            for side in sides:
                x = right_start if side == "right" else 0
                crop_width = width - x if side == "right" else left_end
                cropped = Path(temp) / f"{spread_index:02d}-{side}.png"
                subprocess.run(
                    ["magick", str(image), "-crop", f"{crop_width}x{height}+{x}+0", str(cropped)],
                    check=True,
                )
                pages.append(clean_page(ocr_page(cropped)))

    story = "\n\n".join(page for page in pages if page)
    story = re.sub(r"\n{3,}", "\n\n", story).strip() + "\n"
    OUTPUT.write_text(story)
    print(f"Wrote {OUTPUT} ({len(story.split()):,} words)")


if __name__ == "__main__":
    main()
