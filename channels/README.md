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
