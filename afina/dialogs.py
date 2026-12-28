"""Janelas auxiliares: comparação às cegas e teste de audição."""
import random
import tempfile
import tkinter as tk
import winsound
from pathlib import Path
from tkinter import filedialog, ttk

from . import demo, dsp, hearing, popups, profiles


APPLY_MS = 150  # tempo para o APO trocar o filtro antes de o trecho começar


class BlindCompare(popups.Window):
    def __init__(self, app, clip):
        super().__init__(app.root, "Comparação às cegas")
        self.app, self.order, self.score = app, [], {}
        self.pending = None
        self.demo_clip = self.clip = clip
        names = list(app.state.profiles)
        self.first, self.second = tk.StringVar(value=names[0]), tk.StringVar(value=names[-1])
        ttk.Label(self.body, text="Modos a comparar", style="BodyStrong.TLabel").pack(anchor="w")
        pair = ttk.Frame(self.body)
        pair.pack(fill="x", pady=(self.px(8), 0))
        for side, var in zip(("left", "right"), (self.first, self.second)):
            ttk.Combobox(pair, textvariable=var, values=names, state="readonly",
                         width=14).pack(side=side)
        ttk.Button(self.body, text="Começar / nova rodada", style="Accent.TButton",
                   command=self.shuffle).pack(fill="x", pady=self.px(12))
        card = ttk.Frame(self.body, style="Card.TFrame", padding=self.px(10))
        card.pack(fill="x")
        card.columnconfigure((0, 1), weight=1, uniform="vote")
        for index, label in enumerate("XY"):
            ttk.Button(card, text=f"Ouvir {label}", command=lambda i=index: self.play(i)).grid(
                row=index, column=0, sticky="ew", padx=self.px(3), pady=self.px(3))
            ttk.Button(card, text=f"Prefiro {label}", command=lambda i=index: self.vote(i)).grid(
                row=index, column=1, sticky="ew", padx=self.px(3), pady=self.px(3))
        self.result = ttk.Label(self.body, justify="center", wraplength=self.px(320),
                                text="X e Y tocam o mesmo trecho, do começo.")
        self.result.pack(pady=self.px(12))
        ttk.Button(self.body, text="Parar", command=self.stop).pack(side="left")
        ttk.Button(self.body, text="Usar meu arquivo WAV", command=self.choose).pack(side="right")
        self.present()

    def shuffle(self):
        pair = [self.first.get(), self.second.get()]
        if pair[0] == pair[1]:
            popups.info(self, "Escolha dois modos diferentes")
            return
        random.shuffle(pair)
        self.order = pair
        self.play(0)

    def play(self, index):
        if not self.order:
            return
        chosen = [self.app.state.profiles[n] for n in self.order]
        filters = [profiles.filters_of(p, self.app.state.strength / 100) for p in chosen]
        offsets = dsp.matched_offsets(filters[0], dsp.safe_preamp(filters[0]),
                                      filters[1], dsp.safe_preamp(filters[1]))
        self.stop()
        self.app.preview(chosen[index], offsets[index])
        self.pending = self.after(APPLY_MS, self.start_clip)

    def start_clip(self):
        self.pending = None
        try:
            if self.clip == self.demo_clip:
                demo.ensure_demo(self.clip)  # normalmente já ficou pronto na abertura
            winsound.PlaySound(str(self.clip), winsound.SND_FILENAME | winsound.SND_ASYNC
                               | winsound.SND_LOOP | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError):
            popups.info(self, "Não consegui tocar esse arquivo")

    def stop(self):
        if self.pending:
            self.after_cancel(self.pending)
            self.pending = None
        winsound.PlaySound(None, 0)

    def choose(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Áudio WAV", "*.wav")])
        if path:
            self.stop()
            self.clip = Path(path)

    def vote(self, index):
        if not self.order:
            return
        name = self.order[index]
        self.score = {**self.score, name: self.score.get(name, 0) + 1}
        self.order = []
        self.stop()
        placar = ", ".join(f"{n}: {v}" for n, v in self.score.items())
        self.result.config(text=f"Você escolheu {name}.\nPlacar: {placar}")
        self.app.preview(None)

    def close(self):
        self.stop()
        self.app.preview(None)
        self.destroy()


class HearingWizard(popups.Window):
    STEP_UP, STEP_DOWN = 5, 10

    def __init__(self, app):
        super().__init__(app.root, "Teste de audição")
        self.app, self.band, self.level, self.results = app, 0, hearing.START_DBFS, []
        self.was_heard = False
        self.tone = Path(tempfile.gettempdir()) / "afina-tom.wav"
        ttk.Label(self.body, wraplength=self.px(340), text=(
            "Use fone, em silêncio, com o volume do Windows em 30% e sem mexer nele.\n"
            "Os tons começam baixos. Não é um exame médico.")).pack(anchor="w")
        self.status = ttk.Label(self.body, style="BodyStrong.TLabel", wraplength=self.px(340))
        self.status.pack(anchor="w", pady=self.px(12))
        for text, style, command in (("Ouvi", "Accent.TButton", lambda: self.answer(True)),
                                     ("Não ouvi", "TButton", lambda: self.answer(False)),
                                     ("Tocar de novo", "TButton", self.play)):
            ttk.Button(self.body, text=text, style=style, command=command).pack(
                fill="x", pady=self.px(3))
        app.preview(profiles.Profile(), plain=True)  # tons sem nenhum ajuste
        self.show()
        self.present()

    def show(self):
        self.status.config(text=f"Frequência {self.band + 1} de {len(dsp.BANDS)}: "
                                f"{dsp.BANDS[self.band]} Hz. Clique em Tocar de novo para ouvir.")

    def play(self):
        hearing.write_tone(self.tone, dsp.BANDS[self.band], self.level)
        winsound.PlaySound(str(self.tone), winsound.SND_FILENAME | winsound.SND_ASYNC)

    def answer(self, heard):
        """Desce enquanto ouve; o limiar é o primeiro nível ouvido ao voltar a subir."""
        if heard and self.was_heard is not None and self.level > hearing.MIN_DBFS:
            self.was_heard = True
            self.level = max(hearing.MIN_DBFS, self.level - self.STEP_DOWN)
        elif heard:
            return self.next_band(self.level)
        elif self.level >= hearing.MAX_DBFS:
            return self.next_band(None)
        else:
            self.was_heard = None if self.was_heard else self.was_heard
            self.level = min(hearing.MAX_DBFS, self.level + self.STEP_UP)
        self.play()

    def next_band(self, threshold):
        self.results = [*self.results, threshold]
        self.band, self.level, self.was_heard = self.band + 1, hearing.START_DBFS, False
        if self.band < len(dsp.BANDS):
            self.show()
            self.play()
            return
        previous = self.app.state.profiles.get("Meu ouvido", profiles.Profile())
        self.app.add_profile("Meu ouvido", profiles.replace(
            previous, gains=hearing.compensation(self.results)))
        popups.info(self, "Perfil 'Meu ouvido' criado")
        self.close()

    def close(self):
        winsound.PlaySound(None, 0)
        self.app.preview(None)
        self.destroy()


class ProgramPicker(popups.Window):
    """Escolhe um dos programas abertos; devolve o .exe em `result`."""

    def __init__(self, app, mode, programs):
        super().__init__(app.root, "Programa")
        self.app, self.result = app, None
        body = self.body
        ttk.Label(body, text=f"Usar o modo '{mode}' quando este programa estiver na frente:",
                  wraplength=self.px(360)).pack(anchor="w", pady=(0, self.px(8)))
        self.tree = ttk.Treeview(body, show="tree", height=10, selectmode="browse")
        self.tree.column("#0", width=self.px(380))
        self.tree.pack(fill="x")
        for exe, title in programs:
            self.tree.insert("", "end", iid=exe, text=f"{exe}  —  {title[:40]}")
        self.tree.bind("<Double-1>", lambda _: self.accept())
        self.bind("<Return>", lambda _: self.accept())
        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(self.px(12), 0))
        ttk.Button(buttons, text="Digitar o nome", command=self.type_name).pack(side="left")
        ttk.Button(buttons, text="Cancelar", command=self.close).pack(side="right")
        ttk.Button(buttons, text="Usar", style="Accent.TButton",
                   command=self.accept).pack(side="right", padx=self.px(8))

    def accept(self):
        if self.tree.selection():
            self.result = self.tree.selection()[0]
            self.destroy()

    def type_name(self):
        typed = popups.ask_text(self, "Nome do programa", "Exemplo: spotify.exe")
        name = (typed or "").strip().lower()
        if name and self.winfo_exists():
            self.result = name if name.endswith(".exe") else f"{name}.exe"
            self.destroy()
        elif self.winfo_exists():
            self.grab_set()  # a caixa de texto levou o modo modal ao fechar
            self.focus_force()

    def ask(self):
        self.present()
        self.grab_set()
        self.focus_force()
        self.wait_window()
        return self.result
