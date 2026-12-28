"""Sons de foco, gerados na hora (nenhuma gravação é distribuída)."""
import wave
from pathlib import Path

import numpy

RATE = 48000
PEAK = 0.22
SECONDS = 30
SOUNDS = ("Chuva", "Ondas", "Ruído marrom", "Ruído rosa")


def _shaped(random, total: int, shape) -> numpy.ndarray:
    """Ruído filtrado no espectro: o fim emenda no começo sem estalo."""
    frequency = numpy.fft.rfftfreq(total, 1 / RATE)
    weight = shape(numpy.maximum(frequency, 20.0))
    weight[frequency < 25] = 0
    spectrum = numpy.fft.rfft(random.standard_normal(total)) * weight
    sound = numpy.fft.irfft(spectrum, total)
    return sound / numpy.abs(sound).max()


def _channel(name: str, random, total: int) -> numpy.ndarray:
    if name == "Ruído rosa":
        return _shaped(random, total, lambda f: f ** -0.5)
    if name == "Ruído marrom":
        return _shaped(random, total, lambda f: f ** -1.0)
    if name == "Ondas":
        sea = _shaped(random, total, lambda f: f ** -0.8)
        cycles = max(1, round(total / RATE / 8))  # uma onda a cada ~8 s, número inteiro
        swell = 0.5 - 0.5 * numpy.cos(2 * numpy.pi * cycles * numpy.arange(total) / total)
        return sea * (0.15 + 0.85 * swell ** 2)
    rain = _shaped(random, total, lambda f: f ** -0.5 / (1 + (500 / f) ** 4))
    drops = numpy.zeros(total)
    drops[random.integers(0, total, total // 2400)] = random.random(total // 2400)
    tail = numpy.exp(-numpy.arange(400) / 60) * random.standard_normal(400)
    drops = numpy.fft.irfft(numpy.fft.rfft(drops) * numpy.fft.rfft(tail, total), total)
    return rain * 0.7 + drops / max(numpy.abs(drops).max(), 1e-9) * 0.5


def generate(name: str, seconds: float = SECONDS) -> numpy.ndarray:
    """Matriz (amostras, 2): os dois lados diferentes dão sensação de espaço."""
    total = int(seconds * RATE)
    random = numpy.random.default_rng(SOUNDS.index(name))
    sound = numpy.stack([_channel(name, random, total) for _ in range(2)], axis=1)
    return sound * PEAK / numpy.abs(sound).max()


def write(path: Path, name: str) -> Path:
    data = (generate(name) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(data.tobytes())
    return path
