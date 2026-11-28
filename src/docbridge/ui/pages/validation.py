"""Tela 4 — Validação: totais, avisos, linhas por regra, estimativa e tabela filtrável com o motivo por linha."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from docbridge.conflicts import pending_conflicts
from docbridge.history import carga_rows, discard_carga
from docbridge.progress import fmt_bytes, fmt_duration
from docbridge.reports import estimate, export_report
from docbridge.rules import ATTRIBUTES
from docbridge.ui.dialogs import CSV_FILTER
from docbridge.ui.widgets import FilterProxy, Page, RowsModel, make_table, status_label

HEADERS = ["Linha", "Pasta", "Nome no CSV", "Nome publicado", "Situação", "Motivo"]
FILTERS = {
    "Todas as linhas": None,
    "Aceitas": {"Aceita", "Renomeada", "Conflito"},
    "Rejeitadas": {"Rejeitada"},
    "Renomeadas": {"Renomeada"},
    "Conflitos": {"Conflito"},
}


def situation(row) -> str:
    if row["status"] == "REJEITADO":
        return "Rejeitada"
    if row["conflita_com_id"] is not None and row["nome_publicado"] is None:
        return "Conflito"
    if row["nome_publicado"] and row["nome_publicado"] != row["nome_original"]:
        return "Renomeada"
    return "Aceita"


class ValidationPage(Page):
    title = "Validação"

    def __init__(self, session, dialogs, tasks, parent=None) -> None:
        super().__init__(session, dialogs, tasks, parent)
        layout = QVBoxLayout(self)
        totals = QGroupBox("Totais")
        grid = QGridLayout(totals)
        self.totals: dict[str, QLabel] = {}
        for column, (key, label) in enumerate(
            (("total", "Linhas"), ("ok", "Aceitas"), ("rejeitados", "Rejeitadas"), ("renomeados", "Renomeadas"), ("conflitos", "Conflitos"))
        ):
            grid.addWidget(QLabel(label), 0, column)
            value = QLabel("0")
            value.setStyleSheet("font-size: 18px; font-weight: bold;")
            grid.addWidget(value, 1, column)
            self.totals[key] = value
        layout.addWidget(totals)
        self.warnings = status_label()
        layout.addWidget(self.warnings)
        self.rule_hits = status_label()
        layout.addWidget(self.rule_hits)
        self.estimate_label = status_label()
        layout.addWidget(self.estimate_label)

        bar = QHBoxLayout()
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(list(FILTERS))
        self.filter_combo.currentTextChanged.connect(self._apply_filter)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Procurar (pasta, nome, motivo…)")
        self.search.textChanged.connect(lambda text: self.proxy.setFilterFixedString(text))
        self.export_button = QPushButton("Exportar rejeitados…")
        self.export_button.clicked.connect(self.export_rejected)
        bar.addWidget(self.filter_combo)
        bar.addWidget(self.search, 1)
        bar.addWidget(self.export_button)
        layout.addLayout(bar)

        self.model = RowsModel(HEADERS)
        self.proxy = FilterProxy()
        self.proxy.setSourceModel(self.model)
        self.table = make_table(self.proxy)
        layout.addWidget(self.table, 1)

    def enter(self) -> None:
        s = self.session
        summary = s.summary
        for key, label in self.totals.items():
            label.setText(str(getattr(summary, key)))
        self.warnings.setText("\n".join(f"Aviso: {a}" for a in summary.avisos))
        lines = []
        if s.edit is not None:
            for number, (rule, hits) in enumerate(zip(s.edit.rules, summary.rule_hits), start=1):
                alert = "  ← nenhuma linha: confira a coluna e o valor" if hits == 0 else ""
                lines.append(
                    f"Regra {number}: {rule.column} = {rule.equals} → {ATTRIBUTES[rule.attribute]}: {hits} linha(s){alert}"
                )
        self.rule_hits.setText("\n".join(lines))
        workers = s.settings.workers
        without = estimate(s.db, s.carga_id, s.settings, workers, edit=False)
        with_edit = estimate(s.db, s.carga_id, s.settings, workers, edit=True)
        chosen = with_edit if s.edit is not None else without
        self.estimate_label.setText(
            f"Simulação: {chosen.files} arquivo(s), {fmt_bytes(chosen.bytes)}, {chosen.folders_to_check} pasta(s) a conferir. "
            f"Tempo estimado com {workers} workers: sem edição {fmt_duration(without.parallel_s)}; "
            f"com edição {fmt_duration(with_edit.parallel_s)}. Nada foi gravado no Fluig."
        )
        rows = carga_rows(s.db, s.carga_id)
        self.model.set_rows(
            [[r["linha"], r["chave"], r["nome_original"], r["nome_publicado"], situation(r), r["motivo"]] for r in rows],
            keys=[r["id"] for r in rows],
        )
        self._apply_filter(self.filter_combo.currentText())

    def _apply_filter(self, name: str) -> None:
        self.proxy.set_column_filter(4, FILTERS[name])

    def export_rejected(self) -> None:
        s = self.session
        start = str(s.reports_dir / f"rejeitados-carga-{s.carga_id}.csv")
        s.reports_dir.mkdir(parents=True, exist_ok=True)
        path = self.dialogs.save_file("Exportar rejeitados", CSV_FILTER, start)
        if path:
            count = export_report(s.db, s.carga_id, "rejeitados", path)
            self.dialogs.info("Rejeitados", f"{count} linha(s) gravadas em:\n{path}")

    def can_advance(self) -> bool:
        return self.session.summary is not None and self.session.summary.ok > 0

    def advance(self) -> None:
        summary = self.session.summary
        if summary.avisos and not self.dialogs.confirm(
            "Avisos da validação", "\n".join(summary.avisos) + "\n\nContinuar assim mesmo?"
        ):
            return
        conflicts = pending_conflicts(self.session.db, self.session.carga_id)
        self.go.emit(self.index + 1 if conflicts else self.index + 2)

    def back(self) -> None:
        if not self.dialogs.confirm(
            "Voltar e descartar a importação",
            "Voltar descarta esta importação (nada foi enviado ao Fluig) para você mudar as escolhas. Continuar?",
        ):
            return
        try:
            discard_carga(self.session.db, self.session.carga_id)
        except ValueError as exc:
            self.dialogs.error("Não foi possível descartar", str(exc))
            return
        self.session.carga_id = None
        self.session.summary = None
        self.go.emit(self.index - 1)
