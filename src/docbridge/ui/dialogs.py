"""Caixas de diálogo num só lugar, para os testes trocarem por respostas prontas."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

CSV_FILTER = "CSV (*.csv);;Todos os arquivos (*)"
PROJECT_FILTER = "Projeto DocBridge (*.db)"


class Dialogs:
    def __init__(self, parent: QWidget | None = None) -> None:
        self.parent = parent

    def info(self, title: str, text: str) -> None:
        QMessageBox.information(self.parent, title, text)

    def warning(self, title: str, text: str) -> None:
        QMessageBox.warning(self.parent, title, text)

    def error(self, title: str, text: str) -> None:
        QMessageBox.critical(self.parent, title, text)

    def confirm(self, title: str, text: str) -> bool:
        answer = QMessageBox.question(self.parent, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def open_file(self, title: str, file_filter: str, start: str = "") -> str | None:
        path, _ = QFileDialog.getOpenFileName(self.parent, title, start, file_filter)
        return path or None

    def save_file(self, title: str, file_filter: str, start: str = "") -> str | None:
        path, _ = QFileDialog.getSaveFileName(self.parent, title, start, file_filter)
        return path or None

    def choose_columns(self, title: str, columns: list[str]) -> tuple[list[str], bool] | None:
        """Colunas extras do CSV original para a exportação do vínculo e se é só a carga selecionada."""
        dialog = QDialog(self.parent)
        dialog.setWindowTitle(title)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Colunas do CSV original a acrescentar (opcional):"))
        listing = QListWidget()
        for column in columns:
            item = QListWidgetItem(column)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            listing.addItem(item)
        layout.addWidget(listing)
        only = QCheckBox("Só a carga selecionada (desmarcado: todas as cargas do projeto)")
        only.setChecked(True)
        layout.addWidget(only)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            return None
        chosen = [listing.item(i).text() for i in range(listing.count()) if listing.item(i).checkState() == Qt.Checked]
        return chosen, only.isChecked()
