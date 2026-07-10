#!/usr/bin/env python3
"""Check and report research progress for the nutrition dataset."""

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: uv sync")
    sys.exit(1)

BASE_DIR = Path(__file__).resolve().parent.parent / "data" / "nutrition"
FOODS_DIR = BASE_DIR / "foods"
PROGRESS_PATH = BASE_DIR / "research_progress.yaml"
VERSION_PATH = BASE_DIR / "version.yaml"


def load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def main():
    print("=" * 60)
    print("Research Progress Report")
    print("=" * 60)

    all_foods = []
    for food_file in sorted(FOODS_DIR.glob("*.yaml")):
        data = load_yaml(food_file)
        foods = data.get("foods", [])
        all_foods.extend(foods)

    completed = 0
    estimated = 0
    high_conf = 0
    med_conf = 0
    low_conf = 0
    needs_source = 0

    categories = {}
    for food in all_foods:
        cat = food.get("category", "unknown")
        categories[cat] = categories.get(cat, 0) + 1

        dq = food.get("data_quality", {})
        conf = dq.get("confidence", "unknown")
        if conf == "high":
            high_conf += 1
        elif conf == "medium":
            med_conf += 1
        elif conf == "low":
            low_conf += 1

        if not dq.get("is_estimated"):
            completed += 1
        else:
            estimated += 1

        if not food.get("source_ids"):
            needs_source += 1

    print(f"\nTotal foods: {len(all_foods)}")
    print(f"Completed (non-estimated): {completed}")
    print(f"Estimated/recipe-based: {estimated}")
    print(f"High confidence: {high_conf}")
    print(f"Medium confidence: {med_conf}")
    print(f"Low confidence: {low_conf}")
    print(f"Missing sources: {needs_source}")

    print(f"\nCategories:")
    for cat, count in sorted(categories.items()):
        print(f"  {cat}: {count}")

    print(f"\nTarget: 100 foods")
    print(f"Progress: {len(all_foods)}/100 ({len(all_foods)}%)")

    # Update progress file
    from datetime import datetime
    progress = {
        "target_count": 100,
        "completed_count": completed,
        "in_progress_count": 0,
        "needs_review_count": estimated,
        "blocked_count": 0,
        "not_started_count": max(0, 100 - len(all_foods)),
        "foods": {},
        "last_updated": datetime.utcnow().isoformat() + "Z"
    }
    for food in all_foods:
        food_id = food.get("id", "unknown")
        dq = food.get("data_quality", {})
        progress["foods"][food_id] = {
            "status": "completed" if not dq.get("is_estimated") else "needs_review",
            "confidence": dq.get("confidence", "unknown"),
            "source_ids": food.get("source_ids", []),
        }

    with open(PROGRESS_PATH, "w", encoding="utf-8") as f:
        yaml.dump(progress, f, default_flow_style=False, allow_unicode=True)
    print(f"\nProgress saved to {PROGRESS_PATH}")


if __name__ == "__main__":
    main()
