"""Peças repetidas da interface."""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

from .dropdown import CHEVRON

ICONS = {"fone": "\uE7F6", "parametrico": "\uE9E9", "comparar": "\uE8AB", "audicao": "\uE995",
         "programa": "\uE71D", "limpar": "\uE74D", "volume": "\uE767",
         "salvar": "\uE74E", "microfone": "\uE720", "seta": CHEVRON}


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
    return scale, ttk.Label(parent, textvariable=text, width=5, anchor="center")


def icon(app, name, size):
    """Desenha um ícone do Segoe MDL2 na cor do texto do tema."""
    color = "#f5f5f5" if app.theme == "dark" else "#1c1c1c"
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glyphs = ImageFont.truetype("segmdl2.ttf", size)
    ImageDraw.Draw(image).text((size / 2, size / 2), ICONS[name], font=glyphs, fill=color, anchor="mm")
    photo = ImageTk.PhotoImage(image, master=app.root)
    app.icons.append(photo)  # o Tk não guarda a referência da imagem
    return photo


def button(app, parent, text, name, command, px):
    return ttk.Button(parent, text=f"  {text}", image=icon(app, name, px(16)),
                      compound="left", command=command)


def card(page, title, px):
    ttk.Label(page, text=title, style="BodyStrong.TLabel").pack(anchor="w", pady=(px(8), px(3)))
    box = ttk.Frame(page, style="Card.TFrame", padding=px(10))
    box.pack(fill="x")
    return box
