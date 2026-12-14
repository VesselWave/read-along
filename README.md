# Read-along audiobooks

Python tools that turn literature into read-along audiobooks: a single HTML page plays the audio and highlights each sentence as it is read.

## Pipeline

1. **Text preparation**: extract text from Project Gutenberg, Wikisource, PDFs, EPUBs, or OCR'd page scans, then repair OCR errors, running heads, hyphenation, and verse/paragraph structure so the text reads cleanly aloud.
2. **Narration**, by one of:
   - local neural text-to-speech: [Qwen3-TTS](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) voice cloning for English, StyleTTS2 for Ukrainian; long passages are split and re-rendered when TTS loops;
   - an existing public-domain recording (LibriVox).
3. **Alignment**: map the punctuated book text onto Whisper word timestamps or caption cues, so every sentence has a start and end time.
4. **Reader**: write a self-contained HTML reader with chapter navigation that follows the audio.

## Contents

| Directory | Work | Status |
|---|---|---|
| `iliad/` | Homer, *Iliad*, Samuel Butler translation; LibriVox audio read by Peter Dann | Public domain text and audio; see [`iliad/SOURCES.md`](iliad/SOURCES.md) |
| `marie-de-france/` | *Lays* of Marie de France, Eugene Mason translation (1911) | Public domain (Project Gutenberg) |
| `mesca-ulad/` | *Mesca Ulad*, William M. Hennessy translation (1889) | Public domain |
| `volsungs/` | *Völsunga saga*, Magnússon and Morris translation (1888) | Public domain (Wikisource) |
| `da-derga/` | *The Destruction of Dá Derga's Hostel*, Whitley Stokes translation | Public domain text |
| `gilgamesh/`, `sundiata/`, `dotsia/`, `dim-nad-kruchoiu/`, `popol-vuh/` | Modern translations and novels | **Code only.** Book text, scans, audio, and generated readers are under copyright (or unverified) and are not in this repository. Supply your own lawfully obtained copy to run these pipelines. |

Generated audio (`*.mp3`, `*.wav`, `*.opus`) is never committed.

## Running

Each directory has its own script, for example:

```bash
python3 iliad/make_read_along.py
python3 -m unittest iliad/test_make_read_along.py
```

TTS rendering needs a CUDA GPU and the `qwen_tts` package; alignment needs Whisper word-timestamp JSON (see `iliad/README.md`).
