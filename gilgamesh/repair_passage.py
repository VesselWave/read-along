#!/usr/bin/env python3
"""Regenerate one audiobook passage in shorter pieces to stop TTS looping."""

import argparse
import re
from pathlib import Path

import numpy as np
import torch
from qwen_tts import Qwen3TTSModel

from make_audiobook import REFERENCE, TRANSCRIPT, save_wav, split_text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=int)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--chunks", type=Path, required=True)
    args = parser.parse_args()

    passage = split_text(args.source.read_text())[args.index]
    sentences = re.split(r"(?<=[.!?\"'])\s+", passage)
    midpoint = len(passage) / 2
    pieces, current = [], ""
    for sentence in sentences:
        if current and len(current) + len(sentence) > midpoint:
            pieces.append(current.strip())
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current.strip())
    print(f"Repairing passage {args.index} as {len(pieces)} pieces: {list(map(len, pieces))}")

    torch.set_float32_matmul_precision("high")
    torch.backends.cuda.matmul.allow_tf32 = True
    model = Qwen3TTSModel.from_pretrained(
        "Qwen/Qwen3-TTS-12Hz-0.6B-Base", device_map="cuda:0",
        dtype=torch.bfloat16, attn_implementation="sdpa", low_cpu_mem_usage=True,
    )
    prompt = model.create_voice_clone_prompt(ref_audio=str(REFERENCE), ref_text=TRANSCRIPT)
    model.enable_streaming_optimizations(
        decode_window_frames=80, use_compile=True, use_cuda_graphs=False,
        compile_mode="reduce-overhead", compile_codebook_predictor=True,
        use_fast_codebook=False,
    )

    audio = []
    sample_rate = 24_000
    for number, piece in enumerate(pieces, 1):
        print(f"Piece {number}: {piece}", flush=True)
        generated = []
        for chunk, sample_rate in model.stream_generate_voice_clone(
            text=piece, language="English", voice_clone_prompt=prompt,
            emit_every_frames=12, decode_window_frames=80, overlap_samples=1024,
            first_chunk_emit_every=5, first_chunk_decode_window=48,
            first_chunk_frames=6, repetition_penalty=1.0,
        ):
            generated.append(np.asarray(chunk, dtype=np.float32))
        audio.extend(generated)
        if number < len(pieces):
            audio.append(np.zeros(int(sample_rate * 0.3), dtype=np.float32))
    save_wav(args.chunks / f"{args.index:04d}.wav", np.concatenate(audio), sample_rate)


if __name__ == "__main__":
    main()
