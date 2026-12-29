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
# O HeSuVi (surround virtual) é chamado pelo Afina, por aparelho, numa cópia ajustada.
HESUVI_DIRECT = b"Include: HeSuVi\\hesuvi.txt"
HESUVI_COPY = "Include: HeSuVi\\afina_hesuvi.txt"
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


def _matches(pattern: str, device: str) -> bool:
    """Como o APO: vale se o aparelho tem todas as palavras do padrão."""
    return all(word in device.lower() for word in pattern.lower().split())


def distinct_patterns(keys, current: str) -> list[str]:
    """Só os aparelhos cuja seção não cai também no atual nem em outro da lista."""
    others = [k for k in keys if k != current and not _matches(k, current)]
    return [k for k in others if not any(o != k and _matches(k, o) for o in others)]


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


def has_surround(folder: Path | None) -> bool:
    return bool(folder) and (folder / "HeSuVi" / "hesuvi.txt").exists()


def render(profile: Profile, device: str, enabled: bool = True,
           mic: tuple[str, str] | None = None, offset: float = 0.0, strength: float = 1.0,
           balance: int = 0, mono: bool = False, crossfeed: bool = False,
           surround: bool = False, room: str = "atmos-", boost: int = 0, wet: int = 100,
           dialog: int = 0, ambient: int = 0, correction: tuple = (),
           others: tuple = ()) -> str:
    """`correction` é o ajuste do fone; `others` são textos já gerados para outras saídas."""
    lines = ["# Gerado pelo Afina. Não edite: será sobrescrito."]
    filters = filters_of(profile, strength) + list(correction)
    crossfeed = crossfeed and not surround  # o surround já mistura os lados
    headroom = CROSSFEED_DB if crossfeed and enabled else 0.0
    if enabled and surround:  # reforçar caixas pede folga
        headroom -= max(dialog, ambient, 0)
    headroom += boost if enabled else 0.0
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
        if surround:  # o HeSuVi muda a seleção de canal e etapa; volta depois dele
            lines += ["Copy: DRYL=L DRYR=R"] if wet < 100 else []
            lines += [f"# Sala: {room}, dialogo {dialog}, ambiente {ambient}", HESUVI_COPY, f"Device: {device_pattern(device)}", "Stage: pre-mix", "Channel: all"]
        if surround and wet < 100:
            share = wet / 100
            lines.append(f"Copy: L={share:g}*L+{1 - share:g}*DRYL R={share:g}*R+{1 - share:g}*DRYR")
        lines += _balance(balance)
    for other in others:  # tira o cabeçalho e o "Device: all" do fim
        lines += other.splitlines()[1:-1]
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
    lines = [line.strip() for line in config.read_bytes().splitlines()]
    return INCLUDE.encode() in lines and HESUVI_DIRECT not in lines


def _update(path: Path, data: bytes) -> None:
    if not path.exists() or path.read_bytes() != data:
        _write_retrying(path, data)


def _adapt_surround(folder: Path, room: str, dialog: int, ambient: int) -> None:
    """Copia o HeSuVi trocando a etapa (nos fones Bluetooth post-mix não age) e a sala."""
    if not has_surround(folder):
        return
    hesuvi = folder / "HeSuVi"
    wanted = (hesuvi / "hesuvi.txt").read_bytes().replace(b"Stage: post-mix", b"Stage: pre-mix")
    for name, subfolder in (("conv.txt", ""), ("conv44.txt", "44\\")):
        wanted = wanted.replace(f"Include: {name}".encode(), f"Include: afina_{name}".encode())
        _update(hesuvi / f"afina_{name}", f"Convolution: hrir\\{subfolder}{room}.wav\n".encode())
    back = " ".join(f"{name}={ambient}dB*{name}" for name in ("SLVI", "SRVI", "RLVI", "RRVI"))
    _update(hesuvi / "afina_levels.txt", f"Copy: CVI={dialog}dB*CVI {back}\n".encode())
    wanted = wanted.replace(b"Include: move.txt", b"Include: move.txt\nInclude: afina_levels.txt")
    _update(hesuvi / "afina_hesuvi.txt", wanted)


def write(folder: Path, text: str, room: str = "atmos-", dialog: int = 0, ambient: int = 0) -> None:
    """Grava afina.txt e assume o config.txt; o conteúdo anterior vira comentário e cópia."""
    _adapt_surround(folder, room, dialog, ambient)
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
