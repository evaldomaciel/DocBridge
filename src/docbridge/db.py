"""Banco de controle do projeto (SQLite): fonte da verdade da carga."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS configuracao (
  chave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS carga (
  id INTEGER PRIMARY KEY,
  arquivo_csv TEXT NOT NULL,
  sha256_csv TEXT NOT NULL,
  linhas INTEGER NOT NULL,
  importada_em TEXT NOT NULL,
  usuario TEXT NOT NULL,
  maquina TEXT NOT NULL,
  pasta_destino_id INTEGER NOT NULL,
  mapeamento TEXT NOT NULL,
  editar_apos_publicar INTEGER NOT NULL,
  edicao TEXT
);

CREATE TABLE IF NOT EXISTS fornecedor (
  id INTEGER PRIMARY KEY,
  pasta_destino_id INTEGER NOT NULL,
  chave TEXT NOT NULL,
  folder_id INTEGER,
  status TEXT NOT NULL DEFAULT 'PENDENTE',
  pasta_conferida_em TEXT,
  erro TEXT,
  atualizado_em TEXT,
  UNIQUE (pasta_destino_id, chave)
);

CREATE TABLE IF NOT EXISTS arquivo (
  id INTEGER PRIMARY KEY,
  carga_id INTEGER NOT NULL REFERENCES carga(id),
  fornecedor_id INTEGER REFERENCES fornecedor(id),
  linha INTEGER NOT NULL,
  id_origem TEXT,
  linha_csv TEXT NOT NULL,
  caminho_local TEXT NOT NULL,
  nome_original TEXT NOT NULL,
  nome_publicado TEXT,
  tamanho_bytes INTEGER,
  sha256 TEXT,
  status TEXT NOT NULL,
  motivo TEXT,
  conflita_com_id INTEGER REFERENCES arquivo(id),
  acao_conflito TEXT,
  substitui_id INTEGER REFERENCES arquivo(id),
  removido_em TEXT,
  tentativas INTEGER NOT NULL DEFAULT 0,
  document_id INTEGER,
  versao INTEGER,
  crc_fluig INTEGER,
  upload_resposta TEXT,
  edicao_valores TEXT,
  editado_em TEXT,
  http_status INTEGER,
  erro TEXT,
  enviado_em TEXT,
  execucao_id INTEGER
);

CREATE INDEX IF NOT EXISTS ix_arquivo_carga_status ON arquivo (carga_id, status);
CREATE INDEX IF NOT EXISTS ix_arquivo_fornecedor ON arquivo (fornecedor_id);

CREATE TABLE IF NOT EXISTS execucao (
  id INTEGER PRIMARY KEY,
  carga_id INTEGER,
  iniciada_em TEXT,
  finalizada_em TEXT,
  acao TEXT,
  parametros TEXT,
  resultado TEXT,
  maquina TEXT,
  usuario TEXT
);

CREATE TABLE IF NOT EXISTS evento (
  id INTEGER PRIMARY KEY,
  execucao_id INTEGER,
  quando TEXT NOT NULL,
  nivel TEXT NOT NULL,
  tipo TEXT NOT NULL,
  fornecedor_id INTEGER,
  arquivo_id INTEGER,
  mensagem TEXT NOT NULL,
  dados TEXT
);
"""


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    """Conexão única, protegida por trava: um escritor por vez (spec, seção 6)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)

    def execute(self, sql: str, params: tuple | list | dict = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, params)

    def insert(self, sql: str, params: tuple | list | dict = ()) -> int:
        with self._lock:
            return int(self._conn.execute(sql, params).lastrowid)

    def query(self, sql: str, params: tuple | list | dict = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple | list | dict = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def close(self) -> None:
        with self._lock:
            self._conn.close()
