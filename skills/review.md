# Review v1
Review the actual artifact against the general rubric, resolved brief and the saved channel profile/guide. Brand and voice checks are channel-specific; do not lower blocking requirements. Check decoding, streams, resolution and duration;
visual freezes, black frames, text clipping and relevant visuals; intelligibility,
silence, clipping and mix; caption timing, accuracy, safe placement and readability;
opening hook, standalone clarity, payoff, pacing and factual integrity; rights
and required disclosures. Use config/review-rubric.v1.json for the category weights.
Return decision pass/repair/reject, category scores with evidence, blockers,
warnings, precise repair actions, artifact ID, reviewer/model and timestamp.
Blocking failures override scores. At most one automatic repair cycle by default.
Provider errors are not passes. Phase 1 only probes streams and duration; scoring,
multimodal analysis and automated repair belong to phases 2–3.
