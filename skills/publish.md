# Publish v1 (deferred)
Use the selected channel's actual configured destination, never infer a publishing account from a display handle. Require passing review for the exact artifact plus explicit authorization for each
destination, account, visibility, metadata and time. Resolve platform-specific
metadata and disclosures, including audience and synthetic media. Use authorized
provider or official APIs, never browser workarounds. Persist approval and
idempotency keys per artifact/platform/account. Save provider IDs, check status,
report partial failures and retry only transient errors without regenerating the
video. No publishing integration is provided in phase 1.
