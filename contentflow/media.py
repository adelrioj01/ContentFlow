"""Local media checks and Remotion invocation (no shell interpolation)."""
from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path

from .models import VideoPlan


def probe(path: Path) -> dict:
    process = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        check=True, capture_output=True, text=True, timeout=30,
    )
    return json.loads(process.stdout)


def media_duration(path: Path, expected_stream: str) -> float:
    data = probe(path)
    if not any(s.get("codec_type") == expected_stream for s in data.get("streams", [])):
        raise ValueError(f"Missing {expected_stream} stream: {path.name}")
    seconds = float(data["format"]["duration"])
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Media duration must be finite and positive.")
    return seconds


def fit_to_audio(plan: VideoPlan, seconds: float) -> VideoPlan:
    # Fit the single continuous narration to the scene timeline; timing remains approximate.
    # Allocate integer frames, with at least 15 frames per scene.
    target = math.ceil(seconds * 30)
    minimum = 15
    minimums = [minimum] * len(plan.scenes)
    if plan.followCta:
        minimums[-1] = max(minimum, math.ceil(plan.followCta.durationSeconds * 30))
    if target < sum(minimums) or not 150 <= target <= 5400:
        raise ValueError("Narration must be 5–180 seconds and fit all scenes.")
    if any(scene.wordTimings is not None for scene in plan.scenes):
        # Explicit timestamps refer to the audio itself. Never stretch them by
        # redistributing scenes; allow the deliberate tail of a final CTA.
        planned = sum(round(scene.durationSeconds * 30) for scene in plan.scenes)
        cursor = 0
        for scene in plan.scenes:
            if scene.wordTimings and cursor / 30 + scene.wordTimings[-1].end > seconds + 1 / 30:
                raise ValueError("Word timings exceed the narration; align again before rendering.")
            cursor += round(scene.durationSeconds * 30)
        allowance = math.ceil(plan.followCta.durationSeconds * 30) if plan.followCta else 1
        if target > planned or planned - target > allowance:
            raise ValueError("Explicit word timings need a matching audio duration; align again before rendering.")
        return plan
    weights = [len(s.caption.split()) if s.caption else s.durationSeconds for s in plan.scenes]
    remaining = target - sum(minimums)
    allocations = [remaining * w / sum(weights) for w in weights]
    frames = [minimums[i] + math.floor(x) for i, x in enumerate(allocations)]
    for i in sorted(range(len(frames)), key=lambda i: allocations[i] % 1, reverse=True)[:target - sum(frames)]:
        frames[i] += 1
    data = plan.model_dump()
    for scene, count in zip(data["scenes"], frames):
        scene["durationSeconds"] = count / 30
    return VideoPlan.model_validate(data)


def check_assets(plan: VideoPlan, public: Path, include_voice: bool) -> None:
    for value in plan.asset_references(include_voice):
        path = (public / value).resolve()
        if not path.is_relative_to(public.resolve()) or not path.is_file():
            raise ValueError(f"Missing or invalid asset: {value}")


def remotion_executable(root: Path) -> Path:
    directory = root / "node_modules" / ".bin"
    names = ("remotion.cmd", "remotion.exe") if os.name == "nt" else ("remotion",)
    return next((directory / name for name in names if (directory / name).is_file()), directory / names[0])


def render(root: Path, props: Path, destination: Path) -> None:
    executable = remotion_executable(root)
    if not executable.is_file():
        raise RuntimeError("Remotion is not installed. Run bun install (or npm install).")
    command = [str(executable), "render", "src/index.ts", "SocialVideo", str(destination), "--props", str(props)]
    if browser := os.getenv("REMOTION_BROWSER_EXECUTABLE"):
        command.append(f"--browser-executable={browser}")
    if concurrency := os.getenv("REMOTION_CONCURRENCY"):
        if not concurrency.isdigit() or int(concurrency) < 1:
            raise ValueError("REMOTION_CONCURRENCY must be a positive integer.")
        command.append(f"--concurrency={concurrency}")
    subprocess.run(command, cwd=root, check=True, timeout=1800)
    if not destination.is_file() or not destination.stat().st_size:
        raise RuntimeError("Renderer did not produce an MP4.")
    media_duration(destination, "video")
