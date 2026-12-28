"""Generate narration from an approved plain-text script, before visual planning."""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import uuid
from pathlib import Path

from .__main__ import ROOT, SetupError, write_json
from .channels import load_channel, resolve_voice_id
from .media import media_duration
from .preflight import load_env_files
from .voice import synthesize


def prepare(script: Path, channel_id: str, root: Path = ROOT, *, dry_run: bool = False) -> Path | None:
    channel = load_channel(root, channel_id)
    source = script.read_bytes()
    text = source.decode("utf-8-sig").strip()
    if not text:
        raise SetupError("Provide the approved narration as a non-empty UTF-8 text file.")
    if dry_run:
        return None

    voice_id = resolve_voice_id(None, "elevenlabs", channel)
    if not voice_id or not os.getenv("ELEVENLABS_API_KEY"):
        raise SetupError(f"Configure ELEVENLABS_API_KEY and {channel.profile.elevenlabs_voice_id_env}.")
    if not shutil.which("ffprobe"):
        raise SetupError("Install ffprobe to measure the generated narration.")

    job_id = uuid.uuid4().hex
    job = root / "out" / "narration" / job_id
    job.mkdir(parents=True)
    (job / "script.txt").write_bytes(source)
    audio = job / "voice.mp3"
    synthesize(text, audio, "elevenlabs", voice_id, model_id=channel.profile.elevenlabs_model_id)
    duration = media_duration(audio, "audio")
    audio_sha256 = hashlib.sha256(audio.read_bytes()).hexdigest()
    relative = f"jobs/{job_id}/voice.mp3"
    staged_audio = root / "public" / relative
    staged_audio.parent.mkdir(parents=True)
    shutil.move(audio, staged_audio)
    write_json(job / "narration.json", {
        "channel_id": channel_id,
        "script_sha256": hashlib.sha256(source).hexdigest(),
        "audio_sha256": audio_sha256,
        "voiceover": relative,
        "duration_seconds": duration,
    })
    return job / "narration.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved-script", required=True, type=Path, help="Approved UTF-8 text containing only spoken lines")
    parser.add_argument("--channel", required=True)
    parser.add_argument("--env-file", action="append", type=Path, default=[])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        load_env_files(args.env_file)
        artifact = prepare(args.approved_script, args.channel, dry_run=args.dry_run)
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Narration failed ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(artifact if artifact else "Script and channel validated. No audio generated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
