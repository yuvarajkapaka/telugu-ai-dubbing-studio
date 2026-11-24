import unittest

from app.native_voice import engine_for, estimated_native_seconds, native_voices
from app.native_voice_worker import MAX_RATE_PERCENT, fit_rate


class EngineChoiceTests(unittest.TestCase):
    def test_languages_without_a_native_voice_use_indicf5(self):
        self.assertEqual(engine_for("native", "Telugu"), "native")
        self.assertEqual(engine_for("native", "Odia"), "indicf5")
        self.assertEqual(engine_for("indicf5", "Telugu"), "indicf5")
        self.assertEqual(engine_for(None, "hindi"), "native")
        self.assertEqual(engine_for("bogus", "Telugu"), "indicf5")

    def test_voice_table(self):
        self.assertEqual(native_voices("Telugu"), {"male": "te-IN-MohanNeural", "female": "te-IN-ShrutiNeural"})
        self.assertIsNone(native_voices("Punjabi"))

    def test_estimate_ignores_spaces(self):
        self.assertAlmostEqual(estimated_native_seconds("ab cd"), estimated_native_seconds("abcd"))


class FitRateTests(unittest.TestCase):
    def test_line_that_fits_keeps_natural_rate(self):
        self.assertEqual(fit_rate(5.6, 7.2), 0)
        self.assertEqual(fit_rate(5.0, None), 0)

    def test_long_line_is_sped_up_enough(self):
        rate = fit_rate(6.0, 5.0)
        self.assertGreater(rate, 0)
        self.assertLessEqual(6.0 / (1 + rate / 100), 5.0)

    def test_rate_is_capped(self):
        self.assertEqual(fit_rate(20.0, 5.0), MAX_RATE_PERCENT)


if __name__ == "__main__":
    unittest.main()
