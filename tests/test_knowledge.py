from __future__ import annotations

from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from contentflow.knowledge import Corpus, KnowledgeIndex, SourceKind, build_corpus
from contentflow.knowledge.__main__ import main
from contentflow.knowledge.evaluation import EvalCase, Expected, evaluate, load_cases
from contentflow.knowledge.sources import MAX_SOURCE_BYTES

ROOT = Path(__file__).resolve().parents[1]


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.profile("wait-why", "Wait Why", "Johnny humor, curious economics", "Guide about Johnny and the calendar.")
        self.profile("ainsider", "AInsider", "Tecnolog\u00eda e inteligencia artificial", "Facts and hypotheses; explain useful tools.")

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        return path

    def profile(self, channel, brand, audience, guide):
        profile = {"schema_version": "1.0", "channel_id": channel, "profile_version": "1.0.0",
                   "brand_name": brand, "brand_tagline": "Learning", "handle": "@internal-account-handle",
                   "audience": audience, "language": "en", "tone": "Natural and concise", "target_duration_seconds": 60,
                   "elevenlabs_voice_id_env": "ELEVENLABS_EXAMPLE_VOICE_ID"}
        self.write(f"channels/{channel}.json", json.dumps(profile))
        self.write(f"channels/{channel}.md", f"# {brand}\n\n## Editorial\n\n{guide}\n")

    def episode(self, name="001-story", *, approved=True):
        relative = f"content/episodes/wait-why/{name}"
        marker = "explicitly approved by user" if approved else "not explicitly approved by user"
        self.write(f"{relative}/script.md", f"# Past episode\n\nScript v2 - {marker} (fixture)\n\n"
                                           "Johnny receives three payment reminders.\n")
        return relative

    def asset_manifest(self, preview_path="channel-assets/wait-why/characters/jonatan-perfil.png"):
        # None of these binary paths exist in the fixture; the index must only
        # ingest metadata and must not materialize/fetch any of the media.
        manifest = {"schema_version": "1.0", "channel_id": "wait-why", "assets": [
            {"id": "jonatan-perfil", "kind": "character", "source": "legacy/johnny.png", "sha256": "1" * 64,
             "purpose": "local_preview", "rights_status": "pending_review", "provenance": "Original character sheet",
             "public_path": preview_path, "width": 384, "height": 512},
            {"id": "episode-017-reference", "kind": "reference_video", "source": "legacy/reference.mp4", "sha256": "2" * 64,
             "purpose": "reference_only", "rights_status": "pending_review", "provenance": "Review-only episode reference"},
        ]}
        self.write("channels/wait-why.assets.json", json.dumps(manifest))
        return manifest

    def test_scoped_retrieval_and_mixed_corpus_rejected(self):
        ww = build_corpus(self.root, "wait-why")
        ai = build_corpus(self.root, "ainsider")
        self.assertTrue(KnowledgeIndex(ww).search("Johnny"))
        self.assertEqual(KnowledgeIndex(ai).search("Johnny"), [])
        self.assertEqual(KnowledgeIndex(ai).search("calendar"), [])
        mixed = Corpus("wait-why", ww.chunks + ai.chunks, ww.sources + ai.sources)
        with self.assertRaisesRegex(ValueError, "Mixed-channel"):
            KnowledgeIndex(mixed)
        for invalid in ("../ainsider", "WAIT-WHY", "wait/why", "", "..", "wait\\why"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                build_corpus(self.root, invalid)

    def test_never_ingests_environment_output_other_channel_or_unapproved_history(self):
        self.write(".env", "SENTINEL_ENV_FORBIDDEN")
        self.write("out/evals/private.md", "SENTINEL_OUT_FORBIDDEN")
        self.write("channels/shared-secrets.md", "SENTINEL_SHARED_FORBIDDEN")
        approved = self.episode()
        unapproved = self.episode("002-unapproved", approved=False)
        self.write(f"{unapproved}/script.md", "# Private\n\nScript v2 - not explicitly approved by user\n\nSENTINEL_DRAFT_FORBIDDEN")
        self.write(f"{approved}/outputs/private.md", "SENTINEL_OUTPUTS_FORBIDDEN")
        self.write(f"{approved}/work/raw-provider-log.md", "SENTINEL_LOG_FORBIDDEN")
        self.write("content/episodes/ainsider/001-other/script.md", "# Foreign\n\nScript v2 - explicitly approved by user\n\nSENTINEL_FOREIGN_FORBIDDEN")
        corpus = build_corpus(self.root, "wait-why")
        content = "\n".join(chunk.text for chunk in corpus.chunks)
        self.assertNotIn("FORBIDDEN", content)
        self.assertIn("three payment reminders", content)
        self.assertNotIn("internal-account-handle", content)
        self.assertNotIn("VOICE_ID", content)
        self.assertTrue(any("no recorded script approval marker" in note for note in corpus.skipped))
        self.assertEqual({source.path for source in corpus.sources}, {"channels/wait-why.json", "channels/wait-why.md", f"{approved}/script.md"})
        no_history = build_corpus(self.root, "wait-why", include_history=False)
        self.assertFalse(any(c.source.kind == SourceKind.SCRIPT for c in no_history.chunks))

    def test_sensitive_projection_and_credential_queries(self):
        episode = self.episode()
        self.write(f"{episode}/script.md", "# Example\n\nScript v2 - explicitly approved by user\n\n"
                   "A useful calendar example.\n\n"
                   "- User-specified voice: TEST_VOICE_NON_SECRET_MARKER\n"
                   "OPENAI_API_KEY=TEST_ASSIGNMENT_NON_SECRET_MARKER\n"
                   "API key:\n\nTEST_NEXT_LINE_NON_SECRET_MARKER\n\n"
                   "Visit [example](https://example.invalid/path?secret=TEST_URL_NON_SECRET_MARKER)\n\n"
                   "````text\nTEST_FENCE_NON_SECRET_MARKER\n```\nTEST_NESTED_FENCE_NON_SECRET_MARKER\n````\n\n"
                   "-----BEGIN PRIVATE KEY-----\nTEST_PEM_NON_SECRET_MARKER\n-----END PRIVATE KEY-----\n\n"
                   "Another useful detail.\n")
        self.write(f"{episode}/work/loop-produccion.md", "# Review\n\n## Sources\n\nTEST_LOG_NON_SECRET_MARKER\n\n"
                   "## Independent reviewer - script v2 recheck\n\nCorrect the display after payment.\n\n"
                   "## 2026-01-01 - final production and review\n\n"
                   "Provider ID: TEST_PROVIDER_NON_SECRET_MARKER\n\nFinal rendering: Correct the exit action.\n")
        corpus = build_corpus(self.root, "wait-why")
        content = "\n".join(chunk.title + chunk.text for chunk in corpus.chunks)
        self.assertNotIn("NON_SECRET_MARKER", content)
        self.assertIn("external link omitted", content)
        self.assertIn("Another useful detail", content)
        self.assertIn("Correct the display after payment", content)
        self.assertIn("Correct the exit action", content)
        index = KnowledgeIndex(corpus)
        for query in ("API key", "ELEVENLABS_API_KEY", "Bearer test", "OPENAI_API_KEY"):
            with self.subTest(query=query):
                self.assertEqual(index.search(query), [])

    def test_provenance_hash_and_line_locators_change_with_source(self):
        first = build_corpus(self.root, "wait-why")
        second = build_corpus(self.root, "wait-why")
        self.assertEqual(first.sha256, second.sha256)
        self.assertEqual([c.id for c in first.chunks], [c.id for c in second.chunks])
        guide = next(c for c in first.chunks if c.source.kind == SourceKind.GUIDE)
        raw = (self.root / guide.source.path).read_bytes()
        self.assertEqual(guide.source.sha256, sha256(raw).hexdigest())
        self.assertEqual(guide.locator, "L5-L5")
        self.assertIn(guide.text, raw.decode("utf-8").splitlines()[4])
        self.write("channels/wait-why.md", "# New guide\n\nDifferent narrative.\n")
        changed = build_corpus(self.root, "wait-why")
        self.assertNotEqual(first.sha256, changed.sha256)
        self.assertFalse(any(c.id == guide.id for c in changed.chunks))

    def test_manifest_lookup_aliases_and_limits_without_binary_access(self):
        self.asset_manifest()
        index = KnowledgeIndex(build_corpus(self.root, "wait-why"))
        hit = index.search("Johnny side profile character", kind="asset", top_k=1)[0].to_dict()
        self.assertEqual(hit["asset_id"], "jonatan-perfil")
        self.assertEqual(hit["source"]["locator"], "/assets/0")
        self.assertEqual(hit["asset_metadata"]["rights_status"], "pending_review")
        self.assertEqual(hit["asset_metadata"]["source_sha256"], "1" * 64)
        reference = index.search("episode-017-reference", kind="asset", top_k=1)[0].chunk
        self.assertEqual(reference.asset_id, "episode-017-reference")
        filtered = index.search("episode-017-reference", kind="asset", local_preview_only=True)
        self.assertFalse(any(hit.chunk.asset_id == reference.asset_id for hit in filtered))
        with self.assertRaises(ValueError):
            index.search("Johnny", local_preview_only=True)

    def test_manifest_channel_and_path_validation(self):
        self.asset_manifest("channel-assets/ainsider/characters/jonatan.png")
        with self.assertRaisesRegex(ValueError, "another channel"):
            build_corpus(self.root, "wait-why")
        data = self.asset_manifest()
        data["assets"][0]["source"] = "../../other.png"
        self.write("channels/wait-why.assets.json", json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Unsafe relative"):
            build_corpus(self.root, "wait-why")
        data["assets"][0]["source"] = ".env"
        self.write("channels/wait-why.assets.json", json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Restricted content|Unsafe relative"):
            build_corpus(self.root, "wait-why")
        data = self.asset_manifest()
        data["channel_id"] = "ainsider"
        self.write("channels/wait-why.assets.json", json.dumps(data))
        with self.assertRaisesRegex(ValueError, "mis-scoped"):
            build_corpus(self.root, "wait-why")

    def test_source_links_rejected_even_when_target_inside_repository(self):
        target = self.root / "channels" / "wait-why.md"
        real_is_symlink = Path.is_symlink

        def fake_is_symlink(self):
            return self == target or real_is_symlink(self)

        # Deterministic test on Windows too (actual symlink creation may be
        # prohibited by the user's managed workspace permissions).
        with patch.object(Path, "is_symlink", fake_is_symlink):
            with self.assertRaisesRegex(ValueError, "Linked knowledge sources"):
                build_corpus(self.root, "wait-why")

    def test_source_bytes_and_kind_limits(self):
        self.write("channels/wait-why.md", "x" * (MAX_SOURCE_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "size policy"):
            build_corpus(self.root, "wait-why")
        (self.root / "channels" / "wait-why.md").write_bytes(b"not text\x00")
        with self.assertRaisesRegex(ValueError, "text or size"):
            build_corpus(self.root, "wait-why")

    def test_stable_ranking_and_bounded_context(self):
        self.asset_manifest()
        index = KnowledgeIndex(build_corpus(self.root, "wait-why"))
        a = index.search("Johnny character profile calendar")
        b = index.search("Johnny character profile calendar")
        self.assertEqual(a, b)
        context = index.context("Johnny character profile calendar", max_chars=1000)
        compact = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        self.assertLessEqual(len(compact), 1000)
        self.assertEqual(context["generation_requests"], 0)
        self.assertGreater(context["omitted_for_budget"], 0)
        self.assertTrue(all("sha256" in item["source"] for item in context["items"]))
        with self.assertRaises(ValueError):
            index.context("Johnny", max_chars=999)
        for invalid in (0, 21, True, 2.5):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                index.search("Johnny", top_k=invalid)
        for invalid in ("", "   ", "x" * 601):
            with self.assertRaises(ValueError):
                index.search(invalid)
        self.assertEqual(index.search("the and of"), [])

    def test_bilingual_lexical_query(self):
        index = KnowledgeIndex(build_corpus(self.root, "ainsider"))
        hits = index.search("hechos e hip\u00f3tesis", kind="guide")
        self.assertTrue(hits)
        self.assertIn("Facts and hypotheses", hits[0].chunk.text)

    def test_offline_eval_negative_positive_and_stale_labels(self):
        positive = EvalCase("p", "wait-why", "Johnny calendar", SourceKind.GUIDE, "public",
                            (Expected("channels/wait-why.md", text_contains="Johnny"),), False)
        negative = EvalCase("n", "ainsider", "Johnny", SourceKind.GUIDE, "public", (), True)
        result = evaluate(self.root, [positive, negative], public_only=True)
        self.assertEqual(result["passed_cases"], 2)
        self.assertEqual(result["mrr_at_k"], 1.0)
        self.assertEqual(result["negative_pass_rate"], 1.0)
        stale = EvalCase("s", "wait-why", "missing", SourceKind.GUIDE, "local",
                         (Expected("missing.md", text_contains="not here"),), False)
        with self.assertRaisesRegex(ValueError, "Gold label matches no indexed chunk"):
            evaluate(self.root, [stale])
        with self.assertRaises(ValueError):
            load_cases(self.root, "../other.jsonl")

    def test_cli_inspect_is_read_only(self):
        before = set(self.root.rglob("*"))
        with redirect_stdout(io.StringIO()) as output:
            code = main(["inspect", "--channel", "wait-why"], root=self.root)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["generation_requests"], 0)
        self.assertEqual(before, set(self.root.rglob("*")))

    def test_real_portable_dataset_regression(self):
        cases = load_cases(ROOT, "evals/datasets/knowledge.v1.jsonl")
        report = evaluate(ROOT, cases, public_only=True)
        self.assertEqual(report["case_count"], 21)
        self.assertEqual(report["passed_cases"], report["case_count"])
        self.assertEqual(report["generation_requests"], 0)


if __name__ == "__main__":
    unittest.main()
