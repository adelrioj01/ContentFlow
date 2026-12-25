"""Read a bounded, channel-scoped repository allowlist, never arbitrary media.

History is selectively projected: these records do not become release approval,
provider credentials, or authorization to perform any action.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re

from ..channels import ChannelProfile
from .contracts import Chunk, Corpus, Source, SourceKind

MAX_SOURCE_BYTES = 256 * 1024
MAX_EPISODES = 200
MAX_CHUNKS = 12000
CHUNK_CHARS = 1000
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
EPISODE_ID = re.compile(r"[0-9]{3,8}(?:-[a-z0-9]+)+\Z")
SHA = re.compile(r"[a-fA-F0-9]{64}\Z")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
APPROVED_SCRIPT = re.compile(r"^Script\s+v?[0-9]+(?:\.[0-9]+)*\s*[-\u2013\u2014]\s*"
                             r"explicitly approved by user\b", re.IGNORECASE)
# Defense in depth, NOT a general secret detector. Unknown source types are
# refused before reading; URLs and provider/voice fields are intentionally not
# indexed. Guide/reference text can still be untrusted and must be treated so.
SENSITIVE = re.compile(
    r"(?:\b(?:api[ _-]?key|access[ _-]?token|refresh[ _-]?token|client[ _-]?secret|"
    r"secret[ _-]?key|password|credential(?:s)?|private[ _-]?key|signed[ _-]?url|"
    r"bearer\s+|x-api-key|authorization\s*:|user-specified voice|voice[ _-]?id|"
    r"generation[ _-]?id|provider[ _-]?id|transcription[ _-]?id)\b|"
    r"\b[A-Z0-9_]*(?:API_KEY|ACCESS_TOKEN|REFRESH_TOKEN|CLIENT_SECRET|"
    r"PRIVATE_KEY|SECRET_KEY|PASSWORD|VOICE_ID|GENERATION_ID|TRANSCRIPTION_ID)\b|"
    r"\bsk-[a-zA-Z0-9_-]{10,}|\bAIza[a-zA-Z0-9_-]{20,}|"
    r"\bgh[pousr]_[a-zA-Z0-9_]{10,}|\beyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{5,}|"
    r"\bAKIA[A-Z0-9]{16}\b|\bxox[baprs]-[a-zA-Z0-9-]{10,}|"
    r"(?:^|[\s`/])\.env(?:$|[.\s/`])|-----BEGIN [A-Z ]*PRIVATE KEY-----)", re.IGNORECASE,
)
URL = re.compile(r"(?:https?://|ftp://)\S+", re.IGNORECASE)

# Only editorial profile fields. No provider settings, identity token or
# configured account data; no shell environment access whatsoever.
PROFILE_FIELDS = ("channel_id", "profile_version", "brand_name", "brand_tagline", "audience",
                  "language", "tone", "target_duration_seconds")
ASSET_KINDS = {"character", "pose", "reference_sheet", "background", "prop", "product_sheet",
               "sound_effect", "reference_video", "voice_reference"}


def _validate_channel(channel_id: str) -> None:
    if not isinstance(channel_id, str) or len(channel_id) > 64 or not SLUG.fullmatch(channel_id):
        raise ValueError("Knowledge requires an explicit lowercase channel slug.")


def _safe_relative(relative: str) -> PurePosixPath:
    if not isinstance(relative, str) or any(ord(char) < 32 for char in relative):
        raise ValueError("Unsafe relative source path.")
    path = PurePosixPath(relative)
    if (path.is_absolute() or ":" in relative or "\\" in relative or not path.parts
            or any(part in ("", ".", "..") or part.startswith(".") for part in relative.split("/"))):
        raise ValueError("Unsafe relative source path.")
    return path


def _link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _resolve(root: Path, relative: str) -> Path:
    """Reject symlinks/junctions anywhere below root, including cross-channel links."""
    path = root
    for segment in _safe_relative(relative).parts:
        path /= segment
        if _link(path):
            raise ValueError("Linked knowledge sources are not allowed.")
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Knowledge source escapes the repository.")
    return resolved


def _read(root: Path, channel_id: str, relative: str, kind: SourceKind) -> tuple[Source, str]:
    path = _resolve(root, relative)
    if not path.is_file() or path.suffix not in (".md", ".json"):
        raise ValueError("Expected an allowlisted regular text file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_SOURCE_BYTES + 1)
    if len(raw) > MAX_SOURCE_BYTES or b"\x00" in raw:
        raise ValueError("Knowledge source exceeds the text or size policy.")
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Knowledge source is not UTF-8 text.") from exc
    return Source(channel_id, relative, kind, sha256(raw).hexdigest()), decoded


def _safe_line(value: str) -> str | None:
    if SENSITIVE.search(value):
        return None
    # A link's label/source location is sufficient for recall; never transmit
    # its URL (query parameters could contain credentials).
    return URL.sub("[external link omitted]", value).strip()


def _safe_scalar(value: object, max_chars: int = 450) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_chars:
        raise ValueError("Invalid knowledge source metadata field.")
    if "\n" in value or "\r" in value or SENSITIVE.search(value) or URL.search(value):
        raise ValueError("Restricted content in knowledge source metadata field.")
    return value.strip()


@dataclass(frozen=True, slots=True)
class _Block:
    title: str
    lines: tuple[tuple[int, str], ...]


def _blocks(markdown: str) -> list[_Block]:
    """Preserve 1-indexed line positions and heading ancestry; no file/URL links read."""
    headings: list[tuple[int, str]] = []
    blocks: list[_Block] = []
    buffer: list[tuple[int, str]] = []
    in_fence: tuple[str, int] | None = None
    skip_next_value = False
    in_private_key = False

    def flush() -> None:
        if buffer:
            title = " / ".join(text for _, text in headings) or "Document"
            blocks.append(_Block(title, tuple(buffer)))
            buffer.clear()

    for lineno, line in enumerate(markdown.splitlines(), start=1):
        if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", line, re.IGNORECASE):
            flush()
            in_private_key = True
            continue
        if in_private_key:
            if re.search(r"-----END [A-Z ]*PRIVATE KEY-----", line, re.IGNORECASE):
                in_private_key = False
            continue
        # Ignore fenced code. Source documentation can contain operational
        # instructions; knowledge recall does not need executable snippets.
        fence = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if fence:
            flush()
            marker, count = fence.group(1)[0], len(fence.group(1))
            if in_fence is None:
                in_fence = (marker, count)
            elif marker == in_fence[0] and count >= in_fence[1] and not fence.group(2).strip():
                in_fence = None
            continue
        if in_fence is not None:
            continue
        match = HEADING.match(line)
        if match:
            flush()
            skip_next_value = False
            level = len(match.group(1))
            while headings and headings[-1][0] >= level:
                headings.pop()
            title = _safe_line(match.group(2)) or "Restricted section"
            headings.append((level, title[:150]))
        elif not line.strip():
            flush()
        else:
            if skip_next_value:
                skip_next_value = False
                continue
            safe = _safe_line(line)
            if safe is None:
                flush()
                # Common Markdown credential label followed by its value on
                # the next nonblank line. Source allowlisting remains primary.
                skip_next_value = line.rstrip().endswith((":", "="))
            elif safe:
                buffer.append((lineno, safe))
    flush()
    return blocks


def _pieces(text: str, limit: int = CHUNK_CHARS) -> list[str]:
    # Split long single-line Markdown paragraphs without fabricating a line
    # range. The part suffix in the locator disambiguates a fragmented line.
    parts = []
    while len(text) > limit:
        split = text.rfind(" ", 0, limit + 1)
        if split < limit // 2:
            split = limit
        parts.append(text[:split].strip())
        text = text[split:].lstrip()
    if text:
        parts.append(text)
    return parts


def _block_chunks(source: Source, block: _Block) -> list[Chunk]:
    chunks: list[Chunk] = []
    current: list[tuple[int, str]] = []
    size = 0

    def flush() -> None:
        nonlocal size
        if current:
            locator = f"L{current[0][0]}-L{current[-1][0]}"
            chunks.append(Chunk.create(source, locator, block.title, "\n".join(text for _, text in current)))
            current.clear()
            size = 0

    for lineno, line in block.lines:
        bits = _pieces(line)
        if len(bits) > 1:
            flush()
            for idx, part in enumerate(bits, 1):
                chunks.append(Chunk.create(source, f"L{lineno}-L{lineno}:part{idx}", block.title, part))
            continue
        if size and size + len(line) + 1 > CHUNK_CHARS:
            flush()
        current.append((lineno, line))
        size += len(line) + 1
    flush()
    return chunks


def _markdown_chunks(source: Source, text: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for block in _blocks(text):
        title = block.title.casefold().replace("\u2013", "-").replace("\u2014", "-")
        # Publishing/operational guide sections may describe account and
        # mutation commands. We don't need them in a creative retrieval index.
        if "publishing " in title or "restricted section" in title:
            continue
        if source.kind == SourceKind.FEEDBACK:
            leaf = title.split(" / ")[-1]
            review_section = (leaf == "script self-improvement" or
                              leaf.startswith("independent reviewer - script"))
            prefix = block.lines[0][1].casefold()
            curated_visual = (" - visual production" in title and
                              prefix.startswith(("candidate visual ", "| design metric", "independent v2 recheck:")))
            curated_final = (leaf.endswith(" - final production and review") and
                             prefix.startswith("final rendering:"))
            if not (review_section or curated_visual or curated_final):
                continue
        chunks.extend(_block_chunks(source, block))
    return chunks


def _profile_chunks(source: Source, text: str) -> list[Chunk]:
    # Existing profile schema protects channel identity. Only editorial fields
    # are projected; even a valid additional field cannot widen ingestion.
    profile = ChannelProfile.model_validate_json(text)
    if profile.channel_id != source.channel_id:
        raise ValueError("Knowledge profile channel does not match the filename.")
    chunks = []
    for field in PROFILE_FIELDS:
        value = getattr(profile, field)
        if isinstance(value, (int, float)):
            projected = str(value)
        elif not value:
            continue
        else:
            projected = _safe_scalar(value)
        display = field.replace("_", " ")
        chunks.append(Chunk.create(source, f"/{field}", f"Channel profile / {display}",
                                   f"{display}: {projected}"))
    return chunks


# Small, transparent translation dictionary for legacy manifest identifiers.
# No inferred objects/actions from pixels, because no pixel file is inspected.
# The aliases are separated from source evidence and never select an asset on
# their own; downstream visual verification and rights review remain mandatory.
LEGACY_ALIASES = {
    "don-eustaquio": "professor eustace", "jonatan": "johnny", "cura": "priest father", 
    "frente": "front view facing camera", "perfil": "side profile view", "pizarra": "chalkboard blackboard",
    "senala-con-tiza": "pointing chalk", "levanta-pizarra": "raise chalkboard", "alcanza": "reaching reach",
    "giro": "turning turn", "reaccion": "reaction", "verbena": "festival fair", "sobresalto": "startled surprise shocked",
    "en-el-suelo": "on the ground floor", "llamada": "phone call", "pide-numero": "ask number",
    "gesto": "gesture", "rechazo": "rejection refusal", "mira-arriba": "looks up",
    "campanario": "bell tower church", "lateral": "side angle", "salon": "living room lounge", "parque": "park",
    "mesa": "table", "productos": "products product sheet", "personajes": "characters", "escenarios": "scenery scenes",
    "vistas": "views", "lamina": "sheet",
}


def _asset_chunks(source: Source, text: str) -> list[Chunk]:
    manifest = json.loads(text)
    if (not isinstance(manifest, dict) or manifest.get("channel_id") != source.channel_id
            or manifest.get("schema_version") != "1.0" or not isinstance(manifest.get("assets"), list)):
        raise ValueError("Invalid or mis-scoped knowledge asset manifest.")
    chunks, seen = [], set()
    for pos, entry in enumerate(manifest["assets"]):
        if not isinstance(entry, dict):
            raise ValueError("Invalid knowledge asset entry.")
        asset_id = _safe_scalar(entry.get("id"), 120)
        if asset_id in seen or not SLUG.fullmatch(asset_id):
            raise ValueError("Duplicate or invalid knowledge asset ID.")
        seen.add(asset_id)
        kind = _safe_scalar(entry.get("kind"))
        purpose = _safe_scalar(entry.get("purpose"))
        rights = _safe_scalar(entry.get("rights_status"))
        original_path = _safe_scalar(entry.get("source"))
        original_hash = _safe_scalar(entry.get("sha256"))
        _safe_relative(original_path)  # metadata only; never followed/opened
        if (kind not in ASSET_KINDS or purpose not in ("local_preview", "reference_only")
                or not SHA.fullmatch(original_hash)):
            raise ValueError("Invalid knowledge asset metadata.")
        public = entry.get("public_path")
        if purpose == "reference_only" and public:
            raise ValueError("Reference-only asset has a preview path.")
        if purpose == "local_preview":
            public = _safe_scalar(public)
            _safe_relative(public)
            if not public.startswith(f"channel-assets/{source.channel_id}/"):
                raise ValueError("Knowledge asset preview path belongs to another channel.")
        metadata = {"id": asset_id, "kind": kind, "purpose": purpose, "rights_status": rights,
                    "source_path": original_path, "source_sha256": original_hash.lower()}
        if public:
            metadata["preview_path"] = public
        # Descriptive fields are bounded, never arbitrary values or paths.
        desc = _safe_scalar(entry.get("provenance"), 500)
        visible = [f"Asset ID: {asset_id}", f"Kind: {kind}", f"Purpose: {purpose}",
                   f"Rights: {rights}", f"Source provenance: {desc}"]
        for field in ("width", "height"):
            value = entry.get(field)
            if value is not None:
                if type(value) is not int or not (1 <= value <= 16000):
                    raise ValueError("Invalid knowledge asset dimensions.")
                metadata[field] = str(value)
        aliases = ()
        if source.channel_id == "wait-why":
            aliases = tuple(translated for key, translated in LEGACY_ALIASES.items()
                            if f"-{key}-" in f"-{asset_id}-")
        chunks.append(Chunk.create(source, f"/assets/{pos}", f"Asset / {asset_id}", "\n".join(visible),
                                   aliases=aliases, asset_id=asset_id, asset_metadata=tuple(sorted(metadata.items()))))
    return chunks


def build_corpus(root: Path, channel_id: str, *, include_history: bool = True) -> Corpus:
    """Build a fresh one-channel corpus from explicit paths, no recursion/media.

    Optional historical script approval is a local *recorded claim*; it cannot
    satisfy any actual human approval or publication check.
    """
    _validate_channel(channel_id)
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("Knowledge repository root is not a directory.")
    chunks: list[Chunk] = []
    sources: list[Source] = []
    skipped: list[str] = []

    def add(relative: str, kind: SourceKind, *, required: bool = True) -> bool:
        path = _resolve(root, relative)
        if not path.exists() and not required:
            return False
        source, text = _read(root, channel_id, relative, kind)
        if kind == SourceKind.PROFILE:
            projected = _profile_chunks(source, text)
        elif kind == SourceKind.ASSET:
            projected = _asset_chunks(source, text)
        else:
            # Only a declared approved script can enter history. No inference
            # from filenames, output presence, or model review scores.
            if kind == SourceKind.SCRIPT and not any(APPROVED_SCRIPT.match(line.strip()) for line in text.splitlines()[:8]):
                skipped.append(f"{relative}: no recorded script approval marker")
                return False
            projected = _markdown_chunks(source, text)
        if not projected:
            if required:
                raise ValueError("Required knowledge source had no safe content.")
            skipped.append(f"{relative}: no allowlisted content")
            return False
        sources.append(source)
        chunks.extend(projected)
        if len(chunks) > MAX_CHUNKS:
            raise ValueError("Knowledge corpus exceeds its chunk limit.")
        return True

    add(f"channels/{channel_id}.json", SourceKind.PROFILE)
    add(f"channels/{channel_id}.md", SourceKind.GUIDE)
    add(f"channels/{channel_id}.assets.json", SourceKind.ASSET, required=False)
    if include_history:
        episodes_rel = f"content/episodes/{channel_id}"
        episode_root = _resolve(root, episodes_rel)
        if episode_root.exists():
            if not episode_root.is_dir():
                raise ValueError("Knowledge episode root must be a directory.")
            # Single-level episode directory listing only; do not enumerate
            # outputs, work intermediates, transport chunks or other channels.
            episodes = sorted(path.name for path in episode_root.iterdir() if EPISODE_ID.fullmatch(path.name))
            if len(episodes) > MAX_EPISODES:
                raise ValueError("Knowledge episode limit exceeded.")
            for name in episodes:
                relative = f"{episodes_rel}/{name}"
                if not _resolve(root, relative).is_dir():
                    raise ValueError("Invalid knowledge episode path.")
                approved = add(f"{relative}/script.md", SourceKind.SCRIPT, required=False)
                if approved:
                    add(f"{relative}/work/loop-produccion.md", SourceKind.FEEDBACK, required=False)
    if len({chunk.id for chunk in chunks}) != len(chunks):
        raise ValueError("Duplicate knowledge chunk identifiers.")
    return Corpus(channel_id, tuple(chunks), tuple(sources), tuple(skipped))
