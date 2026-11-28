"""Tela 2 — Importar CSV: modelo, pasta de destino (com Verificar), arquivo, prévia e papel de cada coluna."""
from __future__ import annotations

from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from docbridge.csvio import CsvError, write_template
from docbridge.importer import Mapping
from docbridge.ui.dialogs import CSV_FILTER
from docbridge.ui.widgets import Page, RowsModel, fluig_message, help_label, make_table, status_label

PREVIEW_ROWS = 20
NOT_USED = "(não usar)"

# papel -> (rótulo, obrigatório, nomes de coluna reconhecidos automaticamente)
ROLES: dict[str, tuple[str, bool, tuple[str, ...]]] = {
    "pasta": ("Nome da pasta no GED", True, ("pasta", "cnpj")),
    "caminho": ("Caminho do arquivo na origem", True, ("caminho_arquivo", "caminho")),
    "nome": ("Nome do arquivo publicado", True, ("nome_arquivo", "nome")),
    "id_origem": ("Id de origem (rastreabilidade)", False, ("id_origem", "arquivo_id")),
    "tamanho": ("Tamanho esperado (conferência)", False, ("tamanho_arquivo", "tamanho")),
    "expiracao": ("Data de expiração (só com edição)", False, ("data_expiracao", "expiracao")),
}


class ImportPage(Page):
    title = "Importar CSV"

    def __init__(self, session, dialogs, tasks, parent=None) -> None:
        super().__init__(session, dialogs, tasks, parent)
        self._verified: int | None = None
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        self.template_button = QPushButton("Gerar modelo de CSV…")
        self.template_button.setToolTip("Salva um CSV (;, UTF-8 com BOM) com o cabeçalho sugerido e uma linha de exemplo")
        self.template_button.clicked.connect(self.save_template)
        top.addWidget(self.template_button)
        top.addStretch()
        layout.addLayout(top)

        dest = QGroupBox("Pasta de destino no Fluig")
        dform = QFormLayout(dest)
        row = QHBoxLayout()
        self.destination = QLineEdit()
        self.destination.setValidator(QIntValidator(1, 2_000_000_000))
        self.destination.setPlaceholderText("ex.: 1104")
        self.destination.textEdited.connect(self._destination_edited)
        self.verify_button = QPushButton("Verificar")
        self.verify_button.clicked.connect(self.verify_destination)
        row.addWidget(self.destination)
        row.addWidget(self.verify_button)
        dform.addRow("Pasta de destino (id)", row)
        dform.addRow(
            "",
            help_label(
                "As pastas dos fornecedores são criadas dentro desta pasta e herdam a segurança dela: configure a "
                "segurança antes da carga. O id aparece no GED, nas propriedades da pasta (campo Código). O botão "
                "Verificar confirma o acesso; o Fluig não informa o nome da pasta por esta API, então confira no GED "
                "que o id é o da pasta certa."
            ),
        )
        self.destination_result = status_label()
        dform.addRow("", self.destination_result)
        layout.addWidget(dest)

        source = QGroupBox("Arquivo CSV")
        sform = QFormLayout(source)
        frow = QHBoxLayout()
        self.csv_path = QLineEdit()
        self.csv_path.setReadOnly(True)
        self.choose_button = QPushButton("Escolher…")
        self.choose_button.clicked.connect(self.choose_csv)
        frow.addWidget(self.csv_path)
        frow.addWidget(self.choose_button)
        sform.addRow("CSV com cabeçalho", frow)
        self.csv_info = status_label()
        sform.addRow("", self.csv_info)
        layout.addWidget(source)

        self.preview = RowsModel([])
        self.preview_table = make_table(self.preview)
        self.preview_table.setMinimumHeight(100)
        layout.addWidget(self.preview_table, 1)

        mapping = QGroupBox("Papel de cada coluna")
        mform = QFormLayout(mapping)
        self.role_combos: dict[str, QComboBox] = {}
        for role, (label, required, _) in ROLES.items():
            combo = QComboBox()
            combo.currentIndexChanged.connect(lambda _i: self.changed.emit())
            self.role_combos[role] = combo
            mform.addRow(f"{label}{' *' if required else ''}", combo)
        mform.addRow("", help_label("* obrigatório. Uma pasta é criada por valor distinto da coluna de pasta."))
        self.mapping_error = status_label()
        mform.addRow("", self.mapping_error)
        layout.addWidget(mapping)

    # ---- ciclo da etapa ----------------------------------------------

    def enter(self) -> None:
        if not self.destination.text() and self.session.settings.default_destination_id:
            self.destination.setText(str(self.session.settings.default_destination_id))
        if self.session.draft is None:
            self.csv_path.clear()
            self.csv_info.setText("")
            self.preview.set_rows([])
            self._fill_combos([])
        self.changed.emit()

    def destination_id(self) -> int | None:
        text = self.destination.text().strip()
        return int(text) if text.isdigit() and int(text) > 0 else None

    def _destination_edited(self) -> None:
        self._verified = None
        self.destination_result.setText("")
        self.changed.emit()

    # ---- ações -------------------------------------------------------

    def save_template(self) -> None:
        path = self.dialogs.save_file("Gerar modelo de CSV", CSV_FILTER, "modelo-docbridge.csv")
        if path:
            write_template(path)
            self.dialogs.info("Modelo de CSV", f"Modelo gravado em:\n{path}")

    def verify_destination(self) -> None:
        folder_id = self.destination_id()
        if folder_id is None or self.session.client is None:
            return
        self.destination_result.setText("Verificando…")
        self.tasks.run(
            lambda: self.session.client.probe_folder(folder_id),
            lambda total: self._verified_ok(folder_id, total),
            lambda exc: self._verified_failed(folder_id, exc),
        )

    def _verified_ok(self, folder_id: int, total: int) -> None:
        self._verified = folder_id
        self.destination_result.setText(f"Pasta {folder_id} acessível: {total} documento(s) dentro dela.")
        self.changed.emit()

    def _verified_failed(self, folder_id: int, exc: Exception) -> None:
        self._verified = None
        self.destination_result.setText(f"Não foi possível confirmar a pasta {folder_id}: {fluig_message(exc)}")
        self.changed.emit()

    def choose_csv(self) -> None:
        path = self.dialogs.open_file("Escolher CSV da carga", CSV_FILTER)
        if not path:
            return
        self.csv_info.setText("Lendo o CSV…")
        self.tasks.run(lambda: self.session.load_csv(path), self._csv_loaded, self._csv_failed)

    def _csv_loaded(self, draft) -> None:
        data = draft.data
        self.csv_path.setText(str(draft.csv_path))
        separator = {"\t": "tabulação", ";": "ponto e vírgula (;)", ",": "vírgula (,)"}[data.delimiter]
        self.csv_info.setText(f"{len(data.rows)} linhas · separador: {separator} · codificação: {data.encoding}")
        self.preview.headers = list(data.headers)
        self.preview.set_rows([[row.get(h, "") for h in data.headers] for row in data.rows[:PREVIEW_ROWS]])
        self._fill_combos(data.headers)
        self.changed.emit()

    def _csv_failed(self, exc: Exception) -> None:
        self.session.draft = None
        self.csv_info.setText("")
        message = str(exc) if isinstance(exc, (CsvError, OSError)) else repr(exc)
        self.dialogs.error("CSV recusado", message)
        self.changed.emit()

    def _fill_combos(self, headers: list[str]) -> None:
        lowered = {h.lower(): h for h in headers}
        for role, (_, required, guesses) in ROLES.items():
            combo = self.role_combos[role]
            combo.blockSignals(True)
            combo.clear()
            if not required:
                combo.addItem(NOT_USED, None)
            elif headers:
                combo.addItem("(escolha a coluna)", None)
            for header in headers:
                combo.addItem(header, header)
            guess = next((lowered[g] for g in guesses if g in lowered), None)
            if guess is not None:
                combo.setCurrentIndex(combo.findData(guess))
            combo.blockSignals(False)

    # ---- validação e avanço ------------------------------------------

    def mapping(self) -> Mapping | None:
        values = {role: combo.currentData() for role, combo in self.role_combos.items()}
        if not all(values[r] for r, (_, required, _) in ROLES.items() if required):
            return None
        return Mapping(**values)

    def mapping_problem(self) -> str | None:
        if self.session.draft is None:
            return "Escolha o arquivo CSV."
        mapping = self.mapping()
        if mapping is None:
            return "Escolha a coluna de pasta, de caminho e de nome do arquivo."
        chosen = [c for c in (mapping.pasta, mapping.caminho, mapping.nome, mapping.id_origem, mapping.tamanho, mapping.expiracao) if c]
        if len(chosen) != len(set(chosen)):
            return "A mesma coluna foi escolhida para dois papéis."
        return None

    def can_advance(self) -> bool:
        problem = self.mapping_problem()
        self.mapping_error.setText(problem or "")
        return problem is None and self.destination_id() is not None

    def advance(self) -> None:
        folder_id = self.destination_id()
        if self._verified != folder_id and not self.dialogs.confirm(
            "Pasta de destino não verificada",
            f"Não foi confirmado o acesso à pasta {folder_id}. Continuar assim mesmo?",
        ):
            return
        self.session.settings.default_destination_id = folder_id
        self.session.save_settings()
        self.session.draft.pasta_destino_id = folder_id
        self.session.draft.mapping = self.mapping()
        self.session.carga_id = None
        self.session.summary = None
        self.go.emit(self.index + 1)
