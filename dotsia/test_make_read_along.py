#!/usr/bin/env python3
"""Regression checks for Dotsia's book-formatted timed reader."""

from __future__ import annotations

import unittest

import make_read_along as reader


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
