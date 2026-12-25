# Phase 8 preparation — channel-scoped local operator overview

`python -m contentflow.operations --channel wait-why` reads a bounded set of
metadata from `out/jobs/`. It requires an existing explicit channel and checks
the saved channel profile/version and guide digest, job ID, status and stage.
It does not read other channels' usage records, generated content, provider
credentials, private media or model prompts. It includes local video presence,
recorded technical status, current-guide match, historical release-ready flag,
known LLM request counts and list-price estimates only when complete.

Actual local check on the current checkout: Wait Why had four attributed
normal jobs, three failed at rendering and one completed with a video present
and a recorded technical pass. All four used older saved guide snapshots and
had no complete LLM cost record. The selected AInsider view had zero normal
jobs in this particular `out/jobs/` directory. This does not mean AInsider has
never produced a video: benchmark runs and separately assembled production
artifacts are deliberately excluded. No release authorization is granted.

The operator can correlate this with the separately scoped historical cost
inventory and benchmark reports. Do not combine missing estimates with zero
or conflate recorded technical gates with current artifact validity.

## Minimal channel onboarding

1. Copy the versioned profile/guide templates in `channels/` to one new slug,
   validate brand identity, audience/language, voice environment variable and
   editorial requirements. See `channels/README.md`.
2. Verify asset availability, provenance, scope and owner authorization; stage
   only byte-verified designated preview resources. Keep source media local.
3. Validate a channel-specific brief without credentials or network. Run the
   simulated fixtures for its contracts before spending credits.
4. Configure the approved channel's provider credentials independently. Use
   operator-only permissions for new tools, explicitly scoped knowledge and
   estimated per-job budgets. Record real results separately.
5. Review a private silent preview and obtain approval before narration where
   required by the channel, then review the exact final artifact/destination.

This is the foundation of an operator surface, not a GUI, authenticated
multi-tenancy, tenant-enforced filesystem isolation, job queue or scheduler.
Those require concrete multi-user needs, identity/access decisions and a threat
model, not just another framework. Never expose this local overview on an
untrusted network without implementing proper authentication/authorization.
