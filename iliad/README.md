# Iliad read-along

The first release contains Books 1 and 16. Books 22 through 24 are the next planned batch.

`make_read_along.py` reuses the Dotsia reader template. It extracts the selected books from the Gutenberg text, maps their sentences to Whisper word timestamps, joins the matching LibriVox tracks, and writes the reader to `output/index.html`.

Run:

```bash
python3 iliad/make_read_along.py
```

To add a finished book, add its number to `BOOKS` and provide `transcripts/book-NN-words.json`. The matching audio file must already exist under `audio/`.
