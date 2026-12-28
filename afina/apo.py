"""Gera e grava a configuração do Equalizer APO."""
import os
import re
import shutil
import time
from pathlib import Path

from .dsp import safe_preamp
from .profiles import Profile, filters_of

INCLUDE = "Include: afina.txt"
WRITE_ATTEMPTS, RETRY_SECONDS = 10, 0.05


def config_dir() -> Path | None:
    override = os.environ.get("AFINA_APO_DIR")
    path = Path(override) if override else \
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "EqualizerAPO" / "config"
    return path if path.is_dir() else None


def device_pattern(name: str) -> str:
    """Nome completo sem os parênteses externos; o APO casa todas as palavras."""
    full = re.sub(r"\((.*)\)\s*$", r"\1", name or "")
    return full.replace(";", " ").strip() or "all"


def rule_key(name: str) -> str:
    """'Fones (AirPods Pro)' -> 'AirPods Pro', usado nas regras por dispositivo."""
    match = re.search(r"\((.*)\)", name or "")
    return (match.group(1) if match else name or "").replace(";", " ").strip() or "all"


def _line(f) -> str:
    gain = "" if f.kind == "HPQ" else f" Gain {f.gain:g} dB"
    return f"Filter: ON {f.kind} Fc {f.fc:g} Hz{gain} Q {f.q:g}"


def render(profile: Profile, device: str, enabled: bool = True, mic: str | None = None,
           offset: float = 0.0, strength: float = 1.0) -> str:
    lines = ["# Gerado pelo Afina. Não edite: será sobrescrito."]
    filters = filters_of(profile, strength)
    # Desligado mantém o preamp, para o volume não saltar.
    # pre-mix: nos AirPods (Bluetooth) a etapa post-mix não altera o sinal.
    lines += [f"Device: {device_pattern(device)}",
              "Stage: pre-mix",
              f"Preamp: {safe_preamp(filters) + offset:.2f} dB",
              *(map(_line, filters) if enabled else [])]
    if mic:
        lines += [f"Device: {mic}", "Stage: capture", "Preamp: -3 dB",
                  "Filter: ON HPQ Fc 80 Hz Q 0.707",
                  "Filter: ON PK Fc 3000 Hz Gain 3 dB Q 1"]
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
