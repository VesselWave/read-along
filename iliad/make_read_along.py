#!/usr/bin/env python3
"""Build a Dotsia-style read-along for selected Iliad books."""

from __future__ import annotations

import argparse
import bisect
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
REPO = ROOT.parent
SOURCE = ROOT / "source-public-domain-samuel-butler.txt"
AUDIO_DIR = ROOT / "audio"
OUT = ROOT / "output"

# Add a book here when its read-along is ready. Books 22-24 are the next batch.
BOOKS = (
    {
        "number": 1, "speech_start": 16.0, "speech_end_trim": 12.0,
        "intro": [(0.62, 2.72, "Section 1 of The Iliad.")],
    },
    {
        "number": 16, "speech_start": 16.0, "speech_end_trim": 12.0,
        "intro": [
            (0.53, 5.53, "Section 16 of The Iliad by Homer, translated by Samuel Butler."),
            (6.85, 9.07, "This LibriVox recording is in the public domain."),
            (9.49, 10.41, "Read by Peter Dann."),
            (11.33, 11.95, "Book 16."),
        ],
    },
)
ROMAN = (
    "", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI",
    "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI",
    "XXII", "XXIII", "XXIV",
)


def extract_books(source: str) -> dict[int, str]:
    """Return the 24 Gutenberg book bodies without front or back matter."""
    matches = list(re.finditer(r"(?m)^BOOK ([IVXLCDM]+)\.\s*$", source))
    by_roman = {value: number for number, value in enumerate(ROMAN) if value}
    books: dict[int, str] = {}
    for index, match in enumerate(matches):
        number = by_roman[match.group(1)]
        end = matches[index + 1].start() if index + 1 < len(matches) else source.find(
            "*** END OF THE PROJECT GUTENBERG", match.end()
        )
        body = source[match.end():end].strip()
        body = re.sub(r"[ \t]*\n[ \t]*", " ", body)
        body = re.sub(r"\s+", " ", body).strip()
        books[number] = body
    if list(books) != list(range(1, 25)):
        raise ValueError(f"Expected books 1-24, found {list(books)}")
    return books


def selected_book_numbers(config: tuple[dict[str, float | int], ...]) -> list[int]:
    return [int(book["number"]) for book in config]


def split_sentences(text: str) -> list[str]:
    return [piece.strip() for piece in re.split(r"(?<=[.!?])\s+", text) if piece.strip()]


def normalized_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def align_text_to_words(
    text: str, transcript: list[dict[str, object]], duration: float
) -> list[dict[str, object]]:
    """Map punctuated book sentences onto Whisper word timestamps."""
    book_words = normalized_words(text)
    heard_words = [word for item in transcript if (word := normalized_words(str(item["word"])))]
    heard_words = [words[0] for words in heard_words]
    width = min(5, len(book_words), len(heard_words))
    heard_grams: dict[tuple[str, ...], int] = {}
    repeated: set[tuple[str, ...]] = set()
    for index in range(len(heard_words) - width + 1):
        gram = tuple(heard_words[index:index + width])
        if gram in heard_grams:
            repeated.add(gram)
        else:
            heard_grams[gram] = index
    for gram in repeated:
        heard_grams.pop(gram, None)
    candidates = [
        (index, heard_grams[gram])
        for index in range(len(book_words) - width + 1)
        if (gram := tuple(book_words[index:index + width])) in heard_grams
    ]
    if not candidates:
        raise ValueError("No shared word anchors between the book and transcript")

    tails: list[int] = []
    rows: list[int] = []
    previous = [-1] * len(candidates)
    for row, (_, heard_index) in enumerate(candidates):
        slot = bisect.bisect_left(tails, heard_index)
        if slot == len(tails):
            tails.append(heard_index)
            rows.append(row)
        else:
            tails[slot] = heard_index
            rows[slot] = row
        if slot:
            previous[row] = rows[slot - 1]
    row = rows[-1]
    anchors = []
    while row >= 0:
        anchors.append(candidates[row])
        row = previous[row]
    anchors.reverse()
    positions = [book_index for book_index, _ in anchors]

    def time_for(book_index: int) -> float:
        slot = bisect.bisect_right(positions, book_index)
        if slot == 0:
            heard_index = max(0, anchors[0][1] - (anchors[0][0] - book_index))
        elif slot == len(anchors):
            heard_index = anchors[-1][1] + book_index - anchors[-1][0]
        else:
            b0, h0 = anchors[slot - 1]
            b1, h1 = anchors[slot]
            heard_index = round(h0 + (book_index - b0) / (b1 - b0) * (h1 - h0))
        heard_index = max(0, min(heard_index, len(transcript) - 1))
        return float(transcript[heard_index]["start"])

    cues: list[dict[str, object]] = []
    cursor = 0
    for index, sentence in enumerate(split_sentences(text)):
        start = time_for(cursor)
        cursor += len(normalized_words(sentence))
        cues.append({
            "start": round(start, 3), "end": duration, "text": sentence,
            "paragraph": index // 4, "heading": False,
        })
    for index in range(len(cues) - 1):
        cues[index]["end"] = cues[index + 1]["start"]
    return cues


def prepend_intro_cues(
    body: list[dict[str, object]], intro: list[tuple[float, float, str]]
) -> list[dict[str, object]]:
    cues = [
        {"start": start, "end": end, "text": text, "paragraph": f"intro-{index}", "heading": False}
        for index, (start, end, text) in enumerate(intro)
    ]
    return cues + body


def make_book_cues(text: str, duration: float, speech_start: float = 0.0) -> list[dict[str, object]]:
    """Spread sentence cues over a spoken interval, weighted by word count."""
    sentences = split_sentences(text)
    weights = [max(1, len(re.findall(r"\b[\w']+\b", sentence))) for sentence in sentences]
    total = sum(weights)
    usable = max(0.0, duration - speech_start)
    elapsed = speech_start
    cues: list[dict[str, object]] = []
    for index, (sentence, weight) in enumerate(zip(sentences, weights)):
        end = duration if index == len(sentences) - 1 else elapsed + usable * weight / total
        cues.append({
            "start": round(elapsed, 3), "end": round(end, 3), "text": sentence,
            "paragraph": index // 4, "heading": False,
        })
        elapsed = end
    return cues


def chapter_start(cues: list[dict[str, object]], elapsed: float) -> float:
    return round(elapsed + float(cues[0]["start"]), 3)


def audio_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def build() -> None:
    books = extract_books(SOURCE.read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    cues: list[dict[str, object]] = []
    chapters: list[tuple[float, str]] = []
    concat_lines: list[str] = []
    elapsed = 0.0

    for config in BOOKS:
        number = int(config["number"])
        audio = AUDIO_DIR / f"iliad-book-{number:02d}-samuel-butler-peter-dann.mp3"
        duration = audio_duration(audio)
        concat_lines.append(f"file '{audio.resolve()}'")
        transcript_path = ROOT / "transcripts" / f"book-{number:02d}-words.json"
        if transcript_path.exists():
            transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
            local = align_text_to_words(books[number], transcript, duration)
        else:
            local = make_book_cues(
                books[number], duration - float(config["speech_end_trim"]), float(config["speech_start"])
            )
        local = prepend_intro_cues(local, config.get("intro", []))
        chapters.append((chapter_start(local, elapsed), f"Book {number}"))
        for cue in local:
            cue["start"] = round(float(cue["start"]) + elapsed, 3)
            cue["end"] = round(float(cue["end"]) + elapsed, 3)
            cue["paragraph"] = f"{number}-{cue['paragraph']}"
        cues.extend(local)
        elapsed += duration

    concat = OUT / "concat.txt"
    concat.write_text("\n".join(concat_lines) + "\n")
    audio_name = "iliad-books-01-and-16.mp3"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat), "-codec:a", "libmp3lame", "-b:a", "64k", str(OUT / audio_name),
    ], check=True)
    (OUT / "iliad-timings.json").write_text(json.dumps(cues, indent=2), encoding="utf-8")

    sys.path.insert(0, str(REPO / "dotsia"))
    import make_read_along as template
    template.OUT = OUT
    template.AUDIO = audio_name
    template.TITLE = "The Iliad"
    template.CHAPTERS = chapters
    template.write_reader(cues)

    page = (OUT / "index.html").read_text(encoding="utf-8")
    page = page.replace('lang="uk"', 'lang="en"')
    page = page.replace("Автопрокрутка", "Auto-scroll")
    page = page.replace("Перейти до розділу", "Go to book")
    page = page.replace("Швидкість відтворення", "Playback speed")
    page = page.replace("dotsia-reader-", "iliad-reader-")
    (OUT / "index.html").write_text(page, encoding="utf-8")
    print(f"Wrote Books {', '.join(map(str, selected_book_numbers(BOOKS)))} to {OUT / 'index.html'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    build()


if __name__ == "__main__":
    main()
