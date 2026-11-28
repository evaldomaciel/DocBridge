import pytest
import responses
from fakes import FakeFluig
from helpers import simple_load

from docbridge.engine import LoadEngine, RunOptions
from docbridge.fluig import FluigClient, FluigError
from docbridge.reports import estimate, estimate_draft
from docbridge.settings import Settings
from docbridge.rules import EditOptions

HOST = "https://fluig.example.com"
CNPJ = "01234567000100"
LIST_URL = f"{HOST}/content-management/api/v2/folders/1104/documents"


def test_listener_receives_each_event(project):
    _, _, events = project
    seen = []
    events.add_listener(lambda nivel, tipo, mensagem: seen.append((nivel, tipo, mensagem)))
    events.emit("INFO", "PASTA_CRIADA", "Pasta criada")
    assert seen == [("INFO", "PASTA_CRIADA", "Pasta criada")]


def test_removed_listener_is_not_called(project):
    _, _, events = project
    seen = []
    listener = lambda *args: seen.append(args)  # noqa: E731
    events.add_listener(listener)
    events.remove_listener(listener)
    events.remove_listener(listener)
    events.emit("INFO", "X", "y")
    assert seen == []


@responses.activate
def test_probe_folder_reads_only_first_page():
    responses.get(LIST_URL, json={"totalpages": 7, "totalrecords": "7", "currpage": 1, "invdata": [{"documentId": 1}]})
    assert FluigClient(HOST, "ck", "cs", "tk", "ts").probe_folder(1104) == 7
    assert len(responses.calls) == 1
    assert "pageSize=1" in responses.calls[0].request.url


@responses.activate
def test_probe_folder_error_is_raised():
    responses.get(LIST_URL, status=403, body="sem permissão")
    with pytest.raises(FluigError) as info:
        FluigClient(HOST, "ck", "cs", "tk", "ts").probe_folder(1104)
    assert info.value.status == 403


def test_estimate_can_simulate_with_and_without_edit(tmp_path, project):
    db, settings, _ = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"x")])
    assert estimate(db, summary.carga_id, settings, workers=1).requests == 3
    assert estimate(db, summary.carga_id, settings, workers=1, edit=True).requests == 4
    edited = simple_load(tmp_path, project, [(CNPJ, "b.pdf", b"y")], edit=EditOptions(defaults={"keyWord": "k"}), csv_name="c2.csv")
    assert estimate(db, edited.carga_id, settings, workers=1, edit=False).requests == 3


def test_estimate_draft_counts_edit_as_extra_request():
    s = Settings()
    without = estimate_draft(10, 2, 0, s, 1, edit=False)
    with_edit = estimate_draft(10, 2, 0, s, 1, edit=True)
    assert without == pytest.approx(14 * s.request_overhead_s)
    assert with_edit - without == pytest.approx(10 * s.request_overhead_s)
    assert estimate_draft(10, 2, 0, s, 2, edit=False) == pytest.approx(without / 2)


def test_stop_requested_before_run_is_honored_and_then_cleared(tmp_path, project):
    db, settings, events = project
    summary = simple_load(tmp_path, project, [(CNPJ, "a.pdf", b"1"), (CNPJ, "b.pdf", b"2")])
    engine = LoadEngine(db, FakeFluig(), events, settings, sleep=lambda s: None)
    engine.request_stop()
    first = engine.run(summary.carga_id, RunOptions(workers=1))
    assert (first.reason, first.processed) == ("PARADA", 0)
    second = engine.run(summary.carga_id, RunOptions(workers=1))
    assert (second.reason, second.processed) == ("CONCLUIDA", 2)
