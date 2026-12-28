"""Aparência da janela, no estilo do Windows 11 (tema Sun Valley)."""
import ctypes
import tkinter as tk
import winreg
from tkinter import font, ttk

import sv_ttk
from PIL import Image, ImageDraw, ImageFont, ImageTk

from . import dsp, profiles, system
from .dropdown import CHEVRON, ProfileDropdown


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


def _slider(parent, variable, limit, length, orient, on_change):
    """Controle deslizante com passo de 0,5 e rótulo do valor."""
    vertical = orient == "vertical"
    ends = (limit, -limit) if vertical else (-limit, limit)

    def moved(value):
        variable.set(round(float(value) * 2) / 2)
        on_change()

    scale = ttk.Scale(parent, variable=variable, from_=ends[0], to=ends[1], orient=orient,
                      length=length, command=moved)
    text = tk.StringVar()

    def show(*_):
        value = variable.get()
        text.set(f"{value:+g}" if value else "0")

    variable.trace_add("write", show)
    show()
    return scale, ttk.Label(parent, textvariable=text, width=5, anchor="center")


ICONS = {"fone": "\uE7F6", "parametrico": "\uE9E9", "comparar": "\uE8AB", "audicao": "\uE995",
         "dispositivo": "\uE7F5", "programa": "\uE71D", "limpar": "\uE74D", "volume": "\uE767",
         "salvar": "\uE74E", "microfone": "\uE720", "seta": CHEVRON}


def _icon(app, name, size):
    """Desenha um ícone do Segoe MDL2 na cor do texto do tema."""
    color = "#f5f5f5" if system_theme() == "dark" else "#1c1c1c"
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glyphs = ImageFont.truetype("segmdl2.ttf", size)
    ImageDraw.Draw(image).text((size / 2, size / 2), ICONS[name], font=glyphs, fill=color, anchor="mm")
    photo = ImageTk.PhotoImage(image, master=app.root)
    app.icons.append(photo)  # o Tk não guarda a referência da imagem
    return photo


def _button(app, parent, text, icon, command, px):
    return ttk.Button(parent, text=f"  {text}", image=_icon(app, icon, px(16)),
                      compound="left", command=command)


def _card(page, title, px):
    ttk.Label(page, text=title, style="BodyStrong.TLabel").pack(anchor="w", pady=(px(10), px(4)))
    card = ttk.Frame(page, style="Card.TFrame", padding=px(12))
    card.pack(fill="x")
    return card


def build(app, open_compare, open_hearing) -> None:
    scale = app.scale = _apply_theme(app.root)

    def px(value):
        return round(value * scale)

    app.icons = []
    app.body = ttk.Frame(app.root, padding=px(20))
    app.body.pack(fill="both")
    app.enabled = tk.BooleanVar(value=app.state.enabled)
    app.auto = tk.BooleanVar(value=app.state.auto)
    app.mic = tk.BooleanVar(value=app.state.mic)

    header = ttk.Frame(app.body)
    header.pack(fill="x")
    ttk.Label(header, text="Afina", style="Title.TLabel").pack(side="left")
    ttk.Checkbutton(header, text="Ligado", variable=app.enabled, style="Switch.TCheckbutton",
                    command=app.options).pack(side="right")

    tabs = ttk.Notebook(app.body)
    tabs.pack(fill="both", pady=(px(8), 0))
    app.tabs = tabs
    pages = [ttk.Frame(tabs, padding=(px(4), 0, px(4), px(8))) for _ in range(3)]
    for page, title in zip(pages, ("Equalizador", "Ferramentas", "Microfone")):
        tabs.add(page, text=title)
    main, toolbox, microphone = pages

    mode_card = _card(main, "Modo", px)
    profile = ttk.Frame(mode_card)
    profile.pack(fill="x")
    app.name = tk.StringVar()
    app.combo = ProfileDropdown(profile, app, system_theme(), px, _icon(app, "seta", px(10)),
                                app.select, app.delete_profile)
    app.combo.button.pack(side="left")
    # Só aparece quando há ajustes ainda sem nome (ver App.refresh).
    app.save_button = _button(app, profile, "Salvar como modo", "salvar", app.new_profile, px)
    app.save_gap = px(8)
    ttk.Checkbutton(profile, text="Automático", variable=app.auto, style="Switch.TCheckbutton",
                    command=app.options).pack(side="right")

    extra = ttk.Frame(mode_card)
    extra.pack(fill="x", pady=(px(10), 0))
    app.strength = tk.IntVar(value=app.state.strength)
    shown = tk.StringVar(value=f"{app.state.strength}%")
    app.strength.trace_add("write", lambda *_: shown.set(f"{app.strength.get()}%"))

    def strength_moved(value):
        app.strength.set(round(float(value) / 5) * 5)
        app.set_strength()

    ttk.Label(extra, text="Intensidade").pack(side="left")
    ttk.Scale(extra, from_=0, to=profiles.MAX_STRENGTH, length=px(150), variable=app.strength,
              command=strength_moved).pack(side="left", padx=px(8))
    ttk.Label(extra, textvariable=shown, width=5).pack(side="left")
    hold = ttk.Button(extra, text="Segure: som original")
    hold.pack(side="right")
    for sequence in ("<ButtonPress-1>", "<KeyPress-space>"):
        hold.bind(sequence, lambda _: app.hold_original(True))
    for sequence in ("<ButtonRelease-1>", "<KeyRelease-space>"):
        hold.bind(sequence, lambda _: app.hold_original(False))
    hold.bind("<FocusOut>", lambda _: app.hold_original(False))  # Alt+Tab com Espaço apertado
    app.hold_button = hold

    bands = _card(main, "Bandas", px)
    app.gains = [tk.DoubleVar() for _ in dsp.BANDS]
    for column, (frequency, variable) in enumerate(zip(dsp.BANDS, app.gains)):
        slider, value = _slider(bands, variable, 12, px(170), "vertical", app.edit)
        value.grid(row=0, column=column)
        slider.grid(row=1, column=column, pady=px(6))
        name = f"{frequency // 1000}k" if frequency >= 1000 else str(frequency)
        ttk.Label(bands, text=name).grid(row=2, column=column)
        bands.columnconfigure(column, weight=1)

    tone = _card(main, "Tom", px)
    app.tones = {key: tk.DoubleVar() for key in ("bass", "voice", "treble")}
    for row, (name, key) in enumerate((("Graves", "bass"), ("Voz", "voice"), ("Agudos", "treble"))):
        slider, value = _slider(tone, app.tones[key], 8, px(360), "horizontal", app.edit)
        ttk.Label(tone, text=name).grid(row=row, column=0, sticky="w", pady=px(3))
        slider.grid(row=row, column=1, sticky="ew", padx=px(10))
        value.grid(row=row, column=2)
    tone.columnconfigure(1, weight=1)
    app.night = tk.BooleanVar()
    ttk.Checkbutton(tone, text="Modo noite", variable=app.night, style="Switch.TCheckbutton",
                    command=app.edit).grid(row=3, column=0, columnspan=2, sticky="w", pady=(px(6), 0))

    advanced = "Ajustes avançados (opcional)"
    hints = {advanced: (
        "Os modos já funcionam sem isto.\n"
        "Correção do fone: carrega um arquivo (do projeto AutoEq) que compensa o seu modelo de fone.\n"
        "Filtros paramétricos: você digita ajustes finos numa frequência exata.")}
    groups = (
        (advanced, (("Correção do fone", "fone", app.import_autoeq),
                           ("Filtros paramétricos", "parametrico", app.parametric))),
        ("Testes", (("Comparar às cegas", "comparar", open_compare),
                    ("Teste de audição", "audicao", open_hearing))),
        ("Troca automática", (("Usar este modo neste aparelho", "dispositivo", app.rule_device),
                              ("Usar este modo em um programa", "programa", app.rule_program),
                              ("Limpar regras", "limpar", app.clear_rules))),
        ("Windows", (("Mixer (Alt+V)", "volume", system.open_mixer),)),
    )
    for title, buttons in groups:
        card = _card(toolbox, title, px)
        card.columnconfigure((0, 1), weight=1, uniform="tools")
        for index, (text, icon, command) in enumerate(buttons):
            _button(app, card, text, icon, command, px).grid(
                row=index // 2, column=index % 2, sticky="ew", padx=px(3), pady=px(3))
        if title in hints:
            ttk.Label(card, text=hints[title], style="Caption.TLabel", wraplength=px(470)).grid(
                row=(len(buttons) + 1) // 2, column=0, columnspan=2, sticky="w",
                padx=px(3), pady=(px(6), 0))

    mic = _card(microphone, "Microfone fifine", px)
    ttk.Label(mic, image=_icon(app, "microfone", px(40))).pack(pady=px(6))
    ttk.Checkbutton(mic, text="Tratar a voz do microfone", variable=app.mic,
                    style="Switch.TCheckbutton", command=app.options).pack(pady=px(6))
    ttk.Label(mic, wraplength=px(460), justify="center", text=(
        "Ligado, corta o ronco grave (abaixo de 80 Hz) e dá um pouco mais de clareza à fala. "
        "Vale para todos os programas que usam o fifine.\n\n"
        "Redução de ruído e ajustes próprios ainda não foram feitos.")).pack(pady=px(6))

    # width=1: o texto do rodapé não pode mudar o tamanho da janela.
    app.status = ttk.Label(app.body, style="Caption.TLabel", width=1, wraplength=px(520))
    app.status.pack(fill="x", pady=(px(12), 0))
