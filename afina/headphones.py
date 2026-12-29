"""Correção por modelo de fone, com os dados do projeto AutoEq que vêm dentro do app."""
import gzip
import json
from functools import lru_cache
from pathlib import Path

from .dsp import Filter

DATA = Path(__file__).parent / "data" / "fones.json.gz"
KINDS = {"P": "PK", "L": "LSC", "H": "HSC"}
MAX_GAIN = 24.0
HINTS = ("AirPods Pro", "AirPods Max", "AirPods", "Galaxy Buds", "WH-1000XM5", "WH-1000XM4")


@lru_cache(maxsize=1)
def models() -> dict:
    try:
        return json.loads(gzip.decompress(DATA.read_bytes()))
    except (OSError, ValueError):
        return {}


def search(query: str, limit: int = 200) -> list[str]:
    words = query.lower().split()
    found = (name for name in models() if all(w in name.lower() for w in words))
    # Nomes mais curtos primeiro: o modelo simples antes das variações.
    return sorted(found, key=lambda n: (len(n), n.lower()))[:limit]


def source(name: str) -> str:
    return models().get(name, {}).get("s", "")


def filters(name: str) -> tuple:
    if not name:
        return ()
    return tuple(Filter(KINDS[kind], fc, max(-MAX_GAIN, min(MAX_GAIN, gain)), q)
                 for kind, fc, gain, q in models().get(name, {}).get("f", ()))


def suggestion(device: str) -> str:
    """Busca inicial a partir do nome do aparelho."""
    return next((hint for hint in HINTS if hint.lower() in device.lower()), "")
