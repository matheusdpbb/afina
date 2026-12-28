"""Espectro ao vivo: ouve a própria saída (loopback) e mede a força por faixa."""
import logging
import threading
import time

import numpy

BARS, LOW, HIGH = 36, 30, 18000
BLOCK = 2048
FLOOR_DB = -70.0
STALE_SECONDS = 0.2  # sem som o Windows para de entregar blocos
RETRY_SECONDS = 10  # depois de uma falha na captura
log = logging.getLogger("Afina")


def edges(index: int) -> tuple[float, float]:
    step = (HIGH / LOW) ** (1 / BARS)
    return LOW * step ** index, LOW * step ** (index + 1)


def levels(samples: numpy.ndarray, rate: int) -> list[float]:
    """Altura de cada barra, de 0 a 1."""
    window = numpy.hanning(len(samples))
    size = numpy.abs(numpy.fft.rfft(samples * window)) * 2 / window.sum()
    frequency = numpy.fft.rfftfreq(len(samples), 1 / rate)
    heights = []
    for index in range(BARS):
        low, high = edges(index)
        band = size[(frequency >= low) & (frequency < high)]
        # Faixa grave estreita pode não ter ponto próprio: usa o vizinho.
        peak = band.max() if band.size else numpy.interp((low + high) / 2, frequency, size)
        decibels = 20 * numpy.log10(max(float(peak), 1e-9))
        heights.append(float(min(1.0, max(0.0, 1 - decibels / FLOOR_DB))))
    return heights


class Meter:
    """Captura em segundo plano; `read` devolve as barras mais recentes."""

    def __init__(self):
        self.stop_event, self.thread, self.failed = None, None, -RETRY_SECONDS
        self.block, self.rate, self.stamp = None, 48000, 0.0

    @property
    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def start(self) -> None:
        if self.running or time.monotonic() - self.failed < RETRY_SECONDS:
            return
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._capture, args=(self.stop_event,), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.stop_event:
            self.stop_event.set()
        if self.thread:
            self.thread.join(1)
        self.thread = self.block = None

    def _capture(self, stop):
        try:
            import pyaudiowpatch as pyaudio
            with pyaudio.PyAudio() as audio:
                info = audio.get_default_wasapi_loopback()
                channels, self.rate = info["maxInputChannels"], int(info["defaultSampleRate"])

                def received(data, *_):
                    block = numpy.frombuffer(data, dtype=numpy.float32)
                    self.block, self.stamp = block.reshape(-1, channels).mean(axis=1), time.monotonic()
                    return None, pyaudio.paContinue

                with audio.open(format=pyaudio.paFloat32, channels=channels, rate=self.rate,
                                input=True, input_device_index=info["index"],
                                frames_per_buffer=BLOCK, stream_callback=received):
                    stop.wait()
        except Exception:  # sem loopback, o app segue sem o desenho
            self.failed = time.monotonic()
            log.warning("Espectro indisponível", exc_info=True)

    def read(self) -> list[float]:
        block = self.block
        if block is None or time.monotonic() - self.stamp > STALE_SECONDS:
            return [0.0] * BARS
        return levels(block, self.rate)
