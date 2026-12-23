# Channel profiles

Each channel has two versioned files:
- `<channel_id>.json`: validated identity, creative defaults and per-channel voice environment variable.
- `<channel_id>.md`: editorial instructions for planning and future evaluations.

AInsider is the first configured channel. Jonatan and other formats are not assumed
to be independent channels without a confirmed identity.

## Add a channel
Copy ainsider.json and ainsider.md to files with a new lowercase slug (letters,
numbers and hyphens). Update the matching channel_id, profile_version, branding,
audience, language, tone, target duration, and a distinct ELEVENLABS_*_VOICE_ID
environment variable. Set that variable locally to a voice you are authorized to
use; do not store API keys or voice credentials in Git. Customize the Markdown
guide. The JSON is checked against schemas/channel-profile.v1.json.

Select the channel by `--channel <id>` or by including `channel_id` in a creative
brief. A brief may override audience, language, tone and target duration. The
channel owns brand name, tagline and handle; conflicting supplied identity fields
are rejected. If processing an existing plan, these identity fields must already
match. A selected channel requires its own ElevenLabs voice ID or an explicit
`--voice-id`; the old global voice is not silently reused across channels.

Every selected-channel job saves the exact profile and guide for reproducibility.
This is configuration-based multi-channel support, not tenant authentication,
database security or a publicly deployed multi-tenant platform.

## Wait, Why?

The English channel has a separate voice environment variable and optional channel-specific `elevenlabs_model_id`. The existing global setting remains the fallback for profiles without a model override. A provisional preview handle is branding only; no destination is configured.

`wait-why.assets.json` catalogs original legacy assets. Run the shared `python -m contentflow.assets` command with the manifest and explicit source root to verify or stage local copies. See [migration and preview commands](../docs/wait-why-migration.md). The preview directory is gitignored; publication requires separate rights evidence and release review.

For new story drafts, run the agentic workflow with `--plan-only` first, then attach real backgrounds, persona poses and measured timing to the saved render plan. Preparation stops before voice generation when a story scene still lacks verified visual references.

## Phase 4 pilot
See [real validation and local preflight](../docs/phase4-real-validation.md).
The benchmark compares plans using the same channel guide and fixed model before
routing experiments. Explicit environment files are supported; no credentials
are implicitly imported from parent directories. The existing human approval
and release gate remain unchanged.
