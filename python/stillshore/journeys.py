"""Recovery copies live beside the player's current journey."""
from datetime import datetime
import json
from pathlib import Path
import shutil
import time
from . import seasons


def snapshot(path, *, archive=False):
    path = Path(path)
    if not path.is_file():
        return
    name = f"journey-backup-{time.time_ns()}.json" if archive else "journey-previous.json"
    destination = path.with_name(name)
    partial = destination.with_suffix(".tmp")
    shutil.copy2(path, partial)
    partial.replace(destination)


def backups(folder):
    folder = Path(folder)
    candidates = list(folder.glob("journey-backup-*.json"))
    previous = folder / "journey-previous.json"
    if previous.is_file():
        candidates.append(previous)
    return sorted(candidates, key=lambda path: path.stat().st_mtime_ns, reverse=True)


def describe(path, *, current=False):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        saved = datetime.fromtimestamp(path.stat().st_mtime).strftime("%m/%d  %H:%M")
        day, minute, seed = int(data["day"]), int(data["minute"]), int(data["seed"])
        start = data.get("start_season",seasons.SPRING)
        if type(start) is not int or start not in range(4):
            raise ValueError
        season = seasons.YEAR[seasons.index(day,start)]
        identity = f"{season.name}  第 {day} 天   {seasons.clock(minute)}    ·    岛屿 {seed:04d}"
        if current:
            return identity
        title = "上次保存" if path.name == "journey-previous.json" else "旅程备份"
        return f"{title}    {saved}     {identity}"
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return "无法读取这份旅程，请尝试其他备份"
