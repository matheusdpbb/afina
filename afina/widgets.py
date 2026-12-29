"""Peças repetidas da interface."""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

from .dropdown import CHEVRON

ICONS = {"fone": "\uE7F6", "parametrico": "\uE9E9", "comparar": "\uE8AB", "audicao": "\uE995",
         "programa": "\uE71D", "limpar": "\uE74D", "volume": "\uE767",
         "salvar": "\uE74E", "microfone": "\uE720", "seta": CHEVRON, "ouvir": "\uE768",
         "exportar": "\uE898", "importar": "\uE896", "restaurar": "\uE777", "trocar": "\uE70F",
         "gravar": "\uE7C8", "parar": "\uE71A", "filme": "\uE8B2", "jogo": "\uE7FC",
         "musica": "\uE8D6", "som": "\uE767", "mudo": "\uE74F",
         "caixa": "\uE7F5", "monitor": "\uE7F4", "arquivo": "\uE8E5", "digitar": "\uE765", "repetir": "\uE72C", "preferir": "\uE73E"}
ROW_LABEL, ROW_VALUE, ROW_GAP = 12, 7, 2  # mesma medida em todas as barras e chaves


def slider(parent, variable, limit, length, orient, on_change):
    """Controle deslizante com passo de 0,5 e rótulo do valor."""
    ends = (limit, -limit) if orient == "vertical" else (-limit, limit)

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
    return scale, ttk.Label(parent, textvariable=text, width=ROW_VALUE, anchor="e")


def rows(parent, px):
    """Grade onde entram as linhas de `slider_row`: rótulo, barra e valor alinhados."""
    grid = ttk.Frame(parent)
    grid.pack(fill="x")
    grid.columnconfigure(1, weight=1)
    return grid


def slider_row(grid, text, variable, limits, px, on_change, show_as, step=1):
    index = grid.grid_size()[1]
    shown = tk.StringVar()

    def show(*_):
        shown.set(show_as(variable.get()))

    def moved(value):
        variable.set(round(float(value) / step) * step)
        on_change()

    variable.trace_add("write", show)
    show()
    ttk.Label(grid, text=text, width=ROW_LABEL).grid(row=index, column=0, sticky="w")
    scale = ttk.Scale(grid, from_=limits[0], to=limits[1], variable=variable, length=px(240),
                      command=moved)
    scale.grid(row=index, column=1, sticky="ew", padx=px(10), pady=px(ROW_GAP))
    ttk.Label(grid, textvariable=shown, width=ROW_VALUE, anchor="e").grid(row=index, column=2)
    return scale


def switch(parent, text, variable, command, px, hint=None):
    """Chave com a mesma posição e a mesma legenda em todas as abas."""
    toggle = ttk.Checkbutton(parent, text=text, variable=variable, style="Switch.TCheckbutton",
                             command=command)
    toggle.pack(anchor="w", pady=px(ROW_GAP))
    if hint:
        caption(parent, hint, px)
    return toggle


def caption(parent, text, px):
    label = ttk.Label(parent, text=text, style="Caption.TLabel", wraplength=px(480))
    label.pack(anchor="w", pady=(px(ROW_GAP), 0))
    return label


def button_grid(app, parent, items, px, columns=2):
    """Botões do mesmo tamanho: items = [(texto, ícone, comando)]."""
    grid = ttk.Frame(parent)
    grid.pack(fill="x")
    grid.columnconfigure(tuple(range(columns)), weight=1, uniform="buttons")
    made = []
    for index, (text, name, command) in enumerate(items):
        made.append(button(app, grid, text, name, command, px))
        made[-1].grid(row=index // columns, column=index % columns, sticky="ew",
                      padx=px(3), pady=px(3))
    return made


def icon(app, name, size):
    """Desenha um ícone do Segoe MDL2 na cor do texto do tema."""
    if (name, size) in app.icons:  # telas remontadas reaproveitam a imagem
        return app.icons[name, size]
    color = "#f5f5f5" if app.theme == "dark" else "#1c1c1c"
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glyphs = ImageFont.truetype("segmdl2.ttf", size)
    ImageDraw.Draw(image).text((size / 2, size / 2), ICONS[name], font=glyphs, fill=color, anchor="mm")
    photo = ImageTk.PhotoImage(image, master=app.root)
    app.icons[name, size] = photo  # o Tk não guarda a referência da imagem
    return photo


def button(app, parent, text, name, command, px, style="TButton"):
    return ttk.Button(parent, text=f"  {text}", image=icon(app, name, px(16)),
                      compound="left", command=command, style=style)


def card(page, title, px):
    ttk.Label(page, text=title, style="BodyStrong.TLabel").pack(anchor="w", pady=(px(8), px(3)))
    box = ttk.Frame(page, style="Card.TFrame", padding=px(10))
    box.pack(fill="x")
    return box
