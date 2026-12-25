"""Offline tests: no provider calls, browser launches or real media processes."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from contentflow.evals import render_pair
from contentflow.media import media_environment, plan_frame_count, probe, render, scene_frames
from contentflow.models import VideoPlan

ROOT = Path(__file__).resolve().parents[1]


class MediaEnvironmentTests(unittest.TestCase):
    def test_child_drops_provider_settings_without_mutating_parent(self):
        variables = {"OPENAI_API_KEY": "fake", "elevenlabs_api_key": "fake",
                     "LANGFUSE_SECRET_KEY": "fake", "PATH": "fixture",
                     "HTTPS_PROXY": "fixture", "REMOTION_CONCURRENCY": "2"}
        with patch.dict(os.environ, variables, clear=True):
            child = media_environment()
            self.assertEqual(os.environ["OPENAI_API_KEY"], "fake")
            self.assertEqual(child, {"PATH": "fixture", "HTTPS_PROXY": "fixture",
                                     "REMOTION_CONCURRENCY": "2"})

    def test_probe_and_renderer_receive_filtered_environment(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            root = Path(temp)
            executable = root / "remotion"
            executable.touch()
            target = root / "video.mp4"
            target.write_bytes(b"fixture")
            with patch.dict(os.environ, {"OPENAI_API_KEY": "fake"}), \
                    patch("contentflow.media.subprocess.run", return_value=Mock(stdout="{}")) as run, \
                    patch("contentflow.media.remotion_executable", return_value=executable), \
                    patch("contentflow.media.media_duration"):
                probe(target)
                render(root, root / "props.json", target)
            self.assertEqual(run.call_count, 2)
            for call in run.call_args_list:
                self.assertNotIn("OPENAI_API_KEY", call.kwargs["env"])


class RenderFrameCountTests(unittest.TestCase):
    def test_rounding_matches_renderer_and_sequence_accepts_half_frames(self):
        # 2.95 s * 30 = 88.5: JavaScript rounds up, Python round() to even.
        self.assertEqual(scene_frames(2.95), 89)
        self.assertEqual(scene_frames(2.5), 75)
        plan = VideoPlan.model_validate({"headline": "Fixture", "narration": "One Two",
            "scenes": [{"title": "One", "body": "One", "caption": "One", "durationSeconds": 2.95},
                       {"title": "Two", "body": "Two", "caption": "Two", "durationSeconds": 2.5}]})
        self.assertEqual(plan_frame_count(plan), 164)
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            root = Path(temp)
            launcher = root / "remotion"
            launcher.touch()
            props = root / "props.json"
            props.write_text(json.dumps(plan.render_props()), encoding="utf-8")
            output = root / "video.mp4"
            def execute(command, **kwargs):
                if command[0] == str(launcher):
                    for i in range(164):
                        (root / "frames" / f"frame-{i:04d}.jpeg").touch()
                else:
                    self.assertIn("-frames:v", command)
                    self.assertEqual(command[command.index("-frames:v")+1], "164")
                    output.write_bytes(b"fixture")
            with patch("contentflow.media.remotion_executable", return_value=launcher), \
                    patch("contentflow.media.subprocess.run", side_effect=execute), \
                    patch("contentflow.media.media_duration", return_value=164/30):
                render(root, props, output, silent_sequence=True)
            self.assertTrue(output.exists())


class RenderPairJournalTests(unittest.TestCase):
    def test_interruption_preserves_started_arm_and_pending_other_arm(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "out/evals/case"
            case.mkdir(parents=True)
            source = case / "plan.json"
            source.write_text("{}", encoding="utf-8")
            plan = Mock()
            plan.model_dump.return_value = {}
            plan.render_props.return_value = {}
            plan.scenes = []
            binding = {"distinct_templates": 0, "verified_assets": [], "inventory_sha256": "fixture"}

            def read_summary():
                summary, = (root / "out/render-evals").glob("*/summary.json")
                return json.loads(summary.read_text(encoding="utf-8"))

            def interrupted(*args, **kwargs):
                summary = read_summary()
                self.assertEqual(summary["arms"]["baseline"]["status"], "rendering")
                self.assertEqual(summary["arms"]["agentic"]["status"], "pending")
                raise KeyboardInterrupt

            with patch.object(render_pair, "ROOT", root), \
                    patch("sys.argv", ["render_pair", "--case", str(case),
                                       "--asset-source-root", str(root), "--render", "--include-rejected"]), \
                    patch.object(render_pair, "candidate", side_effect=[(plan, "success", source),
                                                                       (plan, "blocked", source)]), \
                    patch.object(render_pair, "VerifiedCatalog"), \
                    patch.object(render_pair, "bind_plan", return_value=(plan, binding)), \
                    patch.object(render_pair, "check_assets"), \
                    patch.object(render_pair, "render", side_effect=interrupted):
                with self.assertRaises(KeyboardInterrupt):
                    render_pair.main()
            summary = read_summary()
            self.assertEqual(summary["arms"]["baseline"]["status"], "interrupted")
            self.assertEqual(summary["arms"]["agentic"]["status"], "pending")
            self.assertEqual(summary["arms"]["agentic"]["source_status"], "blocked")
            self.assertFalse(summary["editorial_comparison_completed"])
            self.assertFalse(summary["publication_authorized"])


if __name__ == "__main__":
    unittest.main()
