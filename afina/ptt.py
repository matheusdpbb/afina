"""Aperte para falar: o microfone só abre enquanto a tecla está apertada."""
import ctypes
import json
import logging
from pathlib import Path

# Nome na tela -> código da tecla no Windows.
KEYS = {"Ctrl direito": 0xA3, "Alt direito": 0xA5, "F8": 0x77, "F9": 0x78,
        "Botão lateral do mouse": 0x05, "Segundo botão lateral": 0x06}
DEFAULT_KEY = "Ctrl direito"
TAIL_SECONDS = 0.25  # não corta a última sílaba


def is_pressed(key: str) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(KEYS[key]) & 0x8000)


class MicGuard:
    """Muda o mudo dos microfones e sabe devolver, mesmo depois de um encerramento à força."""

    def __init__(self, mics, path: Path):
        self.mics, self.path = mics, path
        try:
            self.originals = dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.originals = {}

    def ensure(self, muted: bool) -> bool:
        """Deixa o microfone padrão assim; True se precisou mudar."""
        mic_id = self.mics.default_id()
        actual = self.mics.get(mic_id) if mic_id else None
        if actual is None:
            return False
        if mic_id not in self.originals:
            self.originals = {**self.originals, mic_id: actual}
            self._save()  # antes de mexer: se o programa morrer, dá para desfazer
        return actual != muted and self.mics.set(mic_id, muted)

    def restore(self) -> None:
        if not self.originals:
            return
        self.originals = {mic_id: muted for mic_id, muted in self.originals.items()
                          if not self.mics.set(mic_id, muted)}  # ausente fica para depois
        self._save()

    def _save(self) -> None:
        try:
            if self.originals:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.originals), encoding="utf-8")
            else:
                self.path.unlink(missing_ok=True)
        except OSError:
            logging.getLogger("Afina").warning("Não foi possível guardar o mudo", exc_info=True)


class PushToTalk:
    def __init__(self, tail: float = TAIL_SECONDS):
        self.tail, self.muted, self.released = tail, None, None

    def update(self, pressed: bool, now: float) -> bool | None:
        """Devolve o novo mudo quando precisa mudar; None se continua igual."""
        if pressed:
            self.released, wanted = None, False
        elif self.muted is False:
            self.released = now if self.released is None else self.released
            if now - self.released < self.tail:
                return None
            wanted = True
        else:
            wanted = True
        if wanted == self.muted:
            return None
        self.muted = wanted
        return wanted
