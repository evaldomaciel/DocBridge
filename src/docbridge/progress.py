"""Progresso da execução para a tela 6: contadores, velocidade e previsão de término."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

from docbridge.db import Database

DONE = ("ENVIADO", "SUBSTITUIDO", "REMOCAO_FALHOU")


@dataclass
class Snapshot:
    total: int
    done: int
    failed: int
    pending: int
    bytes_done: int
    bytes_total: int
    files_per_min: float | None
    bytes_per_s: float | None
    eta_s: float | None

    @property
    def percent(self) -> int:
        return int(self.done * 100 / self.total) if self.total else 100


class ProgressTracker:
    """Lê o banco a cada chamada; a velocidade é medida numa janela móvel (padrão: 5 min)."""

    def __init__(
        self,
        db: Database,
        carga_id: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        window_s: float = 300.0,
    ) -> None:
        self.db = db
        self.carga_id = carga_id
        self.clock = clock
        self.window_s = window_s
        self._samples: deque[tuple[float, int, int]] = deque()

    def snapshot(self) -> Snapshot:
        counts: dict[str, int] = {}
        sizes: dict[str, int] = {}
        for r in self.db.query(
            "SELECT status, COUNT(*) AS n, COALESCE(SUM(tamanho_bytes), 0) AS b FROM arquivo "
            "WHERE carga_id = ? GROUP BY status",
            (self.carga_id,),
        ):
            counts[r["status"]] = r["n"]
            sizes[r["status"]] = r["b"]
        total = sum(n for s, n in counts.items() if s != "REJEITADO")
        done = sum(counts.get(s, 0) for s in DONE)
        bytes_done = sum(sizes.get(s, 0) for s in DONE)
        bytes_total = sum(b for s, b in sizes.items() if s != "REJEITADO")

        now = self.clock()
        self._samples.append((now, done, bytes_done))
        while len(self._samples) > 2 and now - self._samples[0][0] > self.window_s:
            self._samples.popleft()
        first_t, first_done, first_bytes = self._samples[0]
        elapsed = now - first_t
        files_per_min = bytes_per_s = eta = None
        if elapsed > 0 and done > first_done:
            files_per_s = (done - first_done) / elapsed
            files_per_min = files_per_s * 60
            bytes_per_s = (bytes_done - first_bytes) / elapsed
            eta = (total - done) / files_per_s
        return Snapshot(
            total=total,
            done=done,
            failed=counts.get("FALHA", 0),
            pending=sum(counts.get(s, 0) for s in ("PENDENTE", "ENVIANDO", "EDICAO_PENDENTE")),
            bytes_done=bytes_done,
            bytes_total=bytes_total,
            files_per_min=files_per_min,
            bytes_per_s=bytes_per_s,
            eta_s=eta,
        )


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    if minutes:
        return f"{minutes} min {secs:02d} s"
    return f"{secs} s"


def fmt_bytes(n: float | None) -> str:
    if n is None:
        return "—"
    value = float(n)
    for unit in ("B", "KB", "MB"):
        if abs(value) < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def fmt_datetime(value: str | None) -> str:
    """Data e hora gravadas no banco (ISO) no formato brasileiro, ex.: 28/11/2026 11:30:26."""
    if not value:
        return "—"
    from datetime import datetime

    try:
        return datetime.fromisoformat(value).strftime("%d/%m/%Y %H:%M:%S")
    except ValueError:
        return value
