# GPU image for the dubbing API. Needs the NVIDIA Container Toolkit on the host and
# a driver new enough for CUDA 13 (the Demucs and diarization torch builds).
#
#   docker compose up --build            (see ../docker-compose.yml)
#
# Four isolated Python environments, as in local development: the API (Whisper),
# IndicF5 TTS + lip-sync, Demucs, and pyannote diarization. Their torch versions
# conflict, which is why each stage gets its own venv.
FROM nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04 AS base
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv ffmpeg libsndfile1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

FROM base AS build
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential python3-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY requirements*.txt ./
# The CUDA runtime comes from the base image, so the API venv skips the pip CUDA wheels.
RUN python3 -m venv /opt/venvs/api \
    && grep -v '^nvidia-' requirements.txt > requirements-api.txt \
    && /opt/venvs/api/bin/pip install -r requirements-api.txt
RUN python3 -m venv /opt/venvs/indicf5 && /opt/venvs/indicf5/bin/pip install -r requirements-indicf5.txt
RUN python3 -m venv /opt/venvs/demucs && /opt/venvs/demucs/bin/pip install -r requirements-demucs.txt
RUN python3 -m venv /opt/venvs/diarization && /opt/venvs/diarization/bin/pip install -r requirements-diarization.txt

FROM base AS runtime
COPY --from=build /opt/venvs /opt/venvs
WORKDIR /app
COPY app ./app
COPY scripts ./scripts
# Jobs, saved voices, the glossary and model caches live on a volume.
ENV PATH=/opt/venvs/api/bin:$PATH \
    HF_HOME=/data/hf-cache \
    JOB_OUTPUT_DIR=/data/jobs \
    VOICE_LIBRARY_DIR=/data/voices \
    GLOSSARY_PATH=/data/glossary.json \
    INDICF5_OUTPUT_DIR=/data/generated_audio \
    INDICF5_PYTHON_EXECUTABLE=/opt/venvs/indicf5/bin/python \
    DEMUCS_PYTHON_EXECUTABLE=/opt/venvs/demucs/bin/python \
    DIARIZATION_PYTHON_EXECUTABLE=/opt/venvs/diarization/bin/python
RUN useradd --create-home --uid 1000 dubber && mkdir -p /data && chown dubber /data
USER dubber
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
# One worker: jobs run on an in-process queue and share one set of GPU models.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
