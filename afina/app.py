"""Janela principal e ícone da bandeja."""
import logging
import os
import queue
import threading
import tkinter as tk
from dataclasses import fields
from pathlib import Path

import pystray

from . import (apo, demo, dsp, headphones, hotkeys, logo, mic, popups, profiles,
               programs, rules, system, updates, view)
from .actions import MicActions, ModeActions, RuleActions, SettingsActions
from .dialogs import BlindCompare, HearingWizard, ProgramPicker, RoomDuel, SoundDuel
from .extras import ExtraActions
from .features import FeatureActions
from .outputs import OutputActions
from .toast import Toast

DATA = Path(os.environ.get("APPDATA", Path.home())) / "Afina"
CLIP = DATA / "trecho-v1.wav"  # mudou o trecho em demo.py? suba a versão
POLL_MS = 300
MIC_EVERY = 10  # voltas do tick entre leituras do microfone
EVENTS_MS = 30
log = logging.getLogger("Afina")


class App(OutputActions, RuleActions, ModeActions, SettingsActions, MicActions, ExtraActions, FeatureActions):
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
        self.paused = None  # programa cuja regra o usuário contrariou à mão
        self.save_error = self.write_error = ""
        self.held, self.before_hold, self.plain = False, None, False
        self.mic_name, self.muted, self.ticks = "", None, 0
        self.start_extras()
        self.init_features()
        self.data = DATA
        view.build(self, self.opener(lambda: BlindCompare(self, CLIP)),
                   self.opener(lambda: HearingWizard(self)), self.opener(lambda: RoomDuel(self)),
                   self.opener(lambda: SoundDuel(self, CLIP)))
        self._tray()
        self.toast = Toast(self.root, view.system_theme(), self.scale)
        self.hotkeys = hotkeys.Listener()
        self.bind_hotkeys()
        self.discard_recording()  # sobra de um encerramento inesperado
        system.listen_show_requests(self.post(self.show))
        self.root.protocol("WM_DELETE_WINDOW", self.hide)  # X só esconde
        if hidden:
            self.root.withdraw()
        self.start_features()
        self.tick()
        self.mixer.start()
        self.watch_updates()
        threading.Thread(target=self._prepare_clip, daemon=True).start()
        if warning:
            popups.info(self.root, "Configuração reiniciada", warning)

    def opener(self, make):
        """Janela de teste: o som de foco para antes, pois usaria o mesmo canal."""
        def open_window():
            self.close_dialogs()  # duas janelas de teste se atrapalhariam
            self.stop_focus()
            make()
        return open_window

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
            item("Mixer", self.post(self.show_mixer)),
            item("Ligado", self.post(self.toggle), checked=lambda _: self.state.enabled),
            item("Perfil", pystray.Menu(choices)),
            item("Surround virtual", self.post(self.toggle_surround),
                 checked=lambda _: self.shown().surround),
            item("Microfone mudo", self.post(self.toggle_mute), checked=lambda _: bool(self.muted)),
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
        self.mixer.close_lists()
        for combo in self.rule_combos:
            combo.close()
        self.close_dialogs()
        self.root.withdraw()

    def close_dialogs(self, *kinds):
        # Fecha comparação e teste, para nenhum volume temporário ficar preso.
        for window in self.root.winfo_children():
            if isinstance(window, kinds or (BlindCompare, HearingWizard, RoomDuel, SoundDuel, ProgramPicker,
                                             popups.Popup)):
                window.close()

    def toggle_window(self):
        if self.root.state() == "withdrawn" or self.root.focus_displayof() is None:
            self.show()
        else:
            self.hide()

    def quit(self):
        self.preview(None)
        self.stop_features()
        self.hotkeys.stop()
        self.discard_recording()
        self.tray.stop()
        self.root.destroy()

    def toggle_autostart(self):
        system.set_autostart(not system.autostart_enabled())
        self.autostart.set(system.autostart_enabled())
        self.tray.update_menu()

    def active(self) -> str:
        return profiles.resolve(self.state, self.rule_app())

    def rule_app(self):
        """Programa cuja regra vale agora; None enquanto o ajuste manual manda."""
        return None if self.program == self.paused else self.program

    def pause_rule(self):
        if self.state.auto and self.rule_app() in self.state.app_rules:
            self.paused = self.program

    def commit(self, **changes):
        self.state = profiles.replace(self.state, **changes)
        if self.state.remember and self.device:
            self.state = profiles.remember(self.state, apo.device_pattern(self.device))
        self.apply()
        self.sync_ptt()
        try:
            profiles.save(self.state, DATA / "state.json")
            self.save_error = ""
        except OSError:
            log.exception("Falha ao salvar")
            self.save_error = "Não consegui salvar a configuração."
        self.refresh()
        self.tray.update_menu()

    def add_profile(self, name, profile):
        self.pause_rule()
        self.commit(profiles={**self.state.profiles, name: profile}, selected=name)

    def select(self, name):  # escolha manual vale até trocar de programa
        self.pause_rule()
        self.commit(selected=name)

    def toggle(self):
        self.commit(enabled=not self.state.enabled)
        self.toast.show("Afina ligado" if self.state.enabled else "Afina desligado")

    def next_profile(self):
        names = list(self.state.profiles)
        self.select(names[(names.index(self.active()) + 1) % len(names)])
        self.toast.show(f"Modo: {self.active()}")

    def shown(self):
        """O que está valendo agora, com a regra do programa por cima."""
        return profiles.effective(self.state, self.rule_app())

    def adjust(self, **changes):
        state = profiles.adjust(self.state, self.rule_app(), changes)
        if set(changes) & set(profiles.RULE_FIELDS):
            self.pause_rule()
        self.commit_state(state)

    def toggle_surround(self):
        if not apo.has_surround(apo.config_dir()):
            self.toast.show("HeSuVi não instalado")
            return
        wanted = not self.shown().surround
        self.adjust(surround=wanted)
        self.toast.show("Surround ligado" if wanted else "Surround desligado")

    def set_strength(self):
        if self.strength.get() != self.shown().strength:
            self.close_dialogs(BlindCompare)  # o volume igualado valia para a intensidade antiga
            self.adjust(strength=self.strength.get())

    def hold_original(self, held):
        """Enquanto o botão está apertado, toca sem efeito, no mesmo volume percebido."""
        if held == self.held or (held and not self.state.enabled):  # desligado já é o original
            return
        self.held = held
        if not held:  # devolve o que estava tocando (o teste de audição usa preview)
            self.previewing, self.plain = self.before_hold
            self.apply()
            return
        self.before_hold = (self.previewing, self.plain)
        state = self.shown()
        filters = self.applied_filters(state.profiles[self.active()], state)
        _, offset = dsp.matched_offsets(filters, dsp.safe_preamp(filters), [], 0.0)
        if state.surround and apo.has_surround(apo.config_dir()):
            offset -= max(state.dialog, state.ambient, 0)  # mesma folga do som processado
        self.preview(profiles.Profile(), offset)

    def options(self):
        mode = self.mic_mode.get()
        values = {"mic_mode": mode if mode in mic.PRESETS else "",
                  "room": next(k for k, v in profiles.ROOMS.items() if v == self.room.get()),
                  **{name: getattr(self, name).get() for name in (
                      "enabled", "auto", "remember", "balance", "mono", "hearing_alert",
                      "surround", "crossfeed", "boost", "dialog", "ambient", "wet",
                      "on_air", "spectrum", "ptt", "ptt_key", "check_updates")}}
        shown = self.shown()
        # Só o que o usuário mexeu: o resto pode estar vindo de uma regra.
        self.adjust(**{k: v for k, v in values.items() if v != getattr(shown, k)})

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
        self.pause_rule()
        self.commit(profiles=state.profiles, selected=state.selected)

    def commit_state(self, state):
        self.commit(**{f.name: getattr(state, f.name) for f in fields(state)})

    # ---------- áudio ----------
    def preview(self, profile, offset=0.0, plain=False):
        """`plain` tira também equilíbrio, mono e som de caixa (teste de audição)."""
        self.plain = plain
        self.previewing = None if profile is None else (profile, offset)
        self.apply()

    def apply(self):
        profile, offset = self.previewing or (self.state.profiles[self.active()], 0.0)
        state = profiles.effective(self.state, self.rule_app())
        folder = apo.config_dir()
        surround = state.surround and not (self.plain or self.held) and apo.has_surround(folder)
        text = apo.render(
            profile, self.device, state.enabled or bool(self.previewing),
            (self.mic_name, state.mic_mode), offset, state.strength / 100,
            balance=0 if self.plain else state.balance, mono=state.mono and not self.plain,
            crossfeed=state.crossfeed and not self.plain, surround=surround, room=state.room,
            boost=0 if self.plain else state.boost, wet=state.wet,
            dialog=state.dialog, ambient=state.ambient,
            # "Som original" é sem a correção também; o teste de audição a mantém.
            correction=() if self.held else headphones.filters(state.headphone),
            others=() if self.previewing else self.other_outputs())
        folder = apo.config_dir()
        try:
            if (text, folder) == self.written and (not folder or apo.connected(folder)):
                return
            if folder:
                apo.write(folder, text, state.room, state.dialog, state.ambient)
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
        shown = profiles.effective(self.state, self.rule_app())
        self.strength.set(shown.strength)
        for field_name in ("boost", "dialog", "ambient", "wet"):
            getattr(self, field_name).set(getattr(shown, field_name))
        for field_name in ("hearing_alert", "on_air", "spectrum", "ptt", "ptt_key", "check_updates"):
            getattr(self, field_name).set(getattr(self.state, field_name))
        self.balance.set(self.state.balance)
        self.mono.set(self.state.mono)
        self.crossfeed.set(self.state.crossfeed)
        self.surround.set(shown.surround)
        self.room.set(profiles.ROOMS[shown.room])
        self.remember.set(self.state.remember)
        self.mic_mode.set(self.state.mic_mode or "Sem tratamento")
        self.curve.draw(self.applied_filters(profile, shown))
        self.headphone_label.config(
            text=f"Correção do fone: {shown.headphone}" if shown.headphone else "Sem correção do fone")
        self.boost_warning.config(text="Volume extra pode distorcer sons altos. Use o mínimo necessário."
                                  if shown.boost else "")
        self.device_label.config(text=f"Tocando em: {self.device or 'nenhum aparelho'}")
        self.mic_label.config(text=f"Em uso: {self.mic_name or 'nenhum microfone'}")
        self.auto.set(self.state.auto)
        programs.refresh(self)
        apo_status = "Equalizer APO conectado." if apo.config_dir() else \
            "Equalizer APO NÃO instalado: o som ainda não muda."
        self.status.config(text=f"{apo_status}\nSaída: {self.device or 'desconhecida'}.\n"
                                f"Modo ativo: {name}. Filtros paramétricos: {len(profile.extra)}."
                                f"\n{self.write_error} {self.save_error}".rstrip())

    def tick(self):
        try:
            device, program = system.default_device(), system.foreground_app()
            if not program or program in system.SHELL:  # barra de tarefas e menu não contam
                program = self.program
            if self.ticks % MIC_EVERY == 0:
                self._read_mic()
                self.watch_listening()
            self.ticks += 1
            if (device, program) != (self.device, self.program) or self.written is None:
                self._switch(device, program)
            else:
                self.apply()  # reconecta se outro programa reescreveu o config.txt
            self._drain()
        except Exception:  # um erro passageiro não pode parar a troca automática
            log.exception("Falha no acompanhamento do áudio")
        finally:
            self.root.after(POLL_MS, self.tick)

    def _device_key(self, device):
        """Chave da memória; converte a chave curta usada antes."""
        key, old = apo.device_pattern(device), apo.rule_key(device)
        saved = self.state.devices
        if key not in saved and old in saved:
            kept = {k: v for k, v in saved.items() if k != old}
            self.state = profiles.replace(self.state, devices={**kept, key: saved[old]})
        return key

    def _switch(self, device, program):
        """Mudou a saída ou o programa em foco."""
        first = self.written is None
        before = None if first else self.active()
        if device and device != self.device and self.state.remember:
            key = self._device_key(device)
            # Na abertura, só mantém o ajuste atual se for o mesmo aparelho (ou sem histórico).
            if not first or key in self.state.devices or self.state.device not in ("", key):
                self.close_dialogs(BlindCompare)
                self.state = profiles.recall(self.state, key)
        changed_device = device != self.device
        if program != self.program:
            self.paused = None
        self.device, self.program = device, program
        if changed_device and device:
            self.commit()  # aplica e guarda o som deste aparelho
        else:
            self.apply()
            self.refresh()
        if before and self.active() != before:
            ruled = self.state.auto and self.program in self.state.app_rules
            origin = f"{rules.display_name(self.program)}: " if ruled else "Modo: "
            self.toast.show(origin + self.active())
        self.tray.update_menu()

    def _read_mic(self):
        name, muted = mic.default_name(), mic.is_muted()
        if muted != self.muted:
            self.show_mute(muted)
        if name != self.mic_name:
            self.mic_name = name
            if self.written is not None:
                self.apply()
                self.refresh()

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
