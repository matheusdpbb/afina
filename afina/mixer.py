"""Tela do mixer: saídas, programas e microfones."""
import logging
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from . import apo, audio, icons, profiles, rules
from .dropdown import simple
from .widgets import button, caption, card, icon

LIST_MS, METER_MS = 1500, 80
ICON_SIDE, METER_HEIGHT, NAME_LIMIT = 20, 4, 44
SYSTEM_DEFAULT = "Padrão do Windows"
NO_CORRECTION = "Escolher o fone"
METER_COLORS = {"dark": ("#3a3a3a", "#57c8ff"), "light": ("#dddddd", "#005fb8")}
log = logging.getLogger("Afina")


def short(text: str, limit: int = NAME_LIMIT) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


class MixerPage:
    def __init__(self, app, parent, px):
        self.app, self.px, self.audio = app, px, audio.Mixer()
        self.outputs, self.signature, self.rows, self.combos, self.images = [], None, [], [], []
        self.dragging, self.pictures = False, {}
        self.canvas = tk.Canvas(parent, highlightthickness=0, borderwidth=0, width=1, height=1,
                                bg=ttk.Style().lookup("TFrame", "background"))
        scroll = ttk.Scrollbar(parent, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scroll = scroll
        self.body = ttk.Frame(self.canvas, padding=(px(4), 0, px(8), px(8)))
        window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: (
            self.canvas.itemconfigure(window, width=e.width), self._fit_scroll()))
        self.body.bind("<Configure>", lambda _: self._fit_scroll())
        self.canvas.bind("<Enter>", lambda _: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda _: self.canvas.unbind_all("<MouseWheel>"))

    def _fit_scroll(self):
        """A barra de rolagem só aparece quando o conteúdo não cabe."""
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        if self.body.winfo_reqheight() > self.canvas.winfo_height():
            self.scroll.pack(side="right", fill="y", before=self.canvas)
        else:
            self.scroll.pack_forget()
            self.canvas.yview_moveto(0)

    def _wheel(self, event):
        if self.body.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-event.delta // 120, "units")

    def start(self):
        self._list_loop()
        self._meter_loop()

    @property
    def visible(self) -> bool:
        return self.app.page.get() == "mixer" and self.app.root.state() == "normal"

    def close_lists(self):
        for combo in self.combos:
            combo.close()

    # ---------- montagem ----------
    def update(self, force=False):
        """Relê o áudio; só remonta a tela se algo mudou."""
        if self.dragging or any(combo.popup for combo in self.combos):
            return
        outputs, inputs, apps = self.audio.refresh()
        self.outputs = outputs
        routes = tuple(self.audio.app_output(a) for a in apps)
        state = self.app.state
        signature = (tuple(outputs), tuple(inputs), tuple(apps), routes, state.remember,
                     str(state.devices), state.selected, state.headphone, tuple(state.profiles),
                     self.app.device)
        if signature == self.signature and not force:
            return
        self.signature = None
        self._build(outputs, inputs, apps, routes)
        self.signature = signature  # só depois: uma montagem pela metade é refeita

    def _build(self, outputs, inputs, apps, routes):
        self.close_lists()
        for child in self.body.winfo_children():
            child.destroy()
        self.rows, self.combos, self.images = [], [], []
        px = self.px
        self.chevron = self._keep(icon(self.app, "seta", px(10)))
        box = card(self.body, "Saídas", px)
        for number, device in enumerate(outputs):
            self._output(box, device, number)
        if not self.app.state.remember:
            self._hint(box, "Ligue \"Cada aparelho lembra o seu som\" para escolher um som por saída.")
        box = card(self.body, "Programas", px)
        for app, route in zip(apps, routes):
            self._program(box, app, route, outputs)
        if not apps:
            ttk.Label(box, text="Nenhum programa com som agora.").pack(anchor="w")
        else:
            self._hint(box, "A saída de cada programa é guardada pelo Windows. Se o programa "
                            "não mudar na hora, pause e toque de novo.")
        box = card(self.body, "Microfones", px)
        for device in inputs:
            self._input(box, device)

    def _hint(self, box, text):
        caption(box, text, self.px).config(wraplength=self.px(440))  # o mixer é mais estreito

    def _keep(self, image):
        self.images.append(image)
        return image

    def _block(self, box, title, picture=None, badge=None):
        block = ttk.Frame(box)
        block.pack(fill="x", pady=(self.px(2), self.px(8)))
        head = ttk.Frame(block)
        head.pack(fill="x")
        ttk.Label(head, text=title, image=picture or "", compound="left",
                  style="BodyStrong.TLabel" if badge else "TLabel").pack(side="left")
        return block, head

    def _level(self, block, get_volume, set_volume, get_muted, set_muted, get_peak):
        """Barra de volume, botão de mudo e medidor."""
        px = self.px
        row = ttk.Frame(block)
        row.pack(fill="x", pady=(px(2), 0))
        level, shown = tk.DoubleVar(value=get_volume() * 100), tk.StringVar()
        level.trace_add("write", lambda *_: shown.set(f"{round(level.get())}%"))
        level.set(level.get())
        mute = ttk.Button(row, width=8, text="Mudo" if get_muted() else "Som",
                          style="Accent.TButton" if get_muted() else "TButton")

        def toggle():
            muted = not get_muted()
            set_muted(muted)
            mute.config(text="Mudo" if muted else "Som",
                        style="Accent.TButton" if muted else "TButton")

        mute.config(command=self._safe(toggle))
        mute.pack(side="left")
        ttk.Label(row, textvariable=shown, width=5, anchor="e").pack(side="right")
        scale = ttk.Scale(row, from_=0, to=100, variable=level,
                          command=self._safe(lambda v: set_volume(float(v) / 100)))
        scale.pack(side="left", fill="x", expand=True, padx=(px(8), px(4)))
        scale.bind("<ButtonPress-1>", lambda _: setattr(self, "dragging", True), add="+")
        scale.bind("<ButtonRelease-1>", lambda _: setattr(self, "dragging", False), add="+")
        back, front = METER_COLORS[self.app.theme]
        meter = tk.Canvas(block, height=px(METER_HEIGHT), bg=back, highlightthickness=0)
        meter.pack(fill="x", pady=(px(4), 0))
        bar = meter.create_rectangle(0, 0, 0, px(METER_HEIGHT), fill=front, width=0)
        self.rows.append((meter, bar, get_peak, level, get_volume))

    def _safe(self, action):
        def run(*args):
            try:
                action(*args)
            except Exception:  # o programa ou o aparelho sumiu: a próxima leitura corrige
                log.warning("Controle do mixer falhou", exc_info=True)
                self.signature = None
        return run

    def _output(self, box, device, number):
        px, sound = self.px, self.audio
        block, head = self._block(box, short(device.name), badge=device.default)
        if device.default:
            ttk.Label(head, text="em uso", style="Caption.TLabel").pack(side="right")
        else:
            ttk.Button(head, text="Usar esta", command=self._safe(
                lambda: self._switch(device.id))).pack(side="right")
        self._level(block, lambda: sound.device_volume(device.id),
                    lambda v: sound.set_device_volume(device.id, v),
                    lambda: sound.device_muted(device.id),
                    lambda m: sound.set_device_muted(device.id, m),
                    lambda: sound.device_peak(device.id))
        if not self.app.state.remember:
            return
        saved = self.app.sound_of(device.name)
        row = ttk.Frame(block)
        row.pack(fill="x", pady=(px(6), 0))
        ttk.Label(row, text="Som:").pack(side="left", padx=(0, px(6)))
        current = apo.device_pattern(device.name) == apo.device_pattern(self.app.device)
        modes = [n for n in self.app.state.profiles
                 if current or n != profiles.CUSTOM or saved.selected == n]
        variable = tk.StringVar(value=saved.selected if saved.selected in modes else modes[0])
        self._list(row, variable, modes, 13,
                   lambda name, d=device.name: self.app.set_for_device(d, selected=name))
        button(self.app, row, short(saved.headphone or NO_CORRECTION, 24), "fone",
               lambda d=device.name: self.app.choose_headphone(d), px).pack(side="right")

    def _list(self, row, variable, names, width, on_select):
        combo = simple(row, variable, names, self.app.theme, self.px, self.chevron,
                       lambda name: self.app.root.after_idle(on_select, name), width=width)
        combo.button.pack(side="left")
        combo.keep = variable  # o Tk não guarda a variável
        self.combos.append(combo)

    def _program(self, box, app, route, outputs):
        px, sound = self.px, self.audio
        if app.path not in self.pictures:
            image = icons.of_program(app.path)
            self.pictures[app.path] = image and ImageTk.PhotoImage(
                image.resize((px(ICON_SIDE), px(ICON_SIDE)), Image.LANCZOS), master=self.app.root)
        name = app.name if app.name == audio.SYSTEM_SOUNDS else rules.display_name(app.name)
        picture = self.pictures[app.path]
        block, head = self._block(box, f"  {short(name, 28)}" if picture else short(name, 28), picture)
        if app.pid and sound.router.available:
            names = {SYSTEM_DEFAULT: ""}
            for output in outputs:  # nomes iguais depois de cortados ganham número
                label, number = short(output.name, 34), 2
                while label in names:
                    label, number = f"{short(output.name, 30)} ({number})", number + 1
                names[label] = output.id
            chosen = next((n for n, i in names.items() if i == route), SYSTEM_DEFAULT)
            right = ttk.Frame(head)
            right.pack(side="right")
            self._list(right, tk.StringVar(value=chosen), list(names), 26,
                       lambda label, a=app, n=names: self._route(a, n[label]))
        self._level(block, lambda: sound.app_volume(app.name),
                    lambda v: sound.set_app_volume(app.name, v),
                    lambda: sound.app_muted(app.name),
                    lambda m: sound.set_app_muted(app.name, m),
                    lambda: sound.app_peak(app.name))

    def _input(self, box, device):
        sound = self.audio
        block, head = self._block(box, short(device.name), badge=device.default)
        if device.default:
            ttk.Label(head, text="em uso", style="Caption.TLabel").pack(side="right")
        else:
            ttk.Button(head, text="Usar este", command=self._safe(
                lambda: self._switch(device.id))).pack(side="right")
        self._level(block, lambda: sound.device_volume(device.id),
                    lambda v: sound.set_device_volume(device.id, v),
                    lambda: sound.device_muted(device.id),
                    lambda m: sound.set_device_muted(device.id, m),
                    lambda: sound.device_peak(device.id))

    def _switch(self, device_id):
        self.audio.make_default(device_id)
        self.signature = None
        self.app.root.after(200, self._safe(self.update))

    def _route(self, app, device_id):
        if not self.audio.set_app_output(app, device_id):
            self.app.toast.show("O Windows recusou essa troca")
        self.signature = None
        self.update()

    # ---------- atualização ----------
    def _list_loop(self):
        try:
            if self.visible:
                self.update()
        except Exception:
            log.exception("Falha ao listar o áudio")
        self.app.root.after(LIST_MS, self._list_loop)

    def _meter_loop(self):
        if self.visible:
            for meter, bar, get_peak, level, get_volume in self.rows:
                try:
                    meter.coords(bar, 0, 0, meter.winfo_width() * min(1.0, get_peak()),
                                 self.px(METER_HEIGHT))
                    volume = get_volume() * 100  # mudou pelo teclado ou outro programa
                    if not self.dragging and abs(volume - level.get()) >= 1:
                        level.set(volume)
                except Exception:  # sumiu: remonta na próxima leitura
                    self.signature = None
        self.app.root.after(METER_MS, self._meter_loop)
