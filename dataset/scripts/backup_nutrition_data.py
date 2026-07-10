#!/usr/bin/env python3
"""Backup nutrition data files."""

import shutil
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent / "data" / "nutrition"
BACKUP_DIR = BASE_DIR / "backups"


def main():
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / timestamp
    backup_path.mkdir(parents=True, exist_ok=True)

    print(f"Backing up to {backup_path}...")

    # Copy YAML files
    for src in BASE_DIR.glob("*.yaml"):
        shutil.copy2(src, backup_path / src.name)

    # Copy food directory
    foods_backup = backup_path / "foods"
    foods_backup.mkdir(exist_ok=True)
    for src in (BASE_DIR / "foods").glob("*.yaml"):
        shutil.copy2(src, foods_backup / src.name)

    # Copy database if exists
    db = BASE_DIR / "indian_food_nutrition.sqlite3"
    if db.exists():
        shutil.copy2(db, backup_path / db.name)

    print(f"✅ Backup complete: {backup_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
