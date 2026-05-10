"""
main.py — Entry point for Smart Recipe Finder with Nutrition Intelligence.

Usage:
    export SPOONACULAR_API_KEY=your_key_here
    python main.py
"""

import sys
from utils import get_logger

logger = get_logger()


def main() -> None:
    """Initialise and run the Tkinter application event loop."""
    logger.info("Starting Smart Recipe Finder")

    # Validate API key early — show a friendly dialog instead of a traceback
    try:
        from utils import get_api_key
        get_api_key()
    except EnvironmentError as exc:
        # Use tkinter messagebox even before the main window is shown
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "API Key Missing",
            str(exc) + "\n\nThe application will start in offline/favorites mode.",
        )
        root.destroy()
        # Continue anyway — offline mode uses favorites.json

    from gui import App
    app = App()
    app.mainloop()
    logger.info("Application closed")


if __name__ == "__main__":
    main()
