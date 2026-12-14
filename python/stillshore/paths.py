"""Writable player files and read-only assets for source and frozen builds."""
from pathlib import Path
import sys

if getattr(sys, "frozen", False):
    ASSET_ROOT = Path(sys._MEIPASS) / "bin"
    SAVE_ROOT = Path(sys.executable).parent / "saves"
else:
    ASSET_ROOT = Path(__file__).resolve().parents[2] / "bin"
    SAVE_ROOT = Path(__file__).resolve().parents[1] / "saves"
