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
