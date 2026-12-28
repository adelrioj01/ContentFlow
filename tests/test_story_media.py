import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from contentflow.media import check_assets, fit_to_audio
from contentflow.models import VideoPlan


class StoryMedia(unittest.TestCase):
    def story(self):
        return {
            "headline": "Why?",
            "narration": "Look here Now follow",
            "scenes": [
                {
                    "title": "Opening", "body": "Johnny enters", "durationSeconds": 3,
                    "caption": "Look here", "layout": "story", "image": "assets/room.png",
                    "layers": [{"image": "assets/johnny.png", "x": 0.1, "y": 0.4,
                                "width": 0.35, "height": 0.5, "endX": 0.3}],
                    "captionWords": 1,
                },
                {
                    "title": "Ending", "body": "Follow", "durationSeconds": 3,
                    "caption": "Now follow", "layout": "story",
                },
            ],
            "followCta": {"label": "Follow", "confirmedLabel": "Following", "audio": "assets/confirm.wav"},
        }

    def test_story_props_include_layers_and_cta(self):
        plan = VideoPlan.model_validate(self.story())
        props = plan.render_props()
        self.assertEqual(props["scenes"][0]["layers"][0]["endX"], 0.3)
        self.assertEqual(props["followCta"]["durationSeconds"], 1.5)
        self.assertEqual(props["followCta"]["confirmedLabel"], "Following")

    def test_legacy_props_stay_unchanged(self):
        example = Path(__file__).resolve().parents[1] / "content" / "example.json"
        props = VideoPlan.model_validate_json(example.read_text(encoding="utf-8")).render_props()
        self.assertNotIn("followCta", props)
        for scene in props["scenes"]:
            self.assertTrue({"layout", "layers", "captionWords", "captionY", "wordTimings"}.isdisjoint(scene))

    def test_story_layer_bounds_and_asset_paths(self):
        for change in [{"image": "../secret.png"}, {"endX": 0.8}, {"height": 0.8}, {"width": 0}]:
            with self.subTest(change=change):
                payload = self.story()
                payload["scenes"][0]["layers"][0].update(change)
                with self.assertRaises(ValidationError):
                    VideoPlan.model_validate(payload)

    def test_story_controls_require_layout(self):
        payload = self.story()
        del payload["scenes"][0]["layout"]
        with self.assertRaises(ValidationError):
            VideoPlan.model_validate(payload)

    def test_check_new_asset_references(self):
        plan = VideoPlan.model_validate(self.story())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            assets.mkdir()
            (assets / "room.png").touch()
            with self.assertRaisesRegex(ValueError, "johnny.png"):
                check_assets(plan, root, False)
            (assets / "johnny.png").touch()
            with self.assertRaisesRegex(ValueError, "confirm.wav"):
                check_assets(plan, root, False)
            (assets / "confirm.wav").touch()
            check_assets(plan, root, False)

    def test_follow_confirmation_and_minimum_last_scene(self):
        payload = self.story()
        payload["followCta"]["confirmAfterSeconds"] = 1.5
        with self.assertRaises(ValidationError):
            VideoPlan.model_validate(payload)
        payload = self.story()
        payload["scenes"][1]["durationSeconds"] = 1.0
        payload["scenes"][0]["durationSeconds"] = 5.0
        with self.assertRaises(ValidationError):
            VideoPlan.model_validate(payload)

    def test_retime_reserves_cta_duration(self):
        plan = VideoPlan.model_validate(self.story())
        fitted = fit_to_audio(plan, 5.0)
        self.assertGreaterEqual(fitted.scenes[-1].durationSeconds, 1.5)
        self.assertEqual(sum(round(scene.durationSeconds * 30) for scene in fitted.scenes), 150)

    def timed_story(self):
        payload = self.story()
        payload["scenes"][0]["wordTimings"] = [{"word": "Look", "start": 0, "end": 0.5}, {"word": "here", "start": 0.5, "end": 1.0}]
        payload["scenes"][1]["wordTimings"] = [{"word": "Now", "start": 0, "end": 0.5}, {"word": "follow", "start": 0.5, "end": 1.0}]
        return payload

    def test_word_timing_contract(self):
        plan = VideoPlan.model_validate(self.timed_story())
        self.assertEqual(plan.scenes[0].wordTimings[1].word, "here")
        for change in [{"word": "there"}, {"start": 0.3}, {"end": 3.2}]:
            with self.subTest(change=change):
                payload = self.timed_story()
                payload["scenes"][0]["wordTimings"][1].update(change)
                with self.assertRaises(ValidationError):
                    VideoPlan.model_validate(payload)

    def test_retime_does_not_invalidate_explicit_alignment(self):
        plan = VideoPlan.model_validate(self.timed_story())
        self.assertEqual(fit_to_audio(plan, 6), plan)
        self.assertEqual(fit_to_audio(plan, 5), plan)  # deliberate CTA tail
        with self.assertRaisesRegex(ValueError, "Explicit word timings"):
            fit_to_audio(plan, 7)


if __name__ == "__main__":
    unittest.main()
