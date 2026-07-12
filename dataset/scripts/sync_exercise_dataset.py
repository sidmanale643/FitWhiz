#!/usr/bin/env python3
"""Download a pinned exercise dataset, validate it, and build a local SQLite catalog."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import struct
import tarfile
import tempfile
import unicodedata
import urllib.request
from pathlib import Path, PurePosixPath


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_REPOSITORY = "hasaneyldrm/exercises-dataset"
SOURCE_COMMIT = "118e4bd6b14da6df0e36605d7169b65db18389a4"
EXPECTED_RECORDS = 1324
DEFAULT_DATABASE = PROJECT_ROOT / "dataset/data/exercises/exercises.sqlite3"
DEFAULT_MEDIA = PROJECT_ROOT / ".fitwhiz/exercises-media"
CDN_BASE = "https://cdn.jsdelivr.net/gh"
REQUIRED_FIELDS = {
    "id",
    "name",
    "body_part",
    "equipment",
    "target",
    "muscle_group",
    "secondary_muscles",
    "instructions",
    "instruction_steps",
    "image",
    "gif_url",
    "attribution",
    "created_at",
}


def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return " ".join("".join(character if character.isalnum() else " " for character in folded.lower()).split())


def download_archive(commit: str, destination: Path) -> None:
    url = f"https://codeload.github.com/{SOURCE_REPOSITORY}/tar.gz/{commit}"
    print(f"Downloading pinned exercise dataset {commit}...")
    request = urllib.request.Request(url, headers={"User-Agent": "FitWhiz exercise catalog builder"})
    with urllib.request.urlopen(request, timeout=120) as response, destination.open("wb") as output:
        shutil.copyfileobj(response, output)


def archive_member(archive: tarfile.TarFile, suffix: str) -> tarfile.TarInfo:
    matches = [member for member in archive.getmembers() if member.isfile() and member.name.endswith(suffix)]
    if len(matches) != 1:
        raise ValueError(f"Expected one archive member ending in {suffix!r}, found {len(matches)}")
    return matches[0]


def read_records(archive: tarfile.TarFile) -> list[dict[str, object]]:
    member = archive_member(archive, "/data/exercises.json")
    source = archive.extractfile(member)
    if source is None:
        raise ValueError("Exercise JSON could not be read from the source archive")
    records = json.load(source)
    if not isinstance(records, list):
        raise ValueError("Exercise dataset must be a JSON array")
    return records


def validate_records(records: list[dict[str, object]]) -> None:
    if len(records) != EXPECTED_RECORDS:
        raise ValueError(f"Expected {EXPECTED_RECORDS} exercises, found {len(records)}")
    ids: set[str] = set()
    for index, record in enumerate(records):
        missing = REQUIRED_FIELDS - record.keys()
        if missing:
            raise ValueError(f"Exercise at index {index} is missing: {', '.join(sorted(missing))}")
        exercise_id = str(record["id"])
        if exercise_id in ids:
            raise ValueError(f"Duplicate exercise ID: {exercise_id}")
        ids.add(exercise_id)
        instructions = record["instructions"]
        steps = record["instruction_steps"]
        if not isinstance(instructions, dict) or not str(instructions.get("en", "")).strip():
            raise ValueError(f"Exercise {exercise_id} has no English instructions")
        if not isinstance(steps, dict) or not isinstance(steps.get("en"), list) or not steps["en"]:
            raise ValueError(f"Exercise {exercise_id} has no English instruction steps")
        for field, root in (("image", "images"), ("gif_url", "videos")):
            media_path = PurePosixPath(str(record[field]))
            if media_path.is_absolute() or not media_path.parts or media_path.parts[0] != root or ".." in media_path.parts:
                raise ValueError(f"Exercise {exercise_id} has an unsafe media path")


def image_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as source:
        header = source.read(24)
        if header[:3] == b"GIF":
            return struct.unpack("<HH", header[6:10])
        if header[:2] != b"\xff\xd8":
            raise ValueError(f"Unsupported media format: {path.name}")
        source.seek(2)
        while True:
            marker_start = source.read(1)
            if not marker_start:
                break
            if marker_start != b"\xff":
                continue
            marker = source.read(1)
            while marker == b"\xff":
                marker = source.read(1)
            if marker in {bytes([value]) for value in range(0xC0, 0xC4)} | {bytes([value]) for value in range(0xC5, 0xC8)} | {bytes([value]) for value in range(0xC9, 0xCC)} | {bytes([value]) for value in range(0xCD, 0xD0)}:
                length = struct.unpack(">H", source.read(2))[0]
                data = source.read(length - 2)
                return struct.unpack(">HH", data[1:5])[::-1]
            length_bytes = source.read(2)
            if len(length_bytes) != 2:
                break
            source.seek(struct.unpack(">H", length_bytes)[0] - 2, os.SEEK_CUR)
    raise ValueError(f"Could not read media dimensions: {path.name}")


def copy_media(archive: tarfile.TarFile, records: list[dict[str, object]], destination: Path) -> None:
    members = {PurePosixPath(member.name).parts[-2] + "/" + PurePosixPath(member.name).name: member for member in archive.getmembers() if member.isfile() and len(PurePosixPath(member.name).parts) >= 2 and PurePosixPath(member.name).parts[-2] in {"images", "videos"}}
    expected = {str(record["image"]) for record in records} | {str(record["gif_url"]) for record in records}
    missing = expected - members.keys()
    if missing:
        raise ValueError(f"Source archive is missing {len(missing)} required media files")
    for number, relative_path in enumerate(sorted(expected), start=1):
        target = destination / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        source = archive.extractfile(members[relative_path])
        if source is None:
            raise ValueError(f"Could not read {relative_path}")
        with target.open("wb") as output:
            shutil.copyfileobj(source, output)
        if image_size(target) != (180, 180):
            raise ValueError(f"Media must remain 180x180: {relative_path}")
        if number % 250 == 0:
            print(f"Validated {number}/{len(expected)} media files")


def build_database(records: list[dict[str, object]], commit: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()
    connection = sqlite3.connect(destination)
    try:
        connection.executescript(
            """
            PRAGMA journal_mode = DELETE;
            PRAGMA foreign_keys = ON;
            CREATE TABLE dataset_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE exercises (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                normalized_name TEXT NOT NULL,
                body_part TEXT NOT NULL,
                equipment TEXT NOT NULL,
                target TEXT NOT NULL,
                muscle_group TEXT NOT NULL,
                secondary_muscles_json TEXT NOT NULL,
                instructions_en TEXT NOT NULL,
                instruction_steps_en_json TEXT NOT NULL,
                image_path TEXT NOT NULL,
                gif_path TEXT NOT NULL,
                attribution TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX exercises_by_name ON exercises(normalized_name);
            CREATE INDEX exercises_by_body_part ON exercises(body_part);
            CREATE INDEX exercises_by_equipment ON exercises(equipment);
            CREATE INDEX exercises_by_target ON exercises(target);
            """
        )
        metadata = {
            "source_repository": f"https://github.com/{SOURCE_REPOSITORY}",
            "source_commit": commit,
            "record_count": str(len(records)),
            "language": "en",
            "dataset_license": "MIT",
            "media_attribution": "© Gym visual — https://gymvisual.com/",
        }
        connection.executemany("INSERT INTO dataset_metadata(key,value) VALUES (?,?)", metadata.items())
        connection.executemany(
            """
            INSERT INTO exercises(
                id,name,normalized_name,body_part,equipment,target,muscle_group,
                secondary_muscles_json,instructions_en,instruction_steps_en_json,
                image_path,gif_path,attribution,created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            [
                (
                    str(record["id"]),
                    str(record["name"]),
                    normalize(str(record["name"])),
                    str(record["body_part"]),
                    str(record["equipment"]),
                    str(record["target"]),
                    str(record["muscle_group"]),
                    json.dumps(record["secondary_muscles"]),
                    str(record["instructions"]["en"]),
                    json.dumps(record["instruction_steps"]["en"]),
                    str(record["image"]),
                    str(record["gif_url"]),
                    str(record["attribution"]),
                    str(record["created_at"]),
                )
                for record in records
            ],
        )
        connection.commit()
        connection.execute("VACUUM")
    finally:
        connection.close()


def replace_directory(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    backup = destination.with_name(destination.name + ".backup")
    if backup.exists():
        shutil.rmtree(backup)
    if destination.exists():
        destination.rename(backup)
    try:
        source.rename(destination)
    except Exception:
        if backup.exists():
            backup.rename(destination)
        raise
    if backup.exists():
        shutil.rmtree(backup)


def cdn_url(commit: str) -> str:
    """Return the jsDelivr CDN base URL for this commit."""
    short = commit[:7]
    return f"{CDN_BASE}/{SOURCE_REPOSITORY}@{short}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", default=SOURCE_COMMIT)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--media-dir", type=Path, default=DEFAULT_MEDIA)
    parser.add_argument("--metadata-only", action="store_true", help="Build metadata without replacing local media")
    arguments = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="fitwhiz-exercises-") as temporary:
        temporary_path = Path(temporary)
        archive_path = temporary_path / "source.tar.gz"
        database_path = temporary_path / "exercises.sqlite3"
        media_path = temporary_path / "media"
        download_archive(arguments.commit, archive_path)
        with tarfile.open(archive_path, "r:gz") as archive:
            records = read_records(archive)
            validate_records(records)
            print(f"Validated {len(records)} exercise records")
            if not arguments.metadata_only:
                copy_media(archive, records, media_path)
        build_database(records, arguments.commit, database_path)
        arguments.database.parent.mkdir(parents=True, exist_ok=True)
        os.replace(database_path, arguments.database)
        if not arguments.metadata_only:
            replace_directory(media_path, arguments.media_dir)

    print(f"Exercise database: {arguments.database}")
    if not arguments.metadata_only:
        print(f"Licensed local media: {arguments.media_dir}")

    base = cdn_url(arguments.commit)
    print(f"CDN URL: {base}")
    print(f"Example: {base}/images/1.jpg")
    print(f"Set FITWHIZ_EXERCISE_MEDIA_CDN_URL={base} to serve from CDN")


if __name__ == "__main__":
    main()
