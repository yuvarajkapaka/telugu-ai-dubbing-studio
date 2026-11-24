import unittest
from pathlib import Path
from unittest.mock import Mock

from app.take_check import TakeChecker, similarity, with_terminal_punctuation


class SimilarityTests(unittest.TestCase):
    def test_identical_text_scores_one(self):
        self.assertEqual(similarity("నాచురల్ లిప్ సింక్ వేసి.", "నాచురల్ లిప్ సింక్ వేసి"), 1.0)

    def test_sibling_script_counts_as_the_same_sounds(self):
        # Whisper sometimes answers a Telugu clip in Devanagari.
        self.assertGreater(similarity("నాచురల్ లిప్ సింక్ వేసి", "नाचुरल लिप् सिंक् वेसि"), 0.9)

    def test_babble_and_silence_score_low(self):
        expected = "గెక్కో డబ్‌తో వీడియోలు బల్క్ అప్‌లోడ్ చేసి"
        self.assertEqual(similarity(expected, ""), 0.0)
        self.assertLess(similarity(expected, "পারিল পারিল পারিল"), 0.3)
        self.assertLess(similarity(expected, "this 30 sec workflow is not only about progress"), 0.2)

    def test_partly_heard_line_scores_between(self):
        score = similarity("గెక్కో డబ్‌తో వీడియోలు బల్క్ అప్‌లోడ్ చేసి", "వీడియోలు బల్క్ అపలోడ్")
        self.assertTrue(0.3 < score < 0.9, score)


class PunctuationTests(unittest.TestCase):
    def test_adds_full_stop_only_when_missing(self):
        self.assertEqual(with_terminal_punctuation("నాచురల్ లిప్ సింక్ వేసి "), "నాచురల్ లిప్ సింక్ వేసి.")
        self.assertEqual(with_terminal_punctuation("సరే!"), "సరే!")
        self.assertEqual(with_terminal_punctuation("नमस्ते।"), "नमस्ते।")


class CheckerTests(unittest.TestCase):
    def test_passes_whisper_language_code(self):
        transcriber = Mock()
        transcriber.transcribe_text.return_value = "నాచురల్ లిప్ సింక్ వేసి"
        score, heard = TakeChecker(transcriber).score(Path("take.wav"), "నాచురల్ లిప్ సింక్ వేసి", "Telugu")
        transcriber.transcribe_text.assert_called_once_with(Path("take.wav"), "te")
        self.assertEqual(score, 1.0)
        self.assertEqual(heard, "నాచురల్ లిప్ సింక్ వేసి")

    def test_judge_failure_returns_no_score(self):
        transcriber = Mock()
        transcriber.transcribe_text.side_effect = RuntimeError("cuda gone")
        self.assertEqual(TakeChecker(transcriber).score(Path("t.wav"), "x", "Telugu"), (None, ""))


if __name__ == "__main__":
    unittest.main()
