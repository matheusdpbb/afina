"""Matemática dos filtros (fórmulas do Audio EQ Cookbook, de R. Bristow-Johnson)."""
import cmath
import math
from dataclasses import dataclass

SAMPLE_RATE = 48000
BANDS = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
BAND_Q = 1.41
KINDS = ("PK", "LSC", "HSC", "HPQ")
FREQUENCY_GRID = tuple(20 * (1000 ** (i / 479)) for i in range(480))
HEADROOM_DB = 0.1


@dataclass(frozen=True)
class Filter:
    kind: str
    fc: float
    gain: float
    q: float


def _coefficients(f: Filter):
    a = 10 ** (f.gain / 40)
    w = 2 * math.pi * f.fc / SAMPLE_RATE
    cos, alpha = math.cos(w), math.sin(w) / (2 * f.q)
    if f.kind == "PK":
        return (1 + alpha * a, -2 * cos, 1 - alpha * a), (1 + alpha / a, -2 * cos, 1 - alpha / a)
    if f.kind == "HPQ":
        return ((1 + cos) / 2, -(1 + cos), (1 + cos) / 2), (1 + alpha, -2 * cos, 1 - alpha)
    s = 1 if f.kind == "LSC" else -1
    root = 2 * math.sqrt(a) * alpha
    b = (a * ((a + 1) - s * (a - 1) * cos + root),
         s * 2 * a * ((a - 1) - s * (a + 1) * cos),
         a * ((a + 1) - s * (a - 1) * cos - root))
    den = ((a + 1) + s * (a - 1) * cos + root,
           s * -2 * ((a - 1) + s * (a + 1) * cos),
           (a + 1) + s * (a - 1) * cos - root)
    return b, den


def response_db(filters, frequency: float) -> float:
    """Ganho combinado dos filtros em uma frequência."""
    z = cmath.exp(-2j * math.pi * frequency / SAMPLE_RATE)
    total = 0.0
    for f in filters:
        b, a = _coefficients(f)
        h = (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
        total += 20 * math.log10(max(abs(h), 1e-9))
    return total


def safe_preamp(filters) -> float:
    """Atenuação que impede o sinal de passar de 0 dB (distorção)."""
    peak = max((response_db(filters, f) for f in FREQUENCY_GRID), default=0.0)
    return -(math.ceil((peak + HEADROOM_DB) * 10) / 10) if peak > 0.05 else 0.0


def _average_db(filters, preamp: float) -> float:
    band = [f for f in FREQUENCY_GRID if 100 <= f <= 8000]
    return preamp + sum(response_db(filters, f) for f in band) / len(band)


def matched_offsets(filters_a, preamp_a, filters_b, preamp_b):
    """Quanto atenuar A e B para soarem no mesmo volume (só atenua)."""
    a = _average_db(filters_a, preamp_a)
    b = _average_db(filters_b, preamp_b)
    quieter = min(a, b)
    return quieter - a, quieter - b
