"""Atalhos globais que podem ser trocados com o programa aberto."""
import ctypes
import logging
import re
import threading
from ctypes import wintypes

MODIFIERS = {"ALT": 0x1, "CTRL": 0x2, "SHIFT": 0x4, "WIN": 0x8}
NOREPEAT, WM_HOTKEY, WM_QUIT = 0x4000, 0x0312, 0x0012
DEFAULTS = {"window": "Alt+Q", "mixer": "Alt+W", "toggle": "Ctrl+Alt+Shift+E",
            "next": "Ctrl+Alt+Shift+N", "mute": "Ctrl+Alt+Shift+M",
            "surround": "Ctrl+Alt+Shift+S"}
LABELS = {"window": "Abrir e esconder", "mixer": "Abrir o mixer", "toggle": "Ligar e desligar",
          "next": "Próximo modo", "mute": "Mutar o microfone",
          "surround": "Ligar o surround"}
log = logging.getLogger("Afina")


def parse(text: str) -> tuple[int, int]:
    """'Ctrl+Alt+M' -> (modificadores, código da tecla)."""
    *names, key = [part.strip().upper() for part in text.split("+")]
    if not names or any(n not in MODIFIERS for n in names) or names == ["SHIFT"]:
        raise ValueError("Use Ctrl, Alt ou Win mais uma tecla, como em Alt+Q.")
    modifiers = 0
    for name in names:
        modifiers |= MODIFIERS[name]
    if re.fullmatch(r"[A-Z0-9]", key):
        return modifiers, ord(key)
    if re.fullmatch(r"F([1-9]|1[0-2])", key):
        return modifiers, 0x6F + int(key[1:])
    raise ValueError("A tecla deve ser uma letra, um número ou F1 a F12.")


class Listener:
    def __init__(self):
        self.thread, self.thread_id = None, 0

    def start(self, bindings: dict) -> list[str]:
        """bindings: {texto do atalho: função}. Devolve os que não puderam ser registrados."""
        self.stop()
        ready, failed = threading.Event(), []

        def loop():
            user32 = ctypes.WinDLL("user32")
            message, actions = wintypes.MSG(), []
            user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # cria a fila da thread
            self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            for text, action in bindings.items():
                try:
                    modifiers, key = parse(text)
                except ValueError:
                    failed.append(text)
                    continue
                if user32.RegisterHotKey(None, len(actions), modifiers | NOREPEAT, key):
                    actions.append(action)
                else:
                    failed.append(text)
            ready.set()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_HOTKEY:
                    actions[message.wParam]()
            for number in range(len(actions)):
                user32.UnregisterHotKey(None, number)

        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()
        ready.wait(2)
        for text in failed:
            log.warning("Atalho %s não pôde ser registrado", text)
        return failed

    def stop(self) -> None:
        if self.thread:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            self.thread.join(2)
            self.thread = None
