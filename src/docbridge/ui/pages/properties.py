"""Tela 3 — Propriedades dos documentos: "Editar após publicar", valores da carga e regras de classificação."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from docbridge.csvio import CsvError
from docbridge.dates import fmt_br, parse_date
from docbridge.importer import ImportOptions, import_csv
from docbridge.progress import fmt_duration
from docbridge.reports import estimate_draft
from docbridge.rules import ATTRIBUTES, EditOptions, Rule
from docbridge.ui.widgets import Page, help_label, status_label

KEEP = "(manter o padrão do Fluig)"
LIST_ATTRIBUTES = ("documentTypeId", "topicId")


def parse_br_date(text: str) -> str | None:
    """'' → None; data válida → 'dd/MM/aaaa'; inválida → ValueError."""
    value = parse_date(text)
    return fmt_br(value) if value is not None else None


class PropertiesPage(Page):
    title = "Propriedades dos documentos"

    def __init__(self, session, dialogs, tasks, parent=None) -> None:
        super().__init__(session, dialogs, tasks, parent)
        self.rules: list[Rule] = []
        layout = QVBoxLayout(self)

        self.edit_box = QCheckBox("Editar documento após publicar")
        self.edit_box.setToolTip("Sem a edição, os documentos ficam com as propriedades padrão do Fluig")
        self.edit_box.toggled.connect(self._edit_toggled)
        layout.addWidget(self.edit_box)
        self.edit_notice = status_label()
        layout.addWidget(self.edit_notice)

        self.values_group = QGroupBox("Parâmetros da carga (um valor para todos os documentos)")
        form = QFormLayout(self.values_group)
        self.document_type = QComboBox()
        self.topic = QComboBox()
        self.comments = QPlainTextEdit()
        self.comments.setMaximumHeight(70)
        self.version_description = QLineEdit()
        self.keywords = QLineEdit()
        self.validation_start = QLineEdit()
        self.validation_start.setPlaceholderText("dd/mm/aaaa")
        self.expiration_info = status_label()
        form.addRow("Tipo de documento", self.document_type)
        form.addRow("Assunto", self.topic)
        form.addRow("Comentário adicional", self.comments)
        form.addRow("Descrição da versão", self.version_description)
        form.addRow("Palavras-chave (tags)", self.keywords)
        form.addRow("Início de validade", self.validation_start)
        form.addRow("Data de expiração", self.expiration_info)
        form.addRow("", help_label("Campo deixado em branco não é enviado ao Fluig."))
        layout.addWidget(self.values_group)

        self.rules_group = QGroupBox("Regras de classificação (para cada atributo vale a primeira regra que bater)")
        rlayout = QVBoxLayout(self.rules_group)
        self.rules_table = QTableWidget(0, 4)
        self.rules_table.setHorizontalHeaderLabels(["Coluna do CSV", "Valor igual a", "Atributo", "Novo valor"])
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.rules_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.rules_table.horizontalHeader().setStretchLastSection(True)
        rlayout.addWidget(self.rules_table)
        editor = QHBoxLayout()
        self.rule_column = QComboBox()
        self.rule_equals = QLineEdit()
        self.rule_equals.setPlaceholderText("valor (ex.: 1)")
        self.rule_attribute = QComboBox()
        for key, label in ATTRIBUTES.items():
            self.rule_attribute.addItem(label, key)
        self.rule_attribute.currentIndexChanged.connect(self._rule_attribute_changed)
        self.rule_value_stack = QStackedWidget()
        self.rule_value_list = QComboBox()
        self.rule_value_text = QLineEdit()
        self.rule_value_stack.addWidget(self.rule_value_list)
        self.rule_value_stack.addWidget(self.rule_value_text)
        for widget in (self.rule_column, self.rule_equals, self.rule_attribute, self.rule_value_stack):
            editor.addWidget(widget)
        rlayout.addLayout(editor)
        buttons = QHBoxLayout()
        self.add_rule_button = QPushButton("Adicionar")
        self.add_rule_button.clicked.connect(self.add_rule)
        self.remove_rule_button = QPushButton("Remover")
        self.remove_rule_button.clicked.connect(self.remove_rule)
        self.up_button = QPushButton("Subir")
        self.up_button.clicked.connect(lambda: self.move_rule(-1))
        self.down_button = QPushButton("Descer")
        self.down_button.clicked.connect(lambda: self.move_rule(1))
        for button in (self.add_rule_button, self.remove_rule_button, self.up_button, self.down_button):
            buttons.addWidget(button)
        buttons.addStretch()
        rlayout.addLayout(buttons)
        layout.addWidget(self.rules_group, 1)

    # ---- ciclo da etapa ----------------------------------------------

    def enter(self) -> None:
        draft = self.session.draft
        self._fill_list(self.document_type, self.session.document_types)
        self._fill_list(self.topic, self.session.topics)
        self.rule_column.clear()
        self.rule_column.addItems(draft.data.headers if draft else [])
        self._rule_attribute_changed()
        if draft and draft.mapping and draft.mapping.expiracao:
            self.expiration_info.setText(f"Vem da coluna «{draft.mapping.expiracao}» do CSV, linha a linha.")
        else:
            self.expiration_info.setText("Nenhuma coluna de expiração escolhida na etapa 2: os documentos ficam sem expiração.")
        self._edit_toggled(self.edit_box.isChecked())

    @staticmethod
    def _fill_list(combo: QComboBox, items: list[tuple]) -> None:
        current = combo.currentData()
        combo.clear()
        combo.addItem(KEEP, None)
        for value, label in items:
            combo.addItem(label, value)
        if current is not None and combo.findData(current) >= 0:
            combo.setCurrentIndex(combo.findData(current))

    def _edit_toggled(self, checked: bool) -> None:
        self.values_group.setEnabled(checked)
        self.rules_group.setEnabled(checked)
        self.edit_notice.setText(self._notice(checked))
        self.changed.emit()

    def _notice(self, checked: bool) -> str:
        draft = self.session.draft
        if draft is None or draft.mapping is None:
            return ""
        rows = draft.data.rows
        folders = len({r.get(draft.mapping.pasta, "").strip() for r in rows} - {""})
        total_bytes = 0
        if draft.mapping.tamanho:
            total_bytes = sum(int(v) for r in rows if (v := r.get(draft.mapping.tamanho, "").strip()).isdigit())
        settings = self.session.settings
        without = estimate_draft(len(rows), folders, total_bytes, settings, settings.workers, edit=False)
        with_edit = estimate_draft(len(rows), folders, total_bytes, settings, settings.workers, edit=True)
        parts = []
        if checked:
            parts.append(
                "Com a edição ligada, cada arquivo exige duas requisições seguidas ao Fluig (envio + edição). "
                f"O tempo estimado da carga passa de {fmt_duration(without)} para {fmt_duration(with_edit)} "
                f"(com {settings.workers} workers)."
            )
        else:
            parts.append(f"Tempo estimado da carga: {fmt_duration(without)} (com {settings.workers} workers).")
            if draft.mapping.expiracao:
                parts.append("A coluna de expiração foi escolhida, mas sem a edição as datas não serão aplicadas.")
        if not draft.mapping.tamanho:
            parts.append("Sem a coluna de tamanho, a estimativa não conta o volume dos arquivos.")
        return " ".join(parts)

    # ---- regras ------------------------------------------------------

    def _rule_attribute_changed(self) -> None:
        attribute = self.rule_attribute.currentData()
        if attribute in LIST_ATTRIBUTES:
            items = self.session.document_types if attribute == "documentTypeId" else self.session.topics
            self.rule_value_list.clear()
            for value, label in items:
                self.rule_value_list.addItem(label, value)
            self.rule_value_stack.setCurrentWidget(self.rule_value_list)
        else:
            self.rule_value_text.setPlaceholderText("dd/mm/aaaa" if attribute == "validationStartDate" else "novo valor")
            self.rule_value_stack.setCurrentWidget(self.rule_value_text)

    def _label_for(self, attribute: str, value) -> str:
        if attribute in LIST_ATTRIBUTES:
            items = self.session.document_types if attribute == "documentTypeId" else self.session.topics
            return next((label for v, label in items if v == value), str(value))
        return str(value)

    def add_rule(self) -> None:
        column = self.rule_column.currentText()
        equals = self.rule_equals.text().strip()
        attribute = self.rule_attribute.currentData()
        if attribute in LIST_ATTRIBUTES:
            value = self.rule_value_list.currentData()
        else:
            value = self.rule_value_text.text().strip()
            if attribute == "validationStartDate":
                try:
                    value = parse_br_date(value)
                except ValueError:
                    value = None
        if not column or not equals or value in (None, ""):
            self.dialogs.error("Regra incompleta", "Escolha a coluna, digite o valor a comparar e o novo valor (data em dd/mm/aaaa).")
            return
        self.rules.append(Rule(column=column, equals=equals, attribute=attribute, value=value))
        self.rule_equals.clear()
        self.rule_value_text.clear()
        self._show_rules(len(self.rules) - 1)

    def _selected_rule(self) -> int | None:
        rows = self.rules_table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def remove_rule(self) -> None:
        index = self._selected_rule()
        if index is not None:
            del self.rules[index]
            self._show_rules(min(index, len(self.rules) - 1))

    def move_rule(self, delta: int) -> None:
        index = self._selected_rule()
        if index is None or not 0 <= index + delta < len(self.rules):
            return
        self.rules[index], self.rules[index + delta] = self.rules[index + delta], self.rules[index]
        self._show_rules(index + delta)

    def _show_rules(self, select: int | None = None) -> None:
        self.rules_table.setRowCount(len(self.rules))
        for row, rule in enumerate(self.rules):
            cells = [rule.column, rule.equals, ATTRIBUTES[rule.attribute], self._label_for(rule.attribute, rule.value)]
            for column, text in enumerate(cells):
                self.rules_table.setItem(row, column, QTableWidgetItem(text))
        if select is not None and select >= 0:
            self.rules_table.selectRow(select)

    # ---- validação e importação --------------------------------------

    def edit_options(self) -> EditOptions | None:
        """None se a edição está desligada. ValueError com a mensagem se algum valor for inválido."""
        if not self.edit_box.isChecked():
            return None
        defaults: dict[str, str | int] = {}
        if self.document_type.currentData() is not None:
            defaults["documentTypeId"] = self.document_type.currentData()
        if self.topic.currentData() is not None:
            defaults["topicId"] = int(self.topic.currentData())
        for key, text in (
            ("additionalComments", self.comments.toPlainText().strip()),
            ("versionDescription", self.version_description.text().strip()),
            ("keyWord", self.keywords.text().strip()),
        ):
            if text:
                defaults[key] = text
        try:
            start = parse_br_date(self.validation_start.text())
        except ValueError:
            raise ValueError("Início de validade inválido: use dd/mm/aaaa") from None
        if start:
            defaults["validationStartDate"] = start
        return EditOptions(defaults=defaults, rules=list(self.rules))

    def can_advance(self) -> bool:
        return self.session.draft is not None and self.session.draft.mapping is not None

    def advance(self) -> None:
        try:
            edit = self.edit_options()
        except ValueError as exc:
            self.dialogs.error("Propriedades inválidas", str(exc))
            return
        s = self.session
        s.edit = edit
        options = ImportOptions(pasta_destino_id=s.draft.pasta_destino_id, mapping=s.draft.mapping, edit=edit)
        self.edit_notice.setText("Importando e validando o CSV…")
        self.tasks.run(
            lambda: import_csv(s.db, s.draft.csv_path, options, s.settings, s.events),
            self._imported,
            self._import_failed,
        )

    def _imported(self, summary) -> None:
        self.session.carga_id = summary.carga_id
        self.session.summary = summary
        self.go.emit(self.index + 1)

    def _import_failed(self, exc: Exception) -> None:
        self.edit_notice.setText(self._notice(self.edit_box.isChecked()))
        message = str(exc) if isinstance(exc, (CsvError, OSError, ValueError)) else repr(exc)
        self.dialogs.error("Importação recusada", message)
