import pytest
from fakes import FakeFluig
from helpers import simple_load

from docbridge.engine import LoadEngine, RunOptions
from docbridge.history import (
    carga_events,
    carga_rows,
    csv_columns,
    discard_carga,
    execution_summary,
    fornecedor_keys,
    is_network_path,
    list_cargas,
    write_execution_summary,
)
from docbridge.progress import ProgressTracker, fmt_bytes, fmt_duration

CNPJ = "01234567000100"
OUTRO = "98765432000199"


def run_load(project, carga_id, **options):
    db, settings, events = project
    engine = LoadEngine(db, FakeFluig(), events, settings, sleep=lambda s: None)
    return engine.run(carga_id, RunOptions(workers=1, **options))


def test_list_cargas_reports_counts_and_state(tmp_path, project):
    db, _, _ = project
    first = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1"), (CNPJ, "b.pdf", b"2")])
    (tmp_path / "x").mkdir()
    second = simple_load(tmp_path / "x", project, [(OUTRO, "c.pdf", b"3")], csv_name="incremental.csv")
    run_load(project, first.carga_id)
    cargas = list_cargas(db)
    assert [c.id for c in cargas] == [second.carga_id, first.carga_id]
    assert cargas[0].estado == "Importada"
    assert cargas[0].nome == "incremental.csv"
    assert (cargas[1].estado, cargas[1].enviados, cargas[1].pendentes) == ("Concluída", 2, 0)


def test_carga_events_only_from_that_carga(tmp_path, project):
    db, _, _ = project
    first = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1"), (CNPJ, "A.PDF", b"2")])
    (tmp_path / "x").mkdir()
    second = simple_load(tmp_path / "x", project, [(OUTRO, "c.pdf", b"3")], csv_name="c2.csv")
    run_load(project, second.carga_id)
    assert {e["tipo"] for e in carga_events(db, first.carga_id)} == {"ARQUIVO_RENOMEADO"}
    assert "PASTA_CRIADA" in {e["tipo"] for e in carga_events(db, second.carga_id)}
    assert carga_events(db, first.carga_id, nivel="ERRO") == []


def test_discard_carga_removes_rows_and_new_folders(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1"), (CNPJ, "A.PDF", b"2")])
    discard_carga(db, summary.carga_id)
    assert db.one("SELECT COUNT(*) FROM carga")[0] == 0
    assert db.one("SELECT COUNT(*) FROM arquivo")[0] == 0
    assert db.one("SELECT COUNT(*) FROM fornecedor")[0] == 0
    assert db.one("SELECT COUNT(*) FROM evento WHERE arquivo_id IS NOT NULL")[0] == 0


def test_discard_carga_refuses_after_execution(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1")])
    run_load(project, summary.carga_id)
    with pytest.raises(ValueError, match="execução"):
        discard_carga(db, summary.carga_id)


def test_fornecedor_keys_and_csv_columns(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(OUTRO, "a.pdf", b"1"), (CNPJ, "b.pdf", b"2")])
    assert fornecedor_keys(db, summary.carga_id) == [CNPJ, OUTRO]
    assert csv_columns(db, summary.carga_id) == ["pasta", "caminho_arquivo", "nome_arquivo"]
    assert [r["nome_original"] for r in carga_rows(db, summary.carga_id)] == ["a.pdf", "b.pdf"]


def test_is_network_path():
    assert is_network_path(r"\\servidor-origem\dados\projeto.db")
    assert is_network_path("//servidor-origem/dados/projeto.db")
    assert not is_network_path(r"C:\Projetos\projeto.db")
    assert not is_network_path("/home/usuario/projeto.db")


def test_execution_summary_file(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1" * 2048)])
    result = run_load(project, summary.carga_id)
    text = execution_summary(db, result.execucao_id)
    assert f"resumo da execução {result.execucao_id}" in text
    assert "Enviados nesta execução: 1" in text
    assert "Resultado: CONCLUIDA" in text
    path = write_execution_summary(db, result.execucao_id, tmp_path / "relatorios")
    assert path.name == f"resumo-{result.execucao_id}.txt"
    assert path.read_text(encoding="utf-8") == text


def test_progress_tracker_rate_and_eta(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, f"d{i}.pdf", b"x" * 100) for i in range(4)])
    clock = iter([0.0, 60.0])
    tracker = ProgressTracker(db, summary.carga_id, clock=lambda: next(clock))
    start = tracker.snapshot()
    assert (start.total, start.done, start.pending, start.files_per_min, start.eta_s) == (4, 0, 4, None, None)
    run_load(project, summary.carga_id, limit=2)
    later = tracker.snapshot()
    assert (later.done, later.bytes_done, later.percent) == (2, 200, 50)
    assert later.files_per_min == pytest.approx(2.0)
    assert later.eta_s == pytest.approx(60.0)


def test_formatters():
    assert fmt_duration(None) == "—"
    assert fmt_duration(42) == "42 s"
    assert fmt_duration(125) == "2 min 05 s"
    assert fmt_duration(3 * 3600 + 7 * 60) == "3 h 07 min"
    assert fmt_bytes(512) == "512 B"
    assert fmt_bytes(1536) == "1.5 KB"
    assert fmt_bytes(28.5 * 1024**3) == "28.5 GB"


def test_fmt_datetime_is_brazilian():
    from docbridge.progress import fmt_datetime

    assert fmt_datetime("2026-11-28T11:30:26") == "28/11/2026 11:30:26"
    assert fmt_datetime("2026-11-28T11:30:26.123456+00:00") == "28/11/2026 11:30:26"
    assert fmt_datetime(None) == "—"
    assert fmt_datetime("não é data") == "não é data"
