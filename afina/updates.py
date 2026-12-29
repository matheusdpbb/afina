"""Aviso de versão nova: pergunta ao GitHub qual é a última publicada."""
import json
import logging
import urllib.request

REPO = "matheusdpbb/afina"
PAGE = f"https://github.com/{REPO}/releases"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
TIMEOUT, MAX_BYTES = 8, 1_000_000
log = logging.getLogger("Afina")


def _numbers(version: str) -> tuple:
    try:
        return tuple(int(part) for part in version.strip().lstrip("v").split("."))
    except ValueError:
        return ()


def is_newer(found: str, current: str) -> bool:
    return _numbers(found) > _numbers(current) != ()


def parse(release: dict, current: str) -> tuple[str, str] | None:
    """(versão, página) se houver novidade. Só aceita página do próprio projeto."""
    tag, url = str(release.get("tag_name", "")), str(release.get("html_url", ""))
    if not is_newer(tag, current) or not url.startswith(PAGE):
        return None
    return tag.lstrip("v"), url


def latest(current: str) -> tuple[str, str] | None:
    """Nada é enviado além do pedido da página; sem internet, devolve None."""
    request = urllib.request.Request(API, headers={"User-Agent": "Afina",
                                                   "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            return parse(json.loads(answer.read(MAX_BYTES)), current)
    except (OSError, ValueError, AttributeError):
        log.info("Não foi possível procurar versão nova", exc_info=True)
        return None
