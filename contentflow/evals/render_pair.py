"""Render existing benchmark candidates with one local binder and renderer.

Rejected candidates require explicit technical-preview opt-in and retain their
original creative status. Nothing here generates narration or publishes.
"""
from __future__ import annotations

import argparse
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..agentic.artifact import review_artifact
from ..assets import sha256_file
from ..media import check_assets, render
from ..models import VideoPlan
from ..preflight import ROOT, load_env_files
from ..visual_binding import VerifiedCatalog, bind_plan

def write(path: Path, data):
    # Keep the last complete report readable if a process is interrupted.
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temporary.replace(path)

def candidate(case: Path, arm: str, include_rejected: bool):
    folder=case/arm
    result=json.loads((folder/"result.json").read_text(encoding="utf-8"))
    path=folder/"plan.json"
    if result["status"]=="success" and path.is_file():
        return VideoPlan.model_validate_json(path.read_text(encoding="utf-8")),result["status"],path
    if arm=="agentic" and include_rejected and result["status"]=="blocked":
        path=folder/"planning-report.json"
        report=json.loads(path.read_text(encoding="utf-8"))
        if report.get("reason")=="visual_review_limit" and report.get("visual"):
            return VideoPlan.model_validate(report["visual"]),result["status"],path
    raise ValueError(f"No renderable candidate for {arm}; rejected preview requires explicit opt-in.")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",type=Path,required=True)
    parser.add_argument("--asset-source-root",type=Path,required=True)
    parser.add_argument("--include-rejected",action="store_true")
    parser.add_argument("--env-file",type=Path,action="append",default=[])
    parser.add_argument("--render",action="store_true",help="Render actual silent MP4; otherwise bind only")
    parser.add_argument("--silent-sequence",action="store_true",help="Render frames in Remotion and encode with installed FFmpeg")
    args=parser.parse_args()
    if args.silent_sequence and not args.render:
        parser.error("--silent-sequence requires --render")
    load_env_files(args.env_file)
    case=args.case.resolve()
    if not case.is_relative_to((ROOT/"out/evals").resolve()):
        parser.error("Select an existing benchmark case under out/evals.")
    plans={arm:candidate(case,arm,args.include_rejected) for arm in ("baseline","agentic")}
    out=ROOT/"out/render-evals"/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid.uuid4().hex[:8])
    out.mkdir(parents=True)
    summary={"mode":"real_local_silent_preview" if args.render else "binding_only","source_case":str(case.relative_to(ROOT)),
             "include_rejected":args.include_rejected,"generation_requests":0,"publication_authorized":False,
             "editorial_comparison_completed":False,"encoding":"remotion_frames_ffmpeg" if args.silent_sequence else "remotion_default","arms":{
                 arm:{"source_status":status,"source_sha256":sha256_file(source),
                      "source_file":str(source.relative_to(ROOT)),"status":"pending"}
                 for arm,(_,status,source) in plans.items()}}
    write(out/"summary.json",summary)
    for arm,(plan,status,source) in plans.items():
        folder=out/arm;folder.mkdir()
        result=summary["arms"][arm]
        result["status"]="binding"
        write(out/"summary.json",summary)
        write(folder/"creative-plan.json",plan.model_dump(exclude_none=True))
        start=time.monotonic()
        try:
            catalog=VerifiedCatalog(ROOT/"channels/wait-why.assets.json", args.asset_source_root, ROOT/"public","wait-why")
            bound,binding=bind_plan(plan,catalog)
            check_assets(bound,ROOT/"public",False)
            write(folder/"visual-binding.json",binding)
            write(folder/"plan.json",bound.model_dump(exclude_none=True))
            props=folder/"props.json";write(props,bound.render_props())
            result.update(binding_seconds=round(time.monotonic()-start,3),scene_count=len(bound.scenes),
                          distinct_templates=binding["distinct_templates"],verified_assets=len(binding["verified_assets"]),
                          inventory_sha256=binding["inventory_sha256"],status="bound")
            if args.render:
                target=folder/"video.mp4";begin=time.monotonic()
                result["status"]="rendering"
                write(out/"summary.json",summary)
                print(f"Rendering {arm} private silent preview (original creative status: {status})",flush=True)
                render(ROOT,props,target,silent_sequence=args.silent_sequence)
                result["render_seconds"]=round(time.monotonic()-begin,3)
                result["status"]="checking"
                write(out/"summary.json",summary)
                qa=review_artifact(target,bound,False)
                if qa.get("measurements",{}).get("has_audio"):
                    qa["decision"]="reject";qa["blocking_issues"].append("unexpected_audio")
                write(folder/"artifact-review.json",qa)
                result.update(status="technical_pass" if qa["decision"]=="pass" else "technical_rejection",
                              technical=qa,video_sha256=sha256_file(target),video_bytes=target.stat().st_size)
        except KeyboardInterrupt:
            result.update(status="interrupted",error_type="KeyboardInterrupt")
            raise
        except Exception as exc:
            result.update(status="failed",error_type=type(exc).__name__)
        finally:
            result["elapsed_seconds"]=round(time.monotonic()-start,3)
            write(folder/"result.json",result);summary["arms"][arm]=result
            write(out/"summary.json",summary)
            print(json.dumps({arm:result},ensure_ascii=True),flush=True)
    print("Report:",out/"summary.json",flush=True)
    return 0 if all(r["status"] in {"bound","technical_pass"} for r in summary["arms"].values()) else 1

if __name__=="__main__":
    raise SystemExit(main())
