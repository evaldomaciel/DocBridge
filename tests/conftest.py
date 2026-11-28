import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import keyring  # noqa: E402
import pytest  # noqa: E402
from fakes import FakeDialogs, FakeFluig, MemoryKeyring  # noqa: E402

from docbridge.events import EventLog  # noqa: E402
from docbridge.settings import open_project  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_keyring():
    """Nenhum teste lê ou grava no cofre real do sistema operacional."""
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture
def project(tmp_path):
    db, settings = open_project(tmp_path / "projeto.db")
    settings.max_retries = 3
    events = EventLog(db)
    yield db, settings, events
    events.close()
    db.close()


# ---- interface gráfica (Plano 2) --------------------------------------


@pytest.fixture
def fake_fluig():
    return FakeFluig()


@pytest.fixture
def dialogs():
    return FakeDialogs()


@pytest.fixture
def tasks(qapp):
    from docbridge.ui.tasks import TaskRunner

    return TaskRunner(synchronous=True)


@pytest.fixture
def ui_session(tmp_path, fake_fluig):
    from docbridge.ui.session import Session

    session = Session(client_factory=lambda settings, creds, events: fake_fluig)
    session.open(tmp_path / "projeto.db")
    yield session
    session.close()


@pytest.fixture
def connected(ui_session):
    """Sessão com host, credenciais em memória e conexão testada (listas de tipos e assuntos carregadas)."""
    from ui_helpers import connect

    connect(ui_session)
    return ui_session
