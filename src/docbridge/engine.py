"""Motor de envio: estado gravado antes e depois de cada requisição; nunca duplicar (spec seção 6)."""
from __future__ import annotations

import getpass
import json
import platform
import queue
import random
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from datetime import time as dtime
from typing import Callable

from docbridge.conflicts import pending_conflicts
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


@dataclass
class RunOptions:
    workers: int = 2
    limit: int | None = None
    fornecedor_chave: str | None = None
    stop_at: dtime | None = None


@dataclass
class RunResult:
    execucao_id: int
    processed: int
    reason: str
    counts: dict[str, int]


def carga_counts(db: Database, carga_id: int) -> dict[str, int]:
    return {
        r["status"]: r["n"]
        for r in db.query("SELECT status, COUNT(*) AS n FROM arquivo WHERE carga_id = ? GROUP BY status", (carga_id,))
    }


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
        self._stop = threading.Event()
        self._running = threading.Event()
        self._running.set()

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

    # ---- execução da carga -------------------------------------------

    def request_stop(self) -> None:
        self._stop.set()

    def pause(self) -> None:
        self._running.clear()

    def resume(self) -> None:
        self._running.set()

    def _stop_datetime(self, stop_at: dtime | None) -> datetime | None:
        if stop_at is None:
            return None
        start = self.now()
        moment = datetime.combine(start.date(), stop_at)
        if moment <= start:
            moment += timedelta(days=1)
        return moment

    def recover_orphans(self, carga_id: int) -> int:
        """ENVIANDO órfão: confere na pasta antes de reenviar (spec seção 6)."""
        recovered = 0
        rows = self.db.query(
            "SELECT a.*, c.editar_apos_publicar, f.folder_id FROM arquivo a JOIN carga c ON c.id = a.carga_id "
            "JOIN fornecedor f ON f.id = a.fornecedor_id WHERE a.carga_id = ? AND a.status = 'ENVIANDO'",
            (carga_id,),
        )
        for row in rows:
            if row["folder_id"] is None:
                self._update(row["id"], status="PENDENTE")
                continue
            try:
                found = self._call(lambda: self._find_uploaded(row, row["folder_id"]))
            except FluigError as exc:
                self.events.emit(
                    "ERRO", "CONFERENCIA_FALHOU", f"Não foi possível conferir {row['nome_publicado']}: {exc}", arquivo_id=row["id"]
                )
                continue
            if found:
                self._record_upload(row, found)
                recovered += 1
            else:
                self._update(row["id"], status="PENDENTE")
        return recovered

    def run(
        self,
        carga_id: int,
        options: RunOptions | None = None,
        on_progress: Callable[[dict[str, int]], None] | None = None,
    ) -> RunResult:
        options = options or RunOptions()
        if pending_conflicts(self.db, carga_id):
            raise ValueError("Há conflitos sem decisão nesta carga")
        # _stop não é limpo aqui: um Parar pedido antes de a thread começar precisa valer.
        self._running.set()
        self._consecutive_failures = 0
        self.execucao_id = self.db.insert(
            "INSERT INTO execucao (carga_id, iniciada_em, acao, parametros, maquina, usuario) VALUES (?, ?, ?, ?, ?, ?)",
            (carga_id, now_iso(), "ENVIAR", json.dumps(asdict(options), default=str), platform.node(), getpass.getuser()),
        )
        self.events.execucao_id = self.execucao_id
        self.recover_orphans(carga_id)

        sql = (
            "SELECT a.id FROM arquivo a JOIN fornecedor f ON f.id = a.fornecedor_id WHERE a.carga_id = ? "
            "AND a.status IN ('PENDENTE', 'FALHA', 'ENVIANDO', 'EDICAO_PENDENTE')"
        )
        params: list = [carga_id]
        if options.fornecedor_chave:
            sql += " AND f.chave = ?"
            params.append(options.fornecedor_chave)
        sql += " ORDER BY a.id"
        if options.limit:
            sql += " LIMIT ?"
            params.append(options.limit)
        work: queue.Queue[int] = queue.Queue()
        for row in self.db.query(sql, params):
            work.put(row["id"])

        stop_moment = self._stop_datetime(options.stop_at)
        state = {"reason": None, "processed": 0}
        state_lock = threading.Lock()

        def finish(reason: str) -> None:
            with state_lock:
                if state["reason"] is None:
                    state["reason"] = reason
            self._stop.set()

        def worker() -> None:
            while not self._stop.is_set():
                while not self._running.wait(timeout=0.2):
                    if self._stop.is_set():
                        return
                if stop_moment is not None and self.now() >= stop_moment:
                    finish("HORARIO")
                    return
                try:
                    arquivo_id = work.get_nowait()
                except queue.Empty:
                    return
                try:
                    self.process_file(arquivo_id)
                except AuthError as exc:
                    self.events.emit("ERRO", "AUTENTICACAO", f"Execução interrompida: {exc}", arquivo_id=arquivo_id)
                    finish("AUTENTICACAO")
                except Exception as exc:  # erro inesperado: registra e segue
                    self._update(arquivo_id, status="FALHA", erro=repr(exc))
                    self.events.emit("ERRO", "ERRO_INESPERADO", repr(exc), arquivo_id=arquivo_id)
                    self._failure()
                with state_lock:
                    state["processed"] += 1
                if self._consecutive_failures >= self.settings.consecutive_failure_limit:
                    self.events.emit("ERRO", "FALHAS_SEGUIDAS", f"{self._consecutive_failures} falhas seguidas: execução pausada")
                    finish("FALHAS_SEGUIDAS")
                if on_progress is not None:
                    on_progress(carga_counts(self.db, carga_id))

        threads = [threading.Thread(target=worker, daemon=True) for _ in range(max(1, options.workers))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        reason = state["reason"] or ("PARADA" if self._stop.is_set() and not work.empty() else "CONCLUIDA")
        self._stop.clear()
        self.db.execute(
            "UPDATE execucao SET finalizada_em = ?, resultado = ? WHERE id = ?", (now_iso(), reason, self.execucao_id)
        )
        # eventos de depois (próxima importação, decisões de conflito) não pertencem a esta execução
        self.events.execucao_id = None
        return RunResult(self.execucao_id, state["processed"], reason, carga_counts(self.db, carga_id))
