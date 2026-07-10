#!/usr/bin/env python3
"""Validate Indian Food Nutrition YAML data against schema and business rules."""

import sys
import os
import re
from pathlib import Path
from datetime import datetime

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: uv sync")
    sys.exit(1)

try:
    import jsonschema
except ImportError:
    print("ERROR: jsonschema not installed. Run: uv sync")
    sys.exit(1)

BASE_DIR = Path(__file__).resolve().parent.parent / "data" / "nutrition"
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "indian_food_nutrition.schema.json"
FOODS_DIR = BASE_DIR / "foods"
SOURCE_REGISTRY_PATH = BASE_DIR / "source_registry.yaml"
VOCAB_PATH = BASE_DIR / "vocabularies.yaml"

REQUIRED_FOOD_FIELDS = ["id", "schema_version", "name", "category", "standard_serving", "nutrition_per_100g", "data_quality", "source_ids"]
REQUIRED_NUTRITION_FIELDS = ["energy_kcal", "protein_g", "carbohydrate_g", "total_fat_g"]
REQUIRED_SERVING_FIELDS = ["description", "weight_g"]
REQUIRED_DATA_QUALITY_FIELDS = ["confidence", "method", "is_estimated", "manually_reviewed"]

VALID_CATEGORIES = {
    "grains_and_staples", "lentils_and_legumes", "vegetables_and_curries",
    "meat_fish_and_eggs", "dairy", "snacks_and_street_food",
    "complete_meals", "sweets_and_drinks", "condiments_and_spices", "fruits"
}
VALID_CONFIDENCE = {"high", "medium", "low"}
VALID_METHODS = {"authoritative", "calculated", "estimated", "manufacturer_label", "usda_proxy"}


class ValidationError:
    def __init__(self, food_id: str, field: str, message: str, severity: str = "error"):
        self.food_id = food_id
        self.field = field
        self.message = message
        self.severity = severity

    def __str__(self):
        return f"[{self.severity.upper()}] {self.food_id}.{self.field}: {self.message}"


def load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_schema() -> dict:
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        import json
        return json.load(f)


def validate_url(url: str) -> bool:
    return bool(re.match(r"^https?://", url))


def validate_iso_date(date_str: str) -> bool:
    try:
        datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        return True
    except (ValueError, AttributeError):
        return False


def validate_nutrition_non_negative(nutrition: dict, food_id: str) -> list[ValidationError]:
    errors = []
    for field, value in nutrition.items():
        if value is not None and isinstance(value, (int, float)):
            if value < 0:
                errors.append(ValidationError(food_id, f"nutrition.{field}", f"Negative value: {value}"))
    return errors


def validate_calories_from_macros(nutrition: dict, food_id: str) -> list[ValidationError]:
    errors = []
    kcal = nutrition.get("energy_kcal")
    protein = nutrition.get("protein_g")
    carbs = nutrition.get("carbohydrate_g")
    fat = nutrition.get("total_fat_g")

    if None in (kcal, protein, carbs, fat):
        return errors

    calculated = round(protein * 4 + carbs * 4 + fat * 9)
    diff = abs(kcal - calculated)
    tolerance = max(15, kcal * 0.15)

    if diff > tolerance:
        errors.append(ValidationError(
            food_id, "nutrition.energy_kcal",
            f"Calories ({kcal}) inconsistent with macros (calculated: {calculated}, diff: {diff}, tolerance: {tolerance})",
            severity="warning"
        ))
    return errors


def validate_per_serving_consistency(food: dict) -> list[ValidationError]:
    errors = []
    food_id = food.get("id", "unknown")
    per_100g = food.get("nutrition_per_100g", {})
    per_serving = food.get("nutrition_per_serving", {})
    serving = food.get("standard_serving", {})
    weight_g = serving.get("weight_g", 0)

    if not per_100g or not per_serving or weight_g <= 0:
        return errors

    for field in ["energy_kcal", "protein_g", "carbohydrate_g", "total_fat_g"]:
        v100 = per_100g.get(field)
        vserv = per_serving.get(field)
        if v100 is not None and vserv is not None:
            expected = round(v100 * weight_g / 100, 1)
            if abs(vserv - expected) > max(2, expected * 0.2):
                errors.append(ValidationError(
                    food_id, f"nutrition_per_serving.{field}",
                    f"Per-serving value ({vserv}) inconsistent with per-100g ({v100}) at {weight_g}g serving (expected: {expected})",
                    severity="warning"
                ))
    return errors


def validate_food(food: dict, all_source_ids: set, all_ids: set, vocab: dict) -> list[ValidationError]:
    errors = []
    food_id = food.get("id", "unknown")

    if food_id in all_ids:
        errors.append(ValidationError(food_id, "id", f"Duplicate food ID: {food_id}"))
    all_ids.add(food_id)

    for field in REQUIRED_FOOD_FIELDS:
        if field not in food:
            errors.append(ValidationError(food_id, field, f"Missing required field: {field}"))

    if food.get("schema_version") != "1.0.0":
        errors.append(ValidationError(food_id, "schema_version", f"Invalid schema version: {food.get('schema_version')}"))

    if food.get("category") not in VALID_CATEGORIES:
        errors.append(ValidationError(food_id, "category", f"Invalid category: {food.get('category')}"))

    serving = food.get("standard_serving", {})
    for field in REQUIRED_SERVING_FIELDS:
        if field not in serving:
            errors.append(ValidationError(food_id, f"standard_serving.{field}", f"Missing required serving field: {field}"))

    if serving.get("weight_g", 0) <= 0:
        errors.append(ValidationError(food_id, "standard_serving.weight_g", "Serving weight must be > 0"))

    per_100g = food.get("nutrition_per_100g", {})
    for field in REQUIRED_NUTRITION_FIELDS:
        if field not in per_100g:
            errors.append(ValidationError(food_id, f"nutrition_per_100g.{field}", f"Missing required nutrition field: {field}"))

    errors.extend(validate_nutrition_non_negative(per_100g, food_id))

    per_serving = food.get("nutrition_per_serving", {})
    if per_serving:
        errors.extend(validate_nutrition_non_negative(per_serving, food_id))

    errors.extend(validate_calories_from_macros(per_100g, food_id))
    errors.extend(validate_per_serving_consistency(food))

    dq = food.get("data_quality", {})
    for field in REQUIRED_DATA_QUALITY_FIELDS:
        if field not in dq:
            errors.append(ValidationError(food_id, f"data_quality.{field}", f"Missing required data_quality field: {field}"))

    if dq.get("confidence") not in VALID_CONFIDENCE:
        errors.append(ValidationError(food_id, "data_quality.confidence", f"Invalid confidence: {dq.get('confidence')}"))

    if dq.get("method") not in VALID_METHODS:
        errors.append(ValidationError(food_id, "data_quality.method", f"Invalid method: {dq.get('method')}"))

    source_ids = food.get("source_ids", [])
    if food.get("data_quality", {}).get("confidence") == "high" and len(source_ids) < 1:
        errors.append(ValidationError(food_id, "source_ids", "High confidence foods need >= 1 source"))

    for sid in source_ids:
        if sid not in all_source_ids:
            errors.append(ValidationError(food_id, "source_ids", f"Unknown source ID: {sid}"))

    last_researched = dq.get("last_researched_at")
    if last_researched and not validate_iso_date(last_researched):
        errors.append(ValidationError(food_id, "data_quality.last_researched_at", f"Invalid ISO date: {last_researched}"))

    return errors


def validate_source_registry(registry: dict) -> list[ValidationError]:
    errors = []
    ids = set()
    for source in registry.get("sources", []):
        sid = source.get("id", "")
        if not sid:
            errors.append(ValidationError("source_registry", "id", "Source missing ID"))
            continue
        if sid in ids:
            errors.append(ValidationError("source_registry", "id", f"Duplicate source ID: {sid}"))
        ids.add(sid)

        if not source.get("organization"):
            errors.append(ValidationError(sid, "organization", "Missing organization"))
        if not source.get("title"):
            errors.append(ValidationError(sid, "title", "Missing title"))
        url = source.get("url", "")
        if url and not validate_url(url):
            errors.append(ValidationError(sid, "url", f"Invalid URL: {url}"))
        if not source.get("accessed_on"):
            errors.append(ValidationError(sid, "accessed_on", "Missing accessed_on date"))

    return errors, ids


def main():
    print("=" * 60)
    print("Indian Food Nutrition Data Validator")
    print("=" * 60)

    all_errors = []
    all_warnings = []

    # Validate source registry
    print("\n[1/4] Validating source registry...")
    if SOURCE_REGISTRY_PATH.exists():
        registry = load_yaml(SOURCE_REGISTRY_PATH)
        src_errors, source_ids = validate_source_registry(registry)
        for e in src_errors:
            if e.severity == "warning":
                all_warnings.append(e)
            else:
                all_errors.append(e)
        print(f"  Sources: {len(source_ids)} registered")
    else:
        print("  WARNING: source_registry.yaml not found")
        source_ids = set()

    # Load vocabularies
    print("\n[2/4] Loading vocabularies...")
    vocab = {}
    if VOCAB_PATH.exists():
        vocab = load_yaml(VOCAB_PATH)
        print(f"  Categories: {len(vocab.get('categories', []))}")

    # Validate food files
    print("\n[3/4] Validating food YAML files...")
    all_foods = []
    all_food_ids = set()
    food_files = sorted(FOODS_DIR.glob("*.yaml"))

    for food_file in food_files:
        data = load_yaml(food_file)
        foods = data.get("foods", [])
        print(f"  {food_file.name}: {len(foods)} foods")
        for food in foods:
            errs = validate_food(food, source_ids, all_food_ids, vocab)
            for e in errs:
                if e.severity == "warning":
                    all_warnings.append(e)
                else:
                    all_errors.append(e)
            all_foods.append(food)

    # Check for placeholder values in completed records
    print("\n[4/4] Checking for placeholders in completed records...")
    placeholder_patterns = ["TBD", "TODO", "placeholder", "FIXME", "XXX"]
    for food in all_foods:
        food_id = food.get("id", "unknown")
        dq = food.get("data_quality", {})
        if dq.get("confidence") == "high" and not dq.get("is_estimated"):
            for field in ["name", "category"]:
                val = str(food.get(field, ""))
                for pat in placeholder_patterns:
                    if pat.lower() in val.lower():
                        all_errors.append(ValidationError(food_id, field, f"Placeholder found: {val}"))

    # Summary
    print("\n" + "=" * 60)
    print("VALIDATION SUMMARY")
    print("=" * 60)
    print(f"Total foods validated: {len(all_foods)}")
    print(f"Total source registry entries: {len(source_ids)}")
    print(f"Errors: {len(all_errors)}")
    print(f"Warnings: {len(all_warnings)}")

    if all_errors:
        print("\nERRORS:")
        for e in all_errors:
            print(f"  {e}")

    if all_warnings:
        print("\nWARNINGS (first 10):")
        for e in all_warnings[:10]:
            print(f"  {e}")
        if len(all_warnings) > 10:
            print(f"  ... and {len(all_warnings) - 10} more warnings")

    if all_errors:
        print("\n❌ VALIDATION FAILED")
        sys.exit(1)
    else:
        print("\n✅ VALIDATION PASSED")
        sys.exit(0)


if __name__ == "__main__":
    main()
