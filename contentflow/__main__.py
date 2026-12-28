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
from .media import check_assets, fit_to_audio, media_duration, remotion_executable, render
from .models import VideoPlan
from .planner import create_plan
from .voice import synthesize
from .telemetry import TraceRecorder

ROOT = Path(__file__).resolve().parents[1]


class SetupError(RuntimeError):
    pass


def mark_waiting_for_audio(job: Path, manifest: dict) -> Path:
    manifest.update(status="awaiting_approved_audio", stage="audio")
    manifest.pop("error_type", None)
    write_json(job / "manifest.json", manifest)
    print(f"Approve the script and attach measured narration: {job / 'script-for-approval.txt'}")
    return job


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--brief", type=Path, help="Creative brief JSON (uses LLM unless --dry-run)")
    source.add_argument("--plan", type=Path, help="Existing render-ready JSON")
    source.add_argument("--resume-job", type=Path, help="Resume a saved agentic planning job only")
    p.add_argument("--audio-first", action="store_true", help="Pause agentic planning for approved narration and measured word marks")
    p.add_argument("--approved-audio", type=Path, help="Resume paused planning with approved narration metadata and word marks")
    p.add_argument("--bind-visuals", action="store_true", help="Bind a private silent Wait Why preview to verified local asset IDs")
    p.add_argument("--silent-sequence", action="store_true", help="Encode bound silent preview frames with installed FFmpeg instead of Remotion's encoder")
    p.add_argument("--asset-source-root", type=Path, help="Explicit original asset archive root for visual binding")
    p.add_argument("--channel", help="Channel profile slug; may also be specified as channel_id in a brief")
    p.add_argument("--voice-provider", choices=["elevenlabs", "edge", "existing", "none"], default="elevenlabs")
    p.add_argument("--voice-id", help="Provider voice override; defaults to environment configuration")
    p.add_argument("--model", help="LLM model override")
    p.add_argument("--execution-policy", type=Path, help="Optional job-local model routing, rate and estimated USD budget JSON")
    p.add_argument("--env-file", type=Path, action="append", default=[], help="Explicit literal local configuration file (repeatable)")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs without API calls or rendering")
    p.add_argument("--workflow", choices=["baseline", "agentic"], default="baseline",
                   help="Direct planner (baseline) or LangGraph multi-agent planning")
    p.add_argument("--retrieve-knowledge", action="store_true", help="Opt in to a frozen local reference packet for channel-scoped agentic --brief --plan-only")
    p.add_argument("--web-research", action="store_true", help="Opt in to paid web search in agentic planning")
    p.add_argument("--max-calls", type=int, default=13, help="Maximum attempted model requests per agentic job")
    p.add_argument("--max-output-tokens", type=int, default=4000, help="Output token cap per agentic model request")
    p.add_argument("--max-script-revisions", type=int, default=1)
    p.add_argument("--max-visual-revisions", type=int, default=1)
    p.add_argument("--technical-review", action="store_true", help="Run the technical artifact gate when rendering an existing or baseline plan")
    p.add_argument("--plan-only", action="store_true", help="Save a validated plan; do not generate voice or render")
    p.add_argument("--prepare-only", action="store_true", help="Generate validated props and audio, but skip rendering")
    return p


def resume_job(args: argparse.Namespace, root: Path) -> Path:
    from .agentic.audio import ApprovedAudio
    from .agentic.workflow import AwaitingApprovedAudio, PlanningRejected, resume_agentic_plan
    job = args.resume_job.resolve()
    jobs = (root / "out" / "jobs").resolve()
    if not job.is_relative_to(jobs) or job.parent != jobs or not (job / "workflow.json").is_file():
        raise SetupError("Select an existing agentic job directly under out/jobs/.")
    audio = ApprovedAudio.model_validate_json(args.approved_audio.read_bytes()) if args.approved_audio else None
    if args.dry_run:
        if audio is not None:
            bundle = json.loads((job / "workflow.json").read_text(encoding="utf-8"))
            script = (job / "script-for-approval.txt").read_bytes().decode("utf-8")
            audio.verify_script(script, bundle["channel_id"])
            audio.verify_recording(root)
        print("Saved agentic job exists; no API calls made.")
        return job
    manifest = json.loads((job / "manifest.json").read_text(encoding="utf-8"))
    # Resume planning only: never implicitly retry a paid voice or render operation.
    if (manifest.get("status") in {"planned", "prepared", "completed"} or manifest.get("stage") in {"voice", "render", "technical_review"}) and (job / "plan.json").is_file():
        if audio is not None:
            raise SetupError("This job already has a plan. Start a new job for a different take.")
        print(f"Creative plan already completed: {job / 'plan.json'}")
        return job
    manifest.update(status="running", stage="planning")
    write_json(job / "manifest.json", manifest)
    trace = TraceRecorder(job / "trace.jsonl")
    try:
        with trace.span("planning_resume"):
            plan = resume_agentic_plan(job, approved_audio=audio, root=root)
        write_json(job / "plan.json", plan.model_dump(exclude_none=True))
        manifest.update(status="planned", stage="done")
        manifest.pop("error_type", None)
        write_json(job / "manifest.json", manifest)
        print(f"Creative plan ready: {job / 'plan.json'}")
        return job
    except AwaitingApprovedAudio:
        return mark_waiting_for_audio(job, manifest)
    except Exception as exc:
        status = "blocked" if isinstance(exc, PlanningRejected) else "failed"
        if audio is not None and isinstance(exc, ValueError):
            status = "awaiting_approved_audio"
        manifest.update(status=status,
                        error_type=type(exc).__name__)
        write_json(job / "manifest.json", manifest)
        raise


def run(args: argparse.Namespace, root: Path = ROOT) -> Path | None:
    if args.approved_audio and not args.resume_job:
        raise SetupError("--approved-audio requires --resume-job.")
    if args.audio_first and (not args.brief or args.workflow != "agentic" or not args.plan_only):
        raise SetupError("--audio-first requires --brief --workflow agentic --plan-only.")
    if args.resume_job:
        if args.bind_visuals or args.asset_source_root:
            raise SetupError("Resume planning first, then bind the saved plan in a separate private job.")
        if args.execution_policy:
            raise SetupError("Resume uses the saved workflow policy; do not override it.")
        if args.retrieve_knowledge:
            raise SetupError("Resume uses its saved reference packet; do not retrieve knowledge again.")
        return resume_job(args, root)
    if args.workflow == "agentic" and not args.brief:
        raise SetupError("Agentic planning starts from --brief; render existing output with --plan.")
    if args.web_research and args.workflow != "agentic":
        raise SetupError("--web-research requires --workflow agentic.")
    if args.retrieve_knowledge and (args.workflow != "agentic" or not args.brief or not args.plan_only):
        raise SetupError("--retrieve-knowledge requires --workflow agentic --brief --plan-only.")
    if args.bind_visuals and (not args.asset_source_root or
                              (args.voice_provider != "none" and not (args.plan and args.voice_provider == "existing"))):
        raise SetupError("Visual binding requires --asset-source-root and a silent preview or an existing timed plan.")
    if args.asset_source_root and not args.bind_visuals:
        raise SetupError("--asset-source-root requires --bind-visuals.")
    if args.silent_sequence and (not args.bind_visuals or args.voice_provider != "none"):
        raise SetupError("--silent-sequence requires --bind-visuals and --voice-provider none.")
    if args.plan_only and args.prepare_only:
        raise SetupError("Choose --plan-only or --prepare-only, not both.")
    workflow_config = None
    policy = None
    if args.execution_policy:
        if not args.brief:
            raise SetupError("--execution-policy requires --brief.")
        from .agentic.policy import ExecutionPolicy
        policy = ExecutionPolicy.model_validate_json(args.execution_policy.read_text(encoding="utf-8-sig"))
        policy.validate_for(args.model or os.getenv("CONTENTFLOW_MODEL") or "dry-run", args.web_research)
    if args.workflow == "agentic":
        from .agentic.contracts import WorkflowConfig
        configured_model = args.model or os.getenv("CONTENTFLOW_MODEL")
        if not configured_model and not args.dry_run:
            raise SetupError("Set CONTENTFLOW_MODEL or --model for agentic planning.")
        workflow_config = WorkflowConfig(model=configured_model or "dry-run", web_research=args.web_research,
                                         max_calls=args.max_calls, max_output_tokens=args.max_output_tokens,
                                         max_script_revisions=args.max_script_revisions,
                                         max_visual_revisions=args.max_visual_revisions, execution_policy=policy,
                                         structured_visuals=args.bind_visuals, audio_first=args.audio_first)
    technical_review = bool(workflow_config or args.technical_review or args.bind_visuals)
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
    if args.audio_first and channel is None:
        raise SetupError("--audio-first requires an explicit channel.")
    if args.bind_visuals and (not channel or channel.profile.channel_id != "wait-why"):
        raise SetupError("Visual binding currently supports explicit Wait Why channel only.")
    brief = resolve_brief(raw_brief, channel) if raw_brief is not None else None
    knowledge_context = None
    if args.retrieve_knowledge:
        if not channel or brief is None:
            raise SetupError("--retrieve-knowledge requires an explicit selected channel.")
        from .knowledge.planning import build_planning_context
        knowledge_context = build_planning_context(root, channel.profile.channel_id, brief)
    plan = VideoPlan.model_validate_json(raw) if args.plan else None
    if plan and channel:
        verify_plan_channel(plan, channel)
    voice_id = resolve_voice_id(args.voice_id, args.voice_provider, channel)
    public = root / "public"
    if plan:
        check_assets(plan, public, args.voice_provider == "existing")
        if args.voice_provider == "existing" and not plan.voiceover:
            raise ValueError("--voice-provider existing requires a voiceover asset.")
        if args.bind_visuals and args.voice_provider == "existing" and not all(s.wordTimings for s in plan.scenes):
            raise SetupError("Visual binding with existing narration needs measured word timings in every scene.")
    if args.dry_run:
        if knowledge_context is not None:
            print(f"Frozen local knowledge context validated: {len(knowledge_context['items'])} references; no model requests.")
        print(f"Input valid ({channel.profile.channel_id if channel else 'legacy / no channel'}); no API calls made and no output files written.")
        return None

    if not args.plan_only and args.voice_provider == "elevenlabs":
        if not os.getenv("ELEVENLABS_API_KEY") or not voice_id:
            voice_env = channel.profile.elevenlabs_voice_id_env if channel else "ELEVENLABS_VOICE_ID"
            raise SetupError(f"Set ELEVENLABS_API_KEY and {voice_env}, or specify --voice-id / another voice provider.")
    if args.brief and (not os.getenv("OPENAI_API_KEY") or not (args.model or os.getenv("CONTENTFLOW_MODEL"))):
        raise SetupError("Set OPENAI_API_KEY and CONTENTFLOW_MODEL to generate a plan from a brief.")
    if not args.plan_only and args.brief and args.voice_provider == "existing":
        raise ValueError("Use --plan to render with existing narration.")
    if not args.plan_only and args.voice_provider != "none" and not shutil.which("ffprobe"):
        raise SetupError("Install ffprobe before generating narration.")
    if not args.plan_only and not args.prepare_only:
        executable = remotion_executable(root)
        if technical_review and not shutil.which("ffmpeg"):
            raise SetupError("Install ffmpeg for the agentic technical video quality gate.")
        if not executable.is_file() or not shutil.which("ffprobe"):
            raise SetupError("Install dependencies (bun install) and ffprobe before rendering.")

    job_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    job = root / "out" / "jobs" / job_id
    job.mkdir(parents=True)
    trace = TraceRecorder(job / "trace.jsonl")
    manifest = {"job_id": job_id, "status": "running", "stage": "planning", "provider": args.voice_provider,
                "publication_ready": False, "publication_authorized": False,
                "prompt_version": "v2" if workflow_config else "v1", "schema_version": "1.0",
                "workflow": args.workflow, "source": source.name}
    if channel:
        manifest.update(channel_id=channel.profile.channel_id, channel_version=channel.profile.profile_version,
                        channel_guide_sha256=channel.guide_sha256)
    if knowledge_context is not None:
        manifest.update(knowledge_context_sha256=knowledge_context["context_sha256"],
                        knowledge_corpus_sha256=knowledge_context["corpus_sha256"],
                        knowledge_reference_count=len(knowledge_context["items"]))
    write_json(job / "manifest.json", manifest)
    try:
        if channel:
            write_json(job / "channel.json", channel.profile.model_dump())
            (job / "channel-guide.md").write_text(channel.guide, encoding="utf-8")
        if brief:
            write_json(job / "brief.json", brief.model_dump())
            with trace.span("planning"):
                if workflow_config:
                    from .agentic.workflow import AwaitingApprovedAudio, create_agentic_plan
                    try:
                        if knowledge_context is not None:
                            plan = create_agentic_plan(root, job, brief, channel, workflow_config, knowledge_context=knowledge_context)
                        else:
                            plan = create_agentic_plan(root, job, brief, channel, workflow_config)
                    except AwaitingApprovedAudio:
                        return mark_waiting_for_audio(job, manifest)
                else:
                    plan = create_plan(brief, root / "prompts" / "v1" / "plan.md", args.model,
                                       channel=channel, job=job, max_output_tokens=args.max_output_tokens, execution_policy=policy)
        assert plan is not None
        if args.bind_visuals:
            from .visual_binding import VerifiedCatalog, bind_plan
            write_json(job / "creative-plan.json", plan.model_dump(exclude_none=True))
            manifest["stage"]="visual_binding"
            write_json(job / "manifest.json", manifest)
            with trace.span("visual_binding"):
                catalog=VerifiedCatalog(root/"channels/wait-why.assets.json",args.asset_source_root,public,"wait-why")
                if args.voice_provider == "existing":
                    plan, binding = bind_plan(plan, catalog, preserve_narration=True)
                else:
                    plan, binding = bind_plan(plan, catalog)
                write_json(job / "visual-binding.json", binding)
            manifest.update(visual_binding="verified_local_preview", editorial_approval_required=True)
        check_assets(plan, public, args.voice_provider == "existing")
        write_json(job / "plan.json", plan.model_dump(exclude_none=True))
        if args.plan_only:
            manifest.update(status="planned", stage="done")
            write_json(job / "manifest.json", manifest)
            print(f"Creative plan ready: {job / 'plan.json'}")
            return job
        if any(scene.layout == "story" and not (scene.image or scene.layers) for scene in plan.scenes):
            raise SetupError("Story scenes require verified local visuals before preparing or rendering. Use --plan-only, stage assets, then attach them to a saved render plan.")
        manifest["stage"] = "voice"
        write_json(job / "manifest.json", manifest)
        if args.voice_provider in {"elevenlabs", "edge"}:
            relative = f"jobs/{job_id}/voice.mp3"
            with trace.span("voice"):
                if channel and args.voice_provider == "elevenlabs" and channel.profile.elevenlabs_model_id:
                    synthesize(plan.narration, public / relative, args.voice_provider, voice_id, model_id=channel.profile.elevenlabs_model_id)
                else:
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
            with trace.span("render"):
                if args.silent_sequence:
                    render(root, props, video, silent_sequence=True)
                else:
                    render(root, props, video)
            if args.voice_provider != "none" and not technical_review:
                media_duration(video, "audio")
            manifest["video"] = video.name
            if technical_review:
                from .agentic.artifact import review_artifact
                from .agentic.workflow import PlanningRejected
                manifest["stage"] = "technical_review"
                write_json(job / "manifest.json", manifest)
                with trace.span("technical_review"):
                    review = review_artifact(video, plan, args.voice_provider != "none" or bool(plan.music or (plan.followCta and plan.followCta.audio)))
                write_json(job / "artifact-review.json", review)
                if review["decision"] != "pass":
                    raise PlanningRejected("Rendered artifact failed its technical gate; see artifact-review.json.")
        manifest.update(status="prepared" if args.prepare_only else "completed", stage="done")
        write_json(job / "manifest.json", manifest)
        print(f"Output: {job}")
        return job
    except Exception as exc:
        # Provider exception text can contain credentials or request contents.
        manifest.update(status="blocked" if type(exc).__name__ == "PlanningRejected" else "failed", error_type=type(exc).__name__)
        write_json(job / "manifest.json", manifest)
        raise


def main() -> int:
    try:
        from .preflight import load_env_files
        args = parser().parse_args()
        load_env_files(args.env_file)
        run(args)
        return 0
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        if type(exc).__name__ in {"PlanningRejected", "BudgetExceeded"}:
            print(str(exc), file=sys.stderr)
            return 1
        # Never echo third-party response payloads or secrets to logs.
        print(f"ContentFlow failed ({type(exc).__name__}). Check setup, input and any job manifest.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
