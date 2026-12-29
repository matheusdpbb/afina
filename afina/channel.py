"""Um canal da mesa: ícone, nome, controle vertical com medidor, volume e mudo."""
import logging
import re
import tkinter as tk

from .dropdown import COLORS
from .widgets import icon

FADER_WIDTH, FADER_HEIGHT, PAD = 44, 300, 14
TRACK, FILL, KNOB_W, KNOB_H = 12, 4, 34, 14
STRIP_WIDTH, MUTE_SIZE, ICON_SIZE = 116, 36, 24
STEP = 0.02
SHADES = {"dark": ("#1c1c1c", "#2d5366", "#f5f5f5"), "light": ("#e4e4e4", "#a9cdea", "#ffffff")}
GENERIC = ("fones de ouvido", "alto-falantes", "alto-falante", "microfone", "headset",
           "speakers", "headphones", "microphone", "line in", "entrada")
log = logging.getLogger("Afina")


def short_name(full: str) -> str:
    """'Alto-falantes (4- Echo Dot)' -> 'Echo Dot'; 'Odyssey G5 (NVIDIA ...)' -> 'Odyssey G5'."""
    match = re.match(r"^(.*?)\s*\((.*)\)\s*$", full)
    if not match:
        return full
    outer, inner = match.groups()
    if outer.lower() not in GENERIC:
        return outer
    return re.sub(r"^\d+- |\s+-\s+Find My$", "", inner)


def glyph_of(full: str) -> str:
    lower = full.lower()
    if "fone" in lower and "alto-falante" not in lower or "headset" in lower or "headphone" in lower:
        return "fone"
    return "monitor" if "nvidia" in lower or "hdmi" in lower or "amd high" in lower else "caixa"


def position_of(level: float, height: int, pad: int) -> float:
    return height - pad - level * (height - 2 * pad)


def level_at(y: float, height: int, pad: int) -> float:
    return max(0.0, min(1.0, (height - pad - y) / (height - 2 * pad)))


class Strip(tk.Frame):
    """`control` tem get_volume, set_volume, get_muted, set_muted e get_peak."""

    def __init__(self, parent, app, px, title, picture, badge, control, on_select, on_open):
        theme = app.theme
        self.colors, self.px, self.control = COLORS[theme], px, control
        self.track, self.meter, self.knob = SHADES[theme]
        bg = self.colors["bg"]
        super().__init__(parent, bg=bg, width=px(STRIP_WIDTH))
        self.on_select, self.dragging, self.volume, self.muted, self.peak = on_select, False, 0.0, False, 0.0
        self.mark = tk.Frame(self, height=px(3), bg=bg)
        self.mark.pack(fill="x")
        image = picture or icon(app, badge, px(ICON_SIZE))
        parts = [tk.Label(self, image=image, bg=bg, height=px(ICON_SIZE + 6))]
        parts[0].pack(pady=(px(8), px(4)))
        parts.append(tk.Label(self, text=title, bg=bg, fg=self.colors["text"], height=2,
                              wraplength=px(STRIP_WIDTH - 10), font="SunValleyCaptionFont",
                              anchor="n", justify="center"))
        parts[-1].pack(fill="x", padx=px(4))
        self.fader = tk.Canvas(self, width=px(FADER_WIDTH), height=px(FADER_HEIGHT), bg=bg,
                               highlightthickness=1, highlightbackground=bg,
                               highlightcolor=self.colors["accent"], takefocus=1, cursor="hand2")
        self.fader.pack(pady=px(6))
        self.value = tk.Label(self, bg=bg, fg=self.colors["text"], font="SunValleyBodyStrongFont")
        self.value.pack()
        self.speaker, self.silent = icon(app, "som", px(16)), icon(app, "mudo", px(16))
        self.mute = tk.Canvas(self, width=px(MUTE_SIZE), height=px(MUTE_SIZE), bg=bg,
                              highlightthickness=1, highlightbackground=bg,
                              highlightcolor=self.colors["accent"], takefocus=1, cursor="hand2")
        self.mute.pack(pady=px(6))
        self.badge = tk.Label(self, bg=bg, fg=self.colors["accent"], font="SunValleyCaptionFont")
        self.badge.pack(pady=(0, px(8)))
        for widget in (self, *parts, self.badge):
            widget.bind("<Button-1>", lambda _: self.on_select())
            widget.bind("<Double-Button-1>", lambda _: on_open())
        self.fader.bind("<Button-1>", self._press)
        self.fader.bind("<B1-Motion>", self._drag)
        self.fader.bind("<ButtonRelease-1>", lambda _: setattr(self, "dragging", False))
        self.fader.bind("<MouseWheel>", lambda e: self._nudge(STEP if e.delta > 0 else -STEP))
        self.fader.bind("<Up>", lambda _: self._nudge(STEP))
        self.fader.bind("<Down>", lambda _: self._nudge(-STEP))
        self.fader.bind("<FocusIn>", lambda _: self.on_select())
        for sequence in ("<Button-1>", "<space>", "<Return>"):
            self.mute.bind(sequence, lambda _: self.toggle())
        self.sync()

    # ---------- ações ----------
    def _call(self, action, *args):
        try:
            return action(*args)
        except Exception:  # o programa ou o aparelho sumiu: a próxima leitura remonta
            log.warning("Controle do mixer falhou", exc_info=True)
            return None

    def _set(self, level: float):
        self.volume = max(0.0, min(1.0, level))
        self._call(self.control.set_volume, self.volume)
        self.draw()

    def _press(self, event):
        self.fader.focus_set()
        self.on_select()
        self.dragging = True
        self._drag(event)

    def _drag(self, event):
        self._set(level_at(event.y, self.px(FADER_HEIGHT), self.px(PAD)))

    def _nudge(self, step):
        self._set(self.volume + step)
        return "break"

    def toggle(self):
        self._call(self.control.set_muted, not self.muted)
        self.sync()
        return "break"

    # ---------- desenho ----------
    def select(self, chosen: bool):
        self.mark.config(bg=self.colors["accent" if chosen else "bg"])

    def set_badge(self, text: str):
        self.badge.config(text=text)

    def sync(self):
        """Lê volume e mudo de fora (teclado, outro programa)."""
        volume, muted = self._call(self.control.get_volume), self._call(self.control.get_muted)
        if volume is None or muted is None:
            return False
        if not self.dragging:
            self.volume, self.muted = volume, muted
        self.draw()
        return True

    def tick(self):
        peak = self._call(self.control.get_peak)
        if peak is None:
            return False
        self.peak = max(peak, self.peak * 0.8)  # cai suave
        self._draw_meter()
        return True

    def _line(self, level, width, color, tag):
        middle = self.px(FADER_WIDTH) / 2 + 1
        height, pad = self.px(FADER_HEIGHT), self.px(PAD)
        self.fader.create_line(middle, position_of(0, height, pad), middle,
                               position_of(level, height, pad), width=width, fill=color,
                               capstyle="round", tags=tag)

    def _draw_meter(self):
        self.fader.delete("meter")
        # Volume em 0 ou mudo não mostra sinal.
        shown = 0.0 if self.muted else min(1.0, self.peak) * self.volume
        if shown > 0.01:
            self._line(shown, self.px(TRACK), self.meter, "meter")
            self.fader.tag_raise("front")

    def draw(self):
        px = self.px
        height, pad = px(FADER_HEIGHT), px(PAD)
        color = self.colors["muted" if self.muted else "accent"]
        self.fader.delete("all")
        self._line(1.0, px(TRACK), self.track, "back")
        self._line(self.volume, px(FILL), color, "front")
        middle, y = px(FADER_WIDTH) / 2 + 1, position_of(self.volume, height, pad)
        half = px(KNOB_W - KNOB_H) / 2
        self.fader.create_line(middle - half, y, middle + half, y, width=px(KNOB_H),
                               fill=self.knob, capstyle="round", tags="front")
        self.fader.create_line(middle - half, y, middle + half, y, width=px(2), fill=color,
                               tags="front")
        self._draw_meter()
        self.value.config(text="Mudo" if self.muted else f"{round(self.volume * 100)}%",
                          fg=self.colors["muted" if self.muted else "text"])
        size = px(MUTE_SIZE)
        self.mute.delete("all")
        self.mute.create_oval(2, 2, size - 1, size - 1, width=0,
                              fill=self.colors["hover"] if self.muted else self.track)
        self.mute.create_image(size / 2 + 1, size / 2 + 1,
                               image=self.silent if self.muted else self.speaker)
