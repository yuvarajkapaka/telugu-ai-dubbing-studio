import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import Settings


class SettingsTests(unittest.TestCase):
    def test_settings_load_values_from_explicit_env_file(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text(
                "GROQ_API_KEY=test-groq-key\nLLM_PROVIDER=groq\n",
                encoding="utf-8",
            )

            settings = Settings(_env_file=env_file)

        self.assertEqual(settings.groq_api_key, "test-groq-key")
        self.assertEqual(settings.llm_provider, "groq")

    def test_process_environment_overrides_env_file(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("GROQ_API_KEY=file-key\n", encoding="utf-8")

            with patch.dict(os.environ, {"GROQ_API_KEY": "process-key"}):
                settings = Settings(_env_file=env_file)

        self.assertEqual(settings.groq_api_key, "process-key")
