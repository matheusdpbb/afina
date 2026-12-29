"""Gera afina/data/fones.json.gz a partir de um clone do AutoEq (licença MIT).

Uso: python tools/build_headphones.py <pasta do clone, com os arquivos já baixados>
"""
import gzip
import json
import re
import subprocess
import sys
from pathlib import Path

# Quando o mesmo fone foi medido por várias fontes, vale a primeira desta lista.
PREFERRED = ("oratory1990", "crinacle", "Rtings", "Innerfidelity", "HypetheSonics", "Super Review")
FILTER = re.compile(r"Filter\s*\d*:\s*ON\s+(PK|LSC|HSC)\s+Fc\s+([\d.]+)\s*Hz\s+"
                    r"Gain\s+(-?[\d.]+)\s*dB\s+Q\s+([\d.]+)")
CODES = {"PK": "P", "LSC": "L", "HSC": "H"}


def git(repo, *args, data=None) -> bytes:
    return subprocess.run(["git", "-C", repo, *args], input=data, check=True,
                          capture_output=True).stdout


def rank(path: str) -> tuple:
    source = path.split("/")[1]
    return (PREFERRED.index(source) if source in PREFERRED else len(PREFERRED), path)


def main(repo: str) -> None:
    chosen = {}
    listing = git(repo, "ls-tree", "-r", "-z", "HEAD", "results").decode("utf-8")
    for entry in filter(None, listing.split("\0")):
        info, path = entry.split("\t", 1)
        if not path.endswith(" ParametricEQ.txt"):
            continue
        name = path.rsplit("/", 1)[1].removesuffix(" ParametricEQ.txt")
        if name not in chosen or rank(path) < rank(chosen[name][1]):
            chosen[name] = (info.split()[2], path)

    ids = "".join(f"{blob}\n" for blob, _ in chosen.values()).encode()
    stream, position, models = git(repo, "cat-file", "--batch", data=ids), 0, {}
    for name, (_, path) in chosen.items():
        end = stream.index(b"\n", position)
        size = int(stream[position:end].split()[2])
        text = stream[end + 1:end + 1 + size].decode("utf-8", "replace")
        position = end + 1 + size + 1
        filters = [[CODES[k], float(f), float(g), float(q)] for k, f, g, q in FILTER.findall(text)]
        if filters:
            models[name] = {"s": path.split("/")[1], "f": filters}

    out = Path(__file__).resolve().parent.parent / "afina" / "data" / "fones.json.gz"
    payload = json.dumps(dict(sorted(models.items(), key=lambda i: i[0].lower())),
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    out.write_bytes(gzip.compress(payload, 9, mtime=0))
    print(f"{len(models)} fones, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1])
