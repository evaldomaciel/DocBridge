"""Ponto de entrada da janela do DocBridge (também usado pelo PyInstaller).

`DocBridge --diagnostico <arquivo>` não abre a janela: grava um relatório do autodiagnóstico e sai
com 0 (tudo certo) ou 1 (algum erro). Ver docbridge.diagnostics.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from docbridge import __version__
from docbridge.assets import resource_path


def install_translations(app: QApplication) -> bool:
    """Botões e textos padrão do Qt (Fechar, Sim, Não, Cancelar…) em português do Brasil (RNF14)."""
    translator = QTranslator(app)
    if not translator.load(QLocale("pt_BR"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        return False
    app.installTranslator(translator)
    app._docbridge_translators = [*getattr(app, "_docbridge_translators", []), translator]
    return True


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("DocBridge")
    app.setOrganizationName("DocBridge")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(resource_path("docbridge.png"))))
    install_translations(app)

    if "--diagnostico" in argv:
        from docbridge.diagnostics import run_checks, write_report

        position = argv.index("--diagnostico")
        target = argv[position + 1] if position + 1 < len(argv) else "docbridge-diagnostico.txt"
        return write_report(target, run_checks())

    from docbridge.ui.main_window import MainWindow
    from docbridge.ui.session import Session

    window = MainWindow(Session())
    window.resize(1280, 800)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
