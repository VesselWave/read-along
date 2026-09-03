#!/usr/bin/env python3
"""Regression checks for Dotsia's book-formatted timed reader."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import make_read_along as reader


class ReaderCueTests(unittest.TestCase):
    def test_chapter_menu_uses_buttons_for_reliable_upward_popover(self):
        markup = reader.chapter_menu_options([(0.0, "Book 1"), (20.0, "Book 16")])
        self.assertIn('data-start="0"', markup)
        self.assertIn('data-start="20"', markup)
        self.assertNotIn("<option", markup)

    def test_chapter_selection_forces_immediate_scroll_sync(self):
        original_out = reader.OUT
        try:
            with tempfile.TemporaryDirectory() as directory:
                reader.OUT = Path(directory)
                reader.write_reader([
                    {"start": 0.0, "end": 10.0, "text": "First", "paragraph": 0},
                    {"start": 10.0, "end": 20.0, "text": "Second", "paragraph": 1},
                ])
                page = (reader.OUT / "index.html").read_text()
            seek_handler = page[page.index("picker.addEventListener('click'"):]
            self.assertLess(seek_handler.index("audio.currentTime="), seek_handler.index("sync(true)"))
        finally:
            reader.OUT = original_out

    def test_has_no_active_cue_before_first_passage(self):
        cues = [{"start": 5.0, "end": 10.0}, {"start": 12.0, "end": 15.0}]
        self.assertEqual(reader.active_cue_index(cues, 0.0), -1)

    def test_has_no_active_cue_between_passages(self):
        cues = [{"start": 5.0, "end": 10.0}, {"start": 12.0, "end": 15.0}]
        self.assertEqual(reader.active_cue_index(cues, 11.0), -1)

    def test_selects_cue_only_inside_its_interval(self):
        cues = [{"start": 5.0, "end": 10.0}, {"start": 12.0, "end": 15.0}]
        self.assertEqual(reader.active_cue_index(cues, 12.5), 1)
        self.assertEqual(reader.active_cue_index(cues, 16.0), -1)


class BookFormattingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        book = reader.BOOK.read_text(encoding="utf-8")
        cls.book = book[book.index("ІНТРО"):]
        cls.paragraphs = reader.book_paragraphs(cls.book)
        cls.items = reader.aligned_book_cues(reader.read_cues(reader.VTT))

    def test_merges_a_page_boundary_continuation(self) -> None:
        expected = (
            "Спалити телефон -- це була дуже, дуже погана ідея. Ніколи так не робіть. "
            "Я мала би звикнути: з кожним пробудженням це місто повертається до мене "
            "новими, незвіданими гранями."
        )
        self.assertTrue(any(paragraph.startswith(expected) for paragraph in self.paragraphs))

    def test_uses_only_real_book_headings(self) -> None:
        headings = {item["text"] for item in self.items if item["heading"]}
        self.assertTrue(headings)
        self.assertTrue(headings <= reader.BOOK_HEADINGS)
        self.assertNotIn("МІ", headings)
        self.assertNotIn("ХМ", headings)

    def test_passages_stay_monotonic(self) -> None:
        for current, following in zip(self.items, self.items[1:]):
            self.assertLessEqual(current["start"], following["start"])
            self.assertEqual(current["end"], following["start"])

    def test_chapter_seven_highlight_matches_one_audio_cue(self) -> None:
        passage = next(item for item in self.items if item["text"].startswith("Спалити телефон"))
        self.assertEqual(passage["start"], 14575.68)
        self.assertEqual(passage["end"], 14589.42)
        self.assertTrue(passage["text"].endswith("незвіданими гранями."))


if __name__ == "__main__":
    unittest.main()
