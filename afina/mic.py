"""Microfone: modos de voz, mudo e gravação de teste."""
import array
import logging
import wave
from pathlib import Path

from .dsp import Filter

PRESETS = {
    "Reunião": (Filter("HPQ", 100, 0, 0.707), Filter("PK", 300, -2, 1.0), Filter("PK", 3000, 4, 1.0)),
    "Jogo": (Filter("HPQ", 120, 0, 0.707), Filter("PK", 250, -3, 1.0), Filter("PK", 2500, 5, 1.0),
             Filter("HSC", 8000, -2, 0.7)),
    "Gravação": (Filter("HPQ", 70, 0, 0.707), Filter("LSC", 150, 2, 0.7), Filter("PK", 400, -2, 1.0),
                 Filter("HSC", 10000, 3, 0.7)),
}
CHUNK = 1024
log = logging.getLogger("Afina")


def _device():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetMicrophone()


def default_name() -> str:
    """Nome do microfone padrão do Windows; vazio se não houver."""
    try:
        from pycaw.pycaw import AudioUtilities
        device = _device()
        return AudioUtilities.CreateDevice(device).FriendlyName or "" if device else ""
    except Exception:  # COM falha quando não há microfone
        log.warning("Não foi possível ler o microfone", exc_info=True)
        return ""


def _volume():
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    interface = _device().Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return interface.QueryInterface(IAudioEndpointVolume)


def is_muted() -> bool | None:
    try:
        return bool(_volume().GetMute())
    except Exception:
        return None


def default_id() -> str:
    try:
        device = _device()
        return device.GetId() if device else ""
    except Exception:
        return ""


def _volume_of(mic_id: str):
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    device = AudioUtilities.GetDeviceEnumerator().GetDevice(mic_id)
    interface = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return interface.QueryInterface(IAudioEndpointVolume)


def get(mic_id: str) -> bool | None:
    try:
        return bool(_volume_of(mic_id).GetMute())
    except Exception:  # microfone desconectado
        return None


def set(mic_id: str, muted: bool) -> bool:
    try:
        _volume_of(mic_id).SetMute(muted, None)
        return True
    except Exception:
        log.warning("Não foi possível mudar o mudo do microfone", exc_info=True)
        return False


def toggle_mute() -> bool | None:
    """Novo estado (True = mudo), ou None se não houver microfone."""
    try:
        volume = _volume()
        muted = not volume.GetMute()
        volume.SetMute(muted, None)
        return muted
    except Exception:
        log.warning("Não foi possível mudar o mudo do microfone", exc_info=True)
        return None


def record(path: Path, seconds: float, on_level) -> None:
    """Grava o microfone padrão num WAV; `on_level` recebe o pico de 0 a 1."""
    import pyaudiowpatch as pyaudio
    audio = pyaudio.PyAudio()
    try:
        info = audio.get_default_input_device_info()
        rate = int(info["defaultSampleRate"])
        stream = audio.open(format=pyaudio.paInt16, channels=1, rate=rate, input=True,
                            input_device_index=info["index"], frames_per_buffer=CHUNK)
        frames = []
        for _ in range(int(rate * seconds / CHUNK)):
            data = stream.read(CHUNK, exception_on_overflow=False)
            frames.append(data)
            on_level(max(map(abs, array.array("h", data))) / 32768)
        stream.close()
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(b"".join(frames))
    finally:
        audio.terminate()
