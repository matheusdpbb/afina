"""Trecho musical original, sintetizado, para comparar modos sempre com o mesmo áudio."""
import math
import os
import random
import struct
import threading
import wave
from pathlib import Path

RATE = 48000
_LOCK = threading.Lock()
BEAT = 0.5  # segundos (120 bpm)
BEATS = 16
PEAK = 0.3  # cerca de -10 dBFS, com folga para os reforços
CHORDS = ((220.0, 261.6, 329.6), (174.6, 220.0, 261.6),
          (261.6, 329.6, 392.0), (196.0, 246.9, 293.7))
BASS = (55.0, 43.65, 65.4, 49.0)
MELODY = (659.3, 587.3, 523.3, 659.3, 698.5, 659.3, 523.3, 440.0,
          784.0, 659.3, 523.3, 587.3, 587.3, 493.9, 392.0, 493.9)


def _add(mix, start, seconds, voice, level):
    first = int(start * RATE)
    total = min(int(seconds * RATE), len(mix) - first)
    for i in range(total):
        fade = min(1.0, i / 240, (total - i) / 960)  # sem estalos
        mix[first + i] += level * fade * voice(i / RATE)


def _tone(frequency, harmonics=(1.0,), decay=0.0):
    def voice(t):
        wave_sum = sum(a * math.sin(2 * math.pi * frequency * n * t)
                       for n, a in enumerate(harmonics, 1))
        return wave_sum * math.exp(-decay * t)
    return voice


def samples():
    noise = random.Random(7)
    mix = [0.0] * int(BEATS * BEAT * RATE)
    for beat in range(BEATS):
        start, bar = beat * BEAT, beat // 4
        _add(mix, start, 0.25, lambda t: math.sin(2 * math.pi * (50 * t + 4 * (1 - math.exp(-30 * t))))
             * math.exp(-14 * t), 1.0)  # bumbo
        if beat % 2:
            _add(mix, start, 0.18, lambda t: noise.uniform(-1, 1) * math.exp(-22 * t), 0.5)  # caixa
        for half in (0, BEAT / 2):
            previous = [0.0]

            def hat(t, previous=previous):
                value = noise.uniform(-1, 1)
                high, previous[0] = value - previous[0], value
                return high * math.exp(-70 * t)

            _add(mix, start + half, 0.08, hat, 0.18)
        _add(mix, start, BEAT, _tone(BASS[bar], (1.0, 0.4), 2.0), 0.55)
        for note in CHORDS[bar]:
            _add(mix, start, BEAT, _tone(note, (1.0, 0.3, 0.15)), 0.12)
        # melodia com harmônicos na faixa da voz
        _add(mix, start, BEAT * 0.9, _tone(MELODY[beat], (0.6, 0.5, 0.4, 0.25, 0.15), 1.5), 0.3)
    loudest = max(map(abs, mix))
    return [PEAK * value / loudest for value in mix]


def write_demo(path: Path) -> Path:
    data = [round(32767 * value) for value in samples()]
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(struct.pack(f"<{len(data)}h", *data))
    return path


def ensure_demo(path: Path) -> Path:
    """Sintetiza o trecho só na primeira vez (leva uns 2 s); depois reaproveita."""
    with _LOCK:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".tmp")
            write_demo(partial)
            os.replace(partial, path)  # nunca deixa um WAV pela metade
    return path
