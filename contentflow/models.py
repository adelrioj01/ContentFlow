"""Versioned contracts for creative briefs and render-ready video plans."""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def asset_path(value: str | None) -> str | None:
    if value is None:
        return None
    path = PurePosixPath(value)
    if not value or path.is_absolute() or "\\" in value or ":" in value or any(p in {"..", "."} for p in path.parts):
        raise ValueError("asset must be a relative path inside public/")
    return value


class Brief(Contract):
    schema_version: Literal["1.0"] = "1.0"
    topic: NonEmpty
    audience: NonEmpty
    objective: NonEmpty
    language: NonEmpty = "es"
    target_duration_seconds: float = Field(default=30, ge=5, le=180)
    brand_name: NonEmpty
    brand_tagline: str = ""
    handle: NonEmpty
    tone: NonEmpty = "clear, engaging and direct"
    source_notes: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class Scene(Contract):
    title: NonEmpty
    body: NonEmpty
    durationSeconds: float = Field(ge=0.5, le=180)
    accent: Color = "#B7FF3C"
    image: str | None = None
    caption: NonEmpty | None = None

    _validate_image = field_validator("image")(asset_path)


class VideoPlan(Contract):
    schema_version: Literal["1.0"] = "1.0"
    headline: NonEmpty
    narration: NonEmpty
    scenes: list[Scene] = Field(min_length=1, max_length=60)
    voiceover: str | None = None
    voiceVolume: float = Field(default=1, ge=0, le=1)
    music: str | None = None
    musicVolume: float = Field(default=0.08, ge=0, le=1)
    handle: NonEmpty = "@AInsider"
    callToAction: NonEmpty = "Sígueme para más"
    brandName: NonEmpty = "AINSIDER"
    brandTagline: str = "IA PRÁCTICA"

    _validate_assets = field_validator("voiceover", "music")(asset_path)

    @model_validator(mode="after")
    def check_duration(self):
        if not 5 <= sum(scene.durationSeconds for scene in self.scenes) <= 180:
            raise ValueError("video duration must be between 5 and 180 seconds")
        captions = [scene.caption for scene in self.scenes]
        if any(captions):
            if not all(captions):
                raise ValueError("supply narration captions for all scenes or none")
            if " ".join(" ".join(captions).split()) != " ".join(self.narration.split()):
                raise ValueError("scene captions must concatenate to the narration")
        return self

    def render_props(self) -> dict:
        return self.model_dump(exclude_none=True, exclude={"schema_version"})
