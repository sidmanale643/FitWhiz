#!/usr/bin/env python3
"""Upload exercise media files to a public Supabase Storage bucket."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from supabase import create_client


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MEDIA = PROJECT_ROOT / ".fitwhiz/exercises-media"
DEFAULT_BUCKET = "exercise-media"


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        print(f"Error: {name} is not set.", file=sys.stderr)
        print("Set it in your .env file or export it.", file=sys.stderr)
        sys.exit(1)
    return value


def ensure_bucket(supabase: object, bucket: str) -> None:
    """Create the bucket if it does not already exist."""
    existing = supabase.storage.list_buckets()
    names = [b.name for b in existing]
    if bucket in names:
        print(f"Bucket '{bucket}' already exists.")
        return
    supabase.storage.create_bucket(bucket, options={"public": True})
    print(f"Created public bucket '{bucket}'.")


def collect_files(media_dir: Path) -> list[tuple[str, Path]]:
    """Return a list of (storage_key, local_path) pairs for all media files."""
    files: list[tuple[str, Path]] = []
    for sub in ("images", "videos"):
        folder = media_dir / sub
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            if path.is_file():
                files.append((f"{sub}/{path.name}", path))
    return files


def upload_files(supabase: object, bucket: str, files: list[tuple[str, Path]]) -> None:
    total = len(files)
    start = time.time()
    for index, (key, path) in enumerate(files, start=1):
        with path.open("rb") as fh:
            supabase.storage.from_(bucket).upload(
                key,
                fh,
                file_options={"content-type": _content_type(path.suffix), "upsert": "true"},
            )
        if index % 250 == 0 or index == total:
            elapsed = time.time() - start
            print(f"Uploaded {index}/{total} files ({elapsed:.1f}s)")
    elapsed = time.time() - start
    print(f"Done. {total} files uploaded in {elapsed:.1f}s.")


def _content_type(suffix: str) -> str:
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".png": "image/png",
    }.get(suffix.lower(), "application/octet-stream")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media-dir", type=Path, default=DEFAULT_MEDIA, help="Local media directory")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET, help="Supabase storage bucket name")
    parser.add_argument("--dry-run", action="store_true", help="Print files without uploading")
    args = parser.parse_args()

    if not args.media_dir.is_dir():
        print(f"Error: media directory not found: {args.media_dir}", file=sys.stderr)
        sys.exit(1)

    files = collect_files(args.media_dir)
    if not files:
        print(f"No media files found in {args.media_dir}")
        sys.exit(1)
    print(f"Found {len(files)} files in {args.media_dir}")

    if args.dry_run:
        for key, path in files:
            print(f"  {key}  ({path.stat().st_size:,} bytes)")
        return

    supabase_url = require_env("FITWHIZ_SUPABASE_URL")
    supabase_key = require_env("FITWHIZ_SUPABASE_SERVICE_KEY")
    bucket = os.environ.get("FITWHIZ_SUPABASE_MEDIA_BUCKET", args.bucket)

    supabase = create_client(supabase_url, supabase_key)
    ensure_bucket(supabase, bucket)
    upload_files(supabase, bucket, files)

    cdn_base = f"{supabase_url.rstrip('/')}/storage/v1/object/public/{bucket}"
    print(f"\nCDN URL: {cdn_base}")
    print(f"Example: {cdn_base}/images/1.jpg")
    print(f"Set FITWHIZ_SUPABASE_URL={supabase_url}")


if __name__ == "__main__":
    main()
