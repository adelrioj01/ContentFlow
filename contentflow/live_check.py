"""Check read-only provider metadata access; never generate text or audio."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .channels import load_channel, resolve_voice_id
from .preflight import ROOT, load_env_files


def _check(action):
    try:
        action()
        return {"status": "verified"}
    except Exception as exc:
        # Never disclose provider error bodies, request headers, IDs or keys.
        status_code = getattr(exc, "status_code", None)
        return {"status": "not_verified", "error_type": type(exc).__name__,
                "http_status": status_code if isinstance(status_code, int) else None}


def probe_openai(model: str | None) -> dict:
    key = os.getenv("OPENAI_API_KEY")
    if not key or not model:
        return {"status": "missing_configuration"}
    def retrieve():
        from openai import OpenAI
        with OpenAI(api_key=key, timeout=15, max_retries=0) as client:
            client.models.retrieve(model)
    return _check(retrieve)


def probe_voice(channel_id: str) -> dict:
    channel = load_channel(ROOT, channel_id)
    key = os.getenv("ELEVENLABS_API_KEY")
    voice_id = resolve_voice_id(None, "elevenlabs", channel)
    if not key or not voice_id:
        return {"status": "missing_configuration"}
    def retrieve():
        from elevenlabs import ElevenLabs
        client = ElevenLabs(api_key=key, timeout=15)
        client.voices.get(voice_id, request_options={"max_retries": 0})
    return _check(retrieve)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--channel", choices=["ainsider", "wait-why"], required=True)
    p.add_argument("--env-file", action="append", type=Path, default=[])
    args = p.parse_args()
    try:
        load_env_files(args.env_file)
        result = {"channel": args.channel,
                  "openai_model_metadata": probe_openai(os.getenv("CONTENTFLOW_MODEL")),
                  "elevenlabs_voice_metadata": probe_voice(args.channel),
                  "generation_requests": 0,
                  "billing_or_generation_verified": False}
        print(json.dumps(result, indent=2))
        return 0 if all(result[k]["status"] == "verified" for k in
                        ("openai_model_metadata", "elevenlabs_voice_metadata")) else 1
    except Exception as exc:
        print(f"Configuration check failed ({type(exc).__name__}).")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
