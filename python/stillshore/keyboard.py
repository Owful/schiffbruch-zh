"""Focused Windows key polling supplements SDL events for short key presses."""
import ctypes


class WindowsKeys:
    def __init__(self, window, mapping):
        self.window = window
        self.mapping = mapping
        self.held = set()
        self.active = False
        self.api = ctypes.windll.user32
        self.api.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self.api.GetAsyncKeyState.restype = ctypes.c_short
        self.api.GetForegroundWindow.restype = ctypes.c_void_p

    def poll(self):
        if self.api.GetForegroundWindow() != self.window:
            self.held.clear()
            self.active = False
            return set(), set()
        values = {key: self.api.GetAsyncKeyState(code) for key, code in self.mapping.items()}
        held = {key for key, value in values.items() if value & 0x8000}
        pressed = (held - self.held) | ({key for key, value in values.items() if value & 1} if self.active else set())
        self.held = held
        self.active = True
        return pressed, held
