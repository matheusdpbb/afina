"""Conteúdo de cada aba."""
import tkinter as tk
from tkinter import ttk

from . import __version__, apo, dsp, hotkeys, mic, profiles, ptt, sleep, system
from .curve import Curve
from .dropdown import Dropdown, simple
from .widgets import (button, button_grid, caption, card, icon, rows, slider, slider_row,
                      switch)

OFF = "Sem tratamento"
# Os mesmos de ambience.SOUNDS, sem carregar o numpy na abertura.
SOUND_NAMES = ("Chuva", "Ondas", "Ruído marrom", "Ruído rosa")
SCENE_ICONS = {"Filme": "filme", "Jogo": "jogo", "Música": "musica"}


def _db(value):
    return f"{value:+d} dB" if value else "0 dB"


def _percent(value):
    return f"{value}%"


def _bar(app, grid, name, text, limits, px, show_as=_db, step=1, command=None):
    """Barra ligada a app.<name>."""
    variable = tk.IntVar(value=getattr(app.state, name))
    setattr(app, name, variable)
    return slider_row(grid, text, variable, limits, px, command or app.options, show_as, step)


def _mode_sections(app):
    names = list(app.state.profiles)
    return [(None, [(n, False) for n in names if profiles.is_builtin(n)]),
            ("Meus modos", [(n, True) for n in names if not profiles.is_builtin(n)])]


def equalizer(app, page, px):
    mode_card = card(page, "Modo", px)
    row = ttk.Frame(mode_card)
    row.pack(fill="x", pady=(0, px(8)))
    app.name = tk.StringVar()
    app.combo = Dropdown(row, app.name, lambda: _mode_sections(app), app.theme, px,
                         icon(app, "seta", px(10)), app.select, app.delete_profile)
    app.combo.button.pack(side="left")
    # Só aparece quando há ajustes ainda sem nome (ver App.refresh).
    app.save_button = button(app, row, "Salvar como modo", "salvar", app.new_profile, px)
    app.save_gap = px(8)
    # Aparece quando quem manda é uma regra; clicar leva a Ferramentas.
    app.rule_hint = ttk.Label(row, style="Caption.TLabel", cursor="hand2")
    app.rule_hint.pack(side="right")
    app.rule_hint.bind("<Button-1>", lambda _: app.tabs.select(app.tools_tab))

    grid = rows(mode_card, px)
    _bar(app, grid, "strength", "Intensidade", (0, profiles.MAX_STRENGTH), px, _percent, 5,
         app.set_strength)
    _bar(app, grid, "boost", "Volume extra", (0, profiles.MAX_BOOST), px)
    app.boost_warning = ttk.Label(mode_card, style="Caption.TLabel", wraplength=px(480))
    app.boost_warning.pack(anchor="w")
    hold = button(app, mode_card, "Segure para ouvir o som original (desliga o surround)", "ouvir", None, px)
    hold.pack(fill="x", pady=(px(4), 0))
    for sequence in ("<ButtonPress-1>", "<KeyPress-space>"):
        hold.bind(sequence, lambda _: app.hold_original(True))
    for sequence in ("<ButtonRelease-1>", "<KeyRelease-space>", "<FocusOut>"):
        hold.bind(sequence, lambda _: app.hold_original(False))

    graph = card(page, "Curva aplicada", px)
    app.curve = Curve(graph, app.theme, px)
    app.curve.pack()
    row = ttk.Frame(graph)
    row.pack(fill="x", pady=(px(6), 0))
    button(app, row, "Escolher o fone", "fone", app.choose_headphone, px).pack(side="right")
    app.headphone_label = ttk.Label(row, style="Caption.TLabel", wraplength=px(300))
    app.headphone_label.pack(side="left")

    bands = card(page, "Bandas", px)
    app.gains = [tk.DoubleVar() for _ in dsp.BANDS]
    for column, (frequency, variable) in enumerate(zip(dsp.BANDS, app.gains)):
        scale, value = slider(bands, variable, 12, px(96), "vertical", app.edit)
        value.config(width=4, anchor="center")
        value.grid(row=0, column=column)
        scale.grid(row=1, column=column, pady=px(4))
        name = f"{frequency // 1000}k" if frequency >= 1000 else str(frequency)
        ttk.Label(bands, text=name).grid(row=2, column=column)
        bands.columnconfigure(column, weight=1)

    tone = card(page, "Tom", px)
    grid = rows(tone, px)
    app.tones = {}
    for text, key in (("Graves", "bass"), ("Voz", "voice"), ("Agudos", "treble")):
        app.tones[key] = tk.DoubleVar()
        slider_row(grid, text, app.tones[key], (-8, 8), px, app.edit,
                   lambda v: f"{v:+g} dB" if v else "0 dB", 0.5)
    app.night = tk.BooleanVar()
    switch(tone, "Modo noite", app.night, app.edit, px)


def surround(app, page, px, open_rooms):
    installed = apo.has_surround(apo.config_dir())
    box = card(page, "Surround virtual", px)
    app.surround = tk.BooleanVar(value=app.state.surround)
    toggle = switch(box, "Ligado neste aparelho", app.surround, app.options, px,
                    "Simula caixas ao redor. Use só em fone." if installed
                    else "Instale o HeSuVi para usar.")

    room = card(page, "Sala", px)
    app.room = tk.StringVar(value=profiles.ROOMS[app.state.room])
    combo = simple(room, app.room, list(profiles.ROOMS.values()), app.theme, px,
                   icon(app, "seta", px(10)), lambda _: app.options(), width=26)
    combo.button.pack(fill="x", pady=(0, px(6)))
    choose = button(app, room, "Escolher a sala de ouvido", "fone", open_rooms, px)
    choose.pack(fill="x")

    levels = card(page, "Ajustes do surround", px)
    grid = rows(levels, px)
    bars = [_bar(app, grid, "wet", "Força", (0, 100), px, _percent, 5),
            _bar(app, grid, "dialog", "Diálogo", profiles.LEVEL_RANGE, px),
            _bar(app, grid, "ambient", "Ambiente", profiles.LEVEL_RANGE, px)]
    caption(levels, "Diálogo sobe a caixa do centro. Ambiente sobe as laterais e as de trás.", px)

    scenes = card(page, "Cenas", px)
    button_grid(app, scenes, [(name, SCENE_ICONS[name], lambda n=name: app.apply_scene(n))
                              for name in profiles.SCENES], px, columns=len(profiles.SCENES))
    caption(scenes, "Filme e Jogo ligam o surround e trocam a sala. Música não mexe neles. Para uma cena "
                    "ligar sozinha num programa, escolha a cena e adicione o programa em Ferramentas.", px)
    if not installed:
        for widget in (toggle, combo.button, choose, *bars):
            widget.state(["disabled"])


def output(app, page, px):
    device = card(page, "Aparelho", px)
    app.device_label = ttk.Label(device, wraplength=px(480))
    app.device_label.pack(anchor="w", pady=(0, px(6)))
    app.remember = tk.BooleanVar(value=app.state.remember)
    switch(device, "Cada aparelho lembra o seu som", app.remember, app.options, px,
           "Guarda modo, intensidade, volume, canais e surround. Um aparelho novo começa em Neutro.")

    channels = card(page, "Canais", px)
    grid = rows(channels, px)
    _bar(app, grid, "balance", "Equilíbrio", (-profiles.MAX_BALANCE, profiles.MAX_BALANCE), px,
         lambda v: f"{'Dir' if v > 0 else 'Esq'} {abs(v)} dB" if v else "Centro")
    app.mono = tk.BooleanVar(value=app.state.mono)
    app.crossfeed = tk.BooleanVar(value=app.state.crossfeed)
    switch(channels, "Mono", app.mono, app.options, px,
           "Os dois lados tocam tudo. Para usar um fone só.")
    switch(channels, "Som de caixa no fone", app.crossfeed, app.options, px,
           "Mistura um pouco os lados. Cansa menos em uso longo.")

    focus = card(page, "Sons de foco", px)
    button_grid(app, focus, [(name, "musica", lambda n=name: app.toggle_focus(n))
                             for name in SOUND_NAMES], px)
    app.focus_status = caption(focus, "", px)

    night = card(page, "Modo dormir", px)
    app.sleep_choice = tk.StringVar(value="30 minutos")
    row = ttk.Frame(night)
    row.pack(fill="x")
    simple(row, app.sleep_choice, list(sleep.CHOICES), app.theme, px,
           icon(app, "seta", px(10)), width=14).button.pack(side="left")
    app.sleep_button = button(app, row, "Começar", "ouvir", app.toggle_sleep, px)
    app.sleep_button.pack(side="left", fill="x", expand=True, padx=(px(6), 0))
    app.sleep_status = caption(night, "", px)
    caption(night, "O volume desce aos poucos, o som para e fica mudo. Mexer no volume cancela.", px)


def tools(app, page, px, open_compare, open_hearing, open_duel):
    groups = (
        ("Ajustes avançados (opcional)",
         [("Correção do fone", "fone", app.choose_headphone),
          ("Filtros paramétricos", "parametrico", app.parametric)],
         "Os modos já funcionam sem isto. Correção do fone ajusta o som ao seu modelo; "
         "filtros paramétricos ajustam uma frequência exata."),
        ("Testes", [("Montar meu som", "preferir", open_duel),
                    ("Comparar às cegas", "comparar", open_compare),
                    ("Teste de audição", "audicao", open_hearing)],
         "Montar meu som: você só escolhe o que soa melhor e o Afina cria o modo."),
    )
    for title, buttons, hint in groups:
        box = card(page, title, px)
        button_grid(app, box, buttons, px)
        if hint:
            caption(box, hint, px)


def microphone(app, page, px):
    box = card(page, "Microfone", px)
    app.mic_label = ttk.Label(box, wraplength=px(480))
    app.mic_label.pack(anchor="w", pady=(0, px(6)))
    app.mute_button = button(app, box, "Mutar o microfone", "microfone", app.toggle_mute, px)
    app.mute_button.pack(fill="x")
    app.on_air = tk.BooleanVar(value=app.state.on_air)
    switch(box, "Luz na tela quando o microfone estiver em uso", app.on_air, app.options, px)

    talk = card(page, "Aperte para falar", px)
    app.ptt = tk.BooleanVar(value=app.state.ptt)
    switch(talk, "O microfone só abre enquanto a tecla está apertada", app.ptt, app.options, px)
    app.ptt_key = tk.StringVar(value=app.state.ptt_key)
    simple(talk, app.ptt_key, list(ptt.KEYS), app.theme, px, icon(app, "seta", px(10)),
           lambda _: app.options(), width=26).button.pack(fill="x", pady=(px(4), 0))

    voice = card(page, "Modo de voz", px)
    app.mic_mode = tk.StringVar(value=app.state.mic_mode or OFF)
    for name in (OFF, *mic.PRESETS):
        ttk.Radiobutton(voice, text=name, value=name, variable=app.mic_mode,
                        command=app.options).pack(side="left", padx=(0, px(12)))

    test = card(page, "Grave e ouça", px)
    app.record_button = button(app, test, "Gravar 5 segundos", "gravar", app.record_mic, px)
    app.record_button.pack(fill="x")
    app.meter = ttk.Progressbar(test, maximum=1.0)
    app.meter.pack(fill="x", pady=(px(8), 0))
    app.record_status = caption(test, "A gravação fica só neste computador e é apagada ao sair.", px)


def settings(app, page, px):
    general = card(page, "Geral", px)
    app.autostart = tk.BooleanVar(value=system.autostart_enabled())
    switch(general, "Iniciar com o Windows", app.autostart, app.toggle_autostart, px)
    app.hearing_alert = tk.BooleanVar(value=app.state.hearing_alert)
    switch(general, "Avisar após 1 hora de fone em volume alto", app.hearing_alert, app.options, px)
    app.spectrum = tk.BooleanVar(value=app.state.spectrum)
    switch(general, "Mostrar o som ao vivo atrás da curva", app.spectrum, app.options, px)

    app.check_updates = tk.BooleanVar(value=app.state.check_updates)
    switch(general, "Avisar quando houver versão nova", app.check_updates, app.options, px,
           f"Versão {__version__}. Uma vez por dia o Afina consulta o GitHub; nada seu é enviado.")

    keys = card(page, "Atalhos", px)
    app.key_labels = {}
    for index, (action, text) in enumerate(hotkeys.LABELS.items()):
        ttk.Label(keys, text=text).grid(row=index, column=0, sticky="w", pady=px(2))
        app.key_labels[action] = ttk.Label(keys, style="BodyStrong.TLabel")
        app.key_labels[action].grid(row=index, column=1, sticky="w", padx=px(12))
        button(app, keys, "Trocar", "trocar", lambda a=action: app.change_hotkey(a), px).grid(
            row=index, column=2, sticky="e", pady=px(2))
    keys.columnconfigure(1, weight=1)

    backup = card(page, "Meus modos", px)
    button_grid(app, backup, [("Exportar", "exportar", app.export_modes),
                              ("Importar", "importar", app.import_modes)], px)
    reset = card(page, "Padrão", px)
    button_grid(app, reset, [("Restaurar o padrão", "restaurar", app.restore_defaults)], px, 1)
