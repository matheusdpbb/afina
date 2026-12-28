"""Regras por programa: qual modo (e surround) usar quando cada um está na frente."""
from .profiles import State, replace

KEEP, ON, OFF = "Não muda", "Ligado", "Desligado"
SURROUND_CHOICES = (KEEP, ON, OFF)


def display_name(exe: str) -> str:
    """'league_of_legends.exe' -> 'League of legends'."""
    name = exe.removesuffix(".exe").replace("_", " ")
    return name[:1].upper() + name[1:]


def add(state: State, exe: str, mode: str) -> State:
    exe = exe.lower()
    return replace(set_surround(state, exe, KEEP), auto=True,
                   app_rules={**state.app_rules, exe: mode})


def remove(state: State, exe: str) -> State:
    return replace(state, app_rules={k: v for k, v in state.app_rules.items() if k != exe},
                   app_sound={k: v for k, v in state.app_sound.items() if k != exe})


def set_mode(state: State, exe: str, mode: str) -> State:
    return replace(state, app_rules={**state.app_rules, exe: mode})


def surround_choice(state: State, exe: str) -> str:
    saved = state.app_sound.get(exe, {})
    if "surround" not in saved:
        return KEEP
    return ON if saved["surround"] else OFF


def set_surround(state: State, exe: str, choice: str) -> State:
    """"Não muda" tira também os ajustes de sala guardados por versões antigas."""
    others = {k: v for k, v in state.app_sound.items() if k != exe}
    if choice == KEEP:
        return replace(state, app_sound=others)
    saved = {**state.app_sound.get(exe, {}), "surround": choice == ON}
    return replace(state, app_sound={**others, exe: saved})
