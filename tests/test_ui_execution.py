import threading

import pytest
from ui_helpers import CNPJ, OUTRO, import_into

from docbridge.engine import LoadEngine
from docbridge.fluig import FluigError
from docbridge.ui.pages.execution import ExecutionPage


def no_sleep_engine(session):
    return LoadEngine(session.db, session.client, session.events, session.settings, sleep=lambda s: None)


@pytest.fixture
def page(qtbot, connected, dialogs, tasks, tmp_path):
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "b.pdf", b"22"), (OUTRO, "c.pdf", b"333")])
    p = ExecutionPage(connected, dialogs, tasks, engine_factory=no_sleep_engine, timer_ms=50)
    p.index = 5
    qtbot.addWidget(p)
    p.enter()
    return p


def run_and_wait(page, qtbot):
    page.start()
    qtbot.waitUntil(lambda: page.runner is None, timeout=10000)


def test_enter_shows_carga_and_pilot_options(page, connected):
    assert f"Carga {connected.carga_id}" in page.header.text()
    assert "editar após publicar: não" in page.header.text()
    assert [page.supplier.itemText(i) for i in range(page.supplier.count())] == ["(todos os fornecedores)", CNPJ, OUTRO]
    assert page.counters["done"].text() == "0 de 3"
    assert page.start_button.isEnabled()
    assert not page.pause_button.isEnabled()


def test_declined_confirmation_does_not_start(page, dialogs):
    dialogs.answers = [False]
    page.start()
    assert page.runner is None
    assert "Arquivos a processar: 3" in dialogs.last("confirm")[2]


def test_full_run_sends_everything_and_writes_summary(page, connected, dialogs, qtbot):
    run_and_wait(page, qtbot)
    assert page.last_result.reason == "CONCLUIDA"
    assert dialogs.last("info")[2].startswith("Execução concluída.")
    assert (connected.reports_dir / f"resumo-{page.last_result.execucao_id}.txt").is_file()
    assert page.counters["done"].text() == "3 de 3"
    assert "PASTA_CRIADA" in page.log.toPlainText()
    assert page.start_button.isEnabled()
    assert page.can_advance()


def test_pilot_limit_and_supplier(page, connected, dialogs, qtbot):
    page.limit.setValue(1)
    page.supplier.setCurrentIndex(page.supplier.findData(OUTRO))
    assert "Arquivos a processar: 1 de 3 (piloto)" in page.confirmation_text(page.run_options())
    run_and_wait(page, qtbot)
    sent = connected.db.query("SELECT nome_original FROM arquivo WHERE status = 'ENVIADO'")
    assert [r["nome_original"] for r in sent] == ["c.pdf"]


def test_auth_error_stops_with_clear_message(page, fake_fluig, dialogs, qtbot):
    fake_fluig.fail["upload_before"] = [FluigError(401, "", "POST")]
    page.workers.setValue(1)
    run_and_wait(page, qtbot)
    assert page.last_result.reason == "AUTENTICACAO"
    kind, _, text = dialogs.messages[-1]
    assert kind == "error"
    assert "401" in text


def test_running_page_is_busy_and_close_stops_cleanly(page, fake_fluig, qtbot):
    gate = threading.Event()
    original = fake_fluig.upload_publish

    def slow_upload(folder_id, file_name, path):
        gate.wait(5)
        return original(folder_id, file_name, path)

    fake_fluig.upload_publish = slow_upload
    page.workers.setValue(1)
    page.start()
    assert page.busy()
    assert not page.can_advance()
    assert not page.start_button.isEnabled()
    closed = []
    page.stop_for_close(lambda: closed.append(True))
    assert "Parando" in page.state.text()
    gate.set()
    qtbot.waitUntil(lambda: closed == [True], timeout=10000)
    assert page.last_result.reason == "PARADA"
    assert not page.busy()


def test_pause_and_resume_labels(page, fake_fluig, qtbot):
    gate = threading.Event()
    original = fake_fluig.upload_publish
    fake_fluig.upload_publish = lambda f, n, p: (gate.wait(5), original(f, n, p))[1]
    page.workers.setValue(1)
    page.start()
    page.toggle_pause()
    assert page.pause_button.text() == "Retomar"
    assert "Pausado" in page.state.text()
    page.toggle_pause()
    assert page.pause_button.text() == "Pausar"
    gate.set()
    qtbot.waitUntil(lambda: page.runner is None, timeout=10000)


def test_without_credentials(page, connected, dialogs):
    connected.client = None
    page.start()
    assert dialogs.last("error")[1] == "Sem credenciais"
