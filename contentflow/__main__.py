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

from .media import check_assets, fit_to_audio, media_duration, render
from .models import Brief, VideoPlan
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
    p.add_argument("--voice-provider", choices=["elevenlabs", "edge", "existing", "none"], default="elevenlabs")
    p.add_argument("--voice-id", help="Provider voice override; defaults to environment configuration")
    p.add_argument("--model", help="LLM model override")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs without API calls or rendering")
    p.add_argument("--prepare-only", action="store_true", help="Generate validated props and audio, but skip rendering")
    return p


def run(args: argparse.Namespace, root: Path = ROOT) -> Path | None:
    source = args.brief or args.plan
    raw = source.read_text(encoding="utf-8")
    brief = Brief.model_validate_json(raw) if args.brief else None
    plan = VideoPlan.model_validate_json(raw) if args.plan else None
    public = root / "public"
    if plan:
        check_assets(plan, public, args.voice_provider == "existing")
        if args.voice_provider == "existing" and not plan.voiceover:
            raise ValueError("--voice-provider existing requires a voiceover asset.")
    if args.dry_run:
        print("Input valid; no API calls made and no output files written.")
        return None

    if args.voice_provider == "elevenlabs":
        if not os.getenv("ELEVENLABS_API_KEY") or not (args.voice_id or os.getenv("ELEVENLABS_VOICE_ID")):
            raise SetupError("Set ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID, or choose another voice provider.")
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
    write_json(job / "manifest.json", manifest)
    try:
        if brief:
            write_json(job / "brief.json", brief.model_dump())
            plan = create_plan(brief, root / "prompts" / "v1" / "plan.md", args.model)
        assert plan is not None
        check_assets(plan, public, args.voice_provider == "existing")
        write_json(job / "plan.json", plan.model_dump(exclude_none=True))
        manifest["stage"] = "voice"
        write_json(job / "manifest.json", manifest)
        if args.voice_provider in {"elevenlabs", "edge"}:
            relative = f"jobs/{job_id}/voice.mp3"
            synthesize(plan.narration, public / relative, args.voice_provider, args.voice_id)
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
