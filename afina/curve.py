"""Gráfico da curva: o que modo, intensidade e correção do fone fazem juntos."""
import math
import tkinter as tk

from . import dsp, spectrum

LOW, HIGH, LIMIT_DB, POINTS = 20, 20000, 18, 120
COLORS = {"dark": ("#2b2b2b", "#454545", "#a0a0a0", "#57c8ff", "#3c5a6b"),
          "light": ("#fbfbfb", "#dddddd", "#606060", "#005fb8", "#b9d3ec")}


class Curve(tk.Canvas):
    def __init__(self, parent, theme, px):
        background, self.grid_color, self.text_color, self.line_color, self.bar_color = COLORS[theme]
        self.px, self.size = px, (px(470), px(96))
        super().__init__(parent, width=self.size[0], height=self.size[1], bg=background,
                         highlightthickness=0)
        self.filters = None

    def _x(self, frequency):
        left = self.px(30)
        return left + (self.size[0] - left - self.px(6)) * math.log(frequency / LOW) / math.log(HIGH / LOW)

    def _y(self, db):
        height = self.size[1]
        clipped = max(-LIMIT_DB, min(LIMIT_DB, db))
        return height / 2 - clipped / LIMIT_DB * (height / 2 - self.px(10))

    def draw(self, filters):
        if filters == self.filters:
            return
        self.filters = list(filters)
        self.delete("all")
        for db in (-12, 0, 12):
            self.create_line(self._x(LOW), self._y(db), self._x(HIGH), self._y(db), fill=self.grid_color)
            self.create_text(self.px(26), self._y(db), text=f"{db:+d}" if db else "0", anchor="e",
                             fill=self.text_color, font="SunValleyCaptionFont")
        for frequency in (100, 1000, 10000):
            self.create_line(self._x(frequency), 0, self._x(frequency), self.size[1], fill=self.grid_color)
        points = []
        for i in range(POINTS):
            frequency = LOW * (HIGH / LOW) ** (i / (POINTS - 1))
            points += [self._x(frequency), self._y(dsp.response_db(filters, frequency))]
        self.create_line(*points, fill=self.line_color, width=self.px(2), smooth=True, tags="curve")

    def bars(self, heights):
        """Som ao vivo atrás da curva; lista vazia apaga."""
        self.delete("live")
        for index, height in enumerate(heights):
            if height <= 0.02:
                continue
            low, high = spectrum.edges(index)
            self.create_rectangle(self._x(low) + 1, self.size[1] * (1 - height), self._x(high) - 1,
                                  self.size[1], fill=self.bar_color, width=0, tags="live")
        if self.find_withtag("curve"):  # a curva pode ainda não ter sido desenhada
            self.tag_lower("live", "curve")
