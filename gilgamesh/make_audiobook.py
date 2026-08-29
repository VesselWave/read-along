#!/usr/bin/env python3
"""Render Gilgamesh with Qwen3-TTS and build a synced browser reader."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
SOURCE = ROOT / "gilgamesh-part-1.txt"
OUT = ROOT / "output"
CHUNKS = OUT / "chunks"
REFERENCE = Path.home() / "repos/Qwen3-TTS-streaming-rekuen/reference.wav"
TRANSCRIPT = (
    "And that's influenced by pop culture. I'll give an example. When the movie "
    "Ghost came out, polls showed that more people believed in ghosts after that "
    "movie than before the movie."
)
MAX_CHARS = 520


def split_text(text: str) -> list[str]:
    units = re.split(r"(?<=[.!?\"'])\s+|\n+", text.strip())
    chunks: list[str] = []
    current = ""
    for unit in units:
        unit = unit.strip()
        if not unit:
            continue
        if len(current) + len(unit) + 1 <= MAX_CHARS:
            current = f"{current} {unit}".strip()
            continue
        if current:
            chunks.append(current)
        current = unit
    if current:
        chunks.append(current)

    # Keep the lament's invocation together with the lines that follow it.
    # The generic character limit otherwise cuts immediately after "axe at my
    # side", which produced an audible glitch at the passage boundary.
    marker = "O Enkidu, my brother,"
    for index, chunk in enumerate(chunks[:-1]):
        if "the great goddess cursed me" in chunk and marker in chunk:
            before, moved = chunk.split(marker, 1)
            chunks[index] = before.rstrip()
            chunks[index + 1] = f"{marker}{moved} {chunks[index + 1]}"
            break
    return chunks


def save_wav(path: Path, audio: np.ndarray, sample_rate: int) -> None:
    """Write atomically so an interrupted render never leaves a fake completed chunk."""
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


def write_reader(items: list[dict[str, object]], audio_name: str, reader_name: str, title: str) -> None:
    spans = "\n".join(
        f'<span id="line-{i}" data-i="{i}">{html.escape(str(item["text"]))}</span>'
        for i, item in enumerate(items)
    )
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>
:root {{
  color-scheme: light dark;
  --paper: #f2ead8;
  --ink: #282117;
  --mark: #f3c969;
  --mark-dark: #8c6c2b;
  --panel-bg: #1c1a17f6;
  --accent: #dca326;
  --control-border: #ffffff20;
}}
* {{ box-sizing: border-box }}
body {{
  margin: 0;
  background: #2b2823;
  color: var(--ink);
  font: 20px/1.75 Georgia, serif;
}}
main {{
  width: min(840px, 100%);
  margin: auto;
  min-height: 100vh;
  padding: 3rem clamp(1.25rem, 6vw, 5rem) 11rem;
  background: var(--paper);
  box-shadow: 0 0 50px #0005;
}}
h1 {{ font-size: clamp(2.4rem, 8vw, 5rem); line-height: .95; font-weight: 500; margin: 0 0 3rem }}
#text p {{ margin: 0 0 1.15em }}
#text h2 {{ margin: 2.5em 0 .8em; font: 600 1.05rem/1.3 system-ui, sans-serif; letter-spacing: .04em }}
#text span {{ border-radius: .18em; transition: background .12s; cursor: pointer }}
#text span::after {{ content: ' ' }}
#text span:hover {{ background: #f3c96950 }}
#text span.active {{
  background: var(--mark);
  box-shadow: 0 0 0 0.12em var(--mark);
}}
#text span:focus-visible {{
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}}
.player {{
  position: fixed;
  z-index: 100;
  inset: auto 0 0 0;
  padding: 0.85rem max(1rem, env(safe-area-inset-right)) 1.25rem max(1rem, env(safe-area-inset-left));
  background: var(--panel-bg);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  color: #ebdcb9;
  border-top: 1px solid #ffffff15;
  box-shadow: 0 -4px 24px #0008;
}}
.player-inner {{
  width: min(800px, 100%);
  margin: auto;
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}}
.player-row.main-controls {{
  display: flex;
  align-items: center;
  gap: 0.75rem;
}}
.btn-ctrl {{
  background: none;
  border: 1px solid var(--control-border);
  border-radius: 50%;
  color: #ebdcb9;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.15s, border-color 0.15s, transform 0.1s;
  font-family: system-ui, sans-serif;
  font-weight: 600;
}}
.btn-ctrl:hover {{
  background: #ffffff10;
  border-color: var(--accent);
}}
.btn-ctrl:active {{
  transform: scale(0.95);
}}
.btn-ctrl:focus-visible {{
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}}
#play-pause {{
  width: 44px;
  height: 44px;
  font-size: 18px;
  background: var(--accent);
  border: none;
  color: #171614;
}}
#play-pause:hover {{
  background: #f0be4d;
}}
#skip-back, #skip-forward {{
  width: 38px;
  height: 38px;
  font-size: 11px;
  border-radius: 8px;
}}
#progress {{
  flex-grow: 1;
  height: 6px;
  -webkit-appearance: none;
  appearance: none;
  background: #ffffff20;
  border-radius: 3px;
  outline: none;
  cursor: pointer;
  transition: background 0.15s;
}}
#progress:hover {{
  background: #ffffff30;
}}
#progress::-webkit-slider-thumb {{
  -webkit-appearance: none;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--accent);
  cursor: pointer;
  transition: transform 0.1s;
}}
#progress::-webkit-slider-thumb:hover {{
  transform: scale(1.2);
}}
#progress::-moz-range-thumb {{
  width: 14px;
  height: 14px;
  border: none;
  border-radius: 50%;
  background: var(--accent);
  cursor: pointer;
  transition: transform 0.1s;
}}
#progress::-moz-range-thumb:hover {{
  transform: scale(1.2);
}}
.player-row.reader-nav {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  font: 600 13px/1.25 system-ui, sans-serif;
}}
.chapter-info {{
  display: flex;
  align-items: center;
  gap: 0.75rem;
  min-width: 0;
}}
.position {{
  color: #a89f8f;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}}
.reader-controls {{
  display: flex;
  align-items: center;
  gap: 0.5rem;
}}
.auto-scroll-label {{
  display: flex;
  align-items: center;
  gap: 0.35rem;
  cursor: pointer;
  color: #a89f8f;
  user-select: none;
  white-space: nowrap;
}}
.auto-scroll-label input {{
  cursor: pointer;
  accent-color: var(--accent);
}}
select {{
  padding: 0.35rem 1.75rem 0.35rem 0.55rem;
  border: 1px solid var(--control-border);
  border-radius: 6px;
  background: #24211c;
  color: #ebdcb9;
  font: 13px system-ui, sans-serif;
  cursor: pointer;
  outline: none;
  min-height: 32px;
}}
select:focus-visible {{
  border-color: var(--accent);
  box-shadow: 0 0 0 2px #dca32640;
}}
::selection {{ background: #c99b34; color: #171614 }}
@media (max-width: 600px) {{
  .player {{
    padding-bottom: max(1.25rem, env(safe-area-inset-bottom));
  }}
  .player-row.reader-nav {{
    flex-direction: column;
    align-items: stretch;
    gap: 0.5rem;
  }}
  .chapter-info {{
    justify-content: space-between;
  }}
  .reader-controls {{
    display: flex;
    justify-content: space-between;
    gap: 0.5rem;
  }}
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --paper: #221f1b;
    --ink: #e6dac3;
    --mark: var(--mark-dark);
    --panel-bg: #141210f8;
  }}
  body {{
    background: #171513;
  }}
}}
</style></head>
<body>
<div class="player">
  <div class="player-inner">
    <audio preload="metadata" src="{audio_name}"></audio>
    <div class="player-row main-controls">
      <button id="play-pause" class="btn-ctrl" aria-label="Play">
        <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>
      </button>
      <button id="skip-back" class="btn-ctrl" aria-label="Skip back 15s">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>
          <path d="M3 3v5h5"/>
          <text x="12" y="15" font-size="8" font-family="system-ui, sans-serif" font-weight="bold" text-anchor="middle" fill="currentColor" stroke="none">15</text>
        </svg>
      </button>
      <input type="range" id="progress" min="0" max="100" value="0" aria-label="Playback progress">
      <button id="skip-forward" class="btn-ctrl" aria-label="Skip forward 15s">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21 12a9 9 0 1 1-9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/>
          <path d="M21 3v5h-5"/>
          <text x="12" y="15" font-size="8" font-family="system-ui, sans-serif" font-weight="bold" text-anchor="middle" fill="currentColor" stroke="none">15</text>
        </svg>
      </button>
    </div>
    <div class="player-row reader-nav">
      <div class="chapter-info">
        <span class="position" id="position">00:00 / 00:00</span>
      </div>
      <div class="reader-controls">
        <label class="auto-scroll-label">
          <input type="checkbox" id="autoscroll" checked> Автопрокрутка
        </label>
        <select class="speed" aria-label="Playback speed">
          <option value="0.75">0.75×</option>
          <option value="1" selected>1×</option>
          <option value="1.25">1.25×</option>
          <option value="1.5">1.5×</option>
          <option value="1.75">1.75×</option>
          <option value="2">2×</option>
        </select>
      </div>
    </div>
  </div>
</div>
<main><h1>{html.escape(title)}</h1><article id="text">{spans}</article></main>
<script>
const cues={data};
const audio=document.querySelector('audio');
const playPause=document.querySelector('#play-pause');
const skipBack=document.querySelector('#skip-back');
const skipForward=document.querySelector('#skip-forward');
const progressBar=document.querySelector('#progress');
const speed=document.querySelector('.speed');
const position=document.querySelector('#position');
const autoscroll=document.querySelector('#autoscroll');
const speedKey=`reader-speed:${{location.pathname}}`;
const positionKey=`reader-position:${{location.pathname}}`;
const scrollKey='reader-scroll-v1';
let active=-1,lastSaved=-1,isDragging=false;

function clock(value){{
  const h=Math.floor(value/3600),m=Math.floor(value%3600/60),s=Math.floor(value%60);
  return h?`${{h}}:${{String(m).padStart(2,'0')}}:${{String(s).padStart(2,'0')}}`:`${{m}}:${{String(s).padStart(2,'0')}}`
}}

function save(force=false){{
  if(!force&&Math.abs(audio.currentTime-lastSaved)<5)return;
  lastSaved=audio.currentTime;
  localStorage.setItem(positionKey,String(lastSaved))
}}

function sync(){{
  const t=audio.currentTime;
  const dur=audio.duration||cues[cues.length-1].end||0;
  let lo=0,hi=cues.length-1,found=0;
  while(lo<=hi){{
    const m=(lo+hi)>>1;
    if(cues[m].start<=t){{
      found=m;lo=m+1
    }}else hi=m-1
  }}
  position.textContent=`${{clock(t)}} / ${{clock(dur)}}`;
  if(!isDragging)progressBar.value=String((t/dur)*100);
  save();
  if(found===active)return;
  if(active>=0)document.querySelector('[data-i="' + active + '"]').classList.remove('active');
  active=found;
  const el=document.querySelector('[data-i="' + active + '"]');
  el.classList.add('active');
  if(autoscroll.checked&&!audio.paused)el.scrollIntoView({{block:'center',behavior:'smooth'}})
}}

playPause.onclick=()=>{{
  if(audio.paused){{
    audio.play();
  }}else{{
    audio.pause();
  }}
}};
const playIcon='<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';
const pauseIcon='<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>';

audio.onplay=()=>{{playPause.innerHTML=pauseIcon;playPause.setAttribute('aria-label','Pause')}};
audio.onpause=()=>{{playPause.innerHTML=playIcon;playPause.setAttribute('aria-label','Play')}};

skipBack.onclick=()=>{{
  audio.currentTime=Math.max(0,audio.currentTime-15);
  sync()
}};
skipForward.onclick=()=>{{
  const dur=audio.duration||cues[cues.length-1].end||0;
  audio.currentTime=Math.min(dur,audio.currentTime+15);
  sync()
}};

progressBar.oninput=()=>{{
  isDragging=true;
}};
progressBar.onchange=()=>{{
  const dur=audio.duration||cues[cues.length-1].end||0;
  audio.currentTime=(Number(progressBar.value)/100)*dur;
  isDragging=false;
  sync()
}};

audio.addEventListener('loadedmetadata',()=>{{
  const saved=Number(localStorage.getItem(positionKey));
  const dur=audio.duration||cues[cues.length-1].end||0;
  if(Number.isFinite(saved)&&saved>0&&saved<dur-5)audio.currentTime=saved;
  sync()
}});
audio.addEventListener('timeupdate',sync);
audio.addEventListener('pause',()=>{{save(true)}});
audio.addEventListener('seeked',sync);
window.addEventListener('pagehide',()=>{{save(true)}});

speed.addEventListener('change',()=>{{
  audio.playbackRate=Number(speed.value);
  localStorage.setItem(speedKey,speed.value)
}});
const savedSpeed=localStorage.getItem(speedKey);
if(savedSpeed&&[...speed.options].some(option=>option.value===savedSpeed)){{
  speed.value=savedSpeed;
  audio.playbackRate=Number(savedSpeed)
}}

autoscroll.onchange=()=>{{
  localStorage.setItem(scrollKey,autoscroll.checked?'1':'0')
}};
const savedScroll=localStorage.getItem(scrollKey);
if(savedScroll==='0')autoscroll.checked=false;

document.querySelectorAll('#text span').forEach(el=>{{
  el.setAttribute('role','button');
  el.setAttribute('tabindex','0');
  const seek=()=>{{
    audio.currentTime=cues[+el.dataset.i].start;
    audio.play()
  }};
  el.onclick=seek;
  el.onkeydown=(e)=>{{
    if(e.key==='Enter'||e.key===' '){{
      e.preventDefault();
      seek()
    }}
  }}
}});
sync();</script></body></html>"""
    (OUT / reader_name).write_text(page)


def main() -> None:
    global OUT, CHUNKS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preview", type=int, metavar="PASSAGES",
        help="render only the first N passages to preview.mp3; 3 is about one minute",
    )
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    parser.add_argument("--stem", default="gilgamesh-part-1")
    parser.add_argument("--title", default="Gilgamesh, part 1")
    args = parser.parse_args()

    OUT = args.output_dir
    CHUNKS = OUT / "chunks"
    OUT.mkdir(exist_ok=True)
    CHUNKS.mkdir(exist_ok=True)
    all_texts = split_text(args.source.read_text())
    limit = args.preview if args.preview is not None else len(all_texts)
    if limit < 1:
        parser.error("--preview must be at least 1")
    texts = all_texts[:limit]
    mode = "preview" if args.preview is not None else "full audiobook"
    print(f"Rendering {mode}: {len(texts)} of {len(all_texts)} passages")

    missing = [i for i in range(len(texts)) if not (CHUNKS / f"{i:04d}.wav").exists()]
    if missing:
        import torch
        from qwen_tts import Qwen3TTSModel
        if not torch.cuda.is_available():
            raise SystemExit("CUDA is unavailable")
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
        for i in missing:
            print(f"[{i + 1}/{len(texts)}] {texts[i][:70]}", flush=True)
            pieces: list[np.ndarray] = []
            sample_rate = 24_000
            for piece, sample_rate in model.stream_generate_voice_clone(
                text=texts[i], language="English", voice_clone_prompt=prompt,
                emit_every_frames=12, decode_window_frames=80, overlap_samples=1024,
                first_chunk_emit_every=5, first_chunk_decode_window=48,
                first_chunk_frames=6, repetition_penalty=1.0,
            ):
                pieces.append(np.asarray(piece, dtype=np.float32))
            save_wav(CHUNKS / f"{i:04d}.wav", np.concatenate(pieces), sample_rate)

    items: list[dict[str, object]] = []
    elapsed = 0.0
    concat = OUT / "concat.txt"
    lines = []
    for i, text in enumerate(texts):
        path = CHUNKS / f"{i:04d}.wav"
        length = duration(path)
        items.append({"start": round(elapsed, 3), "end": round(elapsed + length, 3), "text": text})
        elapsed += length
        lines.append(f"file '{path.resolve()}'")
    concat.write_text("\n".join(lines) + "\n")
    stem = "preview" if args.preview is not None else args.stem
    audio_name = f"{stem}.mp3"
    reader_name = f"{stem}-read-along.html"
    timings_name = f"{stem}-timings.json"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat), "-codec:a", "libmp3lame", "-b:a", "96k", str(OUT / audio_name)
    ], check=True)
    (OUT / timings_name).write_text(json.dumps(items, ensure_ascii=False, indent=2))
    write_reader(items, audio_name, reader_name, args.title)
    print(f"Done: {elapsed / 60:.1f} minutes. Open {OUT / reader_name}")


if __name__ == "__main__":
    main()
