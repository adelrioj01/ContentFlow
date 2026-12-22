"""Run ContentFlow from a validated brief or an existing video plan."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .channels import load_channel, resolve_brief, resolve_voice_id, verify_plan_channel
from .media import check_assets, fit_to_audio, media_duration, render
from .models import VideoPlan
from .planner import create_plan
from .voice import synthesize

ROOT = Path(__file__).resolve().parents[1]


class SetupError(RuntimeError):
    pass


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--brief", type=Path, help="Creative brief JSON (uses LLM unless --dry-run)")
    source.add_argument("--plan", type=Path, help="Existing render-ready JSON")
    p.add_argument("--channel", help="Channel profile slug; may also be specified as channel_id in a brief")
    p.add_argument("--voice-provider", choices=["elevenlabs", "edge", "existing", "none"], default="elevenlabs")
    p.add_argument("--voice-id", help="Provider voice override; defaults to environment configuration")
    p.add_argument("--model", help="LLM model override")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs without API calls or rendering")
    p.add_argument("--prepare-only", action="store_true", help="Generate validated props and audio, but skip rendering")
    return p


def run(args: argparse.Namespace, root: Path = ROOT) -> Path | None:
    source = args.brief or args.plan
    raw = source.read_text(encoding="utf-8")
    raw_brief = json.loads(raw) if args.brief else None
    if args.brief and not isinstance(raw_brief, dict):
        raise ValueError("Brief must be a JSON object.")
    embedded_channel = raw_brief.get("channel_id") if raw_brief is not None else None
    if args.channel and embedded_channel is not None and args.channel != embedded_channel:
        raise SetupError("The --channel argument conflicts with the brief channel_id.")
    channel_id = args.channel if args.channel is not None else embedded_channel
    if channel_id is not None:
        try:
            channel = load_channel(root, channel_id)
        except ValueError as exc:
            raise SetupError(str(exc)) from exc
    else:
        channel = None
    brief = resolve_brief(raw_brief, channel) if raw_brief is not None else None
    plan = VideoPlan.model_validate_json(raw) if args.plan else None
    if plan and channel:
        verify_plan_channel(plan, channel)
    voice_id = resolve_voice_id(args.voice_id, args.voice_provider, channel)
    public = root / "public"
    if plan:
        check_assets(plan, public, args.voice_provider == "existing")
        if args.voice_provider == "existing" and not plan.voiceover:
            raise ValueError("--voice-provider existing requires a voiceover asset.")
    if args.dry_run:
        print(f"Input valid ({channel.profile.channel_id if channel else 'legacy / no channel'}); no API calls made and no output files written.")
        return None

    if args.voice_provider == "elevenlabs":
        if not os.getenv("ELEVENLABS_API_KEY") or not voice_id:
            voice_env = channel.profile.elevenlabs_voice_id_env if channel else "ELEVENLABS_VOICE_ID"
            raise SetupError(f"Set ELEVENLABS_API_KEY and {voice_env}, or specify --voice-id / another voice provider.")
    if args.brief and (not os.getenv("OPENAI_API_KEY") or not (args.model or os.getenv("CONTENTFLOW_MODEL"))):
        raise SetupError("Set OPENAI_API_KEY and CONTENTFLOW_MODEL to generate a plan from a brief.")
    if args.brief and args.voice_provider == "existing":
        raise ValueError("Use --plan to render with existing narration.")
    if args.voice_provider != "none" and not shutil.which("ffprobe"):
        raise SetupError("Install ffprobe before generating narration.")
    if not args.prepare_only:
        executable = root / "node_modules" / ".bin" / ("remotion.cmd" if os.name == "nt" else "remotion")
        if not executable.is_file() or not shutil.which("ffprobe"):
            raise SetupError("Install dependencies (bun install) and ffprobe before rendering.")

    job_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    job = root / "out" / "jobs" / job_id
    job.mkdir(parents=True)
    manifest = {"job_id": job_id, "status": "running", "stage": "planning", "provider": args.voice_provider,
                "prompt_version": "v1", "schema_version": "1.0", "source": source.name}
    if channel:
        manifest.update(channel_id=channel.profile.channel_id, channel_version=channel.profile.profile_version,
                        channel_guide_sha256=channel.guide_sha256)
    write_json(job / "manifest.json", manifest)
    try:
        if channel:
            write_json(job / "channel.json", channel.profile.model_dump())
            (job / "channel-guide.md").write_text(channel.guide, encoding="utf-8")
        if brief:
            write_json(job / "brief.json", brief.model_dump())
            plan = create_plan(brief, root / "prompts" / "v1" / "plan.md", args.model, channel=channel)
        assert plan is not None
        check_assets(plan, public, args.voice_provider == "existing")
        write_json(job / "plan.json", plan.model_dump(exclude_none=True))
        manifest["stage"] = "voice"
        write_json(job / "manifest.json", manifest)
        if args.voice_provider in {"elevenlabs", "edge"}:
            relative = f"jobs/{job_id}/voice.mp3"
            synthesize(plan.narration, public / relative, args.voice_provider, voice_id)
            plan.voiceover = relative
            plan = fit_to_audio(plan, media_duration(public / relative, "audio"))
        elif args.voice_provider == "existing":
            if not plan.voiceover:
                raise ValueError("--voice-provider existing requires a voiceover asset.")
            plan = fit_to_audio(plan, media_duration(public / plan.voiceover, "audio"))
        else:
            plan.voiceover = None
        props = job / "props.json"
        write_json(props, plan.render_props())
        manifest["stage"] = "render"
        write_json(job / "manifest.json", manifest)
        if not args.prepare_only:
            video = job / "video.mp4"
            render(root, props, video)
            if args.voice_provider != "none":
                media_duration(video, "audio")
            manifest["video"] = video.name
        manifest.update(status="prepared" if args.prepare_only else "completed", stage="done")
        write_json(job / "manifest.json", manifest)
        print(f"Output: {job}")
        return job
    except Exception as exc:
        # Provider exception text can contain credentials or request contents.
        manifest.update(status="failed", error_type=type(exc).__name__)
        write_json(job / "manifest.json", manifest)
        raise


def main() -> int:
    try:
        run(parser().parse_args())
        return 0
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        # Never echo third-party response payloads or secrets to logs.
        print(f"ContentFlow failed ({type(exc).__name__}). Check setup, input and any job manifest.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
