import pytest
from fakes import FakeFluig
from ui_helpers import CREDS, HOST, make_csv

from docbridge.fluig import FluigError
from docbridge.ui.session import Session
from docbridge.ui.tasks import TaskRunner
from docbridge.ui.widgets import FilterProxy, RowsModel, fluig_message


def test_session_open_and_close(tmp_path, fake_fluig):
    session = Session(client_factory=lambda s, c, e: fake_fluig)
    assert not session.is_open
    session.open(tmp_path / "cliente.db")
    assert session.is_open
    assert session.logs_dir == tmp_path / "logs"
    assert session.reports_dir == tmp_path / "relatorios"
    assert session.logs_dir.is_dir()
    assert session.client is None
    session.close()
    assert not session.is_open
    assert session.path is None


def test_remembered_credentials_come_back_on_open(tmp_path, fake_fluig, _isolated_keyring):
    session = Session(client_factory=lambda s, c, e: fake_fluig)
    session.open(tmp_path / "cliente.db")
    session.settings.host = HOST
    session.save_settings()
    session.set_credentials(CREDS, remember_them=True)
    assert ("DocBridge", session.settings.project_id) in _isolated_keyring.store
    session.close()
    session.open(tmp_path / "cliente.db")
    assert session.creds == CREDS
    assert session.client is fake_fluig
    assert session.connection is None
    session.close()


def test_not_remembering_removes_from_vault(ui_session, _isolated_keyring):
    ui_session.set_credentials(CREDS, remember_them=True)
    ui_session.set_credentials(CREDS, remember_them=False)
    assert _isolated_keyring.store == {}
    assert ui_session.creds == CREDS


def test_test_connection_loads_lists(ui_session):
    with pytest.raises(RuntimeError):
        ui_session.test_connection()
    ui_session.set_credentials(CREDS, remember_them=False)
    report = ui_session.test_connection()
    assert report.clock_skew_s == pytest.approx(0.4)
    assert ui_session.connection is report
    assert ui_session.document_types == FakeFluig.document_types
    assert ui_session.topics == FakeFluig.topics


def test_load_csv_and_start_new_import(tmp_path, ui_session):
    csv_path = make_csv(tmp_path, [("01234567000100", "a.pdf", b"1")])
    draft = ui_session.load_csv(csv_path)
    assert draft.data.headers == ["pasta", "caminho_arquivo", "nome_arquivo"]
    assert ui_session.draft is draft
    ui_session.carga_id = 9
    ui_session.start_new_import()
    assert (ui_session.draft, ui_session.carga_id, ui_session.summary, ui_session.edit) == (None, None, None, None)


def test_task_runner_synchronous(qapp):
    runner = TaskRunner(synchronous=True)
    got = []
    runner.run(lambda: 21 * 2, got.append)
    runner.run(lambda: 1 / 0, got.append, lambda exc: got.append(type(exc).__name__))
    assert got == [42, "ZeroDivisionError"]


def test_task_runner_threaded_delivers_in_window_thread(qtbot):
    runner = TaskRunner()
    got = []
    with qtbot.waitSignal(runner.busy_changed, timeout=5000):
        runner.run(lambda: "pronto", got.append)
    qtbot.waitUntil(lambda: got == ["pronto"], timeout=5000)
    assert not runner.busy


def test_rows_model_and_filter(qapp):
    model = RowsModel(["Pasta", "Situação"])
    model.set_rows([["111", "Aceita"], ["222", "Rejeitada"], ["333", "Aceita"]], keys=[10, 20, 30])
    proxy = FilterProxy()
    proxy.setSourceModel(model)
    proxy.set_column_filter(1, {"Aceita"})
    assert proxy.source_rows() == [0, 2]
    proxy.setFilterFixedString("333")
    assert proxy.source_rows() == [2]
    model.set_cell(0, 1, "Rejeitada")
    assert model.rows[0] == ("111", "Rejeitada")
    assert model.keys == [10, 20, 30]


def test_fluig_message_says_what_to_do():
    assert "relógio" in fluig_message(FluigError(401, "", "GET"))
    assert "permissão" in fluig_message(FluigError(403, "", "GET"))
    assert "rede" in fluig_message(FluigError(None, "timeout", "GET"))
    assert fluig_message(ValueError("x")) == "x"


def test_tables_sort_numbers_as_numbers_ascending(qtbot):
    from PySide6.QtCore import Qt

    from docbridge.ui.widgets import FilterProxy, RowsModel, make_table

    model = RowsModel(["Linha", "Nome"])
    proxy = FilterProxy()
    proxy.setSourceModel(model)
    table = make_table(proxy)
    qtbot.addWidget(table)
    model.set_rows([(9, "b"), (37, "a"), (4, None), (10, "c")])
    assert [proxy.index(i, 0).data(Qt.UserRole) for i in range(4)] == [4, 9, 10, 37]
    table.sortByColumn(1, Qt.AscendingOrder)
    assert [proxy.index(i, 1).data() for i in range(4)] == ["", "a", "b", "c"]


def test_table_columns_fit_their_contents(qtbot):
    from docbridge.ui.widgets import MAX_COLUMN_WIDTH, RowsModel, make_table

    model = RowsModel(["Nome", "Motivo"])
    table = make_table(model)
    qtbot.addWidget(table)
    model.set_rows([("Certidão Negativa de Débitos Trabalhistas.pdf", "x"), ("y" * 300, "x")])
    assert 150 < table.columnWidth(0) <= MAX_COLUMN_WIDTH
