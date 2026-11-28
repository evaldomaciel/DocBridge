import pytest
from helpers import simple_load

from docbridge.conflicts import ConflictError, decide_all, decide_conflicts, pending_conflicts

CNPJ = "01234567000100"


def setup_conflict(tmp_path, project, n=1):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v1")])
    db.execute("UPDATE arquivo SET status = 'ENVIADO', document_id = 900, enviado_em = '2026-11-27T10:00:00'")
    summary = simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v2")] * n, csv_name="carga2.csv")
    return summary.carga_id


def test_pending_conflicts_lists_existing_document(tmp_path, project):
    db, _, _ = project
    carga = setup_conflict(tmp_path, project)
    rows = pending_conflicts(db, carga)
    assert len(rows) == 1
    assert rows[0]["nome_existente"] == "Contrato.pdf"
    assert rows[0]["document_id_existente"] == 900
    assert rows[0]["chave"] == CNPJ


def test_substituir_keeps_name_and_points_to_old(tmp_path, project):
    db, _, events = project
    carga = setup_conflict(tmp_path, project)
    novo = pending_conflicts(db, carga)[0]
    decide_conflicts(db, events, carga, {novo["id"]: "SUBSTITUIR"})
    row = db.one("SELECT * FROM arquivo WHERE id = ?", (novo["id"],))
    assert row["acao_conflito"] == "SUBSTITUIR"
    assert row["substitui_id"] == novo["conflita_com_id"]
    assert row["nome_publicado"] == "Contrato.pdf"
    assert pending_conflicts(db, carga) == []
    assert db.one("SELECT COUNT(*) FROM evento WHERE tipo = 'CONFLITO_DECIDIDO'")[0] == 1


def test_acrescentar_adds_suffix(tmp_path, project):
    db, _, events = project
    carga = setup_conflict(tmp_path, project)
    assert decide_all(db, events, carga, "ACRESCENTAR") == 1
    row = db.one("SELECT * FROM arquivo WHERE carga_id = ?", (carga,))
    assert row["acao_conflito"] == "ACRESCENTAR"
    assert row["substitui_id"] is None
    assert row["nome_publicado"] == "Contrato (2).pdf"


def test_invalid_action_is_rejected(tmp_path, project):
    db, _, events = project
    carga = setup_conflict(tmp_path, project)
    with pytest.raises(ConflictError):
        decide_all(db, events, carga, "IGNORAR")


def test_two_files_cannot_replace_the_same_document(tmp_path, project):
    db, _, events = project
    carga = setup_conflict(tmp_path, project, n=2)
    with pytest.raises(ConflictError, match="mesmo documento"):
        decide_all(db, events, carga, "SUBSTITUIR")


def test_file_without_conflict_cannot_be_decided(tmp_path, project):
    db, _, events = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1")])
    arquivo_id = db.one("SELECT id FROM arquivo")["id"]
    with pytest.raises(ConflictError):
        decide_conflicts(db, events, summary.carga_id, {arquivo_id: "ACRESCENTAR"})
