import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.media_service import (
    MediaProcessingError,
    _atempo_filters,
    extract_audio,
    render_dubbed_video,
)


class MediaServiceTests(unittest.TestCase):
    def test_missing_ffmpeg_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("app.media_service.subprocess.run", side_effect=OSError("missing")):
                with self.assertRaisesRegex(MediaProcessingError, "FFmpeg"):
                    extract_audio(Path(directory) / "input.mp4", Path(directory) / "audio.wav")

    def test_atempo_chain_keeps_each_filter_in_supported_range(self):
        filters = _atempo_filters(3.2)
        self.assertEqual(filters, ["atempo=2.0", "atempo=1.600000"])

    def test_render_mutes_unsplit_source_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.mp4"
            segment = root / "segment.wav"
            output = root / "output.mp4"
            source.touch()
            segment.touch()
            commands: list[list[str]] = []
            with patch("app.media_service._run", side_effect=lambda command: commands.append(command)):
                render_dubbed_video(source, [(segment, 0.0)], output, 0.15)
            filter_complex = commands[0][commands[0].index("-filter_complex") + 1]
            self.assertNotIn("[0:a]", filter_complex)
            self.assertIn("[dubmix]anull[aout]", filter_complex)

    def test_render_uses_accompaniment_as_separate_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.mp4"
            accompaniment = root / "no_vocals.wav"
            segment = root / "segment.wav"
            output = root / "output.mp4"
            source.touch()
            accompaniment.touch()
            segment.touch()
            commands: list[list[str]] = []
            with patch("app.media_service._run", side_effect=lambda command: commands.append(command)):
                render_dubbed_video(
                    source,
                    [(segment, 0.0)],
                    output,
                    0.2,
                    accompaniment,
                )
            command = commands[0]
            filter_complex = command[command.index("-filter_complex") + 1]
            self.assertIn("[2:a]adelay=0|0", filter_complex)
            self.assertIn("[1:a]volume=0.200[bg]", filter_complex)
            self.assertIn("[aout][bg]amix=inputs=2", filter_complex)
