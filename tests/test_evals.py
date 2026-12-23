import csv
import json
import shutil
import subprocess
import tempfile
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from contentflow.__main__ import ROOT
from contentflow.agentic.providers import Reply
from contentflow.channels import load_channel, resolve_brief
from contentflow.evals.contracts import RateCard
from contentflow.evals.fixture import FixtureProvider
from contentflow.evals.human import summarize_human
from contentflow.evals.media import analyze_log, inspect_media
from contentflow.evals.metrics import estimate_cost, plan_metrics
from contentflow.evals.observability import export_langfuse, job_metadata
from contentflow.evals.runner import load_cases, run_benchmark
from contentflow.evals.vision import review_frames
from contentflow.models import VideoPlan
from contentflow.telemetry import TraceRecorder

DATASET = ROOT / "evals/datasets/briefs.v1.jsonl"
RUBRIC = json.loads((ROOT / "config/eval-rubric.v1.json").read_text(encoding="utf-8"))


class EvalTests(unittest.TestCase):
    def test_dataset_splits(self):
        self.assertEqual(len(load_cases(DATASET, "all", None)), 36)
        self.assertEqual(len(load_cases(DATASET, "dev", None)), 12)
        self.assertEqual(len(load_cases(DATASET, "test", None)), 24)

    def test_simulated_benchmark_is_not_quality_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            result = run_benchmark(ROOT, DATASET, out, mode="simulated", limit=2)
            self.assertEqual(result["mode"], "simulated")
            self.assertEqual(result["arms"]["baseline"]["attempted_model_requests"], 2)
            self.assertEqual(result["arms"]["agentic"]["attempted_model_requests"], 12)
            self.assertIsNone(result["arms"]["agentic"]["known_input_tokens"])
            self.assertIsNone(result["paired_mean_agentic_minus_baseline"])
            self.assertIn("Wiring-only synthetic", (out / "report.md").read_text(encoding="utf-8"))
            self.assertTrue((out / "human-ratings.template.csv").is_file())
            self.assertTrue((out / "results.csv").is_file())
            self.assertTrue((out / "human-review/practical-ai-01/candidate-a.json").is_file())

    def test_live_requires_explicit_limit(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            run_benchmark(ROOT, DATASET, Path(tmp) / "run", mode="live")

    def test_blind_judge_and_usage_with_mocked_clients(self):
        seen = []
        class PaidFixture(FixtureProvider):
            def complete(self, *args):
                reply = super().complete(*args)
                reply.input_tokens, reply.output_tokens = 100, 50
                return reply
        class Judge:
            def complete(self, role, prompt, payload, schema):
                seen.append(payload)
                score = {k: 90 for k in RUBRIC["weights"]} | {"blockers": [], "rationale": "Mock judge"}
                return Reply(json.dumps({"a": score, "b": score}), 100, 50)
        rate = RateCard(model="mock", input_per_million=2, output_per_million=4, price_as_of="test fixture")
        with tempfile.TemporaryDirectory() as tmp:
            result = run_benchmark(ROOT, DATASET, Path(tmp)/"run", mode="live", model="mock",
                                   limit=1, judge_model="mock-judge", rate=rate,
                                   provider_factory=lambda _: PaidFixture(), judge_factory=lambda _: Judge())
            self.assertEqual(result["paired_judged_cases"], 1)
            self.assertEqual(result["paired_mean_agentic_minus_baseline"], 0)
            self.assertEqual(result["arms"]["baseline"]["known_input_tokens"], 100)
            self.assertEqual(result["arms"]["agentic"]["known_input_tokens"], 600)
            self.assertEqual(result["arms"]["baseline"]["estimated_total_usd"], 0.0004)
            self.assertNotIn("baseline", seen[0].keys())
            self.assertNotIn("agentic", seen[0].keys())
            self.assertIn("candidate_a", seen[0])

    def test_contract_metrics_and_cost_unknown(self):
        case = load_cases(DATASET, "dev", 1)[0]
        channel = load_channel(ROOT, "ainsider")
        brief = resolve_brief(case.brief.model_dump(exclude_none=True), channel)
        plan = VideoPlan.model_validate_json((ROOT / "content/example.json").read_text(encoding="utf-8"))
        self.assertFalse(plan_metrics(plan, brief, RUBRIC)["contract_pass"])
        rate = RateCard(model="mock", input_per_million=1, output_per_million=2, price_as_of="fixture")
        self.assertIsNone(estimate_cost({"complete_usage": False}, rate, "mock", "live"))

    def test_human_complete_pair_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"mapping.json").write_text(json.dumps({"case": {"a": "baseline", "b": "agentic"}}))
            columns = ["case_id", "candidate", "reviewer_id", *RUBRIC["weights"], "blockers", "rationale"]
            with (path/"ratings.csv").open("w", newline="") as file:
                writer = csv.writer(file); writer.writerow(columns)
                writer.writerow(["case", "a", "reviewer", *([70]*6), "", "Mock"])
                writer.writerow(["case", "b", "reviewer", *([85]*6), "", "Mock"])
                writer.writerow(["case", "a", "reviewer2", *([75]*6), "", "Mock incomplete"])
            result = summarize_human(path/"ratings.csv", path/"mapping.json", RUBRIC)
            self.assertEqual(result["complete_reviewer_case_pairs"], 1)
            self.assertEqual(result["incomplete_reviewer_case_pairs"], 1)
            self.assertEqual(result["mean_paired_delta"], 15)

    def test_trace_and_langfuse_send_only_allowlisted_metadata(self):
        captured = []
        class Mock:
            @contextmanager
            def start_as_current_observation(self, **kwargs):
                captured.append(kwargs)
                yield types.SimpleNamespace(trace_id="fake", update=lambda **kw: captured.append(kw))
            def flush(self): captured.append("flush")
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            trace = TraceRecorder(job / "trace.jsonl")
            with trace.span("planning"): pass
            with self.assertRaises(RuntimeError):
                with trace.span("voice"): raise RuntimeError("PRIVATE")
            (job/"usage.json").write_text(json.dumps({"attempted_requests": 1, "calls": [{"role":"baseline","status":"success","input_tokens":10,"output_tokens":5,"prompt":"PRIVATE"}]}))
            self.assertEqual(job_metadata(job)["stages"][1]["status"], "failed")
            result = export_langfuse(job, Mock())
            self.assertFalse(result["contains_content"])
            self.assertNotIn("PRIVATE", json.dumps(captured))


class MediaTests(unittest.TestCase):
    def test_signal_parser_intervals_and_trailing_freeze(self):
        report = analyze_log("black_start:0 black_end:1 black_duration:1\nsilence_start:2\nsilence_end:3\nfreeze_start:4\nmean_volume: -25.0 dB\nmax_volume: -1.0 dB", 5)
        self.assertEqual(report["black_intervals"][0]["duration"], 1)
        self.assertEqual(report["silence_intervals"][0]["duration"], 1)
        self.assertEqual(report["freeze_intervals"][0]["duration"], 1)
        self.assertEqual(report["max_volume_dbfs"], -1)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg missing")
    def test_actual_black_silent_mp4_produces_warnings(self):
        plan = VideoPlan.model_validate({"headline": "Fixture", "narration":"Test", "scenes":[{"title":"Test","body":"Fixture","caption":"Test","durationSeconds":5}]})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"actual.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=1080x1920:r=30:d=5",
                            "-f","lavfi","-i","anullsrc=r=44100:cl=mono","-c:v","libx264","-preset","ultrafast",
                            "-threads","2","-c:a","aac","-t","5",str(path)],check=True,capture_output=True,timeout=60)
            result = inspect_media(path, plan, True)
            self.assertEqual(result["technical"]["decision"], "pass")
            self.assertIn("black_intervals", result["warnings"])
            self.assertIn("silence_intervals", result["warnings"])
            self.assertFalse(result["publication_authorized"])

    def test_vision_fixture_records_sample_scope(self):
        plan = VideoPlan.model_validate_json((ROOT / "content/example.json").read_text(encoding="utf-8"))
        result = types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(
            content=json.dumps({"visual_relevance":90,"text_readability":90,"visual_variation":80,
                                "observations":["Fixture"],"blocking_issues":[],"rationale":"Mock"})))],
            usage=types.SimpleNamespace(prompt_tokens=5,completion_tokens=3))
        client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=lambda **kw: result)))
        with tempfile.TemporaryDirectory() as tmp, patch("contentflow.evals.vision.sample_frames", return_value=[(1.0, b"fixture")]):
            report = review_frames(Path("fixture.mp4"), plan, 5, "mock", Path(tmp)/"review", count=1, client=client)
            self.assertEqual(report["scope"], "sampled_frame_review")
            self.assertIn("audio", report["not_evaluated"])
            self.assertEqual(report["sample_times_seconds"], [1.0])

if __name__ == "__main__":
    unittest.main()
