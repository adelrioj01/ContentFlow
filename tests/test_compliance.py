import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

from contentflow.evals.compliance import OFFICIAL_SOURCES, evaluate_compliance, sha256_file


DIGEST = "a" * 64
REVIEWED = "2026-01-01T10:00:00+00:00"
APPROVED = "2026-01-01T11:00:00+00:00"


def fixture(platforms=("youtube", "instagram", "tiktok")):
    destinations = [{"platform": platform, "account": f"{platform}-account", "visibility": "public",
                     "metadata": {"title": "Fixture", "caption": "Demo", "ai_label": False},
                     "publish_at": "2026-01-02T18:00:00+00:00"} for platform in platforms]
    reviewed = [dict(copy.deepcopy(destination), platform_review={"status": "pass", "reviewed_at": REVIEWED,
                "evidence": ["Human reviewer checked against the applicable guidance"],
                "sources": OFFICIAL_SOURCES[destination["platform"]], "violations": []},
                ai_disclosure={"decision": "not_required", "applied": False, "rationale": "Animated fictional characters and original voice"})
                for destination in destinations]
    report = {"artifact_sha256": DIGEST, "reviewer": "reviewer-1", "reviewed_at": REVIEWED, "inventory_complete": True,
              "asset_usage": {"visual": True, "voice": True, "music": False, "sound_effect": True},
              "assets": [{"id": "drawing", "kind": "visual", "rights_status": "cleared", "evidence": ["Creator-owned art record"]},
                         {"id": "narration", "kind": "voice", "rights_status": "cleared", "evidence": ["Voice permission record"]},
                         {"id": "pop", "kind": "sound_effect", "rights_status": "cleared", "evidence": ["Original procedural effect record"]}],
              "claims_review": {"complete": True, "claims": [{"claim": "2 + 2 = 4", "status": "verified", "sources": ["Recomputed example"]}]},
              "originality": {"status": "original", "evidence": ["Review of source design and script"]},
              "ai_content": {"visual": "stylized_or_minor", "voice": "none", "other_audio": "none", "evidence": ["Human review of actual media"]},
              "destinations": reviewed, "approval": {"approved": True, "artifact_sha256": DIGEST,
                  "approver": "channel-owner", "approved_at": APPROVED, "destinations": copy.deepcopy(destinations)}}
    return report, destinations


def codes(result):
    return {reason["code"] for reason in result["reasons"]}


class ComplianceTests(unittest.TestCase):
    def test_exact_review_and_approval_pass_without_authorizing_publication(self):
        report, destinations = fixture()
        result = evaluate_compliance(report, DIGEST, destinations)
        self.assertEqual(result["status"], "pass")
        self.assertTrue(result["publication_ready"])
        self.assertTrue(result["approval_matches"])
        self.assertFalse(result["publication_authorized"])
        self.assertEqual(result["reasons"], [])
        self.assertEqual(set(result["official_sources"]), {"youtube", "instagram", "tiktok"})
        self.assertIn("actual_rights_or_licence_validity", result["not_evaluated"])
        self.assertIn("authenticity_of_reviewer_or_approval", result["not_evaluated"])

    def test_severe_platform_violation_cannot_be_averaged_away(self):
        report, destinations = fixture()
        report["destinations"][1]["platform_review"]["violations"] = [{"severity": "serious", "description": "Policy violation"}]
        result = evaluate_compliance(report, DIGEST, destinations)
        self.assertEqual(result["status"], "block")
        self.assertFalse(result["publication_ready"])
        self.assertIn("serious_violation", codes(result))

    def test_denied_rights_false_claim_and_copying_block(self):
        for field in ("rights_denied", "false_claim", "non_original"):
            with self.subTest(field=field):
                report, destinations = fixture()
                if field == "rights_denied":
                    report["assets"][1]["rights_status"] = "denied"
                    report["inventory_complete"] = False  # Still block known violation.
                elif field == "false_claim":
                    report["claims_review"]["complete"] = False
                    report["claims_review"]["claims"][0]["status"] = "false"
                else:
                    report["originality"]["status"] = "copied"
                result = evaluate_compliance(report, DIGEST, destinations)
                self.assertEqual(result["status"], "block")
                self.assertIn(field, codes(result))

    def test_unknown_or_absent_rights_and_claim_evidence_require_review(self):
        report, destinations = fixture()
        report["assets"][1]["rights_status"] = "unknown"
        report["assets"].append({"id": "unlicensed-music", "kind": "music", "rights_status": "cleared", "evidence": []})
        report["asset_usage"]["music"] = True
        report["claims_review"]["claims"][0]["sources"] = []
        report["ai_content"]["voice"] = "unknown"
        report["originality"]["evidence"] = []
        result = evaluate_compliance(report, DIGEST, destinations)
        self.assertEqual(result["status"], "review_required")
        self.assertFalse(result["publication_ready"])
        self.assertTrue({"rights_unproven", "claim_unverified", "ai_classification", "originality_unproven"} <= codes(result))

    def test_asset_inventory_and_claim_coverage_need_explicit_attestation(self):
        report, destinations = fixture()
        report["assets"] = [report["assets"][0]]
        report["claims_review"]["claims"] = []
        result = evaluate_compliance(report, DIGEST, destinations)
        self.assertEqual(result["status"], "review_required")
        self.assertTrue({"asset_coverage", "claim_inventory"} <= codes(result))
        report["asset_usage"].update(voice=False, sound_effect=False)
        report["claims_review"]["no_claims_reason"] = "A fictional animation with no factual statements or numerical claims."
        self.assertEqual(evaluate_compliance(report, DIGEST, destinations)["status"], "pass")

    def test_hash_binding_and_streamed_digest(self):
        report, destinations = fixture()
        result = evaluate_compliance(report, "b" * 64, destinations)
        self.assertEqual(result["status"], "block")
        self.assertIn("artifact_mismatch", codes(result))
        self.assertFalse(result["approval_matches"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.mp4"
            content = b"chunked" * 200_000
            path.write_bytes(content)
            self.assertEqual(sha256_file(path), hashlib.sha256(content).hexdigest())

    def test_realistic_synthetic_voice_requires_label_on_meta_and_tiktok(self):
        for platform in ("instagram", "tiktok"):
            with self.subTest(platform=platform):
                report, destinations = fixture((platform,))
                report["ai_content"].update(voice="realistic_synthetic", voice_identity="generic")
                result = evaluate_compliance(report, DIGEST, destinations)
                self.assertEqual(result["status"], "block")
                self.assertIn("disclosure_policy_conflict", codes(result))
                report["destinations"][0]["ai_disclosure"].update(decision="required", applied=False)
                self.assertIn("disclosure_missing", codes(evaluate_compliance(report, DIGEST, destinations)))
                destinations[0]["metadata"]["ai_label"] = True
                report["destinations"][0]["metadata"]["ai_label"] = True
                report["destinations"][0]["ai_disclosure"]["applied"] = True
                report["approval"]["destinations"][0]["metadata"]["ai_label"] = True
                self.assertEqual(evaluate_compliance(report, DIGEST, destinations)["status"], "pass")

    def test_generic_voice_youtube_requires_review_decision_other_identity_requires_label(self):
        report, destinations = fixture(("youtube",))
        report["ai_content"].update(voice="realistic_synthetic", voice_identity="generic")
        report["destinations"][0]["ai_disclosure"]["rationale"] = "Reviewer checked the platform rule for generic narration."
        self.assertEqual(evaluate_compliance(report, DIGEST, destinations)["status"], "pass")
        report["ai_content"]["voice_identity"] = "other_person"
        self.assertIn("disclosure_policy_conflict", codes(evaluate_compliance(report, DIGEST, destinations)))
        report["ai_content"]["voice_identity"] = "unknown"
        self.assertIn("voice_identity", codes(evaluate_compliance(report, DIGEST, destinations)))

    def test_disclosure_unknown_or_metadata_mismatch_blocks_readiness(self):
        report, destinations = fixture(("youtube",))
        report["destinations"][0]["ai_disclosure"]["decision"] = "unknown"
        self.assertEqual(evaluate_compliance(report, DIGEST, destinations)["status"], "review_required")
        report["destinations"][0]["ai_disclosure"].update(decision="not_required", applied=True)
        result = evaluate_compliance(report, DIGEST, destinations)
        self.assertEqual(result["status"], "block")
        self.assertIn("disclosure_metadata_mismatch", codes(result))

    def test_approval_is_explicit_and_exact_for_every_destination_field(self):
        changes = {"account": "different-account", "visibility": "private", "publish_at": None,
                   "metadata": {"title": "Edited", "ai_label": False}}
        for field, value in changes.items():
            with self.subTest(field=field):
                report, destinations = fixture()
                report["approval"]["destinations"][0][field] = value
                result = evaluate_compliance(report, DIGEST, destinations)
                self.assertFalse(result["approval_matches"])
                self.assertFalse(result["publication_ready"])
                self.assertIn("approval_missing_or_changed", codes(result))
        report, destinations = fixture()
        report["approval"]["approved"] = False
        self.assertEqual(evaluate_compliance(report, DIGEST, destinations)["status"], "review_required")
        report["approval"]["approved"] = True
        report["approval"]["approved_at"] = "2025-01-01T00:00:00Z"
        self.assertFalse(evaluate_compliance(report, DIGEST, destinations)["approval_matches"])
        report, destinations = fixture()
        destinations[0]["thumbnail"] = "unbound-setting"
        self.assertIn("destination_contract", codes(evaluate_compliance(report, DIGEST, destinations)))

    def test_destination_reviews_are_not_inherited_and_need_official_sources(self):
        report, destinations = fixture()
        report["destinations"].pop()
        result = evaluate_compliance(report, DIGEST, destinations)
        self.assertIn("destination_mismatch", codes(result))
        report, destinations = fixture(("instagram",))
        report["destinations"][0]["platform_review"]["sources"] = OFFICIAL_SOURCES["youtube"]
        self.assertIn("platform_sources", codes(evaluate_compliance(report, DIGEST, destinations)))

    def test_review_is_channel_independent_and_malformed_inputs_fail_closed(self):
        for channel in ("wait-why", "ainsider", "another-channel"):
            report, destinations = fixture(("youtube",))
            report["channel_id"] = channel
            self.assertTrue(evaluate_compliance(report, DIGEST, destinations)["publication_ready"])
        for report, destinations in (({}, []), (None, [{}]), ({"destinations": [{"platform": []}]}, [None]),
                                     ({"assets": [{"kind": []}], "inventory_complete": True, "ai_content": {"voice": []}}, [])):
            result = evaluate_compliance(report, DIGEST, destinations)
            self.assertFalse(result["publication_ready"])
            self.assertFalse(result["publication_authorized"])


if __name__ == "__main__":
    unittest.main()
