"""Gera e grava a configuração do Equalizer APO."""
import os
import re
import shutil
import time
from pathlib import Path

from .dsp import safe_preamp
from .mic import PRESETS
from .profiles import Profile, filters_of

INCLUDE = "Include: afina.txt"
WRITE_ATTEMPTS, RETRY_SECONDS = 10, 0.05
CROSSFEED_DB = -3.0  # folga para a soma dos dois lados


def config_dir() -> Path | None:
    override = os.environ.get("AFINA_APO_DIR")
    path = Path(override) if override else \
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "EqualizerAPO" / "config"
    return path if path.is_dir() else None


def _without_instance(name: str) -> str:
    """O Windows numera aparelhos reinstalados ("4- Echo Dot"); o APO não vê esse número."""
    return re.sub(r"(^|\()\d+- ", r"\1", name or "")


def device_pattern(name: str) -> str:
    """Nome completo sem os parênteses externos; o APO casa todas as palavras."""
    full = re.sub(r"\((.*)\)\s*$", r"\1", _without_instance(name))
    return full.replace(";", " ").strip() or "all"


def rule_key(name: str) -> str:
    """'Fones (AirPods Pro)' -> 'AirPods Pro', usado nas regras por dispositivo."""
    name = _without_instance(name)
    match = re.search(r"\((.*)\)", name)
    return (match.group(1) if match else name or "").replace(";", " ").strip() or "all"


def _line(f) -> str:
    gain = "" if f.kind in ("HPQ", "LPQ") else f" Gain {f.gain:g} dB"
    return f"Filter: ON {f.kind} Fc {f.fc:g} Hz{gain} Q {f.q:g}"


def _crossfeed() -> list[str]:
    """Um pouco de cada lado chega ao outro, atrasado e sem agudos, como em caixas de som."""
    return ["Copy: CFL=L CFR=R", "Channel: CFL CFR", "Filter: ON LPQ Fc 700 Hz Q 0.707",
            "Delay: 0.3 ms", "Channel: all", "Copy: L=L+-9dB*CFR R=R+-9dB*CFL"]


def _balance(balance: int) -> list[str]:
    if not balance:
        return []
    quieter = "L" if balance > 0 else "R"
    return [f"Channel: {quieter}", f"Preamp: {-abs(balance):g} dB", "Channel: all"]


def _microphone(name: str, mode: str) -> list[str]:
    filters = PRESETS[mode]
    return [f"Device: {device_pattern(name)}", "Stage: capture",
            f"Preamp: {safe_preamp(filters):.2f} dB", *map(_line, filters)]


def render(profile: Profile, device: str, enabled: bool = True,
           mic: tuple[str, str] | None = None, offset: float = 0.0, strength: float = 1.0,
           balance: int = 0, mono: bool = False, crossfeed: bool = False) -> str:
    lines = ["# Gerado pelo Afina. Não edite: será sobrescrito."]
    filters = filters_of(profile, strength)
    headroom = CROSSFEED_DB if crossfeed and enabled else 0.0
    # Desligado mantém o preamp, para o volume não saltar.
    # pre-mix: nos AirPods (Bluetooth) a etapa post-mix não altera o sinal.
    lines += [f"Device: {device_pattern(device)}",
              "Stage: pre-mix",
              f"Preamp: {safe_preamp(filters) + offset + headroom:.2f} dB"]
    if enabled:
        if mono:  # canal virtual: a soma usa o som original dos dois lados
            lines += ["Copy: MONO=0.5*L+0.5*R", "Copy: L=MONO R=MONO"]
        lines += map(_line, filters)
        lines += _crossfeed() if crossfeed else []
        lines += _balance(balance)
    if mic and mic[0] and mic[1] in PRESETS:
        lines += _microphone(*mic)
    lines.append("Device: all")
    return "\n".join(lines) + "\n"


def _write_retrying(path: Path, data: bytes) -> None:
    """O APO trava o arquivo enquanto lê; tenta de novo por até meio segundo."""
    for attempt in range(1, WRITE_ATTEMPTS + 1):
        try:
            path.write_bytes(data)
            return
        except PermissionError:
            if attempt == WRITE_ATTEMPTS:
                raise
            time.sleep(RETRY_SECONDS)


def connected(folder: Path) -> bool:
    config = folder / "config.txt"
    if not config.exists():
        return False
    return any(line.strip() == INCLUDE.encode() for line in config.read_bytes().splitlines())


def write(folder: Path, text: str) -> None:
    """Grava afina.txt e assume o config.txt; o conteúdo anterior vira comentário e cópia."""
    _write_retrying(folder / "afina.txt", text.encode("utf-8"))
    if connected(folder):
        return
    config = folder / "config.txt"
    current = config.read_bytes() if config.exists() else b""
    backup = folder / "config.txt.antes-do-afina"
    if config.exists() and not backup.exists():
        shutil.copyfile(config, backup)
    old = [line if line.startswith(b"#") else b"# " + line
           for line in current.splitlines() if line.strip() and INCLUDE.encode() not in line]
    _write_retrying(config, b"\r\n".join([*old, INCLUDE.encode()]) + b"\r\n")
