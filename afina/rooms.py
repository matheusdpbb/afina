"""Som que passa ao redor da cabeça, para escolher a sala do surround de ouvido."""
import struct
import wave
from pathlib import Path

import numpy

RATE, PEAK = 48000, 0.25
BURST_SECONDS, GAP_SECONDS = 0.25, 0.12
# Canais do arquivo de sala do HeSuVi que levam cada caixa ao ouvido (esquerdo, direito).
# Nos arquivos de 7 canais o outro lado é espelhado, por isso o resto da divisão.
SPEAKERS = ((0, 1), (6, 13), (8, 7), (10, 9), (12, 11), (4, 5), (2, 3))


def read_impulses(path: Path):
    """Lê o WAV de 7 ou 14 canais em ponto flutuante (o módulo wave não abre esse formato)."""
    data = path.read_bytes()
    fmt, start = data.index(b"fmt "), data.index(b"data")
    kind, channels = struct.unpack_from("<HH", data, fmt + 8)
    if channels not in (7, 14) or kind not in (1, 3, 0xFFFE):
        raise ValueError("Arquivo de sala em formato não suportado")
    size = struct.unpack_from("<I", data, start + 4)[0]
    body = data[start + 8:start + 8 + size]
    bits = struct.unpack_from("<H", data, fmt + 22)[0]
    if bits == 32 and kind != 1:
        samples = numpy.frombuffer(body, dtype="<f4")
    elif bits == 16:
        samples = numpy.frombuffer(body, dtype="<i2") / 32768
    else:
        raise ValueError("Arquivo de sala em formato não suportado")
    return samples.reshape(-1, channels)


def tour(impulses):
    """Um sopro curto em cada caixa, dando a volta: frente, direita, atrás, esquerda."""
    count = int(RATE * BURST_SECONDS)
    fade = numpy.minimum(1, numpy.minimum(numpy.arange(count), numpy.arange(count)[::-1]) / 480)
    burst = numpy.random.default_rng(7).uniform(-1, 1, count) * fade
    silence = numpy.zeros((int(RATE * GAP_SECONDS), 2))
    parts = []
    for left, right in SPEAKERS:
        ears = [numpy.convolve(burst, impulses[:, channel % impulses.shape[1]])
                for channel in (left, right)]
        parts += [numpy.stack(ears, axis=1), silence]
    sound = numpy.concatenate(parts)
    loudest = float(abs(sound).max()) or 1.0
    return sound * (PEAK / loudest)


def write_tour(hrir: Path, out: Path) -> float:
    """Gera o WAV e devolve a duração em segundos."""
    sound = tour(read_impulses(hrir))
    with wave.open(str(out), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((sound * 32767).astype("<i2").tobytes())
    return len(sound) / RATE
