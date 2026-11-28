"""Pasta de cada fornecedor no GED: identificada pelo nome (spec seção 5, "Pastas no GED")."""
from __future__ import annotations

import threading
import time
from typing import Callable

from docbridge.db import Database, now_iso
from docbridge.events import EventLog


class FolderError(Exception):
    """Pasta do fornecedor não pôde ser definida sem ação humana."""


class FolderResolver:
    def __init__(
        self,
        db: Database,
        client,
        events: EventLog,
        *,
        sleep: Callable[[float], None] = time.sleep,
        recheck_attempts: int = 3,
        recheck_delay_s: float = 10.0,
    ) -> None:
        self.db = db
        self.client = client
        self.events = events
        self.sleep = sleep
        self.recheck_attempts = recheck_attempts
        self.recheck_delay_s = recheck_delay_s
        self._checked: dict[int, int] = {}
        self._locks: dict[int, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock_for(self, fornecedor_id: int) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(fornecedor_id, threading.Lock())

    def _exact_hits(self, chave: str) -> list[int]:
        ids: list[int] = []
        for hit in self.client.search(chave):
            if hit.get("name") == chave:
                folder_id = int(hit["id"])
                if folder_id not in ids:
                    ids.append(folder_id)
        return ids

    def _set(self, fornecedor_id: int, **columns) -> None:
        columns["atualizado_em"] = now_iso()
        assignments = ", ".join(f"{name} = ?" for name in columns)
        self.db.execute(f"UPDATE fornecedor SET {assignments} WHERE id = ?", (*columns.values(), fornecedor_id))

    def ensure(self, fornecedor_id: int) -> int:
        with self._lock_for(fornecedor_id):
            if fornecedor_id in self._checked:
                return self._checked[fornecedor_id]
            row = self.db.one("SELECT * FROM fornecedor WHERE id = ?", (fornecedor_id,))
            chave = row["chave"]
            stored = row["folder_id"]

            hits = self._exact_hits(chave)
            if not hits and stored is None and row["status"] == "CRIANDO":
                for _ in range(self.recheck_attempts):
                    self.sleep(self.recheck_delay_s)
                    hits = self._exact_hits(chave)
                    if hits:
                        break

            if len(hits) > 1:
                self._set(fornecedor_id, status="FALHA", erro=f"Mais de uma pasta com o nome {chave}")
                self.events.emit(
                    "ERRO",
                    "PASTA_DUPLICADA",
                    f"Mais de uma pasta com o nome {chave}: {hits}",
                    fornecedor_id=fornecedor_id,
                    dados={"ids": hits},
                )
                raise FolderError(f"Mais de uma pasta com o nome {chave}")

            if hits:
                folder_id = hits[0]
                if stored is None:
                    self.events.emit(
                        "INFO", "PASTA_REAPROVEITADA", f"Pasta {folder_id} já existia para {chave}", fornecedor_id=fornecedor_id
                    )
                elif stored != folder_id:
                    self.events.emit(
                        "AVISO",
                        "PASTA_NAO_ENCONTRADA",
                        f"Pasta {stored} definida anteriormente para {chave} não foi encontrada; "
                        f"usando pasta {folder_id} encontrada pelo nome",
                        fornecedor_id=fornecedor_id,
                        dados={"folder_id_anterior": stored, "folder_id_novo": folder_id},
                    )
            else:
                if stored is not None:
                    self.events.emit(
                        "AVISO",
                        "PASTA_NAO_ENCONTRADA",
                        f"Pasta {stored} definida anteriormente para {chave} não foi encontrada no Fluig",
                        fornecedor_id=fornecedor_id,
                        dados={"folder_id_anterior": stored},
                    )
                self._set(fornecedor_id, status="CRIANDO")
                response = self.client.create_folder(row["pasta_destino_id"], chave)
                folder_id = int(response["documentId"])
                self._set(fornecedor_id, folder_id=folder_id, status="CRIADA")
                self.events.emit(
                    "INFO",
                    "PASTA_CRIADA",
                    f"Pasta {folder_id} criada para {chave}",
                    fornecedor_id=fornecedor_id,
                    dados={"folder_id_novo": folder_id, "folder_id_anterior": stored},
                )

            self._set(fornecedor_id, folder_id=folder_id, status="CRIADA", erro=None, pasta_conferida_em=now_iso())
            self._checked[fornecedor_id] = folder_id
            return folder_id
