"""Approved audio input and frame-aligned visual beats."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from ..drafts import narration_beats
from ..media import media_duration
from ..models import Contract, WordTiming, asset_path

Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class ApprovedAudio(Contract):
    approved: Literal[True]
    channel_id: str
    script_sha256: Digest
    audio_sha256: Digest
    voiceover: str
    duration_seconds: float = Field(ge=5, le=180)
    word_timings: list[WordTiming] = Field(min_length=1)

    _safe_path = field_validator("voiceover")(asset_path)

    @model_validator(mode="after")
    def check_timeline(self):
        cursor = 0.0
        for word in self.word_timings:
            if word.start < cursor or word.end > self.duration_seconds:
                raise ValueError("Approved word marks must be ordered and within the recording.")
            cursor = word.end
        return self

    def verify_script(self, narration: str, channel_id: str) -> None:
        if self.channel_id != channel_id or self.script_sha256 != hashlib.sha256(narration.encode("utf-8")).hexdigest():
            raise ValueError("The audio approval must reference this exact script and channel.")
        if [word.word for word in self.word_timings] != narration.split():
            raise ValueError("The approved word marks must cover the entire script in order.")

    def verify_recording(self, root: Path) -> None:
        public = (root / "public").resolve()
        recording = (public / self.voiceover).resolve()
        if not recording.is_relative_to(public) or not recording.is_file():
            raise ValueError("Approved recording must exist inside public/.")
        with recording.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != self.audio_sha256 or abs(media_duration(recording, "audio") - self.duration_seconds) > 0.001:
            raise ValueError("The approved recording hash or measured duration has changed.")

    def beats(self, narration: str, max_words: int) -> list[dict]:
        beats = []
        start_frame = start_word = end_word = 0
        total_frames = math.ceil(self.duration_seconds * 30)
        preferred = narration_beats(narration, max_words)
        for index, beat in enumerate(preferred):
            end_word += len(beat["spoken"].split())
            marks = self.word_timings[start_word:end_word]
            if index == len(preferred) - 1:
                end_frame = total_frames
            else:
                end_frame = max(start_frame + 15, math.ceil(marks[-1].end * 30 - 1e-9))
                if end_frame > total_frames - 15 or end_frame / 30 > self.word_timings[end_word].start:
                    # A frame boundary cannot split a spoken word. Extend this beat.
                    continue
            beats.append({
                "beatId": len(beats) + 1,
                "spoken": " ".join(word.word for word in marks),
                "start_seconds": start_frame / 30,
                "end_seconds": end_frame / 30,
                "suggested_seconds": (end_frame - start_frame) / 30,
                "word_timings": [word.model_dump() for word in marks],
            })
            start_frame, start_word = end_frame, end_word
        return beats
