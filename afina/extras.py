"""Cenas, escolha da sala de ouvido e avisos de escuta."""
from . import listening, profiles

WATCH_SECONDS = 3  # intervalo entre as leituras (MIC_EVERY voltas do tick)


class ExtraActions:
    def start_extras(self):
        self.listen_timer, self.warned_call = listening.ListenTimer(), False

    def apply_scene(self, name):
        self.pause_rule()
        self.commit(**profiles.SCENES[name])
        self.toast.show(f"Cena: {name}")

    def watch_listening(self):
        call = listening.is_call_mode(self.device) or listening.is_call_mode(self.mic_name)
        if call and not self.warned_call:
            self.toast.show("Som em qualidade de chamada: use outro microfone")
        self.warned_call = call
        if self.state.hearing_alert and self.listen_timer.add(WATCH_SECONDS, self.device,
                                                              system_volume()):
            self.toast.show("1 hora de fone em volume alto. Dê uma pausa")


def system_volume() -> float:
    from .system import output_volume
    return output_volume()
