"""Fluig em memória para testar pastas e o motor sem rede."""
import threading
import zlib
from pathlib import Path

import keyring
import keyring.errors
from keyring.backend import KeyringBackend

from docbridge.fluig import FluigError
from docbridge.fluig.client import ConnectionReport


class FakeFluig:
    def __init__(self):
        self.folders: dict[int, tuple[int, str]] = {}
        self.docs: dict[int, dict] = {}
        self.calls: list[tuple] = []
        self.fail: dict[str, list[Exception]] = {}
        self.extra_hits: dict[str, list[dict]] = {}
        self.edit_response: dict | None = None
        self._next_id = 5000
        self._lock = threading.RLock()

    def _maybe_fail(self, key):
        queue = self.fail.get(key)
        if queue:
            raise queue.pop(0)

    def _new_id(self):
        self._next_id += 1
        return self._next_id

    def count(self, name):
        return sum(1 for call in self.calls if call[0] == name)

    def search(self, pattern, limit=10):
        with self._lock:
            self.calls.append(("search", pattern))
            self._maybe_fail("search")
            hits = [{"id": str(fid), "name": alias} for fid, (_, alias) in self.folders.items() if pattern in alias]
            hits += [{"id": str(d["documentId"]), "name": d["documentDescription"]} for d in self.docs.values() if pattern in d["documentDescription"]]
            return hits + self.extra_hits.get(pattern, [])

    def create_folder(self, parent_id, alias):
        with self._lock:
            self.calls.append(("create_folder", parent_id, alias))
            self._maybe_fail("create_folder")
            folder_id = self._new_id()
            self.folders[folder_id] = (parent_id, alias)
            return {"documentId": folder_id, "parentDocumentId": parent_id, "documentDescription": alias}

    def upload_publish(self, folder_id, file_name, path):
        content = Path(path).read_bytes()
        with self._lock:
            self.calls.append(("upload", folder_id, file_name))
            self._maybe_fail("upload_before")
            document_id = self._new_id()
            doc = {
                "companyId": 1,
                "documentId": document_id,
                "version": 1000,
                "parentDocumentId": folder_id,
                "documentDescription": file_name,
                "phisicalFile": file_name,
                "documentType": "2",
                "crc": zlib.crc32(content),
            }
            self.docs[document_id] = doc
            self._maybe_fail("upload_after")
            return dict(doc)

    def list_folder_documents(self, folder_id, page_size=1000):
        with self._lock:
            self.calls.append(("list", folder_id))
            self._maybe_fail("list")
            return [
                {
                    "documentId": d["documentId"],
                    "version": d["version"],
                    "parentDocumentId": folder_id,
                    "documentDescription": d["documentDescription"],
                    "physicalFileName": d["phisicalFile"],
                    "documentType": "2",
                }
                for d in self.docs.values()
                if d["parentDocumentId"] == folder_id
            ]

    def edit_document(self, payload):
        with self._lock:
            self.calls.append(("edit", payload))
            self._maybe_fail("edit")
            if self.edit_response is not None:
                return self.edit_response
            return {
                "documentId": str(payload["documentId"]),
                "version": str(payload["version"]),
                "msgId": f"Document Edited:{payload['documentDescription']}",
            }

    def delete_document(self, document_id):
        with self._lock:
            self.calls.append(("delete", document_id))
            self._maybe_fail("delete")
            if document_id not in self.docs:
                raise FluigError(404, "{Documento com id {0} não foi encontrado.}", "DELETE")
            del self.docs[document_id]

    # ---- leituras usadas pelas telas (Plano 2) ----------------------

    document_types = [("Contratos", "Contratos"), ("Financeiro", "Financeiro")]
    topics = [(1, "Geral"), (2, "Qualificação de Fornecedor")]

    def check_connection(self):
        with self._lock:
            self.calls.append(("check",))
            self._maybe_fail("check")
            return ConnectionReport(clock_skew_s=0.4, document_types=len(self.document_types), topics=len(self.topics))

    def list_document_types(self, rows=100):
        with self._lock:
            self.calls.append(("types",))
            return list(self.document_types)

    def list_topics(self):
        with self._lock:
            self.calls.append(("topics",))
            return list(self.topics)

    def probe_folder(self, folder_id):
        with self._lock:
            self.calls.append(("probe", folder_id))
            self._maybe_fail("probe")
            return sum(1 for d in self.docs.values() if d["parentDocumentId"] == folder_id)


class MemoryKeyring(KeyringBackend):
    """Cofre em memória: os testes nunca tocam no cofre real do sistema."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.store = {}

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def get_password(self, service, username):
        return self.store.get((service, username))

    def delete_password(self, service, username):
        if (service, username) not in self.store:
            raise keyring.errors.PasswordDeleteError(username)
        del self.store[(service, username)]


class FakeDialogs:
    """Respostas prontas para as caixas de diálogo; guarda tudo o que foi mostrado."""

    def __init__(self):
        self.messages: list[tuple[str, str, str]] = []
        self.answers: list[bool] = []
        self.files: list[str] = []
        self.columns_choice: tuple[list[str], bool] | None = ([], True)
        self.offered_columns: list[str] | None = None

    def _show(self, kind, title, text):
        self.messages.append((kind, title, text))

    def info(self, title, text):
        self._show("info", title, text)

    def warning(self, title, text):
        self._show("warning", title, text)

    def error(self, title, text):
        self._show("error", title, text)

    def confirm(self, title, text):
        self._show("confirm", title, text)
        return self.answers.pop(0) if self.answers else True

    def open_file(self, title, file_filter, start=""):
        return self.files.pop(0) if self.files else None

    def save_file(self, title, file_filter, start=""):
        return self.files.pop(0) if self.files else None

    def choose_columns(self, title, columns):
        self.offered_columns = list(columns)
        return self.columns_choice

    def kinds(self):
        return [m[0] for m in self.messages]

    def last(self, kind):
        return next(m for m in reversed(self.messages) if m[0] == kind)
