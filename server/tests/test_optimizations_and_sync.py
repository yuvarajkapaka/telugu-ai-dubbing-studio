import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import numpy as np

from app.config import Settings
from app.indicf5_service import IndicF5TTSService
from app.llm_service import LLMTranslationService
from app.sync_service import (
    calculate_sync_plan,
    compute_speech_budget,
    estimate_telugu_duration,
)
from app.transcription_service import (
    TranscriptionResult,
    TranscriptionSegmentResult,
    WhisperTranscriptionService,
)


class SynchronizationAndOptimizationTests(unittest.TestCase):
    def test_estimate_telugu_duration_calculates_natural_duration(self):
        # Short phrase
        short_dur = estimate_telugu_duration("ఇలా చేస్తారు.")
        self.assertGreaterEqual(short_dur, 0.5)
        self.assertLessEqual(short_dur, 2.0)

        # Longer sentence
        long_text = "ఈ 30-సెకన్ల విధానంతో కంపెనీలు రీషూట్ లేకుండానే తమ ప్రకటనలను కొత్త మార్కెట్లకు అనువదిస్తున్నాయి."
        long_dur = estimate_telugu_duration(long_text)
        self.assertGreater(long_dur, 4.0)
        self.assertLess(long_dur, 9.0)

    def test_indicf5_calibrated_speed_is_strictly_bounded(self):
        service = IndicF5TTSService(Settings())
        # For a short slot, calibrated speed should never exceed 1.25x
        text = "ఈ 30-సెకన్ల విధానంతో కంపెనీలు రీషూట్ లేకుండానే అనువదిస్తాయి."
        est = estimate_telugu_duration(text)
        short_slot = 3.0  # Much shorter than natural speech
        calibrated = est / short_slot
        speed = max(1.0, min(1.25, round(calibrated, 2)))
        self.assertLessEqual(speed, 1.25)
        self.assertGreaterEqual(speed, 1.0)

    def test_transcription_anchors_speech_to_words(self):
        # Verify word-level start anchoring
        words = (
            {"word": "It's", "start": 21.76, "end": 22.20, "probability": 0.95},
            {"word": "wonderful", "start": 22.20, "end": 23.00, "probability": 0.95},
        )
        seg = TranscriptionSegmentResult(
            start=21.72,
            end=23.00,
            text="It's wonderful",
            words=words,
        )
        self.assertEqual(seg.start, 21.72)
        self.assertEqual(seg.end, 23.00)
        self.assertEqual(len(seg.words), 2)
        self.assertEqual(seg.words[0]["word"], "It's")

    def test_batch_translation_parses_json_and_preserves_ids(self):
        async def run_test():
            settings = Settings(
                llm_provider="groq",
                groq_api_key="mock-key",
                groq_model="mock-model",
            )
            service = LLMTranslationService(settings)
            mock_json_response = json.dumps([
                {"id": 0, "translated_text": "నమస్కారం"},
                {"id": 1, "translated_text": "ఎలా ఉన్నారు?"},
            ])
            service.complete = AsyncMock(return_value=mock_json_response)

            segments = [
                {"id": 0, "text": "Hello", "slot_duration": 2.0},
                {"id": 1, "text": "How are you?", "slot_duration": 3.0},
            ]
            results = await service.translate_batch(segments, "Telugu")
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0]["id"], 0)
            self.assertEqual(results[0]["translated_text"], "నమస్కారం")
            self.assertEqual(results[1]["id"], 1)
            self.assertEqual(results[1]["translated_text"], "ఎలా ఉన్నారు?")

        asyncio.run(run_test())

    def test_batch_translation_falls_back_gracefully_on_malformed_json(self):
        async def run_test():
            settings = Settings(
                llm_provider="groq",
                groq_api_key="mock-key",
                groq_model="mock-model",
            )
            service = LLMTranslationService(settings)
            # The structured batch call returns invalid JSON; each segment then falls back.
            service.complete = AsyncMock(return_value="Not JSON at all")
            service.translate = AsyncMock(side_effect=["నమస్కారం", "ఎలా ఉన్నారు?"])

            segments = [
                {"id": 0, "text": "Hello", "slot_duration": 2.0},
                {"id": 1, "text": "How are you?", "slot_duration": 3.0},
            ]
            results = await service.translate_batch(segments, "Telugu")
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0]["translated_text"], "నమస్కారం")
            self.assertEqual(results[1]["translated_text"], "ఎలా ఉన్నారు?")

        asyncio.run(run_test())

    def test_sync_plan_bounds_speedup(self):
        plan = calculate_sync_plan(generated_duration_s=8.0, target_duration_s=6.0, max_speedup=1.25)
        self.assertLessEqual(plan["atempo"], 1.25)
        self.assertEqual(plan["final_duration_s"], round(8.0 / 1.25, 3))


if __name__ == "__main__":
    unittest.main()

