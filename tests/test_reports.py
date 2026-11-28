import pytest
from fakes import FakeFluig
from helpers import simple_load

from docbridge.csvio import read_csv
from docbridge.engine import LoadEngine, RunOptions
from docbridge.reports import VINCULO_HEADERS, estimate, export_report, export_vinculo, reconcile

CNPJ = "01234567000100"


def sent_load(tmp_path, project, n=2):
    db, settings, events = project
    summary = simple_load(tmp_path, project, [(CNPJ, f"doc{i}.pdf", b"x" * (i + 1)) for i in range(n)])
    fake = FakeFluig()
    LoadEngine(db, fake, events, settings, sleep=lambda s: None).run(summary.carga_id, RunOptions(workers=1))
    return summary.carga_id, fake


def test_export_vinculo_with_extra_columns(tmp_path, project):
    db, _, _ = project
    carga_id, _ = sent_load(tmp_path, project)
    out = tmp_path / "vinculo.csv"
    assert export_vinculo(db, out, carga_id=carga_id, extra_columns=["caminho_arquivo"]) == 2
    data = read_csv(out)
    assert data.headers == VINCULO_HEADERS + ["caminho_arquivo"]
    assert data.rows[0]["pasta"] == CNPJ
    assert data.rows[0]["nome_publicado"] == "doc0.pdf"
    assert data.rows[0]["document_id"].isdigit()
    assert data.rows[0]["caminho_arquivo"].endswith("doc0.pdf")


def test_export_rejected_report(tmp_path, project):
    db, settings, _ = project
    settings.upload_limit_bytes = 1
    summary = simple_load(tmp_path, project, [(CNPJ, "grande.pdf", b"123")])
    out = tmp_path / "rejeitados.csv"
    assert export_report(db, summary.carga_id, "rejeitados", out) == 1
    row = read_csv(out).rows[0]
    assert row["linha"] == "2"
    assert row["motivo"].startswith("Arquivo acima do limite")


def test_export_renamed_report(tmp_path, project):
    db, _, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1"), (CNPJ, "A.pdf", b"2")])
    out = tmp_path / "renomeados.csv"
    assert export_report(db, summary.carga_id, "renomeados", out) == 1
    assert read_csv(out).rows[0]["nome_publicado"] == "A (2).pdf"


def test_unknown_report_kind(tmp_path, project):
    db, _, _ = project
    with pytest.raises(KeyError):
        export_report(db, 1, "outro", tmp_path / "x.csv")


def test_estimate_matches_spec_model(tmp_path, project):
    db, settings, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x" * 1000), ("98765432000199", "b.pdf", b"y" * 3000)])
    result = estimate(db, summary.carga_id, settings, workers=2)
    assert (result.files, result.bytes, result.folders_to_check, result.folders_to_create) == (2, 4000, 2, 2)
    assert result.requests == 2 + 2 + 2
    expected = 6 * settings.request_overhead_s + 4000 / settings.throughput_bytes_s
    assert result.sequential_s == pytest.approx(expected)
    assert result.parallel_s == pytest.approx(expected / 2)


def test_estimate_counts_edit_requests(tmp_path, project):
    from docbridge.rules import EditOptions

    db, settings, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")], edit=EditOptions(defaults={"keyWord": "k"}))
    assert estimate(db, summary.carga_id, settings, workers=1).requests == 1 + 1 + 1 + 1


def test_reconcile_finds_missing_extra_and_repeated(tmp_path, project):
    db, _, _ = project
    carga_id, fake = sent_load(tmp_path, project, n=2)
    sent = db.query("SELECT document_id FROM arquivo ORDER BY id")
    del fake.docs[sent[0]["document_id"]]
    folder_id = db.one("SELECT folder_id FROM fornecedor")["folder_id"]
    fake.docs[1] = {"documentId": 1, "version": 1000, "parentDocumentId": folder_id, "documentDescription": "doc1.pdf", "phisicalFile": "doc1.pdf"}
    result = reconcile(db, fake, carga_id=carga_id)
    tipos = sorted(d.tipo for d in result)
    assert tipos == ["FALTA_NO_FLUIG", "NOME_REPETIDO", "SOBRA_NO_FLUIG"]


def test_reconcile_clean(tmp_path, project):
    db, _, _ = project
    carga_id, fake = sent_load(tmp_path, project)
    assert reconcile(db, fake, carga_id=carga_id) == []
