"""Judge how clearly a generated line says its intended text.

IndicF5 output varies a lot between takes of the same line: one take is clear, the
next is babble, silence, or speech that slides back into the reference speaker's
language. Each take is transcribed back with Whisper and compared with the text it
should say, so the job can keep the clearest take instead of the first one.

Whisper is a rough judge for Indian languages (it misspells, and sometimes answers
in a sibling script such as Devanagari for Telugu), so scores are only used to rank
takes of the same line and to catch clear failures, never as an exact measure.
"""
from __future__ import annotations

import difflib
import logging
import unicodedata
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Whisper language codes for the studio's target languages.
LANGUAGE_CODES = {
    "telugu": "te", "hindi": "hi", "tamil": "ta", "kannada": "kn", "malayalam": "ml",
    "marathi": "mr", "bengali": "bn", "gujarati": "gu", "odia": "or", "punjabi": "pa",
    "assamese": "as",
}

# Unicode blocks of the main Indic scripts. They share one layout, so a letter's
# offset inside its block names the same sound in every script.
_INDIC_FIRST, _INDIC_LAST, _BLOCK = 0x0900, 0x0D7F, 0x80

_TERMINAL_PUNCTUATION = ".!?।॥"


def _block_base(text: str) -> int | None:
    """Start of the Indic block most of `text`'s letters are in."""
    counts: dict[int, int] = {}
    for ch in text:
        code = ord(ch)
        if _INDIC_FIRST <= code <= _INDIC_LAST:
            base = code - (code - _INDIC_FIRST) % _BLOCK
            counts[base] = counts.get(base, 0) + 1
    return max(counts, key=counts.get) if counts else None


def normalize(text: str, target_base: int | None) -> str:
    """Letters and vowel signs only, with any Indic script mapped onto the target's."""
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if target_base is not None and _INDIC_FIRST <= code <= _INDIC_LAST:
            ch = chr(target_base + (code - _INDIC_FIRST) % _BLOCK)
        if unicodedata.category(ch)[0] in "LM":
            out.append(ch.lower())
    return "".join(out)


def similarity(expected: str, heard: str) -> float:
    """0..1: how much of the intended text is recognisable in what Whisper heard."""
    base = _block_base(expected)
    a, b = normalize(expected, base), normalize(heard, base)
    if not a:
        return 1.0
    if not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def with_terminal_punctuation(text: str) -> str:
    """End the line with a full stop; F5 tends to tack on babble after an open ending."""
    stripped = text.rstrip()
    if stripped and stripped[-1] not in _TERMINAL_PUNCTUATION:
        return stripped + "."
    return stripped


class TakeChecker:
    """Scores takes with the job's Whisper model."""

    def __init__(self, transcription_service: Any) -> None:
        self.transcription_service = transcription_service

    def score(self, audio_path: Path, expected: str, target_language: str) -> tuple[float | None, str]:
        """(score, heard text). Score is None when the check itself could not run."""
        code = LANGUAGE_CODES.get(target_language.strip().lower())
        try:
            heard = self.transcription_service.transcribe_text(audio_path, code)
        except Exception as exc:  # a broken judge must never fail the dub
            logger.warning("Speech check of %s failed: %s", audio_path.name, exc)
            return None, ""
        return round(similarity(expected, heard), 3), heard
