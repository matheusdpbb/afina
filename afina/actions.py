"""O que os botões fazem: modos, regras, microfone, atalhos e cópia de segurança."""
import logging
import tempfile
import threading
import winsound
from pathlib import Path
from tkinter import filedialog

from . import hotkeys, mic, popups, profiles, rules, system
from .dialogs import BlindCompare, ProgramPicker

RECORDING = Path(tempfile.gettempdir()) / "afina-voz.wav"
RECORD_SECONDS, METER_MS = 5, 60
log = logging.getLogger("Afina")


class ModeActions:
    def new_profile(self):
        if self.active() != profiles.CUSTOM:
            return
        name = (popups.ask_text(self.root, "Salvar como modo", "Nome do novo modo:") or "").strip()[:profiles.MAX_NAME]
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

    def import_autoeq(self):
        path = filedialog.askopenfilename(title="Arquivo ParametricEQ.txt do AutoEq",
                                          filetypes=[("Texto", "*.txt")])
        if not path:
            return False
        try:
            filters = profiles.parse_autoeq(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            popups.info(self.root, "Não consegui importar", str(error))
            return False
        self.modify(profiles.replace(self.state.profiles[self.active()], extra=filters))
        return True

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


class RuleActions:
    def add_current_rule(self):
        if self.program:
            self._add_rule(self.program)

    def add_other_rule(self):
        program = ProgramPicker(self, system.open_programs()).ask()
        if program:
            self._add_rule(program)

    def _add_rule(self, exe):
        exe = exe.lower()
        if exe in self.state.app_rules:
            self.toast.show(f"{rules.display_name(exe)} já está na lista")
            return
        mode = self.state.selected if self.state.selected != profiles.CUSTOM else "Neutro"
        self._change_rules(rules.add(self.state, exe, mode))

    def set_rule_mode(self, exe, mode):
        self._change_rules(rules.set_mode(self.state, exe, mode))

    def set_rule_surround(self, exe, choice):
        self._change_rules(rules.set_surround(self.state, exe, choice))

    def remove_rule(self, exe):
        self._change_rules(rules.remove(self.state, exe))

    def _change_rules(self, state):
        self.paused = None  # mexeu nas regras: quer vê-las valendo
        self.commit_state(state)


class SettingsActions:
    def bindings(self) -> dict:
        return {**hotkeys.DEFAULTS, **self.state.hotkeys}

    def bind_hotkeys(self) -> list[str]:
        actions = {"window": self.toggle_window, "mixer": self.toggle_mixer, "toggle": self.toggle,
                   "next": self.next_profile, "mute": self.toggle_mute,
                   "surround": self.toggle_surround}
        keys = self.bindings()
        failed = self.hotkeys.start({keys[a]: self.post(f) for a, f in actions.items()})
        for action, label in self.key_labels.items():
            label.config(text=keys[action] + ("  (em uso)" if keys[action] in failed else ""))
        return failed

    def change_hotkey(self, action):
        typed = popups.ask_text(self.root, hotkeys.LABELS[action],
                                "Digite o atalho, por exemplo Ctrl+Alt+K.", self.bindings()[action])
        if typed is None:
            return
        try:
            wanted = hotkeys.parse(typed)
            others = {a: k for a, k in self.bindings().items() if a != action}
            if wanted in map(hotkeys.parse, others.values()):
                raise ValueError("Esse atalho já é usado por outra ação do Afina.")
        except ValueError as error:
            popups.info(self.root, "Atalho não aceito", str(error))
            return
        previous = self.state.hotkeys
        text = "+".join(part.strip().capitalize() for part in typed.split("+"))
        self.commit(hotkeys={**previous, action: text})
        if text in self.bind_hotkeys():
            self.commit(hotkeys=previous)
            self.bind_hotkeys()
            popups.info(self.root, "Atalho em uso", "Outro programa já usa esse atalho. Mantive o anterior.")

    def export_modes(self):
        path = filedialog.asksaveasfilename(title="Exportar meus modos", defaultextension=".json",
                                            initialfile="modos-afina.json",
                                            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            profiles.export_modes(self.state, Path(path))
        except OSError as error:
            popups.info(self.root, "Não consegui exportar", str(error))

    def import_modes(self):
        path = filedialog.askopenfilename(title="Importar modos", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            state, count = profiles.import_modes(self.state, Path(path))
        except (OSError, ValueError) as error:
            popups.info(self.root, "Não consegui importar", str(error))
            return
        self.close_dialogs(BlindCompare)
        self.commit_state(state)
        popups.info(self.root, f"{count} modo(s) importado(s)")

    def restore_defaults(self):
        if not popups.confirm(self.root, "Restaurar o padrão?",
                              "Modos de fábrica, atalhos, aparelhos e regras voltam ao original. "
                              "Os modos que você criou continuam.", "Restaurar"):
            return
        self.close_dialogs(BlindCompare)
        self.commit_state(profiles.restore_defaults(self.state))
        self.bind_hotkeys()


class MicActions:
    def toggle_mute(self):
        if self.talk:
            self.toast.show("Aperte para falar está ligado")
            return
        muted = mic.toggle_mute()
        self.toast.show("Nenhum microfone encontrado" if muted is None else
                        "Microfone mutado" if muted else "Microfone ligado")
        self.show_mute(muted)

    def show_mute(self, muted):
        self.muted = muted
        self.tray.update_menu()
        self.mute_button.config(text="  Ligar o microfone" if muted else "  Mutar o microfone")

    def record_mic(self):
        self.stop_focus()
        winsound.PlaySound(None, 0)  # solta o arquivo da gravação anterior
        self.record_button.state(["disabled"])
        self.record_status.config(text="Gravando: fale alguma coisa..."
                                  + (" (o microfone está mudo)" if self.muted else ""))
        result = {"level": 0.0, "done": False, "error": None}

        def work():
            try:
                mic.record(RECORDING, RECORD_SECONDS, lambda level: result.update(level=level))
            except Exception as error:  # sem microfone, ocupado ou sem permissão
                log.warning("Falha ao gravar", exc_info=True)
                result["error"] = error
            result["done"] = True

        def watch():
            self.meter["value"] = result["level"]
            if not result["done"]:
                self.root.after(METER_MS, watch)
                return
            self.record_button.state(["!disabled"])
            self.meter["value"] = 0
            if result["error"]:
                self.record_status.config(text="Não consegui gravar. Confira o microfone no Windows.")
                return
            self.stop_focus()
            self.record_status.config(text="Tocando o que foi gravado.")
            winsound.PlaySound(str(RECORDING), winsound.SND_FILENAME | winsound.SND_ASYNC)

        threading.Thread(target=work, daemon=True).start()
        watch()

    def discard_recording(self):
        winsound.PlaySound(None, 0)
        try:
            RECORDING.unlink(missing_ok=True)
        except OSError:
            log.warning("Não foi possível apagar a gravação", exc_info=True)
