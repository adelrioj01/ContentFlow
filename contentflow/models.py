"""Versioned contracts for creative briefs and render-ready video plans."""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
Unit = Annotated[float, Field(ge=0, le=1)]
Size = Annotated[float, Field(gt=0, le=1)]
VisualTemplate = Literal["phone", "products", "receipts", "conversation", "calendar", "ledger", "reaction", "payoff"]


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


class StoryLayer(Contract):
    """An independently composited image, positioned in normalized frame coordinates."""

    image: NonEmpty
    x: Unit
    y: Unit
    width: Size
    height: Size
    endX: Unit | None = None
    endY: Unit | None = None
    presentation: Literal["portrait"] | None = None
    # Position of the contact plane, relative to the layer's height.
    contactShadow: Unit | None = None
    revealAtWord: int | None = Field(default=None, ge=1)

    _validate_image = field_validator("image")(asset_path)

    @model_validator(mode="after")
    def check_bounds(self):
        if (max(self.x, self.endX if self.endX is not None else self.x) + self.width > 1 + 1e-9
                or max(self.y, self.endY if self.endY is not None else self.y) + self.height > 1 + 1e-9):
            raise ValueError("story layers must fit inside the frame at both ends of a move")
        if self.presentation and self.contactShadow is not None:
            raise ValueError("a framed portrait is not a grounded stage object")
        return self


class GraphicLabel(Contract):
    label: Annotated[str, StringConstraints(min_length=1, max_length=28)]
    value: Annotated[str, StringConstraints(min_length=1, max_length=18)]
    # One-based caption word whose appearance supports this exact label.
    # Old plans omit the cue and retain their original immediate display.
    revealAtWord: int | None = Field(default=None, ge=1)


class StoryGraphic(Contract):
    """Bound, deterministic graphic; no generated media or arbitrary HTML."""
    kind: Literal["phone", "receipts", "calendar", "ledger", "stack", "bricks"]
    x: Unit
    y: Unit
    width: Size
    height: Size
    count: int = Field(default=1, ge=1, le=3)
    labels: list[GraphicLabel] = Field(default_factory=list, max_length=3)
    countRevealAtWord: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def check_bounds(self):
        if self.x + self.width > 1 + 1e-9 or self.y + self.height > 1 + 1e-9:
            raise ValueError("story graphic must fit inside the frame")
        return self


class WordTiming(Contract):
    word: NonEmpty
    start: float = Field(ge=0)
    end: float = Field(gt=0)

    @model_validator(mode="after")
    def check_interval(self):
        if self.end <= self.start or len(self.word.split()) != 1:
            raise ValueError("word timing must have one word and a positive interval")
        return self


class Scene(Contract):
    title: NonEmpty
    body: NonEmpty
    durationSeconds: float = Field(ge=0.5, le=180)
    accent: Color = "#B7FF3C"
    image: str | None = None
    caption: NonEmpty | None = None
    layout: Literal["story"] | None = None
    layers: list[StoryLayer] | None = Field(default=None, max_length=32)
    captionWords: Literal[1, 2] | None = None
    captionY: Unit | None = None
    wordTimings: list[WordTiming] | None = None
    visualTemplate: VisualTemplate | None = None
    graphic: StoryGraphic | None = None

    _validate_image = field_validator("image")(asset_path)

    @model_validator(mode="after")
    def check_story(self):
        if any(value is not None for value in (self.layers, self.captionWords, self.captionY, self.wordTimings, self.visualTemplate, self.graphic)) and self.layout != "story":
            raise ValueError("story layout is required for story layers and caption options")
        if self.wordTimings is not None:
            if not self.caption or [item.word for item in self.wordTimings] != self.caption.split():
                raise ValueError("word timings must match the scene caption in order")
            previous_end = 0.0
            for item in self.wordTimings:
                if item.start < previous_end or item.end > self.durationSeconds + 1e-9:
                    raise ValueError("word timings must be ordered, non-overlapping and inside the scene")
                previous_end = item.end
        cues = [item.revealAtWord for item in self.layers or ()]
        if self.graphic:
            cues.extend(item.revealAtWord for item in self.graphic.labels)
            cues.append(self.graphic.countRevealAtWord)
        if any(cue is not None and (not self.caption or cue > len(self.caption.split())) for cue in cues):
            raise ValueError("visual reveal cues must refer to an existing caption word")
        return self


class FollowCta(Contract):
    """Optional final shot button. Audio plays from its entrance, including any pre-roll."""

    label: NonEmpty = "Follow"
    confirmedLabel: NonEmpty = "Following"
    durationSeconds: float = Field(default=1.5, ge=0.5, le=3)
    confirmAfterSeconds: float = Field(default=0.67, gt=0)
    audio: str | None = None
    audioVolume: Unit = 0.2

    _validate_audio = field_validator("audio")(asset_path)

    @model_validator(mode="after")
    def check_confirmation(self):
        if self.confirmAfterSeconds >= self.durationSeconds:
            raise ValueError("follow confirmation must occur before the button ends")
        return self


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
    followCta: FollowCta | None = None

    _validate_assets = field_validator("voiceover", "music")(asset_path)

    @model_validator(mode="after")
    def check_duration(self):
        if not 5 <= sum(scene.durationSeconds for scene in self.scenes) <= 180:
            raise ValueError("video duration must be between 5 and 180 seconds")
        if self.followCta and self.followCta.durationSeconds > self.scenes[-1].durationSeconds:
            raise ValueError("follow CTA must fit within the last scene")
        captions = [scene.caption for scene in self.scenes]
        if any(captions):
            if not all(captions):
                raise ValueError("supply narration captions for all scenes or none")
            if " ".join(" ".join(captions).split()) != " ".join(self.narration.split()):
                raise ValueError("scene captions must concatenate to the narration")
        return self

    def render_props(self) -> dict:
        return self.model_dump(exclude_none=True, exclude={"schema_version"})

    def asset_references(self, include_voice: bool = True) -> list[str]:
        paths = [self.music, *(scene.image for scene in self.scenes)]
        paths.extend(layer.image for scene in self.scenes for layer in scene.layers or ())
        if self.followCta:
            paths.append(self.followCta.audio)
        if include_voice:
            paths.append(self.voiceover)
        return list(dict.fromkeys(value for value in paths if value))
