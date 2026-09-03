#!/usr/bin/env python3
"""Build the Dotsia read-along page from the original YouTube captions."""

from __future__ import annotations

import bisect
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "output"
VTT = OUT / "source.uk.book-formatted.vtt"
BOOK = ROOT / "dotsia.txt"
AUDIO = "dotsia-part-1.opus"
TITLE = "Доця"
CHAPTERS = [
    (31.74, "Інтро"),
    (270.0, "Частина 1. Кришталь. Біле на білому"),
    (2158.92, "Частина 2. Смальта. Пропозиція на мільйон"),
    (5340.0, "Частина 3. Патина. Всім пороблено"),
    (8402.82, "Частина 4. Антрацит. Танго «Донбас»"),
    (9858.0, "Частина 5. Тигрове око. Ах, лента за лентою..."),
    (12099.479, "Частина 6. Бурштин. І їх безчестіє, і зрада"),
    (14566.26, "Частина 7. Срібло. Ніколи не кажи «ніколи»"),
    (17449.798, "Частина 8. Коралі. Моя чаша — то надмір пиття"),
    (19407.9, "Частина 9. Сердолік. Любов і голубці"),
    (22602.0, "Частина 10. Окалина. Ми обрубаємо кінці"),
    (23696.36, "Частина 11. Не закопали, а посіяли"),
    (26442.0, "Частина 12. Слюда. Практика підводного дихання"),
    (28187.218, "Частина 13. Дзеркала. Свіччине весілля"),
    (29570.638, "Частина 14. Оргскло. Гарт вогнем при низьких температурах"),
    (31670.52, "Частина 15. Аквамарин. Клепсидри"),
    (33221.098, "Частина 16. Рубін. У крові моїй твої кольори"),
]

# These are the section headings in the supplied book text. Restricting headings
# to this list avoids displaying fragments of OCR running heads as chapters.
BOOK_HEADINGS = frozenset({
    "ІНТРО", "КРИШТАЛЬ", "БІЛЕ НА БІЛОМУ", "СМАЛЬТА", "ПРОПОЗИЦІЯ НА МІЛЬЙОН",
    "ПАТИНА", "ВСІМ ПОРОБЛЕНО", "АНТРАЦИТ", "ТАНГО «ДОНБАС»", "ТИГРОВЕ ОКО",
    "АХ, ЛЕНТА ЗА ЛЕНТОЮ...", "БУРШТИН", "І ЇХ БЕЗЧЕСТІЄ, І ЗРАДА", "СРІБЛО",
    "НІКОЛИ НЕ КАЖИ «НІКОЛИ»", "КОРАЛІ", "МОЯ ЧАША -- ТО НАДМІР ПИТТЯ",
    "СЕРДОЛІК", "ЛЮБОВ І ГОЛУБЦІ", "ОКАЛИНА", "МИ ОБРУБАЄМО КІНЦІ",
    "НЕ ЗАКОПАЛИ, А ПОСІЯЛИ", "СЛЮДА", "ПРАКТИКА ПІДВОДНОГО ДИХАННЯ",
    "ДЗЕРКАЛА", "СВІЧЧИНЕ ВЕСІЛЛЯ", "ОРГСКЛО", "ГАРТ ВОГНЕМ ПРИ НИЗЬКИХ ТЕМПЕРАТУРАХ",
    "АКВАМАРИН", "КЛЕПСИДРИ", "РУБІН", "У КРОВІ МОЇЙ ТВОЇ КОЛЬОРИ",
})
# OCR left these partial running heads as standalone blocks. They do not occur
# in the recording or the printed reading flow.
RUNNING_HEAD_ARTIFACTS = frozenset({"ІМ", "МІ", "МИ", "МИ!", "ЇХ", "ХИ", "ХІМ", "ХМ", "ХМ |", "М", "- А?", "- А..."})


def seconds(value: str) -> float:
    hours, minutes, rest = value.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def read_cues(path: Path) -> list[dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(?m)^(\d\d:\d\d:\d\d\.\d+) --> (\d\d:\d\d:\d\d\.\d+)[^\n]*\n"
        r"(.*?)(?=\n\n|\Z)",
        re.S,
    )
    cues = []
    for start, end, body in pattern.findall(text):
        body = re.sub(r"<[^>]+>", "", body)
        body = " ".join(body.split())
        if not body or body.casefold() in {"[музика]", "[оплески]"}:
            continue
        cues.append({"start": seconds(start), "end": seconds(end), "text": body})
    return cues


def normalized_words(text: str) -> list[str]:
    return re.findall(r"[а-яіїєґa-z0-9]+", text.casefold())


def formatted_subtitle_cues(cues: list[dict[str, object]]) -> list[dict[str, object]]:
    """Add headings and readable paragraph breaks to formatted subtitle cues."""
    result: list[dict[str, object]] = []
    paragraph = 0
    paragraph_length = 0
    for source in cues:
        cue = dict(source)
        text = str(cue["text"])
        letters = [char for char in text if char.isalpha()]
        chapter_card = bool(re.match(r"^(?:\[музика\]\s*)?частина\s+[а-яіїєґ'’]+", text, re.I))
        book_heading = (
            bool(letters)
            and len(text) < 100
            and sum(char.isupper() for char in letters) / len(letters) > 0.85
        ) or text.casefold() == "аквамарин клепсидри"
        heading = chapter_card or book_heading
        if heading:
            if result and not result[-1].get("heading"):
                paragraph += 1
            cue["paragraph"] = paragraph
            cue["heading"] = True
            paragraph += 1
            paragraph_length = 0
        else:
            cue["paragraph"] = paragraph
            cue["heading"] = False
            paragraph_length += len(text) + 1
            if paragraph_length >= 240 and re.search(r"[.!?…»]$", text):
                paragraph += 1
                paragraph_length = 0
        result.append(cue)
    return result


def book_paragraphs(book: str) -> list[str]:
    """Restore paragraphs split only by OCR page boundaries in the book text."""
    raw_blocks = [
        " ".join(block.split()).strip()
        for block in re.split(r"\n\s*\n", book)
        if block.strip()
    ]
    paragraphs: list[str] = []
    for block in raw_blocks:
        if block in RUNNING_HEAD_ARTIFACTS:
            continue
        # The OCR exporter inserts a blank line at every page boundary. A block
        # beginning with a lowercase Ukrainian letter is a continued sentence,
        # not a new printed paragraph.
        if paragraphs and block[0].islower() and paragraphs[-1] not in BOOK_HEADINGS:
            paragraphs[-1] = f"{paragraphs[-1]} {block}"
        else:
            paragraphs.append(block)
    return paragraphs


def aligned_book_cues(caption_cues: list[dict[str, object]]) -> list[dict[str, object]]:
    """Map the punctuated book text onto caption times using shared word anchors."""
    book = BOOK.read_text(encoding="utf-8")
    book = book[book.index("ІНТРО"):]
    paragraphs = book_paragraphs(book)
    book_words = normalized_words("\n\n".join(paragraphs))

    caption_words: list[str] = []
    caption_times: list[float] = []
    for cue in caption_cues:
        words = normalized_words(str(cue["text"]))
        caption_words.extend(words)
        caption_times.extend([float(cue["start"])] * len(words))

    width = 6
    caption_grams: dict[tuple[str, ...], int] = {}
    repeated: set[tuple[str, ...]] = set()
    for index in range(len(caption_words) - width + 1):
        gram = tuple(caption_words[index:index + width])
        if gram in caption_grams:
            repeated.add(gram)
        else:
            caption_grams[gram] = index
    for gram in repeated:
        caption_grams.pop(gram, None)

    candidates = []
    for index in range(len(book_words) - width + 1):
        match = caption_grams.get(tuple(book_words[index:index + width]))
        if match is not None:
            candidates.append((index, match))

    # Longest increasing subsequence removes accidental repeated-text matches.
    tails: list[int] = []
    tail_rows: list[int] = []
    previous = [-1] * len(candidates)
    for row, (_, caption_index) in enumerate(candidates):
        slot = bisect.bisect_left(tails, caption_index)
        if slot == len(tails):
            tails.append(caption_index)
            tail_rows.append(row)
        else:
            tails[slot] = caption_index
            tail_rows[slot] = row
        if slot:
            previous[row] = tail_rows[slot - 1]
    row = tail_rows[-1]
    anchors = []
    while row >= 0:
        anchors.append(candidates[row])
        row = previous[row]
    anchors.reverse()
    book_anchor_positions = [item[0] for item in anchors]

    def time_for(book_word: int) -> float:
        slot = bisect.bisect_right(book_anchor_positions, book_word)
        if slot == 0:
            caption_word = anchors[0][1]
        elif slot == len(anchors):
            b0, c0 = anchors[-1]
            caption_word = c0 + book_word - b0
        else:
            b0, c0 = anchors[slot - 1]
            b1, c1 = anchors[slot]
            ratio = (book_word - b0) / (b1 - b0)
            caption_word = round(c0 + ratio * (c1 - c0))
        return caption_times[max(0, min(caption_word, len(caption_times) - 1))]

    items: list[dict[str, object]] = []
    word_cursor = 0
    for paragraph_index, paragraph in enumerate(paragraphs):
        heading = paragraph in BOOK_HEADINGS
        pieces = [paragraph] if heading else re.split(r"(?<=[.!?…\"»])\s+", paragraph)
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            count = len(normalized_words(piece))
            start = time_for(word_cursor)
            word_cursor += count
            items.append({
                "start": round(start, 3), "end": round(start, 3), "text": piece,
                "paragraph": paragraph_index, "heading": heading,
            })
    # Several sentences can begin inside one subtitle cue and therefore receive
    # the same timestamp. Keep them in one highlighted passage. Otherwise the
    # binary search selects only the final sentence while the narrator is still
    # reading the first one.
    merged: list[dict[str, object]] = []
    for item in items:
        if (
            merged
            and item["start"] == merged[-1]["start"]
            and not item["heading"]
            and not merged[-1]["heading"]
        ):
            merged[-1]["text"] = f'{merged[-1]["text"]} {item["text"]}'
            merged[-1]["paragraph"] = item["paragraph"]
        else:
            merged.append(item)
    for index, item in enumerate(merged):
        item["end"] = merged[index + 1]["start"] if index + 1 < len(merged) else caption_cues[-1]["end"]
    print(f"Aligned book formatting with {len(anchors):,} exact word anchors")
    return merged


def active_cue_index(cues: list[dict[str, object]], time: float) -> int:
    """Return the cue containing time, or -1 during unspoken gaps."""
    index = bisect.bisect_right([float(cue["start"]) for cue in cues], time) - 1
    if index < 0 or time >= float(cues[index]["end"]):
        return -1
    return index


def chapter_menu_options(chapters: list[tuple[float, str]]) -> str:
    return "".join(
        f'<button type="button" data-start="{int(start) if start.is_integer() else start}">{html.escape(title)}</button>'
        for start, title in chapters
    )


def write_reader(cues: list[dict[str, object]]) -> None:
    groups: list[str] = []
    current_paragraph = None
    parts: list[str] = []
    for i, cue in enumerate(cues):
        paragraph = cue.get("paragraph")
        if current_paragraph is not None and paragraph != current_paragraph:
            tag = "h2" if cues[i - 1].get("heading") else "p"
            groups.append(f"<{tag}>" + "\n".join(parts) + f"</{tag}>")
            parts = []
        parts.append(f'<span data-i="{i}">{html.escape(str(cue["text"]))}</span>')
        current_paragraph = paragraph
    if parts:
        tag = "h2" if cues[-1].get("heading") else "p"
        groups.append(f"<{tag}>" + "\n".join(parts) + f"</{tag}>")
    spans = "\n".join(groups)
    data = json.dumps(cues, ensure_ascii=False).replace("</", "<\\/")
    chapters = json.dumps(
        [{"start": start, "title": title} for start, title in CHAPTERS],
        ensure_ascii=False,
    ).replace("</", "<\\/")
    options = chapter_menu_options(CHAPTERS)
    page = f'''<!doctype html>
<html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{TITLE}</title><style>
:root {{
  color-scheme: light dark;
  --paper: #f2ead8;
  --ink: #282117;
  --mark: #f3c969;
  --mark-dark: #c49a45;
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
  color: #171614;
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
.chapter {{
  overflow: hidden;
  color: var(--accent);
  text-overflow: ellipsis;
  white-space: nowrap;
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
  min-width: 0;
}}
.chapter-picker {{
  position: relative;
  flex: 1 1 auto;
  min-width: 0;
}}
.chapter-picker summary {{
  min-height: 32px;
  padding: 0.42rem 2rem 0.42rem 0.65rem;
  overflow: hidden;
  border: 1px solid var(--control-border);
  border-radius: 6px;
  background: #24211c;
  color: #ebdcb9;
  cursor: pointer;
  list-style: none;
  text-overflow: ellipsis;
  white-space: nowrap;
}}
.chapter-picker summary::-webkit-details-marker {{ display: none }}
.chapter-picker summary::after {{
  content: '';
  position: absolute;
  right: 0.7rem;
  top: 0.72rem;
  width: 0.4rem;
  height: 0.4rem;
  border: solid currentColor;
  border-width: 1px 0 0 1px;
  transform: rotate(45deg);
}}
.chapter-menu {{
  position: absolute;
  right: 0;
  bottom: calc(100% + 0.5rem);
  left: 0;
  max-height: min(50vh, 22rem);
  overflow-y: auto;
  padding: 0.35rem;
  border: 1px solid var(--control-border);
  border-radius: 8px;
  background: #24211c;
  box-shadow: 0 12px 32px #0008;
}}
.chapter-menu button {{
  display: block;
  width: 100%;
  padding: 0.55rem 0.65rem;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: #ebdcb9;
  cursor: pointer;
  font: 13px/1.3 system-ui, sans-serif;
  text-align: left;
}}
.chapter-menu button:hover,
.chapter-menu button:focus-visible,
.chapter-menu button[aria-current="true"] {{
  background: #dca32622;
  color: var(--accent);
  outline: none;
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
  max-width: 100%;
  min-width: 0;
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
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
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
    <audio preload="metadata" src="{AUDIO}"></audio>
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
        <span class="chapter" id="chapter">Інтро</span>
        <span class="position" id="position">00:00 / 9:42:07</span>
      </div>
      <div class="reader-controls">
        <label class="auto-scroll-label">
          <input type="checkbox" id="autoscroll" checked> Автопрокрутка
        </label>
        <details class="chapter-picker" id="chapters">
          <summary aria-label="Перейти до розділу">{html.escape(CHAPTERS[0][1])}</summary>
          <div class="chapter-menu">{options}</div>
        </details>
        <select class="speed" id="speed" aria-label="Швидкість відтворення">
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
<main><h1>{TITLE}</h1><article id="text">{spans}</article></main>
<script>
const cues={data};
const chapters={chapters};
const audio=document.querySelector('audio');
const playPause=document.querySelector('#play-pause');
const skipBack=document.querySelector('#skip-back');
const skipForward=document.querySelector('#skip-forward');
const progressBar=document.querySelector('#progress');
const picker=document.querySelector('#chapters');
const pickerLabel=picker.querySelector('summary');
const speed=document.querySelector('#speed');
const autoscroll=document.querySelector('#autoscroll');
const chapterLabel=document.querySelector('#chapter');
const position=document.querySelector('#position');
const storageKey='dotsia-reader-position-v1';
const scrollKey='dotsia-reader-scroll-v1';
let active=-1,lastSaved=-1,isDragging=false;
const playIcon='<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';
const pauseIcon='<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>';

function clock(value){{
  const h=Math.floor(value/3600),m=Math.floor(value%3600/60),s=Math.floor(value%60);
  return h?`${{h}}:${{String(m).padStart(2,'0')}}:${{String(s).padStart(2,'0')}}`:`${{m}}:${{String(s).padStart(2,'0')}}`
}}

function currentChapter(t){{
  let found=chapters[0];
  for(const chapter of chapters){{
    if(chapter.start>t)break;
    found=chapter
  }}
  return found
}}

function save(force=false){{
  if(!force&&Math.abs(audio.currentTime-lastSaved)<5)return;
  lastSaved=audio.currentTime;
  localStorage.setItem(storageKey,String(lastSaved))
}}

function sync(forceScroll=false){{
  const t=audio.currentTime;
  const dur=audio.duration||34926.875;
  let lo=0,hi=cues.length-1,found=-1;
  while(lo<=hi){{
    const m=(lo+hi)>>1;
    if(cues[m].start<=t){{
      found=m;lo=m+1
    }}else hi=m-1
  }}
  if(found>=0&&t>=cues[found].end)found=-1;
  const chapter=currentChapter(t);
  chapterLabel.textContent=chapter.title;
  pickerLabel.textContent=chapter.title;
  picker.querySelectorAll('[data-start]').forEach(button=>button.setAttribute('aria-current',Number(button.dataset.start)===chapter.start?'true':'false'));
  position.textContent=`${{clock(t)}} / ${{clock(dur)}}`;
  if(!isDragging)progressBar.value=String((t/dur)*100);
  save();
  if(found===active){{
    if(forceScroll&&active>=0)document.querySelector('[data-i="' + active + '"]').scrollIntoView({{block:'center',behavior:'instant'}});
    return
  }}
  if(active>=0)document.querySelector('[data-i="' + active + '"]').classList.remove('active');
  active=found;
  if(active<0)return;
  const el=document.querySelector('[data-i="' + active + '"]');
  el.classList.add('active');
  if(forceScroll)el.scrollIntoView({{block:'center',behavior:'instant'}});
  else if(autoscroll.checked&&!audio.paused)el.scrollIntoView({{block:'center',behavior:'smooth'}})
}}

playPause.onclick=()=>{{
  if(audio.paused){{
    audio.play();
  }}else{{
    audio.pause();
  }}
}};
audio.onplay=()=>{{playPause.innerHTML=pauseIcon;playPause.setAttribute('aria-label','Pause')}};
audio.onpause=()=>{{playPause.innerHTML=playIcon;playPause.setAttribute('aria-label','Play')}};

skipBack.onclick=()=>{{
  audio.currentTime=Math.max(0,audio.currentTime-15);
  sync()
}};
skipForward.onclick=()=>{{
  audio.currentTime=Math.min(audio.duration||34926.875,audio.currentTime+15);
  sync()
}};

progressBar.oninput=()=>{{
  isDragging=true;
}};
progressBar.onchange=()=>{{
  const dur=audio.duration||34926.875;
  audio.currentTime=(Number(progressBar.value)/100)*dur;
  isDragging=false;
  sync()
}};

audio.addEventListener('loadedmetadata',()=>{{
  const saved=Number(localStorage.getItem(storageKey));
  if(Number.isFinite(saved)&&saved>0&&saved<(audio.duration||34926.875)-5)audio.currentTime=saved;
  sync()
}});
audio.addEventListener('timeupdate',sync);
audio.addEventListener('pause',()=>{{save(true)}});
audio.addEventListener('seeked',sync);
window.addEventListener('pagehide',()=>{{save(true)}});

picker.addEventListener('click',event=>{{
  const button=event.target.closest('[data-start]');
  if(!button)return;
  audio.currentTime=Number(button.dataset.start);
  sync(true);
  picker.open=false;
  audio.play()
}});
document.addEventListener('click',event=>{{
  if(picker.open&&!picker.contains(event.target))picker.open=false
}});
speed.addEventListener('change',()=>{{
  audio.playbackRate=Number(speed.value);
  localStorage.setItem('dotsia-reader-speed-v1',speed.value)
}});
const savedSpeed=localStorage.getItem('dotsia-reader-speed-v1');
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
sync();</script></body></html>'''
    (OUT / "index.html").write_text(page, encoding="utf-8")


def main() -> None:
    cues = formatted_subtitle_cues(read_cues(VTT))
    (OUT / "dotsia-timings.json").write_text(
        json.dumps(cues, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_reader(cues)
    print(f"Wrote {len(cues)} formatted subtitle cues to {OUT / 'index.html'}")


if __name__ == "__main__":
    main()
