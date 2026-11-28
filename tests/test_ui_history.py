import pytest
from ui_helpers import CNPJ, OUTRO, import_into

from docbridge.csvio import read_csv
from docbridge.engine import LoadEngine, RunOptions
from docbridge.fluig import FluigError
from docbridge.ui.pages.history import HistoryPage


def send(session, **options):
    LoadEngine(session.db, session.client, session.events, session.settings, sleep=lambda s: None).run(
        session.carga_id, RunOptions(workers=1, **options)
    )


@pytest.fixture
def page(qtbot, connected, dialogs, tasks, tmp_path):
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "b.pdf", b"2")])
    send(connected)
    import_into(connected, tmp_path, [(OUTRO, "c.pdf", b"3"), (OUTRO, "d.pdf", b"4")], name="incremental.csv")
    send(connected, limit=1)
    p = HistoryPage(connected, dialogs, tasks)
    p.index = 6
    qtbot.addWidget(p)
    p.enter()
    return p


def test_lists_cargas_newest_first(page):
    assert page.carga_model.rowCount() == 2
    newest = page.carga_model.rows[0]
    assert newest[1] == "incremental.csv"
    assert (newest[5], newest[6], newest[9]) == (1, 1, "Em andamento")
    assert page.carga_model.rows[1][9] == "Concluída"
    assert not page.can_advance()


def test_events_follow_selection_and_level(page):
    page.carga_table.selectRow(1)
    tipos = {row[2] for row in page.event_model.rows}
    assert "PASTA_CRIADA" in tipos
    page.level.setCurrentIndex(page.level.findData("ERRO"))
    assert page.event_model.rows == []


def test_continue_opens_execution_of_that_carga(page, connected, qtbot):
    page.carga_table.selectRow(0)
    assert page.continue_button.isEnabled()
    with qtbot.waitSignal(page.go) as signal:
        page.continue_carga()
    assert signal.args == [5]
    assert connected.carga_id == page.cargas[0].id
    assert connected.summary is None
    page.carga_table.selectRow(1)
    assert not page.continue_button.isEnabled()


def test_export_report(page, connected, dialogs, tmp_path):
    connected.db.execute("UPDATE arquivo SET status = 'FALHA', erro = 'timeout' WHERE nome_original = 'd.pdf'")
    page.carga_table.selectRow(0)
    page.report_kind.setCurrentIndex(page.report_kind.findData("falhas"))
    target = tmp_path / "falhas.csv"
    dialogs.files = [str(target)]
    page.export_selected_report()
    assert [r["nome_arquivo"] for r in read_csv(target).rows] == ["d.pdf"]


def test_export_link_with_extra_column(page, dialogs, tmp_path):
    page.carga_table.selectRow(1)
    dialogs.columns_choice = (["caminho_arquivo"], True)
    target = tmp_path / "vinculo.csv"
    dialogs.files = [str(target)]
    page.export_link()
    assert dialogs.offered_columns == ["pasta", "caminho_arquivo", "nome_arquivo"]
    data = read_csv(target)
    assert data.headers[-1] == "caminho_arquivo"
    assert [r["nome_arquivo"] for r in data.rows] == ["a.pdf", "b.pdf"]
    assert data.rows[0]["pasta"] == CNPJ


def test_export_link_whole_project(page, dialogs, tmp_path):
    dialogs.columns_choice = ([], False)
    target = tmp_path / "todos.csv"
    dialogs.files = [str(target)]
    page.export_link()
    assert len(read_csv(target).rows) == 3


def test_summary_of_last_execution(page, connected, dialogs):
    page.carga_table.selectRow(1)
    page.write_summary()
    path = dialogs.last("info")[2].split("\n", 1)[1]
    assert "resumo da execução" in open(path, encoding="utf-8").read()


def test_reconcile_shows_divergences(page, fake_fluig, connected):
    page.carga_table.selectRow(1)
    first_doc = connected.db.one("SELECT document_id FROM arquivo WHERE status = 'ENVIADO' ORDER BY id")["document_id"]
    del fake_fluig.docs[first_doc]
    page.reconcile()
    assert page.tabs.currentIndex() == 1
    assert [row[0] for row in page.divergence_model.rows] == ["FALTA_NO_FLUIG"]
    assert page.export_divergences_button.isEnabled()


def test_reconcile_error_is_shown(page, fake_fluig):
    fake_fluig.fail["list"] = [FluigError(500, "erro", "GET")]
    page.reconcile()
    assert "Não foi possível reconciliar" in page.divergence_info.text()


def test_export_divergences(page, dialogs, tmp_path, fake_fluig, connected):
    page.carga_table.selectRow(1)
    fake_fluig.docs.clear()
    page.reconcile()
    target = tmp_path / "div.csv"
    dialogs.files = [str(target)]
    page.export_divergences()
    assert {r["tipo"] for r in read_csv(target).rows} == {"FALTA_NO_FLUIG"}
