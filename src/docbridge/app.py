"""Ponto de entrada da janela do DocBridge (também usado pelo PyInstaller no Plano 3)."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from docbridge import __version__
from docbridge.ui.main_window import MainWindow
from docbridge.ui.session import Session


def main(argv: list[str] | None = None) -> int:
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("DocBridge")
    app.setOrganizationName("DocBridge")
    app.setApplicationVersion(__version__)
    window = MainWindow(Session())
    window.resize(1280, 800)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
