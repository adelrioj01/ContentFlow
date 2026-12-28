"""Verify a channel's local legacy assets and stage byte-identical preview copies."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path | str) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def resolve_inside(root: Path, relative: str) -> Path:
    path = PurePosixPath(relative)
    if path.is_absolute() or ":" in relative or "\\" in relative or not path.parts or ".." in path.parts:
        raise ValueError(f"Invalid relative asset path: {relative}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError(f"Asset escapes configured directory: {relative}")
    return resolved


def stage_assets(manifest_path: Path, source_root: Path, public: Path, *, materialize: bool = False) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    channel = manifest["channel_id"]
    if manifest["schema_version"] != "1.0" or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", channel):
        raise ValueError("Invalid asset manifest version or channel ID")
    entries = manifest["assets"]
    if not entries or len({entry["id"] for entry in entries}) != len(entries):
        raise ValueError("Asset IDs must be unique and inventory nonempty")
    destinations = set()
    copies = []
    for entry in entries:
        source = resolve_inside(source_root, entry["source"])
        if not source.is_file() or source.stat().st_size != entry["bytes"] or sha256_file(source) != entry["sha256"]:
            raise ValueError(f"Missing or changed source asset: {entry['id']}")
        purpose = entry["purpose"]
        if purpose == "reference_only":
            if entry.get("public_path"):
                raise ValueError("Reference-only files must not have a public path")
            continue
        if purpose != "local_preview":
            raise ValueError("Unknown asset purpose")
        relative = entry["public_path"]
        if not relative.startswith(f"channel-assets/{channel}/"):
            raise ValueError("Preview destination must be namespaced to its channel")
        destination = resolve_inside(public, relative)
        if destination in destinations:
            raise ValueError("Duplicate asset destination")
        destinations.add(destination)
        if destination.exists() and (not destination.is_file() or sha256_file(destination) != entry["sha256"]):
            raise ValueError(f"Existing preview differs; preserve it and resolve manually: {entry['id']}")
        copies.append((source, destination, entry["sha256"]))
    copied = 0
    if materialize:
        for source, destination, expected_hash in copies:
            if not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                # Exclusive create preserves existing material, even if another run staged it.
                with destination.open("xb") as outgoing:
                    try:
                        with source.open("rb") as incoming:
                            shutil.copyfileobj(incoming, outgoing)
                        outgoing.flush()
                    except BaseException:
                        outgoing.close()
                        destination.unlink()
                        raise
                if sha256_file(destination) != expected_hash:
                    destination.unlink()
                    raise ValueError(f"Preview copy did not match: {destination.name}")
                copied += 1
    return {"channel_id": channel, "verified_assets": len(entries), "preview_assets": len(copies),
            "copied": copied, "reference_only": len(entries)-len(copies),
            "rights_status": "requires_release_review", "publication_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--materialize", action="store_true", help="Copy verified preview assets into ignored public/channel-assets/")
    args = parser.parse_args()
    try:
        result = stage_assets(args.manifest, args.source_root, ROOT / "public", materialize=args.materialize)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f"Asset verification failed: {exc}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
