"""Luz "no ar": descobre se algum programa está usando o microfone e avisa na tela."""
import ctypes
import re
import tkinter as tk
import winreg
from ctypes import wintypes

from .dropdown import COLORS
from .toast import NO_ACTIVATE, user32

STORE = (r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager"
         r"\ConsentStore\microphone")
CLICK_THROUGH = 0x20 | 0x80000  # TRANSPARENT e LAYERED: não atrapalha o clique
OPACITY = 235
RED, GREY = "#e5484d", "#8a8a8a"


def app_name(key: str) -> str:
    """'C:#...#Zoom.exe' ou 'Microsoft.WindowsCamera_8wek...' -> nome curto."""
    if "#" in key:
        return re.sub(r"\.exe$", "", key.rsplit("#", 1)[-1], flags=re.IGNORECASE)
    return key.split("_")[0].rsplit(".", 1)[-1]


def is_active(started: int, stopped: int) -> bool:
    return bool(started) and not stopped


def _children(key):
    index = 0
    while True:
        try:
            yield winreg.EnumKey(key, index)
        except OSError:
            return
        index += 1


def _value(key, name) -> int:
    try:
        return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return 0


def _scan(path: str) -> list[str]:
    found = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as root:
            for name in _children(root):
                if name == "NonPackaged":
                    found += _scan(f"{path}\\{name}")
                    continue
                with winreg.OpenKey(root, name) as item:
                    if is_active(_value(item, "LastUsedTimeStart"), _value(item, "LastUsedTimeStop")):
                        found.append(app_name(name))
    except OSError:
        pass
    return found


def mic_users() -> list[str]:
    """Programas com o microfone aberto agora, segundo o registro de privacidade do Windows."""
    return _scan(STORE)


class Light:
    """Selo fixo no alto da tela, por cima de tudo, sem tirar o foco."""

    def __init__(self, root, theme, scale):
        colors, self.scale, self.text = COLORS[theme], scale, None
        self.window = tk.Toplevel(root, bg=colors["border"])
        self.window.withdraw()
        self.window.overrideredirect(True)
        box = tk.Frame(self.window, bg=colors["bg"])
        box.pack(padx=1, pady=1)
        self.dot = tk.Label(box, text="●", bg=colors["bg"], font="SunValleyBodyStrongFont")
        self.dot.pack(side="left", padx=(round(10 * scale), 0), pady=round(6 * scale))
        self.label = tk.Label(box, bg=colors["bg"], fg=colors["text"], font="SunValleyBodyFont")
        self.label.pack(side="left", padx=(round(6 * scale), round(12 * scale)))
        self.window.update_idletasks()
        self.handle = user32.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        handle = wintypes.HWND(self.handle)
        style = user32.GetWindowLongW(handle, -20)
        user32.SetWindowLongW(handle, -20, style | NO_ACTIVATE | CLICK_THROUGH)
        user32.SetLayeredWindowAttributes(handle, 0, OPACITY, 2)

    def set(self, users: list[str], muted: bool) -> None:
        if not users:
            if self.text:
                self.text = None
                user32.ShowWindow(self.handle, 0)
            return
        text = ("Mudo" if muted else "No ar") + f" · {users[0][:24]}"
        if text == self.text:
            return
        self.text = text
        self.dot.config(fg=GREY if muted else RED)
        self.label.config(text=text)
        self.window.update_idletasks()
        width, height = self.window.winfo_reqwidth(), self.window.winfo_reqheight()
        x = user32.GetSystemMetrics(0) - width - round(16 * self.scale)
        y = round(16 * self.scale)
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        user32.ShowWindow(self.handle, 4)
        user32.SetWindowPos(self.handle, wintypes.HWND(-1), x, y, width, height, 0x10 | 0x40)
