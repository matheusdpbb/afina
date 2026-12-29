"""Som de cada saída, correção de fone, mixer e aviso de versão."""
import threading
import webbrowser

from . import __version__, apo, headphones, profiles, updates
from .picker import IMPORT, HeadphonePicker

UPDATE_EVERY_MS = 24 * 60 * 60 * 1000


class OutputActions:
    def applied_filters(self, profile, state) -> list:
        """Modo na intensidade escolhida mais a correção do fone."""
        return profiles.filters_of(profile, state.strength / 100) \
            + list(headphones.filters(state.headphone))

    def _is_current(self, device: str) -> bool:
        if not self.state.remember:  # sem memória por aparelho, só existe o som atual
            return True
        return apo.device_pattern(device) == apo.device_pattern(self.device)

    def sound_of(self, device: str):
        """O estado como está (saída atual) ou como a outra saída lembra."""
        if self._is_current(device):
            return self.state
        return profiles.recall(self.state, apo.device_pattern(device))

    def set_for_device(self, device: str, **changes):
        if self._is_current(device):
            others = {k: v for k, v in changes.items() if k != "selected"}
            if others:
                self.adjust(**others)
            if "selected" in changes:
                self.select(changes["selected"])
        else:
            key = apo.device_pattern(device)
            saved = {**self.state.devices.get(key, {}), **changes}
            self.commit(devices={**self.state.devices, key: saved})
        self.mixer.update(force=True)

    def other_outputs(self) -> tuple:
        """Seções do Equalizer APO das outras saídas lembradas, para programas roteados a elas."""
        if not (self.state.remember and self.state.enabled and self.device):
            return ()
        current = apo.device_pattern(self.device)
        blocks = []
        for key in apo.distinct_patterns(self.state.devices, current):
            saved = profiles.recall(self.state, key)
            blocks.append(apo.render(
                saved.profiles[saved.selected], key, strength=saved.strength / 100,
                balance=saved.balance, mono=saved.mono, crossfeed=saved.crossfeed,
                boost=saved.boost, correction=headphones.filters(saved.headphone)))
        return tuple(blocks)

    def choose_headphone(self, device: str = ""):
        device = device or self.device
        # Um arquivo entra no modo que está tocando, por isso só vale para a saída atual.
        chosen = HeadphonePicker(self, device, self._is_current(device)).ask()
        if chosen is None:
            return
        if chosen == IMPORT:
            if self.import_autoeq():
                self.adjust(headphone="")  # duas correções somadas estragam o som
            return
        current = self._is_current(device)
        self.set_for_device(device, headphone=chosen)
        if current and self.state.profiles[self.active()].extra:
            self.toast.show("Os filtros deste modo continuam valendo junto")

    def show_mixer(self):
        self.show()  # visível antes, para a mesa já ser montada no tamanho certo
        self.show_page("mixer")

    def toggle_mixer(self):
        """Atalho: vai direto ao mixer; se ele já está na frente, esconde a janela."""
        in_front = self.root.state() != "withdrawn" and self.root.focus_displayof() is not None
        if in_front and self.page.get() == "mixer":
            self.hide()
        else:
            self.show_mixer()

    def show_page(self, name: str):
        self.page.set(name)
        self.pages[name].tkraise()
        self.combo.close()
        if name == "mixer":
            self.mixer.update(force=True)
        else:
            self.mixer.close_lists()

    def watch_updates(self):
        """Uma vez por dia, em segundo plano; só avisa, não baixa nada."""
        if self.state.check_updates:
            def work():
                found = updates.latest(__version__)
                if found:
                    self.events.put(lambda: self.show_update(*found))
            threading.Thread(target=work, daemon=True).start()
        self.root.after(UPDATE_EVERY_MS, self.watch_updates)

    def show_update(self, version: str, url: str):
        self.update_button.config(text=f"  Versão {version} disponível: abrir a página",
                                  command=lambda: webbrowser.open(url))
        self.update_button.pack(fill="x", pady=(8, 0), before=self.status)
