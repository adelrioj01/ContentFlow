"""Single-role routing replay. Reuses identical inputs; does not alter source benchmark."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..agentic.contracts import Rankings, WorkflowConfig
from ..agentic.policy import ExecutionPolicy
from ..agentic.providers import Ledger, OpenAIProvider
from ..preflight import ROOT, load_env_files
from ..telemetry import usage_summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, action="append", default=[])
    parser.add_argument("--live", action="store_true", help="Allow one paid ranking request")
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_relative_to((ROOT / "out/evals").resolve()) or source.name != "agentic":
        parser.error("Select an agentic benchmark arm under out/evals.")
    source_workflow=(source/"workflow.json").read_bytes()
    source_report=(source/"planning-report.json").read_bytes()
    bundle=json.loads(source_workflow)
    state=json.loads(source_report)
    if not state.get("ideas") or not state.get("rankings"):
        parser.error("Source must contain completed ideas and rankings.")
    config=WorkflowConfig.model_validate(bundle["config"])
    policy=ExecutionPolicy.model_validate_json(args.policy.read_text(encoding="utf-8-sig"))
    if set(policy.role_models)!={"rank"} or policy.cache_responses or policy.max_estimated_usd is None or policy.max_estimated_usd > .5:
        parser.error("Replay requires only a rank override, disabled cache and estimated cap <= USD 0.50.")
    config=WorkflowConfig.model_validate(config.model_dump() | {"execution_policy":policy.model_dump()})
    model=config.model_for("rank")
    if model==config.model:
        parser.error("Rank model must differ from source model.")
    payload={"brief":bundle["brief"],"ideas":state["ideas"],"evidence":state.get("evidence",[]),"web_summary":state.get("web_summary","")}
    prompt=bundle["prompts"]["rank"]
    if not args.live:
        print(json.dumps({"source":str(source.relative_to(ROOT)),"model":model,"max_requests":1,"executed":False}))
        return 0
    load_env_files(args.env_file)
    if not os.getenv("OPENAI_API_KEY"):
        parser.error("OpenAI key required.")
    job=ROOT/"out/routing"/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid.uuid4().hex[:8])
    job.mkdir(parents=True)
    provider=OpenAIProvider(config)
    ledger=Ledger(job/"usage.sqlite",1,policy)
    result={"scope":"single_rank_replay_not_full_workflow","source":str(source.relative_to(ROOT)),
            "source_workflow_sha256":hashlib.sha256(source_workflow).hexdigest(),
            "source_report_sha256":hashlib.sha256(source_report).hexdigest(),
            "source_model":config.model,"routed_model":model,"source_selected_id":state["selected"]["id"]}
    usage=json.loads((source/"usage.json").read_text(encoding="utf-8"))
    rank=[r for r in usage["calls"] if r["role"]=="rank" and r["status"]=="success"]
    if len(rank)==1:
        result["source_rank_call"]={k:rank[0].get(k) for k in ("elapsed_ms","input_tokens","output_tokens","estimated_usd")}
    try:
        reply=ledger.request("rank",provider.complete,"rank",prompt,payload,Rankings.model_json_schema())
        rankings=Rankings.model_validate_json(reply.content).rankings
        if sorted(r.idea_id for r in rankings)!=sorted(i["id"] for i in state["ideas"]):
            raise ValueError("Invalid candidate coverage.")
        ordered=sorted(rankings,key=lambda r:(-r.total,r.idea_id))
        result.update(status="success",selected_id=ordered[0].idea_id,selection_matches=ordered[0].idea_id==state["selected"]["id"],
                      rankings=[r.model_dump() | {"weighted_score":r.total} for r in ordered])
    except Exception as exc:
        result.update(status="failed",error_type=type(exc).__name__)
    finally:
        result["usage"]=usage_summary(ledger.rows(),1)
        (job/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(json.dumps({k:v for k,v in result.items() if k!="rankings"},ensure_ascii=True,indent=2))
        print("Report:",job/"result.json")
    return 0 if result["status"]=="success" else 1


if __name__=="__main__":
    raise SystemExit(main())
