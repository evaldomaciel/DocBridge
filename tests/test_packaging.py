"""Manual no menu Ajuda, ícone e diagnóstico usado para conferir o executável gerado."""
import keyring
import pytest
from keyring.backends import fail
from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence

from docbridge import app
from docbridge.assets import manual_text, resource_path
from docbridge.diagnostics import run_checks, write_report
from docbridge.ui.main_window import MainWindow, RecentProjects
from docbridge.ui.session import Session


def test_manual_covers_what_the_spec_asks():
    text = manual_text()
    for i, title in enumerate(
        ["Conexão", "Importar CSV", "Propriedades dos documentos", "Validação", "Conflitos", "Execução", "Histórico e relatórios"],
        start=1,
    ):
        assert f"## Tela {i} — {title}" in text
    for topic in ["Criar o aplicativo OAuth no Fluig", "Achar o id da pasta de destino", "Montar o CSV", "rejeitados e falhas"]:
        assert topic in text


def test_icons_are_packaged():
    assert resource_path("docbridge.png").stat().st_size > 0
    assert resource_path("docbridge.ico").read_bytes()[:4] == b"\x00\x00\x01\x00"


@pytest.fixture
def window(qtbot, tmp_path, dialogs, tasks):
    session = Session()
    recent = RecentProjects(QSettings(str(tmp_path / "ui.ini"), QSettings.IniFormat))
    w = MainWindow(session, dialogs=dialogs, tasks=tasks, recent=recent)
    qtbot.addWidget(w)
    yield w
    session.close()


def test_help_menu_opens_the_manual(window):
    assert window.manual_action.shortcut() == QKeySequence("F1")
    window.manual_action.trigger()
    assert window.manual_dialog.isVisible()
    first = window.manual_dialog
    assert "Tela 1 — Conexão" in first.browser.toPlainText()
    window.manual_action.trigger()
    assert window.manual_dialog is first  # reaproveita a mesma janela


def by_name(checks):
    return {c.name: c for c in checks}


def test_checks_pass_in_development(qtbot):
    checks = by_name(run_checks())
    assert {"recursos", "interface", "https", "banco", "cofre"} <= checks.keys()
    assert all(c.level == "ok" for c in checks.values()), [c for c in checks.values() if c.level != "ok"]


def test_missing_vault_is_only_a_warning(qtbot):
    keyring.set_keyring(fail.Keyring())
    checks = by_name(run_checks())
    assert checks["cofre"].level == "aviso"
    assert "só na memória" in checks["cofre"].detail


def test_report_and_exit_code(tmp_path, qapp):
    target = tmp_path / "diag.txt"
    try:
        assert app.main(["docbridge", "--diagnostico", str(target)]) == 0
    finally:
        for translator in getattr(qapp, "_docbridge_translators", []):
            qapp.removeTranslator(translator)
    text = target.read_text(encoding="utf-8")
    assert text.startswith("DocBridge ")
    assert "[ok] https" in text


def test_report_fails_on_error(tmp_path):
    from docbridge.diagnostics import Check

    target = tmp_path / "diag.txt"
    assert write_report(target, [Check("https", "erro", "sem certificados")]) == 1
    assert "[erro] https: sem certificados" in target.read_text(encoding="utf-8")


def test_standard_buttons_in_portuguese(qapp):
    """RNF14: botões padrão do Qt (Fechar, Sim, Cancelar) em português, também no executável."""
    from PySide6.QtCore import QCoreApplication

    from docbridge.app import install_translations

    try:
        assert install_translations(qapp)
        assert QCoreApplication.translate("QPlatformTheme", "Close") == "Fechar"
        assert QCoreApplication.translate("QPlatformTheme", "Cancel") == "Cancelar"
    finally:
        for translator in list(getattr(qapp, "_docbridge_translators", [])):
            qapp.removeTranslator(translator)
