# Publish v1 (deferred)
Use the selected channel's actual configured destination, never infer a publishing account from a display handle. Run `python -m contentflow.evals review-release --job <job> --evidence <evidence.json> --destinations <destinations.json>` for the exact rendered job. A nonzero exit, serious violation, missing rights or factual evidence, unresolved required disclosure, changed artifact or unmatched approval blocks release. This is a declared-evidence and technical gate; a qualified reviewer must verify the underlying evidence and current platform policies. Require passing review for the exact artifact plus explicit authorization for each
destination, account, visibility, metadata and time. Resolve platform-specific
metadata and disclosures, including audience and synthetic media. Use authorized
provider or official APIs, never browser workarounds. Persist approval and
idempotency keys per artifact/platform/account. Save provider IDs, check status,
report partial failures and retry only transient errors without regenerating the
video. No publishing integration is provided in phase 1.
