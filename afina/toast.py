"""Aviso curto no canto da tela, sem tirar o foco do programa em uso."""
import ctypes
import tkinter as tk
from ctypes import wintypes

from .dropdown import COLORS, _work_area

SHOW_MS = 1600
NO_ACTIVATE = 0x08000000 | 0x80 | 0x8  # NOACTIVATE, TOOLWINDOW, TOPMOST
user32 = ctypes.WinDLL("user32")
user32.GetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]


class Toast:
    def __init__(self, root, theme, scale):
        colors, self.scale, self.pending = COLORS[theme], scale, None
        self.window = tk.Toplevel(root, bg=colors["border"])
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.label = tk.Label(self.window, bg=colors["bg"], fg=colors["text"],
                              font="SunValleyBodyStrongFont",
                              padx=round(20 * scale), pady=round(14 * scale))
        self.label.pack(padx=1, pady=1)
        self.window.update_idletasks()
        self.handle = user32.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        style = user32.GetWindowLongW(wintypes.HWND(self.handle), -20)
        user32.SetWindowLongW(wintypes.HWND(self.handle), -20, style | NO_ACTIVATE)

    def show(self, text):
        self.label.config(text=text)
        self.window.update_idletasks()
        width, height = self.window.winfo_reqwidth(), self.window.winfo_reqheight()
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        area, margin = _work_area(point.x, point.y), round(16 * self.scale)
        x, y = area.right - width - margin, area.bottom - height - margin
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        # SW_SHOWNOACTIVATE e SWP_NOACTIVATE: deiconify() roubaria o foco do jogo.
        user32.ShowWindow(self.handle, 4)
        user32.SetWindowPos(self.handle, wintypes.HWND(-1), x, y, width, height, 0x10 | 0x40)
        if self.pending:
            self.window.after_cancel(self.pending)
        self.pending = self.window.after(SHOW_MS, self.hide)

    def hide(self):
        self.pending = None
        user32.ShowWindow(self.handle, 0)
