#!/usr/bin/env python3
"""Restore EPUB paragraph, heading, and verse structure without touching audio timing."""

from __future__ import annotations

import html
import importlib.util
import json
import re
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).parent
OUTPUT = ROOT / "output" / "book"
INDEX = OUTPUT / "index.html"
TIMINGS = OUTPUT / "dim-nad-krucheiu-timings.json"
EPUB = ROOT / "source.epub"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prepare = load_module("dim_prepare_epub", ROOT / "prepare_epub.py")
audiobook = load_module("dim_make_audiobook", ROOT / "make_audiobook.py")


def main() -> None:
    from bs4 import BeautifulSoup

    cues = json.loads(TIMINGS.read_text())
    cue_index = 0

    def consume(text: str, chapter: int, display: str | None = None) -> str:
        nonlocal cue_index
        chunks = audiobook.split_text(text)
        if display is not None and len(chunks) != 1:
            raise RuntimeError(f"Display override requires one cue: {text!r}")
        rendered: list[str] = []
        for chunk in chunks:
            if cue_index >= len(cues):
                raise RuntimeError(f"Extra source text after cue {cue_index}: {chunk!r}")
            cue = cues[cue_index]
            if cue["text"] != chunk or cue["chapter"] != chapter:
                raise RuntimeError(
                    f"Cue mismatch at {cue_index}: expected {chunk!r} chapter {chapter}, "
                    f"found {cue['text']!r} chapter {cue['chapter']}"
                )
            shown = display if display is not None else chunk
            rendered.append(
                f'<span class="cue" id="line-{cue_index}" data-i="{cue_index}">'
                f'{html.escape(shown)}</span>'
            )
            cue_index += 1
        return " ".join(rendered)

    sections: list[str] = []
    with TemporaryDirectory() as temporary:
        unpacked = Path(temporary)
        with zipfile.ZipFile(EPUB) as archive:
            archive.extractall(unpacked)
        paths = sorted((unpacked / "OEBPS" / "Text").glob("Section*.xhtml"))
        for chapter, path in enumerate(paths):
            soup = BeautifulSoup(path.read_text(), "html.parser")
            parts = [f'<section class="chapter" data-chapter="{chapter}">']
            title_node = soup.find(["h1", "h2", "h3"])
            title = prepare.clean(title_node.get_text(" ", strip=True))
            parts.append(f'<h2 class="chapter-heading">{consume(title, chapter)}</h2>')

            for node in soup.body.find_all(recursive=False):
                if node is title_node or node.name not in {"p", "h4", "div"}:
                    continue
                if node.name == "div" and "text-verse" in (node.get("class") or []):
                    stanzas: list[str] = []
                    for stanza in node.find_all("p", recursive=False):
                        for br in stanza.find_all("br"):
                            br.replace_with("\n")
                        text = prepare.clean(stanza.get_text("", strip=False))
                        lines = [line for line in text.splitlines() if line.strip()]
                        stanzas.append(
                            '<p class="stanza">' + "<br>\n".join(consume(line, chapter) for line in lines) + "</p>"
                        )
                    parts.append('<div class="verse">' + "\n".join(stanzas) + "</div>")
                    continue
                if node.name == "div":
                    continue
                for br in node.find_all("br"):
                    br.replace_with("\n")
                text = prepare.clean(node.get_text("", strip=False))
                if not text:
                    continue
                if re.fullmatch(r"(?:\*\s*){3,}", text):
                    parts.append('<p class="scene-break" aria-hidden="true">* * *</p>')
                elif node.name == "p" and node.get("class") == ["center"] and re.fullmatch(r"\d+", text):
                    parts.append(
                        f'<h3 class="part-marker">{consume(f"Частина {text}", chapter, display=text)}</h3>'
                    )
                elif node.name == "h4":
                    parts.append(f'<h4>{consume(text, chapter)}</h4>')
                else:
                    source_classes = set(node.get("class") or [])
                    classes = ["prose"]
                    for source, target in {
                        "no-indent": "no-indent",
                        "center": "center-text",
                        "right": "right-text",
                        "italic": "italic",
                    }.items():
                        if source in source_classes:
                            classes.append(target)
                    parts.append(f'<p class="{" ".join(classes)}">{consume(text, chapter)}</p>')
            parts.append("</section>")
            sections.append("\n".join(parts))

    if cue_index != len(cues):
        raise RuntimeError(f"Only consumed {cue_index} of {len(cues)} cues")

    page = INDEX.read_text().replace('<html lang="en">', '<html lang="uk">', 1)
    # Remove the unmarked first-generation style block if present. Later runs
    # replace the bounded block below instead of accumulating CSS.
    marker = page.find("/* EPUB_FORMAT_START */")
    legacy = page.find("/* EPUB-faithful book structure */")
    if marker >= 0 and 0 <= legacy < marker:
        page = page[:legacy] + page[marker:]
    article_start = page.index('<article id="text">') + len('<article id="text">')
    article_end = page.index("</article>", article_start)
    page = page[:article_start] + "\n" + "\n".join(sections) + "\n" + page[article_end:]
    page = page.replace("document.querySelectorAll('#text span')", "document.querySelectorAll('#text .cue')")

    styles = r"""
/* EPUB_FORMAT_START */
/* EPUB-faithful book structure */
main {
  width: min(46rem, 100%);
  padding: clamp(2.5rem, 7vw, 5rem) clamp(1.25rem, 7vw, 4.75rem) 12rem;
}
main > h1 {
  margin: 0 0 clamp(5rem, 14vw, 9rem);
  font: 700 clamp(2.5rem, 8vw, 4.8rem)/1.05 Arial, Verdana, sans-serif;
  text-align: center;
  text-wrap: balance;
}
.chapter + .chapter { margin-top: clamp(7rem, 18vw, 11rem); }
#text .chapter-heading {
  margin: 0 0 3.5rem;
  font: 700 clamp(1.65rem, 5vw, 2.2rem)/1.2 Arial, Verdana, sans-serif;
  text-align: center;
  text-wrap: balance;
}
#text .part-marker {
  margin: 3.5rem 0 1.5rem;
  font: 700 1.05rem/1.3 Arial, Verdana, sans-serif;
  text-align: center;
}
.prose {
  margin: 0;
  font: 1em/1.65 Georgia, "Times New Roman", serif;
  text-align: justify;
  text-indent: 1.5em;
  hyphens: auto;
  hanging-punctuation: first last;
}
#text .chapter-heading + .part-marker { margin-top: 0; }
.no-indent { text-indent: 0; }
.center-text { margin: 1rem; text-align: center; text-indent: 0; }
.right-text { text-align: right; }
.italic { font-style: italic; }
.verse {
  margin: 1.35rem 0 1.35rem clamp(1.25rem, 8vw, 3.5rem);
  font-size: .9em;
  line-height: 1.45;
}
.stanza { margin: 0; }
.stanza + .stanza { margin-top: .8rem; }
.scene-break {
  margin: 2rem 0;
  text-align: center;
  letter-spacing: .45em;
  text-indent: .45em;
}
#text .cue { border-radius: .12em; }
#text .cue::after { content: none; }
.prose .cue + .cue::before,
.chapter-heading .cue + .cue::before,
.part-marker .cue + .cue::before { content: " "; }
::selection { background: #dca32666; color: inherit; }
@media (max-width: 640px) {
  body { font-size: 18px; line-height: 1.62; }
  main { padding-bottom: 13rem; }
  .prose { text-align: left; hyphens: none; }
  .chapter + .chapter { margin-top: 6rem; }
  .verse { margin-left: .75rem; overflow-wrap: anywhere; }
}
/* EPUB_FORMAT_END */
"""
    if "/* EPUB_FORMAT_START */" in page:
        page = re.sub(
            r"/\* EPUB_FORMAT_START \*/.*?/\* EPUB_FORMAT_END \*/",
            styles.strip(),
            page,
            count=1,
            flags=re.S,
        )
    else:
        page = page.replace("</style>", styles + "\n</style>", 1)
    INDEX.write_text(page)
    print(f"Formatted {len(cues)} cues across {len(sections)} chapters in {INDEX}")


if __name__ == "__main__":
    main()
