"""Cuidado com o ouvido e aviso de qualidade baixa. Só regras, sem acessar o Windows."""

LOUD_VOLUME = 0.7  # volume do Windows, de 0 a 1
LOUD_SECONDS = 60 * 60
HEADPHONE_WORDS = ("fone", "headphone", "headset", "airpods", "buds")


def is_headphone(device: str) -> bool:
    return any(word in (device or "").lower() for word in HEADPHONE_WORDS)


def is_call_mode(device: str) -> bool:
    """O perfil de chamada do Bluetooth derruba a qualidade do som."""
    return "hands-free" in (device or "").lower()


class ListenTimer:
    """Soma o tempo de fone em volume alto e avisa a cada `limit` segundos."""

    def __init__(self, limit: float = LOUD_SECONDS):
        self.limit, self.total = limit, 0.0

    def add(self, seconds: float, device: str, volume: float) -> bool:
        if not is_headphone(device) or volume < LOUD_VOLUME:
            return False
        self.total += seconds
        if self.total < self.limit:
            return False
        self.total = 0.0
        return True
