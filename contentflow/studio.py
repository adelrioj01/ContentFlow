"""Loopback-only, read-only browser view for ContentFlow job metadata."""

from __future__ import annotations

import argparse
from functools import partial
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .operations import ROOT, overview
from .tooling.audit_summary import summarize_audit


STYLE = """
* { box-sizing: border-box }
body { margin: 0; background: #101719; color: #eef4f1; font: 16px system-ui, sans-serif }
main { max-width: 76rem; margin: auto; padding: clamp(1rem, 4vw, 3rem) }
header, form, dl { display: flex; flex-wrap: wrap; align-items: center; gap: 1rem }
header { justify-content: space-between; border-bottom: 1px solid #405351 }
h1 { letter-spacing: -.05em; font-size: clamp(2rem, 5vw, 3.5rem); margin: .25em 0 }
h2 { font-size: 1.2rem }
select, button { font: inherit; padding: .5rem; border-radius: .35rem; border: 1px solid #658481 }
select { background: #1b2b2c; color: inherit }
button { background: #ade9cd; color: #12221e; cursor: pointer }
dl { align-items: stretch; margin: 2rem 0 }
dl div { flex: 1 1 12rem; border: 1px solid #405351; border-radius: .5rem; padding: 1rem }
dt, p { color: #c1d0cc }
dd { color: #ade9cd; font-size: 1.5rem; margin: .45rem 0 0 }
.table { overflow-x: auto }
table { width: 100%; border-collapse: collapse; text-align: left; font-size: .9rem }
th, td { padding: .8rem; border-bottom: 1px solid #405351; white-space: nowrap }
th { color: #ade9cd }
"""

CHANNELS = {"ainsider": "AInsider", "wait-why": "Wait Why"}


def _show(value) -> str:
    if value is None:
        return "Unknown"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return escape(str(value))


def _usd(value) -> str:
    return "Unknown" if value is None else f"${value:.8f}".rstrip("0").rstrip(".")


def render(report: dict, audit: dict | None = None, *, audit_unavailable: bool = False) -> str:
    options = "".join(
        f'<option value="{key}"{" selected" if key == report["channel_id"] else ""}>{name}</option>'
        for key, name in CHANNELS.items()
    )
    cards = {
        "Jobs": report["jobs_total"],
        "Failed / blocked": report["status_counts"]["failed"] + report["status_counts"]["blocked"],
        "Jobs with an LLM cost estimate": report["jobs_with_complete_llm_cost_estimate"],
        "Known estimated LLM cost (USD)": _usd(report["known_subset_llm_estimated_usd"]),
    }
    summary = "".join(f"<div><dt>{label}</dt><dd>{_show(value)}</dd></div>" for label, value in cards.items())
    columns = {
        "job_id": "Job ID", "workflow": "Workflow", "status": "Status", "stage": "Stage",
        "attempted_model_requests": "Requests", "cache_hits": "Cache hits",
        "llm_estimated_usd": "Est. LLM cost", "guide_matches_current": "Current guide",
        "video_present_unverified": "Video present", "recorded_technical_gate": "Technical gate",
        "recorded_release_ready": "Recorded release flag",
    }
    headings = "".join(f'<th scope="col">{label}</th>' for label in columns.values())
    rows = []
    for job in report["jobs"]:
        cells = "".join(
            f'<td>{_usd(job[key]) if key == "llm_estimated_usd" else _show(job[key])}</td>'
            for key in columns
        )
        rows.append(f"<tr>{cells}</tr>")
    empty = f'<tr><td colspan="{len(columns)}">No verified job records for this channel.</td></tr>'
    mcp = ""
    if audit is not None:
        mcp = f"""<section><h2>MCP audit</h2><dl>
<div><dt>Recorded calls</dt><dd>{audit["recorded_started"]}</dd></div>
<div><dt>Without a terminal record</dt><dd>{audit["recorded_without_terminal"]}</dd></div>
<div><dt>Median recorded latency (ms)</dt><dd>{_show(audit["median_elapsed_ms"])}</dd></div>
</dl><p>One local audit session. Provider cost is unknown.</p></section>"""
    elif audit_unavailable:
        mcp = "<section><h2>MCP audit</h2><p>The selected audit could not be read.</p></section>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>ContentFlow Studio</title><style>{STYLE}</style></head>
<body><main>
<header><h1>ContentFlow Studio</h1>
<form action="/" method="get"><label for="channel">Channel</label>
<select id="channel" name="channel">{options}</select><button>View jobs</button></form></header>
<dl>{summary}</dl>
<h2>Production jobs</h2>
<p>Showing {report["jobs_returned"]} of {report["jobs_total"]} jobs.
Excluded inconsistent records: {report["inconsistent_channel_jobs_excluded"]}.</p>
<div class="table" tabindex="0" role="region" aria-label="Production jobs"><table>
<thead><tr>{headings}</tr></thead><tbody>{"".join(rows) or empty}</tbody></table></div>
<p>Technical gates and release flags come from saved records. Publication authorization is managed separately.
Cost estimates cover model usage with complete records. Benchmark and standalone production outputs are outside this view.</p>
{mcp}
</main></body></html>"""


class StudioHandler(BaseHTTPRequestHandler):
    timeout = 5

    def __init__(self, *args, root: Path, default_channel: str, audit_path: Path | None, **kwargs):
        self.root = root
        self.default_channel = default_channel
        self.audit_path = audit_path
        super().__init__(*args, **kwargs)

    def log_message(self, format, *args):
        return  # Keep request URLs and job metadata out of console logs.

    def _respond(self, status: HTTPStatus, body: str, content_type: str = "text/plain") -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get_all("Host") != [f"127.0.0.1:{self.server.server_port}"]:
            self._respond(HTTPStatus.BAD_REQUEST, "Use the printed loopback address.")
            return
        try:
            target = urlsplit(self.path)
            query = parse_qs(target.query, keep_blank_values=True, max_num_fields=1)
        except ValueError:
            self._respond(HTTPStatus.BAD_REQUEST, "Invalid request.")
            return
        if target.scheme or target.netloc or target.path != "/":
            self._respond(HTTPStatus.NOT_FOUND, "Page not found.")
            return
        channels = query.get("channel", [self.default_channel])
        if query.keys() - {"channel"} or len(channels) != 1 or channels[0] not in CHANNELS:
            self._respond(HTTPStatus.BAD_REQUEST, "Select a configured Studio channel.")
            return
        try:
            report = overview(self.root, channels[0])
        except (OSError, ValueError, TypeError):
            self._respond(HTTPStatus.SERVICE_UNAVAILABLE, "Channel metadata could not be read.")
            return
        audit = None
        audit_unavailable = False
        if self.audit_path is not None:
            try:
                audit = summarize_audit(self.audit_path, channels[0])
            except (OSError, ValueError, RecursionError):
                audit_unavailable = True
        self._respond(HTTPStatus.OK, render(report, audit, audit_unavailable=audit_unavailable), "text/html")


def create_server(root: Path, channel: str, port: int, audit_path: Path | None = None) -> HTTPServer:
    handler = partial(StudioHandler, root=root, default_channel=channel, audit_path=audit_path)
    return HTTPServer(("127.0.0.1", port), handler)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=CHANNELS, default="wait-why")
    parser.add_argument("--port", type=int, default=8765, choices=range(1024, 65536), metavar="1024-65535")
    parser.add_argument("--mcp-audit", type=Path, help="Local audit file selected by the operator")
    args = parser.parse_args()
    with create_server(ROOT, args.channel, args.port, args.mcp_audit) as server:
        print(f"ContentFlow Studio · http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
