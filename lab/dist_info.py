"""Distribution mode helpers (safe to import everywhere, tkinter-free)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IS_PUBLIC_BUILD = (ROOT / "DIST_BUILD").exists()
