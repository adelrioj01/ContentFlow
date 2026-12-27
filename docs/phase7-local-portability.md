# Phase 7 preparation — local planning portability

## Decision

Keep the working local multimedia workflow unchanged. A future hybrid system
has two useful boundaries: a stateless planning/evaluation worker (text,
structured contracts, local job metadata) and a local multimedia worker
(original media, audio, Remotion, FFmpeg). Do not deploy either to cloud until
the complete phase-4 pipeline passes editorial and technical acceptance.

`Dockerfile.planning` is an optional **planning/evaluation-only** local image.
It copies a default-deny set of source and versioned configuration, runs as a
non-root user, and has a simulated benchmark as its default command. It does
not include private assets, `.env`, local jobs, media renderer, application
dashboard, publishing credentials or hosted infrastructure. A Docker build
needs the base image and Python package access; the runtime smoke may use no
network. The base image tag and direct dependencies are versioned, but the
image is not content-digest-pinned and all transitive dependencies are not
locked. Do not claim bit-for-bit reproducibility.

## Intended local smoke (not executed in Docker)

The planning image explicitly copies the production guide and the three role
instructions used by the direct planner and LangGraph. Their paths appear in
both `.dockerignore` and the Dockerfile. Portable knowledge datasets are
allowlisted by filename to exclude private local datasets.

From the integrated checkout, once Docker's local Linux engine is available:

```powershell
docker build -f Dockerfile.planning -t contentflow-planning:local .
docker run --rm --network none contentflow-planning:local
```

The container's default job is ephemeral; to retain local metadata, explicitly
bind-mount a writable `out/` directory to `/app/out` with appropriate host
permissions. Do not mount the original media archive or pass API credentials
for this offline smoke. The container is not a security sandbox for arbitrary
untrusted code or a managed multi-tenant deployment.

## Validation and release boundary

The Docker CLI is present on the current Windows machine (29.7.2), but the
local Linux engine is unavailable. No build, image pull, container start,
cloud service, or new paid resource was attempted. The native Python/Bun
offline tests are the validated runtime; the Dockerfile and default-deny
context are implementation preparation, not a validated image.

GitHub Actions continues to use its existing Ubuntu job, with a dependency
consistency check and complete simulated datasets for both configured channels.
This verifies wiring/regressions without sending model requests. No new cloud
runner, subscription, deployment, schedule or external artifact storage.

## Future migration criteria

- Measure full autonomous video quality and actual run duration/cost first.
- Separate planning artifacts and media via a versioned immutable manifest,
  use channel-scoped access controls and an explicit human release gate.
- Compare the existing local scheduler with managed queues only after there
  is measured workload, concurrency or availability pressure.
- Container build/scan, reproducible dependency lock, deployment secrets and
  recovery procedure must pass validation before a cloud worker is enabled.
