"""Tela 5 — Conflitos (carga incremental): substituir ou acrescentar cada arquivo que já existe no fornecedor."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout

from docbridge.conflicts import ConflictError, decide_conflicts, pending_conflicts
from docbridge.progress import fmt_datetime
from docbridge.ui.widgets import FilterProxy, Page, RowsModel, help_label, make_table, selected_source_rows, status_label

HEADERS = ["Pasta", "Arquivo novo", "Já enviado como", "Enviado em", "Ação"]
ACTION_COLUMN = 4
LABELS = {"SUBSTITUIR": "Substituir", "ACRESCENTAR": "Acrescentar", None: ""}


class ConflictsPage(Page):
    title = "Conflitos"

    def __init__(self, session, dialogs, tasks, parent=None) -> None:
        super().__init__(session, dialogs, tasks, parent)
        self.decisions: dict[int, str] = {}
        layout = QVBoxLayout(self)
        layout.addWidget(
            help_label(
                "Estes arquivos têm o mesmo nome de um documento já enviado para o mesmo fornecedor. "
                "Substituir: envia o novo e depois remove o antigo (vai para a lixeira do Fluig e ocupa a cota até ela "
                "ser esvaziada). Acrescentar: envia o novo com sufixo (2), (3)… e o antigo permanece. "
                "Só é possível avançar quando todos tiverem uma ação."
            )
        )
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filtrar (pasta ou nome)")
        self.search.textChanged.connect(lambda text: self.proxy.setFilterFixedString(text))
        bar.addWidget(self.search, 1)
        self.replace_selected = QPushButton("Substituir selecionados")
        self.append_selected = QPushButton("Acrescentar selecionados")
        self.replace_all = QPushButton("Substituir todos (do filtro)")
        self.append_all = QPushButton("Acrescentar todos (do filtro)")
        self.replace_selected.clicked.connect(lambda: self.set_action(self.selected_rows(), "SUBSTITUIR"))
        self.append_selected.clicked.connect(lambda: self.set_action(self.selected_rows(), "ACRESCENTAR"))
        self.replace_all.clicked.connect(lambda: self.set_action(self.proxy.source_rows(), "SUBSTITUIR"))
        self.append_all.clicked.connect(lambda: self.set_action(self.proxy.source_rows(), "ACRESCENTAR"))
        for button in (self.replace_selected, self.append_selected, self.replace_all, self.append_all):
            bar.addWidget(button)
        layout.addLayout(bar)
        self.model = RowsModel(HEADERS)
        self.proxy = FilterProxy()
        self.proxy.setSourceModel(self.model)
        self.table = make_table(self.proxy)
        layout.addWidget(self.table, 1)
        self.counter = status_label()
        layout.addWidget(self.counter)

    def enter(self) -> None:
        rows = pending_conflicts(self.session.db, self.session.carga_id)
        ids = [r["id"] for r in rows]
        self.decisions = {k: v for k, v in self.decisions.items() if k in ids}
        self.model.set_rows(
            [
                [r["chave"], r["nome_original"], r["nome_existente"], fmt_datetime(r["enviado_em_existente"]), LABELS[self.decisions.get(r["id"])]]
                for r in rows
            ],
            keys=ids,
        )
        self._update_counter()

    def selected_rows(self) -> list[int]:
        return selected_source_rows(self.table)

    def set_action(self, source_rows: list[int], action: str) -> None:
        for row in source_rows:
            self.decisions[self.model.keys[row]] = action
            self.model.set_cell(row, ACTION_COLUMN, LABELS[action])
        self._update_counter()

    def _update_counter(self) -> None:
        total = len(self.model.keys)
        self.counter.setText(f"{len(self.decisions)} de {total} conflito(s) com ação escolhida.")
        self.changed.emit()

    def can_advance(self) -> bool:
        return len(self.decisions) == len(self.model.keys)

    def advance(self) -> None:
        try:
            decide_conflicts(self.session.db, self.session.events, self.session.carga_id, self.decisions)
        except ConflictError as exc:
            self.dialogs.error("Decisão inválida", str(exc))
            return
        self.decisions = {}
        self.go.emit(self.index + 1)

    def back(self) -> None:
        self.go.emit(self.index - 1 if self.session.summary is not None else self.index + 2)
