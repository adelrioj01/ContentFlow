# Wait, Why? — migration and local asset audit

## Status and scope

The Spanish Don Eustaquio archive was inspected under the local `ContentFlowX/mi-canal` directory. The working checkout is `feat/wait-why-channel-v1` in `adelrioj01/ContentFlow`; its original head (`4dd0c2d`) already contains `feat/contentflow-foundations-v1` at `34256be` (zero commits behind, three provisional files ahead). This migration keeps that history and the baseline/agentic pipeline. The original archive is untouched. No channel connection, external media upload, live voice generation or publication is part of this migration.

## Archive audit

The source contains 16 episode directories (001 and 003–017), the Spanish editorial guide, ideas bank, animation roadmap, shared tools and the approved 015/017 references. An aggregated inspection, excluding dependency caches and large temporary trees, found roughly 841 MiB of assets and project material. Counts are approximate: 98 Python scripts, 42 JavaScript files, 156 JSON files, 41 Markdown files, 28 HTML files, 69 PNGs, 786 JPEGs (mostly QA), 103 MP3s, 68 WAVs and 50 MP4s. The archive is much larger if caches and dependencies are included. These are counts of files, not counts of assets cleared for distribution.

| Source area | Audit and migration | Decision |
| --- | --- | --- |
| `GUIA.md`, `IDEAS.md`, `ROADMAP-ANIMACION.md` | Full editorial guide translated to `channels/wait-why.md`; cross-checked against the source sections. Ideas are a research bank, not verified claims. The roadmap identifies unfinished rig work. | Translate/adapt; preserve source. |
| `episodios/015-la-bofetada-de-jonatan/outputs/pixel-art/personajes/` | Eight canonical PNGs, front and profile for `don-eustaquio`, `jonatan`, `crush`, `cura`. Character identity and asset IDs retained. | Reuse exact art locally. |
| `015.../outputs/pixel-art/poses/`, `escenarios/` and views | 15 pose/sheet PNGs, four environments of the festival and bell tower, two identity reference sheets. `015.../work/prompts-pixel-art.md` records production provenance. | Reuse poses/backgrounds; references remain local. |
| `017-el-mes-de-las-cuotas/work/{salon,parque,mesa,productos}-imagegen-v1.png` | Approved living room, park, empty table and product sheet. Compare `work/comparativa-v3-v4-final.jpg` and the final MP4 for finish, perspective, labels and polish. | Reuse original files; stage as layered background/prop assets. |
| `001-inflacion`, `003-el-partido`, `004-la-ipo`, `005-el-sofa`, `006-el-3x2`, `007-interes-compuesto`, `008-trading-expres`, `009-tarjeta-de-credito`, `010-fondos-indexados-etf-acciones` | Earlier treatments, drafts, renders and work scripts. Topics can seed adaptations (inflation, IPOs, compound interest, consumer credit and investments). | Adapt story, sources, terminology, current figures and jurisdiction; preserve original drafts. |
| `011-el-descuento-de-jonatan`, `012-el-gimnasio-de-jonatan`, `013-el-bizum-de-jonatan`, `014-la-app-que-jonatan-borro`, `015-la-bofetada-de-jonatan`, `016-la-bolsa-que-encogio`, `017-el-mes-de-las-cuotas` | Later character-led discounts, gym, peer payments, subscriptions, supply/demand, shrinkflation and installments. | Original animated treatment; localize the context (e.g. Bizum is specific to Spain). Use primary sources for material claims. |
| `015.../work/alinear_captions.py`, `017.../work/tipografia.py`, `montar_final.py`, `bocas.py`, `apertura.py`, `explicacion.py` | Original procedural Python compositing, mouth poses, title/caption styling, time mapping and scene-specific movement. | Preserve source. Generalize only contracts and reusable renderer behavior now; full character rig and exact retiming adapter remain development work. |
| `015.../work/sonido.py`, `017.../work/sonido_final.py`, `cierre.py`, `cierre-sfx.wav` | Procedural effects and CTA cue. The final effect mix is tied to the Spanish edit. | Reuse the standalone confirmation WAV locally; reuse original sound design techniques and re-time stems for English when needed. |
| `015.../outputs/locucion-eric-es-ES.mp3`, `017.../outputs/locucion-eric-es-ES.mp3` | Approved Spanish narration for timing/delivery reference. Previous episodes include voice experiments. | Preserve originals. Audition Eric in English using approved voice ID and language/accent. No silent substitution. |
| `herramientas/titulos-subtitulos.js`, `herramientas/cierre/`, `herramientas/comparar_calidad.py`, `herramientas/previs_animacion.py`, `herramientas/revisar_exportacion.ps1` | Common titles, review, scene tests, closing assets, and FFmpeg QA. Original CTA speech and labels are Spanish. | Use shared story captions and Follow/Following in Remotion; existing FFmpeg/eval checks; retain old tools as references. |
| Tests, contact sheets, intermediate outputs, SDK caches, models and working packs | Useful local evidence; not needed in a channel configuration. Links to external videos are editorial reference. | Keep excluded from Git; do not assume media redistribution rights. |

### Cast and naming

Use Professor Eustace and Johnny as the initial English display names of `don-eustaquio` and `jonatan`. Preserve their artwork, age/personality, clothes and silhouettes. The original `crush` and `cura` are Johnny's crush and The Priest/Father; an optional personal name (e.g. Jess) needs approval. The referee in episode 016 is The Referee; original procedural poses are in that episode's `work/apertura.py`. The episode 014 mother becomes Mom/Mum depending on approved market. The early 001 vendor becomes Shopkeeper and precursor Lucía/Mateo may become Lucy/Matthew when that source story is adapted. Historical roles and original IDs remain traceable in the archive; no new designs or voice identities have been created.

### Local staging

`channels/wait-why.assets.json` catalogs 38 selected original files by source-relative path, hash, byte size, provenance, purpose and pending rights status. The 32 preview files are byte-preserving copies (about 20 MB) in ignored `public/channel-assets/wait-why/`; the six reference-only files are hash-verified without copying. This is a curated renderer inventory, not a claim that every work file or historical character is a standalone sprite. Historical source and all Spanish media remain in `mi-canal`.

From the cloned ContentFlow root (adjust `--source-root` to the archive on other machines):

```powershell
python -m contentflow.assets --manifest channels/wait-why.assets.json --source-root ../mi-canal
python -m contentflow.assets --manifest channels/wait-why.assets.json --source-root ../mi-canal --materialize
```

The importer validates path containment, sizes and SHA-256 before writing; re-running an identical materialization is idempotent and changed assets are rejected. No credential, actual account, voice ID, signed URL or binary source file is added to Git by this migration. The `pending_review` declarations require proof of rights before using those assets in a release or distributing them.

## Implemented shared integration

| Component | Implementation |
| --- | --- |
| Channel profile and guide | `channels/wait-why.json` v1.0.0, complete English guide, 65-second creative default derived from the approved ~62-second cut. `@waitwhy-preview` is a placeholder for local branding; not an account authorization. `ELEVENLABS_WAIT_WHY_VOICE_ID` is isolated. The channel requests `eleven_v4`; confirm direct API compatibility before an actual synthesis. |
| LangGraph and baseline | Existing channel guide injection, creative research, ranking, script/review and visual/review loops; no new orchestration. Story planning can propose layout and CTA but cannot invent asset paths or measured timings. Attach verified assets to a saved render plan. |
| Remotion | Additive story layout with background at full strength and independent image layers in normalized bounded coordinates, optional position interpolation, readable one- or two-word captions and optional exact per-word timing, and a centered Follow-to-Following button with timed confirmation audio. Existing default cards remain unchanged. The Python and Zod contracts have corresponding checks. |
| Audio and timing | Existing ElevenLabs adapter and per-channel voice selection remain shared. Respect explicit word timing when fitting audio; reject incompatible timing instead of silently shifting words. Cue audio is supported on the final CTA. The multi-track per-scene audio and advanced lips/pose rig of 015/017 are still local production techniques. |
| Media validation | Validate all scene layer and cue paths alongside the existing voice, music and scene assets. Model-generated plans cannot invent any of these paths. Existing technical review and signal diagnostics remain active. |
| Evals | Separate `evals/datasets/wait-why.v1.jsonl` with 4 synthetic English cases; existing benchmark retained. New shared, independent release compliance gate covers destination policy, rights, disclosure, facts, originality and exact human approval. |
| Langfuse | Existing local trace/metadata-only export, adding `compliance_review` to the allowlist. No credentials or media sent. No live Langfuse export executed. |
| Cross-platform fixes | Close SQLite ledger connections explicitly (Windows locks temporary databases). Find the Bun Windows `.exe` Remotion shim as well as npm `.cmd`. Remove ignored example audio from Remotion default props to prevent inherited Spanish audio in silent previews. |

The new story layout is a reusable composition layer, not a complete recreation of the procedural 017 renderer: the local gag, phone popup motion, body/foot poses, mouth timing, collision and lighting judgments still require the creator/reviewer loop. Use existing data and scene-specific source when adapting them. No asset redesign or regeneration was performed.

## Validation and release boundary

```powershell
python -m contentflow --brief content/brief.wait-why.example.json --channel wait-why --workflow agentic --dry-run
python -m contentflow --plan content/plan.wait-why.preview.json --channel wait-why --voice-provider none --dry-run
python -m contentflow.evals run --dataset evals/datasets/wait-why.v1.jsonl --split all
python -m contentflow.evals run --split dev --limit 2
python -m unittest discover -s tests -v
bun run check
```

The preview plan uses the existing living-room and park background and exact canonical character assets, a sample fictional text, and original CTA cue. The short local preview is a rendering/asset compatibility test, not a new finished episode or publication-ready asset. The benchmark is simulated fixture wiring, not a measure of audience retention or editorial quality.

Validation executed on the Windows checkout with the pinned Python dependencies and Bun lockfile:

- 69 Python unit/integration tests passed, including original AInsider/legacy, LangGraph checkpoint/revision/budget tests, asset staging, story rendering contracts and fail-closed compliance.
- TypeScript checks passed. The separate English simulated benchmark passed four cases for each arm; the existing AInsider smoke passed two cases for each arm. These results validate routing and contracts only.
- The local 8-second Remotion preview rendered as H.264, 1080 × 1920, 30 fps with the AAC confirmation cue. Full technical decoding passed. Sampled frames confirmed original Johnny/Eustace images, the living-room table occlusion, the park background, readable text and Follow→Following. The deliberately simple movement is a position-interpolation test; it omits a finished walk cycle, voice and episode-level sound design.
- The same artifact was submitted to the local release-review CLI with deliberately unresolved rights and empty destinations; it returned `review_required`, `publication_ready: false`, exit code 1. This verifies the actual release boundary on a rendered artifact. Signal diagnostic warnings (including deliberate silence/still intervals) remain unapproved.
- Local artifact, diagnostics and contact sheet are in ignored `out/jobs/20261223T155046Z-c8796deb/`; no test media is committed. A Windows sandbox temporary directory containing `!` initially broke Webpack and the packaged audio mixer crashed under the sandbox; using an isolated temp folder and permitted local execution produced the validated preview.

See the [shared release review](evaluation-and-observability.md#release-review-compliance) for exact evidence fields and commands. Serious findings and missing/unknown evidence prevent readiness regardless of creative quality. An accepted compliance form should follow a human review of the actual cut and current policies. The evaluator validates declarations and exact artifact/metadata binding, not independent licensing, real-world truth, identity or live policy enforcement. The project still has no publication adapter. No external publication can be performed by the CLI.

## Decisions requiring approval

1. Primary English market, vocabulary, accent, currency and scheduling zone; use broad English in drafts in the meantime.
2. Authorized voice ID and English audition (Eric is the original reference); actual API model availability, pronunciation and tone. No replacement voice or paid generation has been chosen.
3. Final English proper names for unnamed supporting roles, display handle, and authorized platform accounts. The provisional handle does not identify a live account.
4. Rights and scope of use for each selected visual, audio, font and reference asset. Media must remain local unless the user approves an evidenced necessity and rights scope.
5. Approve an English script, review its finished animation and voice, record platform-specific disclosure/factual/originality evidence and approve the exact artifact and final destination metadata before publishing.
