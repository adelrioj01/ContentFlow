# Phase 4 - real private final render (pilot 004, 2026-12-24)

## Approval and execution

The user explicitly approved the revised script and the 60 s silent visual cut, then authorized narration and a private final render. Two human approval gates completed; no publication was authorized or attempted. A prior autonomous agentic visual gate remained blocked; the private production recovery was human-directed with the assistant running local commands.

## Provider evidence

- Direct ElevenLabs API, HTTP 200 on the only attempt (no fallback, no retry). Existing configured Wait Why voice and model eleven_v4, language en; one continuous recording.
- Exact approved input: 139 words, 856 characters, SHA-256 59fdd9c48bf5d4f15dca3c6a0d0f9da7d33f3b58dfde7061bec28538b5e1f909.
- Actual provider response latency: 19.359 s; original MP3 duration 57.730612 s, 924,150 bytes. Both alignment strings matched the entire approved input and yielded 139 word marks. This is provider alignment, not an independent speech transcript or accent assessment.
- No character-charge header was returned; actual ElevenLabs credits/USD charge remains unknown. Do not equate 856 submitted characters with billing units. The earlier OpenAI-only cumulative list-price estimate remains USD 0.23399475, not an invoice.

## Final artifact and QA

Folder: out/human-review/pilot-004-approved-script/. Video: wait-why-phase4-private-final.mp4. SHA-256 66b26f5eb8ea49c66f7f2c9f90af8c72f03e59db04af3b6c16c41151a01a8638. Original TTS and raw alignment, edited voice and effects stems, shot timing, representative stills and technical reports are retained locally and excluded from Git.

- 59.100 s, 720x1280 H.264 yuv420p, 30 fps (1,773 frames), AAC stereo at 48 kHz, 5,109,669 bytes.
- Actual final rendering and mux wall-clock: 17.11 s (includes final sample sheet and audio editing, excludes the TTS request); combined TTS plus final render 36.469 s. Earlier visual-only render separately measured 48.25 s; no claim of total job latency including approvals or planning.
- Exact word timing from provider, two small silence inserts (0.46 s and 0.50 s) between phrases, no voice tempo changes; retained 16 approved visual beats and existing CTA cue. Reused notification and comic impact samples from original episode effects stem. No new music.
- Full video/audio FFmpeg decode succeeded; no black intervals of 0.15 s or longer at configured thresholds. Integrated loudness -16.0 LUFS, LRA 2.5 LU, true peak -1.5 dBFS.
- Midpoint stills inspected; no independent editorial or blind rating performed. The pilot has repeated footage and limited visible mouth animation, and there is no independently verified speech or subjective listening quality score.

## Interpretation and next steps

Actual audio generation through the direct configured API and private end-to-end rendering using real existing assets are now validated for this human-assisted pilot. The LangGraph agentic-to-render path is NOT validated end to end; the baseline vs agentic benchmark remains inconclusive, and these manually staged visuals must not be attributed to either arm as a win.

The technical result demonstrates API integration, secret handling, deterministic multimedia assembly, word-level alignment, measurement and operational QA. To complete Phase 4, obtain independent paired quality ratings on the same brief, address autonomous visual asset binding and render both arms with equivalent settings, capture complete usage and billing evidence, then implement/test model routing, cache and monetary guardrails. No new provider spend was authorized beyond the approved TTS, no cloud deployment, no publication.
