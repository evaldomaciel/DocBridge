"""Configurações do projeto, gravadas no próprio banco. Nunca guardam credenciais."""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from docbridge.db import Database


@dataclass
class Settings:
    project_id: str = ""
    host: str = ""
    company_id: int = 1
    default_destination_id: int | None = None
    upload_limit_bytes: int = 200 * 1024 * 1024
    workers: int = 2
    max_retries: int = 5
    page_size: int = 1000
    search_page_size: int = 10
    consecutive_failure_limit: int = 20
    request_overhead_s: float = 0.9
    throughput_bytes_s: float = 3.7 * 1024 * 1024


def save_settings(db: Database, settings: Settings) -> None:
    with db.transaction() as conn:
        for key, value in asdict(settings).items():
            conn.execute(
                "INSERT INTO configuracao (chave, valor) VALUES (?, ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
                (key, json.dumps(value)),
            )


def load_settings(db: Database) -> Settings:
    stored = {r["chave"]: json.loads(r["valor"]) for r in db.query("SELECT chave, valor FROM configuracao")}
    known = {f.name for f in fields(Settings)}
    settings = Settings(**{k: v for k, v in stored.items() if k in known})
    if not settings.project_id:
        settings.project_id = str(uuid.uuid4())
        save_settings(db, settings)
    return settings


def open_project(path: str | Path) -> tuple[Database, Settings]:
    db = Database(path)
    return db, load_settings(db)
