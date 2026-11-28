import pytest
from ui_helpers import CNPJ, OUTRO, import_into

from docbridge.csvio import read_csv
from docbridge.engine import LoadEngine, RunOptions
from docbridge.rules import EditOptions, Rule
from docbridge.ui.pages.validation import ValidationPage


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
def validation(qtbot, connected, dialogs, tasks, tmp_path):
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "A.PDF", b"2"), (OUTRO, "b.pdf", b"3")])
    connected.db.execute("UPDATE arquivo SET status = 'REJEITADO', motivo = 'Documento não encontrado' WHERE linha = 4")
    connected.summary.ok, connected.summary.rejeitados = 2, 1
    return make_page(ValidationPage, qtbot, connected, dialogs, tasks, 3)


def test_totals_estimate_and_table(validation):
    assert validation.totals["total"].text() == "3"
    assert validation.totals["renomeados"].text() == "1"
    assert "Nada foi gravado no Fluig" in validation.estimate_label.text()
    assert "sem edição" in validation.estimate_label.text()
    assert validation.proxy.rowCount() == 3
    validation.filter_combo.setCurrentText("Rejeitadas")
    assert validation.proxy.rowCount() == 1
    validation.filter_combo.setCurrentText("Renomeadas")
    assert [validation.model.rows[r][3] for r in validation.proxy.source_rows()] == ["A (2).PDF"]
    validation.filter_combo.setCurrentText("Todas as linhas")
    validation.search.setText("b.pdf")
    assert validation.proxy.rowCount() == 1


def test_export_rejected(validation, dialogs, tmp_path):
    target = tmp_path / "rej.csv"
    dialogs.files = [str(target)]
    validation.export_rejected()
    assert read_csv(target).rows[0]["motivo"] == "Documento não encontrado"


def test_rule_hits_are_listed(qtbot, connected, dialogs, tasks, tmp_path):
    edit = EditOptions(rules=[Rule("pasta", CNPJ, "keyWord", "x"), Rule("pasta", "zzz", "keyWord", "y")])
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"1")], edit=edit)
    page = make_page(ValidationPage, qtbot, connected, dialogs, tasks, 3)
    lines = page.rule_hits.text().splitlines()
    assert lines[0].endswith("Palavras-chave: 1 linha(s)")
    assert "nenhuma linha" in lines[1]


def test_back_discards_the_import(validation, connected, dialogs, qtbot):
    dialogs.answers = [False]
    validation.back()
    assert connected.carga_id is not None
    with qtbot.waitSignal(validation.go) as signal:
        validation.back()
    assert signal.args == [2]
    assert connected.carga_id is None
    assert connected.db.one("SELECT COUNT(*) FROM arquivo")[0] == 0


def test_advance_goes_to_execution_without_conflicts(validation, qtbot):
    with qtbot.waitSignal(validation.go) as signal:
        validation.advance()
    assert signal.args == [5]


def test_warnings_need_confirmation(validation, connected, dialogs):
    connected.summary.avisos = ["13 dígitos"]
    dialogs.answers = [False]
    validation.advance()
    assert dialogs.last("confirm")[1] == "Avisos da validação"


@pytest.fixture
def incremental(connected, tmp_path):
    """Primeira carga enviada; a segunda traz de novo a.pdf e c.pdf para o mesmo CNPJ."""
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "c.pdf", b"2")])
    send_all(connected)
    import_into(connected, tmp_path, [(CNPJ, "a.pdf", b"novo"), (CNPJ, "c.pdf", b"novo"), (OUTRO, "d.pdf", b"3")], name="inc.csv")
    return connected


def test_validation_goes_to_conflicts(qtbot, incremental, dialogs, tasks):
    page = make_page(ValidationPage, qtbot, incremental, dialogs, tasks, 3)
    page.filter_combo.setCurrentText("Conflitos")
    assert page.proxy.rowCount() == 2
    with qtbot.waitSignal(page.go) as signal:
        page.advance()
    assert signal.args == [4]
