import json

import pytest
from helpers import DESTINO, MAPPING, simple_load, write_load_csv

from docbridge.csvio import CsvError
from docbridge.importer import ImportOptions, Mapping, import_csv, suspicious_folder_keys
from docbridge.rules import EditOptions, Rule

CNPJ = "01234567000100"


def arquivos(db):
    return db.query("SELECT * FROM arquivo ORDER BY id")


def test_import_ok(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"aaa"), (CNPJ, "Ficha.pdf", b"bb")])
    assert (summary.total, summary.ok, summary.rejeitados) == (2, 2, 0)
    rows = arquivos(db)
    assert [r["status"] for r in rows] == ["PENDENTE", "PENDENTE"]
    assert [r["nome_publicado"] for r in rows] == ["Contrato.pdf", "Ficha.pdf"]
    assert rows[0]["tamanho_bytes"] == 3
    assert len(rows[0]["sha256"]) == 64
    assert rows[0]["linha"] == 2
    assert json.loads(rows[0]["linha_csv"])["nome_arquivo"] == "Contrato.pdf"
    assert db.one("SELECT COUNT(*) FROM fornecedor")[0] == 1
    carga = db.one("SELECT * FROM carga")
    assert carga["pasta_destino_id"] == DESTINO
    assert carga["editar_apos_publicar"] == 0


def test_rejects_missing_file_empty_key_and_empty_name(tmp_path, project):
    db, settings, events = project
    real = tmp_path / "x.pdf"
    real.write_bytes(b"1")
    rows = [
        {"pasta": CNPJ, "caminho_arquivo": str(tmp_path / "nao-existe.pdf"), "nome_arquivo": "a.pdf"},
        {"pasta": " ", "caminho_arquivo": str(real), "nome_arquivo": "b.pdf"},
        {"pasta": CNPJ, "caminho_arquivo": str(real), "nome_arquivo": ""},
    ]
    csv_path = write_load_csv(tmp_path / "c.csv", rows)
    summary = import_csv(db, csv_path, ImportOptions(DESTINO, MAPPING), settings, events)
    assert summary.rejeitados == 3
    assert [r["motivo"] for r in arquivos(db)] == [
        "Documento não encontrado",
        "Valor da coluna de pasta vazio",
        "Nome do arquivo vazio",
    ]
    assert db.one("SELECT COUNT(*) FROM evento WHERE tipo = 'DOCUMENTO_NAO_ENCONTRADO'")[0] == 1


def test_rejects_file_over_limit(tmp_path, project):
    db, settings, _ = project
    settings.upload_limit_bytes = 2
    simple_load(tmp_path, project, [(CNPJ, "grande.pdf", b"12345")])
    assert arquivos(db)[0]["motivo"].startswith("Arquivo acima do limite")


def test_rejects_size_different_from_expected(tmp_path, project):
    db, settings, events = project
    f = tmp_path / "a.pdf"
    f.write_bytes(b"123")
    rows = [{"pasta": CNPJ, "caminho_arquivo": str(f), "nome_arquivo": "a.pdf", "tamanho": "99"}]
    mapping = Mapping(pasta="pasta", caminho="caminho_arquivo", nome="nome_arquivo", tamanho="tamanho")
    import_csv(db, write_load_csv(tmp_path / "c.csv", rows), ImportOptions(DESTINO, mapping), settings, events)
    assert arquivos(db)[0]["motivo"] == "Tamanho diferente do esperado (3 ≠ 99 bytes)"


def test_duplicate_names_get_suffix(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"1"), (CNPJ, "CONTRATO.PDF", b"2")])
    assert summary.renomeados == 1
    assert [r["nome_publicado"] for r in arquivos(db)] == ["Contrato.pdf", "CONTRATO (2).PDF"]
    assert db.one("SELECT COUNT(*) FROM evento WHERE tipo = 'ARQUIVO_RENOMEADO'")[0] == 1


def test_same_name_in_different_folders_is_not_duplicate(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"1"), ("98765432000199", "Contrato.pdf", b"2")])
    assert [r["nome_publicado"] for r in arquivos(db)] == ["Contrato.pdf", "Contrato.pdf"]


def test_duplicate_line_is_rejected(tmp_path, project):
    db, settings, events = project
    f = tmp_path / "a.pdf"
    f.write_bytes(b"1")
    row = {"pasta": CNPJ, "caminho_arquivo": str(f), "nome_arquivo": "a.pdf"}
    import_csv(db, write_load_csv(tmp_path / "c.csv", [row, dict(row)]), ImportOptions(DESTINO, MAPPING), settings, events)
    assert [r["status"] for r in arquivos(db)] == ["PENDENTE", "REJEITADO"]
    assert arquivos(db)[1]["motivo"] == "Linha duplicada no CSV (mesmo arquivo e mesma pasta)"


def test_missing_mapped_column_raises(tmp_path, project):
    db, settings, events = project
    csv_path = write_load_csv(tmp_path / "c.csv", [{"pasta": CNPJ, "arquivo": "x"}])
    with pytest.raises(CsvError, match="caminho_arquivo"):
        import_csv(db, csv_path, ImportOptions(DESTINO, MAPPING), settings, events)


def test_warns_about_lost_leading_zero(tmp_path, project):
    summary = simple_load(tmp_path, project, [("1234567000100", "a.pdf", b"1")])
    assert any("13 dígitos" in a for a in summary.avisos)
    assert suspicious_folder_keys(["1234567000100", "01234567000100", "abc"]) == ["1234567000100"]


def test_edit_values_rules_and_expiration(tmp_path, project):
    db, settings, events = project
    files = []
    for i in range(4):
        f = tmp_path / f"{i}.pdf"
        f.write_bytes(b"x")
        files.append(f)
    rows = [
        {"pasta": CNPJ, "caminho_arquivo": str(files[0]), "nome_arquivo": "a.pdf", "qualif": "1", "exp": "2030-12-31"},
        {"pasta": CNPJ, "caminho_arquivo": str(files[1]), "nome_arquivo": "b.pdf", "qualif": "0", "exp": ""},
        {"pasta": CNPJ, "caminho_arquivo": str(files[2]), "nome_arquivo": "c.pdf", "qualif": "0", "exp": "ontem"},
        {"pasta": CNPJ, "caminho_arquivo": str(files[3]), "nome_arquivo": "d.pdf", "qualif": "0", "exp": "31/12/2026"},
    ]
    edit = EditOptions(
        defaults={"documentTypeId": "Geral", "topicId": 1, "validationStartDate": "01/01/2027"},
        rules=[Rule("qualif", "1", "topicId", 2)],
    )
    mapping = Mapping(pasta="pasta", caminho="caminho_arquivo", nome="nome_arquivo", expiracao="exp")
    summary = import_csv(db, write_load_csv(tmp_path / "c.csv", rows), ImportOptions(DESTINO, mapping, edit), settings, events)
    assert summary.rule_hits == [1]
    result = arquivos(db)
    assert json.loads(result[0]["edicao_valores"]) == {
        "documentTypeId": "Geral",
        "topicId": 2,
        "validationStartDate": "01/01/2027",
        "expirationDate": "31/12/2030",
    }
    assert json.loads(result[1]["edicao_valores"])["topicId"] == 1
    assert result[2]["motivo"] == "Data de expiração inválida"
    assert result[3]["motivo"] == "Data de expiração anterior ao início de validade"
    assert db.one("SELECT editar_apos_publicar FROM carga")[0] == 1


def test_expiration_without_edit_warns(tmp_path, project):
    db, settings, events = project
    f = tmp_path / "a.pdf"
    f.write_bytes(b"1")
    rows = [{"pasta": CNPJ, "caminho_arquivo": str(f), "nome_arquivo": "a.pdf", "exp": "31/12/2030"}]
    mapping = Mapping(pasta="pasta", caminho="caminho_arquivo", nome="nome_arquivo", expiracao="exp")
    summary = import_csv(db, write_load_csv(tmp_path / "c.csv", rows), ImportOptions(DESTINO, mapping), settings, events)
    assert any("edição está desligada" in a for a in summary.avisos)


def test_conflict_with_previously_published_file(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v1")])
    db.execute("UPDATE arquivo SET status = 'ENVIADO', document_id = 900")
    summary = simple_load(tmp_path, project, [(CNPJ, "contrato.PDF", b"v2")], csv_name="carga2.csv")
    assert summary.conflitos == 1
    novo = arquivos(db)[1]
    assert novo["status"] == "PENDENTE"
    assert novo["conflita_com_id"] == arquivos(db)[0]["id"]
    assert novo["nome_publicado"] is None


def test_pending_file_of_previous_load_reserves_name_without_conflict(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v1")])
    summary = simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v2")], csv_name="carga2.csv")
    assert summary.conflitos == 0
    assert arquivos(db)[1]["nome_publicado"] == "Contrato (2).pdf"
