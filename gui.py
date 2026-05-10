"""
gui.py — Tkinter GUI: main App window + RecipeDetailWindow.

Architecture
────────────
App (tk.Tk)
  ├─ TopBar          — logo, search field, buttons, dark-mode toggle
  ├─ FilterBar       — diet dropdown, time slider, sort dropdown
  ├─ Notebook
  │    ├─ SearchTab  — discovery home OR scrollable image cards + pagination
  │    └─ FavTab     — offline favorites list with cards
  └─ StatusBar       — spinner, last action, error banner

RecipeDetailWindow (tk.Toplevel)
  — hero image, nutrition stat grid, dietary badges,
    tabbed ingredients/steps, embedded Matplotlib chart, Save button
"""

from __future__ import annotations

import io
import threading
import tkinter as tk
from tkinter import ttk
from typing import Optional
import urllib.request

import pandas as pd

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

try:
    from PIL import Image, ImageTk, ImageDraw
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False

from utils import (
    get_logger, COLOURS, DIET_OPTIONS, SORT_OPTIONS,
    RESULTS_PER_PAGE, MAX_RECENT_SEARCHES, ERROR_BANNER_DELAY,
    LIGHT_THEME, DARK_THEME, truncate,
)
import api
import data as data_mod
import visualization as viz

# ── Search history persistence ────────────────────────────────────────────────
import json as _json

_HISTORY_FILE = "search_history.json"

def _load_history() -> list:
    try:
        with open(_HISTORY_FILE, "r", encoding="utf-8") as f:
            return _json.load(f)
    except Exception:
        return []

def _save_history(history: list) -> None:
    try:
        with open(_HISTORY_FILE, "w", encoding="utf-8") as f:
            _json.dump(history, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

logger = get_logger()

# ── Design tokens ─────────────────────────────────────────────────────────────
_BADGE_COLOURS = {
    "vegetarian":      ("#D4EDDA", "#1A6B35"),
    "vegan":           ("#D1ECE0", "#0D5C30"),
    "glutenfree":      ("#FFF3CD", "#856404"),
    "gluten-free":     ("#FFF3CD", "#856404"),
    "dairyfree":       ("#D6EAF8", "#1A5276"),
    "dairy-free":      ("#D6EAF8", "#1A5276"),
    "veryhealthy":     ("#E8F8F5", "#1E8449"),
    "budget-friendly": ("#FEF9E7", "#7D6608"),
    "default":         ("#E9ECEF", "#495057"),
}

_STAT_COLOURS = {
    "calories": ("#FFF0E6", "#E86D2F"),
    "protein":  ("#E6F4EA", "#2E9E6B"),
    "fat":      ("#FEF9E7", "#B7950B"),
    "carbs":    ("#EAF2FF", "#1A6BB7"),
}

CARD_IMG_W,   CARD_IMG_H   = 140, 105
DETAIL_IMG_W, DETAIL_IMG_H = 380, 240

DISCOVERY_CATEGORIES = [
    # Row 0 – accent icon cards (3 col, h=90)
    ("Vegetarian",   "🌿", "vegetarian",           "Plant powered",     "27"),
    ("High Protein", "💪", "high protein chicken",  "Muscle fuel",       "48"),
    ("Seafood",      "🐟", "shrimp fish",           "Omega-3 rich",      "33"),
    # Row 1 – large image cards (3 col, h=165)
    ("Breakfast",    "🍳", "breakfast eggs",        "Quick & easy",      "20+"),
    ("Pasta",        "🍝", "pasta",                 "Comfort food",      "15+"),
    ("Quick Meals",  "⚡", "quick easy dinner",     "25+ quick recipes", "25+"),
    # Row 2 – medium image cards (3 col, h=130)
    ("Chicken",      "🍗", "chicken dinner",        "High protein",      "30+"),
    ("Desserts",     "🍰", "dessert cake",          "Sweet indulgence",  "29"),
    ("Vegan",        "🥗", "vegan salad",           "Plant powered",     "25+"),
    # Row 3 – dark mini cards (3 col, h=88)
    ("Burgers",      "🍔", "burger",                "Classic comfort",   "10+"),
    ("Smoothies",    "🥤", "smoothie drink",        "15+ drinks",        "15+"),
    ("Rice Dishes",  "🍚", "rice bowl",             "Grain bowls",       "20+"),
]

# Dark discovery palette (always dark regardless of app theme)
_D = {
    "bg":       "#161210",
    "card":     "#221C16",
    "card2":    "#2A2018",
    "border":   "#3A3028",
    "accent":   "#E86D2F",
    "accent2":  "#FF8C4A",
    "fg":       "#F0EAE0",
    "fg2":      "#A09080",
    "fg3":      "#6A5A4A",
    "chip_bg":  "#2E2418",
    "chip_sel": "#E86D2F",
    "overlay":  "#000000",
}

# Category accent colours for image-less fallback cards
_CAT_COLOURS = [
    "#1E2D1A", "#162038", "#0D2A2A",   # Row 0: Veg / Protein / Seafood
    "#3D1800", "#12123E", "#2A1A00",   # Row 1: Breakfast / Pasta / Quick
    "#3A1A00", "#2A0035", "#0F2A14",   # Row 2: Chicken / Desserts / Vegan
    "#1A1010", "#10101E", "#141A10",   # Row 3: Burgers / Smoothies / Rice
]

# Accent colours for Row-0 icon cards  [bg_bar, text/icon colour]
_ROW1_ACCENTS = [
    ("#2E7D32", "#4CAF50"),   # Vegetarian: green
    ("#1565C0", "#42A5F5"),   # High Protein: blue
    ("#00695C", "#26A69A"),   # Seafood: teal
]

# ── Image utilities ───────────────────────────────────────────────────────────

def _make_placeholder(w: int, h: int, dark: bool = False) -> Optional[object]:
    if not _PIL_AVAILABLE:
        return None
    bg  = "#2A2A2A" if dark else "#EDE8E0"
    ic  = "#444444" if dark else "#C8BDB0"
    img = Image.new("RGB", (w, h), bg)
    d   = ImageDraw.Draw(img)
    for x in range(0, w, 18):
        d.line([(x, 0), (x, h)], fill=ic, width=1)
    for y in range(0, h, 18):
        d.line([(0, y), (w, y)], fill=ic, width=1)
    cx, cy = w // 2, h // 2
    d.ellipse([cx-20, cy-20, cx+20, cy+20], fill=ic)
    d.ellipse([cx-13, cy-13, cx+13, cy+13], fill=bg)
    return ImageTk.PhotoImage(img)


def _fetch_image(url: str, w: int, h: int) -> Optional[object]:
    if not url or not _PIL_AVAILABLE:
        return None
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Referer": "https://spoonacular.com/",
            },
        )
        with urllib.request.urlopen(req, timeout=7) as resp:
            raw = resp.read()
        img  = Image.open(io.BytesIO(raw)).convert("RGB")
        iw, ih = img.size
        scale  = max(w / iw, h / ih)
        nw, nh = int(iw * scale), int(ih * scale)
        img    = img.resize((nw, nh), Image.LANCZOS)
        left, top = (nw - w) // 2, (nh - h) // 2
        return ImageTk.PhotoImage(img.crop((left, top, left + w, top + h)))
    except Exception as exc:
        logger.debug("Image fetch failed (%s): %s", url, exc)
        return None


def _fetch_image_dark(url: str, w: int, h: int,
                      overlay_alpha: int = 130) -> Optional[object]:
    """Fetch image and bake in a bottom-to-top dark gradient overlay using PIL."""
    if not url or not _PIL_AVAILABLE:
        return None
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Referer": "https://spoonacular.com/",
            },
        )
        with urllib.request.urlopen(req, timeout=7) as resp:
            raw = resp.read()
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        iw, ih = img.size
        scale = max(w / iw, h / ih)
        nw, nh = int(iw * scale), int(ih * scale)
        img = img.resize((nw, nh), Image.LANCZOS)
        left, top = (nw - w) // 2, (nh - h) // 2
        img = img.crop((left, top, left + w, top + h))
        # Build gradient overlay: transparent at top, opaque at bottom
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        grad_start = int(h * 0.35)
        for y in range(grad_start, h):
            alpha = int(overlay_alpha * (y - grad_start) / (h - grad_start))
            draw.line([(0, y), (w, y)], fill=(0, 0, 0, alpha))
        img_rgba = img.convert("RGBA")
        img_rgba = Image.alpha_composite(img_rgba, overlay)
        return ImageTk.PhotoImage(img_rgba.convert("RGB"))
    except Exception as exc:
        logger.debug("Dark image fetch failed (%s): %s", url, exc)
        return None

def _diet_badge(parent: tk.Widget, label: str, dark: bool) -> tk.Label:
    key = label.lower().replace(" ", "").replace("-", "")
    bg, fg = _BADGE_COLOURS.get(key, _BADGE_COLOURS["default"])
    if dark:
        bg, fg = "#3A3A3A", "#D0D0D0"
    return tk.Label(parent, text=label, bg=bg, fg=fg,
                    font=("Helvetica", 8, "bold"), padx=8, pady=2, relief="flat")


def _stat_box(parent: tk.Widget, label: str, value: str, dark: bool) -> tk.Frame:
    bg, fg = _STAT_COLOURS.get(label.lower(), ("#F0F0F0", "#333333"))
    if dark:
        bg, fg = "#2D2D2D", "#E0E0E0"
    box = tk.Frame(parent, bg=bg, padx=10, pady=8, relief="flat")
    tk.Label(box, text=value, font=("Helvetica", 14, "bold"), bg=bg, fg=fg).pack()
    tk.Label(box, text=label.capitalize(), font=("Helvetica", 8), bg=bg,
             fg=fg if not dark else "#AAAAAA").pack()
    return box


# ─────────────────────────────────────────────────────────────────────────────
# RecipeDetailWindow
# ─────────────────────────────────────────────────────────────────────────────

class RecipeDetailWindow(tk.Toplevel):

    def __init__(self, parent, recipe_row: pd.Series, dark_mode: bool = False):
        super().__init__(parent)
        self._dark   = dark_mode
        self._recipe = recipe_row
        self._detail: Optional[dict] = None
        self._img_ref = None

        self.title(truncate(recipe_row["title"], 60))
        self.geometry("960x740")
        self.minsize(800, 600)
        self.resizable(True, True)

        self._bg   = COLOURS["bg_dark"]   if dark_mode else COLOURS["bg_light"]
        self._fg   = COLOURS["text_dark"] if dark_mode else COLOURS["text_light"]
        self._card = COLOURS["card_dark"] if dark_mode else COLOURS["card_light"]

        self.configure(bg=self._bg)
        self.bind("<Escape>", lambda _: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self._build_ui()
        self._load_data()

    def _build_ui(self) -> None:
        hero_bg = "#1A2A1A" if self._dark else COLOURS["accent"]
        hero = tk.Frame(self, bg=hero_bg, pady=14)
        hero.pack(fill="x")
        tk.Label(hero, text=self._recipe["title"],
                 font=("Georgia", 16, "bold"), bg=hero_bg, fg="white",
                 wraplength=860, justify="left").pack(anchor="w", padx=20)
        meta = tk.Frame(hero, bg=hero_bg)
        meta.pack(anchor="w", padx=20, pady=(4, 0))
        tk.Label(meta, text=f"⏱  {self._recipe['readyInMinutes']} min",
                 font=("Helvetica", 10), bg=hero_bg, fg="#FFD9BF").pack(side="left")
        tk.Label(meta, text=f"   🔥  {self._recipe['calories']:.0f} kcal",
                 font=("Helvetica", 10), bg=hero_bg, fg="#FFD9BF").pack(side="left")

        body = tk.Frame(self, bg=self._bg)
        body.pack(fill="both", expand=True, padx=16, pady=8)
        body.columnconfigure(0, weight=5)
        body.columnconfigure(1, weight=6)
        body.rowconfigure(0, weight=1)          # ← fix: allow row to expand

        left = tk.Frame(body, bg=self._bg)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        ph = _make_placeholder(DETAIL_IMG_W, DETAIL_IMG_H, self._dark)
        if ph:
            self._img_label = tk.Label(left, image=ph, bg=self._bg, relief="flat")
            self._img_ph_ref = ph
        else:
            self._img_label = tk.Label(left, text="Loading image…",
                                       bg="#D0C8C0", fg=COLOURS["muted"],
                                       width=44, height=13)
        self._img_label.pack(fill="x")

        self._stats_frame  = tk.Frame(left, bg=self._bg)
        self._stats_frame.pack(fill="x", pady=(8, 2))

        self._badges_frame = tk.Frame(left, bg=self._bg)
        self._badges_frame.pack(anchor="w", fill="x", pady=(2, 4))

        self._chart_frame = tk.Frame(left, bg=self._bg)
        self._chart_frame.pack(fill="both", expand=True, pady=4)

        right = tk.Frame(body, bg=self._bg)
        right.grid(row=0, column=1, sticky="nsew")

        self._tab_nb = ttk.Notebook(right)
        self._tab_nb.pack(fill="both", expand=True)
        self._ing_text  = self._make_text_tab("🛒  Ingredients")
        self._step_text = self._make_text_tab("📋  Instructions")

        btn_row = tk.Frame(self, bg=self._bg)
        btn_row.pack(fill="x", padx=20, pady=10)

        self._save_btn = tk.Button(btn_row, text="❤  Save to Favorites",
                                   command=self._save_favorite,
                                   bg=COLOURS["accent"], fg="white",
                                   font=("Helvetica", 10, "bold"),
                                   relief="flat", padx=16, pady=7, cursor="hand2",
                                   activebackground=COLOURS["accent_dark"],
                                   activeforeground="white")
        self._save_btn.pack(side="left")

        tk.Button(btn_row, text="🔗  View Source", command=self._open_source,
                  bg=self._card, fg=self._fg, font=("Helvetica", 10),
                  relief="flat", padx=12, pady=7, cursor="hand2").pack(
            side="left", padx=8)

        tk.Button(btn_row, text="✕  Close", command=self.destroy,
                  bg=self._card, fg=self._fg, font=("Helvetica", 10),
                  relief="flat", padx=12, pady=7, cursor="hand2").pack(side="right")

        self._status = tk.Label(btn_row, text="", bg=self._bg,
                                fg=COLOURS["muted"], font=("Helvetica", 9))
        self._status.pack(side="left", padx=10)

    def _make_text_tab(self, title: str) -> tk.Text:
        frame = tk.Frame(self._tab_nb, bg=self._card)
        self._tab_nb.add(frame, text=title)
        text = tk.Text(frame, wrap="word", state="disabled",
                       font=("Helvetica", 10), bg=self._card, fg=self._fg,
                       relief="flat", padx=14, pady=10, bd=0)
        sb = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        return text

    def _load_data(self) -> None:
        recipe_id = int(self._recipe["id"])
        logger.info("Opening detail for recipe id=%s", recipe_id)
        if recipe_id == 0:
            return
        api.fetch_detail_async(self, recipe_id,
                               on_success=self._on_data, on_error=self._on_error)
        url = str(self._recipe.get("imageUrl", ""))
        if url:
            threading.Thread(target=self._bg_fetch_image,
                             args=(url,), daemon=True).start()

    def _bg_fetch_image(self, url: str) -> None:
        img = _fetch_image(url, DETAIL_IMG_W, DETAIL_IMG_H)
        if img:
            self.after(0, self._set_image, img)

    def _set_image(self, img) -> None:
        if img:
            self._img_ref = img
            self._img_label.configure(image=img, text="")

    def _on_data(self, payload: tuple) -> None:
        info, nutrition = payload
        self._detail = data_mod.parse_detail(info, nutrition)
        self._populate_tabs()
        self._render_stats(info)
        self._render_badges(info)
        self._render_chart()

    def _on_error(self, msg: str) -> None:
        self._status.configure(text=f"⚠ {msg}", fg=COLOURS["error"])

    def _populate_tabs(self) -> None:
        if not self._detail:
            return

        def _fill(widget: tk.Text, items: list) -> None:
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.tag_configure("item", font=("Helvetica", 10),
                                  lmargin1=8, lmargin2=16, spacing3=4)
            for item in items:
                widget.insert("end", f"  • {item}\n", "item")
            widget.configure(state="disabled")

        _fill(self._ing_text,  self._detail.get("ingredients", []))
        _fill(self._step_text, self._detail.get("steps", []))

    def _render_stats(self, info: dict) -> None:
        for w in self._stats_frame.winfo_children():
            w.destroy()
        if not self._detail:
            return
        n = self._detail.get("nutrition", {})
        for i, (lbl, val) in enumerate([
            ("Calories", f"{n.get('calories', 0):.0f}"),
            ("Protein",  f"{n.get('protein',  0):.1f}g"),
            ("Fat",      f"{n.get('fat',      0):.1f}g"),
            ("Carbs",    f"{n.get('carbs',    0):.1f}g"),
        ]):
            box = _stat_box(self._stats_frame, lbl, val, self._dark)
            box.grid(row=0, column=i, padx=3, pady=2, sticky="nsew")
            self._stats_frame.columnconfigure(i, weight=1)

        hs       = info.get("healthScore")
        servings = info.get("servings", self._detail.get("servings", 1))
        row2 = tk.Frame(self._stats_frame, bg=self._bg)
        row2.grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))
        if hs is not None:
            hs_bg = "#E6F4EA" if hs >= 60 else "#FFF3CD" if hs >= 30 else "#FCE8E8"
            hs_fg = "#2E9E6B" if hs >= 60 else "#856404" if hs >= 30 else "#C62828"
            if self._dark:
                hs_bg, hs_fg = "#2D2D2D", "#AAAAAA"
            tk.Label(row2, text=f"💚  Health Score: {hs}/100",
                     font=("Helvetica", 9, "bold"),
                     bg=hs_bg, fg=hs_fg, padx=8, pady=3).pack(
                side="left", padx=(3, 0))
        if servings:
            tk.Label(row2, text=f"  👥 {servings} servings",
                     font=("Helvetica", 9), bg=self._bg,
                     fg=COLOURS["muted"]).pack(side="left", padx=8)

    def _render_badges(self, info: dict) -> None:
        for w in self._badges_frame.winfo_children():
            w.destroy()
        tags = []
        if info.get("vegetarian"):  tags.append("Vegetarian")
        if info.get("vegan"):       tags.append("Vegan")
        if info.get("glutenFree"):  tags.append("Gluten-Free")
        if info.get("dairyFree"):   tags.append("Dairy-Free")
        if info.get("veryHealthy"): tags.append("Very Healthy")
        if info.get("cheap"):       tags.append("Budget-Friendly")
        for tag in tags:
            _diet_badge(self._badges_frame, tag, self._dark).pack(
                side="left", padx=(0, 4), pady=2)

    def _render_chart(self) -> None:
        if not self._detail:
            return
        for w in self._chart_frame.winfo_children():
            w.destroy()
        n = self._detail.get("nutrition", {})
        has_macros = n.get("protein", 0) > 0 or n.get("fat", 0) > 0 or n.get("carbs", 0) > 0
        if has_macros:
            fig = viz.nutrition_bar(n, dark_mode=self._dark, figsize=(4.2, 2.4))
        else:
            # Only calories known — show caloric breakdown pie instead of 3 zero bars
            fig = viz.macros_pie(n, dark_mode=self._dark, figsize=(4.0, 2.4))
        canvas = FigureCanvasTkAgg(fig, master=self._chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    def _save_favorite(self) -> None:
        if not self._detail:
            self._status.configure(text="Still loading…", fg=COLOURS["muted"])
            return
        saved = data_mod.save_favorite(self._detail)
        if saved:
            self._status.configure(text="✓ Saved!", fg=COLOURS["success"])
            self._save_btn.configure(state="disabled", text="✓ Saved")
        else:
            self._status.configure(text="Already in favorites.", fg=COLOURS["muted"])

    def _open_source(self) -> None:
        if self._detail and self._detail.get("sourceUrl"):
            import webbrowser
            webbrowser.open(self._detail["sourceUrl"])


# ─────────────────────────────────────────────────────────────────────────────
# Main App window
# ─────────────────────────────────────────────────────────────────────────────

class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("Smart Recipe Finder  ·  Nutrition Intelligence")
        self.geometry("1100x780")
        self.minsize(820, 600)

        self._dark_mode      = False
        self._current_df: pd.DataFrame = pd.DataFrame()
        self._total_results: int = 0
        self._current_page:  int = 0
        self._recent_searches: list = _load_history()   # persist across sessions
        self._loading        = False
        self._card_img_refs: list = []
        self._showing_discovery = True
        self._ticker_after_id = None

        self._style = ttk.Style(self)
        self._apply_theme()
        self._build_layout()
        logger.info("App launched")

    # ── Theme ─────────────────────────────────────────────────────────────

    def _apply_theme(self) -> None:
        self._style.theme_use(DARK_THEME if self._dark_mode else LIGHT_THEME)
        self.configure(bg=COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"])

    def _toggle_dark(self) -> None:
        self._dark_mode = not self._dark_mode
        self._apply_theme()
        self._dark_btn.configure(text="☀  Light" if self._dark_mode else "🌙  Dark")
        logger.info("Dark mode: %s", self._dark_mode)

    # ── Layout ────────────────────────────────────────────────────────────

    def _build_layout(self) -> None:
        self._build_top_bar()
        self._build_filter_bar()
        self._build_notebook()
        self._build_status_bar()

    # ── Top bar ───────────────────────────────────────────────────────────

    def _build_top_bar(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["accent"]
        bar = tk.Frame(self, bg=bg, pady=12)
        bar.pack(fill="x")
        bar.columnconfigure(1, weight=1)

        logo = tk.Frame(bar, bg=bg)
        logo.grid(row=0, column=0, padx=(18, 14))
        tk.Label(logo, text="🍴", font=("Helvetica", 22), bg=bg, fg="white").pack(side="left")
        nm = tk.Frame(logo, bg=bg)
        nm.pack(side="left", padx=4)
        tk.Label(nm, text="Recipe Finder", font=("Georgia", 14, "bold"),
                 bg=bg, fg="white").pack(anchor="w")
        tk.Label(nm, text="Nutrition Analysis", font=("Helvetica", 8),
                 bg=bg, fg="#FFD9BF").pack(anchor="w")

        search_outer = tk.Frame(bar, bg=bg)
        search_outer.grid(row=0, column=1, sticky="ew", padx=6)

        pill = tk.Frame(search_outer, bg="white", padx=8, pady=4)
        pill.pack(side="left", fill="x", expand=True)
        tk.Label(pill, text="🔍", bg="white", font=("Helvetica", 11)).pack(side="left")
        self._search_var = tk.StringVar()
        self._search_entry = tk.Entry(
            pill, textvariable=self._search_var,
            font=("Helvetica", 12), relief="flat", bd=0, bg="white", fg="#333333")
        self._search_entry.pack(side="left", fill="x", expand=True, ipady=4, padx=4)
        self._search_entry.bind("<Return>", lambda _: self._do_search())
        self._search_entry.insert(0, "")

        self._recent_var = tk.StringVar(value="⏱ Recent")
        self._recent_menu = ttk.OptionMenu(
            search_outer, self._recent_var, "⏱ Recent",
            *self._recent_searches, command=self._pick_recent)
        self._recent_menu.pack(side="left", padx=6)

        btn = dict(relief="flat", padx=12, pady=6, cursor="hand2",
                   font=("Helvetica", 10, "bold"))
        tk.Button(bar, text="Search", command=self._do_search,
                  bg="white", fg=COLOURS["accent"], **btn).grid(row=0, column=2, padx=4)
        tk.Button(bar, text="↺  Reset", command=self._reset,
                  bg=COLOURS["accent_dark"], fg="white", **btn).grid(row=0, column=3, padx=4)
        self._dark_btn = tk.Button(bar, text="🌙  Dark", command=self._toggle_dark,
                                   bg=COLOURS["accent_dark"], fg="white", **btn)
        self._dark_btn.grid(row=0, column=4, padx=(4, 18))

    # ── Filter bar ────────────────────────────────────────────────────────

    def _build_filter_bar(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else "#F0EBE3"
        bar = tk.Frame(self, bg=bg, pady=7)
        bar.pack(fill="x")
        lbl = dict(bg=bg, fg="#666666" if not self._dark_mode else "#AAAAAA",
                   font=("Helvetica", 9, "bold"))

        tk.Label(bar, text="DIET:", **lbl).pack(side="left", padx=(18, 3))
        self._diet_var = tk.StringVar(value="All")
        ttk.OptionMenu(bar, self._diet_var, "All", *DIET_OPTIONS).pack(side="left")

        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10, pady=4)

        tk.Label(bar, text="MAX TIME:", **lbl).pack(side="left", padx=(0, 3))
        self._time_var = tk.IntVar(value=0)
        ttk.Scale(bar, from_=0, to=180, variable=self._time_var,
                  orient="horizontal", length=140).pack(side="left")
        self._time_lbl = tk.Label(bar, text="Any", width=6,
                                   bg=bg, fg=COLOURS["accent"],
                                   font=("Helvetica", 9, "bold"))
        self._time_lbl.pack(side="left", padx=2)
        self._time_var.trace_add("write", self._on_time_change)

        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10, pady=4)

        tk.Label(bar, text="SORT:", **lbl).pack(side="left", padx=(0, 3))
        self._sort_var = tk.StringVar(value="Popularity")
        ttk.OptionMenu(bar, self._sort_var, "Popularity", *SORT_OPTIONS,
                       command=lambda _: self._re_sort()).pack(side="left")

        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10, pady=4)

        tk.Button(bar, text="Apply Filters",
                  command=lambda: self._do_search(0) if not self._showing_discovery else None,
                  bg=COLOURS["accent"], fg="white",
                  font=("Helvetica", 9, "bold"), relief="flat",
                  padx=10, pady=3, cursor="hand2").pack(side="left")

        # Auto-reapply when diet changes while results are showing
        self._diet_var.trace_add("write", self._on_filter_change)

    def _on_filter_change(self, *_) -> None:
        """Re-run search when diet filter changes (only if results are already showing)."""
        if not self._showing_discovery and not self._loading:
            self.after(150, lambda: self._do_search(0))

    def _on_time_change(self, *_) -> None:
        v = self._time_var.get()
        self._time_lbl.configure(text="Any" if v == 0 else f"{v} min")

    # ── Notebook ──────────────────────────────────────────────────────────

    def _build_notebook(self) -> None:
        self._nb = ttk.Notebook(self)
        self._nb.pack(fill="both", expand=True, padx=12, pady=(6, 0))
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]

        self._search_tab = tk.Frame(self._nb, bg=bg)
        self._nb.add(self._search_tab, text="  🔍 Search Results  ")
        self._build_search_tab()

        self._fav_tab = tk.Frame(self._nb, bg=bg)
        self._nb.add(self._fav_tab, text="  ❤ Favorites  ")
        self._build_fav_tab()

        self._hist_tab = tk.Frame(self._nb, bg=bg)
        self._nb.add(self._hist_tab, text="  🕐 History  ")
        self._build_hist_tab()

        self._nb.bind("<<NotebookTabChanged>>", self._on_tab_change)

    def _build_search_tab(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]
        container = tk.Frame(self._search_tab, bg=bg)
        container.pack(fill="both", expand=True)

        # ── Breadcrumb / back bar — always packed at TOP, hidden on home ──
        crumb_bg = "#FFF5EF" if not self._dark_mode else "#2A1F18"
        self._breadcrumb_bar = tk.Frame(container, bg=crumb_bg,
                                         padx=14, pady=8)
        self._breadcrumb_bar.pack(fill="x")   # top slot — never changes order
        self._breadcrumb_bar.pack_forget()     # hidden until first search

        # Row 1: back button
        self._back_btn = tk.Button(
            self._breadcrumb_bar, text="← Home",
            command=self._go_home,
            bg=COLOURS["accent"], fg="white",
            font=("Helvetica", 9, "bold"), relief="flat",
            padx=12, pady=4, cursor="hand2",
            activebackground=COLOURS["accent_dark"],
            activeforeground="white")
        self._back_btn.pack(anchor="w")

        # Row 2: query info
        self._crumb_query = tk.Label(self._breadcrumb_bar, text="",
                                      bg=crumb_bg,
                                      fg=COLOURS["text_dark"] if self._dark_mode
                                         else COLOURS["text_light"],
                                      font=("Helvetica", 10, "bold"),
                                      anchor="w")
        self._crumb_query.pack(anchor="w", pady=(6, 1))

        # Row 3: active filters line
        self._crumb_filters = tk.Label(self._breadcrumb_bar, text="",
                                        bg=crumb_bg,
                                        fg=COLOURS["muted"],
                                        font=("Helvetica", 8),
                                        anchor="w")
        self._crumb_filters.pack(anchor="w")

        # ── Canvas row below breadcrumb ────────────────────────────────────
        canvas_row = tk.Frame(container, bg=bg)
        canvas_row.pack(fill="both", expand=True)

        self._canvas = tk.Canvas(canvas_row, highlightthickness=0, bg=bg)
        v_scroll = ttk.Scrollbar(canvas_row, orient="vertical",
                                  command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=v_scroll.set)
        v_scroll.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        self._cards_frame = tk.Frame(self._canvas, bg=bg)
        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self._cards_frame, anchor="nw")
        self._cards_frame.bind("<Configure>", self._on_cards_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)

        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self._canvas.bind_all("<Button-4>",   self._on_mousewheel)
        self._canvas.bind_all("<Button-5>",   self._on_mousewheel)

        self._build_pagination_bar()
        self._show_discovery()

    # ── Discovery Home Screen (Horizontal Trending + Recommended rows, Category grid, Surprise Me) ──

    def _show_discovery(self) -> None:
        self._showing_discovery = True
        try:
            self._breadcrumb_bar.pack_forget()
        except AttributeError:
            pass
        for w in self._cards_frame.winfo_children():
            w.destroy()
        self._card_img_refs.clear()
        if hasattr(self, "_ticker_after_id") and self._ticker_after_id:
            try:
                self.after_cancel(self._ticker_after_id)
            except Exception:
                pass

        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]
        self._cards_frame.configure(bg=bg)
        self._canvas.configure(bg=bg)

        # ── Trending Now (horizontal cards) ────────────────────────────────
        trend_sec = tk.Frame(self._cards_frame, bg=bg)
        trend_sec.pack(fill="x", padx=20, pady=(12, 8))
        tk.Label(trend_sec, text="🔥  Trending Now",
                 font=("Helvetica", 12, "bold"), bg=bg,
                 fg=COLOURS["accent"]).pack(anchor="w")
        self._trend_row = tk.Frame(trend_sec, bg=bg)
        self._trend_row.pack(fill="x", pady=(6, 0))
        # skeletons
        for _ in range(4):
            sk = tk.Frame(self._trend_row, bg="#E8E2DA" if not self._dark_mode else "#2A2A2A",
                          width=195, height=130)
            sk.pack_propagate(False)
            sk.pack(side="left", padx=(0, 10))
            tk.Label(sk, text="⏳", font=("Helvetica", 18),
                     bg="#E8E2DA" if not self._dark_mode else "#2A2A2A").place(relx=.5, rely=.5, anchor="center")

        # ── Recommended for You (horizontal cards) ─────────────────────────
        rec_sec = tk.Frame(self._cards_frame, bg=bg)
        rec_sec.pack(fill="x", padx=20, pady=(20, 8))
        tk.Label(rec_sec, text="✨  Recommended for You",
                 font=("Helvetica", 12, "bold"), bg=bg,
                 fg=COLOURS["accent"]).pack(anchor="w")
        self._rec_row = tk.Frame(rec_sec, bg=bg)
        self._rec_row.pack(fill="x", pady=(6, 0))
        for _ in range(4):
            sk = tk.Frame(self._rec_row, bg="#E8E2DA" if not self._dark_mode else "#2A2A2A",
                          width=195, height=130)
            sk.pack_propagate(False)
            sk.pack(side="left", padx=(0, 10))
            tk.Label(sk, text="⏳", font=("Helvetica", 18),
                     bg="#E8E2DA" if not self._dark_mode else "#2A2A2A").place(relx=.5, rely=.5, anchor="center")

        # ── Browse by Category (grid) ─────────────────────────────────────
        self._build_discovery_cat_header()
        self._build_discovery_cat_grid()

        # ── Surprise Me button ────────────────────────────────────────────
        self._build_discovery_surprise()

        # Bottom padding
        tk.Frame(self._cards_frame, bg=bg, height=20).pack()

        # Fetch real data in background
        threading.Thread(target=self._fetch_trending_and_recs, daemon=True).start()

    def _build_discovery_cat_header(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]
        hf = tk.Frame(self._cards_frame, bg=bg)
        hf.pack(fill="x", padx=20, pady=(16, 8))
        tk.Label(hf, text="🗂  Browse by Category",
                 font=("Georgia", 14, "bold"), bg=bg,
                 fg=COLOURS["accent"]).pack(side="left")
        tk.Label(hf, text="What are you craving today?",
                 font=("Helvetica", 9), bg=bg,
                 fg=COLOURS["muted"]).pack(side="left", padx=10)

    def _build_discovery_cat_grid(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]
        card_bg = COLOURS["card_dark"] if self._dark_mode else COLOURS["card_light"]
        fg = COLOURS["text_dark"] if self._dark_mode else COLOURS["text_light"]
        outer = tk.Frame(self._cards_frame, bg=bg)
        outer.pack(fill="x", padx=20)
        COLS = 3
        for c in range(COLS):
            outer.columnconfigure(c, weight=1)

        for idx, (label, emoji, query, _, _) in enumerate(DISCOVERY_CATEGORIES):
            r, c = divmod(idx, COLS)
            shadow = tk.Frame(outer, bg="#BBADA0" if not self._dark_mode else "#111",
                               padx=1, pady=1)
            shadow.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")

            inner = tk.Frame(shadow, bg=card_bg, pady=14, padx=8, cursor="hand2")
            inner.pack(fill="both", expand=True)

            emo_lbl  = tk.Label(inner, text=emoji, font=("Helvetica", 20), bg=card_bg)
            name_lbl = tk.Label(inner, text=label, font=("Helvetica", 9, "bold"),
                                bg=card_bg, fg=fg)
            emo_lbl.pack()
            name_lbl.pack(pady=(3, 0))

            def _enter(e, f=inner, el=emo_lbl, nl=name_lbl):
                f.configure(bg=COLOURS["accent"])
                el.configure(bg=COLOURS["accent"])
                nl.configure(bg=COLOURS["accent"], fg="white")

            def _leave(e, f=inner, el=emo_lbl, nl=name_lbl, cb=card_bg, cf=fg):
                f.configure(bg=cb)
                el.configure(bg=cb)
                nl.configure(bg=cb, fg=cf)

            def _click(e=None, q=query):
                self._search_var.set(q)
                self._do_search()

            for widget in [inner, emo_lbl, name_lbl]:
                widget.bind("<Enter>",    _enter)
                widget.bind("<Leave>",    _leave)
                widget.bind("<Button-1>", _click)

    def _build_discovery_surprise(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]
        frame = tk.Frame(self._cards_frame, bg=bg, pady=16)
        frame.pack(fill="x", padx=20, pady=(16, 0))
        tk.Label(frame, text="🎲  Feeling indecisive? Let the chef decide.",
                 font=("Helvetica", 11, "bold"), bg=bg,
                 fg=COLOURS["accent"]).pack(side="left", padx=20)
        tk.Label(frame, text="We'll pick a random recipe for you",
                 font=("Helvetica", 8), bg=bg,
                 fg=COLOURS["muted"]).pack(side="left")
        btn = tk.Button(frame, text="Surprise me  →",
                        command=self._surprise_me,
                        bg=COLOURS["accent"], fg="white",
                        font=("Helvetica", 10, "bold"), relief="flat",
                        padx=18, pady=8, cursor="hand2",
                        activebackground=COLOURS["accent_dark"],
                        activeforeground="white")
        btn.pack(side="right", padx=20)

    def _fetch_trending_and_recs(self) -> None:
        """Fetch trending (random) and recommended (quick & easy) in background."""
        import api as _api
        try:
            trending_raw = _api.get_random_recipes(number=5, tags="")
            self.after(0, self._render_trending, trending_raw, self._trend_row)
        except Exception as e:
            logger.warning("Could not load trending: %s", e)
            self.after(0, self._trending_error, self._trend_row)

        try:
            rec_raw = _api.search_recipes("easy dinner", diet="", max_time=30, offset=0)
            self.after(0, self._render_trending, rec_raw, self._rec_row)
        except Exception as e:
            logger.warning("Could not load recommended: %s", e)
            self.after(0, self._trending_error, self._rec_row)

    def _trending_error(self, row_frame: tk.Frame) -> None:
        for w in row_frame.winfo_children():
            w.destroy()
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]
        tk.Label(row_frame, text="Could not load — check your API key or connection.",
                 font=("Helvetica", 9), bg=bg,
                 fg=COLOURS["muted"]).pack(anchor="w")

    def _render_trending(self, raw: dict, row_frame: tk.Frame) -> None:
        """Render a horizontal strip of mini recipe cards into row_frame."""
        import data as data_mod
        for w in row_frame.winfo_children():
            w.destroy()

        df = data_mod.parse_results(raw)
        if df.empty:
            self._trending_error(row_frame)
            return

        card = COLOURS["card_dark"] if self._dark_mode else COLOURS["card_light"]
        fg   = COLOURS["text_dark"] if self._dark_mode else COLOURS["text_light"]
        shadow_col = "#BBADA0" if not self._dark_mode else "#111111"

        CARD_W    = 195
        CARD_H    = 130
        IMG_H     = 75

        for _, row in df.head(5).iterrows():
            outer = tk.Frame(row_frame, bg=shadow_col,
                             width=CARD_W + 2, height=CARD_H + 2)
            outer.pack_propagate(False)
            outer.pack(side="left", padx=(0, 10))

            mini = tk.Frame(outer, bg=card, cursor="hand2",
                            width=CARD_W, height=CARD_H)
            mini.pack_propagate(False)
            mini.pack(padx=1, pady=1)

            ph = _make_placeholder(CARD_W, IMG_H, self._dark_mode)
            img_lbl = tk.Label(mini,
                               image=ph if ph else "",
                               text="" if ph else "🍽",
                               font=("Helvetica", 20),
                               bg="#D8D0C8", relief="flat",
                               width=CARD_W, height=IMG_H)
            img_lbl.place(x=0, y=0, width=CARD_W, height=IMG_H)

            holder = [ph]
            self._card_img_refs.append(holder)

            url = str(row.get("imageUrl", ""))
            if url:
                def _load(u=url, lbl=img_lbl, h=holder,
                          iw=CARD_W, ih=IMG_H):
                    pil_img = _fetch_image(u, iw, ih)
                    if pil_img:
                        h[0] = pil_img
                        try:
                            lbl.after(0, lambda i=pil_img, l=lbl:
                                      l.configure(image=i, text=""))
                        except Exception:
                            pass
                threading.Thread(target=_load, daemon=True).start()

            title_text = truncate(row["title"], 26)
            title_lbl = tk.Label(mini, text=title_text,
                                 font=("Helvetica", 8, "bold"),
                                 bg=card, fg=fg,
                                 wraplength=CARD_W - 12,
                                 justify="left", anchor="w",
                                 padx=6, pady=0)
            title_lbl.place(x=0, y=IMG_H + 4, width=CARD_W)

            cal_text = (f"  🔥 {row['calories']:.0f}"
                        if row["calories"] > 0 else "")
            meta_lbl = tk.Label(mini,
                                text=f"⏱ {row['readyInMinutes']}m{cal_text}",
                                font=("Helvetica", 7), bg=card,
                                fg=COLOURS["muted"],
                                anchor="w", padx=6)
            meta_lbl.place(x=0, y=CARD_H - 22, width=CARD_W)

            state = {"inside": False}
            all_bg_widgets = [mini, title_lbl, meta_lbl]

            def _apply_hover(on, ws=all_bg_widgets,
                             tl=title_lbl, ml=meta_lbl,
                             cb=card, cf=fg):
                bg = COLOURS["accent"] if on else cb
                tfg = "white"          if on else cf
                mfg = "white"          if on else COLOURS["muted"]
                for w in ws:
                    try:
                        w.configure(bg=bg)
                    except Exception:
                        pass
                tl.configure(fg=tfg)
                ml.configure(fg=mfg)

            def _on_enter(e, s=state, ah=_apply_hover):
                if not s["inside"]:
                    s["inside"] = True
                    ah(True)

            def _on_leave(e, s=state, ah=_apply_hover, f=mini):
                def _check(s=s, ah=ah, f=f):
                    try:
                        px, py = f.winfo_pointerxy()
                        rx = f.winfo_rootx()
                        ry = f.winfo_rooty()
                        rw = f.winfo_width()
                        rh = f.winfo_height()
                        inside = (rx <= px <= rx + rw and
                                  ry <= py <= ry + rh)
                    except Exception:
                        inside = False
                    if not inside and s["inside"]:
                        s["inside"] = False
                        ah(False)
                f.after(20, _check)

            def _open(e=None, r=row):
                self._open_detail(r)

            for widget in [mini, img_lbl, title_lbl, meta_lbl]:
                widget.bind("<Button-1>", _open)
                widget.bind("<Enter>",    _on_enter)
                widget.bind("<Leave>",    _on_leave)

    def _surprise_me(self) -> None:
        """Open a random recipe detail directly."""
        import api as _api
        self._set_status("Finding a surprise recipe…")
        def _bg():
            try:
                raw = _api.get_random_recipes(number=1, tags="")
                recipes = raw.get("results", [])
                if recipes:
                    r = recipes[0]
                    row = pd.Series({
                        "id":             r.get("id", 0),
                        "title":          r.get("title", ""),
                        "readyInMinutes": r.get("readyInMinutes", 0),
                        "calories":       0.0,
                        "protein":        0.0,
                        "fat":            0.0,
                        "carbs":          0.0,
                        "imageUrl":       r.get("image", ""),
                    })
                    self.after(0, self._open_detail, row)
                    self.after(0, self._set_status, "Ready")
            except Exception as exc:
                self.after(0, self._set_status, f"Surprise failed: {exc}")
        threading.Thread(target=_bg, daemon=True).start()

    def _build_pagination_bar(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else "#F0EBE3"
        pbar = tk.Frame(self._search_tab, bg=bg, pady=6)
        pbar.pack(fill="x", side="bottom")

        btn = dict(relief="flat", padx=14, pady=4, cursor="hand2",
                   font=("Helvetica", 10, "bold"),
                   bg=COLOURS["accent"], fg="white",
                   activebackground=COLOURS["accent_dark"], activeforeground="white")

        self._prev_btn = tk.Button(pbar, text="◀  Prev", command=self._prev_page, **btn)
        self._prev_btn.pack(side="left", padx=(16, 4))

        self._page_lbl = tk.Label(pbar, text="", bg=bg,
                                   fg="#555" if not self._dark_mode else COLOURS["text_dark"],
                                   font=("Helvetica", 10))
        self._page_lbl.pack(side="left", padx=10)

        self._next_btn = tk.Button(pbar, text="Next  ▶", command=self._next_page, **btn)
        self._next_btn.pack(side="left", padx=4)

        self._prev_btn.configure(state="disabled")
        self._next_btn.configure(state="disabled")

    # ── Favorites tab ─────────────────────────────────────────────────────

    def _build_fav_tab(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else COLOURS["bg_light"]
        header = tk.Frame(self._fav_tab, bg=COLOURS["accent"], pady=10)
        header.pack(fill="x")
        tk.Label(header, text="❤  Your Saved Recipes",
                 font=("Georgia", 12, "bold"), bg=COLOURS["accent"],
                 fg="white").pack(anchor="w", padx=16)
        tk.Label(header, text="Available offline  ·  double-click to open",
                 font=("Helvetica", 8), bg=COLOURS["accent"],
                 fg="#FFD9BF").pack(anchor="w", padx=18)

        frame = tk.Frame(self._fav_tab, bg=bg)
        frame.pack(fill="both", expand=True, padx=12, pady=8)
        self._fav_listbox = tk.Listbox(
            frame, font=("Helvetica", 11),
            bg=COLOURS["card_dark"] if self._dark_mode else COLOURS["card_light"],
            fg=COLOURS["text_dark"] if self._dark_mode else COLOURS["text_light"],
            selectbackground=COLOURS["accent"], selectforeground="white",
            relief="flat", bd=0, activestyle="none", cursor="hand2")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self._fav_listbox.yview)
        self._fav_listbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._fav_listbox.pack(fill="both", expand=True)
        self._fav_listbox.bind("<Double-Button-1>", self._open_fav_detail)
        self._fav_data: list = []

    # ── History tab ───────────────────────────────────────────────────────

    def _build_hist_tab(self) -> None:
        bg   = COLOURS["bg_dark"]   if self._dark_mode else COLOURS["bg_light"]
        card = COLOURS["card_dark"] if self._dark_mode else COLOURS["card_light"]
        fg   = COLOURS["text_dark"] if self._dark_mode else COLOURS["text_light"]

        header = tk.Frame(self._hist_tab, bg="#4A3728", pady=10)
        header.pack(fill="x")
        tk.Label(header, text="🕐  Search History",
                 font=("Georgia", 12, "bold"), bg="#4A3728",
                 fg="white").pack(anchor="w", padx=16)
        tk.Label(header, text="Click any entry to search again",
                 font=("Helvetica", 8), bg="#4A3728",
                 fg="#D4B89A").pack(anchor="w", padx=18)

        ctrl_row = tk.Frame(self._hist_tab, bg=bg, pady=6)
        ctrl_row.pack(fill="x", padx=12)
        tk.Button(ctrl_row, text="🗑  Clear History",
                  command=self._clear_history,
                  bg=COLOURS["error"], fg="white",
                  font=("Helvetica", 9, "bold"), relief="flat",
                  padx=12, pady=4, cursor="hand2").pack(side="right")

        frame = tk.Frame(self._hist_tab, bg=bg)
        frame.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        self._hist_listbox = tk.Listbox(
            frame, font=("Helvetica", 11),
            bg=card, fg=fg,
            selectbackground=COLOURS["accent"], selectforeground="white",
            relief="flat", bd=0, activestyle="none", cursor="hand2")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self._hist_listbox.yview)
        self._hist_listbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._hist_listbox.pack(fill="both", expand=True)
        self._hist_listbox.bind("<Double-Button-1>", self._rerun_history)
        self._hist_listbox.bind("<Return>",          self._rerun_history)

    def _refresh_history(self) -> None:
        self._hist_listbox.delete(0, "end")
        if not self._recent_searches:
            self._hist_listbox.insert("end", "  No searches yet.")
            return
        for i, q in enumerate(self._recent_searches, 1):
            self._hist_listbox.insert("end", f"  🔍  {q}")

    def _rerun_history(self, event=None) -> None:
        idx = self._hist_listbox.curselection()
        if not idx or idx[0] >= len(self._recent_searches):
            return
        query = self._recent_searches[idx[0]]
        self._search_var.set(query)
        self._nb.select(0)          # switch back to Search Results tab
        self._do_search()

    def _clear_history(self) -> None:
        self._recent_searches.clear()
        _save_history([])
        self._refresh_history()
        # Rebuild recent dropdown
        menu = self._recent_menu["menu"]
        menu.delete(0, "end")
        self._set_status("Search history cleared.")

    def _build_status_bar(self) -> None:
        bg = COLOURS["bg_dark"] if self._dark_mode else "#EDE9E3"
        bar = tk.Frame(self, bg=bg, pady=4)
        bar.pack(fill="x", side="bottom")
        self._status_lbl = tk.Label(bar, text="Ready", bg=bg,
                                     fg=COLOURS["muted"], font=("Helvetica", 9),
                                     anchor="w")
        self._status_lbl.pack(side="left", padx=14)
        self._spinner_lbl = tk.Label(bar, text="", bg=bg,
                                      fg=COLOURS["accent"], font=("Helvetica", 9, "bold"))
        self._spinner_lbl.pack(side="right", padx=14)
        self._error_lbl = tk.Label(bar, text="", bg=COLOURS["error"],
                                    fg="white", font=("Helvetica", 9, "bold"),
                                    padx=10, pady=3)

    def _set_status(self, msg: str) -> None:
        self._status_lbl.configure(text=msg)

    def _show_error(self, msg: str) -> None:
        self._error_lbl.configure(text=f"⚠  {msg}")
        self._error_lbl.pack(fill="x")
        self.after(ERROR_BANNER_DELAY, self._clear_error)
        logger.warning("Error banner: %s", msg)

    def _clear_error(self) -> None:
        self._error_lbl.pack_forget()

    def _start_spinner(self) -> None:
        self._loading = True
        self._spinner_lbl.configure(text="⏳  Loading…")

    def _stop_spinner(self) -> None:
        self._loading = False
        self._spinner_lbl.configure(text="")

    # ── Scroll ────────────────────────────────────────────────────────────

    def _on_cards_configure(self, event) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_configure(self, event) -> None:
        self._canvas.itemconfig(self._canvas_window, width=event.width)

    def _on_mousewheel(self, event) -> None:
        try:
            focused = self.focus_get()
            if isinstance(focused, tk.Text):
                return
        except Exception:
            pass
        if event.num == 4:
            self._canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            self._canvas.yview_scroll(1, "units")
        else:
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # ── Search ────────────────────────────────────────────────────────────

    def _do_search(self, page: int = 0) -> None:
        query = self._search_var.get().strip()
        if not query:
            self._show_error("Please enter ingredients or a recipe name.")
            return
        if self._loading:
            return

        diet     = self._diet_var.get()
        max_time = int(self._time_var.get())
        offset   = page * RESULTS_PER_PAGE

        self._current_page      = page
        self._showing_discovery = False
        self._breadcrumb_bar.pack(fill="x")
        self._crumb_query.configure(text=f'Results for  "{query}"')
        filter_parts = []
        if diet and diet != "All":
            filter_parts.append(f"Diet: {diet}")
        if max_time > 0:
            filter_parts.append(f"Max time: {max_time} min")
        self._crumb_filters.configure(
            text="  ·  ".join(filter_parts) if filter_parts else "No filters active")
        self._start_spinner()
        self._set_status(f"Searching for \"{query}\"…")
        self._update_recent(query)
        logger.info("User search: query='%s' diet=%s max_time=%s page=%s",
                    query, diet, max_time, page)

        api.fetch_search_async(
            root=self, query=query,
            diet=diet if diet != "All" else "",
            max_time=max_time, offset=offset,
            on_success=self._on_search_success,
            on_error=self._on_search_error,
        )

    def _on_search_success(self, raw: dict) -> None:
        self._stop_spinner()
        self._total_results = raw.get("totalResults", 0)
        df = data_mod.parse_results(raw)
        df = data_mod.sort_dataframe(df, self._sort_var.get())
        self._current_df = df

        if df.empty:
            msg = "No recipes matched. Try broader terms."
            self._set_status(msg)
            self._show_error(msg)
            self._clear_cards()
            return

        total_pages = max(1, -(-self._total_results // RESULTS_PER_PAGE))
        self._set_status(f"{self._total_results} results  ·  Page "
                         f"{self._current_page + 1} of {total_pages}")
        self._page_lbl.configure(text=f"Page {self._current_page + 1} of {total_pages}")
        self._prev_btn.configure(
            state="normal" if self._current_page > 0 else "disabled")
        self._next_btn.configure(
            state="normal" if (self._current_page + 1) < total_pages else "disabled")
        self._render_cards(df)

    def _on_search_error(self, msg: str) -> None:
        self._stop_spinner()
        self._show_error(msg)
        self._set_status(msg)
        if "No internet" in msg:
            favs = data_mod.load_favorites()
            if favs:
                self._set_status("Offline — showing favorites as fallback.")
                self._nb.select(1)

    # ── Cards ─────────────────────────────────────────────────────────────

    def _clear_cards(self) -> None:
        for w in self._cards_frame.winfo_children():
            w.destroy()
        self._card_img_refs.clear()

    def _render_cards(self, df: pd.DataFrame) -> None:
        self._clear_cards()
        bg   = COLOURS["bg_dark"]   if self._dark_mode else COLOURS["bg_light"]
        card = COLOURS["card_dark"] if self._dark_mode else COLOURS["card_light"]
        fg   = COLOURS["text_dark"] if self._dark_mode else COLOURS["text_light"]
        for _, row in df.iterrows():
            self._create_card(row, card, fg, bg)
        self.after(80, lambda: self._canvas.yview_moveto(0))

    def _create_card(self, row: pd.Series, card_bg: str, fg: str, outer_bg: str) -> None:
        shadow = tk.Frame(self._cards_frame,
                          bg="#BBADA0" if not self._dark_mode else "#111111")
        shadow.pack(fill="x", padx=12, pady=(4, 0))

        frame = tk.Frame(shadow, bg=card_bg, padx=0, pady=0, relief="flat", bd=0)
        frame.pack(fill="x", padx=(0, 2), pady=(0, 2))

        img_panel = tk.Frame(frame, bg="#D8D0C8", width=CARD_IMG_W, height=CARD_IMG_H)
        img_panel.pack(side="left")
        img_panel.pack_propagate(False)

        ph = _make_placeholder(CARD_IMG_W, CARD_IMG_H, self._dark_mode)
        img_lbl = tk.Label(img_panel, bg="#D8D0C8",
                           image=ph if ph else "",
                           text="" if ph else "🍽", font=("Helvetica", 24))
        img_lbl.pack(fill="both", expand=True)

        holder = [ph]
        self._card_img_refs.append(holder)

        url = str(row.get("imageUrl", ""))
        if url:
            def _load(u=url, lbl=img_lbl, h=holder):
                img = _fetch_image(u, CARD_IMG_W, CARD_IMG_H)
                if img:
                    h[0] = img
                    try:
                        lbl.after(0, lambda: lbl.configure(image=img, text=""))
                    except Exception:
                        pass
            threading.Thread(target=_load, daemon=True).start()

        tp = tk.Frame(frame, bg=card_bg, padx=14, pady=10)
        tp.pack(side="left", fill="both", expand=True)

        tk.Label(tp, text=row["title"],
                 font=("Georgia", 12, "bold"), bg=card_bg, fg=fg,
                 anchor="w", wraplength=560, justify="left").pack(anchor="w")

        meta = tk.Frame(tp, bg=card_bg)
        meta.pack(anchor="w", pady=(5, 0))
        tk.Label(meta, text=f"⏱  {row['readyInMinutes']} min",
                 font=("Helvetica", 9), bg=card_bg,
                 fg=COLOURS["muted"]).pack(side="left")
        cal_bg = "#FFF0E6" if not self._dark_mode else "#3A2A20"
        tk.Label(meta, text=f"🔥  {row['calories']:.0f} kcal",
                 font=("Helvetica", 9, "bold"),
                 bg=cal_bg, fg=COLOURS["accent"],
                 padx=6, pady=1).pack(side="left", padx=8)

        if row["protein"] > 0 or row["fat"] > 0 or row["carbs"] > 0:
            macros = tk.Frame(tp, bg=card_bg)
            macros.pack(anchor="w", pady=(4, 0))
            for lbl, val, col in [
                ("P", row["protein"], "#2E9E6B"),
                ("F", row["fat"],     "#B7950B"),
                ("C", row["carbs"],   "#1A6BB7"),
            ]:
                pb = "#F0F0F0" if not self._dark_mode else "#333333"
                tk.Label(macros, text=f"{lbl} {val:.0f}g",
                         font=("Helvetica", 8, "bold"),
                         bg=pb, fg=col, padx=5, pady=1).pack(side="left", padx=(0, 4))

        tk.Button(tp, text="View Recipe  →",
                  command=lambda r=row: self._open_detail(r),
                  bg=COLOURS["accent"], fg="white",
                  font=("Helvetica", 9, "bold"),
                  relief="flat", padx=14, pady=5, cursor="hand2",
                  activebackground=COLOURS["accent_dark"],
                  activeforeground="white").pack(anchor="e", pady=(6, 0))

    # ── Detail ────────────────────────────────────────────────────────────

    def _open_detail(self, row: pd.Series) -> None:
        logger.info("Opening detail: %s", row["title"])
        win = RecipeDetailWindow(self, row, dark_mode=self._dark_mode)
        win.grab_set()

    # ── Favorites ─────────────────────────────────────────────────────────

    def _on_tab_change(self, event) -> None:
        idx = self._nb.index(self._nb.select())
        if idx == 1:
            self._refresh_favorites()
        elif idx == 2:
            self._refresh_history()

    def _refresh_favorites(self) -> None:
        self._fav_data = data_mod.load_favorites()
        self._fav_listbox.delete(0, "end")
        for fav in self._fav_data:
            title = fav.get("title", "Unknown")
            cal   = fav.get("nutrition", {}).get("calories", 0)
            self._fav_listbox.insert("end", f"  🍽  {title}   ·   {cal:.0f} kcal")
        if not self._fav_data:
            self._fav_listbox.insert("end", "  No favorites saved yet.")

    def _open_fav_detail(self, event) -> None:
        idx = self._fav_listbox.curselection()
        if not idx or idx[0] >= len(self._fav_data):
            return
        detail = self._fav_data[idx[0]]
        row = pd.Series({
            "id":             0,
            "title":          detail.get("title", ""),
            "readyInMinutes": detail.get("readyInMinutes", 0),
            "calories":       detail.get("nutrition", {}).get("calories", 0),
            "imageUrl":       detail.get("image", ""),
        })
        win = RecipeDetailWindow(self, row, dark_mode=self._dark_mode)
        win._detail = detail
        win._populate_tabs()
        win._render_stats({})
        win._render_badges({})
        win._render_chart()
        img_url = detail.get("image", "")
        if img_url:
            def _bg():
                img = _fetch_image(img_url, DETAIL_IMG_W, DETAIL_IMG_H)
                if img:
                    win.after(0, win._set_image, img)
            threading.Thread(target=_bg, daemon=True).start()
        win.grab_set()

    # ── Pagination ────────────────────────────────────────────────────────

    def _next_page(self) -> None:
        self._do_search(self._current_page + 1)

    def _prev_page(self) -> None:
        if self._current_page > 0:
            self._do_search(self._current_page - 1)

    # ── Sort ──────────────────────────────────────────────────────────────

    def _re_sort(self) -> None:
        if self._current_df.empty:
            return
        df = data_mod.sort_dataframe(self._current_df, self._sort_var.get())
        self._render_cards(df)

    def _go_home(self) -> None:
        self._search_var.set("")
        self._current_df    = pd.DataFrame()
        self._total_results = 0
        self._current_page  = 0
        self._prev_btn.configure(state="disabled")
        self._next_btn.configure(state="disabled")
        self._page_lbl.configure(text="")
        self._set_status("Ready")
        self._show_discovery()

    # ── Recent ────────────────────────────────────────────────────────────

    def _update_recent(self, query: str) -> None:
        if query in self._recent_searches:
            self._recent_searches.remove(query)
        self._recent_searches.insert(0, query)
        self._recent_searches = self._recent_searches[:MAX_RECENT_SEARCHES]
        _save_history(self._recent_searches)
        menu = self._recent_menu["menu"]
        menu.delete(0, "end")
        for q in self._recent_searches:
            menu.add_command(label=q, command=lambda v=q: self._pick_recent(v))

    def _pick_recent(self, value: str) -> None:
        self._search_var.set(value)
        self._recent_var.set("⏱ Recent")
        self._do_search()

    # ── Reset ─────────────────────────────────────────────────────────────

    def _reset(self) -> None:
        self._search_var.set("")
        self._diet_var.set("All")
        self._time_var.set(0)
        self._sort_var.set("Popularity")
        self._current_df    = pd.DataFrame()
        self._total_results = 0
        self._current_page  = 0
        self._prev_btn.configure(state="disabled")
        self._next_btn.configure(state="disabled")
        self._page_lbl.configure(text="")
        self._set_status("Ready")
        self._show_discovery()
        logger.info("App reset")