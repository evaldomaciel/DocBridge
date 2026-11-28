from datetime import datetime, time

import pytest
from fakes import FakeFluig
from helpers import simple_load

from docbridge.engine import LoadEngine, RunOptions, carga_counts
from docbridge.fluig import FluigError

CNPJ = "01234567000100"


def engine_for(project, fake=None, now=datetime.now):
    db, settings, events = project
    fake = fake or FakeFluig()
    return LoadEngine(db, fake, events, settings, sleep=lambda s: None, now=now), fake


def files(n, chave=CNPJ):
    return [(chave, f"doc{i}.pdf", f"conteudo {i}".encode()) for i in range(n)]


def test_run_sends_everything_with_workers(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, files(5))
    engine, fake = engine_for(project)
    result = engine.run(summary.carga_id, RunOptions(workers=3))
    assert result.reason == "CONCLUIDA"
    assert result.processed == 5
    assert result.counts == {"ENVIADO": 5}
    assert len(fake.folders) == 1
    assert len(fake.docs) == 5
    execucao = db.one("SELECT * FROM execucao WHERE id = ?", (result.execucao_id,))
    assert execucao["finalizada_em"] is not None
    assert execucao["resultado"] == "CONCLUIDA"


def test_limit_for_pilot(tmp_path, project):
    summary = simple_load(tmp_path, project, files(5))
    engine, _ = engine_for(project)
    result = engine.run(summary.carga_id, RunOptions(workers=1, limit=2))
    assert result.counts == {"ENVIADO": 2, "PENDENTE": 3}


def test_only_one_folder_key(tmp_path, project):
    summary = simple_load(tmp_path, project, files(2) + files(2, chave="98765432000199"))
    engine, _ = engine_for(project)
    result = engine.run(summary.carga_id, RunOptions(workers=1, fornecedor_chave="98765432000199"))
    assert result.processed == 2
    assert result.counts == {"ENVIADO": 2, "PENDENTE": 2}


def test_orphan_sending_is_recovered_without_duplicate(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, files(1))
    engine, fake = engine_for(project)
    arquivo = db.one("SELECT * FROM arquivo")
    folder_id = engine.resolver.ensure(arquivo["fornecedor_id"])
    fake.upload_publish(folder_id, arquivo["nome_publicado"], arquivo["caminho_local"])
    db.execute("UPDATE arquivo SET status = 'ENVIANDO', tentativas = 1")

    fresh, _ = engine_for(project, fake)
    result = fresh.run(summary.carga_id, RunOptions(workers=1))
    assert result.counts == {"ENVIADO": 1}
    assert len(fake.docs) == 1
    assert fake.count("upload") == 1


def test_orphan_not_found_goes_back_to_pending_and_is_sent(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, files(1))
    engine, fake = engine_for(project)
    arquivo = db.one("SELECT * FROM arquivo")
    engine.resolver.ensure(arquivo["fornecedor_id"])
    db.execute("UPDATE arquivo SET status = 'ENVIANDO', tentativas = 1")
    fresh, _ = engine_for(project, fake)
    assert fresh.recover_orphans(summary.carga_id) == 0
    assert db.one("SELECT status FROM arquivo")["status"] == "PENDENTE"


def test_auth_error_stops_the_whole_run(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, files(3))
    engine, fake = engine_for(project)
    fake.fail["upload_before"] = [FluigError(401, "", "upload")]
    result = engine.run(summary.carga_id, RunOptions(workers=1))
    assert result.reason == "AUTENTICACAO"
    assert result.counts == {"FALHA": 1, "PENDENTE": 2}
    assert db.one("SELECT COUNT(*) FROM evento WHERE tipo = 'AUTENTICACAO' AND nivel = 'ERRO'")[0] == 1


def test_consecutive_failures_stop_the_run(tmp_path, project):
    _, settings, _ = project
    settings.consecutive_failure_limit = 2
    summary = simple_load(tmp_path, project, files(3))
    engine, fake = engine_for(project)
    fake.fail["upload_before"] = [FluigError(400, "ruim", "upload")] * 3
    result = engine.run(summary.carga_id, RunOptions(workers=1))
    assert result.reason == "FALHAS_SEGUIDAS"
    assert result.counts == {"REJEITADO": 2, "PENDENTE": 1}


def test_stop_time_is_respected(tmp_path, project):
    summary = simple_load(tmp_path, project, files(2))
    clock = iter([datetime(2026, 1, 1, 21, 0)] + [datetime(2026, 1, 1, 22, 30)] * 100)
    engine, _ = engine_for(project, now=lambda: next(clock))
    result = engine.run(summary.carga_id, RunOptions(workers=1, stop_at=time(22, 0)))
    assert result.reason == "HORARIO"
    assert result.processed == 0


def test_stop_requested_by_user(tmp_path, project):
    summary = simple_load(tmp_path, project, files(3))
    engine, _ = engine_for(project)
    result = engine.run(summary.carga_id, RunOptions(workers=1), on_progress=lambda counts: engine.request_stop())
    assert result.reason == "PARADA"
    assert result.processed == 1
    assert carga_counts(project[0], summary.carga_id) == {"ENVIADO": 1, "PENDENTE": 2}


def test_run_refuses_undecided_conflicts(tmp_path, project):
    db, _, _ = project
    simple_load(tmp_path, project, files(1))
    db.execute("UPDATE arquivo SET status = 'ENVIADO', document_id = 900")
    second = simple_load(tmp_path, project, files(1), csv_name="carga2.csv")
    engine, _ = engine_for(project)
    with pytest.raises(ValueError, match="conflitos"):
        engine.run(second.carga_id, RunOptions(workers=1))


def test_second_run_resumes_only_what_is_missing(tmp_path, project):
    summary = simple_load(tmp_path, project, files(4))
    engine, fake = engine_for(project)
    engine.run(summary.carga_id, RunOptions(workers=1, limit=2))
    again, _ = engine_for(project, fake)
    result = again.run(summary.carga_id, RunOptions(workers=2))
    assert result.processed == 2
    assert result.counts == {"ENVIADO": 4}
    assert fake.count("upload") == 4


def test_events_after_the_run_do_not_belong_to_it(tmp_path, project):
    """Avisos da próxima importação e decisões de conflito não podem aparecer no histórico da carga anterior."""
    from docbridge.history import carga_events

    db, _, events = project
    first = simple_load(tmp_path, project, files(2))
    engine, _ = engine_for(project)
    engine.run(first.carga_id, RunOptions(workers=1))
    assert events.execucao_id is None
    events.emit("INFO", "DEPOIS_DA_EXECUCAO", "evento de outra etapa")
    assert "DEPOIS_DA_EXECUCAO" not in {e["tipo"] for e in carga_events(db, first.carga_id)}
