"""Janelas auxiliares: comparação às cegas e teste de audição."""
import random
import tempfile
import tkinter as tk
import winsound
from pathlib import Path
from tkinter import filedialog, ttk

from . import apo, demo, dsp, duel, hearing, popups, profiles, rules
from .dropdown import simple
from .widgets import button, button_grid, icon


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
        chevron = icon(app, "seta", self.px(10))
        for side, var in zip(("left", "right"), (self.first, self.second)):
            simple(pair, var, names, app.theme, self.px, chevron, width=14).button.pack(side=side)
        button(app, self.body, "Começar / nova rodada", "repetir", self.shuffle, self.px,
               "Accent.TButton").pack(fill="x", pady=self.px(12))
        card = ttk.Frame(self.body, style="Card.TFrame", padding=self.px(10))
        card.pack(fill="x")
        button_grid(app, card, [item for index, label in enumerate("XY") for item in (
            (f"Ouvir {label}", "ouvir", lambda i=index: self.play(i)),
            (f"Prefiro {label}", "preferir", lambda i=index: self.vote(i)))], self.px)
        self.result = ttk.Label(self.body, justify="center", wraplength=self.px(320),
                                text="X e Y tocam o mesmo trecho, do começo.")
        self.result.pack(pady=self.px(12))
        button_grid(app, self.body, [("Parar", "parar", self.stop),
                                     ("Usar meu WAV", "arquivo", self.choose)], self.px)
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
        filters = [profiles.filters_of(p, self.app.shown().strength / 100) for p in chosen]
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


class SoundDuel(popups.Window):
    """Duas versões por disputa, sem nomes; as escolhas viram um modo."""

    def __init__(self, app, clip):
        super().__init__(app.root, "Montar meu som")
        self.app, self.clip, self.duel, self.pending = app, clip, duel.Duel(), None
        ttk.Label(self.body, wraplength=self.px(320), text=(
            "Ouça A e B e fique com o que soar melhor. São 6 disputas.\n"
            "Para julgar com a sua música, deixe-a tocando e desligue o trecho.")).pack(anchor="w")
        self.use_clip = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.body, text="Tocar o trecho do Afina", variable=self.use_clip,
                        style="Switch.TCheckbutton", command=self.stop).pack(anchor="w",
                                                                             pady=(self.px(8), 0))
        self.status = ttk.Label(self.body, style="BodyStrong.TLabel")
        self.status.pack(anchor="w", pady=self.px(10))
        card = ttk.Frame(self.body, style="Card.TFrame", padding=self.px(10))
        card.pack(fill="x")
        button_grid(app, card, [item for index, label in enumerate("AB") for item in (
            (f"Ouvir {label}", "ouvir", lambda i=index: self.play(i)),
            (f"Prefiro {label}", "preferir", lambda i=index: self.vote(i)))], self.px)
        button(app, self.body, "Tanto faz", "repetir", lambda: self.vote(None), self.px).pack(
            fill="x", pady=(self.px(8), 0))
        self.show_round()
        self.present()

    def show_round(self):
        self.status.config(text=f"Disputa {self.duel.round + 1} de {len(duel.ROUNDS)}")

    def play(self, index):
        strength = self.app.shown().strength / 100
        filters = [profiles.filters_of(p, strength) for p in self.duel.pair]
        offsets = dsp.matched_offsets(filters[0], dsp.safe_preamp(filters[0]),
                                      filters[1], dsp.safe_preamp(filters[1]))
        self.stop()
        self.app.preview(self.duel.pair[index], offsets[index])
        if self.use_clip.get():
            self.pending = self.after(APPLY_MS, self.start_clip)

    def start_clip(self):
        self.pending = None
        try:
            demo.ensure_demo(self.clip)
            winsound.PlaySound(str(self.clip), winsound.SND_FILENAME | winsound.SND_ASYNC
                               | winsound.SND_LOOP | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError):
            popups.info(self, "Não consegui tocar o trecho")

    def stop(self):
        if self.pending:
            self.after_cancel(self.pending)
            self.pending = None
        winsound.PlaySound(None, 0)

    def vote(self, index):
        self.stop()
        self.duel.choose(index)
        self.app.preview(None)
        if not self.duel.done:
            self.show_round()
            return
        app, result = self.app, self.duel.result
        name = profiles.free_name(app.state.profiles, duel.NAME, result)
        self.close()
        app.add_profile(name, result)
        popups.info(app.root, f"Modo '{name}' criado", "Ele já está ligado.")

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
        for text, name, style, command in (
                ("Ouvi", "audicao", "Accent.TButton", lambda: self.answer(True)),
                ("Não ouvi", "parar", "TButton", lambda: self.answer(False)),
                ("Tocar de novo", "repetir", "TButton", self.play)):
            button(app, self.body, text, name, command, self.px, style).pack(fill="x", pady=self.px(3))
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

    def __init__(self, app, programs):
        super().__init__(app.root, "Programa")
        self.app, self.result = app, None
        body = self.body
        ttk.Label(body, text="Escolha o programa. O modo você define na lista.",
                  wraplength=self.px(360)).pack(anchor="w", pady=(0, self.px(8)))
        self.tree = ttk.Treeview(body, show="tree", height=10, selectmode="browse")
        self.tree.column("#0", width=self.px(380))
        self.tree.pack(fill="x")
        for exe, title in programs:
            self.tree.insert("", "end", iid=exe, text=f"{rules.display_name(exe)}  —  {title[:40]}")
        self.tree.bind("<Double-1>", lambda _: self.accept())
        self.bind("<Return>", lambda _: self.accept())
        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(self.px(12), 0))
        button(app, buttons, "Digitar o nome", "digitar", self.type_name, self.px).pack(side="left")
        ttk.Button(buttons, text="Cancelar", width=10, command=self.close).pack(side="right")
        ttk.Button(buttons, text="Usar", width=10, style="Accent.TButton",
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


class RoomDuel(popups.Window):
    """Duas salas por vez, sem nomes; a preferida segue para a próxima disputa."""

    def __init__(self, app):
        super().__init__(app.root, "Escolher a sala de ouvido")
        self.app, self.busy = app, False
        self.queue = random.sample(list(profiles.ROOMS), len(profiles.ROOMS))
        self.pair = [self.queue.pop(), self.queue.pop()]
        self.file = Path(tempfile.gettempdir()) / "afina-sala.wav"
        ttk.Label(self.body, wraplength=self.px(320), text=(
            "Use fone. Um sopro dá a volta na cabeça: frente, direita, atrás, esquerda.\n"
            "Fique com a sala em que a volta soar mais clara.")).pack(anchor="w")
        self.status = ttk.Label(self.body, style="BodyStrong.TLabel")
        self.status.pack(anchor="w", pady=self.px(10))
        card = ttk.Frame(self.body, style="Card.TFrame", padding=self.px(10))
        card.pack(fill="x")
        button_grid(app, card, [item for index, label in enumerate("AB") for item in (
            (f"Ouvir {label}", "ouvir", lambda i=index: self.play(i)),
            (f"Prefiro {label}", "preferir", lambda i=index: self.vote(i)))], self.px)
        app.preview(profiles.Profile(), plain=True)  # o sopro já traz a sala
        self.show_round()
        self.present()

    def show_round(self):
        done = len(profiles.ROOMS) - 1 - len(self.queue)
        self.status.config(text=f"Disputa {done} de {len(profiles.ROOMS) - 1}")

    def play(self, index):
        hrir = apo.config_dir() / "HeSuVi" / "hrir" / f"{self.pair[index]}.wav"
        try:
            from . import rooms  # numpy só é carregado quando precisa
            winsound.PlaySound(None, 0)
            rooms.write_tour(hrir, self.file)
            winsound.PlaySound(str(self.file), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except (OSError, ValueError, ImportError, RuntimeError) as error:
            popups.info(self, "Não consegui tocar essa sala", str(error))

    def vote(self, index):
        winner = self.pair[index]
        if self.queue:
            self.pair = random.sample([winner, self.queue.pop()], 2)
            self.show_round()
            return
        app = self.app
        self.close()
        app.pause_rule()
        app.commit(room=winner, surround=True)
        popups.info(app.root, "Sala escolhida", profiles.ROOMS[winner])

    def close(self):
        winsound.PlaySound(None, 0)
        self.app.preview(None)
        self.destroy()

