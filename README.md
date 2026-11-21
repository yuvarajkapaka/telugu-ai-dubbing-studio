# Telugu AI Dubbing Studio

React/Vite frontend and FastAPI backend that dub a video into Telugu (or any of
IndicF5's 11 Indian languages), re-voicing every speaker in their own voice and
keeping the background music.

What the studio does:

- **Pipeline**: Demucs separation → Whisper transcription + pyannote diarization →
  LLM translation sized to each line's time slot → IndicF5 voice cloning → mix,
  with optional Wav2Lip lip-sync.
- **Review before voicing** (optional): the job pauses after translation so you
  can edit lines, move lines between speakers and pick saved voices.
- **Fix single lines later**: edit a line of a finished video and re-voice only
  that line; the video is re-mixed without redoing the rest.
- **Library**: a glossary of names the translator must spell your way, and voices
  saved from earlier videos.
- **Exports**: MP4, plus SRT/WebVTT subtitles for the dubbed or original language.
- **Operations**: live progress over server-sent events, cancel, a per-job time
  limit, job history that survives restarts, API keys and rate limiting.

## Prerequisites

- Node.js 20+
- Python 3.12 (API) and Python 3.10 (the three model environments)
- FFmpeg on `PATH`
- An NVIDIA GPU (developed on a 6 GB RTX 4050)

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

Checks (also run in CI):

```powershell
npm run lint        # ESLint
npm test            # Vitest unit tests
npm run test:e2e    # Playwright smoke test of the whole flow against a mocked API
```

Set `VITE_API_URL` at build time when the API runs elsewhere. If the server
has `API_KEYS` set, enter a key under **Library → Server access**.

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

The API runs at `http://localhost:8000`; interactive docs are at `/docs`.
Run the backend tests with `python -m pytest` from `server/`.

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
The worker loads weights offline from the Hugging Face cache, so download them
once first:

```powershell
server\.venv-indicf5\Scripts\python.exe server\scripts\download_models.py
```

TTS runs in bf16 by default (`INDICF5_PRECISION`), about 2.4x faster than fp32
on an RTX 4050 with matching durations and loudness. Set it to `fp32` to compare.

To transcribe an audio file through the backend:

```powershell
curl.exe -X POST http://localhost:8000/api/transcription/transcribe `
  -F "file=@C:\path\to\audio.wav"
```

The transcription endpoint accepts WAV, MP3, M4A, and FLAC uploads. It uses
Faster-Whisper `medium` (CUDA float16 when available, CPU int8 otherwise) and
removes the temporary upload after processing.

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

Optional form fields: `target_language` (default `Telugu`; see
`GET /api/languages`), `enable_visual_lipsync`, and `review_before_voicing`.

The response contains a `job_id`. Follow it with server-sent events
(`GET /api/dubbing/jobs/<job_id>/events`) or by polling, until `status` is
`completed`, `failed`, `cancelled` or `awaiting_review`:

```powershell
curl.exe http://localhost:8000/api/dubbing/jobs/<job_id>
curl.exe http://localhost:8000/api/dubbing/jobs/<job_id>/download --output dubbed.mp4
curl.exe "http://localhost:8000/api/dubbing/jobs/<job_id>/subtitles?format=srt" --output dubbed.srt
```

| Endpoint | Purpose |
|---|---|
| `GET /api/dubbing/jobs` | Job history, newest first |
| `POST /api/dubbing/jobs/<id>/cancel` | Stop a queued or running job |
| `PATCH /api/dubbing/jobs/<id>/segments` | Edit lines' text or speaker (review or finished) |
| `PUT /api/dubbing/jobs/<id>/voices` | Use a saved voice for a speaker |
| `POST /api/dubbing/jobs/<id>/approve` | Generate voices after review |
| `POST /api/dubbing/jobs/<id>/regenerate` | Re-voice edited lines and re-mix |
| `DELETE /api/dubbing/jobs/<id>` | Delete a finished job and its files |
| `GET/POST/DELETE /api/voices` | Saved voice library |
| `GET/PUT /api/glossary` | Name spellings the translator must use |
| `GET /api/health`, `/api/health/ready` | Dependency checks; readiness returns 503 until a job can run |

Jobs run one at a time on an in-process queue so the single GPU is not
overloaded. Job state is saved in each job's `job.json`, so history survives
restarts (a job that was mid-run is marked failed). Files live under
`server/jobs/` and are deleted after `JOB_RETENTION_DAYS` (default 14).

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

## Security

Before exposing the API beyond localhost, set `API_KEYS` (comma-separated) in
`server/.env` and `CORS_ORIGINS` to your frontend's URL. Clients send
`X-API-Key`; media links and event streams carry `?api_key=` because browsers
cannot add headers to them. `RATE_LIMIT_PER_MINUTE` and
`RATE_LIMIT_JOBS_PER_HOUR` limit each client. Limits are kept in memory, so run
a single API process.

## Docker deployment

`docker-compose.yml` builds a GPU API image (four isolated Python environments)
and an nginx image for the UI. It needs the NVIDIA Container Toolkit and a
driver that supports CUDA 13.

```bash
cp .env.example server/.env   # set GROQ_API_KEY, HF_TOKEN, API_KEYS, CORS_ORIGINS
docker compose run --rm api /opt/venvs/indicf5/bin/python scripts/download_models.py
PUBLIC_API_URL=https://api.example.com docker compose up --build -d
```

Jobs, saved voices, the glossary and model caches live in the `dub-data`
volume. Lip-sync models are mounted from `server/models/`.

Helper scripts (`test_whisper.py`, `benchmark_whisper_gpu.py`,
`download_models.py`) are in `server/scripts/`.