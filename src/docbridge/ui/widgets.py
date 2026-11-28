"""Peças comuns das telas: ajuda, tabela de linhas com filtro e a base de cada etapa."""
from __future__ import annotations

from typing import Any, Iterable, Sequence

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QTableView, QWidget

from docbridge.fluig import FluigError


def help_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.PlainText)
    label.setStyleSheet("color: palette(placeholder-text);")
    return label


def status_label() -> QLabel:
    label = QLabel("")
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return label


def fluig_message(exc: Exception) -> str:
    """Mensagem para o usuário dizendo o que fazer (RNF01)."""
    if isinstance(exc, FluigError):
        if exc.status == 401:
            return (
                "O Fluig recusou a autenticação (HTTP 401). Confira as quatro chaves OAuth e se o relógio "
                "desta máquina está certo (Windows: w32tm /resync; Linux: timedatectl)."
            )
        if exc.status is None:
            return f"Sem resposta do Fluig. Confira o endereço, a rede e o proxy. Detalhe: {exc.body}"
        if exc.status == 403:
            return "O usuário de integração não tem permissão para esta operação (HTTP 403)."
        if exc.status == 404:
            return "Não encontrado no Fluig (HTTP 404). Confira o endereço e o id informado."
        return f"O Fluig respondeu HTTP {exc.status}. Detalhe: {exc.body[:300]}"
    return str(exc)


class RowsModel(QAbstractTableModel):
    """Tabela só de leitura a partir de uma lista de tuplas; keys guarda um id por linha."""

    def __init__(self, headers: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.headers = list(headers)
        self.rows: list[tuple] = []
        self.keys: list[Any] = []

    def set_rows(self, rows: Iterable[Sequence[Any]], keys: Iterable[Any] | None = None) -> None:
        self.beginResetModel()
        self.rows = [tuple(r) for r in rows]
        self.keys = list(keys) if keys is not None else list(range(len(self.rows)))
        self.endResetModel()

    def set_cell(self, row: int, column: int, value: Any) -> None:
        values = list(self.rows[row])
        values[column] = value
        self.rows[row] = tuple(values)
        index = self.index(row, column)
        self.dataChanged.emit(index, index)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.headers)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        value = self.rows[index.row()][index.column()]
        if role == Qt.DisplayRole:
            return "" if value is None else str(value)
        if role == Qt.UserRole:
            return value
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.headers[section]
        return None


class FilterProxy(QSortFilterProxyModel):
    """Filtro de texto em todas as colunas + filtro opcional por valores de uma coluna."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.setFilterKeyColumn(-1)
        self.column: int | None = None
        self.allowed: set[str] | None = None

    def set_column_filter(self, column: int | None, allowed: set[str] | None) -> None:
        self.column = column
        self.allowed = allowed
        self.invalidate()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        if self.column is not None and self.allowed is not None:
            value = self.sourceModel().index(source_row, self.column, source_parent).data()
            if value not in self.allowed:
                return False
        return super().filterAcceptsRow(source_row, source_parent)

    def source_rows(self) -> list[int]:
        return [self.mapToSource(self.index(i, 0)).row() for i in range(self.rowCount())]

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        """Ordena pelo valor original: números como números (9 antes de 37), textos sem diferenciar maiúsculas."""
        a, b = left.data(Qt.UserRole), right.data(Qt.UserRole)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a < b
        return ("" if a is None else str(a)).casefold() < ("" if b is None else str(b)).casefold()


MAX_COLUMN_WIDTH = 360


def _fit_columns(table: QTableView) -> None:
    """Ajusta cada coluna ao conteúdo (amostra das primeiras linhas), sem passar de MAX_COLUMN_WIDTH."""
    table.resizeColumnsToContents()
    for column in range(table.model().columnCount()):
        if table.columnWidth(column) > MAX_COLUMN_WIDTH:
            table.setColumnWidth(column, MAX_COLUMN_WIDTH)


def make_table(model: QAbstractTableModel) -> QTableView:
    table = QTableView()
    table.setModel(model)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setAlternatingRowColors(True)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.Interactive)
    header.setStretchLastSection(True)
    header.setResizeContentsPrecision(200)  # CSV de 100 mil linhas: mede só uma amostra
    table.verticalHeader().setVisible(False)
    if isinstance(model, QSortFilterProxyModel):
        table.setSortingEnabled(True)
        table.sortByColumn(0, Qt.AscendingOrder)
    model.modelReset.connect(lambda: _fit_columns(table))
    return table


def selected_source_rows(table: QTableView) -> list[int]:
    model = table.model()
    rows = sorted({index.row() for index in table.selectionModel().selectedRows()})
    if isinstance(model, QSortFilterProxyModel):
        return [model.mapToSource(model.index(r, 0)).row() for r in rows]
    return rows


class Page(QWidget):
    """Uma etapa (1 a 7). go(n) pede à janela para mostrar a etapa n (0 a 6)."""

    title = ""
    go = Signal(int)
    changed = Signal()

    def __init__(self, session, dialogs, tasks, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.session = session
        self.dialogs = dialogs
        self.tasks = tasks
        self.index = 0

    def enter(self) -> None:
        """Chamado sempre que a etapa aparece: recarrega o que depende do banco ou da sessão."""

    def can_advance(self) -> bool:
        return True

    def can_back(self) -> bool:
        return self.index > 0

    def advance(self) -> None:
        self.go.emit(self.index + 1)

    def back(self) -> None:
        self.go.emit(self.index - 1)

    def busy(self) -> bool:
        """True enquanto a etapa roda algo que impede trocar de etapa (ex.: execução da carga)."""
        return False
