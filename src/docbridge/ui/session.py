"""Estado da janela (sem Qt): projeto aberto, credenciais em memória, rascunho da importação e carga atual."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import keyring.errors

from docbridge.credentials import Credentials, forget, make_client, recall, remember
from docbridge.csvio import CsvData, read_csv
from docbridge.db import Database
from docbridge.events import EventLog
from docbridge.fluig.client import ConnectionReport
from docbridge.importer import ImportSummary, Mapping
from docbridge.rules import EditOptions
from docbridge.settings import Settings, open_project, save_settings

ClientFactory = Callable[[Settings, Credentials, EventLog], Any]


@dataclass
class ImportDraft:
    """O que a tela 2 escolheu; vira uma carga só quando a tela 3 manda importar."""

    csv_path: Path
    data: CsvData
    pasta_destino_id: int | None = None
    mapping: Mapping | None = None


class Session:
    def __init__(self, client_factory: ClientFactory = make_client) -> None:
        self.client_factory = client_factory
        self._reset()

    def _reset(self) -> None:
        self.path: Path | None = None
        self.db: Database | None = None
        self.settings: Settings | None = None
        self.events: EventLog | None = None
        self.creds: Credentials | None = None
        self.client: Any = None
        self.connection: ConnectionReport | None = None
        self.document_types: list[tuple[str, str]] = []
        self.topics: list[tuple[int, str]] = []
        self.draft: ImportDraft | None = None
        self.edit: EditOptions | None = None
        self.carga_id: int | None = None
        self.summary: ImportSummary | None = None

    # ---- projeto -----------------------------------------------------

    @property
    def is_open(self) -> bool:
        return self.db is not None

    @property
    def logs_dir(self) -> Path:
        assert self.path is not None
        return self.path.parent / "logs"

    @property
    def reports_dir(self) -> Path:
        assert self.path is not None
        return self.path.parent / "relatorios"

    def open(self, path: str | Path) -> None:
        self.close()
        self.path = Path(path)
        self.db, self.settings = open_project(self.path)
        self.events = EventLog(self.db, log_dir=self.logs_dir)
        creds = self.recall_credentials()
        if creds is not None and self.settings.host:
            self.set_credentials(creds, remember_them=True)

    def close(self) -> None:
        if self.events is not None:
            self.events.close()
        if self.db is not None:
            self.db.close()
        self._reset()

    def save_settings(self) -> None:
        assert self.db is not None and self.settings is not None
        save_settings(self.db, self.settings)

    # ---- credenciais e conexão ---------------------------------------

    def recall_credentials(self) -> Credentials | None:
        assert self.settings is not None
        try:
            return recall(self.settings.project_id)
        except keyring.errors.KeyringError:
            return None

    def set_credentials(self, creds: Credentials, *, remember_them: bool) -> bool:
        """Credenciais ficam na memória; com remember_them, também no cofre do sistema (P35).

        Devolve False se o cofre não pôde guardar (ex.: Linux sem GNOME Keyring/KWallet): as chaves
        continuam valendo nesta sessão, só na memória.
        """
        assert self.settings is not None and self.events is not None
        self.creds = creds
        self.client = self.client_factory(self.settings, creds, self.events)
        self.connection = None
        if not remember_them:
            self.forget_credentials()
            return True
        try:
            remember(self.settings.project_id, creds)
        except keyring.errors.KeyringError:
            return False
        return True

    def forget_credentials(self) -> None:
        assert self.settings is not None
        try:
            forget(self.settings.project_id)
        except keyring.errors.KeyringError:
            pass

    def test_connection(self) -> ConnectionReport:
        """Roda fora da thread da janela. Carrega também as listas de tipos e assuntos (tela 3)."""
        if self.client is None:
            raise RuntimeError("Informe as credenciais antes de testar a conexão")
        report = self.client.check_connection()
        self.document_types = self.client.list_document_types()
        self.topics = self.client.list_topics()
        self.connection = report
        return report

    # ---- importação --------------------------------------------------

    def load_csv(self, path: str | Path) -> ImportDraft:
        self.draft = ImportDraft(csv_path=Path(path), data=read_csv(path))
        self.edit = None
        return self.draft

    def start_new_import(self) -> None:
        self.draft = None
        self.edit = None
        self.carga_id = None
        self.summary = None
