import json

import pytest
from helpers import write_load_csv
from ui_helpers import CNPJ, DESTINO, MAPPING, make_csv

from docbridge.importer import Mapping
from docbridge.rules import EditOptions, Rule
from docbridge.ui.pages.properties import PropertiesPage, parse_br_date


def prepare(session, tmp_path, *, mapping=MAPPING, csv_path=None):
    session.load_csv(csv_path or make_csv(tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "b.pdf", b"2")]))
    session.draft.pasta_destino_id = DESTINO
    session.draft.mapping = mapping


@pytest.fixture
def page(qtbot, connected, dialogs, tasks, tmp_path):
    prepare(connected, tmp_path)
    p = PropertiesPage(connected, dialogs, tasks)
    p.index = 2
    qtbot.addWidget(p)
    p.enter()
    return p


def choose(combo, data):
    combo.setCurrentIndex(combo.findData(data))


def test_parse_br_date():
    assert parse_br_date("") is None
    assert parse_br_date("2030-12-31") == "31/12/2030"
    with pytest.raises(ValueError):
        parse_br_date("31-12-2030")


def test_edit_off_disables_fields_and_shows_estimate(page):
    assert not page.edit_box.isChecked()
    assert not page.values_group.isEnabled()
    assert "Tempo estimado da carga" in page.edit_notice.text()
    assert page.edit_options() is None


def test_edit_on_warns_about_double_requests(page):
    page.edit_box.setChecked(True)
    assert page.values_group.isEnabled()
    assert "duas requisições seguidas" in page.edit_notice.text()
    assert "passa de" in page.edit_notice.text()


def test_lists_come_from_fluig(page):
    assert page.document_type.itemText(0) == "(manter o padrão do Fluig)"
    assert [page.topic.itemText(i) for i in range(page.topic.count())] == [
        "(manter o padrão do Fluig)",
        "Geral",
        "Qualificação de Fornecedor",
    ]


def test_edit_options_from_fields(page):
    page.edit_box.setChecked(True)
    choose(page.document_type, "Financeiro")
    choose(page.topic, 1)
    page.keywords.setText("fornecedor")
    page.validation_start.setText("2026-11-27")
    assert page.edit_options() == EditOptions(
        defaults={"documentTypeId": "Financeiro", "topicId": 1, "keyWord": "fornecedor", "validationStartDate": "27/11/2026"}
    )
    page.validation_start.setText("amanhã")
    with pytest.raises(ValueError, match="Início de validade"):
        page.edit_options()


def test_rules_add_move_remove(page, dialogs):
    page.edit_box.setChecked(True)
    page.rule_column.setCurrentText("pasta")
    page.rule_equals.setText("1")
    choose(page.rule_attribute, "topicId")
    choose(page.rule_value_list, 2)
    page.add_rule()
    page.rule_equals.setText("true")
    choose(page.rule_attribute, "keyWord")
    page.rule_value_text.setText("qualificado")
    page.add_rule()
    assert page.rules == [Rule("pasta", "1", "topicId", 2), Rule("pasta", "true", "keyWord", "qualificado")]
    assert page.rules_table.item(0, 3).text() == "Qualificação de Fornecedor"
    page.rules_table.selectRow(1)
    page.move_rule(-1)
    assert page.rules[0].attribute == "keyWord"
    page.remove_rule()
    assert [r.attribute for r in page.rules] == ["topicId"]
    page.rule_equals.clear()
    page.add_rule()
    assert dialogs.last("error")[1] == "Regra incompleta"


def test_expiration_column_without_edit_is_warned(qtbot, connected, dialogs, tasks, tmp_path):
    rows = [{"pasta": CNPJ, "caminho_arquivo": str(tmp_path / "x.pdf"), "nome_arquivo": "x.pdf", "exp": "2030-01-01"}]
    (tmp_path / "x.pdf").write_bytes(b"1")
    mapping = Mapping(pasta="pasta", caminho="caminho_arquivo", nome="nome_arquivo", expiracao="exp")
    prepare(connected, tmp_path, mapping=mapping, csv_path=write_load_csv(tmp_path / "e.csv", rows))
    p = PropertiesPage(connected, dialogs, tasks)
    qtbot.addWidget(p)
    p.enter()
    assert "«exp»" in p.expiration_info.text()
    assert "as datas não serão aplicadas" in p.edit_notice.text()


def test_advance_imports_the_csv(page, connected, qtbot):
    page.edit_box.setChecked(True)
    page.keywords.setText("carga")
    with qtbot.waitSignal(page.go) as signal:
        page.advance()
    assert signal.args == [3]
    assert connected.summary.ok == 2
    row = connected.db.one("SELECT * FROM carga WHERE id = ?", (connected.carga_id,))
    assert row["editar_apos_publicar"] == 1
    assert json.loads(row["edicao"])["defaults"] == {"keyWord": "carga"}


def test_invalid_date_blocks_import(page, connected, dialogs):
    page.edit_box.setChecked(True)
    page.validation_start.setText("32/13/2026")
    page.advance()
    assert dialogs.last("error")[1] == "Propriedades inválidas"
    assert connected.carga_id is None
