"""Tela 7 — Histórico e relatórios: cargas, eventos, continuar/reprocessar, relatórios, vínculo e reconciliação."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from docbridge.conflicts import pending_conflicts
from docbridge.csvio import write_csv
from docbridge.history import carga_events, csv_columns, list_cargas, write_execution_summary
from docbridge.progress import fmt_datetime
from docbridge.reports import REPORTS, export_report, export_vinculo, reconcile
from docbridge.ui.dialogs import CSV_FILTER
from docbridge.ui.widgets import Page, RowsModel, fluig_message, make_table, selected_source_rows, status_label

CARGA_HEADERS = ["Carga", "Arquivo CSV", "Importada em", "Usuário", "Linhas", "Enviados", "Pendentes", "Falhas", "Rejeitados", "Estado"]
EVENT_HEADERS = ["Quando", "Nível", "Tipo", "Mensagem"]
DIVERGENCE_HEADERS = ["Tipo", "Pasta", "Nome", "documentId"]
REPORT_LABELS = {
    "rejeitados": "Rejeitados",
    "renomeados": "Renomeados por duplicidade",
    "falhas": "Falhas e edições pendentes",
    "substituidos": "Substituídos",
    "remocoes_pendentes": "Remoções pendentes",
}
REPORT_FILES = {"remocoes_pendentes": "remocoes-pendentes"}


class HistoryPage(Page):
    title = "Histórico e relatórios"

    def __init__(self, session, dialogs, tasks, parent=None) -> None:
        super().__init__(session, dialogs, tasks, parent)
        self.cargas = []
        self.divergences = []
        layout = QVBoxLayout(self)
        actions = QHBoxLayout()
        self.continue_button = QPushButton("Continuar / reprocessar falhas")
        self.continue_button.setToolTip("Abre a execução desta carga: envia só o que ainda não foi enviado")
        self.continue_button.clicked.connect(self.continue_carga)
        self.report_kind = QComboBox()
        for key in REPORTS:
            self.report_kind.addItem(REPORT_LABELS[key], key)
        self.report_button = QPushButton("Exportar relatório…")
        self.report_button.clicked.connect(self.export_selected_report)
        self.summary_button = QPushButton("Resumo da última execução")
        self.summary_button.clicked.connect(self.write_summary)
        self.vinculo_button = QPushButton("Exportar vínculo RM…")
        self.vinculo_button.clicked.connect(self.export_link)
        self.reconcile_button = QPushButton("Reconciliar")
        self.reconcile_button.setToolTip("Compara o banco com o conteúdo das pastas no Fluig (só leitura)")
        self.reconcile_button.clicked.connect(self.reconcile)
        for widget in (
            self.continue_button,
            self.report_kind,
            self.report_button,
            self.summary_button,
            self.vinculo_button,
            self.reconcile_button,
        ):
            actions.addWidget(widget)
        actions.addStretch()
        layout.addLayout(actions)

        split = QSplitter(Qt.Vertical)
        self.carga_model = RowsModel(CARGA_HEADERS)
        self.carga_table = make_table(self.carga_model)
        self.carga_table.selectionModel().selectionChanged.connect(lambda *_: self._carga_selected())
        split.addWidget(self.carga_table)

        self.tabs = QTabWidget()
        events = QWidget()
        elayout = QVBoxLayout(events)
        self.level = QComboBox()
        self.level.addItem("Todos os níveis", None)
        for nivel in ("INFO", "AVISO", "ERRO"):
            self.level.addItem(nivel, nivel)
        self.level.currentIndexChanged.connect(lambda _i: self._carga_selected())
        elayout.addWidget(self.level)
        self.event_model = RowsModel(EVENT_HEADERS)
        elayout.addWidget(make_table(self.event_model))
        self.tabs.addTab(events, "Eventos")
        divergences = QWidget()
        dlayout = QVBoxLayout(divergences)
        self.divergence_info = status_label()
        dlayout.addWidget(self.divergence_info)
        self.divergence_model = RowsModel(DIVERGENCE_HEADERS)
        dlayout.addWidget(make_table(self.divergence_model))
        self.export_divergences_button = QPushButton("Exportar divergências…")
        self.export_divergences_button.clicked.connect(self.export_divergences)
        dlayout.addWidget(self.export_divergences_button)
        self.tabs.addTab(divergences, "Reconciliação")
        split.addWidget(self.tabs)
        layout.addWidget(split, 1)
        self._update_buttons()

    # ---- dados -------------------------------------------------------

    def enter(self) -> None:
        self.cargas = list_cargas(self.session.db)
        self.carga_model.set_rows(
            [
                [c.id, c.nome, fmt_datetime(c.importada_em), c.usuario, c.linhas, c.enviados, c.pendentes, c.falhas, c.rejeitados, c.estado]
                for c in self.cargas
            ],
            keys=[c.id for c in self.cargas],
        )
        if self.cargas:
            self.carga_table.selectRow(0)
        self._carga_selected()

    def selected(self):
        rows = selected_source_rows(self.carga_table)
        return self.cargas[rows[0]] if rows else None

    def _carga_selected(self) -> None:
        carga = self.selected()
        if carga is None:
            self.event_model.set_rows([])
        else:
            events = carga_events(self.session.db, carga.id, self.level.currentData())
            self.event_model.set_rows([[fmt_datetime(e["quando"]), e["nivel"], e["tipo"], e["mensagem"]] for e in events])
        self._update_buttons()

    def _update_buttons(self) -> None:
        carga = self.selected()
        has = carga is not None
        self.continue_button.setEnabled(has and carga.pendentes > 0)
        self.summary_button.setEnabled(has and carga.execucoes > 0)
        for button in (self.report_button, self.vinculo_button, self.reconcile_button):
            button.setEnabled(has)
        self.export_divergences_button.setEnabled(bool(self.divergences))

    def can_advance(self) -> bool:
        return False

    def can_back(self) -> bool:
        return False

    # ---- ações -------------------------------------------------------

    def continue_carga(self) -> None:
        carga = self.selected()
        s = self.session
        s.start_new_import()
        s.carga_id = carga.id
        self.go.emit(4 if pending_conflicts(s.db, carga.id) else 5)

    def _save_path(self, title: str, name: str) -> str | None:
        self.session.reports_dir.mkdir(parents=True, exist_ok=True)
        return self.dialogs.save_file(title, CSV_FILTER, str(self.session.reports_dir / name))

    def export_selected_report(self) -> None:
        carga = self.selected()
        kind = self.report_kind.currentData()
        path = self._save_path("Exportar relatório", f"{REPORT_FILES.get(kind, kind)}-carga-{carga.id}.csv")
        if path:
            count = export_report(self.session.db, carga.id, kind, path)
            self.dialogs.info("Relatório", f"{count} linha(s) gravadas em:\n{path}")

    def write_summary(self) -> None:
        carga = self.selected()
        row = self.session.db.one("SELECT MAX(id) FROM execucao WHERE carga_id = ?", (carga.id,))
        path = write_execution_summary(self.session.db, row[0], self.session.reports_dir)
        self.dialogs.info("Resumo da execução", f"Resumo gravado em:\n{path}")

    def export_link(self) -> None:
        carga = self.selected()
        choice = self.dialogs.choose_columns("Exportar vínculo RM", csv_columns(self.session.db, carga.id))
        if choice is None:
            return
        extra, only_this = choice
        name = f"vinculo-carga-{carga.id}.csv" if only_this else "vinculo-projeto.csv"
        path = self._save_path("Exportar vínculo", name)
        if path:
            count = export_vinculo(self.session.db, path, carga_id=carga.id if only_this else None, extra_columns=extra)
            self.dialogs.info("Vínculo", f"{count} documento(s) enviados gravados em:\n{path}")

    def reconcile(self) -> None:
        s = self.session
        if s.client is None:
            self.dialogs.error("Sem credenciais", "Informe as credenciais e teste a conexão na etapa 1.")
            return
        carga = self.selected()
        self.reconcile_button.setEnabled(False)
        self.divergence_info.setText("Reconciliando: lendo as pastas no Fluig…")
        self.tabs.setCurrentIndex(1)
        self.tasks.run(
            lambda: reconcile(s.db, s.client, carga_id=carga.id, page_size=s.settings.page_size),
            self._reconciled,
            self._reconcile_failed,
        )

    def _reconciled(self, divergences) -> None:
        self.divergences = divergences
        self.divergence_model.set_rows([[d.tipo, d.pasta, d.nome, d.document_id] for d in divergences])
        self.divergence_info.setText(
            "Nenhuma divergência: o banco e as pastas no Fluig batem."
            if not divergences
            else f"{len(divergences)} divergência(s) encontrada(s)."
        )
        self._update_buttons()

    def _reconcile_failed(self, exc: Exception) -> None:
        self.divergence_info.setText(f"Não foi possível reconciliar: {fluig_message(exc)}")
        self._update_buttons()

    def export_divergences(self) -> None:
        carga = self.selected()
        path = self._save_path("Exportar divergências", f"reconciliacao-carga-{carga.id}.csv")
        if path:
            count = write_csv(path, ["tipo", "pasta", "nome", "document_id"], [[d.tipo, d.pasta, d.nome, d.document_id] for d in self.divergences])
            self.dialogs.info("Reconciliação", f"{count} linha(s) gravadas em:\n{path}")
