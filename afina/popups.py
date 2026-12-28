"""Caixas de confirmação, aviso e texto com o mesmo visual da janela."""
import tkinter as tk
from tkinter import ttk

from .view import dark_title


class Window(tk.Toplevel):
    """Janela auxiliar: corpo com o fundo do tema, barra escura e posição sobre a dona."""

    def __init__(self, master, title):
        super().__init__(master)
        self.withdraw()  # só aparece depois de montada e posicionada
        self.title(title)
        self.resizable(False, False)
        self.scale = self.winfo_fpixels("1i") / 96
        self.body = ttk.Frame(self, padding=self.px(20))
        self.body.pack(fill="both")
        self.bind("<Escape>", lambda _: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)

    def px(self, value):
        return round(value * self.scale)

    def close(self):
        self.destroy()

    def present(self):
        owner = self.master
        dark_title(self)
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        if owner.winfo_viewable():  # dona escondida esconderia esta janela junto
            self.transient(owner)
            x = owner.winfo_rootx() + (owner.winfo_width() - width) // 2
            y = owner.winfo_rooty() + (owner.winfo_height() - height) // 3
        else:
            x, y = (self.winfo_screenwidth() - width) // 2, (self.winfo_screenheight() - height) // 3
        self.geometry(f"+{max(0, x)}+{y}" if x >= 0 else f"+{x}+{y}")
        self.deiconify()


class Popup(Window):
    """Pergunta modal. `ask` devolve o valor do botão escolhido, ou None se fechar."""

    def __init__(self, master, title, message):
        super().__init__(master, "Afina")
        self.result = None
        ttk.Label(self.body, text=title, style="BodyStrong.TLabel").pack(anchor="w")
        if message:
            ttk.Label(self.body, text=message, wraplength=self.px(340)).pack(
                anchor="w", pady=(self.px(8), 0))
        self.entry = None
        self.buttons = ttk.Frame(self.body, width=self.px(340))
        self.buttons.pack(fill="x", side="bottom", pady=(self.px(20), 0))

    def add_entry(self, initial):
        self.entry = ttk.Entry(self.body, width=38)
        self.entry.insert(0, initial)
        self.entry.select_range(0, "end")
        self.entry.pack(fill="x", pady=(self.px(10), 0))

    def add_button(self, text, value, accent=False):
        button = ttk.Button(self.buttons, text=text, width=10, command=lambda: self.done(value),
                            style="Accent.TButton" if accent else "TButton")
        button.pack(side="right", padx=(self.px(8), 0))
        button.bind("<Return>", lambda _: self.done(value))
        return button

    def done(self, value):
        self.result = value() if callable(value) else value
        self.destroy()
        return "break"

    def ask(self, focus):
        self.present()
        self.grab_set()
        focus.focus_force()
        self.wait_window()
        return self.result


def confirm(master, title, message="", yes="Sim") -> bool:
    popup = Popup(master, title, message)
    popup.add_button("Cancelar", False)
    primary = popup.add_button(yes, True, accent=True)
    return bool(popup.ask(primary))


def info(master, title, message="") -> None:
    popup = Popup(master, title, message)
    popup.ask(popup.add_button("OK", True, accent=True))


def ask_text(master, title, message="", initial="") -> str | None:
    """None se cancelar; texto (talvez vazio) se confirmar."""
    popup = Popup(master, title, message)
    popup.add_entry(initial)
    popup.add_button("Cancelar", None)
    popup.add_button("OK", popup.entry.get, accent=True)
    popup.entry.bind("<Return>", lambda _: popup.done(popup.entry.get))
    return popup.ask(popup.entry)
