"""Opt-in diagnostics of real audiovisual files; warnings require human interpretation."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from ..agentic.artifact import review_artifact
from ..media import media_environment
from ..models import VideoPlan

NUMBER = r"(-?\d+(?:\.\d+)?)"


def analyze_log(log: str, duration: float) -> dict:
    black = [{"start": float(a), "end": float(b), "duration": float(c)}
             for a, b, c in re.findall(r"black_start:" + NUMBER + r"\s+black_end:" + NUMBER + r"\s+black_duration:" + NUMBER, log)]
    silence, freeze = [], []
    for kind, target in (("silence", silence), ("freeze", freeze)):
        start = None
        for line in log.splitlines():
            match = re.search(kind + r"_start:\s*" + NUMBER, line)
            if match:
                start = max(0, float(match.group(1)))
            match = re.search(kind + r"_end:\s*" + NUMBER, line)
            if match and start is not None:
                end = min(duration, float(match.group(1)))
                target.append({"start": start, "end": end, "duration": max(0, end - start)})
                start = None
        if start is not None and start < duration:
            target.append({"start": start, "end": duration, "duration": duration-start})
    levels = {}
    for key in ("mean_volume", "max_volume"):
        match = re.search(key + r":\s*" + NUMBER + r"\s*dB", log)
        levels[key + "_dbfs"] = float(match.group(1)) if match else None
    return {"black_intervals": black, "freeze_intervals": freeze, "silence_intervals": silence, **levels}


def inspect_media(path: Path, plan: VideoPlan, expect_audio: bool) -> dict:
    technical = review_artifact(path, plan, expect_audio)
    duration = technical.get("measurements", {}).get("duration_seconds")
    report = {"scope": "technical_and_signal_diagnostics", "technical": technical,
              "warnings": [], "signals": {}, "publication_authorized": False,
              "not_evaluated": ["semantic_visual_quality", "caption_word_alignment", "speech_intelligibility",
                                "factual_integrity", "copyright_or_rights", "measured_retention"]}
    if technical["decision"] != "pass" or duration is None:
        report["status"] = "technical_rejection"
        return report
    try:
        video = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:v:0",
                                "-vf", "blackdetect=d=0.25:pix_th=0.10,freezedetect=n=-60dB:d=1.5",
                                "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=300, check=True, env=media_environment())
        logs = video.stderr
        if technical["measurements"]["has_audio"]:
            audio = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
                                    "-af", "silencedetect=n=-45dB:d=0.5,volumedetect", "-vn",
                                    "-f", "null", "-"], capture_output=True, text=True, timeout=300, check=True, env=media_environment())
            logs += "\n" + audio.stderr
        signals = analyze_log(logs, duration)
        report["signals"] = signals
        for key in ("black_intervals", "freeze_intervals", "silence_intervals"):
            if signals[key]:
                report["warnings"].append(key)
        if signals["max_volume_dbfs"] is not None and signals["max_volume_dbfs"] >= -0.1:
            report["warnings"].append("near_full_scale_peak")
        report["status"] = "review_warnings" if report["warnings"] else "no_signal_warnings"
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        report.update(status="diagnostics_failed", error_type=type(exc).__name__)
    return report
