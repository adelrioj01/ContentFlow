"""Technical audiovisual gate for the actual MP4, separate from plan critique."""
from __future__ import annotations

import math
import subprocess
from fractions import Fraction
from pathlib import Path

from ..media import media_environment, probe
from ..models import VideoPlan


def review_artifact(path: Path, plan: VideoPlan, expect_audio: bool) -> dict:
    blockers = []
    measurements = {}
    try:
        data = probe(path)
        streams = data.get("streams", [])
        video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
        audio = any(stream.get("codec_type") == "audio" for stream in streams)
        duration = float(data["format"]["duration"])
        expected = sum(round(scene.durationSeconds * 30) for scene in plan.scenes) / 30
        measurements.update(duration_seconds=duration, expected_seconds=expected, has_audio=audio)
        if not video:
            blockers.append("missing_video_stream")
        else:
            width, height = video.get("width"), video.get("height")
            fps = float(Fraction(video.get("avg_frame_rate", "0/1")))
            measurements.update(width=width, height=height, fps=fps)
            if (width, height) != (1080, 1920):
                blockers.append("wrong_resolution")
            if abs(fps - 30) > 0.05:
                blockers.append("wrong_frame_rate")
        if expect_audio and not audio:
            blockers.append("unexpected_missing_audio")
        if not math.isfinite(duration) or abs(duration - expected) > 0.5:
            blockers.append("duration_mismatch")
        decoded = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(path),
                                  "-f", "null", "-"], capture_output=True, timeout=300, env=media_environment())
        if decoded.returncode:
            blockers.append("decode_failure")
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError, subprocess.SubprocessError):
        blockers.append("inspection_failed")
    return {"scope": "technical_artifact_only", "decision": "reject" if blockers else "pass",
            "blocking_issues": blockers, "measurements": measurements,
            "not_evaluated": ["semantic_visual_quality", "caption_word_alignment", "audio_intelligibility",
                              "silence_and_loudness", "factual_integrity", "rights_and_disclosures"],
            "publication_authorized": False}
