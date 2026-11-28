import json

import pytest
from fakes import FakeFluig
from helpers import simple_load

from docbridge.conflicts import decide_all
from docbridge.engine import AuthError, LoadEngine
from docbridge.fluig import FluigError
from docbridge.rules import EditOptions, Rule

CNPJ = "01234567000100"


def engine_for(project, fake=None):
    db, settings, events = project
    fake = fake or FakeFluig()
    return LoadEngine(db, fake, events, settings, sleep=lambda s: None), fake


def first_file(db, carga_id=None):
    if carga_id is None:
        return db.one("SELECT * FROM arquivo ORDER BY id")
    return db.one("SELECT * FROM arquivo WHERE carga_id = ? ORDER BY id", (carga_id,))


def reload(db, arquivo_id):
    return db.one("SELECT * FROM arquivo WHERE id = ?", (arquivo_id,))


def test_upload_without_edit(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"conteudo")])
    engine, fake = engine_for(project)
    arquivo = first_file(db)
    assert engine.process_file(arquivo["id"]) == "ENVIADO"
    row = reload(db, arquivo["id"])
    assert row["document_id"] in fake.docs
    assert row["versao"] == 1000
    assert row["crc_fluig"] == fake.docs[row["document_id"]]["crc"]
    assert row["tentativas"] == 1
    assert json.loads(row["upload_resposta"])["documentId"] == row["document_id"]
    assert fake.count("edit") == 0


def test_upload_with_edit(tmp_path, project):
    db, _, _ = project
    edit = EditOptions(defaults={"documentTypeId": "Geral", "topicId": 1}, rules=[])
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"x")], edit=edit)
    engine, fake = engine_for(project)
    arquivo = first_file(db)
    assert engine.process_file(arquivo["id"]) == "ENVIADO"
    payload = next(call[1] for call in fake.calls if call[0] == "edit")
    assert payload["documentTypeId"] == "Geral"
    assert payload["infGeralVO"]["topicId"] == 1
    assert reload(db, arquivo["id"])["editado_em"] is not None


def test_edit_failure_keeps_pending_and_retries_only_the_edit(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")], edit=EditOptions(defaults={"keyWord": "k"}))
    engine, fake = engine_for(project)
    fake.fail["edit"] = [FluigError(503, "fora", "edit")] * 3
    arquivo = first_file(db)
    assert engine.process_file(arquivo["id"]) == "EDICAO_PENDENTE"
    assert reload(db, arquivo["id"])["erro"].startswith("Edição")
    assert engine.process_file(arquivo["id"]) == "ENVIADO"
    assert fake.count("upload") == 1


def test_unexpected_edit_response_keeps_pending(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")], edit=EditOptions(defaults={"keyWord": "k"}))
    engine, fake = engine_for(project)
    fake.edit_response = {"msgId": "Erro"}
    assert engine.process_file(first_file(db)["id"]) == "EDICAO_PENDENTE"


def test_timeout_after_server_stored_does_not_duplicate(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")])
    engine, fake = engine_for(project)
    fake.fail["upload_after"] = [FluigError(None, "timeout", "upload")]
    assert engine.process_file(first_file(db)["id"]) == "ENVIADO"
    assert len(fake.docs) == 1
    assert fake.count("upload") == 1


def test_transient_error_before_storing_retries_upload(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")])
    engine, fake = engine_for(project)
    fake.fail["upload_before"] = [FluigError(503, "fora", "upload")]
    assert engine.process_file(first_file(db)["id"]) == "ENVIADO"
    assert len(fake.docs) == 1
    assert fake.count("upload") == 2


def test_transient_errors_exhaust_retries(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")])
    engine, fake = engine_for(project)
    fake.fail["upload_before"] = [FluigError(503, "fora", "upload")] * 3
    arquivo = first_file(db)
    assert engine.process_file(arquivo["id"]) == "FALHA"
    assert reload(db, arquivo["id"])["http_status"] == 503


def test_permanent_error_rejects(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")])
    engine, fake = engine_for(project)
    fake.fail["upload_before"] = [FluigError(400, "ruim", "upload")]
    arquivo = first_file(db)
    assert engine.process_file(arquivo["id"]) == "REJEITADO"
    assert reload(db, arquivo["id"])["motivo"] == "Recusado pelo Fluig (HTTP 400)"


def test_auth_error_raises(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")])
    engine, fake = engine_for(project)
    fake.fail["upload_before"] = [FluigError(401, "", "upload")]
    with pytest.raises(AuthError):
        engine.process_file(first_file(db)["id"])


def test_file_removed_after_import_is_rejected(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")])
    arquivo = first_file(db)
    from pathlib import Path

    Path(arquivo["caminho_local"]).unlink()
    engine, _ = engine_for(project)
    assert engine.process_file(arquivo["id"]) == "REJEITADO"
    assert reload(db, arquivo["id"])["motivo"] == "Documento não encontrado"


def substitution_setup(tmp_path, project):
    db, _, events = project
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v1")])
    engine, fake = engine_for(project)
    old = first_file(db)
    engine.process_file(old["id"])
    second = simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v2")], csv_name="carga2.csv")
    decide_all(db, events, second.carga_id, "SUBSTITUIR")
    new = first_file(db, second.carga_id)
    return db, engine, fake, reload(db, old["id"]), new


def test_substitution_removes_old_document(tmp_path, project):
    db, engine, fake, old, new = substitution_setup(tmp_path, project)
    assert engine.process_file(new["id"]) == "ENVIADO"
    assert reload(db, old["id"])["status"] == "SUBSTITUIDO"
    assert reload(db, old["id"])["removido_em"] is not None
    assert old["document_id"] not in fake.docs
    assert reload(db, new["id"])["document_id"] in fake.docs
    assert db.one("SELECT COUNT(*) FROM evento WHERE tipo = 'DOCUMENTO_REMOVIDO'")[0] == 1


def test_substitution_delete_500_is_not_retried(tmp_path, project):
    db, engine, fake, old, new = substitution_setup(tmp_path, project)
    fake.fail["delete"] = [FluigError(500, "{... related to the Workflow Process ...}", "DELETE")]
    assert engine.process_file(new["id"]) == "ENVIADO"
    assert reload(db, old["id"])["status"] == "REMOCAO_FALHOU"
    assert "Workflow" in reload(db, old["id"])["erro"]
    assert fake.count("delete") == 1


def test_substitution_delete_404_counts_as_removed(tmp_path, project):
    db, engine, fake, old, new = substitution_setup(tmp_path, project)
    del fake.docs[old["document_id"]]
    engine.process_file(new["id"])
    assert reload(db, old["id"])["status"] == "SUBSTITUIDO"
    assert db.one("SELECT nivel FROM evento WHERE tipo = 'DOCUMENTO_JA_REMOVIDO'")["nivel"] == "AVISO"


def test_substitution_waits_for_edit_before_removing(tmp_path, project):
    db, _, events = project
    edit = EditOptions(defaults={"keyWord": "k"})
    simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v1")], edit=edit)
    engine, fake = engine_for(project)
    old = first_file(db)
    engine.process_file(old["id"])
    second = simple_load(tmp_path, project, [(CNPJ, "Contrato.pdf", b"v2")], edit=edit, csv_name="carga2.csv")
    decide_all(db, events, second.carga_id, "SUBSTITUIR")
    new = first_file(db, second.carga_id)
    fake.fail["edit"] = [FluigError(503, "fora", "edit")] * 3
    assert engine.process_file(new["id"]) == "EDICAO_PENDENTE"
    assert fake.count("delete") == 0
    assert engine.process_file(new["id"]) == "ENVIADO"
    assert reload(db, old["id"])["status"] == "SUBSTITUIDO"
