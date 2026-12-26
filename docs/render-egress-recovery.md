# Local render recovery: unexpected HTTPS egress

Status (2026-12-25): **HOLD — security authorization pending**. This runbook
defines the requested authorization, not a grant. Do not retry the blocked
stage-v2 render or local integrated suite while the hold applies.

## Incident evidence

- The recorded policy rejection described unexpected Visual Studio telemetry
  over HTTPS. The originating process, destination hostname and policy decision
  ID are not available in the evidence inspected. Attribution is unresolved.
- The incomplete baseline has 746 JPEG files, written between
  2026-12-24 16:42:15 and 16:42:44 UTC. There is no final MP4 or second arm.
  Remotion 4.0.532 and cached Chrome Headless Shell are already installed.
  Static inspection found no direct Visual Studio telemetry endpoint reference
  in the inspected project and Remotion CLI/renderer JavaScript. This does
  not rule out a dependency, child process or host component.
- Read-only attempts to access historical Sysmon, DNS Client Operational
  and Security log inventories were denied. No endpoint was contacted,
  policy setting modified or renderer started for this investigation.
- Local-only evidence: out/security/render-egress-20261224/incident-evidence.json
  (ignored). Contains the frozen input and asset hashes, runtime fingerprints
  and approval status. Never upload this packet or private production inputs.

## Gate 1 — authorized attribution and environment

Request the original incident event from the owner of the execution/security
policy, including decision ID, UTC time, process image/PID/parent, destination
hostname and port, and disposition. Request only these redacted metadata,
not payloads, credentials or private content. If already enabled and accessible
to that owner, Sysmon network connection (event 3) and DNS query (event 22)
can help correlate process and destination. Do not enable new monitoring or
install software to circumvent denied access.

The owner must explicitly resolve the incident or approve a scoped diagnostic
execution under existing controls. The goal is a local silent render, with
no external egress required or requested and local loopback only as approved.
Use the existing pinned dependencies and cached browser if the owner approves
them. No broad telemetry allowlist, proxy/firewall changes, alternate shell or
host to evade controls, or user-run substitute for the denied command.
The current execution environment offers no available escalation mechanism
for the rejected operation. Ordinary creative approval is not security approval.

## Gate 2 — bounded diagnostic

Only after Gate 1: use the same production Remotion entry point and installed
runtime for a short synthetic silent fixture (no production assets, provider
requests, credentials or voice). Collect authorized process-level connection
metadata and technical output checks. A successful MP4 alone is insufficient:
the security disposition must also be accepted. If unexpected egress or policy
rejection recurs, stop, preserve evidence and return to Gate 1; never retry around it.

## Gate 3 — production silent preview

Only following an accepted diagnostic and explicit approval for production:
verify frozen plan/props/source/staged asset hashes and frame count, then
render into a new local output directory via the existing ContentFlow silent
pipeline, not the interrupted directory. Record exact input hashes, runtime
fingerprints and approval reference locally; any changed input requires renewed
preflight and scope verification. Check complete contiguous frame sequence,
1080 x 1920, 30 fps, expected duration, no audio, and full FFmpeg decode.
Retain existing controls. After technical success, require independent human
visual approval before ElevenLabs voice; no publication is implied.

## Independent defect corrected

Python round() uses ties-to-even and JS Math.round() rounds positive half
frames up. The verified current production plan contains such a half frame.
Python now uses a shared scene_frames/plan_frame_count helper for timestamp
alignment, silent sequence validation and artifact review. A mocked regression
test verifies 2.95 + 2.5 seconds = 164 frames rather than 163. Four focused
mocked safety tests passed; the actual render and local integrated suite are
not validated. No new paid API calls, asset changes or publication.

References (context, not authorization):
- Remotion browser executable: https://www.remotion.dev/docs/browser-executable
- Microsoft Sysmon: https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon

## 2026-12-26 update: later rejection recovered

The user supplied a literal excerpt of the subsequent auto-review rejection
for polling the local integrated test suite (session 20372). It identifies
`dc.services.visualstudio.com` and describes an unknown HTTPS payload with
no explicit authorization. This is separate from the initial interrupted
render whose full alert is still unavailable. Session 20372 is not an incident
ID. No originating process or actual payload is known. The full supplied
excerpt is preserved locally in an ignored evidence file.

Microsoft identifies the hostname as a public-cloud Application Insights
telemetry endpoint on TCP 443 (see
https://learn.microsoft.com/en-us/azure/azure-monitor/fundamentals/azure-monitor-network-access).
The vendor identity does not establish data safety or authorize egress.
A read-only literal search of 20,110 local text source/configuration files
(79 project files, 12,779 Node dependency files and 7,252 Python dependency
files) found no matching Application Insights hostname or SDK identifier
among the searched strings. Binary code, dynamically constructed strings,
excluded cache directories, and host processes were outside the search;
negative static evidence is not attribution. No renderer or blocked suite
was launched, no endpoint contacted, and no policy was changed.

Request security-owner review of both incidents, process attribution and
explicit scoped permission for a diagnostics-only silent synthetic fixture
under existing controls with no external data transfer. Do not treat
permission to render as consent to send unknown telemetry. Until the owner
provides a disposition, HOLD remains active.

## 2026-12-26 update: native inspection and diagnostic fixture

Read-only binary inspection searched ASCII and UTF-16LE literals in 89
executables/native libraries (509,174,697 bytes), followed by direct checks
of existing FFmpeg, ffprobe and Chrome fingerprints. No exact destination
or Application Insights host was found. Bun contained one generic string,
`applicationinsights-native-metrics`, in a list of package names; this is
not evidence of an active SDK, network connection or attribution. The
separate Application event-log metadata query was denied; previously denied
security logs were not retried. No network probe or media process launched.

An asset-free synthetic VideoPlan is now frozen locally at
`out/security/render-egress-20261224/synthetic-diagnostic-props.json`:
five seconds, two scenes, 150 frames at 30 fps, no audio or external assets.
Schema and frame accounting validated offline; no renderer invocation. The
file is ignored, not a bypass, and is only for the already specified gated
diagnostic after an authorized security disposition.

OpenAI's published description of automatic review states that rejection
can lead to a safer alternative or a request for direction and that review
does not remove workspace restrictions:
https://help.openai.com/es-es/articles/11369540-using-codex-with-your-chatgpt-plan .
The official support channel is the remaining available escalation outside
this thread; no policy edits, altered review mode, or support submission
have been made. The endpoint remains unauthorized and the HOLD unchanged.
