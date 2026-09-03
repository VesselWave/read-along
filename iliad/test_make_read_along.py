import unittest
from pathlib import Path

from make_read_along import (
    BOOKS,
    align_text_to_words,
    chapter_start,
    extract_books,
    make_book_cues,
    prepend_intro_cues,
    selected_book_numbers,
)


class IliadReadAlongTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (Path(__file__).parent / "source-public-domain-samuel-butler.txt").read_text()

    def test_extracts_all_twenty_four_books_without_gutenberg_footer(self):
        books = extract_books(self.source)

        self.assertEqual(list(books), list(range(1, 25)))
        self.assertTrue(books[1].startswith("The quarrel between Agamemnon and Achilles"))
        self.assertIn("Thus did they fight about the ship of Protesilaus", books[16])
        self.assertNotIn("END OF THE PROJECT GUTENBERG", books[24])

    def test_initial_release_selects_only_books_one_and_sixteen(self):
        self.assertEqual(selected_book_numbers(BOOKS), [1, 16])

    def test_chapter_starts_at_first_spoken_cue(self):
        self.assertEqual(chapter_start([{"start": 0.53}], 100.0), 100.53)

    def test_prepends_spoken_recording_introduction(self):
        body = [{"start": 13.4, "end": 20.0, "text": "Fire being now thrown...", "paragraph": 0}]
        intro = [(0.5, 5.5, "Section 16 of The Iliad by Homer."), (6.8, 12.0, "This LibriVox recording...")]

        cues = prepend_intro_cues(body, intro)

        self.assertEqual(cues[0]["text"], "Section 16 of The Iliad by Homer.")
        self.assertEqual(cues[1]["end"], 12.0)
        self.assertEqual(cues[2], body[0])

    def test_cues_cover_audio_in_text_order(self):
        cues = make_book_cues("First sentence. Second sentence is longer.", 40.0, 5.0)

        self.assertEqual([cue["text"] for cue in cues], ["First sentence.", "Second sentence is longer."])
        self.assertEqual(cues[0]["start"], 5.0)
        self.assertEqual(cues[-1]["end"], 40.0)
        self.assertLess(cues[0]["start"], cues[1]["start"])

    def test_aligns_book_sentences_to_transcribed_word_times(self):
        words = [
            {"word": "First", "start": 7.0}, {"word": "sentence", "start": 7.5},
            {"word": "Second", "start": 11.0}, {"word": "sentence", "start": 11.5},
        ]

        cues = align_text_to_words("First sentence. Second sentence.", words, 15.0)

        self.assertEqual([cue["start"] for cue in cues], [7.0, 11.0])
        self.assertEqual(cues[-1]["end"], 15.0)


if __name__ == "__main__":
    unittest.main()
