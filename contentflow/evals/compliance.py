"""Fail-closed review of declared publication evidence, not a rights or policy verifier.

The caller supplies the SHA-256 of the exact rendered artifact (use sha256_file)
and the complete destinations planned for publication. Each destination is a
JSON object with platform (youtube, instagram, or tiktok), account, visibility,
metadata (including the explicit boolean ai_label), and publish_at (an ISO-8601
time with offset or null for immediate). Metadata must contain the actual final
settings, captions, titles, and any other values that would be sent.

The evidence report repeats the artifact hash and records reviewer/reviewed_at,
inventory_complete, assets, claims_review, originality, ai_content,
destinations (with platform_review and ai_disclosure), and approval. Evidence
lists cite real review notes, licences, source records or other references; the
evaluator validates their presence and declared decisions only. Asset coverage
and factual coverage are attestations that a human must verify, not automatic
detection. Approval must name an approver/time and match the exact artifact and
all intended destination values. An inferred/assumed approval never suffices.

Only a pass makes publication_ready true. publication_authorized is always
false because this evaluation performs no publishing or external authorization.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from ..assets import sha256_file


OFFICIAL_SOURCES = {
    "youtube": [
        "https://support.google.com/youtube/answer/2801973",
        "https://support.google.com/youtube/answer/2797466",
        "https://support.google.com/youtube/answer/1311392",
        "https://support.google.com/youtube/answer/14328491",
    ],
    "instagram": [
        "https://www.meta.com/help/policies/2202628709913826/",
        "https://srt.facebook.com/help/instagram/477434105621119/",
        "https://about.fb.com/news/2024/02/labeling-ai-generated-images-on-facebook-instagram-and-threads/",
        "https://about.fb.com/news/2024/04/metas-approach-to-labeling-ai-generated-content-and-manipulated-media/",
    ],
    "tiktok": [
        "https://www.tiktok.com/community-guidelines/en/",
        "https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content",
        "https://support.tiktok.com/en/log-in-troubleshoot/troubleshooting/a-sound-was-removed-from-my-video",
    ],
}
AI_KINDS = {"none", "stylized_or_minor", "realistic_synthetic", "unknown"}
ASSET_KINDS = {"visual", "voice", "music", "sound_effect", "other"}
DESTINATION_FIELDS = ("platform", "account", "visibility", "metadata", "publish_at")


def _object(value):
    return value if isinstance(value, dict) else {}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _evidence(value):
    return isinstance(value, list) and bool(value) and all(_text(item) for item in value)


def _hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value) is not None


def _same_hash(a, b):
    return _hash(a) and _hash(b) and a.lower() == b.lower()


def _timestamp(value):
    if not _text(value):
        return False
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.utcoffset() is not None
    except ValueError:
        return False


def _destination(value):
    entry = _object(value)
    if not all(key in entry for key in DESTINATION_FIELDS):
        return None
    if not _text(entry["platform"]) or entry["platform"] not in OFFICIAL_SOURCES or not _text(entry["account"]) or not _text(entry["visibility"]):
        return None
    if not isinstance(entry["metadata"], dict) or type(entry["metadata"].get("ai_label")) is not bool:
        return None
    if entry["publish_at"] is not None and not _timestamp(entry["publish_at"]):
        return None
    try:
        # Compare actual JSON values exactly, including order of metadata lists.
        return json.dumps({key: entry[key] for key in DESTINATION_FIELDS}, sort_keys=True, allow_nan=False)
    except (ValueError, TypeError):
        return None


def _destinations(values, reviewed=False):
    if not isinstance(values, list) or not values:
        return None
    allowed = set(DESTINATION_FIELDS) | ({"platform_review", "ai_disclosure"} if reviewed else set())
    # All publish settings must be inside metadata, so unexpected top-level
    # options cannot pass approval without being bound to the exact values.
    if any(not isinstance(entry, dict) or set(entry) != allowed for entry in values):
        return None
    canonical = [_destination(entry) for entry in values]
    if any(entry is None for entry in canonical):
        return None
    identities = [(entry["platform"], entry["account"]) for entry in values]
    if len(set(identities)) != len(identities):
        return None
    return set(canonical)


def _check_assets(report, add):
    assets = report.get("assets")
    if report.get("inventory_complete") is not True or not isinstance(assets, list) or not assets:
        add("review_required", "asset_inventory", "Complete, nonempty rights inventory must be declared.")
    if not isinstance(assets, list):
        return
    ids = set()
    kinds = set()
    for index, value in enumerate(assets):
        asset = _object(value)
        name, kind = asset.get("id"), asset.get("kind")
        if not _text(name) or name in ids or not _text(kind) or kind not in ASSET_KINDS:
            add("review_required", "asset_identity", f"Asset {index + 1} needs a unique ID and recognized kind.")
        else:
            ids.add(name)
            kinds.add(kind)
        rights = asset.get("rights_status")
        if rights == "denied":
            add("block", "rights_denied", f"Asset {index + 1} has denied rights.")
        elif rights != "cleared" or not _evidence(asset.get("evidence")):
            add("review_required", "rights_unproven", f"Asset {index + 1} lacks declared cleared rights and supporting evidence.")
    usage = _object(report.get("asset_usage"))
    for kind in ("visual", "voice", "music", "sound_effect"):
        if type(usage.get(kind)) is not bool or usage.get(kind) != (kind in kinds):
            add("review_required", "asset_coverage", f"Explicit usage declaration and inventory disagree or are missing for {kind}.")


def _check_claims(report, add):
    review = _object(report.get("claims_review"))
    claims = review.get("claims")
    if review.get("complete") is not True or not isinstance(claims, list):
        add("review_required", "claim_inventory", "Review of all factual claims and calculations must be declared.")
    if not isinstance(claims, list):
        return
    if not claims and not _text(review.get("no_claims_reason")):
        add("review_required", "claim_inventory", "An empty claim inventory needs an explicit reason.")
    for index, value in enumerate(claims):
        claim = _object(value)
        if claim.get("status") == "false":
            add("block", "false_claim", f"Claim {index + 1} is declared false.")
        elif claim.get("status") != "verified" or not _text(claim.get("claim")) or not _evidence(claim.get("sources")):
            add("review_required", "claim_unverified", f"Claim {index + 1} needs declared verification and source evidence.")


def _check_originality(report, add):
    original = _object(report.get("originality"))
    if original.get("status") == "copied":
        add("block", "non_original", "Untransformed copying is declared in the originality review.")
    elif original.get("status") not in ("original", "transformed") or not _evidence(original.get("evidence")):
        add("review_required", "originality_unproven", "Originality or transformation requires an explicit evidence-backed review.")


def _check_ai(report, add):
    content = _object(report.get("ai_content"))
    for kind in ("visual", "voice", "other_audio"):
        if not _text(content.get(kind)) or content.get(kind) not in AI_KINDS - {"unknown"}:
            add("review_required", "ai_classification", f"Synthetic-media classification unknown or absent for {kind}.")
    if not _evidence(content.get("evidence")):
        add("review_required", "ai_classification", "Synthetic-media classifications need review evidence.")
    # YouTube disclosure examples distinguish cloning another person's voice from
    # cloning one's own; a generic synthetic voice requires reviewer judgment.
    if content.get("voice") == "realistic_synthetic" and content.get("voice_identity") not in ("generic", "self", "other_person"):
        add("review_required", "voice_identity", "Realistic synthetic narration needs an explicit identity classification.")
    return content


def _check_platform(entry, ai, add):
    platform = entry["platform"]
    review = _object(entry.get("platform_review"))
    status = review.get("status")
    if status == "block":
        add("block", "platform_rejected", "Declared platform policy review blocks this destination.", platform)
    elif status != "pass" or not _evidence(review.get("evidence")) or not _timestamp(review.get("reviewed_at")):
        add("review_required", "platform_review", "Dated platform-specific policy review and supporting evidence are required.", platform)
    policy_sources = review.get("sources")
    if not _evidence(policy_sources) or not set(policy_sources).intersection(OFFICIAL_SOURCES[platform]):
        add("review_required", "platform_sources", "Review must cite an applicable official platform source.", platform)
    violations = review.get("violations")
    if not isinstance(violations, list):
        add("review_required", "platform_violations", "An explicit platform violation inventory is required.", platform)
    else:
        for index, value in enumerate(violations):
            violation = _object(value)
            # A serious reported violation is never overridden by a passing score.
            if violation.get("severity") in ("serious", "critical", "severe", "high", "grave"):
                add("block", "serious_violation", f"Serious declared policy violation {index + 1}.", platform)
            else:
                add("review_required", "policy_violation", f"Unresolved or unclassified policy finding {index + 1}.", platform)

    disclosure = _object(entry.get("ai_disclosure"))
    decision, applied = disclosure.get("decision"), disclosure.get("applied")
    if decision not in ("required", "not_required") or type(applied) is not bool or not _text(disclosure.get("rationale")):
        add("review_required", "disclosure_unknown", "The disclosure decision, intended label and reason must be explicit.", platform)
        return
    # These are conservative local guardrails for cases explicitly covered by
    # platform examples, not automated declarations of platform compliance.
    realistic_visual = ai.get("visual") == "realistic_synthetic"
    realistic_audio = "realistic_synthetic" in (ai.get("voice"), ai.get("other_audio"))
    clear_label_case = realistic_visual or (platform in {"instagram", "tiktok"} and realistic_audio)
    if platform == "youtube" and ai.get("voice_identity") == "other_person" and ai.get("voice") == "realistic_synthetic":
        clear_label_case = True
    if clear_label_case and decision != "required":
        add("block", "disclosure_policy_conflict", "Declared decision conflicts with the conservative realistic-synthetic-media disclosure guardrail.", platform)
    if decision == "required" and not applied:
        add("block", "disclosure_missing", "The declared required AI disclosure has not been applied to the intended metadata.", platform)
    if entry["metadata"]["ai_label"] is not applied:
        add("block", "disclosure_metadata_mismatch", "Declared disclosure does not match the intended destination label.", platform)


def evaluate_compliance(report: dict, artifact_sha256: str, expected_destinations: list[dict]) -> dict:
    """Evaluate declared evidence and exact approval; yield JSON-ready reasons.

    asset_usage explicitly declares whether visual, voice, music and sound_effect
    appear. Assets need an id, kind, rights_status and evidence. Claims need a
    complete inventory with verified source evidence (or no_claims_reason).
    Originality declares original/transformed/copied, with evidence. AI content
    classifies visual, voice and other_audio; realistic speech also records
    voice_identity as generic/self/other_person. A platform review records
    pass/review_required/block, reviewed_at, official sources, evidence and a
    violations list. AI disclosure declares required/not_required/unknown,
    rationale and applied, tied to the normalized metadata.ai_label. No source,
    fact, licence, identity, approver, legal right or platform setting is
    independently authenticated by this function.
    """
    reasons = []

    def add(status, code, message, destination=None):
        reasons.append({"status": status, "code": code, "message": message, "destination": destination})

    report = _object(report)
    if not _same_hash(report.get("artifact_sha256"), artifact_sha256):
        add("block", "artifact_mismatch", "Evidence must be bound to the exact rendered artifact SHA-256.")
    if not _text(report.get("reviewer")) or not _timestamp(report.get("reviewed_at")):
        add("review_required", "review_identity", "A named reviewer and review date with timezone are required.")
    _check_assets(report, add)
    _check_claims(report, add)
    _check_originality(report, add)
    ai = _check_ai(report, add)

    expected = _destinations(expected_destinations)
    reviewed = _destinations(report.get("destinations"), reviewed=True)
    if expected is None:
        add("review_required", "destination_contract", "Provide a nonempty, exact destination specification with explicit AI label.")
    if reviewed is None or reviewed != expected:
        add("review_required", "destination_mismatch", "Platform reviews must match every intended destination and its metadata.")
    for entry in report.get("destinations", []) if isinstance(report.get("destinations"), list) else []:
        if _destination(entry) is not None:
            _check_platform(entry, ai, add)
        else:
            review = _object(_object(entry).get("platform_review"))
            violations = review.get("violations")
            if review.get("status") == "block" or (isinstance(violations, list) and any(
                    _object(finding).get("severity") in ("serious", "critical", "severe", "high", "grave") for finding in violations)):
                add("block", "serious_violation", "A malformed destination still reports a blocking policy finding.")

    approval = _object(report.get("approval"))
    approval_matches = (approval.get("approved") is True and _same_hash(approval.get("artifact_sha256"), artifact_sha256)
                        and _text(approval.get("approver")) and _timestamp(approval.get("approved_at"))
                        and expected is not None and _destinations(approval.get("destinations")) == expected)
    if approval_matches and _timestamp(report.get("reviewed_at")):
        approval_date = datetime.fromisoformat(approval["approved_at"].replace("Z", "+00:00"))
        review_date = datetime.fromisoformat(report["reviewed_at"].replace("Z", "+00:00"))
        approval_matches = approval_date >= review_date
    if not approval_matches:
        add("review_required", "approval_missing_or_changed", "Explicit approval must match the artifact and each final destination, account, visibility, metadata and schedule.")

    status = "block" if any(reason["status"] == "block" for reason in reasons) else ("review_required" if reasons else "pass")
    platforms = sorted({entry["platform"] for entry in expected_destinations if _destination(entry) is not None}) if isinstance(expected_destinations, list) else []
    return {"scope": "declared_publication_evidence", "status": status, "publication_ready": status == "pass",
            "publication_authorized": False, "approval_matches": bool(approval_matches), "artifact_sha256": artifact_sha256,
            "reasons": reasons, "official_sources": {platform: OFFICIAL_SOURCES[platform] for platform in platforms},
            "not_evaluated": ["actual_rights_or_licence_validity", "independent_fact_check", "actual_synthetic_media_detection",
                              "independent_originality_detection", "authenticity_of_reviewer_or_approval", "live_platform_state"]}
