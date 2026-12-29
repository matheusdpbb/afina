"""Perfis, regras automáticas e gravação em disco."""
import json
import math
import os
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from .dsp import BAND_Q, BANDS, KINDS, Filter
from .ptt import DEFAULT_KEY, KEYS

__all__ = ["Profile", "State", "StateError", "default_state", "filters_of", "load",
           "parse_autoeq", "replace", "resolve", "save",
           "delete", "is_builtin", "save_as",
           "remember", "recall", "restore_defaults", "export_modes", "import_modes"]

MAX_GAIN = 24.0
CUSTOM = "Personalizado"
MAX_STRENGTH = 150  # intensidade, em %
MAX_BALANCE = 12  # dB
# O que cada aparelho de saída lembra.
DEVICE_FIELDS = ("selected", "strength", "balance", "mono", "crossfeed", "surround", "room",
                 "boost", "dialog", "ambient", "wet", "headphone")
# O que uma regra por programa leva junto com o modo.
RULE_FIELDS = ("strength", "surround", "room", "dialog", "ambient", "wet")
MAX_BOOST, LEVEL_RANGE = 12, (-6, 9)  # dB
# Cenas prontas: um clique ajusta modo e surround juntos.
SCENES = {
    "Filme": {"selected": "Filme", "surround": True, "room": "atmos", "strength": 100,
              "dialog": 3, "ambient": 2, "wet": 100},
    "Jogo": {"selected": "Jogo", "surround": True, "room": "gsx-", "strength": 100,
             "dialog": 0, "ambient": 3, "wet": 100},
    # Não mexe no surround nem na sala: ouvir música com ou sem é gosto de cada um.
    "Música": {"selected": "Música", "strength": 100, "dialog": 0, "ambient": 0, "wet": 100},
}
MAX_IMPORT_BYTES = 1_000_000
MAX_EXTRA_FILTERS, MAX_NAME = 40, 40
MAX_HEADPHONE = 120
# Salas do surround: gravações que vêm com o HeSuVi (arquivo -> nome na tela).
ROOMS = {"atmos-": "Estilo Atmos", "atmos": "Estilo Atmos com eco", "dtshx-": "Estilo DTS",
         "sonic-": "Estilo Windows Sonic", "gsx-": "Estilo GSX (jogos)", "dh+": "Estilo Dolby Headphone"}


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
    mic_mode: str = ""  # modo de voz do microfone; vazio = sem tratamento
    strength: int = 100  # intensidade aplicada ao modo ativo, sem alterá-lo
    balance: int = 0  # dB; positivo favorece o lado direito
    mono: bool = False
    crossfeed: bool = False
    surround: bool = False  # surround virtual (HeSuVi), só faz sentido em fone
    room: str = "atmos-"  # sala do surround, uma chave de ROOMS
    remember: bool = True  # cada aparelho guarda o próprio som
    devices: dict = field(default_factory=dict)  # aparelho -> campos de DEVICE_FIELDS
    device: str = ""  # último aparelho usado
    boost: int = 0  # volume extra em dB; pode distorcer
    dialog: int = 0  # caixa do centro no surround, em dB
    ambient: int = 0  # caixas laterais e de trás, em dB
    wet: int = 100  # força do surround, em %
    app_sound: dict = field(default_factory=dict)  # programa -> campos de RULE_FIELDS
    hearing_alert: bool = True
    on_air: bool = True  # selo na tela quando o microfone está em uso
    spectrum: bool = True  # som ao vivo atrás da curva
    ptt: bool = False  # aperte para falar
    ptt_key: str = DEFAULT_KEY
    headphone: str = ""  # modelo de fone cuja correção vale nesta saída
    check_updates: bool = True
    hotkeys: dict = field(default_factory=dict)  # ação -> atalho trocado pelo usuário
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
                   selected=CUSTOM)


def is_builtin(name: str) -> bool:
    """Modos de fábrica não podem ser apagados."""
    return name in default_state().profiles


def _replace_in_devices(devices: dict, old: str, new: str, custom: dict | None = None) -> dict:
    """Troca o modo lembrado; um Personalizado diferente de `custom` fica como está."""
    def moved(saved):
        other = custom is not None and saved.get("custom", custom) != custom
        return saved.get("selected") == old and not other

    return {key: {**saved, "selected": new} if moved(saved) else saved
            for key, saved in devices.items()}


def save_as(state: State, name: str) -> State:
    """Transforma o Personalizado num modo com nome; quem o usava vai junto."""
    if is_builtin(name) or name == CUSTOM:
        raise ValueError(f"O nome '{name}' é reservado.")
    current = state.profiles[CUSTOM]
    kept = {n: p for n, p in state.profiles.items() if n != CUSTOM}
    rules = {key: name if value == CUSTOM else value for key, value in state.app_rules.items()}
    return replace(state, profiles={**kept, name: current}, selected=name,
                   devices=_replace_in_devices(state.devices, CUSTOM, name, asdict(current)),
                   app_rules=rules)


def delete(state: State, name: str) -> State:
    if is_builtin(name):
        raise ValueError(f"O modo '{name}' é de fábrica.")
    return replace(state, profiles={n: p for n, p in state.profiles.items() if n != name},
                   selected="Neutro" if state.selected == name else state.selected,
                   devices=state.devices if name == CUSTOM else
                   _replace_in_devices(state.devices, name, "Neutro"),
                   app_rules={k: v for k, v in state.app_rules.items() if v != name})


def remember(state: State, device: str) -> State:
    saved = {name: getattr(state, name) for name in DEVICE_FIELDS}
    if state.selected == CUSTOM and CUSTOM in state.profiles:
        saved["custom"] = asdict(state.profiles[CUSTOM])
    return replace(state, device=device, devices={**state.devices, device: saved})


def recall(state: State, device: str) -> State:
    """Aparelho nunca visto começa neutro, para não herdar o ajuste de outro."""
    blank = State()
    saved = state.devices.get(device, {})
    values = {name: saved.get(name, getattr(blank, name)) for name in DEVICE_FIELDS}
    modes = state.profiles
    if values["selected"] == CUSTOM and "custom" in saved:
        modes = {**modes, CUSTOM: _profile(saved["custom"])}
    if values["selected"] not in modes:
        values["selected"] = blank.selected
    return replace(state, profiles=modes, device=device, **values)


def effective(state: State, app: str | None) -> State:
    """O estado como deve soar agora: a regra do programa em foco vale por cima, sem gravar."""
    key = (app or "").lower()
    if not state.auto or state.app_rules.get(key) not in state.profiles:
        return state
    saved = state.app_sound.get(key, {})
    return replace(state, **{name: saved[name] for name in RULE_FIELDS if name in saved})


def adjust(state: State, app: str | None, changes: dict) -> State:
    """Aplica o que o usuário mexeu. Se uma regra controla isso, o que está tocando vira o
    estado escolhido; quem chama pausa a regra, senão ela desfaria a mudança."""
    shown = effective(state, app)
    ruled = state.auto and state.app_rules.get((app or "").lower()) in state.profiles
    if not ruled or not set(changes) & set(RULE_FIELDS):
        return replace(state, **changes)
    return replace(shown, selected=state.app_rules[app.lower()], **changes)


def restore_defaults(state: State) -> State:
    """Modos de fábrica e ajustes voltam ao original; os modos do usuário ficam."""
    factory = default_state()
    mine = {n: p for n, p in state.profiles.items() if not is_builtin(n) and n != CUSTOM}
    return replace(factory, profiles={**factory.profiles, **mine})


def export_modes(state: State, path: Path) -> None:
    mine = {n: asdict(p) for n, p in state.profiles.items() if not is_builtin(n) and n != CUSTOM}
    path.write_text(json.dumps({"modes": mine}, ensure_ascii=False, indent=2), encoding="utf-8")


def free_name(modes: dict, name: str, profile: Profile) -> str:
    """Nome que não apaga outro modo: "Meu som", "Meu som (2)"..."""
    free, number = name, 2
    while free in modes and modes[free] != profile:
        free, number = f"{name} ({number})", number + 1
    return free


def import_modes(state: State, path: Path) -> tuple[State, int]:
    """Acrescenta os modos do arquivo; nunca substitui os de fábrica."""
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise ValueError("Arquivo grande demais.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))["modes"]
        found = {name.strip()[:MAX_NAME]: _profile(p) for name, p in data.items()}
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("Não é um arquivo de modos do Afina.") from error
    found = {n: p for n, p in found.items() if n and not is_builtin(n) and n != CUSTOM}
    modes = dict(state.profiles)
    for name, profile in found.items():
        modes[free_name(modes, name, profile)] = profile
    return replace(state, profiles=modes), len(found)


def resolve(state: State, app: str | None) -> str:
    """Perfil ativo: regra do programa em foco, depois o escolhido."""
    if state.auto:
        name = state.app_rules.get((app or "").lower())
        if name in state.profiles:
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


def _bounded(value) -> float:
    number = float(value)
    if not math.isfinite(number) or abs(number) > MAX_GAIN:
        raise ValueError(f"Valor fora dos limites: {value}")
    return number


def _profile(data: dict) -> Profile:
    gains = tuple(_bounded(g) for g in data["gains"])
    if len(gains) != len(BANDS) or len(data["extra"]) > MAX_EXTRA_FILTERS:
        raise ValueError("Modo com bandas ou filtros inválidos")
    return Profile(gains=gains, bass=_bounded(data["bass"]), voice=_bounded(data["voice"]),
                   treble=_bounded(data["treble"]), night=bool(data["night"]),
                   extra=tuple(checked_filter(**f) for f in data["extra"]))


def _limited(data: dict) -> dict:
    """Números de um aparelho ou do estado, dentro dos limites."""
    limits = {"strength": (0, MAX_STRENGTH), "balance": (-MAX_BALANCE, MAX_BALANCE),
              "boost": (0, MAX_BOOST), "dialog": LEVEL_RANGE, "ambient": LEVEL_RANGE, "wet": (0, 100)}
    data = dict(data)
    for name, (low, high) in limits.items():
        if name in data:
            data[name] = min(high, max(low, int(data[name])))
    for name in ("mono", "crossfeed", "surround", "hearing_alert", "on_air", "spectrum", "ptt", "check_updates"):
        if name in data:
            data[name] = bool(data[name])
    if "room" in data and data["room"] not in ROOMS:
        del data["room"]
    if "ptt_key" in data and data["ptt_key"] not in KEYS:
        del data["ptt_key"]
    if "headphone" in data:
        data["headphone"] = str(data["headphone"])[:MAX_HEADPHONE]
    if "custom" in data:
        _profile(data["custom"])  # só valida
    return data


def _migrated(data: dict) -> dict:
    """Converte versões antigas e limita os números lidos do disco."""
    data = dict(data)
    if "mic" in data:
        data["mic_mode"] = "Reunião" if data.pop("mic") else ""
    devices = {re.sub(r"^\d+- ", "", key): _limited(saved)
               for key, saved in data.get("devices", {}).items()}
    for device, mode in data.pop("device_rules", {}).items():
        devices.setdefault(re.sub(r"^\d+- ", "", device), {"selected": mode})
    data["devices"] = devices
    data["app_sound"] = {app: _limited(saved) for app, saved in data.get("app_sound", {}).items()}
    return _limited(data)


def load(path: Path) -> State:
    if not path.exists():
        return default_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        profiles = {name: _profile(p) for name, p in data.pop("profiles").items()}
        if not profiles:
            raise ValueError("Sem perfis")
        return State(profiles=profiles, **_migrated(data))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        backup = path.with_suffix(".bad")
        os.replace(path, backup)
        raise StateError(f"Configuração ilegível; guardada em {backup}. ({error})") from error
