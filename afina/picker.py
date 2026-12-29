"""Escolha do modelo de fone, com busca."""
import tkinter as tk
from tkinter import ttk

from . import headphones, popups

IMPORT = "importar"


class HeadphonePicker(popups.Window):
    """`ask` devolve o modelo, "" para tirar a correção, IMPORT ou None se fechar."""

    def __init__(self, app, device, can_import=True):
        super().__init__(app.root, "Correção do fone")
        self.result = None
        body = self.body
        ttk.Label(body, text=f"Qual é o fone de: {device or 'este aparelho'}?",
                  wraplength=self.px(380)).pack(anchor="w")
        self.query = tk.StringVar(value=headphones.suggestion(device or ""))
        self.entry = ttk.Entry(body, textvariable=self.query)
        self.entry.pack(fill="x", pady=self.px(8))
        self.tree = ttk.Treeview(body, show="tree", height=10, selectmode="browse")
        self.tree.column("#0", width=self.px(400))
        self.tree.pack(fill="x")
        ttk.Label(body, style="Caption.TLabel", wraplength=self.px(400), text=(
            f"{len(headphones.models())} modelos medidos pelo projeto AutoEq. Em fones com "
            "cancelamento de ruído, o resultado depende do modo ligado.")).pack(
                anchor="w", pady=(self.px(6), 0))
        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(self.px(12), 0))
        ttk.Button(buttons, text="Sem correção", command=lambda: self.done("")).pack(side="left")
        if can_import:
            ttk.Button(buttons, text="Usar um arquivo", command=lambda: self.done(IMPORT)).pack(
                side="left", padx=self.px(8))
        ttk.Button(buttons, text="Usar", width=10, style="Accent.TButton",
                   command=self.accept).pack(side="right")
        self.tree.bind("<Double-1>", lambda _: self.accept())
        self.bind("<Return>", lambda _: self.accept())
        self.query.trace_add("write", lambda *_: self.fill())
        self.fill()

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        for name in headphones.search(self.query.get()):
            self.tree.insert("", "end", iid=name, text=f"{name}   ({headphones.source(name)})")

    def accept(self):
        chosen = self.tree.selection() or self.tree.get_children()[:1]
        if chosen:
            self.done(chosen[0])

    def done(self, result):
        self.result = result
        self.destroy()

    def ask(self):
        self.present()
        self.grab_set()
        self.entry.focus_force()
        self.wait_window()
        return self.result
