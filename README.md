# Telugu AI Dubbing Studio

React/Vite frontend and FastAPI backend for Telugu AI dubbing workflows.
Transcription and per-segment translation are available through backend
endpoints. Voice generation, authentication, persistence, and full media
orchestration remain out of scope for this phase.

## Prerequisites

- Node.js 20+
- Python 3.11+

## Frontend

```powershell
cd client
npm install
npm run dev
```

The Vite development server runs at `http://localhost:5173`.

To create a production build:

```powershell
cd client
npm run build
```

## Backend

Create and activate a virtual environment, then install the backend
dependencies:

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API runs at `http://localhost:8000`. The available endpoints are `GET /`,
`GET /api/health`, `POST /api/translation/translate`, and
`POST /api/transcription/transcribe`.

## IndicF5 speech sample

IndicF5 runs in the separate `server\.venv-indicf5` environment and uses the
documented `AutoModel.from_pretrained` API. The backend loads it lazily when
speech generation is requested. It accepts one Telugu sentence, a reference
audio clip, and the exact text spoken in that clip:

```powershell
curl.exe -X POST http://localhost:8000/api/speech/synthesize `
  -F "text=నమస్కారం, ఎలా ఉన్నారు?" `
  -F "reference_transcript=Reference clip transcript" `
  -F "reference_audio=@C:\path\to\reference.wav" `
  --output generated.wav
```

Create the isolated environment and install the official package with:

```powershell
py -3.10 -m venv server\.venv-indicf5
server\.venv-indicf5\Scripts\python.exe -m pip install -r server\requirements-indicf5.txt
```

The existing `server\.venv` is not used for IndicF5 and is not modified.
Model weights are read from the configured Hugging Face cache; they are not
downloaded by the application automatically.

To transcribe an audio file through the backend:

```powershell
curl.exe -X POST http://localhost:8000/api/transcription/transcribe `
  -F "file=@C:\path\to\audio.wav"
```

The transcription endpoint accepts WAV, MP3, M4A, and FLAC uploads. It uses
Faster-Whisper's `small` model on CPU with `int8` computation and removes the
temporary upload after processing.

To transcribe and translate each segment in one request:

```powershell
curl.exe -X POST http://localhost:8000/api/dubbing/translate-transcript `
  -F "file=@C:\path\to\audio.wav" `
  -F "target_language=Telugu"
```

`target_language` defaults to Telugu. The response preserves each segment's
timestamps and includes both the original and translated text:

```json
{
  "source_language": "en",
  "target_language": "Telugu",
  "segments": [
    {
      "start": 0.0,
      "end": 4.0,
      "original_text": "Hello, how are you?",
      "translated_text": "నమస్కారం, ఎలా ఉన్నావు?"
    }
  ]
}
```

Copy `.env.example` to `.env` and configure exactly one provider before using
translation. Set `LLM_PROVIDER` to `groq` or `gemini`, provide its API key, and
set the corresponding model variable to a model currently available to your
account. Model availability and free access change over time; no model is
guaranteed by this project.

Example request:

```powershell
curl -X POST http://localhost:8000/api/translation/translate `
  -H "Content-Type: application/json" `
  -d '{\"dialogue\":\"Hello, how are you?\"}'
```

API keys remain in the backend and are never sent to the frontend.

## Video dubbing workflow

FFmpeg and FFprobe must be available on `PATH`. The backend currently detects
FFmpeg `8.1.2` on Windows. The diarization environment additionally requires a
Windows shared-DLL FFmpeg build because TorchCodec loads `avcodec` and related
DLLs; a static FFmpeg executable is not sufficient. Restart PowerShell after
installing or changing FFmpeg so the FastAPI process inherits the updated
`PATH`.

The primary workflow is:

```powershell
curl.exe -X POST http://localhost:8000/api/dubbing/jobs `
  -F "video=@C:\path\to\source.mp4" `
  -F "source_language=auto" `
  -F "original_audio_level=0.15"
```

The response contains a `job_id`. Poll it until `status` is `completed` or
`failed`:

```powershell
curl.exe http://localhost:8000/api/dubbing/jobs/<job_id>
curl.exe http://localhost:8000/api/dubbing/jobs/<job_id>/download --output dubbed.mp4
```

Jobs run in a local in-memory queue with one worker so the single GPU is not
overloaded. Job metadata is lost when the backend process stops. Uploaded
videos and generated files remain under `server/jobs/` and are not overwritten.

The IndicF5 and speaker-diarization workers stay warm between jobs by default
to avoid reloading their models. Set `INDICF5_KEEP_WORKER_WARM=false` in
`server/.env` to release IndicF5 GPU memory after each job. If the configured background-audio level is
zero, Demucs separation is skipped; transcription and voice-reference
selection then use the full source mix, while the original mix remains muted
in the output.
The primary workflow never asks for a separate reference recording or
transcript. It extracts the source audio, transcribes it, and uses an exact
source-language transcript segment as each IndicF5 reference transcript. The
Wav2Lip checkpoint defaults to `server/models/wav2lip/wav2lip_gan.pth`. To
compare another compatible checkpoint without replacing that file, set the
absolute `WAV2LIP_MODEL_PATH` in `server/.env`.
Speaker diarization runs in the separate `server\.venv-diarization`
environment using `pyannote/speaker-diarization-community-1`. It requires a
Hugging Face read token in `HF_TOKEN` and acceptance of the model conditions.
The job fails with an actionable error when that environment, token, or model
access is unavailable; it never silently falls back to one speaker.
Selected samples and their transcripts are stored under each job's
`references/` directory and `references.json`.

When the isolated Demucs environment is available, each job separates the
audio once and uses its `vocals` stem for analysis and its `no_vocals` stem
as the accompaniment source. The generated Telugu dialogue is mixed with
that accompaniment at the requested level; the complete source track is
never mixed underneath the dub. Demucs is a music-source-separation model,
so residual speech in `no_vocals` is possible and must be checked for each
source type. If separation is unavailable or fails, the original audio is
muted and the job reports that background audio was not preserved.

Prepare Demucs separately from the FastAPI, diarization, and IndicF5
environments:

```powershell
py -3.10 -m venv server\.venv-demucs
server\.venv-demucs\Scripts\python.exe -m pip install -r server\requirements-demucs.txt
```

The configured Hugging Face cache is reused for HTDemucs weights; weights
are not duplicated into the application environment.

Prepare diarization separately from the FastAPI and IndicF5 environments.
The package installs CPU Torch by default; this is isolated from both the
FastAPI and IndicF5 environments. GPU acceleration can be configured later in
this environment without changing either existing environment:

```powershell
py -3.10 -m venv server\.venv-diarization
server\.venv-diarization\Scripts\python.exe -m pip install -r server\requirements-diarization.txt
$env:HF_TOKEN = "hf_..."
```

Accept the conditions at
`https://huggingface.co/pyannote/speaker-diarization-community-1` before the
first job. The number of speaker IDs is determined by the pipeline output; no
speaker-count limit or `num_speakers` value is passed.
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000