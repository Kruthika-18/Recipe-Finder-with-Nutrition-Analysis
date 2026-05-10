"""
api.py — Spoonacular API client with session-level caching and robust error handling.

All public functions are designed to be called from a background thread.
Results are communicated back to Tkinter via root.after(0, callback, data).
"""

import requests
from typing import Any, Callable, Optional
import tkinter as tk

from utils import get_logger, get_api_key, SPOONACULAR_BASE, REQUEST_TIMEOUT, RESULTS_PER_PAGE

logger = get_logger()

# ── In-memory cache keyed by (endpoint_tag, *args) ───────────────────────────
_cache: dict[tuple, Any] = {}


# ── Internal helpers ──────────────────────────────────────────────────────────

def _get(endpoint: str, params: dict) -> dict:
    """
    Perform a GET request against the Spoonacular API.

    Injects the API key automatically. Raises specific exceptions on
    network / HTTP errors so callers can present friendly messages.

    Args:
        endpoint: Path relative to SPOONACULAR_BASE, e.g. "/recipes/complexSearch".
        params:   Query-string parameters (without apiKey).

    Returns:
        Parsed JSON response as a dict.

    Raises:
        requests.Timeout         — server did not respond in time.
        requests.ConnectionError — no network / DNS failure.
        PermissionError          — HTTP 401 / 402.
        RuntimeError             — any other non-2xx response.
    """
    try:
        key = get_api_key()
    except EnvironmentError as exc:
        raise RuntimeError(str(exc)) from exc

    url = SPOONACULAR_BASE + endpoint
    params = {**params, "apiKey": key}

    logger.debug("GET %s  params=%s", url, {k: v for k, v in params.items() if k != "apiKey"})

    try:
        resp = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    except requests.Timeout as exc:
        logger.error("Request timed out: %s", url)
        raise
    except requests.ConnectionError as exc:
        logger.error("Connection error: %s", url)
        raise

    if resp.status_code in (401, 402):
        logger.error("Auth/quota error %s for %s", resp.status_code, url)
        raise PermissionError("Invalid or quota-exceeded API key.")

    if not resp.ok:
        logger.error("HTTP %s for %s", resp.status_code, url)
        raise RuntimeError(f"API returned HTTP {resp.status_code}.")

    data = resp.json()
    logger.debug("Response keys: %s", list(data.keys()) if isinstance(data, dict) else type(data))
    return data


# ── Public API functions ──────────────────────────────────────────────────────

def search_recipes(
    query: str,
    diet: str = "",
    max_time: int = 0,
    offset: int = 0,
) -> dict:
    """
    Search for recipes using Spoonacular's complexSearch endpoint.

    Results include embedded nutrition data (addRecipeNutrition=true).
    Responses are cached for the session; repeat calls with identical
    arguments are served from the cache instantly.

    Args:
        query:    Ingredient or recipe keywords.
        diet:     Dietary filter string (e.g. "vegetarian"). Empty → no filter.
        max_time: Maximum ready-in minutes. 0 → no limit.
        offset:   Pagination offset (0-based).

    Returns:
        Raw API JSON dict with keys "results", "totalResults", etc.
    """
    cache_key = ("search", query, diet, max_time, offset)
    if cache_key in _cache:
        logger.info("Cache hit: search '%s' diet=%s maxTime=%s offset=%s", query, diet, max_time, offset)
        return _cache[cache_key]

    params: dict = {
        "query": query,
        "addRecipeNutrition": "true",
        "number": RESULTS_PER_PAGE,
        "offset": offset,
    }
    if diet and diet.lower() != "all":
        params["diet"] = diet.lower().replace(" ", "")   # "Gluten Free" → "glutenfree"
    if max_time > 0:
        params["maxReadyTime"] = max_time

    logger.info("Searching recipes: query='%s' diet='%s' maxTime=%s offset=%s", query, diet, max_time, offset)
    data = _get("/recipes/complexSearch", params)
    _cache[cache_key] = data
    return data


def get_recipe_information(recipe_id: int) -> dict:
    """
    Fetch full recipe details: ingredients, instructions, metadata.

    Args:
        recipe_id: Spoonacular numeric recipe identifier.

    Returns:
        Raw API JSON dict.
    """
    cache_key = ("info", recipe_id)
    if cache_key in _cache:
        logger.info("Cache hit: recipe info id=%s", recipe_id)
        return _cache[cache_key]

    logger.info("Fetching recipe info: id=%s", recipe_id)
    data = _get(f"/recipes/{recipe_id}/information", {"includeNutrition": "false"})
    _cache[cache_key] = data
    return data


def get_recipe_nutrition(recipe_id: int) -> dict:
    """
    Fetch the nutrition widget data for a single recipe.

    Args:
        recipe_id: Spoonacular numeric recipe identifier.

    Returns:
        Dict with keys: calories, carbs, fat, protein (and more).
    """
    cache_key = ("nutrition", recipe_id)
    if cache_key in _cache:
        logger.info("Cache hit: nutrition id=%s", recipe_id)
        return _cache[cache_key]

    logger.info("Fetching nutrition: id=%s", recipe_id)
    data = _get(f"/recipes/{recipe_id}/nutritionWidget.json", {})
    _cache[cache_key] = data
    return data


def get_random_recipes(number: int = 5, tags: str = "") -> dict:
    """
    Fetch random recipes from Spoonacular.  Used for the Trending strip on the
    home screen — doesn't require a search query so it always returns results.

    Args:
        number: How many random recipes to return (max 100).
        tags:   Comma-separated tags to filter by, e.g. "vegetarian,dessert".

    Returns:
        Dict with key "recipes" (list of recipe dicts).  Wrapped in a
        "results" key so parse_results() can consume it unchanged.
    """
    cache_key = ("random", number, tags)
    if cache_key in _cache:
        logger.info("Cache hit: random recipes number=%s tags=%s", number, tags)
        return _cache[cache_key]

    params: dict = {"number": number, "addRecipeNutrition": "true"}
    if tags:
        params["tags"] = tags

    logger.info("Fetching random recipes: number=%s tags=%s", number, tags)
    data = _get("/recipes/random", params)
    # Normalise to the same shape parse_results() expects
    wrapped = {"results": data.get("recipes", []), "totalResults": number}
    _cache[cache_key] = wrapped
    return wrapped


# ── Threaded wrappers ─────────────────────────────────────────────────────────

def _thread_safe_callback(root: tk.Tk, callback: Callable, data: Any) -> None:
    """Schedule *callback(data)* on the Tkinter main thread."""
    root.after(0, callback, data)


def fetch_search_async(
    root: tk.Tk,
    query: str,
    diet: str,
    max_time: int,
    offset: int,
    on_success: Callable[[dict], None],
    on_error: Callable[[str], None],
) -> None:
    """
    Run search_recipes in a daemon thread; deliver results via root.after.

    Args:
        root:       Tk root widget (needed for thread-safe scheduling).
        query:      Search keywords.
        diet:       Dietary filter.
        max_time:   Max ready-in minutes.
        offset:     Pagination offset.
        on_success: Called with the raw API dict on success.
        on_error:   Called with a human-readable error string on failure.
    """
    import threading

    def _worker():
        try:
            data = search_recipes(query, diet, max_time, offset)
            _thread_safe_callback(root, on_success, data)
        except requests.Timeout:
            _thread_safe_callback(root, on_error, "Request timed out. Check your connection.")
        except requests.ConnectionError:
            # Attempt offline fallback (on_error will handle it)
            _thread_safe_callback(root, on_error, "No internet. Showing cached results.")
        except PermissionError as exc:
            _thread_safe_callback(root, on_error, str(exc))
        except RuntimeError as exc:
            _thread_safe_callback(root, on_error, str(exc))
        except Exception as exc:
            logger.exception("Unexpected error in fetch_search_async")
            _thread_safe_callback(root, on_error, f"Unexpected error: {exc}")

    t = threading.Thread(target=_worker, daemon=True)
    t.start()


def fetch_detail_async(
    root: tk.Tk,
    recipe_id: int,
    on_success: Callable[[tuple], None],
    on_error: Callable[[str], None],
) -> None:
    """
    Concurrently fetch recipe information + nutrition; deliver combined result.

    Args:
        root:       Tk root widget.
        recipe_id:  Spoonacular recipe id.
        on_success: Called with (info_dict, nutrition_dict) tuple.
        on_error:   Called with error string.
    """
    import threading

    def _worker():
        try:
            info      = get_recipe_information(recipe_id)
            nutrition = get_recipe_nutrition(recipe_id)
            _thread_safe_callback(root, on_success, (info, nutrition))
        except requests.Timeout:
            _thread_safe_callback(root, on_error, "Request timed out. Check your connection.")
        except requests.ConnectionError:
            _thread_safe_callback(root, on_error, "No internet connection.")
        except PermissionError as exc:
            _thread_safe_callback(root, on_error, str(exc))
        except Exception as exc:
            logger.exception("Unexpected error in fetch_detail_async")
            _thread_safe_callback(root, on_error, f"Unexpected error: {exc}")

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
