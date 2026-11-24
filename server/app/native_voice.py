"""Native neural voices (Microsoft edge-tts) used by the "native" voice engine."""
from __future__ import annotations

VOICE_ENGINES = ("native", "indicf5")
BASE_VOICES = ("auto", "male", "female")

# Target language -> edge-tts voice per gender. Languages missing here use IndicF5.
NATIVE_VOICES: dict[str, dict[str, str]] = {
    "telugu": {"male": "te-IN-MohanNeural", "female": "te-IN-ShrutiNeural"},
    "hindi": {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"},
    "tamil": {"male": "ta-IN-ValluvarNeural", "female": "ta-IN-PallaviNeural"},
    "kannada": {"male": "kn-IN-GaganNeural", "female": "kn-IN-SapnaNeural"},
    "malayalam": {"male": "ml-IN-MidhunNeural", "female": "ml-IN-SobhanaNeural"},
    "marathi": {"male": "mr-IN-ManoharNeural", "female": "mr-IN-AarohiNeural"},
    "bengali": {"male": "bn-IN-BashkarNeural", "female": "bn-IN-TanishaaNeural"},
    "gujarati": {"male": "gu-IN-NiranjanNeural", "female": "gu-IN-DhwaniNeural"},
}

# Native voices speak Indic text at roughly this many characters (spaces excluded)
# per second at their default rate; measured 12.5-15 on edge-tts Telugu lines.
NATIVE_CHARS_PER_SECOND = 13.0
# A line that would need more than this speed-up is shortened before it is voiced:
# rushed speech sounds worse than a slightly shorter translation.
NATIVE_PRESHORTEN_SPEEDUP = 1.2


def native_voices(language: str) -> dict[str, str] | None:
    return NATIVE_VOICES.get(language.strip().lower())


def engine_for(requested: str | None, language: str) -> str:
    """The engine a job actually uses: native only where a native voice exists."""
    engine = (requested or "native").strip().lower()
    if engine == "native" and native_voices(language) is None:
        return "indicf5"
    return engine if engine in VOICE_ENGINES else "indicf5"


def estimated_native_seconds(text: str) -> float:
    return len("".join(text.split())) / NATIVE_CHARS_PER_SECOND
