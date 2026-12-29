"""Aparência da janela, no estilo do Windows 11 (tema Sun Valley)."""
import ctypes
import tkinter as tk
import winreg
from tkinter import font, ttk

import sv_ttk

from . import pages, programs
from .mixer import MixerPage


def enable_dpi_awareness() -> None:
    """Evita a janela borrada em telas com escala; chamar antes de criar o Tk."""
    ctypes.windll.shcore.SetProcessDpiAwareness(1)


def dark_title(window) -> None:
    """Barra de título escura quando o Windows está no tema escuro."""
    window.update_idletasks()
    dark = ctypes.c_int(system_theme() == "dark")
    handle = ctypes.windll.user32.GetParent(window.winfo_id())
    ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(dark), ctypes.sizeof(dark))


def system_theme() -> str:
    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return "light" if winreg.QueryValueEx(handle, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "light"


def _apply_theme(root) -> float:
    theme = system_theme()
    sv_ttk.set_theme(theme, root)
    root.tk.call("configure_colors")  # o tema só faria isso depois do primeiro evento
    style = ttk.Style(root)
    style.configure("Title.TLabel", font="SunValleyTitleFont")
    style.configure("BodyStrong.TLabel", font="SunValleyBodyStrongFont")
    style.configure("Caption.TLabel", font="SunValleyCaptionFont")
    scale = root.winfo_fpixels("1i") / 96
    for name in font.names(root):  # as fontes do tema são em pixels: ajusta à escala
        if name.startswith("SunValley"):
            item = font.nametofont(name, root=root)
            size = item.cget("size")
            if size < 0:
                item.configure(size=round(size * scale))
    dark_title(root)
    return scale


def build(app, open_compare, open_hearing, open_rooms, open_duel) -> None:
    app.theme = system_theme()
    scale = app.scale = _apply_theme(app.root)

    def px(value):
        return round(value * scale)

    app.icons = {}
    app.body = ttk.Frame(app.root, padding=px(16))
    app.body.pack(fill="both")
    app.enabled = tk.BooleanVar(value=app.state.enabled)
    app.auto = tk.BooleanVar(value=app.state.auto)

    header = ttk.Frame(app.body)
    header.pack(fill="x")
    ttk.Label(header, text="Afina", style="Title.TLabel").pack(side="left")
    ttk.Checkbutton(header, text="Ligado", variable=app.enabled, style="Switch.TCheckbutton",
                    command=app.options).pack(side="right")
    # No topo: as duas telas principais.
    app.page = tk.StringVar(value="eq")
    switcher = ttk.Frame(header)
    switcher.pack(side="left", expand=True)
    for name, title in (("eq", "Equalizador"), ("mixer", "Mixer")):
        ttk.Radiobutton(switcher, text=title, value=name, variable=app.page, width=12,
                        style="Toggle.TButton",
                        command=lambda n=name: app.show_page(n)).pack(side="left", padx=px(2))

    content = ttk.Frame(app.body)
    content.pack(fill="both", pady=(px(6), 0))
    content.columnconfigure(0, weight=1)
    app.pages = {name: ttk.Frame(content) for name in ("eq", "mixer")}
    for frame in app.pages.values():
        frame.grid(row=0, column=0, sticky="nsew")
    app.pages["eq"].tkraise()

    tabs = ttk.Notebook(app.pages["eq"])
    tabs.pack(fill="both")
    app.tabs = tabs
    frames = [ttk.Frame(tabs, padding=(px(4), 0, px(4), px(6))) for _ in range(6)]
    for frame, title in zip(frames, ("Som", "Surround", "Saída", "Ferramentas", "Microfone", "Ajustes")):
        tabs.add(frame, text=title)
    pages.equalizer(app, frames[0], px)
    pages.surround(app, frames[1], px, open_rooms)
    pages.output(app, frames[2], px)
    pages.tools(app, frames[3], px, open_compare, open_hearing, open_duel)
    programs.build(app, frames[3], px)
    app.tools_tab = frames[3]
    pages.microphone(app, frames[4], px)
    pages.settings(app, frames[5], px)

    app.mixer = MixerPage(app, app.pages["mixer"], px)
    app.update_button = ttk.Button(app.body, style="Accent.TButton")  # só aparece com novidade

    # width=1: o texto do rodapé não pode mudar o tamanho da janela.
    app.status = ttk.Label(app.body, style="Caption.TLabel", width=1, wraplength=px(520))
    app.status.pack(fill="x", pady=(px(8), 0))
