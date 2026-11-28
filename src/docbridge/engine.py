"""Motor de envio: estado gravado antes e depois de cada requisição; nunca duplicar (spec seção 6)."""
from __future__ import annotations

import json
import random
import threading
import time
from datetime import datetime
from typing import Callable

from docbridge.db import Database, now_iso
from docbridge.events import EventLog
from docbridge.fluig import FluigError
from docbridge.fluig.edit import build_edit_payload, edit_succeeded
from docbridge.folders import FolderError, FolderResolver
from docbridge.names import name_key
from docbridge.settings import Settings

BACKOFF_S = (2, 4, 8, 16, 32)
DONE = ("ENVIADO", "REJEITADO", "SUBSTITUIDO")
DELETE_RETRYABLE = (408, 429, 502, 503, 504)


class AuthError(Exception):
    """401: credenciais, token ou relógio. A execução inteira deve parar."""


class LoadEngine:
    def __init__(
        self,
        db: Database,
        client,
        events: EventLog,
        settings: Settings,
        *,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.db = db
        self.client = client
        self.events = events
        self.settings = settings
        self.sleep = sleep
        self.now = now
        self.resolver = FolderResolver(db, client, events, sleep=sleep)
        self.execucao_id: int | None = None
        self._fail_lock = threading.Lock()
        self._consecutive_failures = 0

    # ---- utilitários -------------------------------------------------

    def _delay(self, attempt: int) -> float:
        base = BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)]
        return base + random.uniform(0, base * 0.25)

    def _call(self, fn: Callable):
        """Executa fn repetindo erros transitórios com backoff; 401 vira AuthError."""
        attempts = max(1, self.settings.max_retries)
        for attempt in range(attempts):
            try:
                return fn()
            except FluigError as exc:
                if exc.kind == "auth":
                    raise AuthError(str(exc)) from exc
                if exc.kind != "transient" or attempt == attempts - 1:
                    raise
                self.sleep(self._delay(attempt))
        raise AssertionError("inalcançável")

    def _update(self, arquivo_id: int, **columns) -> None:
        assignments = ", ".join(f"{name} = ?" for name in columns)
        self.db.execute(f"UPDATE arquivo SET {assignments} WHERE id = ?", (*columns.values(), arquivo_id))

    def _row(self, arquivo_id: int):
        return self.db.one(
            "SELECT a.*, c.editar_apos_publicar FROM arquivo a JOIN carga c ON c.id = a.carga_id WHERE a.id = ?",
            (arquivo_id,),
        )

    def _failure(self) -> int:
        with self._fail_lock:
            self._consecutive_failures += 1
            return self._consecutive_failures

    def _success(self) -> None:
        with self._fail_lock:
            self._consecutive_failures = 0

    # ---- envio -------------------------------------------------------

    def _find_uploaded(self, row, folder_id: int) -> dict | None:
        """Procura na pasta um documento com o nome publicado que o banco ainda não conhece."""
        known = {
            r["document_id"]
            for r in self.db.query(
                "SELECT document_id FROM arquivo WHERE fornecedor_id = ? AND document_id IS NOT NULL", (row["fornecedor_id"],)
            )
        }
        wanted = name_key(row["nome_publicado"])
        for doc in self.client.list_folder_documents(folder_id, self.settings.page_size):
            if int(doc["documentId"]) in known:
                continue
            if name_key(doc.get("physicalFileName") or doc.get("documentDescription") or "") == wanted:
                return doc
        return None

    def _record_upload(self, row, response: dict) -> str:
        status = "EDICAO_PENDENTE" if row["editar_apos_publicar"] else "ENVIADO"
        crc = response.get("crc")
        self._update(
            row["id"],
            status=status,
            document_id=int(response["documentId"]),
            versao=int(response.get("version") or 1000),
            crc_fluig=int(crc) if crc is not None else None,
            upload_resposta=json.dumps(response, ensure_ascii=False),
            enviado_em=now_iso(),
            http_status=200,
            erro=None,
        )
        self._success()
        return status

    def _upload(self, row) -> str:
        try:
            folder_id = self._call(lambda: self.resolver.ensure(row["fornecedor_id"]))
        except (FolderError, FluigError) as exc:
            status = getattr(exc, "status", None)
            self._update(row["id"], status="FALHA", http_status=status, erro=f"Pasta: {exc}")
            self._failure()
            return "FALHA"

        if row["tentativas"] > 0 or row["status"] == "ENVIANDO":
            try:
                found = self._call(lambda: self._find_uploaded(row, folder_id))
            except FluigError as exc:
                self._update(row["id"], erro=f"Conferência: {exc}")
                self._failure()
                return row["status"]
            if found:
                return self._record_upload(row, found)

        self._update(row["id"], status="ENVIANDO", tentativas=row["tentativas"] + 1, execucao_id=self.execucao_id)
        attempts = max(1, self.settings.max_retries)
        last: FluigError | None = None
        for attempt in range(attempts):
            try:
                response = self.client.upload_publish(folder_id, row["nome_publicado"], row["caminho_local"])
                return self._record_upload(row, response)
            except OSError as exc:
                self._update(row["id"], status="REJEITADO", motivo="Documento não encontrado", erro=str(exc))
                self.events.emit("AVISO", "DOCUMENTO_NAO_ENCONTRADO", row["caminho_local"], arquivo_id=row["id"])
                return "REJEITADO"
            except FluigError as exc:
                if exc.kind == "auth":
                    self._update(row["id"], status="FALHA", http_status=401, erro=str(exc))
                    raise AuthError(str(exc)) from exc
                if exc.kind == "permanent":
                    self._update(
                        row["id"],
                        status="REJEITADO",
                        motivo=f"Recusado pelo Fluig (HTTP {exc.status})",
                        http_status=exc.status,
                        erro=exc.body,
                    )
                    self._failure()
                    return "REJEITADO"
                last = exc
                if attempt == attempts - 1:
                    break
                self.sleep(self._delay(attempt))
                try:
                    found = self._call(lambda: self._find_uploaded(row, folder_id))
                except FluigError as check_exc:
                    self._update(row["id"], erro=f"Conferência: {check_exc}")
                    self._failure()
                    return "ENVIANDO"
                if found:
                    return self._record_upload(row, found)
        self._update(row["id"], status="FALHA", http_status=last.status if last else None, erro=str(last))
        self._failure()
        return "FALHA"

    # ---- edição e substituição ---------------------------------------

    def _edit(self, row) -> bool:
        upload = json.loads(row["upload_resposta"])
        values = json.loads(row["edicao_valores"] or "{}")
        payload = build_edit_payload(upload, values, company_id=self.settings.company_id)
        try:
            response = self._call(lambda: self.client.edit_document(payload))
        except FluigError as exc:
            self._update(row["id"], http_status=exc.status, erro=f"Edição: {exc}")
            self._failure()
            return False
        if not edit_succeeded(response, upload["documentId"]):
            self._update(row["id"], erro=f"Edição: resposta inesperada {response}")
            self._failure()
            return False
        self._update(row["id"], status="ENVIADO", editado_em=now_iso(), erro=None)
        self._success()
        return True

    def _remove_old(self, row) -> None:
        old = self.db.one("SELECT * FROM arquivo WHERE id = ?", (row["substitui_id"],))
        document_id = old["document_id"]
        attempts = max(1, self.settings.max_retries)
        for attempt in range(attempts):
            try:
                self.client.delete_document(document_id)
            except FluigError as exc:
                if exc.status == 404:
                    self._update(old["id"], status="SUBSTITUIDO", removido_em=now_iso())
                    self.events.emit(
                        "AVISO",
                        "DOCUMENTO_JA_REMOVIDO",
                        f"Documento {document_id} já não existia no Fluig",
                        fornecedor_id=old["fornecedor_id"],
                        arquivo_id=old["id"],
                    )
                    return
                if exc.kind == "auth":
                    raise AuthError(str(exc)) from exc
                retryable = exc.status is None or exc.status in DELETE_RETRYABLE
                if retryable and attempt < attempts - 1:
                    self.sleep(self._delay(attempt))
                    continue
                self._update(old["id"], status="REMOCAO_FALHOU", erro=exc.body or str(exc))
                self.events.emit(
                    "ERRO",
                    "REMOCAO_FALHOU",
                    f"Não foi possível remover o documento {document_id}: HTTP {exc.status}",
                    fornecedor_id=old["fornecedor_id"],
                    arquivo_id=old["id"],
                    dados={"corpo": exc.body},
                )
                return
            self._update(old["id"], status="SUBSTITUIDO", removido_em=now_iso())
            self.events.emit(
                "INFO",
                "DOCUMENTO_REMOVIDO",
                f"Documento {document_id} substituído por {row['document_id']} (foi para a lixeira)",
                fornecedor_id=old["fornecedor_id"],
                arquivo_id=old["id"],
            )
            return

    # ---- um arquivo --------------------------------------------------

    def process_file(self, arquivo_id: int) -> str:
        row = self._row(arquivo_id)
        if row["status"] in DONE:
            return row["status"]
        if row["status"] != "EDICAO_PENDENTE":
            status = self._upload(row)
            if status not in ("EDICAO_PENDENTE", "ENVIADO"):
                return status
            row = self._row(arquivo_id)
        if row["status"] == "EDICAO_PENDENTE":
            if not self._edit(row):
                return "EDICAO_PENDENTE"
            row = self._row(arquivo_id)
        if row["substitui_id"] is not None:
            old = self.db.one("SELECT status FROM arquivo WHERE id = ?", (row["substitui_id"],))
            if old["status"] not in ("SUBSTITUIDO", "REMOCAO_FALHOU"):
                self._remove_old(row)
        return "ENVIADO"
