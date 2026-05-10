"""
data.py — Data-processing layer.

Converts raw Spoonacular JSON into typed Pandas DataFrames and clean dicts
that the GUI can consume without knowing anything about the API shape.
"""

from __future__ import annotations

import json
import os
from typing import Any

import pandas as pd

from utils import get_logger, FAVORITES_FILE

logger = get_logger()

# ── Column schema for the results DataFrame ───────────────────────────────────
RESULT_COLUMNS = ["id", "title", "readyInMinutes", "calories", "protein", "fat", "carbs", "imageUrl"]
NUMERIC_COLS   = ["id", "readyInMinutes", "calories", "protein", "fat", "carbs"]


# ── Nutrition extraction helpers ──────────────────────────────────────────────

def _extract_nutrient(nutrients: list[dict], name: str) -> float:
    """
    Pull a single nutrient value (as float) from a nutrients list.

    Args:
        nutrients: List of dicts with at least "name" and "amount" keys.
        name:      Nutrient name to look for (case-insensitive).

    Returns:
        Float amount, or 0.0 if not found.
    """
    name_lower = name.lower()
    for n in nutrients:
        if n.get("name", "").lower() == name_lower:
            try:
                return float(n["amount"])
            except (KeyError, TypeError, ValueError):
                return 0.0
    return 0.0


def _nutrition_from_result(recipe: dict) -> tuple[float, float, float, float]:
    """
    Extract (calories, protein, fat, carbs) from a complexSearch result item.

    Handles two possible shapes:
      - recipe["nutrition"]["nutrients"]  (addRecipeNutrition=true)
      - Absent / malformed → returns zeros.
    """
    try:
        nutrients = recipe["nutrition"]["nutrients"]
        calories  = _extract_nutrient(nutrients, "Calories")
        protein   = _extract_nutrient(nutrients, "Protein")
        fat       = _extract_nutrient(nutrients, "Fat")
        carbs     = _extract_nutrient(nutrients, "Carbohydrates")
        return calories, protein, fat, carbs
    except (KeyError, TypeError):
        return 0.0, 0.0, 0.0, 0.0


# ── Public parsing functions ──────────────────────────────────────────────────

def parse_results(api_response: dict) -> pd.DataFrame:
    """
    Convert a complexSearch API response into a tidy DataFrame.

    Columns:
        id (int), title (str), readyInMinutes (int),
        calories (float), protein (float), fat (float), carbs (float),
        imageUrl (str)

    Missing numeric values are filled with 0. The DataFrame is always
    returned in RESULT_COLUMNS order even if some source fields are absent.

    Args:
        api_response: Raw dict returned by api.search_recipes().

    Returns:
        pd.DataFrame with one row per recipe.
    """
    recipes = api_response.get("results", [])
    if not recipes:
        logger.info("parse_results: empty results list")
        return pd.DataFrame(columns=RESULT_COLUMNS)

    rows = []
    for r in recipes:
        cal, prot, fat, carbs = _nutrition_from_result(r)
        rows.append({
            "id":             r.get("id", 0),
            "title":          r.get("title", "Unknown"),
            "readyInMinutes": r.get("readyInMinutes", 0),
            "calories":       cal,
            "protein":        prot,
            "fat":            fat,
            "carbs":          carbs,
            "imageUrl":       r.get("image", ""),
        })

    df = pd.DataFrame(rows, columns=RESULT_COLUMNS)

    # Cast numeric columns, coercing any non-numeric remnants to 0
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    df["id"]             = df["id"].astype(int)
    df["readyInMinutes"] = df["readyInMinutes"].astype(int)

    logger.debug("parse_results: %d rows parsed", len(df))
    return df


def parse_detail(info_response: dict, nutrition_response: dict | None = None) -> dict:
    """
    Convert a recipe information + nutrition response into a flat detail dict.

    Keys returned:
        title       (str)
        image       (str)   — URL
        ingredients (list[str])
        steps       (list[str])
        nutrition   (dict)  — {"calories": x, "protein": x, "fat": x, "carbs": x}
        sourceUrl   (str)
        readyInMinutes (int)
        servings    (int)

    Args:
        info_response:      Raw dict from api.get_recipe_information().
        nutrition_response: Raw dict from api.get_recipe_nutrition() (optional).

    Returns:
        Clean detail dict for GUI consumption.
    """
    # ── Ingredients ────────────────────────────────────────────────────────
    raw_ingredients = info_response.get("extendedIngredients", [])
    ingredients = [
        ing.get("original", ing.get("originalString", str(ing)))
        for ing in raw_ingredients
    ]

    # ── Steps ──────────────────────────────────────────────────────────────
    steps: list[str] = []
    analyzed = info_response.get("analyzedInstructions", [])
    if analyzed:
        for section in analyzed:
            for step in section.get("steps", []):
                num  = step.get("number", "")
                text = step.get("step", "")
                steps.append(f"{num}. {text}" if num else text)
    else:
        # Fallback: plain-text instructions (may contain HTML)
        raw = info_response.get("instructions", "") or ""
        # Strip obvious HTML tags
        import re
        clean = re.sub(r"<[^>]+>", " ", raw).strip()
        steps = [s.strip() for s in clean.split(".") if s.strip()]

    # ── Nutrition ──────────────────────────────────────────────────────────
    nutrition: dict[str, float] = {"calories": 0, "protein": 0, "fat": 0, "carbs": 0}

    if nutrition_response:
        # nutritionWidget.json uses string values like "320 kcal" or "25g"
        def _parse_value(raw: Any) -> float:
            try:
                return float(str(raw).split()[0].rstrip("g").rstrip("mg"))
            except (ValueError, IndexError):
                return 0.0

        nutrition["calories"] = _parse_value(nutrition_response.get("calories", 0))
        nutrition["protein"]  = _parse_value(nutrition_response.get("protein", 0))
        nutrition["fat"]      = _parse_value(nutrition_response.get("fat", 0))
        nutrition["carbs"]    = _parse_value(nutrition_response.get("carbs", 0))

        # ── Fallback: derive macros from caloricBreakdown percentages ──
        # When the free API tier returns 0g for macros, use the percentage
        # breakdown to estimate grams (protein/carbs ≈ 4 kcal/g, fat ≈ 9 kcal/g)
        if nutrition["calories"] > 0 and (
            nutrition["protein"] == 0 and
            nutrition["fat"] == 0 and
            nutrition["carbs"] == 0
        ):
            cb = nutrition_response.get("caloricBreakdown", {})
            pct_p = float(cb.get("percentProtein", 0) or 0)
            pct_f = float(cb.get("percentFat",     0) or 0)
            pct_c = float(cb.get("percentCarbs",   0) or 0)
            cal = nutrition["calories"]
            nutrition["protein"] = round(cal * pct_p / 100 / 4, 1)
            nutrition["fat"]     = round(cal * pct_f / 100 / 9, 1)
            nutrition["carbs"]   = round(cal * pct_c / 100 / 4, 1)

        # Also try detailed nutrients list as second fallback
        if nutrition["protein"] == 0 and nutrition["fat"] == 0:
            nutrients = nutrition_response.get("nutrients", [])
            if nutrients:
                nutrition["protein"] = _extract_nutrient(nutrients, "Protein")
                nutrition["fat"]     = _extract_nutrient(nutrients, "Fat")
                nutrition["carbs"]   = _extract_nutrient(nutrients, "Carbohydrates")
    else:
        # Try extracting from the info response (if nutrition is embedded)
        nutrients = (
            info_response.get("nutrition", {}).get("nutrients", [])
        )
        nutrition["calories"] = _extract_nutrient(nutrients, "Calories")
        nutrition["protein"]  = _extract_nutrient(nutrients, "Protein")
        nutrition["fat"]      = _extract_nutrient(nutrients, "Fat")
        nutrition["carbs"]    = _extract_nutrient(nutrients, "Carbohydrates")

    return {
        "title":          info_response.get("title", ""),
        "image":          info_response.get("image", ""),
        "ingredients":    ingredients,
        "steps":          steps,
        "nutrition":      nutrition,
        "sourceUrl":      info_response.get("sourceUrl", ""),
        "readyInMinutes": info_response.get("readyInMinutes", 0),
        "servings":       info_response.get("servings", 1),
    }


def sort_dataframe(df: pd.DataFrame, sort_by: str) -> pd.DataFrame:
    """
    Return a sorted copy of the results DataFrame.

    Args:
        df:      DataFrame produced by parse_results().
        sort_by: One of "Popularity" | "Calories" | "Cook Time" | "Protein".

    Returns:
        Sorted DataFrame (descending for Popularity/Protein/Calories,
        ascending for Cook Time).
    """
    mapping = {
        "Popularity":  ("calories", False),   # proxy — no popularity field in free tier
        "Calories":    ("calories",  False),
        "Cook Time":   ("readyInMinutes", True),
        "Protein":     ("protein",   False),
    }
    col, ascending = mapping.get(sort_by, ("calories", False))
    if col not in df.columns:
        return df
    return df.sort_values(col, ascending=ascending).reset_index(drop=True)


# ── Favorites persistence ─────────────────────────────────────────────────────

def load_favorites() -> list[dict]:
    """
    Load saved favorites from favorites.json.

    Returns:
        List of detail dicts, or [] if the file does not exist / is corrupt.
    """
    if not os.path.exists(FAVORITES_FILE):
        return []
    try:
        with open(FAVORITES_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        logger.info("Loaded %d favorites from %s", len(data), FAVORITES_FILE)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError) as exc:
        logger.error("Failed to load favorites: %s", exc)
        return []


def save_favorite(detail: dict) -> bool:
    """
    Append a recipe detail dict to favorites.json (no duplicates by title).

    Args:
        detail: Dict as returned by parse_detail().

    Returns:
        True if saved, False if already present or on error.
    """
    favorites = load_favorites()
    titles = {f.get("title", "") for f in favorites}
    if detail.get("title", "") in titles:
        logger.info("Already in favorites: %s", detail.get("title"))
        return False

    favorites.append(detail)
    try:
        with open(FAVORITES_FILE, "w", encoding="utf-8") as fh:
            json.dump(favorites, fh, indent=2, ensure_ascii=False)
        logger.info("Saved favorite: %s", detail.get("title"))
        return True
    except OSError as exc:
        logger.error("Failed to save favorites: %s", exc)
        return False
