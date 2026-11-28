"""Datas vindas do CSV (dd/MM/aaaa ou aaaa-MM-dd, com ou sem hora)."""
from __future__ import annotations

from datetime import date, datetime

FORMATS = (
    "%d/%m/%Y",
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
)


def parse_date(value: str) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    for fmt in FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Data inválida: {value!r}")


def fmt_br(value: date) -> str:
    return value.strftime("%d/%m/%Y")
