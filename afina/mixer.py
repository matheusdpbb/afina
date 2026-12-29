"""Mesa de som: um canal por saída, programa ou microfone, e os ajustes do escolhido."""
import logging
import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from PIL import Image, ImageTk

from . import apo, audio, icons, profiles, rules
from .channel import STRIP_WIDTH, Strip, glyph_of, short_name
from .dropdown import simple
from .widgets import button, caption, icon

LIST_MS, METER_MS, PROGRAM_ICON = 1500, 80, 24
SYSTEM_DEFAULT = "Padrão do Windows"
SECTIONS = (("output", "Saídas"), ("app", "Programas"), ("input", "Microfones"))
log = logging.getLogger("Afina")


@dataclass(frozen=True)
class Control:
    get_volume: object
    set_volume: object
    get_muted: object
    set_muted: object
    get_peak: object

    @classmethod
    def of(cls, sound, key, kind):
        kind = "app" if kind == "app" else "device"
        return cls(*(lambda *a, f=getattr(sound, name): f(key, *a) for name in (
            f"{kind}_volume", f"set_{kind}_volume", f"{kind}_muted", f"set_{kind}_muted",
            f"{kind}_peak")))


class MixerPage:
    def __init__(self, app, parent, px):
        self.app, self.px, self.audio = app, px, audio.Mixer()
        self.outputs, self.inputs, self.apps, self.routes = [], [], [], ()
        self.signature, self.strips, self.combos, self.pictures = None, {}, [], {}
        self.section = tk.StringVar(value="output")
        self.selected = {}  # seção -> canal escolhido
        bar = ttk.Frame(parent)
        bar.pack(pady=(px(4), px(10)))
        for name, title in SECTIONS:
            ttk.Radiobutton(bar, text=title, value=name, variable=self.section, width=11,
                            style="Toggle.TButton",
                            command=lambda: self.update(force=True)).pack(side="left", padx=px(2))
        self._build_desk(parent)
        self.inspector = ttk.Frame(parent, style="Card.TFrame", padding=px(14))
        self.inspector.pack(fill="x", pady=(px(10), 0))

    def _build_desk(self, parent):
        """Faixa de canais, com rolagem para o lado quando não cabem."""
        holder = ttk.Frame(parent)
        holder.pack(fill="x")
        self.canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0, width=1, height=1,
                                bg=ttk.Style().lookup("TFrame", "background"))
        self.scroll = ttk.Scrollbar(holder, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.scroll.set)
        self.canvas.pack(fill="x")
        self.desk = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window((0, 0), window=self.desk, anchor="nw")
        self.canvas.bind("<Configure>", lambda _: self._fit())
        self.desk.bind("<Configure>", lambda _: self._fit())
        # A roda rola a mesa; sobre um controle de volume ela muda o volume (ele barra o resto).
        self.canvas.bind("<Enter>", lambda _: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda _: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, event):
        if self.desk.winfo_reqwidth() > self.canvas.winfo_width():
            self.canvas.xview_scroll(-event.delta // 120, "units")

    def _fit(self):
        wanted, room = self.desk.winfo_reqwidth(), self.canvas.winfo_width()
        self.canvas.coords(self.window, max(0, (room - wanted) // 2), 0)  # poucos ficam no meio
        height = self.desk.winfo_reqheight()
        # A área começa sempre em zero: senão a rolagem guarda o recuo do centro.
        self.canvas.configure(height=height, scrollregion=(0, 0, max(wanted, room), height))
        if wanted > room > 1:
            self.scroll.pack(fill="x")
        else:
            self.scroll.pack_forget()
            self.canvas.xview_moveto(0)

    def start(self):
        self._list_loop()
        self._meter_loop()

    @property
    def visible(self) -> bool:
        return self.app.page.get() == "mixer" and self.app.root.state() == "normal"

    def close_lists(self):
        for combo in self.combos:
            combo.close()

    # ---------- leitura e montagem ----------
    def update(self, force=False):
        """Relê o áudio; só remonta a mesa se algo mudou."""
        if any(s.dragging for s in self.strips.values()) or any(c.popup for c in self.combos):
            return
        self.outputs, self.inputs, self.apps = self.audio.refresh()
        self.routes = tuple(self.audio.app_output(a) for a in self.apps)
        state = self.app.state
        signature = (self.section.get(), tuple(self.outputs), tuple(self.inputs), tuple(self.apps),
                     self.routes, state.remember, str(state.devices), state.selected,
                     state.headphone, tuple(state.profiles), self.app.device)
        if signature == self.signature and not force:
            return
        self.signature = None
        self._build_strips()
        self.signature = signature  # só depois: uma montagem pela metade é refeita

    def _items(self) -> dict:
        """Canais da seção aberta: chave -> (título, ícone, desenho, selo, item)."""
        section = self.section.get()
        if section == "app":
            return {a.name: (rules.display_name(a.name) if a.name != audio.SYSTEM_SOUNDS else a.name,
                             self._picture(a.path), "programa", "", a) for a in self.apps}
        devices = self.outputs if section == "output" else self.inputs
        return {d.id: (short_name(d.name), None, "microfone" if section == "input" else
                       glyph_of(d.name), "em uso" if d.default else "", d) for d in devices}

    def _picture(self, path):
        if path not in self.pictures:
            image, side = icons.of_program(path), self.px(PROGRAM_ICON)
            self.pictures[path] = image and ImageTk.PhotoImage(
                image.resize((side, side), Image.LANCZOS), master=self.app.root)
        return self.pictures[path]

    def _build_strips(self):
        self.close_lists()
        for child in self.desk.winfo_children():
            child.destroy()
        self.strips, section = {}, self.section.get()
        self.canvas.xview_moveto(0)
        items = self._items()
        for column in range(self.desk.grid_size()[0]):
            self.desk.columnconfigure(column, minsize=0, uniform="")
        for column, (key, (title, picture, glyph, badge, item)) in enumerate(items.items()):
            strip = Strip(self.desk, self.app, self.px, title, picture, glyph,
                          Control.of(self.audio, key, section),
                          lambda k=key: self.select(k), lambda k=key: self._use(k))
            strip.set_badge(badge)
            strip.grid(row=0, column=column, sticky="nsew", padx=self.px(3))
            self.desk.columnconfigure(column, uniform="strips",
                                      minsize=self.px(STRIP_WIDTH + 6))
            self.strips[key] = strip
        if not items:
            ttk.Label(self.desk, text="Nenhum programa tocando agora." if section == "app"
                      else "Nenhum aparelho encontrado.").grid(row=0, column=0, pady=self.px(40))
        current = self.selected.get(section)
        if current not in items:
            current = next((k for k, v in items.items() if v[3]), next(iter(items), None))
        self.select(current)
        self.app.root.after_idle(self._fit)  # só agora a largura nova está calculada

    def select(self, key):
        section = self.section.get()
        changed = key != self.selected.get(section) or not self.signature
        self.selected[section] = key
        for name, strip in self.strips.items():
            strip.select(name == key)
        if changed:
            self.app.root.after_idle(self._inspect)

    # ---------- ajustes do canal escolhido ----------
    def _inspect(self):
        self.close_lists()
        for child in self.inspector.winfo_children():
            child.destroy()
        self.combos = []
        section, key = self.section.get(), self.selected.get(self.section.get())
        items = self._items()
        if key not in items:
            ttk.Label(self.inspector, text="Toque algo para ver o canal aqui.").pack(anchor="w")
            return
        title, *_, item = items[key]
        ttk.Label(self.inspector, text=title if section == "app" else item.name,
                  style="BodyStrong.TLabel", wraplength=self.px(470)).pack(anchor="w")
        {"output": self._output_panel, "app": self._app_panel,
         "input": self._input_panel}[section](item)

    def _row(self, label):
        row = ttk.Frame(self.inspector)
        row.pack(fill="x", pady=(self.px(10), 0))
        ttk.Label(row, text=label, width=8).pack(side="left")
        return row

    def _list(self, row, value, names, width, on_select):
        variable = tk.StringVar(value=value)
        combo = simple(row, variable, names, self.app.theme, self.px,
                       icon(self.app, "seta", self.px(10)),
                       lambda name: self.app.root.after_idle(on_select, name), width=width)
        combo.button.pack(side="left", fill="x", expand=True)
        combo.keep = variable  # o Tk não guarda a variável
        self.combos.append(combo)

    def _default_button(self, device, text):
        if not device.default:
            button(self.app, self.inspector, text, "preferir", lambda: self._use(device.id),
                   self.px, "Accent.TButton").pack(fill="x", pady=(self.px(10), 0))

    def _output_panel(self, device):
        if not self.app.state.remember:
            caption(self.inspector, "Ligue \"Cada aparelho lembra o seu som\" (aba Saída) para "
                                    "escolher um som por saída.", self.px)
        else:
            saved = self.app.sound_of(device.name)
            current = apo.device_pattern(device.name) == apo.device_pattern(self.app.device)
            modes = [n for n in self.app.state.profiles
                     if current or n != profiles.CUSTOM or saved.selected == n]
            self._list(self._row("Modo"), saved.selected if saved.selected in modes else modes[0],
                       modes, 20, lambda n: self.app.set_for_device(device.name, selected=n))
            button(self.app, self._row("Fone"), saved.headphone or "Escolher o fone", "fone",
                   lambda: self.app.choose_headphone(device.name), self.px).pack(
                       side="left", fill="x", expand=True)
        self._default_button(device, "Usar esta saída")

    def _app_panel(self, app):
        if not app.pid or not self.audio.router.available:
            caption(self.inspector, "Este som sai sempre na saída padrão.", self.px)
            return
        names = {SYSTEM_DEFAULT: ""}
        for output in self.outputs:  # nomes iguais ganham número
            label, number = short_name(output.name), 2
            while label in names:
                label, number = f"{short_name(output.name)} ({number})", number + 1
            names[label] = output.id
        route = dict(zip((a.name for a in self.apps), self.routes)).get(app.name, "")
        chosen = next((n for n, i in names.items() if i == route), SYSTEM_DEFAULT)
        self._list(self._row("Sai em"), chosen, list(names), 30,
                   lambda label: self._route(app, names[label]))
        caption(self.inspector, "O Windows guarda essa escolha. Se não mudar na hora, pause e "
                                "toque de novo.", self.px)

    def _input_panel(self, device):
        if device.default:
            caption(self.inspector, "É o microfone em uso. O tratamento de voz fica em "
                                    "Equalizador > Microfone.", self.px)
        self._default_button(device, "Usar este microfone")

    def _use(self, key):
        """Torna o aparelho o padrão (botão ou duplo clique)."""
        if self.section.get() == "app":
            return
        try:
            self.audio.make_default(key)
        except Exception:
            log.warning("Não foi possível trocar o aparelho", exc_info=True)
            self.app.toast.show("O Windows recusou essa troca")
            return
        self.app.root.after(200, lambda: self.update(force=True))

    def _route(self, app, device_id):
        if not self.audio.set_app_output(app, device_id):
            self.app.toast.show("O Windows recusou essa troca")
        self.update(force=True)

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
            for strip in self.strips.values():
                if not (strip.tick() and strip.sync()):  # sumiu: remonta na próxima leitura
                    self.signature = None
        self.app.root.after(METER_MS, self._meter_loop)
