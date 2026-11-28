"""Eventos da carga: gravados no banco e espelhados num log de texto rotativo."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from docbridge.db import Database, now_iso

LEVELS = {"INFO": logging.INFO, "AVISO": logging.WARNING, "ERRO": logging.ERROR}


def strip_query(url: str) -> str:
    """Remove a query string (onde vai a assinatura OAuth) antes de registrar uma URL."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


class EventLog:
    def __init__(self, db: Database, log_dir: Path | None = None) -> None:
        self.db = db
        self.execucao_id: int | None = None
        self.logger = logging.getLogger(f"docbridge.events.{id(self)}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        if log_dir is not None:
            log_dir = Path(log_dir)
            log_dir.mkdir(parents=True, exist_ok=True)
            name = datetime.now().strftime("carga-%Y%m%d-%H%M%S.log")
            handler = RotatingFileHandler(log_dir / name, maxBytes=20 * 1024 * 1024, backupCount=10, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            self.logger.addHandler(handler)

    def emit(
        self,
        nivel: str,
        tipo: str,
        mensagem: str,
        *,
        fornecedor_id: int | None = None,
        arquivo_id: int | None = None,
        dados: Any = None,
    ) -> None:
        if nivel not in LEVELS:
            raise ValueError(f"Nível de evento inválido: {nivel}")
        self.db.insert(
            "INSERT INTO evento (execucao_id, quando, nivel, tipo, fornecedor_id, arquivo_id, mensagem, dados) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self.execucao_id,
                now_iso(),
                nivel,
                tipo,
                fornecedor_id,
                arquivo_id,
                mensagem,
                json.dumps(dados, ensure_ascii=False) if dados is not None else None,
            ),
        )
        self.logger.log(LEVELS[nivel], "%s %s", tipo, mensagem)

    def log_http(self, method: str, url: str, status: int | None) -> None:
        self.logger.info("%s %s %s", method, strip_query(url), status)

    def close(self) -> None:
        for handler in list(self.logger.handlers):
            handler.close()
            self.logger.removeHandler(handler)
