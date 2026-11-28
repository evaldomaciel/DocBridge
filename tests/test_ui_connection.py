import pytest
from ui_helpers import CREDS, HOST

from docbridge.fluig import FluigError
from docbridge.fluig.client import ConnectionReport
from docbridge.ui.pages.connection import ConnectionPage


@pytest.fixture
def page(qtbot, ui_session, dialogs, tasks):
    p = ConnectionPage(ui_session, dialogs, tasks)
    qtbot.addWidget(p)
    p.enter()
    return p


def fill(page, host=HOST):
    page.host.setText(host)
    page.consumer_key.setText(CREDS.consumer_key)
    page.consumer_secret.setText(CREDS.consumer_secret)
    page.token.setText(CREDS.token)
    page.token_secret.setText(CREDS.token_secret)


def test_enter_shows_project_parameters(page, ui_session):
    assert page.limit_mb.value() == 200
    assert page.workers.value() == ui_session.settings.workers
    assert not page.remember.isChecked()
    assert page.consumer_secret.echoMode() == page.consumer_secret.EchoMode.Password
    assert not page.can_advance()


def test_requires_https(page, dialogs):
    fill(page, host="http://fluig.example.com")
    page.test_connection()
    assert dialogs.last("error")[1] == "Host inválido"


def test_requires_all_four_keys(page, dialogs):
    fill(page)
    page.token_secret.clear()
    page.test_connection()
    assert dialogs.last("error")[1] == "Credenciais incompletas"


def test_successful_test_unlocks_next_step(page, ui_session, fake_fluig):
    fill(page)
    page.workers.setValue(4)
    page.test_connection()
    assert "Conexão OK" in page.result.text()
    assert "Assuntos: 2" in page.result.text()
    assert page.can_advance()
    assert ui_session.settings.host == HOST
    assert ui_session.settings.workers == 4
    assert ui_session.creds == CREDS
    assert ("check",) in fake_fluig.calls


def test_clock_skew_warning(page, fake_fluig):
    fake_fluig.check_connection = lambda: ConnectionReport(clock_skew_s=-180.0, document_types=1, topics=1)
    fill(page)
    page.test_connection()
    assert "ATENÇÃO" in page.result.text()
    assert "w32tm /resync" in page.result.text()


def test_auth_failure_keeps_step_locked(page, fake_fluig):
    fake_fluig.fail["check"] = [FluigError(401, "", "GET")]
    fill(page)
    page.test_connection()
    assert "401" in page.result.text()
    assert not page.can_advance()


def test_editing_a_key_invalidates_the_test(page):
    fill(page)
    page.test_connection()
    assert page.can_advance()
    page.token.textEdited.emit("outro")
    assert not page.can_advance()


def test_remember_and_forget(page, ui_session, dialogs, _isolated_keyring):
    fill(page)
    page.remember.setChecked(True)
    page.test_connection()
    assert ("DocBridge", ui_session.settings.project_id) in _isolated_keyring.store
    page.forget()
    assert _isolated_keyring.store == {}
    assert not page.remember.isChecked()
    assert dialogs.last("info")[1] == "Credenciais"


def test_advance_saves_parameters_and_starts_new_import(page, ui_session, qtbot):
    fill(page)
    page.test_connection()
    page.limit_mb.setValue(50)
    ui_session.carga_id = 3
    with qtbot.waitSignal(page.go) as signal:
        page.advance()
    assert signal.args == [1]
    assert ui_session.settings.upload_limit_bytes == 50 * 1024 * 1024
    assert ui_session.carga_id is None


def test_vault_unavailable_keeps_credentials_in_memory(page, ui_session, dialogs, monkeypatch, fake_fluig):
    """Linux sem GNOME Keyring/KWallet: "Lembrar" falha, mas a conexão segue com as chaves só na memória."""
    import keyring
    from keyring.backends import fail

    keyring.set_keyring(fail.Keyring())
    fill(page)
    page.remember.setChecked(True)
    page.test_connection()
    assert ui_session.creds == CREDS
    assert not page.remember.isChecked()
    assert dialogs.last("warning")[1] == "Cofre do sistema indisponível"
    assert page.can_advance()
