"""Start the Python game with optional workspace dependencies."""
from pathlib import Path
import sys

if not getattr(sys, "frozen", False):
    root = Path(__file__).resolve().parents[3]
    local = root / ".tools" / "python-libs"
    if local.exists():
        sys.path.insert(0, str(local))
if __name__ == "__main__":
    try:
        from stillshore.app import main
        main()
    except Exception:
        import traceback
        report = Path(sys.executable).with_name("crash.log") if getattr(sys, "frozen", False) else Path(__file__).with_name("crash.log")
        report.write_text(traceback.format_exc(), encoding="utf-8")
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "启动遇到问题，详情已保存到 python/crash.log。", "余岸 Python 版", 16)
        else:
            traceback.print_exc()
        raise SystemExit(1)
