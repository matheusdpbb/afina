"""Janela principal e ícone da bandeja."""
import logging
import os
import queue
import threading
import tkinter as tk
from dataclasses import fields
from pathlib import Path
from tkinter import filedialog

import pystray

from . import apo, demo, dsp, logo, popups, profiles, system, view
from .dialogs import BlindCompare, HearingWizard, ProgramPicker
from .toast import Toast

DATA = Path(os.environ.get("APPDATA", Path.home())) / "Afina"
CLIP = DATA / "trecho-v1.wav"  # mudou o trecho em demo.py? suba a versão
POLL_MS = 300
EVENTS_MS = 30
log = logging.getLogger("Afina")


class App:
    def __init__(self, hidden: bool):
        view.enable_dpi_awareness()
        logo.set_app_id()
        self.root = tk.Tk()
        self.root.title("Afina")
        try:
            self.root.iconbitmap(default=str(logo.save_icon(DATA / "afina.ico")))
        except (OSError, tk.TclError):
            log.warning("Não foi possível definir o ícone", exc_info=True)
        self.root.resizable(False, False)
        warning = None
        try:
            self.state = profiles.load(DATA / "state.json")
        except profiles.StateError as error:
            self.state, warning = profiles.default_state(), str(error)
        self.events = queue.Queue()  # bandeja e atalhos rodam fora da thread do Tk
        self.device, self.program, self.previewing, self.written = "", None, None, None
        self.save_error = self.write_error = ""
        self.held, self.before_hold = False, None
        view.build(self, lambda: BlindCompare(self, CLIP), lambda: HearingWizard(self))
        self._tray()
        self.toast = Toast(self.root, view.system_theme(), self.scale)
        every = system.MOD_CONTROL | system.MOD_ALT | system.MOD_SHIFT
        system.listen_hotkeys({
            (system.MOD_ALT, "Q"): self.post(self.toggle_window),
            (every, "E"): self.post(self.toggle),
            (every, "N"): self.post(self.next_profile)})
        system.listen_show_requests(self.post(self.show))
        self.root.protocol("WM_DELETE_WINDOW", self.hide)  # X só esconde
        if hidden:
            self.root.withdraw()
        self.tick()
        threading.Thread(target=self._prepare_clip, daemon=True).start()
        if warning:
            popups.info(self.root, "Configuração reiniciada", warning)

    def _prepare_clip(self):
        try:
            demo.ensure_demo(CLIP)
        except OSError:
            log.warning("Não foi possível preparar o trecho de comparação", exc_info=True)

    def post(self, action):
        return lambda *_: self.events.put(action)

    # ---------- bandeja ----------
    def _tray(self):
        item = pystray.MenuItem
        def choices():
            return [item(n, self.post(lambda n=n: self.select(n)), radio=True,
                         checked=lambda _, n=n: self.active() == n) for n in self.state.profiles]
        menu = pystray.Menu(
            item("Abrir", self.post(self.show), default=True),
            item("Ligado", self.post(self.toggle), checked=lambda _: self.state.enabled),
            item("Perfil", pystray.Menu(choices)),
            item("Iniciar com o Windows",
                 self.post(self.toggle_autostart),
                 checked=lambda _: system.autostart_enabled()),
            item("Sair", self.post(self.quit)))
        self.tray = pystray.Icon("afina", logo.draw_logo(64), "Afina", menu)
        self.tray.run_detached()

    # ---------- ações ----------
    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self):
        self.hold_original(False)
        self.combo.close()
        self.close_dialogs()
        self.root.withdraw()

    def close_dialogs(self, *kinds):
        # Fecha comparação e teste, para nenhum volume temporário ficar preso.
        for window in self.root.winfo_children():
            if isinstance(window, kinds or (BlindCompare, HearingWizard, ProgramPicker, popups.Popup)):
                window.close()

    def toggle_window(self):
        if self.root.state() == "withdrawn" or self.root.focus_displayof() is None:
            self.show()
        else:
            self.hide()

    def quit(self):
        self.preview(None)
        self.tray.stop()
        self.root.destroy()

    def toggle_autostart(self):
        system.set_autostart(not system.autostart_enabled())
        self.tray.update_menu()

    def active(self) -> str:
        return profiles.resolve(self.state, self.device, self.program)

    def commit(self, **changes):
        self.state = profiles.replace(self.state, **changes)
        self.apply()
        try:
            profiles.save(self.state, DATA / "state.json")
            self.save_error = ""
        except OSError:
            log.exception("Falha ao salvar")
            self.save_error = "Não consegui salvar a configuração."
        self.refresh()
        self.tray.update_menu()

    def add_profile(self, name, profile):
        self.commit(profiles={**self.state.profiles, name: profile}, selected=name, auto=False)

    def select(self, name):  # escolha manual desliga o automático
        self.commit(selected=name, auto=False)

    def toggle(self):
        self.commit(enabled=not self.state.enabled)
        self.toast.show("Afina ligado" if self.state.enabled else "Afina desligado")

    def next_profile(self):
        names = list(self.state.profiles)
        self.select(names[(names.index(self.active()) + 1) % len(names)])
        self.toast.show(f"Modo: {self.active()}")

    def set_strength(self):
        if self.strength.get() != self.state.strength:
            self.close_dialogs(BlindCompare)  # o volume igualado valia para a intensidade antiga
            self.commit(strength=self.strength.get())

    def hold_original(self, held):
        """Enquanto o botão está apertado, toca sem efeito, no mesmo volume percebido."""
        if held == self.held or (held and not self.state.enabled):  # desligado já é o original
            return
        self.held = held
        if not held:  # devolve o que estava tocando (o teste de audição usa preview)
            self.previewing = self.before_hold
            self.apply()
            return
        self.before_hold = self.previewing
        filters = profiles.filters_of(self.state.profiles[self.active()], self.state.strength / 100)
        _, offset = dsp.matched_offsets(filters, dsp.safe_preamp(filters), [], 0.0)
        self.preview(profiles.Profile(), offset)

    def options(self):
        self.commit(enabled=self.enabled.get(), auto=self.auto.get(), mic=self.mic.get())

    def edit(self):
        name = self.active()
        updated = profiles.replace(
            self.state.profiles[name], gains=tuple(v.get() for v in self.gains),
            night=self.night.get(), **{k: v.get() for k, v in self.tones.items()})
        self.modify(updated)

    def modify(self, updated):
        if updated == self.state.profiles[self.active()]:
            return
        state = profiles.customize(self.state, updated)
        self.commit(profiles=state.profiles, selected=state.selected, auto=state.auto)

    def new_profile(self):
        if self.active() != profiles.CUSTOM:
            return
        name = (popups.ask_text(self.root, "Salvar como modo", "Nome do novo modo:") or "").strip()
        if not name:
            return
        if profiles.is_builtin(name) or name == profiles.CUSTOM:
            popups.info(self.root, "Nome reservado", f"'{name}' é um modo do Afina. Escolha outro nome.")
            return
        if name in self.state.profiles and not popups.confirm(
                self.root, f"Substituir o modo '{name}'?", "Já existe um modo com esse nome.", "Substituir"):
            return
        self.close_dialogs(BlindCompare)  # a comparação guarda nomes que vão mudar
        self.commit_state(profiles.save_as(self.state, name))

    def delete_profile(self, name):
        if not popups.confirm(self.root, f"Apagar o modo '{name}'?", "Não dá para desfazer.", "Apagar"):
            return
        self.close_dialogs(BlindCompare)  # pode estar usando o modo apagado
        self.commit_state(profiles.delete(self.state, name))

    def commit_state(self, state):
        self.commit(**{f.name: getattr(state, f.name) for f in fields(state)})

    def import_autoeq(self):
        path = filedialog.askopenfilename(title="Arquivo ParametricEQ.txt do AutoEq",
                                          filetypes=[("Texto", "*.txt")])
        if not path:
            return
        try:
            filters = profiles.parse_autoeq(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            popups.info(self.root, "Não consegui importar", str(error))
            return
        self.modify(profiles.replace(self.state.profiles[self.active()], extra=filters))

    def parametric(self):
        name = self.active()
        current = "; ".join(f"{f.kind} {f.fc:g} {f.gain:g} {f.q:g}"
                            for f in self.state.profiles[name].extra)
        text = popups.ask_text(
            self.root, "Filtros paramétricos",
            "Separe por ';' no formato: TIPO frequência ganho Q\n"
            "Tipos: PK, LSC, HSC. Exemplo: PK 3000 -2 2; LSC 90 3 0.7", current)
        if text is None:
            return
        try:
            filters = tuple(profiles.checked_filter(*part.split())
                            for part in text.split(";") if part.strip())
        except (TypeError, ValueError) as error:
            popups.info(self.root, "Filtro inválido", str(error))
            return
        self.modify(profiles.replace(self.state.profiles[name], extra=filters))

    def rule_device(self):
        if self.device:
            piece = apo.rule_key(self.device)
            self.commit(device_rules={**self.state.device_rules, piece: self.active()}, auto=True)

    def rule_program(self):
        name = self.active()
        program = ProgramPicker(self, name, system.open_programs()).ask()
        if program:
            self.commit(app_rules={**self.state.app_rules, program: name}, auto=True)

    def clear_rules(self):
        if popups.confirm(self.root, "Apagar todas as regras automáticas?", yes="Apagar"):
            self.commit(device_rules={}, app_rules={})

    # ---------- áudio ----------
    def preview(self, profile, offset=0.0):
        self.previewing = None if profile is None else (profile, offset)
        self.apply()

    def apply(self):
        profile, offset = self.previewing or (self.state.profiles[self.active()], 0.0)
        text = apo.render(profile, self.device, self.state.enabled or bool(self.previewing),
                          "fifine" if self.state.mic else None, offset,
                          self.state.strength / 100)
        folder = apo.config_dir()
        if (text, folder) == self.written and (not folder or apo.connected(folder)):
            return
        try:
            if folder:
                apo.write(folder, text)
            recovered = bool(self.write_error)
            self.written, self.write_error = (text, folder), ""
            if recovered:
                self.refresh()
        except OSError:
            log.exception("Falha ao gravar no Equalizer APO")
            self.write_error = f"Sem permissão para gravar em {folder}."

    def refresh(self):
        name = self.active()
        profile = self.state.profiles[name]
        self.name.set(name)
        if name == profiles.CUSTOM:
            self.save_button.pack(side="left", padx=self.save_gap, after=self.combo.button)
        else:
            self.save_button.pack_forget()
        for var, gain in zip(self.gains, profile.gains):
            var.set(gain)
        for key, var in self.tones.items():
            var.set(getattr(profile, key))
        self.night.set(profile.night)
        self.enabled.set(self.state.enabled)
        self.strength.set(self.state.strength)
        self.auto.set(self.state.auto)
        apo_status = "Equalizer APO conectado." if apo.config_dir() else \
            "Equalizer APO NÃO instalado: o som ainda não muda."
        self.status.config(text=f"{apo_status}\nSaída: {self.device or 'desconhecida'}.\n"
                                f"Modo ativo: {name}. Filtros paramétricos: {len(profile.extra)}."
                                f"\n{self.write_error} {self.save_error}".rstrip())

    def tick(self):
        device, program = system.default_device(), system.foreground_app() or self.program
        if (device, program) != (self.device, self.program) or self.written is None:
            before = self.active() if self.written else None
            self.device, self.program = device, program
            self.apply()
            if self.active() != before:
                self.refresh()
                self.tray.update_menu()
                if before:  # troca automática (não na abertura)
                    self.toast.show(f"Modo: {self.active()}")
        else:
            self.apply()  # reconecta se outro programa reescreveu o config.txt
        self._drain()
        self.root.after(POLL_MS, self.tick)

    def _drain(self):
        while not self.events.empty():
            try:
                self.events.get()()
            except Exception:  # uma ação com erro não pode parar a bandeja e os atalhos
                log.exception("Falha numa ação")

    def run(self):
        def pump():
            self._drain()
            self.root.after(EVENTS_MS, pump)
        pump()
        self.root.mainloop()
