"""Aba Programas: a lista das regras, editável no próprio lugar."""
import tkinter as tk
from tkinter import ttk

from . import apo, profiles, rules
from .dropdown import simple
from .widgets import button, card, caption, icon, switch

LIST_HEIGHT = 250
COLUMNS = (("Programa", 150), ("Modo", 140), ("Surround", 120))


def build(app, page, px):
    top = card(page, "Troca automática", px)
    switch(top, "Trocar o som conforme o programa na frente", app.auto, app.options, px)
    app.rule_status = caption(top, "", px)

    box = card(page, "Seus programas", px)
    header = ttk.Frame(box)
    header.pack(fill="x")
    for column, (title, width) in enumerate(COLUMNS):
        header.columnconfigure(column, minsize=px(width))
        ttk.Label(header, text=title, style="Caption.TLabel").grid(row=0, column=column, sticky="w")
    area = ttk.Frame(box)
    area.pack(fill="x", pady=px(4))
    canvas = tk.Canvas(area, height=px(LIST_HEIGHT), highlightthickness=0, borderwidth=0,
                       bg=ttk.Style().lookup("TFrame", "background"))
    scroll = ttk.Scrollbar(area, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    canvas.pack(side="left", fill="x", expand=True)
    app.rule_rows = ttk.Frame(canvas)
    canvas.create_window((0, 0), window=app.rule_rows, anchor="nw")

    def resized(_):  # a lista cresce até o limite; depois disso, rola
        height = app.rule_rows.winfo_reqheight()
        canvas.configure(height=min(height, px(LIST_HEIGHT)), scrollregion=canvas.bbox("all"))
        if height > px(LIST_HEIGHT):
            scroll.pack(side="right", fill="y", before=canvas)
        else:
            scroll.pack_forget()
            canvas.yview_moveto(0)

    app.rule_rows.bind("<Configure>", resized)

    def wheel(event):
        if app.rule_rows.winfo_height() > canvas.winfo_height():
            canvas.yview_scroll(-event.delta // 120, "units")

    canvas.bind("<Enter>", lambda _: canvas.bind_all("<MouseWheel>", wheel))
    canvas.bind("<Leave>", lambda _: canvas.unbind_all("<MouseWheel>"))
    app.rule_canvas, app.rule_shown, app.rule_combos = canvas, None, []

    app.add_current = button(app, box, "Adicionar", "programa", app.add_current_rule, px)
    app.add_current.pack(fill="x", pady=(px(6), 0))
    button(app, box, "Escolher outro programa", "digitar", app.add_other_rule, px).pack(
        fill="x", pady=(px(6), 0))
    caption(box, "A regra vale enquanto o programa está na frente. Nos outros, vale o modo que "
                 "você escolheu na aba Som.", px)
    app.px = px


def _status(app) -> str:
    if not app.state.auto:
        return "Desligada: vale sempre o modo que você escolher."
    exe = app.program or ""
    if not exe:
        return "Abra um programa para criar a primeira regra."
    name = rules.display_name(exe)
    if exe not in app.state.app_rules:
        return f"Agora: {name} não tem regra, toca {app.active()}."
    if exe == app.paused:
        return f"Você mudou o som à mão em {name}. A regra volta quando você sair dele e voltar."
    return f"Agora: {name} toca {app.active()}, pela regra."


def _rows(app):
    px = app.px
    for combo in app.rule_combos:
        combo.close()
    for child in app.rule_rows.winfo_children():
        child.destroy()
    app.rule_combos = []
    modes = [n for n in app.state.profiles if n != profiles.CUSTOM]
    chevron = icon(app, "seta", px(10))
    surround = apo.has_surround(apo.config_dir())
    for column, (_, width) in enumerate(COLUMNS):
        app.rule_rows.columnconfigure(column, minsize=px(width))
    if not app.state.app_rules:
        ttk.Label(app.rule_rows, text="Nenhum programa ainda. Adicione abaixo.").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=px(8))
    for row, (exe, mode) in enumerate(sorted(app.state.app_rules.items())):
        ttk.Label(app.rule_rows, text=rules.display_name(exe)[:20]).grid(
            row=row, column=0, sticky="w", pady=px(2))
        for column, (value, choices, action, width) in enumerate((
                (mode, modes, app.set_rule_mode, 11),
                (rules.surround_choice(app.state, exe), rules.SURROUND_CHOICES,
                 app.set_rule_surround, 9)), start=1):
            variable = tk.StringVar(value=value)
            combo = simple(app.rule_rows, variable, list(choices), app.theme, px, chevron,
                           lambda choice, e=exe, act=action: app.root.after_idle(act, e, choice),
                           width=width)
            combo.button.grid(row=row, column=column, sticky="w", pady=px(2))
            combo.variable_reference = variable  # o Tk não guarda a variável
            app.rule_combos.append(combo)
            if column == 2 and not surround:
                combo.button.state(["disabled"])
        button(app, app.rule_rows, "", "limpar", lambda e=exe: app.remove_rule(e), px).grid(
            row=row, column=3, padx=(px(4), 0), pady=px(2))


def refresh(app):
    app.rule_status.config(text=_status(app))
    name = rules.display_name(app.program) if app.program else ""
    listed = app.program in app.state.app_rules
    app.add_current.config(text=f"  {name} já está na lista" if listed else
                           f"  Adicionar {name}" if name else "  Adicionar o programa em uso")
    app.add_current.state(["disabled" if listed or not name else "!disabled"])
    ruled = app.state.auto and app.program in app.state.app_rules and app.program != app.paused
    app.rule_hint.config(text=f"Regra de {name}" if ruled else "")
    signature = (tuple(sorted(app.state.app_rules.items())), str(app.state.app_sound),
                 tuple(app.state.profiles))
    if signature != app.rule_shown:
        app.rule_shown = signature
        _rows(app)
