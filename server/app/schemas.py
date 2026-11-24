from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TranslationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    dialogue: str = Field(min_length=1, max_length=20_000)


class TranslationResponse(BaseModel):
    translated_dialogue: str


class TranscriptionSegment(BaseModel):
    start: float
    end: float
    text: str


class TranscriptionResponse(BaseModel):
    language: str
    language_probability: float
    segments: list[TranscriptionSegment]


class DubbingSegment(BaseModel):
    start: float
    end: float
    original_text: str
    translated_text: str


class DubbingTranslationResponse(BaseModel):
    source_language: str
    target_language: str
    segments: list[DubbingSegment]


class SpeechSynthesisResponse(BaseModel):
    filename: str
    sample_rate: int


class DubbingJobResponse(BaseModel):
    job_id: str
    status: str
    stage: str
    progress: int
    source_language: str | None = None
    target_language: str
    segments: list[dict[str, object]] = []
    error: str | None = None
    warnings: list[str] = []
    diarization_used: bool = False
    speaker_registry: list[dict[str, object]] = []
    download_url: str | None = None
    metrics: dict[str, object] = Field(default_factory=dict)
    enable_visual_lipsync: bool = False
    created_at: float | None = None
    updated_at: float | None = None
    video_name: str | None = None
    require_review: bool = False
    voice_overrides: dict[str, str] = Field(default_factory=dict)
    # "native" (native voice + conversion) or "indicf5" (direct clone).
    voice_engine: str = "indicf5"
    queue_position: int = 0
    version: int = 0
    subtitles_url: str | None = None


class DubbingJobSummary(BaseModel):
    job_id: str
    status: str
    stage: str
    progress: int
    video_name: str | None = None
    source_language: str | None = None
    target_language: str
    created_at: float | None = None
    updated_at: float | None = None
    segments_count: int = 0
    speakers_count: int = 0
    enable_visual_lipsync: bool = False


class SegmentEdit(BaseModel):
    id: int
    translated_text: str | None = Field(default=None, max_length=2000)
    speaker_id: str | None = Field(default=None, max_length=64)


class SegmentEditRequest(BaseModel):
    segments: list[SegmentEdit] = Field(min_length=1, max_length=2000)


class VoiceOverrideRequest(BaseModel):
    # speaker_id -> saved voice_id, or null to use the voice found in the video
    voices: dict[str, str | None]


class BaseVoiceRequest(BaseModel):
    # speaker_id -> "auto" (by pitch), "male" or "female" native voice
    voices: dict[str, Literal["auto", "male", "female"]]


class RegenerateRequest(BaseModel):
    # Omit to regenerate every line edited since the last render.
    segment_ids: list[int] | None = Field(default=None, max_length=2000)


class SaveVoiceRequest(BaseModel):
    job_id: str = Field(min_length=1, max_length=64)
    speaker_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=60)


class GlossaryEntry(BaseModel):
    source: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=120)
    language: str = Field(default="Telugu", max_length=40)


class GlossaryRequest(BaseModel):
    entries: list[GlossaryEntry] = Field(max_length=500)
