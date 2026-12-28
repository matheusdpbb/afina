"""Modo dormir: o volume desce aos poucos e o som para."""
FADING, FINISHED, CANCELLED = "descendo", "terminou", "cancelado"
TOUCHED = 0.01  # diferença que indica que alguém mexeu (uma tecla de volume muda 0,02)
CHOICES = {"15 minutos": 15, "30 minutos": 30, "1 hora": 60}


class SleepTimer:
    def __init__(self, volume: float, seconds: float, now: float):
        self.volume, self.seconds, self.start, self.last = volume, seconds, now, volume

    def step(self, current: float, now: float) -> tuple[str, float]:
        """(situação, volume a aplicar). No fim devolve o volume inicial, para restaurar."""
        if abs(current - self.last) > TOUCHED:
            return CANCELLED, current
        left = 1 - (now - self.start) / self.seconds
        if left <= 0:
            return FINISHED, self.volume
        self.last = self.volume * min(1.0, left)
        return FADING, self.last

    def minutes_left(self, now: float) -> int:
        return max(1, round((self.seconds - (now - self.start)) / 60))
