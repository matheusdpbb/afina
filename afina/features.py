"""Recursos que rodam sozinhos: aperte para falar, luz "no ar", espectro, sono e sons de foco."""
import logging
import tempfile
import threading
import time
import winsound
from pathlib import Path

from . import mic, onair, ptt, sleep, spectrum, system

PTT_MS, AIR_MS, SPECTRUM_MS, SLEEP_MS, SOUND_POLL_MS = 30, 700, 50, 1000, 100
FOCUS_FILE = Path(tempfile.gettempdir()) / "afina-foco.wav"
log = logging.getLogger("Afina")


class FeatureActions:
    def init_features(self):
        self.talk, self.guard = None, None
        self.meter_live, self.meter_device = spectrum.Meter(), ""
        self.sleeping, self.sleep_device, self.pending_volume = None, None, None
        self.focus_name, self.focus_turn = "", 0

    def start_features(self):
        self.guard = ptt.MicGuard(mic, self.data / "mic-antes.json")
        # Windows desligando: devolve o microfone e o volume antes de encerrar.
        self.root.protocol("WM_SAVE_YOURSELF", self.stop_features)
        self.light = onair.Light(self.root, self.theme, self.scale)
        self.sync_ptt()
        self._air_loop()
        self._spectrum_loop()

    def stop_features(self):
        """Devolve o microfone e o volume como estavam."""
        self._end_ptt()
        self.cancel_sleep()
        self.stop_focus()
        self.meter_live.stop()

    # ---------- aperte para falar ----------
    def sync_ptt(self):
        if self.state.ptt and self.talk is None:
            self.talk = ptt.PushToTalk()
            self._ptt_loop(self.talk)
        elif not self.state.ptt:
            self._end_ptt()

    def _end_ptt(self):
        """Também desfaz o que sobrou de um encerramento à força."""
        was_on, self.talk = self.talk is not None, None
        if not self.guard or not (was_on or self.guard.originals):
            return
        self.guard.restore()
        muted = mic.is_muted()
        if muted is not None:
            self.show_mute(muted)

    def _ptt_loop(self, talk):
        if talk is not self.talk:  # foi desligado
            return
        try:
            talk.update(ptt.is_pressed(self.state.ptt_key), time.monotonic())
            # Confere sempre: microfone trocado, falha anterior ou outro programa que abriu.
            if self.guard.ensure(talk.muted):
                self.show_mute(talk.muted)
                self._show_air()
        except Exception:
            log.exception("Falha no aperte para falar")
        self.root.after(PTT_MS, lambda: self._ptt_loop(talk))

    # ---------- luz "no ar" ----------
    def _show_air(self):
        users = onair.mic_users() if self.state.on_air else []
        self.light.set(users, bool(self.muted))

    def _air_loop(self):
        try:
            self._show_air()
            self._restore_pending_volume()
        except Exception:
            log.exception("Falha na luz do microfone")
        self.root.after(AIR_MS, self._air_loop)

    # ---------- espectro ao vivo ----------
    def _spectrum_loop(self):
        try:
            visible = self.state.spectrum and self.root.state() == "normal" \
                and self.page.get() == "eq" and self.tabs.index(self.tabs.select()) == 0
            if visible:
                if self.meter_device != self.device:  # a captura fica presa à saída antiga
                    self.meter_live.stop()
                    self.meter_device = self.device
                self.meter_live.start()
                self.curve.bars(self.meter_live.read())
            elif self.meter_live.running:
                self.meter_live.stop()
                self.curve.bars([])
        except Exception:
            log.exception("Falha no espectro")
        self.root.after(SPECTRUM_MS, self._spectrum_loop)

    # ---------- modo dormir ----------
    def toggle_sleep(self):
        if self.sleeping:
            self.cancel_sleep()
            self.toast.show("Modo dormir cancelado")
            return
        endpoint = system.output_endpoint()
        volume = endpoint.GetMasterVolumeLevelScalar() if endpoint else 0.0
        if not volume or endpoint.GetMute():
            self.toast.show("Sem som para diminuir")
            return
        minutes = sleep.CHOICES[self.sleep_choice.get()]
        self.sleep_device = (endpoint, self.device)
        self.sleeping = sleep.SleepTimer(volume, minutes * 60, time.monotonic())
        self.toast.show(f"Modo dormir: {self.sleep_choice.get()}")
        self.sleep_button.config(text="  Cancelar o modo dormir")
        self._sleep_loop(self.sleeping)

    def _sleep_loop(self, timer):
        if timer is not self.sleeping:
            return
        try:
            endpoint, device = self.sleep_device
            if device != self.device:  # trocou de aparelho: devolve o volume do anterior
                self.cancel_sleep()
                return
            status, level = timer.step(endpoint.GetMasterVolumeLevelScalar(), time.monotonic())
            if status == sleep.CANCELLED:  # alguém mexeu no volume: está acordado
                self._finish_sleep()
                self.toast.show("Modo dormir cancelado")
                return
            if status == sleep.FINISHED:
                system.stop_media()
                endpoint.SetMute(True, None)  # mudo primeiro, para o volume não voltar tocando
                endpoint.SetMasterVolumeLevelScalar(level, None)
                self.stop_focus()
                self._finish_sleep()
                return
            endpoint.SetMasterVolumeLevelScalar(level, None)
            timer.last = endpoint.GetMasterVolumeLevelScalar()  # o aparelho arredonda
            self.sleep_status.config(text=f"Faltam {timer.minutes_left(time.monotonic())} min.")
        except Exception:
            log.exception("Falha no modo dormir")
            self.cancel_sleep()
            return
        self.root.after(SLEEP_MS, lambda: self._sleep_loop(timer))

    def cancel_sleep(self):
        if not self.sleeping:
            return
        endpoint, device = self.sleep_device
        try:
            endpoint.SetMasterVolumeLevelScalar(self.sleeping.volume, None)
        except Exception:  # aparelho desconectado: restaura quando ele voltar
            log.warning("Não foi possível restaurar o volume", exc_info=True)
            self.pending_volume = (device, self.sleeping.volume)
        self._finish_sleep()

    def _restore_pending_volume(self):
        if not self.pending_volume or self.pending_volume[0] != self.device:
            return
        endpoint = system.output_endpoint()
        if endpoint:
            endpoint.SetMasterVolumeLevelScalar(self.pending_volume[1], None)
            self.pending_volume = None

    def _finish_sleep(self):
        self.sleeping = self.sleep_device = None
        self.sleep_button.config(text="  Começar")
        self.sleep_status.config(text="")

    # ---------- sons de foco ----------
    def toggle_focus(self, name):
        if self.record_button.instate(["disabled"]):  # gravando: o som entraria na gravação
            return
        if self.focus_name == name:
            self.stop_focus()
            return
        self.stop_focus()
        self.close_dialogs()  # comparação e testes usam o mesmo canal de som
        self.focus_turn += 1
        turn, result = self.focus_turn, {}
        self.focus_name = name
        self.focus_status.config(text=f"Preparando: {name}...")

        def work():
            try:
                from . import ambience  # numpy só quando precisa
                result["file"] = ambience.write(
                    FOCUS_FILE.with_name(f"afina-foco-{turn}.wav"), name)
            except Exception as error:
                log.warning("Falha ao gerar o som", exc_info=True)
                result["error"] = error

        def watch():
            if turn != self.focus_turn or not self.focus_name:  # cancelado enquanto preparava
                return
            if not result:
                self.root.after(SOUND_POLL_MS, watch)
            elif "error" in result:
                self.focus_name = ""
                self.focus_status.config(text="Não consegui gerar o som.")
            else:
                winsound.PlaySound(str(result["file"]), winsound.SND_FILENAME | winsound.SND_ASYNC
                                   | winsound.SND_LOOP)
                self.focus_status.config(text=f"Tocando: {name}. Clique de novo para parar.")

        threading.Thread(target=work, daemon=True).start()
        watch()

    def stop_focus(self):
        if self.focus_name:
            self.focus_name = ""
            winsound.PlaySound(None, 0)
            self.focus_status.config(text="")
