# ContentFlow assisted production (v1)

Read the [common protocol](production-common.md), [production guide](../production-guide.md), shared status, and channel profile and guide. Use the existing ChatGPT and Codex workflow with authorized tools and local components.

## Execution

- Coordinate sourced research, original ideas, ranking, script, and editorial review. Reuse the channel catalog and the shared brief, plan, and validators.
- Ask the user to select the idea and approve the script. Use the approved channel voice through the authorized ElevenLabs API or connector. Approve the recording and marks before planning animation. Review the scenes with narration.
- Assemble and run authorized local checks directly. Inspect the audiovisual output and obtain approval of the final cut and exact destinations before publication.

## Scheduling Wait Why with Metricool

Prepare a local package for YouTube Shorts, Instagram Reels, and TikTok. Chat approval must identify the exact final video, Metricool brand and three accounts, copy, visibility, publishing options, and schedules with time zones. Use the [release review](../evaluation-and-observability.md#release-review-compliance) for rights and AI labels.

1. Verify the connected profiles under the Wait Why brand. Present formats, platform options, and schedules for approval. Use the browser for the authorized initial connection.
2. Run `python -m contentflow.metricool prepare --job JOB --intent INTENT.json --output JOB/metricool-packet.json`. The final job contains `manifest.json`, `video.mp4`, and `props.json`. The local packet binds the video and props hashes to the proposed settings. Create a fresh packet for changes.
3. After explicit approval, record standard release evidence and include `metricool_approval` with `packet_sha256` and the user message's `chat_reference`. Run `python -m contentflow.metricool check-handoff --job JOB --packet JOB/metricool-packet.json --evidence EVIDENCE.json`. Proceed only after `ready_for_metricool_planner` and verification of the matching user approval in chat.
4. In the verified brand and accounts in the [Metricool planner](https://app.metricool.com/), check the MP4 SHA-256, upload the approved local file, and select auto-publishing. Verify format, account, visibility, caption, date, time zone, AI label, audience settings, and auto-publishing before saving. Leave a destination pending if an approved option is unavailable. Use the authenticated browser session for the authorized operation.
5. Before retrying, verify the planner for duplicates by brand, account, date, and content, especially after an ambiguous save. Record a receipt with platform, status, date, and any ID or link. Preserve confirmed scheduling if another destination failed. Obtain approval of a fresh packet when the asset or settings change.

The intent has `brand` and three `destinations`, each with `platform`, `account`, `visibility`, `publish_at`, and `metadata`. Set `platform` and `metadata.format` to `youtube` / `short`, `instagram` / `reel`, and `tiktok` / `video`. Metadata includes `caption` and `ai_label`. YouTube also needs `title` and `made_for_kids`. Instagram can include `show_in_feed`. TikTok can include `allow_comments`, `allow_duet`, and `allow_stitch`. Use an ISO 8601 timestamp with an offset and minute precision, such as `2027-01-05T18:00:00-05:00`. Drafts may have `publish_at: null`.

Use the planner's direct local upload to keep private assets local until approved delivery. Its MCP integration accepts asset URLs. [Metricool file upload](https://help.metricool.com/es/como-anadir-imagenes-y-videos-a-tus-publicaciones-en-metricool-b26gi) · [Metricool MCP scheduling](https://help.metricool.com/es/mas-opciones-de-programacion-con-el-mcp-de-metricool-ylkdd)

## Costs and handoffs

Request authorization before paid independent API use. Record tools, revisions, known charges, and unknown telemetry accurately. For hybrid production, pass compatible briefs, scripts, plans, reviews, and evidence between stages. Record manual interventions.

## Starter prompt

> Produce an original Wait Why video in assisted mode. Follow the common and assisted protocols and the channel guide. Propose five ideas, recommend one, and follow the approval milestones.
