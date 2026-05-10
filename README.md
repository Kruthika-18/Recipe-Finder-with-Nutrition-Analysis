# Smart Recipe Finder with Nutrition Intelligence

A production-ready desktop application for searching recipes, analyzing nutrition data, applying dietary filters, and visualizing macro breakdowns — all powered by the **Spoonacular API** and built entirely with **Python + Tkinter**.

---

## Features

| Feature | Details |
|---|---|
| Recipe search | Ingredient/keyword search via Spoonacular `complexSearch` |
| Dietary filters | Vegetarian, Vegan, Gluten-Free, Dairy-Free |
| Max cook-time slider | Filters recipes by ready-in minutes |
| Sort | By Popularity, Calories, Cook Time, or Protein |
| Nutrition chart | Horizontal bar chart embedded in the detail popup |
| Macros display | Calories · Protein · Fat · Carbs per recipe card |
| Save to Favorites | Persisted in `favorites.json`; available offline |
| Offline mode | Falls back to favorites when the API is unreachable |
| Pagination | 12 results/page with Prev / Next and page indicator |
| Recent searches | Last 10 unique queries in a dropdown |
| Dark mode | One-click toggle between light and dark themes |
| Logging | Console + rotating log file (`recipe_finder.log`) |

---

## Project Structure

```
recipe_finder/
├── main.py            ← Entry point
├── gui.py             ← Tkinter App + RecipeDetailWindow
├── api.py             ← Spoonacular client, caching, threading
├── data.py            ← Pandas processing, favorites persistence
├── visualization.py   ← Matplotlib chart builders
├── utils.py           ← Logger, constants, helpers
├── favorites.json     ← Auto-created on first save
├── requirements.txt
└── README.md
```

---

## Prerequisites

- **Python 3.10 or newer**
- A free [Spoonacular API key](https://spoonacular.com/food-api) (150 requests/day on the free plan)

---

## Setup

### 1. Clone / download the project

```bash
git clone https://github.com/yourname/recipe-finder.git
cd recipe-finder/recipe_finder
```

### 2. Create and activate a virtual environment (recommended)

```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set your Spoonacular API key

**macOS / Linux (current session):**
```bash
export SPOONACULAR_API_KEY=your_key_here
```

**Windows (PowerShell):**
```powershell
$env:SPOONACULAR_API_KEY = "your_key_here"
```

**Permanent (recommended for macOS / Linux):**  
Add the `export` line to your `~/.bashrc`, `~/.zshrc`, or `~/.profile`.

---

## Running the App

```bash
python main.py
```

The GUI will open. If the API key is missing you'll see a warning dialog and the app will start in offline/favorites-only mode.

---

## Usage Guide

1. **Search** — Type ingredients or a recipe name and press Enter or click **🔍 Search**.
2. **Filter** — Choose a dietary restriction and/or drag the cook-time slider before searching.
3. **Sort** — Change the **Sort by** dropdown to re-order current results without a new API call.
4. **View a recipe** — Click **View Recipe →** on any card to open the detail popup with ingredients, step-by-step instructions, and a nutrition chart.
5. **Save** — Click **❤ Save to Favorites** in the detail popup. The recipe is written to `favorites.json`.
6. **Favorites tab** — Switch to the **❤ Favorites** tab to browse and re-open saved recipes offline.
7. **Pagination** — Use **◀ Prev** / **Next ▶** to navigate through more than 12 results.
8. **Recent searches** — Click the **Recent searches…** dropdown to repeat a past query instantly.
9. **Dark mode** — Click **🌙 Dark** in the top-right to toggle themes.

---

## Error Handling

| Condition | Message shown |
|---|---|
| Network timeout | "Request timed out. Check your connection." |
| No internet | "No internet. Showing cached results." (switches to Favorites tab) |
| Invalid / expired API key | "Invalid or quota-exceeded API key." |
| No matching recipes | "No recipes matched. Try broader terms." |

All errors appear in a **red status banner** at the bottom that auto-clears after 5 seconds.

---

## Logging

The app writes structured logs to:

- **Console** — INFO level and above
- **`recipe_finder.log`** — DEBUG level and above; rotates at 1 MB, keeps 3 backups

Log format: `YYYY-MM-DD HH:MM:SS | LEVEL | module | message`

---

## Packaging with PyInstaller

To distribute the app as a standalone executable:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed \
    --name "SmartRecipeFinder" \
    --add-data "favorites.json:." \
    main.py
```

The output will be in `dist/SmartRecipeFinder` (macOS/Linux) or `dist/SmartRecipeFinder.exe` (Windows).

> **Note:** Set the `SPOONACULAR_API_KEY` environment variable on the target machine before launching the packaged app.

---

## API Usage Notes

- The **free Spoonacular plan** allows **150 points/day**. Each `complexSearch` costs approximately 1–2 points; recipe information and nutrition widget each cost 1 point.
- Results are **cached for the duration of the session** so repeated identical searches don't consume quota.
- To increase quota, upgrade at [spoonacular.com/food-api/pricing](https://spoonacular.com/food-api/pricing).

---

## License

MIT — see `LICENSE` for details.
