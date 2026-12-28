"""Synthetic, mocked render failure contracts; never start a renderer or encoder."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.media import render


class RenderFailureContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.launcher = self.root / "remotion-fixture"
        self.launcher.touch()
        self.props = self.root / "props.json"
        self.destination = self.root / "video.mp4"
        self.frames = self.root / "frames"
        self.fixture = {
            "headline": "Fixture",
            "narration": "One Two",
            "scenes": [
                {"title": "One", "body": "One", "caption": "One", "durationSeconds": 2.5},
                {"title": "Two", "body": "Two", "caption": "Two", "durationSeconds": 2.5},
            ],
        }
        self.props.write_text(json.dumps(self.fixture), encoding="utf-8")
        self.launcher_patch = patch("contentflow.media.remotion_executable", return_value=self.launcher)
        self.run_patch = patch("contentflow.media.subprocess.run")
        self.duration_patch = patch("contentflow.media.media_duration", return_value=5.0)
        # Use fixture settings, not the machine's provider/runtime environment.
        self.environment_patch = patch("contentflow.media.media_environment", return_value={})
        self.getenv_patch = patch("contentflow.media.os.getenv", return_value=None)
        for active in (self.launcher_patch, self.run_patch, self.duration_patch,
                       self.environment_patch, self.getenv_patch):
            self.addCleanup(active.stop)
        self.environment_patch.start()
        self.getenv_patch.start()
        self.launcher_patch.start()
        self.run = self.run_patch.start()
        self.duration = self.duration_patch.start()

    def fake_frames(self, numbers):
        for frame in numbers:
            (self.frames / f"frame-{frame:04d}.jpeg").touch()

    def assert_no_encode(self):
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.run.call_args.args[0][0], str(self.launcher))
        self.duration.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_interrupted_renderer_preserves_partial_frames_without_encoding(self):
        def interrupted(command, **kwargs):
            self.fake_frames(range(12))
            raise KeyboardInterrupt

        self.run.side_effect = interrupted
        with self.assertRaises(KeyboardInterrupt):
            render(self.root, self.props, self.destination, silent_sequence=True)
        self.assert_no_encode()
        self.assertEqual(len(list(self.frames.glob("*.jpeg"))), 12)

    def test_failed_renderer_does_not_invoke_encoder(self):
        self.run.side_effect = subprocess.CalledProcessError(1, [str(self.launcher)])
        with self.assertRaises(subprocess.CalledProcessError):
            render(self.root, self.props, self.destination, silent_sequence=True)
        self.assert_no_encode()

    def test_incomplete_sequence_prevents_encoding(self):
        self.run.side_effect = lambda *args, **kwargs: self.fake_frames(range(149))
        with self.assertRaisesRegex(RuntimeError, "Incomplete frame sequence: 149/150"):
            render(self.root, self.props, self.destination, silent_sequence=True)
        self.assert_no_encode()

    def test_complete_count_with_gap_prevents_encoding(self):
        self.run.side_effect = lambda *args, **kwargs: self.fake_frames([*range(149), 150])
        with self.assertRaisesRegex(RuntimeError, "Non-contiguous frame sequence"):
            render(self.root, self.props, self.destination, silent_sequence=True)
        self.assert_no_encode()

    def test_existing_partial_directory_is_never_reused(self):
        self.frames.mkdir()
        self.fake_frames(range(12))
        with self.assertRaises(FileExistsError):
            render(self.root, self.props, self.destination, silent_sequence=True)
        self.run.assert_not_called()
        self.duration.assert_not_called()
        self.assertEqual(len(list(self.frames.glob("*.jpeg"))), 12)

    def test_voiced_input_is_rejected_before_launch(self):
        self.fixture["voiceover"] = "audio/fixture.mp3"
        self.props.write_text(json.dumps(self.fixture), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "restricted to silent previews"):
            render(self.root, self.props, self.destination, silent_sequence=True)
        self.run.assert_not_called()
        self.duration.assert_not_called()
        self.assertFalse(self.frames.exists())

    def test_encoder_failure_is_not_reported_as_success(self):
        def execute(command, **kwargs):
            if command[0] == str(self.launcher):
                self.fake_frames(range(150))
            else:
                self.assertEqual(command[0], "ffmpeg")
                raise subprocess.CalledProcessError(1, command)

        self.run.side_effect = execute
        with self.assertRaises(subprocess.CalledProcessError):
            render(self.root, self.props, self.destination, silent_sequence=True)
        self.assertEqual(self.run.call_count, 2)
        self.duration.assert_not_called()
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
