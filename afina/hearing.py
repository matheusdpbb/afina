"""Teste de audição caseiro (não é exame médico)."""
import math
import struct
import wave
from pathlib import Path
from statistics import median

from .dsp import BANDS

LIMIT_DB = 6.0
START_DBFS = -60
MIN_DBFS, MAX_DBFS = -90, -20
RATE = 48000


def reference_db(frequency: float) -> float:
    """Limiar médio de audição (aproximação de Terhardt), em dB relativos."""
    k = frequency / 1000
    return 3.64 * k ** -0.8 - 6.5 * math.exp(-0.6 * (k - 3.3) ** 2) + 0.001 * k ** 4


def compensation(thresholds):
    """Limiares em dBFS por banda (None = não ouviu) -> ganhos de ajuste."""
    deviations = [None if t is None else t - reference_db(f) for f, t in zip(BANDS, thresholds)]
    heard = [d for d in deviations if d is not None]
    if not heard:
        return tuple(0.0 for _ in BANDS)
    center = median(heard)
    return tuple(0.0 if d is None else
                 round(max(-LIMIT_DB, min(LIMIT_DB, (d - center) / 2)) * 2) / 2 for d in deviations)


def write_tone(path: Path, frequency: float, dbfs: float, seconds: float = 1.2) -> None:
    amplitude = 32767 * 10 ** (min(dbfs, MAX_DBFS) / 20)
    total, fade = int(RATE * seconds), RATE // 20
    samples = (round(amplitude * min(1, i / fade, (total - i) / fade)
                     * math.sin(2 * math.pi * frequency * i / RATE)) for i in range(total))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(struct.pack(f"<{total}h", *samples))
