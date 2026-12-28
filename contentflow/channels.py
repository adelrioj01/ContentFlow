"""Load versioned editorial profiles and resolve per-channel brief defaults."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .models import Brief, Contract, NonEmpty, VideoPlan

ChannelId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]
VoiceEnv = Annotated[str, StringConstraints(pattern=r"^ELEVENLABS_[A-Z0-9_]+_VOICE_ID$")]
Version = Annotated[str, StringConstraints(pattern=r"^\d+\.\d+(?:\.\d+)?$")]


class ChannelProfile(Contract):
    schema_version: Literal["1.0"] = "1.0"
    channel_id: ChannelId
    profile_version: Version
    brand_name: NonEmpty
    brand_tagline: str = ""
    handle: NonEmpty
    audience: NonEmpty
    language: NonEmpty = "es"
    tone: NonEmpty
    target_duration_seconds: float = Field(ge=5, le=180)
    elevenlabs_voice_id_env: VoiceEnv
    elevenlabs_model_id: NonEmpty | None = None


class ChannelBrief(Contract):
    schema_version: Literal["1.0"] = "1.0"
    channel_id: ChannelId | None = None
    topic: NonEmpty
    objective: NonEmpty
    audience: NonEmpty | None = None
    language: NonEmpty | None = None
    tone: NonEmpty | None = None
    target_duration_seconds: float | None = Field(default=None, ge=5, le=180)
    brand_name: NonEmpty | None = None
    brand_tagline: str | None = None
    handle: NonEmpty | None = None
    source_notes: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class ChannelContext:
    profile: ChannelProfile
    guide: str

    @property
    def guide_sha256(self) -> str:
        return sha256(self.guide.encode("utf-8")).hexdigest()


def load_channel(root: Path, channel_id: str) -> ChannelContext:
    if not isinstance(channel_id, str) or len(channel_id) > 64 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", channel_id):
        raise ValueError("Invalid channel ID; use a lowercase slug.")
    directory = (root / "channels").resolve()
    profile_path = (directory / f"{channel_id}.json").resolve()
    guide_path = (directory / f"{channel_id}.md").resolve()
    if not all(path.is_relative_to(directory) and path.is_file() for path in (profile_path, guide_path)):
        raise ValueError(f"Unknown or incomplete channel: {channel_id}")
    profile = ChannelProfile.model_validate_json(profile_path.read_text(encoding="utf-8"))
    if profile.channel_id != channel_id:
        raise ValueError("Channel profile ID does not match its filename.")
    guide = guide_path.read_text(encoding="utf-8")
    if not guide.strip():
        raise ValueError("Channel editorial guide is empty.")
    return ChannelContext(profile, guide)


def resolve_brief(raw: dict, channel: ChannelContext | None) -> Brief:
    if channel is None:
        return Brief.model_validate(raw)
    candidate = ChannelBrief.model_validate(raw)
    profile = channel.profile
    if candidate.channel_id is not None and candidate.channel_id != profile.channel_id:
        raise ValueError("Brief channel does not match the selected channel.")
    identity = ("brand_name", "brand_tagline", "handle")
    for field in identity:
        value = getattr(candidate, field)
        if value is not None and value != getattr(profile, field):
            raise ValueError(f"Brief identity conflicts with the channel: {field}")
    defaults = profile.model_dump(include=set(identity) | {"audience", "language", "tone", "target_duration_seconds"})
    explicit = candidate.model_dump(exclude_none=True, exclude={"channel_id"})
    return Brief.model_validate(defaults | explicit)


def verify_plan_channel(plan: VideoPlan, channel: ChannelContext) -> None:
    p = channel.profile
    if (plan.brandName, plan.brandTagline, plan.handle) != (p.brand_name, p.brand_tagline, p.handle):
        raise ValueError("Existing plan branding does not match the selected channel.")


def resolve_voice_id(explicit: str | None, provider: str, channel: ChannelContext | None) -> str | None:
    if explicit:
        return explicit
    if provider != "elevenlabs":
        return None
    if channel:
        return os.getenv(channel.profile.elevenlabs_voice_id_env) or None
    return os.getenv("ELEVENLABS_VOICE_ID") or None
