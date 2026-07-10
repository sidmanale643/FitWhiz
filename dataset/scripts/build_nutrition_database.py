#!/usr/bin/env python3
"""Build SQLite database from YAML nutrition data. Atomic writes, idempotent."""

import sys
import os
import sqlite3
import tempfile
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: uv sync")
    sys.exit(1)

BASE_DIR = Path(__file__).resolve().parent.parent / "data" / "nutrition"
FOODS_DIR = BASE_DIR / "foods"
SOURCE_REGISTRY_PATH = BASE_DIR / "source_registry.yaml"
DB_PATH = BASE_DIR / "indian_food_nutrition.sqlite3"


def load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def create_schema(conn: sqlite3.Connection):
    conn.executescript("""
        PRAGMA foreign_keys = ON;
        PRAGMA journal_mode = WAL;

        CREATE TABLE IF NOT EXISTS foods (
            id TEXT PRIMARY KEY,
            schema_version TEXT NOT NULL,
            name TEXT NOT NULL,
            alternate_names TEXT,
            local_names TEXT,
            category TEXT NOT NULL,
            subcategory TEXT,
            regions TEXT,
            dietary_tags TEXT,
            allergens TEXT,
            preparation_method TEXT,
            preparation_food_state TEXT,
            preparation_homemade_or_restaurant TEXT,
            preparation_description TEXT,
            standard_serving_description TEXT NOT NULL,
            standard_serving_weight_g REAL NOT NULL CHECK (standard_serving_weight_g > 0),
            standard_serving_volume_ml REAL,
            standard_serving_piece_count REAL,
            standard_serving_size_details TEXT,
            recipe_is_recipe_based INTEGER,
            recipe_calculation_notes TEXT,
            recipe_oil_used_g REAL,
            recipe_ghee_used_g REAL,
            recipe_butter_used_g REAL,
            recipe_cream_used_g REAL,
            recipe_sugar_used_g REAL,
            recipe_cooked_weight_g REAL,
            notes TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS nutrition_per_100g (
            food_id TEXT PRIMARY KEY REFERENCES foods(id) ON DELETE CASCADE,
            energy_kcal REAL,
            protein_g REAL,
            carbohydrate_g REAL,
            total_fat_g REAL,
            saturated_fat_g REAL,
            monounsaturated_fat_g REAL,
            polyunsaturated_fat_g REAL,
            trans_fat_g REAL,
            fiber_g REAL,
            total_sugars_g REAL,
            added_sugars_g REAL,
            sodium_mg REAL,
            cholesterol_mg REAL,
            calcium_mg REAL,
            iron_mg REAL,
            magnesium_mg REAL,
            phosphorus_mg REAL,
            potassium_mg REAL,
            zinc_mg REAL,
            vitamin_a_mcg REAL,
            vitamin_c_mg REAL,
            vitamin_b12_mcg REAL,
            folate_mcg REAL
        );

        CREATE TABLE IF NOT EXISTS nutrition_per_serving (
            food_id TEXT PRIMARY KEY REFERENCES foods(id) ON DELETE CASCADE,
            energy_kcal REAL,
            protein_g REAL,
            carbohydrate_g REAL,
            total_fat_g REAL,
            saturated_fat_g REAL,
            monounsaturated_fat_g REAL,
            polyunsaturated_fat_g REAL,
            trans_fat_g REAL,
            fiber_g REAL,
            total_sugars_g REAL,
            added_sugars_g REAL,
            sodium_mg REAL,
            cholesterol_mg REAL,
            calcium_mg REAL,
            iron_mg REAL,
            magnesium_mg REAL,
            phosphorus_mg REAL,
            potassium_mg REAL,
            zinc_mg REAL,
            vitamin_a_mcg REAL,
            vitamin_c_mg REAL,
            vitamin_b12_mcg REAL,
            folate_mcg REAL
        );

        CREATE TABLE IF NOT EXISTS sources (
            id TEXT PRIMARY KEY,
            organization TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT,
            accessed_on TEXT,
            source_type TEXT,
            country TEXT,
            notes TEXT
        );

        CREATE TABLE IF NOT EXISTS food_sources (
            food_id TEXT REFERENCES foods(id) ON DELETE CASCADE,
            source_id TEXT REFERENCES sources(id) ON DELETE CASCADE,
            PRIMARY KEY (food_id, source_id)
        );

        CREATE TABLE IF NOT EXISTS data_quality (
            food_id TEXT PRIMARY KEY REFERENCES foods(id) ON DELETE CASCADE,
            confidence TEXT NOT NULL,
            method TEXT NOT NULL,
            is_estimated INTEGER NOT NULL,
            manually_reviewed INTEGER NOT NULL,
            last_researched_at TEXT,
            last_verified_at TEXT,
            limitations TEXT
        );

        CREATE TABLE IF NOT EXISTS recipe_ingredients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_id TEXT REFERENCES foods(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            weight_g REAL,
            source_id TEXT
        );

        CREATE TABLE IF NOT EXISTS dataset_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dataset_version TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            food_count INTEGER,
            source_count INTEGER,
            completed_count INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_foods_category ON foods(category);
        CREATE INDEX IF NOT EXISTS idx_nutrition_per_100g_energy ON nutrition_per_100g(energy_kcal);
        CREATE INDEX IF NOT EXISTS idx_data_quality_confidence ON data_quality(confidence);
    """)


def insert_food(conn: sqlite3.Connection, food: dict):
    alt_names = food.get("alternate_names", [])
    local_names = food.get("local_names", {})
    regions = food.get("regions", [])
    dietary_tags = food.get("dietary_tags", [])
    allergens = food.get("allergens", [])
    prep = food.get("preparation", {})
    serving = food.get("standard_serving", {})
    recipe = food.get("recipe")
    dq = food.get("data_quality", {})

    conn.execute("""
        INSERT OR REPLACE INTO foods (
            id, schema_version, name, alternate_names, local_names,
            category, subcategory, regions, dietary_tags, allergens,
            preparation_method, preparation_food_state, preparation_homemade_or_restaurant, preparation_description,
            standard_serving_description, standard_serving_weight_g, standard_serving_volume_ml,
            standard_serving_piece_count, standard_serving_size_details,
            recipe_is_recipe_based, recipe_calculation_notes, recipe_oil_used_g,
            recipe_ghee_used_g, recipe_butter_used_g, recipe_cream_used_g,
            recipe_sugar_used_g, recipe_cooked_weight_g, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        food.get("id"),
        food.get("schema_version", "1.0.0"),
        food.get("name"),
        str(alt_names) if alt_names else None,
        str(local_names) if local_names else None,
        food.get("category"),
        food.get("subcategory"),
        str(regions) if regions else None,
        str(dietary_tags) if dietary_tags else None,
        str(allergens) if allergens else None,
        prep.get("method"),
        prep.get("food_state"),
        prep.get("homemade_or_restaurant"),
        prep.get("description"),
        serving.get("description"),
        serving.get("weight_g"),
        serving.get("volume_ml"),
        serving.get("piece_count"),
        serving.get("size_details"),
        1 if recipe and recipe.get("is_recipe_based") else 0,
        recipe.get("calculation_notes") if recipe else None,
        recipe.get("oil_used_g") if recipe else None,
        recipe.get("ghee_used_g") if recipe else None,
        recipe.get("butter_used_g") if recipe else None,
        recipe.get("cream_used_g") if recipe else None,
        recipe.get("sugar_used_g") if recipe else None,
        recipe.get("cooked_weight_g") if recipe else None,
        food.get("notes"),
    ))

    per_100g = food.get("nutrition_per_100g", {})
    if per_100g:
        conn.execute("""
            INSERT OR REPLACE INTO nutrition_per_100g (
                food_id, energy_kcal, protein_g, carbohydrate_g, total_fat_g,
                saturated_fat_g, monounsaturated_fat_g, polyunsaturated_fat_g, trans_fat_g,
                fiber_g, total_sugars_g, added_sugars_g, sodium_mg, cholesterol_mg,
                calcium_mg, iron_mg, magnesium_mg, phosphorus_mg, potassium_mg,
                zinc_mg, vitamin_a_mcg, vitamin_c_mg, vitamin_b12_mcg, folate_mcg
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            food.get("id"),
            per_100g.get("energy_kcal"), per_100g.get("protein_g"), per_100g.get("carbohydrate_g"),
            per_100g.get("total_fat_g"), per_100g.get("saturated_fat_g"), per_100g.get("monounsaturated_fat_g"),
            per_100g.get("polyunsaturated_fat_g"), per_100g.get("trans_fat_g"), per_100g.get("fiber_g"),
            per_100g.get("total_sugars_g"), per_100g.get("added_sugars_g"), per_100g.get("sodium_mg"),
            per_100g.get("cholesterol_mg"), per_100g.get("calcium_mg"), per_100g.get("iron_mg"),
            per_100g.get("magnesium_mg"), per_100g.get("phosphorus_mg"), per_100g.get("potassium_mg"),
            per_100g.get("zinc_mg"), per_100g.get("vitamin_a_mcg"), per_100g.get("vitamin_c_mg"),
            per_100g.get("vitamin_b12_mcg"), per_100g.get("folate_mcg"),
        ))

    per_serving = food.get("nutrition_per_serving", {})
    if per_serving:
        conn.execute("""
            INSERT OR REPLACE INTO nutrition_per_serving (
                food_id, energy_kcal, protein_g, carbohydrate_g, total_fat_g,
                saturated_fat_g, monounsaturated_fat_g, polyunsaturated_fat_g, trans_fat_g,
                fiber_g, total_sugars_g, added_sugars_g, sodium_mg, cholesterol_mg,
                calcium_mg, iron_mg, magnesium_mg, phosphorus_mg, potassium_mg,
                zinc_mg, vitamin_a_mcg, vitamin_c_mg, vitamin_b12_mcg, folate_mcg
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            food.get("id"),
            per_serving.get("energy_kcal"), per_serving.get("protein_g"), per_serving.get("carbohydrate_g"),
            per_serving.get("total_fat_g"), per_serving.get("saturated_fat_g"), per_serving.get("monounsaturated_fat_g"),
            per_serving.get("polyunsaturated_fat_g"), per_serving.get("trans_fat_g"), per_serving.get("fiber_g"),
            per_serving.get("total_sugars_g"), per_serving.get("added_sugars_g"), per_serving.get("sodium_mg"),
            per_serving.get("cholesterol_mg"), per_serving.get("calcium_mg"), per_serving.get("iron_mg"),
            per_serving.get("magnesium_mg"), per_serving.get("phosphorus_mg"), per_serving.get("potassium_mg"),
            per_serving.get("zinc_mg"), per_serving.get("vitamin_a_mcg"), per_serving.get("vitamin_c_mg"),
            per_serving.get("vitamin_b12_mcg"), per_serving.get("folate_mcg"),
        ))

    if dq:
        conn.execute("""
            INSERT OR REPLACE INTO data_quality (
                food_id, confidence, method, is_estimated, manually_reviewed,
                last_researched_at, last_verified_at, limitations
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            food.get("id"),
            dq.get("confidence"), dq.get("method"),
            1 if dq.get("is_estimated") else 0,
            1 if dq.get("manually_reviewed") else 0,
            dq.get("last_researched_at"), dq.get("last_verified_at"),
            dq.get("limitations"),
        ))

    for sid in food.get("source_ids", []):
        conn.execute("INSERT OR IGNORE INTO food_sources (food_id, source_id) VALUES (?, ?)",
                      (food.get("id"), sid))

    if recipe and recipe.get("ingredients"):
        for ing in recipe["ingredients"]:
            conn.execute("""
                INSERT INTO recipe_ingredients (food_id, name, weight_g, source_id)
                VALUES (?, ?, ?, ?)
            """, (food.get("id"), ing.get("name"), ing.get("weight_g"), ing.get("source_id")))


def insert_sources(conn: sqlite3.Connection, registry: dict):
    for source in registry.get("sources", []):
        conn.execute("""
            INSERT OR REPLACE INTO sources (id, organization, title, url, accessed_on, source_type, country, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            source.get("id"), source.get("organization"), source.get("title"),
            source.get("url"), source.get("accessed_on"), source.get("source_type"),
            source.get("country"), source.get("notes"),
        ))


def main():
    print("=" * 60)
    print("Building SQLite Nutrition Database")
    print("=" * 60)

    # Load all data
    print("\n[1/3] Loading YAML data...")
    registry = load_yaml(SOURCE_REGISTRY_PATH)
    all_foods = []
    for food_file in sorted(FOODS_DIR.glob("*.yaml")):
        data = load_yaml(food_file)
        foods = data.get("foods", [])
        all_foods.extend(foods)
        print(f"  {food_file.name}: {len(foods)} foods")
    print(f"  Total foods: {len(all_foods)}")

    # Build in temp file then atomic replace
    print("\n[2/3] Building database...")
    with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False, dir=str(BASE_DIR)) as tmp:
        tmp_path = Path(tmp.name)

    try:
        conn = sqlite3.connect(str(tmp_path))
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")

        create_schema(conn)

        with conn:
            insert_sources(conn, registry)
            for food in all_foods:
                insert_food(conn, food)

            # Insert version record
            conn.execute("""
                INSERT INTO dataset_versions (dataset_version, schema_version, food_count, source_count, completed_count)
                VALUES (?, ?, ?, ?, ?)
            """, ("0.1.0", "1.0.0", len(all_foods), len(registry.get("sources", [])), len(all_foods)))

        # Verify
        cursor = conn.execute("SELECT COUNT(*) FROM foods")
        food_count = cursor.fetchone()[0]
        cursor = conn.execute("SELECT COUNT(*) FROM sources")
        source_count = cursor.fetchone()[0]
        cursor = conn.execute("SELECT COUNT(*) FROM nutrition_per_100g")
        nutrition_count = cursor.fetchone()[0]
        conn.close()

        # Atomic replace
        if DB_PATH.exists():
            DB_PATH.unlink()
        tmp_path.rename(DB_PATH)

        print("\n[3/3] Database built successfully!")
        print(f"\n  Foods: {food_count}")
        print(f"  Sources: {source_count}")
        print(f"  Nutrition records: {nutrition_count}")
        print(f"  Output: {DB_PATH}")

    except Exception as e:
        if tmp_path.exists():
            tmp_path.unlink()
        raise e

    print("\n✅ Database build complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
