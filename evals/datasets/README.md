# Synthetic benchmark v1

36 deliberately synthetic briefs, six categories × six cases. Twelve development
cases (two per category), 24 test cases (four per category). All use the AInsider
profile. These are editorial stress tests, not published videos, ground-truth
retention data or customer results. No real user artifacts were copied. The split
is an engineering holdout, not guaranteed statistical independence; avoid tuning
against the test set. Add separately sourced, consented examples as a future
dataset version; keep the version and evaluation criteria fixed between paired arms.

`wait-why.v1.jsonl` is a separate four-case synthetic English benchmark for the Wait, Why? profile (two dev and two test cases). It checks channel integration, factual constraints and graph wiring; it contains no published performance data. Keep it separate from the established AInsider benchmark.
