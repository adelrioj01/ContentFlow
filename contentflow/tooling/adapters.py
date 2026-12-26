"""Allowlisted project metadata tools; no raw provider errors or asset bytes.

Network metadata is registered only with an operator-supplied probe (the live
entrypoint uses the existing read-only ElevenLabs adapter explicitly). No tool
can generate, spend, write assets, publish, load secrets or accept a path.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Annotated, Callable, Literal

from pydantic import Field, StringConstraints

from ..channels import ChannelContext, load_channel
from .registry import ChannelSlug, Effect, ToolArguments, ToolDefinition, ToolOutput, ToolRegistry


CHANNEL_PROFILE = "contentflow.channel.profile"
ASSET_INVENTORY = "contentflow.channel.asset_inventory"
PROVIDER_READINESS = "contentflow.providers.readiness"
ELEVENLABS_METADATA = "contentflow.elevenlabs.voice_metadata"
LOCAL_TOOLS = frozenset({CHANNEL_PROFILE, ASSET_INVENTORY, PROVIDER_READINESS})
MAX_MANIFEST_BYTES = 1_048_576
MAX_GUIDE_BYTES = 1_048_576
ShortText = Annotated[str, StringConstraints(max_length=1024)]
AssetSlug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=128)]
AssetKind = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$", max_length=64)]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class ProfileResult(ToolOutput):
    channel_id: ChannelSlug
    profile_version: ShortText
    brand_name: ShortText
    brand_tagline: ShortText
    handle: ShortText
    audience: ShortText
    language: ShortText
    tone: ShortText
    target_duration_seconds: float = Field(ge=5, le=180)
    guide_sha256: Digest


class AssetInventoryArguments(ToolArguments):
    kind: AssetKind | None = None
    max_assets: int = Field(default=40, ge=1, le=100)


class AssetMetadata(ToolOutput):
    asset_id: AssetSlug
    kind: AssetKind
    purpose: Literal["local_preview", "reference_only"]
    rights_status: Literal["pending_review"]
    width: int | None = Field(default=None, ge=1, le=16384)
    height: int | None = Field(default=None, ge=1, le=16384)


class AssetInventoryResult(ToolOutput):
    channel_id: ChannelSlug
    status: Literal["manifest_only", "not_available"]
    manifest_sha256: Digest | None
    catalog_total: int = Field(ge=0, le=2000)
    preview_total: int = Field(ge=0, le=2000)
    reference_only_total: int = Field(ge=0, le=2000)
    matching_preview_assets: int = Field(ge=0, le=2000)
    assets: list[AssetMetadata] = Field(max_length=100)
    truncated: bool
    bytes_verified: Literal[False] = False
    publication_authorized: Literal[False] = False


class ProviderReadinessResult(ToolOutput):
    channel_id: ChannelSlug
    openai_key_configured: bool
    openai_model_configured: bool
    elevenlabs_key_configured: bool
    elevenlabs_voice_configured: bool
    vidiq_adapter: Literal["not_integrated"] = "not_integrated"
    provider_access_verified: Literal[False] = False
    generation_requests: Literal[0] = 0


class ElevenLabsMetadataResult(ToolOutput):
    channel_id: ChannelSlug
    status: Literal["verified", "not_verified", "missing_configuration"]
    http_status: int | None = Field(default=None, ge=100, le=599)
    generation_requests: Literal[0] = 0
    billing_or_generation_verified: Literal[False] = False


def _channel_directory(root: Path) -> Path:
    root = root.resolve()
    directory = (root / "channels").resolve()
    if not directory.is_relative_to(root) or not directory.is_dir():
        raise ValueError("Invalid project channel directory.")
    return directory


def _configured_channel(root: Path, channel_id: str) -> ChannelContext:
    directory = _channel_directory(root)
    for suffix in (".json", ".md"):
        path = (directory / f"{channel_id}{suffix}").resolve()
        if not path.is_relative_to(directory) or not path.is_file() or path.stat().st_size > MAX_GUIDE_BYTES:
            raise ValueError("Invalid channel metadata.")
    return load_channel(root, channel_id)


def _profile(root: Path, args: ToolArguments) -> dict:
    ctx = _configured_channel(root, args.channel_id)
    # Do not expose the voice environment variable name, voice ID, or raw guide.
    return ctx.profile.model_dump(include=set(ProfileResult.model_fields) - {"guide_sha256"}) | {
        "guide_sha256": ctx.guide_sha256,
    }


def _assets(root: Path, args: AssetInventoryArguments) -> dict:
    _configured_channel(root, args.channel_id)
    directory = _channel_directory(root)
    path = (directory / f"{args.channel_id}.assets.json").resolve()
    if not path.is_relative_to(directory):
        raise ValueError("Asset manifest escapes channel directory.")
    if not path.exists():
        return {"channel_id": args.channel_id, "status": "not_available", "manifest_sha256": None,
                "catalog_total": 0, "preview_total": 0, "reference_only_total": 0,
                "matching_preview_assets": 0, "assets": [], "truncated": False}
    if not path.is_file() or path.stat().st_size > MAX_MANIFEST_BYTES:
        raise ValueError("Invalid asset manifest.")
    raw = path.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("schema_version") != "1.0" or data.get("channel_id") != args.channel_id:
        raise ValueError("Invalid asset manifest namespace.")
    entries = data.get("assets")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 2000:
        raise ValueError("Invalid asset manifest entries.")
    allowed = []
    identifiers = set()
    preview_total = 0
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Invalid asset manifest record.")
        # Explicit fields only; no source/public path, file content, voice or video.
        item = AssetMetadata.model_validate({"asset_id": entry.get("id"), "kind": entry.get("kind"),
                                           "purpose": entry.get("purpose"), "rights_status": entry.get("rights_status"),
                                           "width": entry.get("width"), "height": entry.get("height")})
        if item.asset_id in identifiers:
            raise ValueError("Duplicate asset ID.")
        identifiers.add(item.asset_id)
        if item.purpose == "local_preview":
            preview_total += 1
            if args.kind is None or item.kind == args.kind:
                allowed.append(item)
    allowed.sort(key=lambda item: item.asset_id)
    return {"channel_id": args.channel_id, "status": "manifest_only", "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "catalog_total": len(entries), "preview_total": preview_total, "reference_only_total": len(entries) - preview_total,
            "matching_preview_assets": len(allowed), "assets": [item.model_dump() for item in allowed[:args.max_assets]],
            "truncated": len(allowed) > args.max_assets}


def _readiness(root: Path, args: ToolArguments) -> dict:
    channel = _configured_channel(root, args.channel_id)
    # Boolean configuration state, never values. No automatic .env loads or
    # authentication calls. vidIQ is not connected to the Python pipeline yet.
    return {"channel_id": args.channel_id, "openai_key_configured": bool(os.getenv("OPENAI_API_KEY")),
            "openai_model_configured": bool(os.getenv("CONTENTFLOW_MODEL")),
            "elevenlabs_key_configured": bool(os.getenv("ELEVENLABS_API_KEY")),
            "elevenlabs_voice_configured": bool(os.getenv(channel.profile.elevenlabs_voice_id_env))}


def _probe_voice(probe: Callable[[str], dict], root: Path, args: ToolArguments) -> dict:
    _configured_channel(root, args.channel_id)
    result = probe(args.channel_id)
    # Discard everything else, including raw SDK error strings and body fields.
    return {"channel_id": args.channel_id, "status": result.get("status"), "http_status": result.get("http_status")}


def build_registry(root: Path, *, voice_probe: Callable[[str], dict] | None = None) -> ToolRegistry:
    root = Path(root).resolve()
    definitions = [
        ToolDefinition(CHANNEL_PROFILE, "Read channel editorial profile metadata and guide hash (not raw guide).",
                       Effect.LOCAL_READ, ToolArguments, ProfileResult, lambda args: _profile(root, args)),
        ToolDefinition(ASSET_INVENTORY, "List the channel's catalog metadata for local-preview assets. No file paths or bytes; no rights clearance.",
                       Effect.LOCAL_READ, AssetInventoryArguments, AssetInventoryResult, lambda args: _assets(root, args)),
        ToolDefinition(PROVIDER_READINESS, "Check whether provider configuration is present in the process environment; no authentication or paid calls.",
                       Effect.LOCAL_READ, ToolArguments, ProviderReadinessResult, lambda args: _readiness(root, args)),
    ]
    if voice_probe is not None:
        definitions.append(ToolDefinition(ELEVENLABS_METADATA, "Explicitly enabled read-only ElevenLabs voice metadata check; no generation or billing check.",
                                          Effect.NETWORK_READ, ToolArguments, ElevenLabsMetadataResult,
                                          lambda args: _probe_voice(voice_probe, root, args)))
    return ToolRegistry(definitions)
