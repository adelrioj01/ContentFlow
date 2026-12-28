import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.__main__ import ROOT, parser, run
from contentflow.agentic.contracts import WorkflowConfig
from contentflow.agentic.audio import ApprovedAudio
from contentflow.agentic.providers import BudgetExceeded, Reply, TransientProviderError
from contentflow.agentic.workflow import AwaitingApprovedAudio, PlanningRejected, build_bundle, create_agentic_plan, execute, resume_agentic_plan
from contentflow.agentic.artifact import review_artifact
from contentflow.channels import load_channel, resolve_brief
from contentflow.models import VideoPlan

CHANNEL = load_channel(ROOT, "ainsider")
BRIEF = resolve_brief(json.loads((ROOT / "content/brief.ainsider.example.json").read_text(encoding="utf-8")), CHANNEL)


def review(score=95, blockers=None):
    return {"score": score, "blocking_issues": blockers or [], "improvements": ["Improve pacing."], "rationale": "Test review"}


class FakeProvider:
    def __init__(self, *, reject_script=0, reject_visual=0, fail_role=None, transient_role=None, invalid_visual=False):
        self.roles = []
        self.reject_script = reject_script
        self.reject_visual = reject_visual
        self.fail_role = fail_role
        self.transient_role = transient_role
        self.invalid_visual = invalid_visual
        self.last_script_payload = None
        self.last_visual_payload = None

    def search(self, topic, objective):
        self.roles.append("web_research")
        return Reply("Evidence", 30, 20, [{"url": "https://example.com", "title": "Source"}], 1)

    def complete(self, role, prompt, payload, schema):
        self.roles.append(role)
        count = self.roles.count(role)
        if role == self.fail_role:
            raise RuntimeError("test provider failure")
        if role == self.transient_role and count == 1:
            raise TransientProviderError("temporary")
        if role == "ideas":
            result = {"candidates": [{"id": slug, "angle": slug, "hook": "Hook", "payoff": "Payoff",
                                      "visual_direction": "Illustrate", "source_ids": ["web-1"] if payload["evidence"] and payload["evidence"][0]["id"] == "web-1" else []}
                                     for slug in ["first", "second", "third"]]}
        elif role == "rank":
            result = {"rankings": [{"idea_id": slug, "relevance": score, "novelty": score, "hook": score,
                                    "payoff": score, "feasibility": score, "rationale": "Ranking"}
                                   for slug, score in [("first", 80), ("second", 95), ("third", 75)]]}
        elif role == "script":
            self.last_script_payload = payload
            result = {"headline": "Test headline", "narration": "Primera frase. Segunda frase.", "call_to_action": "Sigue aprendiendo", "claims": []}
        elif role == "script_review":
            result = review(99, ["Blocking issue"]) if count <= self.reject_script else review()
            if schema.get("title") == "ScriptAssessment":
                score = result.pop("score")
                result |= {name: {"score": score, "evidence": "Test evidence"} for name in
                           ("hook","clarity","grounding","pacing","payoff","brand_fit")}
        elif role == "visual":
            self.last_visual_payload = payload
            narration = "Changed" if self.invalid_visual and count == 1 else payload["approved_script"]["narration"]
            result = {"headline": "Test headline", "narration": narration, "scenes": [
                {"title": "Hook", "body": "First", "caption": narration, "durationSeconds": 10}]}
            if schema.get("title") == "VisualPlanDraft":
                result = {"scenes":[{"beatId":999 if self.invalid_visual and count == 1 else beat["beatId"],
                           "title":"Hook","body":"First","accent":"#B7FF3C","durationSeconds":10}
                           for beat in payload["beats"]]}
            elif schema.get("title") == "CreativePlanDraft":
                result.pop("narration")
                result["callToAction"] = "Follow"
                result["scenes"][0]["accent"] = "#B7FF3C"
        elif role == "visual_review":
            result = review(60) if count <= self.reject_visual else review()
        else:
            raise AssertionError(role)
        return Reply(json.dumps(result), 100, 50)


class GraphTests(unittest.TestCase):
    def config(self, **kwargs):
        return WorkflowConfig(model="fake", **kwargs)

    def generate(self, job, provider, **kwargs):
        return create_agentic_plan(ROOT, job, BRIEF, CHANNEL, self.config(**kwargs), provider)

    def test_audio_first_pauses_then_uses_exact_approved_marks(self):
        provider = FakeProvider()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "job"
            job.mkdir()
            recording = root / "public" / "voice.mp3"
            recording.parent.mkdir()
            recording.write_bytes(b"synthetic recording")
            with self.assertRaises(AwaitingApprovedAudio):
                self.generate(job, provider, audio_first=True)
            self.assertEqual(provider.roles, ["ideas", "rank", "script", "script_review"])
            script = (job / "script-for-approval.txt").read_bytes()
            audio = ApprovedAudio.model_validate({
                "approved": True, "channel_id": "ainsider",
                "script_sha256": hashlib.sha256(script).hexdigest(),
                "audio_sha256": hashlib.sha256(recording.read_bytes()).hexdigest(),
                "voiceover": "voice.mp3", "duration_seconds": 6.01,
                "word_timings": [
                    {"word": word, "start": index + 0.1, "end": index + 0.6}
                    for index, word in enumerate(script.decode().split())
                ],
            })
            with self.assertRaises(AwaitingApprovedAudio):
                resume_agentic_plan(job, provider)
            with self.assertRaisesRegex(ValueError, "exact script"):
                resume_agentic_plan(job, provider, root=root,
                                    approved_audio=audio.model_copy(update={"script_sha256": "0" * 64}))
            with patch("contentflow.agentic.audio.media_duration", return_value=6.01):
                recording.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "hash or measured duration"):
                    resume_agentic_plan(job, provider, root=root, approved_audio=audio)
                self.assertNotIn("visual", provider.roles)
                recording.write_bytes(b"synthetic recording")
                plan = resume_agentic_plan(job, provider, root=root, approved_audio=audio)
            self.assertEqual(provider.roles[-2:], ["visual", "visual_review"])
            self.assertEqual(provider.last_visual_payload["approved_audio_duration_seconds"], 6.01)
            self.assertEqual(plan.voiceover, "voice.mp3")
            self.assertEqual(plan.scenes[0].durationSeconds, 181 / 30)
            self.assertEqual(plan.scenes[0].wordTimings, audio.word_timings)

    def test_structured_wait_why_visual_contract_passes_template_ids(self):
        class GroundableProvider(FakeProvider):
            def complete(self, role, prompt, payload, schema):
                if role=="visual" and schema.get("title")=="GroundableVisualPlanDraft":
                    self.roles.append(role)
                    self.last_visual_payload=payload
                    self.assert_template_prompt = "local capabilities" in prompt
                    return Reply(json.dumps({"scenes":[{"beatId":b["beatId"],"title":"Phone",
                         "body":"Notification","durationSeconds":10,"accent":"#123456",
                         "visualTemplate":"phone"} for b in payload["beats"]]}),100,50)
                return super().complete(role,prompt,payload,schema)
        channel=load_channel(ROOT,"wait-why")
        brief=resolve_brief({"topic":"Fictional story","objective":"Explain"},channel)
        provider=GroundableProvider()
        with tempfile.TemporaryDirectory() as tmp:
            job=Path(tmp)
            plan=create_agentic_plan(ROOT,job,brief,channel,self.config(structured_visuals=True),provider)
            self.assertTrue(provider.assert_template_prompt)
            self.assertEqual(plan.scenes[0].visualTemplate,"phone")
            self.assertFalse(plan.asset_references())
            bundle=json.loads((job/"workflow.json").read_text(encoding="utf-8"))
            self.assertEqual(bundle["plan_contract"],"visual-beats-v3")

    def test_graph_happy_path_with_deterministic_ranking(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            provider = FakeProvider()
            plan = self.generate(job, provider)
            report = json.loads((job / "planning-report.json").read_text(encoding="utf-8"))
            self.assertEqual(provider.roles, ["ideas", "rank", "script", "script_review", "visual", "visual_review"])
            self.assertEqual(report["selected"]["id"], "second")
            self.assertEqual(plan.brandName, "AINSIDER")
            self.assertEqual(report["status"], "ready_for_render")
            self.assertEqual(json.loads((job / "usage.json").read_text(encoding="utf-8"))["attempted_requests"], 6)
            self.assertTrue((job / "checkpoints.sqlite").is_file())

    def test_two_revision_loops_and_blocker_overrides_high_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = FakeProvider(reject_script=1, reject_visual=1)
            self.generate(Path(tmp), provider)
            self.assertEqual(provider.roles.count("script"), 2)
            self.assertEqual(provider.roles.count("visual"), 2)
            self.assertIn("Blocking issue", provider.last_script_payload["previous_review"]["blocking_issues"])
            self.assertEqual(provider.last_visual_payload["previous_review"]["score"], 60)

    def test_script_rejection_never_generates_visual(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = FakeProvider(reject_script=10)
            with self.assertRaises(PlanningRejected):
                self.generate(Path(tmp), provider)
            self.assertNotIn("visual", provider.roles)
            self.assertEqual(provider.roles.count("script"), 2)

    def test_invalid_visual_is_repaired_without_model_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = FakeProvider(invalid_visual=True)
            self.generate(Path(tmp), provider)
            self.assertEqual(provider.roles.count("visual"), 2)
            self.assertEqual(provider.roles.count("visual_review"), 1)

    def test_visual_recovery_runs_only_visual_stages(self):
        bundle = build_bundle(ROOT, BRIEF, CHANNEL, self.config())
        bundle["recovery_initial_state"] = {
            "status":"running","script":{"headline":"Test headline","narration":"Primera frase. Segunda frase.",
                                           "call_to_action":"Follow","claims":[]},
            "script_reviews":[{"score":90,"passed":True,"blocking_issues":[]}],
            "script_attempts":1,"selected":{"id":"fixture"},"visual_attempts":0,
        }
        bundle["request_limit"] = 4
        with tempfile.TemporaryDirectory() as tmp:
            provider = FakeProvider()
            plan = execute(Path(tmp), bundle, provider)
            self.assertEqual(provider.roles, ["visual", "visual_review"])
            self.assertEqual(plan.narration, "Primera frase. Segunda frase.")
            usage = json.loads((Path(tmp)/"usage.json").read_text(encoding="utf-8"))
            self.assertEqual(usage["max_requests"], 4)

    def test_checkpoint_resume_only_repeats_failed_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            first = FakeProvider(fail_role="script_review")
            with self.assertRaises(RuntimeError):
                self.generate(job, first)
            next_provider = FakeProvider()
            plan = resume_agentic_plan(job, next_provider)
            self.assertEqual(next_provider.roles, ["script_review", "visual", "visual_review"])
            self.assertEqual(plan.headline, "Test headline")
            self.assertEqual(json.loads((job / "usage.json").read_text(encoding="utf-8"))["attempted_requests"], 7)
            third = FakeProvider()
            resume_agentic_plan(job, third)
            self.assertEqual(third.roles, [])

    def test_declared_factual_claim_without_evidence_is_blocked(self):
        class Ungrounded(FakeProvider):
            def complete(self, role, prompt, payload, schema):
                reply = super().complete(role, prompt, payload, schema)
                if role == "script":
                    data = json.loads(reply.content)
                    data["claims"] = [{"statement": "Unverified statistic", "kind": "fact", "source_ids": []}]
                    reply.content = json.dumps(data)
                return reply
        with tempfile.TemporaryDirectory() as tmp:
            provider = Ungrounded()
            with self.assertRaises(PlanningRejected):
                self.generate(Path(tmp), provider, max_script_revisions=0)
            self.assertNotIn("script_review", provider.roles)
            report = json.loads((Path(tmp) / "planning-report.json").read_text(encoding="utf-8"))
            self.assertIn("Declared factual claim lacks a source ID.", report["script_reviews"][0]["blocking_issues"])

    def test_request_budget_survives_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            provider = FakeProvider(reject_visual=1)
            with self.assertRaises(BudgetExceeded):
                self.generate(job, provider, max_calls=6)
            self.assertEqual(len(provider.roles), 6)
            other = FakeProvider()
            with self.assertRaises(BudgetExceeded):
                resume_agentic_plan(job, other)
            self.assertEqual(other.roles, [])

    def test_web_research_keeps_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            provider = FakeProvider()
            self.generate(job, provider, web_research=True)
            self.assertEqual(provider.roles[0], "web_research")
            report = json.loads((job / "planning-report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["evidence"][0]["url"], "https://example.com")
            self.assertEqual(json.loads((job / "usage.json").read_text(encoding="utf-8"))["web_tool_calls"], 1)

    def test_retry_attempt_counted(self):
        with tempfile.TemporaryDirectory() as tmp, patch("contentflow.agentic.providers.time.sleep"):
            provider = FakeProvider(transient_role="rank")
            self.generate(Path(tmp), provider)
            self.assertEqual(provider.roles.count("rank"), 2)
            self.assertEqual(json.loads((Path(tmp) / "usage.json").read_text(encoding="utf-8"))["attempted_requests"], 7)

    def test_cli_plan_only_calls_agentic_without_voice_or_render(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "CONTENTFLOW_MODEL": "fake"}, clear=True):
            root = Path(tmp)
            for directory in ("channels", "docs", "skills", "prompts"):
                shutil.copytree(ROOT / directory, root / directory)
            provider = FakeProvider()
            with patch("contentflow.agentic.workflow.OpenAIProvider", return_value=provider), patch("contentflow.__main__.synthesize") as voice, patch("contentflow.__main__.render") as render:
                job = run(parser().parse_args(["--brief", str(ROOT / "content/brief.ainsider.example.json"), "--workflow", "agentic", "--plan-only"]), root)
            voice.assert_not_called()
            render.assert_not_called()
            self.assertEqual(json.loads((job / "manifest.json").read_text(encoding="utf-8"))["status"], "planned")


class ArtifactTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg missing")
    def test_real_ffmpeg_fixture_passes_technical_gate(self):
        plan = VideoPlan.model_validate({
            "headline": "Technical fixture", "narration": "Test",
            "scenes": [{"title": "Test", "body": "Fixture", "caption": "Test", "durationSeconds": 5}]
        })
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=5", 
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=5", "-c:v", "libx264",
                            "-preset", "ultrafast", "-threads", "2", "-c:a", "aac", "-shortest", str(path)], 
                           check=True, timeout=60, capture_output=True)
            result = review_artifact(path, plan, True)
            self.assertEqual(result["decision"], "pass", result)
            self.assertIn("semantic_visual_quality", result["not_evaluated"])
            self.assertFalse(result["publication_authorized"])

    def test_technical_gate_rejects_missing_audio_and_wrong_resolution(self):
        plan = VideoPlan.model_validate_json((ROOT / "content/example.json").read_text(encoding="utf-8"))
        duration = sum(round(scene.durationSeconds * 30) for scene in plan.scenes) / 30
        with patch("contentflow.agentic.artifact.probe", return_value={"format": {"duration": duration}, "streams": [
            {"codec_type": "video", "width": 720, "height": 1280, "avg_frame_rate": "30/1"}]}), patch("contentflow.agentic.artifact.subprocess.run") as decode:
            decode.return_value.returncode = 0
            report = review_artifact(Path("test.mp4"), plan, True)
        self.assertEqual(report["decision"], "reject")
        self.assertIn("unexpected_missing_audio", report["blocking_issues"])
        self.assertIn("wrong_resolution", report["blocking_issues"])
        self.assertFalse(report["publication_authorized"])

if __name__ == "__main__":
    unittest.main()
