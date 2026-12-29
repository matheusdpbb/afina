"""Lista suspensa no estilo do Windows 11, usada em todo o app."""
import ctypes
import tkinter as tk
import weakref
from ctypes import wintypes
from tkinter import ttk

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


def _watch(owner, dropdown):
    """Um só vínculo por janela: listas recriadas não acumulam vínculos."""
    watched = getattr(owner, "_dropdowns", None)
    if watched is None:
        watched = owner._dropdowns = weakref.WeakSet()

        def changed(event):
            if event.widget is owner:
                for item in list(watched):
                    item.close()

        for sequence in ("<Configure>", "<Unmap>"):  # janela movida ou minimizada
            owner.bind(sequence, changed, add="+")
    watched.add(dropdown)


class Dropdown:
    """Lista do app: botão com seta que abre os itens, com grupos e lixeira opcionais.

    `sections()` devolve [(título ou None, [(nome, pode_apagar)])].
    """

    def __init__(self, parent, variable, sections, theme, px, chevron, on_select=None,
                 on_delete=None, width=17):
        self.variable, self.sections, self.px, self.colors = variable, sections, px, COLORS[theme]
        self.on_select, self.on_delete = on_select, on_delete
        self.owner = parent.winfo_toplevel()
        self.popup, self.rows, self.cursor = None, [], 0
        self.button = ttk.Button(parent, textvariable=variable, image=chevron, compound="right",
                                 width=width, command=self.open)
        self.button.bind("<Down>", lambda _: self.open())
        self.button.owner_list = self  # vive enquanto o botão existir
        _watch(self.owner, self)

    def close(self):
        if self.popup:
            popup, self.popup = self.popup, None
            popup.grab_release()
            popup.destroy()

    def open(self):
        if self.popup:
            self.close()
            return
        self.popup = popup = tk.Toplevel(self.owner, bg=self.colors["border"])
        popup.withdraw()
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        body = tk.Frame(popup, bg=self.colors["bg"], padx=self.px(4), pady=self.px(4))
        body.pack(fill="both", padx=1, pady=1)
        self._fill(body)
        self._place()
        self._bind()

    def _fill(self, body):
        self.rows = []
        for number, (title, items) in enumerate(self.sections()):
            if not items:
                continue
            if number:
                tk.Frame(body, height=1, bg=self.colors["border"]).pack(fill="x", pady=self.px(4))
            if title:
                tk.Label(body, text=title, bg=self.colors["bg"], fg=self.colors["muted"],
                         font="SunValleyCaptionFont", anchor="w").pack(fill="x", padx=self.px(10))
            for name, deletable in items:
                self._row(body, name, deletable)
        self.cursor = next((i for i, (n, _, _) in enumerate(self.rows)
                            if n == self.variable.get()), 0)

    def _row(self, body, name, deletable):
        colors, index = self.colors, len(self.rows)
        row = tk.Frame(body, bg=colors["bg"], cursor="hand2")
        row.pack(fill="x", pady=1)
        mark = tk.Frame(row, width=self.px(3), height=self.px(18),
                        bg=colors["accent"] if name == self.variable.get() else colors["bg"])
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
        self.rows.append((name, painted, deletable))

    def _highlight(self, index):
        self.cursor = index
        for position, (_, widgets, _) in enumerate(self.rows):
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
        popup.bind("<Delete>", lambda _: self._delete_current())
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
        self.variable.set(name)
        if self.on_select:
            self.on_select(name)

    def _delete_current(self):
        name, _, deletable = self.rows[self.cursor]
        if deletable:
            self._delete(name)

    def _delete(self, name):
        self.close()
        self.on_delete(name)


def simple(parent, variable, names, theme, px, chevron, on_select=None, width=17):
    """Lista sem grupos nem lixeira."""
    return Dropdown(parent, variable, lambda: [(None, [(n, False) for n in names])],
                    theme, px, chevron, on_select, width=width)
