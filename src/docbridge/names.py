"""Comparação de nomes de arquivo e sufixo (2), (3)… para nomes repetidos (spec P9)."""
from __future__ import annotations

import unicodedata


def name_key(name: str) -> str:
    normalized = unicodedata.normalize("NFC", name).strip().rstrip(" .")
    return normalized.casefold()


def with_suffix(name: str, n: int) -> str:
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem:
        return f"{name} ({n})"
    return f"{stem} ({n}).{ext}"


def allocate_name(name: str, taken: set[str]) -> str:
    candidate = name
    n = 1
    while name_key(candidate) in taken:
        n += 1
        candidate = with_suffix(name, n)
    taken.add(name_key(candidate))
    return candidate
