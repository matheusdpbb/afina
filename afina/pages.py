"""Conteúdo de cada aba."""
import os
import tkinter as tk
from tkinter import ttk

from . import apo, dsp, hotkeys, mic, profiles, system
from .curve import Curve
from .dropdown import ProfileDropdown
from .widgets import button, card, icon, slider

OFF = "Sem tratamento"


def equalizer(app, page, px):
    mode_card = card(page, "Modo", px)
    row = ttk.Frame(mode_card)
    row.pack(fill="x")
    app.name = tk.StringVar()
    app.combo = ProfileDropdown(row, app, app.theme, px, icon(app, "seta", px(10)),
                                app.select, app.delete_profile)
    app.combo.button.pack(side="left")
    # Só aparece quando há ajustes ainda sem nome (ver App.refresh).
    app.save_button = button(app, row, "Salvar como modo", "salvar", app.new_profile, px)
    app.save_gap = px(8)
    ttk.Checkbutton(row, text="Por programa", variable=app.auto, style="Switch.TCheckbutton",
                    command=app.options).pack(side="right")
    _strength(app, mode_card, px)
    app.curve = Curve(card(page, "Curva aplicada", px), app.theme, px)
    app.curve.pack()

    bands = card(page, "Bandas", px)
    app.gains = [tk.DoubleVar() for _ in dsp.BANDS]
    for column, (frequency, variable) in enumerate(zip(dsp.BANDS, app.gains)):
        scale, value = slider(bands, variable, 12, px(110), "vertical", app.edit)
        value.grid(row=0, column=column)
        scale.grid(row=1, column=column, pady=px(4))
        name = f"{frequency // 1000}k" if frequency >= 1000 else str(frequency)
        ttk.Label(bands, text=name).grid(row=2, column=column)
        bands.columnconfigure(column, weight=1)

    tone = card(page, "Tom", px)
    app.tones = {key: tk.DoubleVar() for key in ("bass", "voice", "treble")}
    for index, (name, key) in enumerate((("Graves", "bass"), ("Voz", "voice"), ("Agudos", "treble"))):
        scale, value = slider(tone, app.tones[key], 8, px(360), "horizontal", app.edit)
        ttk.Label(tone, text=name).grid(row=index, column=0, sticky="w")
        scale.grid(row=index, column=1, sticky="ew", padx=px(10))
        value.grid(row=index, column=2)
    tone.columnconfigure(1, weight=1)
    app.night = tk.BooleanVar()
    ttk.Checkbutton(tone, text="Modo noite", variable=app.night, style="Switch.TCheckbutton",
                    command=app.edit).grid(row=3, column=0, columnspan=2, sticky="w", pady=(px(4), 0))


def _strength(app, parent, px):
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=(px(10), 0))
    app.strength = tk.IntVar(value=app.state.strength)
    shown = tk.StringVar(value=f"{app.state.strength}%")
    app.strength.trace_add("write", lambda *_: shown.set(f"{app.strength.get()}%"))

    def moved(value):
        app.strength.set(round(float(value) / 5) * 5)
        app.set_strength()

    ttk.Label(row, text="Intensidade").pack(side="left")
    ttk.Scale(row, from_=0, to=profiles.MAX_STRENGTH, length=px(150), variable=app.strength,
              command=moved).pack(side="left", padx=px(8))
    ttk.Label(row, textvariable=shown, width=5).pack(side="left")
    hold = ttk.Button(row, text="Segure: som original")
    hold.pack(side="right")
    for sequence in ("<ButtonPress-1>", "<KeyPress-space>"):
        hold.bind(sequence, lambda _: app.hold_original(True))
    for sequence in ("<ButtonRelease-1>", "<KeyRelease-space>", "<FocusOut>"):
        hold.bind(sequence, lambda _: app.hold_original(False))


def output(app, page, px):
    device = card(page, "Aparelho", px)
    app.device_label = ttk.Label(device, wraplength=px(460))
    app.device_label.pack(anchor="w")
    app.remember = tk.BooleanVar(value=app.state.remember)
    ttk.Checkbutton(device, text="Cada aparelho lembra o seu som", variable=app.remember,
                    style="Switch.TCheckbutton", command=app.options).pack(anchor="w", pady=(px(8), 0))
    ttk.Label(device, style="Caption.TLabel", wraplength=px(460), text=(
        "Guarda modo, intensidade, equilíbrio, mono e som de caixa. "
        "Um aparelho novo começa em Neutro.")).pack(anchor="w")

    channels = card(page, "Canais", px)
    app.balance = tk.IntVar(value=app.state.balance)
    side = tk.StringVar()

    def show(*_):
        value = app.balance.get()
        side.set(f"{'direita' if value > 0 else 'esquerda'} +{abs(value)} dB" if value else "centro")

    def moved(value):
        app.balance.set(round(float(value)))
        app.options()

    app.balance.trace_add("write", show)
    show()
    row = ttk.Frame(channels)
    row.pack(fill="x")
    ttk.Label(row, text="Esquerda").pack(side="left")
    ttk.Scale(row, from_=-profiles.MAX_BALANCE, to=profiles.MAX_BALANCE, variable=app.balance,
              length=px(230), command=moved).pack(side="left", padx=px(8))
    ttk.Label(row, text="Direita").pack(side="left")
    ttk.Label(row, textvariable=side, width=15, anchor="e").pack(side="right")
    app.mono = tk.BooleanVar(value=app.state.mono)
    app.crossfeed = tk.BooleanVar(value=app.state.crossfeed)
    for text, variable, hint in (
            ("Mono", app.mono, "Os dois lados tocam tudo. Para usar um fone só."),
            ("Som de caixa no fone", app.crossfeed,
             "Mistura um pouco os lados. Cansa menos em uso longo.")):
        ttk.Checkbutton(channels, text=text, variable=variable, style="Switch.TCheckbutton",
                        command=app.options).pack(anchor="w", pady=(px(10), 0))
        ttk.Label(channels, text=hint, style="Caption.TLabel").pack(anchor="w")
    _surround(app, page, px)


def _surround(app, page, px):
    folder = apo.config_dir()
    box = card(page, "Surround virtual (HeSuVi)", px)
    app.surround = tk.BooleanVar(value=app.state.surround)
    switch = ttk.Checkbutton(box, text="Ligar neste aparelho", variable=app.surround,
                             style="Switch.TCheckbutton", command=app.options)
    switch.pack(anchor="w")
    ttk.Label(box, style="Caption.TLabel", wraplength=px(460), text=(
        "Simula caixas ao redor. Use só em fone. Substitui o som de caixa.")).pack(anchor="w")
    choose = ttk.Button(box, text="Escolher o tipo de sala no HeSuVi",
                        command=lambda: os.startfile(folder / "HeSuVi" / "HeSuVi.exe"))
    choose.pack(anchor="w", pady=(px(8), 0))
    if not apo.has_surround(folder):
        switch.state(["disabled"])
        choose.state(["disabled"])


def tools(app, page, px, open_compare, open_hearing):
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
        ("Troca por programa", (("Usar este modo em um programa", "programa", app.rule_program),
                                ("Limpar regras", "limpar", app.clear_rules))),
        ("Windows", (("Mixer (Alt+V)", "volume", system.open_mixer),)),
    )
    for title, buttons in groups:
        box = card(page, title, px)
        box.columnconfigure((0, 1), weight=1, uniform="tools")
        for index, (text, name, command) in enumerate(buttons):
            button(app, box, text, name, command, px).grid(
                row=index // 2, column=index % 2, sticky="ew", padx=px(3), pady=px(3))
        if title in hints:
            ttk.Label(box, text=hints[title], style="Caption.TLabel", wraplength=px(470)).grid(
                row=(len(buttons) + 1) // 2, column=0, columnspan=2, sticky="w",
                padx=px(3), pady=(px(6), 0))


def microphone(app, page, px):
    box = card(page, "Microfone", px)
    app.mic_label = ttk.Label(box, wraplength=px(460))
    app.mic_label.pack(anchor="w")
    app.mute_button = button(app, box, "Mutar o microfone", "microfone", app.toggle_mute, px)
    app.mute_button.pack(fill="x", pady=(px(10), 0))

    voice = card(page, "Modo de voz", px)
    app.mic_mode = tk.StringVar(value=app.state.mic_mode or OFF)
    for name in (OFF, *mic.PRESETS):
        ttk.Radiobutton(voice, text=name, value=name, variable=app.mic_mode,
                        command=app.options).pack(side="left", padx=(0, px(12)))

    test = card(page, "Grave e ouça", px)
    app.record_button = ttk.Button(test, text="Gravar 5 segundos", command=app.record_mic)
    app.record_button.pack(side="left")
    app.meter = ttk.Progressbar(test, maximum=1.0, length=px(220))
    app.meter.pack(side="left", padx=px(10))
    app.record_status = ttk.Label(page, style="Caption.TLabel", wraplength=px(480),
                                  text="A gravação fica só neste computador e é apagada ao sair.")
    app.record_status.pack(anchor="w", pady=(px(8), 0))


def settings(app, page, px):
    general = card(page, "Geral", px)
    app.autostart = tk.BooleanVar(value=system.autostart_enabled())
    ttk.Checkbutton(general, text="Iniciar com o Windows", variable=app.autostart,
                    style="Switch.TCheckbutton", command=app.toggle_autostart).pack(anchor="w")

    keys = card(page, "Atalhos", px)
    app.key_labels = {}
    for index, (action, text) in enumerate(hotkeys.LABELS.items()):
        ttk.Label(keys, text=text).grid(row=index, column=0, sticky="w", pady=px(2))
        app.key_labels[action] = ttk.Label(keys, style="BodyStrong.TLabel")
        app.key_labels[action].grid(row=index, column=1, sticky="w", padx=px(12))
        ttk.Button(keys, text="Trocar", command=lambda a=action: app.change_hotkey(a)).grid(
            row=index, column=2, sticky="e", pady=px(2))
    keys.columnconfigure(1, weight=1)

    backup = card(page, "Meus modos", px)
    backup.columnconfigure((0, 1), weight=1, uniform="backup")
    for column, (text, command) in enumerate((("Exportar", app.export_modes),
                                              ("Importar", app.import_modes))):
        ttk.Button(backup, text=text, command=command).grid(
            row=0, column=column, sticky="ew", padx=px(3))
    reset = card(page, "Padrão", px)
    ttk.Button(reset, text="Restaurar o padrão", command=app.restore_defaults).pack(fill="x")
