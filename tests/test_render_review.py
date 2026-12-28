import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.assets import sha256_file
from contentflow.evals.render_review import CRITERIA, prepare_review, summarize_review

ROOT = Path(__file__).resolve().parents[1]


class RenderReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "out/evals/case-test"
        self.run = self.root / "out/render-evals/render-test"
        self.output = self.root / "out/render-reviews/review-test"
        (self.root / "config").mkdir()
        shutil.copyfile(ROOT / "config/render-review-rubric.v1.json", self.root / "config/render-review-rubric.v1.json")
        self.summary = {"mode": "real_local_silent_preview", "publication_authorized": False,
                        "source_case": "out\\evals\\case-test", "arms": {}}
        brief = {"topic": "example", "objective": "teach", "audience": "adults", "language": "en-US", "target_duration_seconds": 10}
        for arm, name in [("baseline", "baseline-workflow.json"), ("agentic", "workflow.json")]:
            source = self.source / arm; source.mkdir(parents=True)
            (source / name).write_text(json.dumps({"brief": brief}), encoding="utf-8")
            (source / "result.json").write_text(json.dumps({"status": "blocked" if arm == "agentic" else "success"}), encoding="utf-8")
            plan = source / "plan.json"; plan.write_text("{}", encoding="utf-8")
            folder = self.run / arm; folder.mkdir(parents=True)
            video = folder / "video.mp4"; video.write_bytes(arm.encode())  # tiny mock bytes; actual render gate separate
            self.summary["arms"][arm] = {"inventory_sha256": "a" * 64, "status": "technical_pass", "source_status": "blocked" if arm == "agentic" else "success",
                                         "video_sha256": sha256_file(video), "video_bytes": video.stat().st_size,
                                         "source_file": str(plan.relative_to(self.root)).replace("\\", "/"), "source_sha256": sha256_file(plan),
                                         "technical": {"decision": "pass", "blocking_issues": [], "measurements": {
                                             "has_audio": False, "duration_seconds": 10, "width": 1080, "height": 1920, "fps": 30}}}
        self.write_summary()

    def write_summary(self):
        (self.run / "summary.json").write_text(json.dumps(self.summary), encoding="utf-8")

    def prepare(self):
        with patch("contentflow.evals.render_review.secrets.randbelow", return_value=0):
            return prepare_review(self.root, self.run, self.output, include_rejected=True)

    def rates(self):
        ratings = json.loads((self.output / "reviewer/ratings.template.json").read_text(encoding="utf-8"))
        for i, rating in enumerate(ratings):
            rating.update(reviewer_id="editor-1", watched_full_cut_at_normal_speed=True, independent_of_generation=True,
                          scores={k: 70 + 15 * i for k in CRITERIA},
                          observations=[{"criterion": k, "timestamp_seconds": 1, "observation": "Synthetic test"} for k in CRITERIA])
        return ratings

    def summarize(self, ratings):
        path = self.output / "reviewer/ratings.json"
        path.write_text(json.dumps(ratings), encoding="utf-8")
        return summarize_review(self.output, path)

    def test_explicit_rejected_opt_in_and_masked_review(self):
        with self.assertRaisesRegex(ValueError, "explicit review opt-in"):
            prepare_review(self.root, self.run, self.output)
        result = self.prepare()
        self.assertEqual(result["ratings_completed"], 0)
        manifest = (self.output / "reviewer/manifest.json").read_text(encoding="utf-8")
        self.assertNotIn("baseline", manifest)
        self.assertNotIn("agentic", manifest)
        self.assertEqual((self.output / "reviewer/cut-a.mp4").read_bytes(), b"baseline")
        self.assertTrue((self.output / "coordinator-only/mapping.json").is_file())
        empty = summarize_review(self.output, self.output / "reviewer/ratings.template.json")
        self.assertIsNone(empty["mean_paired_delta_agentic_minus_baseline"])

    def test_only_complete_independent_pairs_and_editorial_pass_not_release(self):
        self.prepare()
        ratings = self.rates()
        lone = dict(ratings[0], reviewer_id="editor-2")
        blocked = dict(ratings[1], blockers=["Problem"])
        result = self.summarize([ratings[0], blocked, lone])
        self.assertEqual(result["complete_reviewer_pairs"], 1)
        self.assertEqual(result["incomplete_reviewer_pairs"], 1)
        self.assertEqual(result["mean_paired_delta_agentic_minus_baseline"], 15)
        self.assertEqual(result["arms"]["agentic"]["editorial_passes"], 0)
        self.assertEqual(result["source_creative_statuses"]["agentic"], "blocked")
        self.assertFalse(result["publication_authorized"])

    def test_rating_rejects_bad_evidence_duplicates_or_wrong_cut(self):
        self.prepare()
        rates = self.rates()
        for broken in (dict(rates[0], video_sha256="f" * 64), dict(rates[0], observations=[]),
                       dict(rates[0], independent_of_generation=False), dict(rates[0], scores={k: 101 for k in CRITERIA}),
                       dict(rates[0], observations=[dict(o, timestamp_seconds=10) for o in rates[0]["observations"]])):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                self.summarize([broken])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.summarize([rates[0], rates[0]])

    def test_changed_render_or_inventory_fails_closed(self):
        (self.run / "baseline/video.mp4").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "missing or changed"):
            self.prepare()
        self.summary["arms"]["agentic"]["inventory_sha256"] = "b" * 64
        self.write_summary()
        with self.assertRaisesRegex(ValueError, "different asset catalog"):
            self.prepare()

    def test_changed_review_clip_fails_closed(self):
        self.prepare()
        (self.output / "reviewer/cut-b.mp4").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.summarize(self.rates())

    def test_mismatched_briefs_or_unexpected_audio_rejected(self):
        (self.source / "agentic/workflow.json").write_text(json.dumps({"brief": {"topic": "different"}}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "same brief"):
            self.prepare()
        src = self.source / "baseline/baseline-workflow.json"
        shutil.copyfile(src, self.source / "agentic/workflow.json")
        self.summary["arms"]["agentic"]["technical"]["measurements"]["has_audio"] = True
        self.write_summary()
        with self.assertRaisesRegex(ValueError, "silent vertical"):
            self.prepare()

    def add_routed_fixture(self, mode="live"):
        # Test-only mock records: these do not represent real provider calls
        # or decodable renders.
        third = "agentic_routed"
        shutil.copytree(self.source / "agentic", self.source / third)
        shutil.copytree(self.run / "agentic", self.run / third)
        plan = self.source / third / "plan.json"
        video = self.run / third / "video.mp4"
        video.write_bytes(b"routed fixture")
        entry = dict(self.summary["arms"]["agentic"],
                     source_file=str(plan.relative_to(self.root)), source_sha256=sha256_file(plan),
                     video_bytes=video.stat().st_size, video_sha256=sha256_file(video))
        self.summary["arms"][third] = entry
        for arm in self.summary["arms"]:
            path = self.source / arm / "result.json"
            original = json.loads(path.read_text(encoding="utf-8"))
            original.update(mode=mode, arm=arm)
            path.write_text(json.dumps(original), encoding="utf-8")
        self.write_summary()

    def test_triple_complete_reviewers_only_and_no_publication(self):
        self.add_routed_fixture()
        self.prepare()
        manifest = (self.output / "reviewer/manifest.json").read_text(encoding="utf-8")
        self.assertNotIn("agentic_routed", manifest)
        rates = self.rates()
        self.assertEqual(len(rates), 3)
        incomplete = [dict(rate, reviewer_id="editor-2") for rate in rates[:2]]
        result = self.summarize(rates + incomplete)
        self.assertEqual(result["complete_reviewer_triples"], 1)
        self.assertEqual(result["incomplete_reviewer_triples"], 1)
        self.assertEqual(result["mean_paired_delta_routed_minus_agentic"], 15)
        self.assertEqual(result["mean_paired_delta_routed_minus_baseline"], 30)
        self.assertFalse(result["publication_authorized"])
        self.assertFalse(result["production_quality_proven"])
        self.assertEqual(result["source_creative_statuses"]["agentic_routed"], "blocked")

    def test_triple_rejects_simulated_source_and_changed_third_cut(self):
        self.add_routed_fixture(mode="simulated")
        with self.assertRaisesRegex(ValueError, "live source records"):
            self.prepare()
        for arm in self.summary["arms"]:
            path = self.source / arm / "result.json"
            original = json.loads(path.read_text(encoding="utf-8"))
            original["mode"] = "live"
            path.write_text(json.dumps(original), encoding="utf-8")
        self.prepare()
        (self.output / "reviewer/cut-c.mp4").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.summarize(self.rates())


if __name__ == "__main__":
    unittest.main()
