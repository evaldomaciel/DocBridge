"""Fluxo completo pela janela de verdade (7 etapas), com o Fluig falso."""
import pytest
from PySide6.QtCore import QSettings
from ui_helpers import CNPJ, CREDS, HOST, OUTRO, make_csv

from docbridge.engine import LoadEngine
from docbridge.ui.main_window import CONEXAO, EXECUCAO, HISTORICO, IMPORTAR, PROPRIEDADES, VALIDACAO, MainWindow, RecentProjects
from docbridge.ui.session import Session


@pytest.fixture
def window(qtbot, tmp_path, fake_fluig, dialogs, tasks):
    session = Session(client_factory=lambda s, c, e: fake_fluig)
    recent = RecentProjects(QSettings(str(tmp_path / "ui.ini"), QSettings.IniFormat))
    w = MainWindow(session, dialogs=dialogs, tasks=tasks, recent=recent)
    execution = w.pages[EXECUCAO]
    execution.engine_factory = lambda s: LoadEngine(s.db, s.client, s.events, s.settings, sleep=lambda x: None)
    qtbot.addWidget(w)
    yield w
    session.close()


def test_main_window_has_the_seven_steps(window):
    assert [window.steps.item(i).text() for i in range(window.steps.count())] == [
        "1. Conexão",
        "2. Importar CSV",
        "3. Propriedades dos documentos",
        "4. Validação",
        "5. Conflitos",
        "6. Execução",
        "7. Histórico e relatórios",
    ]


def test_first_load_from_start_to_finish(window, dialogs, tmp_path, qtbot, fake_fluig):
    dialogs.files = [str(tmp_path / "cliente.db")]
    window.new_project()
    assert window.pages_stack.currentIndex() == CONEXAO

    conn = window.pages[CONEXAO]
    conn.host.setText(HOST)
    conn.consumer_key.setText(CREDS.consumer_key)
    conn.consumer_secret.setText(CREDS.consumer_secret)
    conn.token.setText(CREDS.token)
    conn.token_secret.setText(CREDS.token_secret)
    conn.test_button.click()
    assert window.next_button.isEnabled()
    window.next_button.click()
    assert window.pages_stack.currentIndex() == IMPORTAR

    imp = window.pages[IMPORTAR]
    dialogs.files = [str(make_csv(tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "A.pdf", b"2"), (OUTRO, "b.pdf", b"3")]))]
    imp.choose_button.click()
    imp.destination.setText("1104")
    imp.verify_button.click()
    assert window.next_button.isEnabled()
    window.next_button.click()
    assert window.pages_stack.currentIndex() == PROPRIEDADES

    window.next_button.click()
    assert window.pages_stack.currentIndex() == VALIDACAO
    assert window.pages[VALIDACAO].totals["renomeados"].text() == "1"

    window.next_button.click()
    assert window.pages_stack.currentIndex() == EXECUCAO
    execution = window.pages[EXECUCAO]
    execution.start_button.click()
    assert window.busy()
    assert not window.next_button.isEnabled()
    qtbot.waitUntil(lambda: not window.busy(), timeout=10000)
    assert execution.last_result.reason == "CONCLUIDA"
    assert len(fake_fluig.docs) == 3

    window.next_button.click()
    assert window.pages_stack.currentIndex() == HISTORICO
    assert window.pages[HISTORICO].carga_model.rows[0][9] == "Concluída"


def test_app_module_exposes_main():
    from docbridge import app

    assert callable(app.main)
