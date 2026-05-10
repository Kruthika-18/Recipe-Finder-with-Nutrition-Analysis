"""
visualization.py — Matplotlib chart builders.

All functions return a matplotlib.figure.Figure that can be embedded into
Tkinter via FigureCanvasTkAgg or saved to a file.
"""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")   # Non-interactive backend — canvas embedding handles display

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.figure import Figure
import pandas as pd

from utils import get_logger, COLOURS

logger = get_logger()

# ── Shared style helpers ──────────────────────────────────────────────────────

_ACCENT   = COLOURS["accent"]
_BAR_COLS = ["#E86D2F", "#2E9E6B", "#3B82F6", "#A855F7"]   # orange, green, blue, purple


def _apply_dark_style(fig: Figure, ax) -> None:
    """Apply a dark-friendly style to a figure and its axes."""
    dark_bg   = COLOURS["bg_dark"]
    dark_text = COLOURS["text_dark"]
    fig.patch.set_facecolor(dark_bg)
    ax.set_facecolor("#2D2D2D")
    ax.tick_params(colors=dark_text)
    ax.xaxis.label.set_color(dark_text)
    ax.yaxis.label.set_color(dark_text)
    ax.title.set_color(dark_text)
    for spine in ax.spines.values():
        spine.set_edgecolor("#555555")


# ── Chart 1: Single-recipe nutrition horizontal bar ──────────────────────────

def nutrition_bar(
    nutrition_dict: dict,
    dark_mode: bool = False,
    figsize: tuple[float, float] = (5, 3),
) -> Figure:
    """
    Build a horizontal bar chart showing Calories, Protein, Fat, and Carbs.

    Args:
        nutrition_dict: Dict with keys "calories", "protein", "fat", "carbs"
                        (values as floats / ints).
        dark_mode:      If True, applies a dark background style.
        figsize:        Matplotlib figure size in inches.

    Returns:
        matplotlib.figure.Figure ready to embed in Tkinter.
    """
    labels = ["Calories", "Protein (g)", "Fat (g)", "Carbs (g)"]
    values = [
        float(nutrition_dict.get("calories", 0)),
        float(nutrition_dict.get("protein",  0)),
        float(nutrition_dict.get("fat",      0)),
        float(nutrition_dict.get("carbs",    0)),
    ]

    fig, ax = plt.subplots(figsize=figsize)
    bars = ax.barh(labels, values, color=_BAR_COLS[:len(labels)], edgecolor="none", height=0.55)

    # Value labels at the end of each bar
    for bar, val in zip(bars, values):
        ax.text(
            bar.get_width() + max(values) * 0.02,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.0f}",
            va="center",
            fontsize=9,
            color=COLOURS["text_dark"] if dark_mode else COLOURS["text_light"],
        )

    ax.set_xlabel("Amount", fontsize=9)
    ax.set_title("Nutrition Facts", fontsize=11, fontweight="bold", pad=8)
    ax.invert_yaxis()          # Calories on top
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(0, max(values) * 1.18 if max(values) else 1)

    if dark_mode:
        _apply_dark_style(fig, ax)

    fig.tight_layout()
    logger.debug("nutrition_bar: rendered %s", values)
    return fig


# ── Chart 2: Multi-recipe grouped bar comparison ─────────────────────────────

def compare_recipes(
    df: pd.DataFrame,
    columns: list[str] | None = None,
    dark_mode: bool = False,
    figsize: tuple[float, float] = (7, 4),
) -> Figure:
    """
    Build a grouped bar chart comparing up to 5 recipes across nutrient columns.

    Args:
        df:      DataFrame from data.parse_results() (subset of up to 5 rows).
        columns: Nutrient columns to compare; defaults to
                 ["calories", "protein", "fat", "carbs"].
        dark_mode: Dark background style if True.
        figsize: Figure dimensions.

    Returns:
        matplotlib.figure.Figure.
    """
    if columns is None:
        columns = ["calories", "protein", "fat", "carbs"]

    # Clamp to 5 recipes
    df = df.head(5).copy()
    if df.empty:
        fig, ax = plt.subplots(figsize=figsize)
        ax.text(0.5, 0.5, "No data to compare", ha="center", va="center",
                transform=ax.transAxes, fontsize=12, color=COLOURS["muted"])
        return fig

    n_recipes = len(df)
    n_cols    = len(columns)
    bar_width = 0.8 / n_cols
    x         = range(n_recipes)

    fig, ax = plt.subplots(figsize=figsize)

    for i, col in enumerate(columns):
        if col not in df.columns:
            continue
        offsets = [xi + i * bar_width - (n_cols - 1) * bar_width / 2 for xi in x]
        bars = ax.bar(
            offsets,
            df[col].fillna(0),
            width=bar_width * 0.9,
            label=col.capitalize(),
            color=_BAR_COLS[i % len(_BAR_COLS)],
            edgecolor="none",
        )

    # X-tick labels: truncated recipe titles
    titles = [t[:18] + "…" if len(t) > 18 else t for t in df["title"]]
    ax.set_xticks(list(x))
    ax.set_xticklabels(titles, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("Amount", fontsize=9)
    ax.set_title("Recipe Comparison", fontsize=11, fontweight="bold", pad=8)
    ax.legend(fontsize=8, framealpha=0.7)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    if dark_mode:
        _apply_dark_style(fig, ax)

    fig.tight_layout()
    logger.debug("compare_recipes: %d recipes × %d columns", n_recipes, n_cols)
    return fig


# ── Chart 3: Macros pie chart (bonus) ────────────────────────────────────────

def macros_pie(
    nutrition_dict: dict,
    dark_mode: bool = False,
    figsize: tuple[float, float] = (4, 4),
) -> Figure:
    """
    Pie chart of protein / fat / carbs distribution (calories excluded).

    Args:
        nutrition_dict: Same format as nutrition_bar().
        dark_mode:      Dark style toggle.
        figsize:        Figure size.

    Returns:
        matplotlib.figure.Figure.
    """
    labels = ["Protein", "Fat", "Carbs"]
    sizes  = [
        float(nutrition_dict.get("protein", 0)),
        float(nutrition_dict.get("fat",     0)),
        float(nutrition_dict.get("carbs",   0)),
    ]

    # Drop zeros to avoid empty wedges
    pairs  = [(l, s) for l, s in zip(labels, sizes) if s > 0]
    labels, sizes = (zip(*pairs) if pairs else (["No Data"], [1]))

    fig, ax = plt.subplots(figsize=figsize)
    wedge_props = {"edgecolor": "white", "linewidth": 1.5}
    ax.pie(
        sizes,
        labels=labels,
        colors=_BAR_COLS[1:],       # skip orange (used for calories)
        autopct="%1.0f%%",
        startangle=90,
        wedgeprops=wedge_props,
        textprops={"fontsize": 9},
    )
    ax.set_title("Macros Distribution", fontsize=10, fontweight="bold")

    if dark_mode:
        fig.patch.set_facecolor(COLOURS["bg_dark"])
        ax.title.set_color(COLOURS["text_dark"])

    fig.tight_layout()
    return fig
