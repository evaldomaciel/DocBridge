import pytest
from PySide6.QtCore import QSettings, Qt
from ui_helpers import connect

from docbridge.ui.main_window import CONEXAO, EXECUCAO, HISTORICO, IMPORTAR, MainWindow, RecentProjects
from docbridge.ui.session import Session
from docbridge.ui.widgets import Page

TITLES = ["Conexão", "Importar CSV", "Propriedades", "Validação", "Conflitos", "Execução", "Histórico"]


class StubPage(Page):
    def __init__(self, session, dialogs, tasks, title):
        super().__init__(session, dialogs, tasks)
        self.title = title
        self.entered = 0
        self.running = False
        self.stopped_with = None

    def enter(self):
        self.entered += 1

    def busy(self):
        return self.running

    def stop_for_close(self, callback):
        self.stopped_with = callback


def stub_pages(session, dialogs, tasks):
    return [StubPage(session, dialogs, tasks, t) for t in TITLES]


@pytest.fixture
def window(qtbot, tmp_path, fake_fluig, dialogs, tasks):
    session = Session(client_factory=lambda s, c, e: fake_fluig)
    recent = RecentProjects(QSettings(str(tmp_path / "ui.ini"), QSettings.IniFormat))
    w = MainWindow(session, dialogs=dialogs, tasks=tasks, recent=recent, page_factory=stub_pages)
    qtbot.addWidget(w)
    yield w
    session.close()


def enabled_steps(w):
    return [i for i in range(w.steps.count()) if w.steps.item(i).flags() & Qt.ItemIsEnabled]


def test_starts_on_welcome_without_project(window):
    assert window.central.currentWidget() is window.welcome
    assert enabled_steps(window) == []


def test_new_project_opens_on_connection_and_is_recent(window, dialogs, tmp_path):
    dialogs.files = [str(tmp_path / "cliente")]
    window.new_project()
    assert window.session.path == tmp_path / "cliente.db"
    assert window.central.currentWidget() is window.work
    assert window.pages_stack.currentIndex() == CONEXAO
    assert window.pages[CONEXAO].entered == 1
    assert "cliente" in window.windowTitle()
    assert window.recent.paths() == [str(tmp_path / "cliente.db")]


def test_network_path_is_refused(window, dialogs):
    assert not window.load_project(r"\\servidor-origem\dados\projeto.db")
    assert dialogs.last("error")[1] == "Projeto em compartilhamento de rede"
    assert not window.session.is_open


def test_invalid_file_is_reported(window, dialogs, tmp_path):
    bad = tmp_path / "nao-e-banco.db"
    bad.write_bytes(b"isto nao e um banco sqlite" * 100)
    assert not window.load_project(str(bad))
    assert dialogs.last("error")[1] == "Não foi possível abrir o projeto"
    assert not window.session.is_open


def test_steps_unlock_with_connection(window, tmp_path):
    window.load_project(str(tmp_path / "p.db"))
    assert enabled_steps(window) == [CONEXAO, HISTORICO]
    connect(window.session)
    window.refresh_nav()
    assert enabled_steps(window) == [CONEXAO, IMPORTAR, HISTORICO]
    window.goto(EXECUCAO)
    assert window.pages_stack.currentIndex() == CONEXAO


def test_project_with_remembered_credentials_opens_on_history(window, tmp_path):
    window.load_project(str(tmp_path / "p.db"))
    window.session.settings.host = "https://fluig.example.com"
    window.session.save_settings()
    from ui_helpers import CREDS

    window.session.set_credentials(CREDS, remember_them=True)
    window.close_project()
    assert window.central.currentWidget() is window.welcome
    window.load_project(str(tmp_path / "p.db"))
    assert window.pages_stack.currentIndex() == HISTORICO


def test_next_button_follows_page(window, tmp_path):
    window.load_project(str(tmp_path / "p.db"))
    connect(window.session)
    window.goto(CONEXAO)
    assert not window.next_button.isHidden()
    window.next_button.click()
    assert window.pages_stack.currentIndex() == IMPORTAR
    window.back_button.click()
    assert window.pages_stack.currentIndex() == CONEXAO
    window.goto(HISTORICO)
    assert window.next_button.isHidden()


def test_busy_page_locks_navigation_and_close_asks(window, dialogs, tmp_path):
    window.load_project(str(tmp_path / "p.db"))
    page = window.pages[CONEXAO]
    page.running = True
    window.refresh_nav()
    assert enabled_steps(window) == []
    assert not window.next_button.isEnabled()
    assert not window.load_project(str(tmp_path / "outro.db"))
    dialogs.answers = [False]
    assert not window.close()
    assert page.stopped_with is None
    dialogs.answers = [True]
    assert not window.close()
    assert page.stopped_with is not None
    page.running = False
    page.stopped_with()
    assert not window.session.is_open


def test_about(window, dialogs):
    window.about()
    assert dialogs.last("info")[1] == "Sobre o DocBridge"


def test_pages_scroll_instead_of_squashing(window):
    """RNF02: em 1366×768 ou menos, a tela ganha barra de rolagem em vez de espremer os campos."""
    from PySide6.QtWidgets import QScrollArea

    holder = window.pages_stack.widget(0)
    assert isinstance(holder, QScrollArea)
    assert holder.widget() is window.pages[0]
    assert holder.widgetResizable()
