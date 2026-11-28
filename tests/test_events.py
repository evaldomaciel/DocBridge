import json

import pytest

from docbridge.events import EventLog, strip_query


def test_emit_writes_event_row(project):
    db, _, events = project
    events.execucao_id = 7
    events.emit("AVISO", "PASTA_NAO_ENCONTRADA", "Pasta 10 não encontrada", fornecedor_id=3, dados={"folder_id_anterior": 10})
    row = db.one("SELECT * FROM evento")
    assert row["nivel"] == "AVISO"
    assert row["tipo"] == "PASTA_NAO_ENCONTRADA"
    assert row["execucao_id"] == 7
    assert row["fornecedor_id"] == 3
    assert json.loads(row["dados"]) == {"folder_id_anterior": 10}


def test_emit_rejects_unknown_level(project):
    _, _, events = project
    with pytest.raises(ValueError):
        events.emit("DEBUG", "X", "y")


def test_log_file_receives_messages(tmp_path, project):
    db, _, _ = project
    log = EventLog(db, log_dir=tmp_path / "logs")
    log.emit("INFO", "PASTA_CRIADA", "Pasta criada")
    log.close()
    files = list((tmp_path / "logs").glob("carga-*.log"))
    assert len(files) == 1
    assert "PASTA_CRIADA Pasta criada" in files[0].read_text(encoding="utf-8")


def test_strip_query_removes_oauth_signature():
    url = "https://fluig.example.com/api/x?oauth_token=abc&oauth_signature=XYZ"
    assert strip_query(url) == "https://fluig.example.com/api/x"


def test_log_http_never_writes_query(tmp_path, project):
    db, _, _ = project
    log = EventLog(db, log_dir=tmp_path / "logs")
    log.log_http("POST", "https://fluig.example.com/api/x?oauth_signature=SEGREDO", 200)
    log.close()
    text = next((tmp_path / "logs").glob("carga-*.log")).read_text(encoding="utf-8")
    assert "SEGREDO" not in text
    assert "POST https://fluig.example.com/api/x 200" in text
