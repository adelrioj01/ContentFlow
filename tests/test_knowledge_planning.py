from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from contentflow.__main__ import SetupError, parser, run
from contentflow.agentic.contracts import WorkflowConfig
from contentflow.agentic.providers import Reply
from contentflow.agentic.workflow import (PlanningRejected, build_bundle, create_agentic_plan, execute,
                                          resume_agentic_plan)
from contentflow.channels import load_channel, resolve_brief
from contentflow.knowledge.planning import (ROLE_GUARD, build_planning_context, reference_for_role,
                                            validate_planning_context)
from test_agentic import FakeProvider

ROOT = Path(__file__).resolve().parents[1]


class RecordingProvider(FakeProvider):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.payloads = []

    def complete(self, role, prompt, payload, schema):
        self.payloads.append((role, prompt, deepcopy(payload)))
        return super().complete(role, prompt, payload, schema)


def rehash(context):
    content = {key: value for key, value in context.items() if key != "context_sha256"}
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    context["context_sha256"] = sha256(canonical.encode("utf-8")).hexdigest()


class PlanningKnowledgeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        for name in ("wait-why.json", "wait-why.md", "wait-why.assets.json", "ainsider.json", "ainsider.md"):
            path = self.repo / "channels" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / "channels" / name).read_bytes())
        self.script = self.repo / "content/episodes/wait-why/001-fixture/script.md"
        self.script.parent.mkdir(parents=True)
        self.script.write_text("# Historical fixture\n\nScript v2 - explicitly approved by user\n\n"
                               "Johnny shows his phone and a monthly payment calendar. UNIQUE_HISTORICAL_LINE.\n",
                               encoding="utf-8")
        self.feedback = self.script.parent / "work/loop-produccion.md"
        self.feedback.parent.mkdir()
        self.feedback.write_text("# Past review\n\n## Independent reviewer - script v2 recheck\n\n"
                                 "Johnny's phone calendar payment amounts need clearer labels. UNIQUE_REVIEW_LINE.\n", encoding="utf-8")
        self.channel = load_channel(self.repo, "wait-why")
        self.brief = resolve_brief({"topic": "Johnny phone character profile",
                                    "objective": "Explain monthly payment calendar with clear labels"}, self.channel)
        self.config = WorkflowConfig(model="fake")

    def context(self, **kwargs):
        return build_planning_context(self.repo, "wait-why", self.brief, **kwargs)

    def job(self):
        job = self.repo / "fake-job"
        job.mkdir()
        return job

    def test_artifact_defaults_determinism_scope_and_budget(self):
        context = self.context()
        self.assertEqual(context, self.context())
        self.assertEqual(context["generation_requests"], 0)
        self.assertEqual(context["channel_id"], "wait-why")
        kinds = {item["source"]["kind"] for item in context["items"]}
        self.assertEqual(kinds, {"script", "feedback", "asset"})
        encoded = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        self.assertLessEqual(len(encoded), 6000)
        self.assertNotIn(str(self.repo), encoded)
        self.assertNotIn("preview_path", encoded)
        self.assertNotIn("source_path", encoded)
        self.assertEqual(validate_planning_context(context, "wait-why", self.brief), context)
        with self.assertRaises(ValueError):
            validate_planning_context(context, "ainsider", self.brief)
        changed = self.brief.model_copy(update={"objective": "Different objective"})
        with self.assertRaises(ValueError):
            validate_planning_context(context, "wait-why", changed)
        small = self.context(max_chars=1000)
        self.assertLessEqual(len(json.dumps(small, ensure_ascii=False, separators=(",", ":"))), 1000)
        self.assertGreater(small["omitted_for_budget"], 0)

    def test_recomputed_checksum_cannot_bypass_scope_or_sensitive_record_guard(self):
        context = self.context()
        altered = deepcopy(context)
        item = next(item for item in altered["items"] if item["source"]["kind"] == "script")
        item["source"]["path"] = "content/episodes/ainsider/001-fixture/script.md"
        rehash(altered)
        with self.assertRaisesRegex(ValueError, "mis-scoped"):
            validate_planning_context(altered, "wait-why", self.brief)
        altered = deepcopy(context)
        altered["items"][0]["excerpt"] = "API key: TEST_NON_SECRET_VALUE"
        rehash(altered)
        with self.assertRaisesRegex(ValueError, "mis-scoped"):
            validate_planning_context(altered, "wait-why", self.brief)
        altered = deepcopy(context)
        altered["items"][0]["excerpt"] = "C:/Users/Example/private.txt"
        rehash(altered)
        with self.assertRaises(ValueError):
            validate_planning_context(altered, "wait-why", self.brief)

    def test_empty_channel_history_does_not_repeat_system_guide(self):
        channel = load_channel(self.repo, "ainsider")
        brief = resolve_brief({"topic": "AI tools", "objective": "Explain their uses"}, channel)
        context = build_planning_context(self.repo, "ainsider", brief)
        self.assertEqual(context["items"], [])
        self.assertEqual(reference_for_role(context, "script")["items"], [])

    def test_fake_graph_separates_reference_data_from_system_prompt_and_claim_evidence(self):
        context = self.context()
        provider = RecordingProvider()
        job = self.job()
        plan = create_agentic_plan(ROOT, job, self.brief, self.channel, self.config, provider,
                                    knowledge_context=context)
        self.assertEqual(plan.headline, "Test headline")
        self.assertEqual(provider.roles, ["ideas", "rank", "script", "script_review", "visual", "visual_review"])
        for role, prompt, payload in provider.payloads:
            expected = reference_for_role(context, role)
            if expected is None:
                self.assertNotIn("retrieved_reference", payload)
                self.assertNotIn(ROLE_GUARD, prompt)
            else:
                self.assertEqual(payload["retrieved_reference"], expected)
                self.assertIn(ROLE_GUARD, prompt)
                self.assertNotIn("UNIQUE_HISTORICAL_LINE", prompt)
                self.assertNotIn("UNIQUE_REVIEW_LINE", prompt)
            if "evidence" in payload:
                self.assertEqual(payload["evidence"], [])
        saved = json.loads((job / "workflow.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["knowledge_context"], context)
        usage = json.loads((job / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(usage["attempted_requests"], 6)  # fake calls only

    def test_tampering_fails_before_ledger_and_provider(self):
        context = self.context()
        bundle = build_bundle(ROOT, self.brief, self.channel, self.config, knowledge_context=context)
        bundle["knowledge_context"]["items"][0]["excerpt"] += " altered"
        provider = RecordingProvider()
        job = self.job()
        with self.assertRaisesRegex(ValueError, "checksum"):
            execute(job, bundle, provider)
        self.assertEqual(provider.roles, [])
        self.assertFalse((job / "usage.sqlite").exists())

    def test_resume_reuses_byte_equivalent_reference_packet_not_new_corpus(self):
        context = self.context()
        job = self.job()
        failing = RecordingProvider(fail_role="visual")
        with self.assertRaisesRegex(RuntimeError, "test provider failure"):
            create_agentic_plan(ROOT, job, self.brief, self.channel, self.config, failing, knowledge_context=context)
        previous_visual = next(payload["retrieved_reference"] for role, _, payload in failing.payloads if role == "visual")
        self.feedback.write_text("# Changed review\n\n## Independent reviewer - script v2 recheck\n\n"
                                 "Completely changed knowledge since checkpoint.\n", encoding="utf-8")
        self.assertNotEqual(context["corpus_sha256"], self.context()["corpus_sha256"])
        resumed = RecordingProvider()
        with patch("contentflow.knowledge.planning.build_corpus", side_effect=AssertionError("Must not re-retrieve")):
            plan = resume_agentic_plan(job, resumed)
        self.assertEqual(plan.headline, "Test headline")
        self.assertEqual(resumed.roles, ["visual", "visual_review"])
        self.assertEqual(resumed.payloads[0][2]["retrieved_reference"], previous_visual)

    def test_historical_chunk_cannot_satisfy_fact_source_contract(self):
        context = self.context()

        class BadClaimProvider(RecordingProvider):
            def complete(self, role, prompt, payload, schema):
                if role == "script":
                    self.roles.append(role)
                    ref = payload["retrieved_reference"]["items"][0]["source"]["chunk_id"]
                    return Reply(json.dumps({"headline": "Misused history", "narration": "Old amount is a new fact.",
                                             "call_to_action": "Follow", "claims": [{"statement": "Wrong source",
                                             "kind": "fact", "source_ids": [ref]}]}), 10, 10)
                return super().complete(role, prompt, payload, schema)

        provider = BadClaimProvider()
        with self.assertRaises(PlanningRejected):
            create_agentic_plan(ROOT, self.job(), self.brief, self.channel,
                                 WorkflowConfig(model="fake", max_script_revisions=0), provider, knowledge_context=context)
        self.assertNotIn("visual", provider.roles)

    def test_no_opt_in_preserves_existing_request_shape_and_saved_workflow(self):
        job = self.job()
        provider = RecordingProvider()
        create_agentic_plan(ROOT, job, self.brief, self.channel, self.config, provider)
        saved = json.loads((job / "workflow.json").read_text(encoding="utf-8"))
        self.assertNotIn("knowledge_context", saved)
        self.assertTrue(all("retrieved_reference" not in payload and ROLE_GUARD not in prompt
                            for _, prompt, payload in provider.payloads))

    def test_cli_dry_run_builds_context_but_never_calls_provider_or_writes_job(self):
        brief = self.repo / "brief.json"
        brief.write_text(json.dumps({"channel_id": "wait-why", "topic": "Johnny phone", "objective": "Explain calendar"}),
                         encoding="utf-8")
        args = parser().parse_args(["--brief", str(brief), "--workflow", "agentic", "--plan-only",
                                    "--retrieve-knowledge", "--dry-run"])
        with patch("contentflow.agentic.workflow.OpenAIProvider", side_effect=AssertionError("No provider")):
            with redirect_stdout(io.StringIO()) as output:
                self.assertIsNone(run(args, self.repo))
        self.assertIn("Frozen local knowledge context validated", output.getvalue())
        self.assertFalse((self.repo / "out").exists())

    def test_cli_scope_restrictions(self):
        brief = self.repo / "brief.json"
        brief.write_text(json.dumps({"channel_id": "wait-why", "topic": "Johnny", "objective": "Explain"}), encoding="utf-8")
        for options in (["--brief", str(brief), "--retrieve-knowledge", "--plan-only", "--dry-run"],
                        ["--brief", str(brief), "--workflow", "agentic", "--retrieve-knowledge", "--dry-run"],
                        ["--resume-job", str(self.repo / "fake"), "--retrieve-knowledge", "--dry-run"]):
            with self.subTest(options=options), self.assertRaises(SetupError):
                run(parser().parse_args(options), self.repo)


if __name__ == "__main__":
    unittest.main()
