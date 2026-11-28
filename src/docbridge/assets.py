"""Arquivos que acompanham a aplicação (manual e ícone), tanto no código-fonte quanto no executável."""
from __future__ import annotations

from importlib.resources import files
from pathlib import Path


def resource_path(name: str) -> Path:
    return Path(str(files("docbridge") / "resources" / name))


def manual_text() -> str:
    return resource_path("manual.md").read_text(encoding="utf-8")
