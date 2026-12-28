"""Lista de modos no estilo do Windows 11, com lixeira nos modos criados pelo usuário."""
import ctypes
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk

from . import profiles

TRASH, CHEVRON = "\uE74D", "\uE70D"
COLORS = {
    "dark": {"bg": "#2c2c2c", "hover": "#3a3a3a", "border": "#454545", "text": "#f5f5f5",
             "muted": "#a0a0a0", "accent": "#57c8ff", "danger": "#ff99a4"},
    "light": {"bg": "#f9f9f9", "hover": "#ececec", "border": "#d6d6d6", "text": "#1c1c1c",
              "muted": "#606060", "accent": "#005fb8", "danger": "#c42b1c"},
}


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def _work_area(x, y):
    """Área útil (sem a barra de tarefas) do monitor onde está o ponto."""
    user32 = ctypes.windll.user32
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]
    info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
    user32.GetMonitorInfoW(user32.MonitorFromPoint(wintypes.POINT(x, y), 2), ctypes.byref(info))
    return info.work


class ProfileDropdown:
    def __init__(self, parent, app, theme, px, chevron, on_select, on_delete):
        self.app, self.px, self.colors = app, px, COLORS[theme]
        self.on_select, self.on_delete = on_select, on_delete
        self.popup, self.rows, self.cursor = None, [], 0
        self.button = ttk.Button(parent, textvariable=app.name, image=chevron, compound="right",
                                 width=17, command=self.open)
        self.button.bind("<Down>", lambda _: self.open())
        for sequence in ("<Configure>", "<Unmap>"):  # janela movida ou minimizada
            app.root.bind(sequence, self._root_changed, add="+")

    def _root_changed(self, event):
        if event.widget is self.app.root:
            self.close()

    def close(self):
        if self.popup:
            popup, self.popup = self.popup, None
            popup.grab_release()
            popup.destroy()

    def open(self):
        if self.popup:
            self.close()
            return
        self.popup = popup = tk.Toplevel(self.app.root, bg=self.colors["border"])
        popup.withdraw()
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        body = tk.Frame(popup, bg=self.colors["bg"], padx=self.px(4), pady=self.px(4))
        body.pack(fill="both", padx=1, pady=1)
        self._fill(body)
        self._place()
        self._bind()

    def _fill(self, body):
        names = list(self.app.state.profiles)
        mine = [n for n in names if not profiles.is_builtin(n)]
        self.rows = []
        for name in names:
            if profiles.is_builtin(name):
                self._row(body, name, deletable=False)
        if mine:
            tk.Frame(body, height=1, bg=self.colors["border"]).pack(fill="x", pady=self.px(4))
            tk.Label(body, text="Meus modos", bg=self.colors["bg"], fg=self.colors["muted"],
                     font="SunValleyCaptionFont", anchor="w").pack(fill="x", padx=self.px(10))
            for name in mine:
                self._row(body, name, deletable=True)
        self.cursor = next((i for i, (n, _) in enumerate(self.rows) if n == self.app.name.get()), 0)

    def _row(self, body, name, deletable):
        colors, index = self.colors, len(self.rows)
        row = tk.Frame(body, bg=colors["bg"], cursor="hand2")
        row.pack(fill="x", pady=1)
        mark = tk.Frame(row, width=self.px(3), height=self.px(18),
                        bg=colors["accent"] if name == self.app.name.get() else colors["bg"])
        mark.pack(side="left")
        label = tk.Label(row, text=name, anchor="w", bg=colors["bg"], fg=colors["text"],
                         font="SunValleyBodyFont", padx=self.px(10), pady=self.px(6))
        label.pack(side="left", fill="x", expand=True)
        painted = [row, label]
        for widget in (row, label):
            widget.bind("<ButtonRelease-1>", lambda _, n=name: self._pick(n))
        if deletable:
            trash = tk.Label(row, text=TRASH, font=("Segoe MDL2 Assets", -self.px(14)),
                             bg=colors["bg"], fg=colors["muted"], padx=self.px(10))
            trash.pack(side="right", fill="y")
            trash.bind("<ButtonRelease-1>", lambda _, n=name: self._delete(n))
            trash.bind("<Enter>", lambda _: trash.config(fg=colors["danger"]))
            trash.bind("<Leave>", lambda _: trash.config(fg=colors["muted"]))
            painted.append(trash)
        row.bind("<Enter>", lambda _: self._highlight(index))
        self.rows.append((name, painted))

    def _highlight(self, index):
        self.cursor = index
        for position, (_, widgets) in enumerate(self.rows):
            color = self.colors["hover" if position == index else "bg"]
            for widget in widgets:
                widget.config(bg=color)

    def _place(self):
        popup, button = self.popup, self.button
        popup.update_idletasks()
        width = max(popup.winfo_reqwidth(), button.winfo_width(), self.px(220))
        height, gap = popup.winfo_reqheight(), self.px(4)
        x, y = button.winfo_rootx(), button.winfo_rooty() + button.winfo_height() + gap
        area = _work_area(x, button.winfo_rooty())
        if y + height > area.bottom:  # não cabe embaixo: abre para cima
            y = max(area.top, button.winfo_rooty() - height - gap)
        x = max(area.left, min(x, area.right - width))
        popup.geometry(f"{width}x{height}+{x}+{y}")
        popup.deiconify()
        popup.update_idletasks()
        round_corners = ctypes.c_int(2)  # DWMWA_WINDOW_CORNER_PREFERENCE = 33
        window = ctypes.windll.user32.GetParent(popup.winfo_id())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            window, 33, ctypes.byref(round_corners), ctypes.sizeof(round_corners))

    def _bind(self):
        popup = self.popup
        popup.bind("<Escape>", lambda _: self.close())
        popup.bind("<Up>", lambda _: self._highlight((self.cursor - 1) % len(self.rows)))
        popup.bind("<Down>", lambda _: self._highlight((self.cursor + 1) % len(self.rows)))
        popup.bind("<Return>", lambda _: self._pick(self.rows[self.cursor][0]))
        popup.bind("<Delete>", lambda _: self._delete(self.rows[self.cursor][0]))
        popup.bind("<ButtonPress>", self._outside)
        popup.bind("<FocusOut>", lambda _: popup.after(50, self._lost_focus))
        popup.grab_set()  # cliques no resto da janela chegam aqui e fecham a lista
        popup.focus_force()

    def _outside(self, event):
        popup = self.popup
        inside_x = 0 <= event.x_root - popup.winfo_rootx() < popup.winfo_width()
        inside_y = 0 <= event.y_root - popup.winfo_rooty() < popup.winfo_height()
        if not (inside_x and inside_y):
            self.close()

    def _lost_focus(self):
        if self.popup and self.popup.focus_displayof() is None:  # foi para outro programa
            self.close()

    def _pick(self, name):
        self.close()
        self.on_select(name)

    def _delete(self, name):
        if not profiles.is_builtin(name):
            self.close()
            self.on_delete(name)
