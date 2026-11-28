import pytest

from docbridge.events import EventLog
from docbridge.settings import open_project


@pytest.fixture
def project(tmp_path):
    db, settings = open_project(tmp_path / "projeto.db")
    settings.max_retries = 3
    events = EventLog(db)
    yield db, settings, events
    events.close()
    db.close()
