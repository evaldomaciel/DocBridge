import pytest
from ui_helpers import CNPJ, OUTRO, import_into

from docbridge.engine import LoadEngine, RunOptions
from docbridge.ui.pages.conflicts import ConflictsPage


def make_page(cls, qtbot, session, dialogs, tasks, index):
    page = cls(session, dialogs, tasks)
    page.index = index
    qtbot.addWidget(page)
    page.enter()
    return page


def send_all(session):
    LoadEngine(session.db, session.client, session.events, session.settings, sleep=lambda s: None).run(
        session.carga_id, RunOptions(workers=1)
    )


@pytest.fixture
def incremental(connected, tmp_path):
    """Primeira carga enviada; a segunda traz de novo a.pdf e c.pdf para o mesmo CNPJ."""
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "c.pdf", b"2")])
    send_all(connected)
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"novo"), (CNPJ, "c.pdf", b"novo"), (OUTRO, "d.pdf", b"3")], name="inc.csv")
    return connected


def test_conflicts_need_an_action_for_each(qtbot, incremental, dialogs, tasks):
    page = make_page(ConflictsPage, qtbot, incremental, dialogs, tasks, 4)
    assert page.model.rowCount() == 2
    assert not page.can_advance()
    page.table.selectRow(0)
    page.set_action(page.selected_rows(), "SUBSTITUIR")
    assert page.model.rows[0][4] == "Substituir"
    assert "1 de 2" in page.counter.text()
    page.search.setText("c.pdf")
    page.set_action(page.proxy.source_rows(), "ACRESCENTAR")
    assert page.can_advance()
    with qtbot.waitSignal(page.go) as signal:
        page.advance()
    assert signal.args == [5]
    rows = incremental.db.query(
        "SELECT nome_original, acao_conflito, nome_publicado FROM arquivo WHERE carga_id = ? AND conflita_com_id IS NOT NULL ORDER BY id",
        (incremental.carga_id,),
    )
    assert [tuple(r) for r in rows] == [("a.pdf", "SUBSTITUIR", "a.pdf"), ("c.pdf", "ACRESCENTAR", "c (2).pdf")]
