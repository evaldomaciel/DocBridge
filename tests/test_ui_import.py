import pytest
from helpers import write_load_csv
from ui_helpers import CNPJ, make_csv

from docbridge.csvio import TEMPLATE_HEADERS, read_csv
from docbridge.fluig import FluigError
from docbridge.ui.pages.import_csv import ImportPage


@pytest.fixture
def page(qtbot, connected, dialogs, tasks):
    p = ImportPage(connected, dialogs, tasks)
    p.index = 1
    qtbot.addWidget(p)
    p.enter()
    return p


def load(page, dialogs, path):
    dialogs.files = [str(path)]
    page.choose_csv()


def test_generate_template(page, dialogs, tmp_path):
    target = tmp_path / "modelo.csv"
    dialogs.files = [str(target)]
    page.save_template()
    assert read_csv(target).headers == TEMPLATE_HEADERS
    assert dialogs.last("info")[1] == "Modelo de CSV"


def test_choose_csv_shows_preview_and_guesses_columns(page, dialogs, tmp_path):
    load(page, dialogs, make_csv(tmp_path, [(CNPJ, "a.pdf", b"1"), (CNPJ, "b.pdf", b"2")]))
    assert "2 linhas" in page.csv_info.text()
    assert "ponto e vírgula" in page.csv_info.text()
    assert page.preview.rowCount() == 2
    assert page.preview.headers == ["pasta", "caminho_arquivo", "nome_arquivo"]
    assert page.role_combos["pasta"].currentData() == "pasta"
    assert page.role_combos["caminho"].currentData() == "caminho_arquivo"
    assert page.role_combos["nome"].currentData() == "nome_arquivo"
    assert page.role_combos["id_origem"].currentData() is None


def test_bad_csv_is_refused(page, dialogs, tmp_path):
    bad = tmp_path / "ruim.csv"
    bad.write_text("a;a\n1;2\n", encoding="utf-8")
    load(page, dialogs, bad)
    assert dialogs.last("error")[1] == "CSV recusado"
    assert "repetidas" in dialogs.last("error")[2]
    assert page.session.draft is None


def test_needs_destination_and_distinct_columns(page, dialogs, tmp_path):
    rows = [{"cnpj": CNPJ, "arquivo": str(tmp_path / "x.pdf"), "titulo": "x.pdf"}]
    load(page, dialogs, write_load_csv(tmp_path / "c.csv", rows))
    assert not page.can_advance()
    assert "Escolha a coluna" in page.mapping_error.text()
    page.role_combos["caminho"].setCurrentIndex(page.role_combos["caminho"].findData("arquivo"))
    page.role_combos["nome"].setCurrentIndex(page.role_combos["nome"].findData("titulo"))
    page.destination.setText("1104")
    assert page.can_advance()
    page.role_combos["id_origem"].setCurrentIndex(page.role_combos["id_origem"].findData("titulo"))
    assert not page.can_advance()
    assert page.mapping_error.text() == "A mesma coluna foi escolhida para dois papéis."


def test_verify_destination(page, fake_fluig):
    page.destination.setText("1104")
    page.verify_destination()
    assert "Pasta 1104 acessível: 0 documento(s)" in page.destination_result.text()
    assert ("probe", 1104) in fake_fluig.calls
    fake_fluig.fail["probe"] = [FluigError(403, "", "GET")]
    page.destination.setText("999")
    page.verify_destination()
    assert "Não foi possível confirmar a pasta 999" in page.destination_result.text()
    assert "permissão" in page.destination_result.text()


def test_advance_asks_when_not_verified(page, dialogs, tmp_path, qtbot):
    load(page, dialogs, make_csv(tmp_path, [(CNPJ, "a.pdf", b"1")]))
    page.destination.setText("1104")
    dialogs.answers = [False]
    page.advance()
    assert dialogs.last("confirm")[1] == "Pasta de destino não verificada"
    assert page.session.draft.mapping is None
    with qtbot.waitSignal(page.go) as signal:
        page.advance()
    assert signal.args == [2]
    assert page.session.draft.pasta_destino_id == 1104
    assert page.session.draft.mapping.pasta == "pasta"
    assert page.session.settings.default_destination_id == 1104


def test_verified_destination_does_not_ask(page, dialogs, tmp_path):
    load(page, dialogs, make_csv(tmp_path, [(CNPJ, "a.pdf", b"1")]))
    page.destination.setText("1104")
    page.verify_destination()
    page.advance()
    assert "confirm" not in dialogs.kinds()


def test_default_destination_is_prefilled(qtbot, connected, dialogs, tasks):
    connected.settings.default_destination_id = 1104
    p = ImportPage(connected, dialogs, tasks)
    qtbot.addWidget(p)
    p.enter()
    assert p.destination.text() == "1104"
