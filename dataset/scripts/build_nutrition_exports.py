#!/usr/bin/env python3
"""Build XLSX, JSON, and CSV exports from YAML nutrition data. Atomic writes."""

import sys
import os
import json
import csv
import tempfile
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: uv sync")
    sys.exit(1)

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    print("ERROR: openpyxl not installed. Run: uv sync")
    sys.exit(1)

BASE_DIR = Path(__file__).resolve().parent.parent / "data" / "nutrition"
FOODS_DIR = BASE_DIR / "foods"
SOURCE_REGISTRY_PATH = BASE_DIR / "source_registry.yaml"
XLSX_PATH = BASE_DIR / "indian_food_nutrition.xlsx"
JSON_PATH = BASE_DIR / "indian_food_nutrition.json"
CSV_PATH = BASE_DIR / "indian_food_nutrition.csv"


def load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


NUTRITION_FIELDS = [
    "energy_kcal", "protein_g", "carbohydrate_g", "total_fat_g",
    "saturated_fat_g", "monounsaturated_fat_g", "polyunsaturated_fat_g", "trans_fat_g",
    "fiber_g", "total_sugars_g", "added_sugars_g", "sodium_mg", "cholesterol_mg",
    "calcium_mg", "iron_mg", "magnesium_mg", "phosphorus_mg", "potassium_mg",
    "zinc_mg", "vitamin_a_mcg", "vitamin_c_mg", "vitamin_b12_mcg", "folate_mcg"
]


def build_xlsx(foods: list, sources: list):
    print("  Building XLSX...")
    wb = Workbook()

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )
    missing_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")

    def style_header(ws, headers):
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
            cell.border = thin_border
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
        ws.freeze_panes = "A2"

    def auto_width(ws):
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                try:
                    if cell.value:
                        max_len = max(max_len, len(str(cell.value)))
                except:
                    pass
            ws.column_dimensions[col_letter].width = min(max_len + 2, 30)

    # Sheet 1: Summary
    ws = wb.active
    ws.title = "Summary"
    summary_data = [
        ["Indian Food Nutrition Dataset", ""],
        ["Version", "0.1.0"],
        ["Schema Version", "1.0.0"],
        ["Total Foods", len(foods)],
        ["Total Sources", len(sources)],
        [""],
        ["Category", "Count"],
    ]
    cat_counts = {}
    for f in foods:
        cat = f.get("category", "unknown")
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
    for cat, count in sorted(cat_counts.items()):
        summary_data.append([cat, count])

    for row_idx, row in enumerate(summary_data, 1):
        for col_idx, val in enumerate(row, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            if row_idx == 1:
                cell.font = Font(bold=True, size=14)
            elif row_idx == 7:
                cell.font = Font(bold=True)
    auto_width(ws)

    # Sheet 2: Foods
    ws = wb.create_sheet("Foods")
    food_headers = ["id", "name", "category", "subcategory", "serving_description", "serving_weight_g", "dietary_tags", "allergens", "confidence", "method", "is_estimated", "source_ids"]
    style_header(ws, food_headers)
    for row_idx, food in enumerate(foods, 2):
        vals = [
            food.get("id"),
            food.get("name"),
            food.get("category"),
            food.get("subcategory"),
            food.get("standard_serving", {}).get("description"),
            food.get("standard_serving", {}).get("weight_g"),
            ", ".join(food.get("dietary_tags", [])),
            ", ".join(food.get("allergens", [])),
            food.get("data_quality", {}).get("confidence"),
            food.get("data_quality", {}).get("method"),
            "Yes" if food.get("data_quality", {}).get("is_estimated") else "No",
            ", ".join(food.get("source_ids", [])),
        ]
        for col_idx, val in enumerate(vals, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if val is None:
                cell.fill = missing_fill
    auto_width(ws)

    # Sheet 3: Nutrition Per 100g
    ws = wb.create_sheet("Nutrition Per 100g")
    nut_headers = ["id", "name"] + [f.replace("_", " ").title() for f in NUTRITION_FIELDS]
    style_header(ws, nut_headers)
    for row_idx, food in enumerate(foods, 2):
        per_100g = food.get("nutrition_per_100g", {})
        vals = [food.get("id"), food.get("name")] + [per_100g.get(f) for f in NUTRITION_FIELDS]
        for col_idx, val in enumerate(vals, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if val is None:
                cell.fill = missing_fill
    auto_width(ws)

    # Sheet 4: Nutrition Per Serving
    ws = wb.create_sheet("Nutrition Per Serving")
    style_header(ws, nut_headers)
    for row_idx, food in enumerate(foods, 2):
        per_serv = food.get("nutrition_per_serving", {})
        vals = [food.get("id"), food.get("name")] + [per_serv.get(f) for f in NUTRITION_FIELDS]
        for col_idx, val in enumerate(vals, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if val is None:
                cell.fill = missing_fill
    auto_width(ws)

    # Sheet 5: Sources
    ws = wb.create_sheet("Sources")
    src_headers = ["id", "organization", "title", "url", "accessed_on", "source_type", "country", "notes"]
    style_header(ws, src_headers)
    for row_idx, src in enumerate(sources, 2):
        for col_idx, key in enumerate(src_headers, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=src.get(key))
            cell.border = thin_border
            if key == "url" and src.get(key):
                cell.hyperlink = src[key]
                cell.font = Font(color="0563C1", underline="single")
    auto_width(ws)

    # Sheet 6: Data Quality
    ws = wb.create_sheet("Data Quality")
    dq_headers = ["id", "name", "confidence", "method", "is_estimated", "manually_reviewed", "last_researched_at", "limitations"]
    style_header(ws, dq_headers)
    for row_idx, food in enumerate(foods, 2):
        dq = food.get("data_quality", {})
        vals = [food.get("id"), food.get("name"), dq.get("confidence"), dq.get("method"),
                "Yes" if dq.get("is_estimated") else "No",
                "Yes" if dq.get("manually_reviewed") else "No",
                dq.get("last_researched_at"), dq.get("limitations")]
        for col_idx, val in enumerate(vals, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if val is None:
                cell.fill = missing_fill
    auto_width(ws)

    # Atomic write
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False, dir=str(BASE_DIR)) as tmp:
        tmp_path = Path(tmp.name)
    wb.save(str(tmp_path))
    if XLSX_PATH.exists():
        XLSX_PATH.unlink()
    tmp_path.rename(XLSX_PATH)
    print(f"  XLSX: {XLSX_PATH}")


def build_json(foods: list, sources: list):
    print("  Building JSON...")
    data = {
        "dataset_name": "indian_food_nutrition",
        "dataset_version": "0.1.0",
        "schema_version": "1.0.0",
        "food_count": len(foods),
        "source_count": len(sources),
        "foods": foods,
        "sources": sources,
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, dir=str(BASE_DIR), encoding="utf-8") as tmp:
        tmp_path = Path(tmp.name)
        json.dump(data, tmp, indent=2, ensure_ascii=False)
    if JSON_PATH.exists():
        JSON_PATH.unlink()
    tmp_path.rename(JSON_PATH)
    print(f"  JSON: {JSON_PATH}")


def build_csv(foods: list):
    print("  Building CSV...")
    headers = [
        "id", "name", "alternate_names", "category", "subcategory",
        "preparation_method", "food_state", "serving_description", "serving_weight_g",
        "energy_kcal_per_100g", "protein_g_per_100g", "carbohydrate_g_per_100g",
        "total_fat_g_per_100g", "fiber_g_per_100g", "sodium_mg_per_100g",
        "energy_kcal_per_serving", "protein_g_per_serving", "carbohydrate_g_per_serving",
        "total_fat_g_per_serving", "dietary_tags", "allergens",
        "confidence", "is_estimated", "source_ids", "last_verified_at"
    ]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, dir=str(BASE_DIR), encoding="utf-8", newline="") as tmp:
        tmp_path = Path(tmp.name)
        writer = csv.writer(tmp)
        writer.writerow(headers)
        for food in foods:
            per_100g = food.get("nutrition_per_100g", {})
            per_serv = food.get("nutrition_per_serving", {})
            dq = food.get("data_quality", {})
            row = [
                food.get("id"),
                food.get("name"),
                "; ".join(food.get("alternate_names", [])),
                food.get("category"),
                food.get("subcategory"),
                food.get("preparation", {}).get("method"),
                food.get("preparation", {}).get("food_state"),
                food.get("standard_serving", {}).get("description"),
                food.get("standard_serving", {}).get("weight_g"),
                per_100g.get("energy_kcal"),
                per_100g.get("protein_g"),
                per_100g.get("carbohydrate_g"),
                per_100g.get("total_fat_g"),
                per_100g.get("fiber_g"),
                per_100g.get("sodium_mg"),
                per_serv.get("energy_kcal"),
                per_serv.get("protein_g"),
                per_serv.get("carbohydrate_g"),
                per_serv.get("total_fat_g"),
                "; ".join(food.get("dietary_tags", [])),
                "; ".join(food.get("allergens", [])),
                dq.get("confidence"),
                "Yes" if dq.get("is_estimated") else "No",
                "; ".join(food.get("source_ids", [])),
                dq.get("last_verified_at"),
            ]
            writer.writerow(row)
    if CSV_PATH.exists():
        CSV_PATH.unlink()
    tmp_path.rename(CSV_PATH)
    print(f"  CSV: {CSV_PATH}")


def main():
    print("=" * 60)
    print("Building Nutrition Exports (XLSX, JSON, CSV)")
    print("=" * 60)

    print("\n[1/4] Loading YAML data...")
    registry = load_yaml(SOURCE_REGISTRY_PATH)
    all_foods = []
    for food_file in sorted(FOODS_DIR.glob("*.yaml")):
        data = load_yaml(food_file)
        all_foods.extend(data.get("foods", []))
    sources = registry.get("sources", [])
    print(f"  Foods: {len(all_foods)}, Sources: {len(sources)}")

    print("\n[2/4] Building XLSX...")
    build_xlsx(all_foods, sources)

    print("\n[3/4] Building JSON...")
    build_json(all_foods, sources)

    print("\n[4/4] Building CSV...")
    build_csv(all_foods)

    print("\n✅ All exports built successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
