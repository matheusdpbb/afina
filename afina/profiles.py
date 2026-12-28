"""Perfis, regras automáticas e gravação em disco."""
import json
import os
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from .dsp import BAND_Q, BANDS, KINDS, Filter

__all__ = ["Profile", "State", "StateError", "default_state", "filters_of", "load",
           "parse_autoeq", "replace", "resolve", "save",
           "delete", "is_builtin", "save_as"]

MAX_GAIN = 24.0
CUSTOM = "Personalizado"
MAX_STRENGTH = 150  # intensidade, em %


class StateError(Exception):
    pass


@dataclass(frozen=True)
class Profile:
    gains: tuple = (0.0,) * len(BANDS)
    bass: float = 0.0
    voice: float = 0.0
    treble: float = 0.0
    night: bool = False
    extra: tuple = ()  # filtros paramétricos, inclusive a correção do fone


@dataclass(frozen=True)
class State:
    profiles: dict = field(default_factory=dict)
    selected: str = "Neutro"
    enabled: bool = True
    auto: bool = True
    mic: bool = False
    strength: int = 100  # intensidade aplicada ao modo ativo, sem alterá-lo
    device_rules: dict = field(default_factory=dict)  # trecho do nome -> perfil
    app_rules: dict = field(default_factory=dict)  # programa.exe -> perfil


def default_state() -> State:
    return State(profiles={
        "Neutro": Profile(),
        # Contrastes fortes de propósito, para a diferença ser fácil de ouvir.
        "Música": Profile(gains=(8, 7, 5, 0, -3, -2, 1, 4, 6, 6)),
        "Filme": Profile(gains=(8, 7, 3, -2, -3, 0, 3, 4, 3, 2), voice=3),
        "Jogo": Profile(gains=(-8, -7, -5, -3, 0, 2, 6, 8, 5, 2)),
        "Voz": Profile(gains=(-12, -12, -8, -2, 1, 4, 5, 4, -1, -6), voice=3),
    })


def filters_of(p: Profile, strength: float = 1.0):
    filters = [Filter("PK", f, g, BAND_Q) for f, g in zip(BANDS, p.gains)]
    filters += [Filter("LSC", 105, p.bass, 0.7), Filter("PK", 2500, p.voice, 1.0),
                Filter("HSC", 8000, p.treble, 0.7)]
    if p.night:  # só timbre: o APO não comprime a dinâmica sozinho
        filters += [Filter("LSC", 120, -6, 0.7), Filter("PK", 2500, 3, 0.8),
                    Filter("HSC", 9000, -2, 0.7)]
    scaled = [Filter(f.kind, f.fc, f.gain * strength, f.q) for f in filters if f.gain * strength]
    return scaled + list(p.extra)  # a correção do fone fica sempre inteira


def customize(state: State, updated: Profile) -> State:
    """Ajustes vão para o Personalizado; os modos salvos não mudam."""
    return replace(state, profiles={**state.profiles, CUSTOM: updated},
                   selected=CUSTOM, auto=False)


def is_builtin(name: str) -> bool:
    """Modos de fábrica não podem ser apagados."""
    return name in default_state().profiles


def save_as(state: State, name: str) -> State:
    """Transforma o Personalizado num modo com nome; as regras dele vão junto."""
    if is_builtin(name) or name == CUSTOM:
        raise ValueError(f"O nome '{name}' é reservado.")
    current = state.profiles[CUSTOM]
    kept = {n: p for n, p in state.profiles.items() if n != CUSTOM}

    def moved(rules):
        return {key: name if value == CUSTOM else value for key, value in rules.items()}

    return replace(state, profiles={**kept, name: current}, selected=name, auto=False,
                   device_rules=moved(state.device_rules), app_rules=moved(state.app_rules))


def delete(state: State, name: str) -> State:
    if is_builtin(name):
        raise ValueError(f"O modo '{name}' é de fábrica.")

    def without(rules):
        return {key: value for key, value in rules.items() if value != name}

    return replace(state, profiles={n: p for n, p in state.profiles.items() if n != name},
                   selected="Neutro" if state.selected == name else state.selected,
                   device_rules=without(state.device_rules), app_rules=without(state.app_rules))


def resolve(state: State, device: str, app: str | None) -> str:
    """Perfil ativo: regra de programa, depois de dispositivo, depois o escolhido."""
    if state.auto:
        name = state.app_rules.get((app or "").lower())
        if name in state.profiles:
            return name
        for piece, name in state.device_rules.items():
            if piece.lower() in (device or "").lower() and name in state.profiles:
                return name
    return state.selected if state.selected in state.profiles else next(iter(state.profiles))


def checked_filter(kind, fc, gain, q) -> Filter:
    f = Filter(str(kind).upper(), float(fc), float(gain), float(q))
    if f.kind not in KINDS or not (10 <= f.fc <= 22000 and abs(f.gain) <= MAX_GAIN
                                   and 0.1 <= f.q <= 30):
        raise ValueError(f"Filtro fora dos limites: {f}")
    return f


def parse_autoeq(text: str):
    """Lê o arquivo ParametricEQ.txt do projeto AutoEq."""
    pattern = r"Filter\s*\d*:\s*ON\s+(PK|LSC|HSC)\s+Fc\s+([\d.]+)\s*Hz\s+" \
              r"Gain\s+(-?[\d.]+)\s*dB\s+Q\s+([\d.]+)"
    found = tuple(checked_filter(*m) for m in re.findall(pattern, text))
    if not found:
        raise ValueError("Nenhum filtro reconhecido no arquivo.")
    return found


def save(state: State, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(asdict(state), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def _profile(data: dict) -> Profile:
    gains = tuple(float(g) for g in data["gains"])
    if len(gains) != len(BANDS) or any(abs(g) > MAX_GAIN for g in gains):
        raise ValueError("Bandas inválidas")
    return Profile(gains=gains, bass=float(data["bass"]), voice=float(data["voice"]),
                   treble=float(data["treble"]), night=bool(data["night"]),
                   extra=tuple(checked_filter(**f) for f in data["extra"]))


def load(path: Path) -> State:
    if not path.exists():
        return default_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        profiles = {name: _profile(p) for name, p in data.pop("profiles").items()}
        if not profiles:
            raise ValueError("Sem perfis")
        strength = min(MAX_STRENGTH, max(0, int(data.pop("strength", 100))))
        return State(profiles=profiles, strength=strength, **data)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        backup = path.with_suffix(".bad")
        os.replace(path, backup)
        raise StateError(f"Configuração ilegível; guardada em {backup}. ({error})") from error
