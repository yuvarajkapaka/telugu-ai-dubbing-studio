"""Fetch the IndicF5 weights into the Hugging Face cache.

The IndicF5 worker runs with HF_HUB_OFFLINE=1 and local_files_only, so the model
must be downloaded once beforehand (Whisper and pyannote download on first use).
Run it with the IndicF5 environment's Python:

    .venv-indicf5/Scripts/python scripts/download_models.py      (Windows)
    /opt/venvs/indicf5/bin/python scripts/download_models.py     (Docker image)
"""
from __future__ import annotations

import os
import sys

from huggingface_hub import snapshot_download

INDICF5 = "ai4bharat/IndicF5"
# Keep in sync with Settings.indicf5_revision in app/config.py.
INDICF5_REVISION = os.environ.get("INDICF5_REVISION", "ba85abedf18dc479a447eaa0eccbd76ab78a47d5")
VOCODER = "charactr/vocos-mel-24khz"


def main() -> int:
    token = os.environ.get("HF_TOKEN") or None
    cache_dir = os.environ.get("INDICF5_CACHE_DIR") or None
    for repo, revision in ((INDICF5, INDICF5_REVISION), (VOCODER, None)):
        print(f"Downloading {repo}{'@' + revision[:8] if revision else ''} ...", flush=True)
        path = snapshot_download(repo, revision=revision, token=token, cache_dir=cache_dir)
        print(f"  -> {path}")
    print("Done. IndicF5 can now load offline.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
