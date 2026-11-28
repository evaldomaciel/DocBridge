"""Janela principal: menu Projeto, etapas numeradas (1 a 7) e navegação Voltar/Avançar."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFrame,
    QScrollArea,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from docbridge import __version__
from docbridge.conflicts import pending_conflicts
from docbridge.history import is_network_path
from docbridge.ui.dialogs import PROJECT_FILTER, Dialogs
from docbridge.ui.help import ManualDialog
from docbridge.ui.session import Session
from docbridge.ui.tasks import TaskRunner
from docbridge.ui.widgets import Page, help_label

MAX_RECENT = 8
CONEXAO, IMPORTAR, PROPRIEDADES, VALIDACAO, CONFLITOS, EXECUCAO, HISTORICO = range(7)


class RecentProjects:
    """Lista de projetos recentes (só caminhos, nunca credenciais)."""

    def __init__(self, store: QSettings | None = None) -> None:
        self.store = store or QSettings("DocBridge", "DocBridge")

    def paths(self) -> list[str]:
        value = self.store.value("recentes", [])
        if isinstance(value, str):
            value = [value]
        return [p for p in (value or []) if p]

    def add(self, path: str) -> None:
        paths = [path] + [p for p in self.paths() if p != path]
        self.store.setValue("recentes", paths[:MAX_RECENT])


class WelcomePage(QWidget):
    def __init__(self, window: "MainWindow") -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addStretch()
        title = QLabel(f"<h1>DocBridge</h1><p>Migração de documentos em massa para o TOTVS Fluig — versão {__version__}</p>")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        explain = help_label(
            "Cada projeto (cliente, ambiente) tem um banco de controle próprio (arquivo .db) com o host, a pasta de "
            "destino padrão e o histórico de cargas. Guarde o projeto num disco local desta máquina — nunca num "
            "compartilhamento de rede."
        )
        explain.setAlignment(Qt.AlignCenter)
        layout.addWidget(explain)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.new_button = QPushButton("Novo projeto…")
        self.new_button.clicked.connect(window.new_project)
        self.open_button = QPushButton("Abrir projeto…")
        self.open_button.clicked.connect(window.open_project)
        buttons.addWidget(self.new_button)
        buttons.addWidget(self.open_button)
        buttons.addStretch()
        layout.addLayout(buttons)
        layout.addStretch()


class MainWindow(QMainWindow):
    def __init__(
        self,
        session: Session,
        *,
        dialogs: Dialogs | None = None,
        tasks: TaskRunner | None = None,
        recent: RecentProjects | None = None,
        page_factory=None,
    ) -> None:
        super().__init__()
        self.session = session
        self.dialogs = dialogs or Dialogs(self)
        self.tasks = tasks or TaskRunner(self)
        self.recent = recent or RecentProjects()
        self.setWindowTitle("DocBridge")
        self.setMinimumSize(1024, 640)
        self._close_after_run = False

        self.welcome = WelcomePage(self)
        self.work = QWidget()
        self.steps = QListWidget()
        self.steps.setMaximumWidth(240)
        self.pages_stack = QStackedWidget()
        self.back_button = QPushButton("◀ Voltar")
        self.next_button = QPushButton("Avançar ▶")
        self.back_button.clicked.connect(lambda: self.current_page().back())
        self.next_button.clicked.connect(lambda: self.current_page().advance())

        nav = QHBoxLayout()
        nav.addWidget(self.back_button)
        nav.addStretch()
        nav.addWidget(self.next_button)
        right = QVBoxLayout()
        right.addWidget(self.pages_stack, 1)
        right.addLayout(nav)
        body = QHBoxLayout(self.work)
        body.addWidget(self.steps)
        body.addLayout(right, 1)

        self.central = QStackedWidget()
        self.central.addWidget(self.welcome)
        self.central.addWidget(self.work)
        self.setCentralWidget(self.central)

        self.pages: list[Page] = (page_factory or default_pages)(self.session, self.dialogs, self.tasks)
        for index, page in enumerate(self.pages):
            page.index = index
            page.go.connect(self.goto)
            page.changed.connect(self.refresh_nav)
            holder = QScrollArea()  # RNF02: rola em telas pequenas em vez de espremer os campos
            holder.setWidgetResizable(True)
            holder.setFrameShape(QFrame.NoFrame)
            holder.setWidget(page)
            self.pages_stack.addWidget(holder)
            self.steps.addItem(QListWidgetItem(f"{index + 1}. {page.title}"))
        self.steps.currentRowChanged.connect(self._step_clicked)
        self.tasks.busy_changed.connect(lambda _busy: self.refresh_nav())
        self.manual_dialog: ManualDialog | None = None
        self._build_menu()
        self.refresh_nav()

    # ---- menu --------------------------------------------------------

    def _build_menu(self) -> None:
        project = self.menuBar().addMenu("&Projeto")
        self.new_action = QAction("&Novo projeto…", self)
        self.new_action.triggered.connect(self.new_project)
        self.open_action = QAction("&Abrir projeto…", self)
        self.open_action.triggered.connect(self.open_project)
        self.recent_menu = QMenu("Projetos &recentes", self)
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        self.close_action = QAction("&Fechar projeto", self)
        self.close_action.triggered.connect(self.close_project)
        quit_action = QAction("&Sair", self)
        quit_action.triggered.connect(self.close)
        project.addAction(self.new_action)
        project.addAction(self.open_action)
        project.addMenu(self.recent_menu)
        project.addAction(self.close_action)
        project.addSeparator()
        project.addAction(quit_action)
        help_menu = self.menuBar().addMenu("A&juda")
        self.manual_action = QAction("&Manual do usuário", self)
        self.manual_action.setShortcut(QKeySequence("F1"))
        self.manual_action.triggered.connect(self.show_manual)
        help_menu.addAction(self.manual_action)
        about = QAction("&Sobre o DocBridge", self)
        about.triggered.connect(self.about)
        help_menu.addAction(about)

    def _fill_recent(self) -> None:
        self.recent_menu.clear()
        for path in self.recent.paths():
            action = self.recent_menu.addAction(path)
            action.triggered.connect(lambda _checked=False, p=path: self.load_project(p))
        if not self.recent.paths():
            self.recent_menu.addAction("(nenhum)").setEnabled(False)

    def show_manual(self) -> None:
        if self.manual_dialog is None:
            self.manual_dialog = ManualDialog(self)
        self.manual_dialog.show()
        self.manual_dialog.raise_()
        self.manual_dialog.activateWindow()

    def about(self) -> None:
        self.dialogs.info(
            "Sobre o DocBridge",
            f"DocBridge {__version__}\nMass Document Migration Tool for TOTVS Fluig\nCódigo aberto, licença MIT.",
        )

    # ---- projeto -----------------------------------------------------

    def new_project(self) -> None:
        path = self.dialogs.save_file("Novo projeto", PROJECT_FILTER)
        if path:
            if not path.lower().endswith(".db"):
                path += ".db"
            self.load_project(path)

    def open_project(self) -> None:
        path = self.dialogs.open_file("Abrir projeto", PROJECT_FILTER)
        if path:
            self.load_project(path)

    def load_project(self, path: str) -> bool:
        if self.busy():
            return False
        if is_network_path(path):
            self.dialogs.error(
                "Projeto em compartilhamento de rede",
                "O banco do projeto precisa ficar num disco local desta máquina: SQLite em compartilhamento de rede "
                "corrompe. Escolha uma pasta local.",
            )
            return False
        try:
            self.session.open(path)
        except Exception as exc:  # banco corrompido, sem permissão, arquivo que não é SQLite…
            self.session.close()
            self.dialogs.error("Não foi possível abrir o projeto", f"{path}\n\n{exc}")
            return False
        self.recent.add(str(Path(path)))
        self.setWindowTitle(f"DocBridge — {Path(path).stem}")
        self.central.setCurrentWidget(self.work)
        self.goto(HISTORICO if self.session.client is not None else CONEXAO)
        return True

    def close_project(self) -> None:
        if self.busy():
            return
        self.session.close()
        self.setWindowTitle("DocBridge")
        self.central.setCurrentWidget(self.welcome)
        self.refresh_nav()

    # ---- navegação ---------------------------------------------------

    def current_page(self) -> Page:
        return self.pages[self.pages_stack.currentIndex()]

    def busy(self) -> bool:
        return self.tasks.busy or any(page.busy() for page in self.pages)

    def reachable(self, index: int) -> bool:
        s = self.session
        if not s.is_open:
            return False
        if index in (CONEXAO, HISTORICO):
            return True
        if s.connection is None:
            return False
        if index == IMPORTAR:
            return True
        if index == PROPRIEDADES:
            return s.carga_id is None and s.draft is not None and s.draft.mapping is not None
        if index == VALIDACAO:
            return s.carga_id is not None and s.summary is not None
        if s.carga_id is None:
            return False
        has_pending = bool(pending_conflicts(s.db, s.carga_id))
        if index == CONFLITOS:
            return has_pending
        return not has_pending  # EXECUCAO

    def goto(self, index: int) -> None:
        if not self.reachable(index):
            index = CONEXAO if self.session.is_open else 0
        self.pages_stack.setCurrentIndex(index)
        self.pages[index].enter()
        self.refresh_nav()

    def _step_clicked(self, row: int) -> None:
        if row < 0 or row == self.pages_stack.currentIndex():
            return
        if self.busy() or not self.reachable(row):
            self.steps.blockSignals(True)
            self.steps.setCurrentRow(self.pages_stack.currentIndex())
            self.steps.blockSignals(False)
            return
        self.goto(row)

    def refresh_nav(self) -> None:
        busy = self.busy()
        for index in range(self.steps.count()):
            item = self.steps.item(index)
            enabled = not busy and self.reachable(index)
            flags = item.flags()
            item.setFlags(flags | Qt.ItemIsEnabled if enabled else flags & ~Qt.ItemIsEnabled)
        self.steps.blockSignals(True)
        self.steps.setCurrentRow(self.pages_stack.currentIndex())
        self.steps.blockSignals(False)
        page = self.current_page()
        last = page.index == len(self.pages) - 1
        self.next_button.setVisible(not last)
        self.next_button.setEnabled(not busy and page.can_advance())
        self.back_button.setEnabled(not busy and page.can_back())
        for action in (self.new_action, self.open_action, self.close_action):
            action.setEnabled(not busy)

    # ---- fechar durante a carga --------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:
        running = [page for page in self.pages if page.busy()]
        if not running:
            self.session.close()
            event.accept()
            return
        event.ignore()
        if self._close_after_run:
            return
        if self.dialogs.confirm(
            "Carga em andamento",
            "Uma carga está em andamento. Parar com segurança (os envios em andamento terminam) e fechar o DocBridge?",
        ):
            self._close_after_run = True
            for page in running:
                page.stop_for_close(self.close)


def default_pages(session: Session, dialogs: Dialogs, tasks: TaskRunner) -> list[Page]:
    from docbridge.ui.pages.conflicts import ConflictsPage
    from docbridge.ui.pages.connection import ConnectionPage
    from docbridge.ui.pages.execution import ExecutionPage
    from docbridge.ui.pages.history import HistoryPage
    from docbridge.ui.pages.import_csv import ImportPage
    from docbridge.ui.pages.properties import PropertiesPage
    from docbridge.ui.pages.validation import ValidationPage

    classes = [ConnectionPage, ImportPage, PropertiesPage, ValidationPage, ConflictsPage, ExecutionPage, HistoryPage]
    return [cls(session, dialogs, tasks) for cls in classes]
