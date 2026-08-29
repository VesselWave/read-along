#!/usr/bin/env python3
"""Render the Ukrainian audiobook and its synced read-along page."""

from __future__ import annotations
import argparse
import importlib.util
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
OUT = ROOT / "output"
CHAPTERS = ROOT / "chapters"
STYLE_ROOT = Path.home() / "repos/StyleTTS2-ukr"
VOICE = "Роман Куліш"
MAX_CHARS = 360

reader_path = ROOT.parent / "gilgamesh" / "make_audiobook.py"
reader_spec = importlib.util.spec_from_file_location("gilgamesh_reader", reader_path)
if reader_spec is None or reader_spec.loader is None:
    raise RuntimeError(f"Could not load reader template from {reader_path}")
reader_module = importlib.util.module_from_spec(reader_spec)
reader_spec.loader.exec_module(reader_module)
write_reader = reader_module.write_reader


def split_text(text: str) -> list[str]:
    blocks = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    # A single newline only occurs at an EPUB br tag, normally a verse line.
    # Keep those lines separate so the narration pauses at the printed break.
    paragraphs = [line.strip() for block in blocks for line in block.splitlines() if line.strip()]
    result: list[str] = []
    for paragraph in paragraphs:
        if re.fullmatch(r"(?:\*\s*){3,}", paragraph):
            continue
        sentences = re.split(r"(?<=[.!?…])\s+", paragraph)
        current = ""
        for sentence in sentences:
            if len(sentence) > MAX_CHARS:
                pieces = re.split(r"(?<=[,;:])\s+", sentence)
            else:
                pieces = [sentence]
            for piece in pieces:
                candidate = f"{current} {piece}".strip()
                if current and len(candidate) > MAX_CHARS:
                    result.append(current)
                    current = piece
                else:
                    current = candidate
        if current:
            result.append(current)
    return result


def save_wav(path: Path, audio: np.ndarray, sample_rate: int = 24_000) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    temporary = path.with_suffix(".tmp.wav")
    with wave.open(str(temporary), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm.tobytes())
    temporary.replace(path)


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=int, metavar="PASSAGES")
    parser.add_argument("--voice", default=VOICE)
    parser.add_argument("--speed", type=float, default=1.02)
    args = parser.parse_args()

    chapters = sorted(CHAPTERS.glob("*.txt"))
    passages: list[tuple[int, str]] = []
    for chapter_index, path in enumerate(chapters):
        passages.extend((chapter_index, text) for text in split_text(path.read_text()))
    if args.preview is not None:
        passages = passages[:args.preview]
    if not passages:
        raise SystemExit("No passages found. Run prepare_epub.py first.")

    output = OUT / ("preview" if args.preview is not None else "book")
    chunks = output / "chunks"
    chunks.mkdir(parents=True, exist_ok=True)
    missing = [i for i in range(len(passages)) if not (chunks / f"{i:04d}.wav").exists()]

    if missing:
        sys.path.insert(0, str(STYLE_ROOT))
        import torch
        from ipa_uk import ipa
        from styletts2_inference.models import StyleTTS2
        from ukrainian_word_stress import Stressifier
        from unicodedata import normalize

        if not torch.cuda.is_available():
            raise SystemExit("CUDA is unavailable")
        stressify = Stressifier()
        model = StyleTTS2(hf_path="patriotyk/styletts2_ukrainian_multispeaker", device="cuda")
        style_path = STYLE_ROOT / "voices" / f"{args.voice}.pt"
        if not style_path.exists():
            raise SystemExit(f"Unknown voice: {args.voice}")
        style = torch.load(style_path, map_location="cpu", weights_only=False)

        for i in missing:
            text = passages[i][1]
            spoken = normalize("NFKC", text.replace('"', "").replace("—", "-").replace("–", "-"))
            if spoken[-1] not in ".?!:-":
                spoken += "."
            phonemes = ipa(stressify(spoken))
            tokens = model.tokenizer.encode(phonemes)
            wav = model(tokens, speed=args.speed, s_prev=style)
            save_wav(chunks / f"{i:04d}.wav", wav.detach().cpu().numpy())
            print(f"[{i + 1}/{len(passages)}] {text[:72]}", flush=True)

    items: list[dict[str, object]] = []
    chapter_marks: list[dict[str, object]] = []
    concat_lines: list[str] = []
    elapsed = 0.0
    previous_chapter = -1
    for i, (chapter_index, text) in enumerate(passages):
        path = chunks / f"{i:04d}.wav"
        if chapter_index != previous_chapter:
            chapter_marks.append({"start": round(elapsed, 3), "title": chapters[chapter_index].read_text().splitlines()[0]})
            previous_chapter = chapter_index
        length = duration(path)
        items.append({"start": round(elapsed, 3), "end": round(elapsed + length, 3), "text": text, "chapter": chapter_index})
        elapsed += length
        concat_lines.append(f"file '{path.resolve()}'")

    (output / "concat.txt").write_text("\n".join(concat_lines) + "\n")
    stem = "preview" if args.preview is not None else "dim-nad-krucheiu"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(output / "concat.txt"), "-codec:a", "libmp3lame", "-b:a", "96k", str(output / f"{stem}.mp3")], check=True)
    (output / f"{stem}-timings.json").write_text(json.dumps(items, ensure_ascii=False, indent=2))
    (output / f"{stem}-chapters.json").write_text(json.dumps(chapter_marks, ensure_ascii=False, indent=2))
    reader_module.OUT = output
    audio_name = f"{stem}.mp3"
    if args.preview is None:
        opus_name = f"{stem}.opus"
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(output / audio_name),
            "-map", "0:a:0", "-c:a", "libopus", "-b:a", "24k", "-vbr", "on",
            "-compression_level", "10", "-application", "audio", str(output / opus_name),
        ], check=True)
        audio_name = opus_name
    reader_name = "index.html" if args.preview is None else f"{stem}-read-along.html"
    write_reader(items, audio_name, reader_name, "Дім над кручею")
    if args.preview is None:
        (output / "vercel.json").write_text(json.dumps({
            "cleanUrls": True,
            "headers": [{
                "source": f"/{opus_name}",
                "headers": [
                    {"key": "Content-Type", "value": "audio/ogg"},
                    {"key": "Cache-Control", "value": "public, max-age=31536000, immutable"},
                ],
            }],
        }, ensure_ascii=False, indent=2) + "\n")
        (output / ".vercelignore").write_text(
            "chunks/\nconcat.txt\ndim-nad-krucheiu.mp3\nrender.log\nrender.pid\n"
        )
    print(f"Done: {elapsed / 60:.1f} minutes. Open {output / reader_name}")


if __name__ == "__main__":
    main()
