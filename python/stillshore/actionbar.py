"""Fade unavailable actions before packing the remaining buttons."""
from dataclasses import dataclass


@dataclass
class Entry:
    key: str
    x: float
    opacity: float = 0
    enabled: bool = False


class ActionBar:
    def __init__(self):
        self.entries = []

    def update(self, wanted, dt):
        wanted = list(dict.fromkeys(wanted))
        outgoing = [entry for entry in self.entries if entry.key not in wanted]
        for entry in outgoing:
            entry.opacity = max(0, entry.opacity - dt * 6)
            entry.enabled = False
        self.entries = [entry for entry in self.entries if entry.opacity > 0 or entry.key in wanted]
        if outgoing:
            return self.entries
        existing = {entry.key: entry for entry in self.entries}
        self.entries = [existing.get(key, Entry(key, 18 + index * 145)) for index, key in enumerate(wanted)]
        for index, entry in enumerate(self.entries):
            goal = 18 + index * 145
            step = dt * 1100
            entry.x += max(-step, min(step, goal - entry.x))
            settled = abs(goal - entry.x) < .5
            if settled:
                entry.opacity = min(1, entry.opacity + dt * 6)
            entry.enabled = settled and entry.opacity >= .99
        return self.entries
