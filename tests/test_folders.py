import json

import pytest
from fakes import FakeFluig
from helpers import DESTINO, simple_load

from docbridge.fluig import FluigError
from docbridge.folders import FolderError, FolderResolver

CNPJ = "01234567000100"


def setup(tmp_path, project):
    db, _, events = project
    simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1")])
    fornecedor_id = db.one("SELECT id FROM fornecedor")["id"]
    fake = FakeFluig()
    sleeps = []
    resolver = FolderResolver(db, fake, events, sleep=sleeps.append)
    return db, fake, resolver, fornecedor_id, sleeps


def fornecedor(db):
    return db.one("SELECT * FROM fornecedor")


def event_types(db):
    return [r["tipo"] for r in db.query("SELECT tipo FROM evento WHERE tipo LIKE 'PASTA%' ORDER BY id")]


def test_creates_folder_when_none_exists(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    folder_id = resolver.ensure(fid)
    assert fake.folders[folder_id] == (DESTINO, CNPJ)
    row = fornecedor(db)
    assert (row["folder_id"], row["status"]) == (folder_id, "CRIADA")
    assert row["pasta_conferida_em"] is not None
    assert event_types(db) == ["PASTA_CRIADA"]


def test_reuses_existing_folder_found_by_name(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    fake.folders[777] = (DESTINO, CNPJ)
    assert resolver.ensure(fid) == 777
    assert fake.count("create_folder") == 0
    assert event_types(db) == ["PASTA_REAPROVEITADA"]


def test_stored_folder_still_there(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    fake.folders[777] = (DESTINO, CNPJ)
    db.execute("UPDATE fornecedor SET folder_id = 777, status = 'CRIADA'")
    assert resolver.ensure(fid) == 777
    assert event_types(db) == []


def test_stored_folder_replaced_by_other_found_by_name(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    fake.folders[888] = (DESTINO, CNPJ)
    db.execute("UPDATE fornecedor SET folder_id = 777, status = 'CRIADA'")
    assert resolver.ensure(fid) == 888
    assert fornecedor(db)["folder_id"] == 888
    assert event_types(db) == ["PASTA_NAO_ENCONTRADA"]


def test_stored_folder_missing_creates_new_and_records_previous(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    db.execute("UPDATE fornecedor SET folder_id = 777, status = 'CRIADA'")
    folder_id = resolver.ensure(fid)
    assert folder_id != 777
    assert event_types(db) == ["PASTA_NAO_ENCONTRADA", "PASTA_CRIADA"]
    aviso = db.one("SELECT * FROM evento WHERE tipo = 'PASTA_NAO_ENCONTRADA'")
    assert aviso["nivel"] == "AVISO"
    assert "Pasta 777 definida anteriormente" in aviso["mensagem"]
    assert json.loads(aviso["dados"]) == {"folder_id_anterior": 777}


def test_two_exact_matches_is_an_error(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    fake.folders[1] = (DESTINO, CNPJ)
    fake.folders[2] = (99, CNPJ)
    with pytest.raises(FolderError):
        resolver.ensure(fid)
    assert fornecedor(db)["status"] == "FALHA"
    assert event_types(db) == ["PASTA_DUPLICADA"]


def test_partial_name_matches_are_ignored(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    fake.extra_hits[CNPJ] = [{"id": "55", "name": f"CNPJ {CNPJ}.pdf"}]
    folder_id = resolver.ensure(fid)
    assert folder_id != 55
    assert fake.count("create_folder") == 1


def test_search_happens_once_per_resolver(tmp_path, project):
    _, fake, resolver, fid, _ = setup(tmp_path, project)
    first = resolver.ensure(fid)
    assert resolver.ensure(fid) == first
    assert fake.count("search") == 1


def test_creating_status_rechecks_search_before_creating(tmp_path, project):
    db, fake, resolver, fid, sleeps = setup(tmp_path, project)
    db.execute("UPDATE fornecedor SET status = 'CRIANDO'")
    resolver.ensure(fid)
    assert fake.count("search") == 4
    assert sleeps == [10.0, 10.0, 10.0]
    assert fake.count("create_folder") == 1


def test_search_error_does_not_create(tmp_path, project):
    db, fake, resolver, fid, _ = setup(tmp_path, project)
    fake.fail["search"] = [FluigError(503, "fora", "busca")]
    with pytest.raises(FluigError):
        resolver.ensure(fid)
    assert fake.count("create_folder") == 0
    assert fornecedor(db)["folder_id"] is None
