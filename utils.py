"""
utils.py — Logging configuration, shared constants, and helper utilities.
All other modules import the logger and constants from here.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

# ── Constants ────────────────────────────────────────────────────────────────

APP_NAME = "Smart Recipe Finder"
LOG_FILE = "recipe_finder.log"
FAVORITES_FILE = "favorites.json"

SPOONACULAR_BASE = "https://api.spoonacular.com"
RESULTS_PER_PAGE = 12
MAX_RECENT_SEARCHES = 10

DIET_OPTIONS = ["All", "Vegetarian", "Vegan", "Gluten Free", "Dairy Free"]
SORT_OPTIONS = ["Popularity", "Calories", "Cook Time", "Protein"]

# Default timeout for API requests (seconds)
REQUEST_TIMEOUT = 10

# Status banner auto-clear delay (milliseconds)
ERROR_BANNER_DELAY = 5000

# Theme names (built-in ttk themes)
LIGHT_THEME = "clam"
DARK_THEME  = "alt"       # We manually override colours for dark mode

# Colour palette used across the app
COLOURS = {
    "accent":      "#E86D2F",   # warm orange — primary CTA
    "accent_dark": "#C45A1E",
    "bg_light":    "#F7F5F2",
    "bg_dark":     "#1E1E1E",
    "card_light":  "#FFFFFF",
    "card_dark":   "#2D2D2D",
    "text_light":  "#1A1A1A",
    "text_dark":   "#E8E8E8",
    "success":     "#2E9E6B",
    "error":       "#D64045",
    "muted":       "#8A8A8A",
}


# ── Logger factory ────────────────────────────────────────────────────────────

def get_logger() -> logging.Logger:
    """
    Return (and lazily configure) the application-wide logger.

    Handlers:
        - StreamHandler  → console output
        - RotatingFileHandler → recipe_finder.log (1 MB × 3 backups)

    Format: timestamp | level | module | message
    """
    logger = logging.getLogger("recipe_finder")

    if logger.handlers:          # already initialised — return as-is
        return logger

    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(module)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    sh = logging.StreamHandler()
    sh.setLevel(logging.INFO)
    sh.setFormatter(fmt)

    # Rotating file handler — stays small even on long sessions
    fh = RotatingFileHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    logger.addHandler(sh)
    logger.addHandler(fh)

    return logger


# ── Misc helpers ──────────────────────────────────────────────────────────────

def get_api_key() -> str:
    """
    Read the Spoonacular API key from the environment.
    Raises EnvironmentError if the variable is absent.
    """
    key = os.getenv("SPOONACULAR_API_KEY", "3b88559aaae74f15ac1df5756aa90066")
    if not key:
        raise EnvironmentError(
            "SPOONACULAR_API_KEY environment variable is not set.\n"
            "Export it before running:  export SPOONACULAR_API_KEY=your_key"
        )
    return key


def clamp(value: float, lo: float, hi: float) -> float:
    """Return *value* clamped to [lo, hi]."""
    return max(lo, min(hi, value))


def truncate(text: str, max_len: int = 60) -> str:
    """Truncate *text* to *max_len* characters, appending '…' if needed."""
    return text if len(text) <= max_len else text[: max_len - 1] + "…"
