"""Explicit, non-executing local configuration loading and offline readiness checks."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from pathlib import Path

from .channels import load_channel, resolve_voice_id
from .media import remotion_executable

ROOT = Path(__file__).resolve().parents[1]
_ALLOWED = re.compile(r"(?:OPENAI_API_KEY|CONTENTFLOW_MODEL|ELEVENLABS_API_KEY|ELEVENLABS_MODEL_ID|ELEVENLABS_(?:[A-Z0-9_]+_)?VOICE_ID|REMOTION_BROWSER_EXECUTABLE|REMOTION_CONCURRENCY|LANGFUSE_PUBLIC_KEY|LANGFUSE_SECRET_KEY)")


def load_env_files(paths: list[Path]) -> None:
    """Load only recognized literal settings; process environment wins.

    Earlier files win over later files. No interpolation, shell execution,
    implicit parent discovery or disclosure of file contents.
    """
    settings: dict[str, str] = {}
    for path in paths:
        seen: set[str] = set()
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, sep, value = line.partition("=")
            name, value = name.strip(), value.strip()
            if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                raise ValueError(f"Invalid environment assignment on line {number}.")
            if not _ALLOWED.fullmatch(name):
                continue
            if name in seen:
                raise ValueError(f"Duplicate environment setting on line {number}.")
            seen.add(name)
            if value.startswith(("'", '"')):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError(f"Unclosed environment value on line {number}.")
                value = value[1:-1]
            if value:
                settings.setdefault(name, value)
    for name, value in settings.items():
        os.environ.setdefault(name, value)


def readiness(root: Path, channel_id: str, model: str | None = None) -> dict:
    channel = load_channel(root, channel_id)
    planning = {
        "openai_key_present": bool(os.getenv("OPENAI_API_KEY")),
        "model_configured": bool(model or os.getenv("CONTENTFLOW_MODEL")),
    }
    rendering = {
        "elevenlabs_key_present": bool(os.getenv("ELEVENLABS_API_KEY")),
        "channel_voice_present": bool(resolve_voice_id(None, "elevenlabs", channel)),
        "ffmpeg_available": bool(shutil.which("ffmpeg")),
        "ffprobe_available": bool(shutil.which("ffprobe")),
        "remotion_available": remotion_executable(root).is_file(),
    }
    return {"offline_only": True, "channel": channel_id, "planning": planning,
            "rendering": rendering, "planning_configured": all(planning.values()),
            "rendering_configured": all(rendering.values()),
            "credentials_validated": False, "api_calls": 0}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--channel", choices=["ainsider", "wait-why"], required=True)
    p.add_argument("--env-file", type=Path, action="append", default=[])
    p.add_argument("--model")
    args = p.parse_args()
    try:
        load_env_files(args.env_file)
        result = readiness(ROOT, args.channel, args.model)
        print(json.dumps(result, indent=2))
        return 0 if result["planning_configured"] and result["rendering_configured"] else 1
    except Exception as exc:
        print(f"Preflight failed ({type(exc).__name__}); check local configuration.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
