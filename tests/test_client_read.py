import json
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
import responses

from docbridge.fluig import FluigClient, FluigError

HOST = "https://fluig.example.com"


def make_client(**kwargs):
    return FluigClient(HOST, "ck", "cs", "tk", "ts", **kwargs)


def query(request):
    return parse_qs(urlsplit(request.url).query)


@responses.activate
def test_create_folder_is_signed_in_query_string():
    responses.post(f"{HOST}/content-management/api/v2/folders/1104", json={"documentId": 1239})
    seen = []
    client = make_client(on_http=lambda m, u, s: seen.append((m, u, s)))
    assert client.create_folder(1104, "01234567000100")["documentId"] == 1239
    request = responses.calls[0].request
    q = query(request)
    assert q["oauth_consumer_key"] == ["ck"]
    assert q["oauth_token"] == ["tk"]
    assert q["oauth_signature_method"] == ["HMAC-SHA1"]
    assert "oauth_signature" in q
    assert json.loads(request.body) == {"alias": "01234567000100"}
    accept = request.headers["Accept"]
    # requests-oauthlib 2.x devolve os valores de cabeçalho como bytes
    assert (accept.decode() if isinstance(accept, bytes) else accept) == "application/json"
    assert seen[0][0] == "POST" and seen[0][2] == 200


@pytest.mark.parametrize(
    ("status", "kind"),
    [(401, "auth"), (400, "permanent"), (404, "permanent"), (408, "transient"), (429, "transient"), (500, "transient"), (503, "transient")],
)
@responses.activate
def test_error_kinds(status, kind):
    responses.post(f"{HOST}/content-management/api/v2/folders/1", status=status, body="erro")
    with pytest.raises(FluigError) as info:
        make_client().create_folder(1, "x")
    assert info.value.status == status
    assert info.value.kind == kind
    assert info.value.body == "erro"


@responses.activate
def test_network_error_is_transient():
    responses.post(f"{HOST}/content-management/api/v2/folders/1", body=requests.ConnectionError("sem rede"))
    with pytest.raises(FluigError) as info:
        make_client().create_folder(1, "x")
    assert info.value.status is None
    assert info.value.kind == "transient"


def search_response(total, docs, solr=True):
    items = [{"DOCUMENT": docs}] if docs else [{}]
    return {"content": {"totalHits": total, "offset": 2, "items": items, "solrAvailable": solr}, "message": {"message": "OK"}}


@responses.activate
def test_search_found_and_body():
    responses.post(f"{HOST}/api/public/2.0/search", json=search_response(1, [{"id": "1239", "name": "01234567000100"}]))
    hits = make_client().search("01234567000100")
    assert hits == [{"id": "1239", "name": "01234567000100"}]
    body = json.loads(responses.calls[0].request.body)
    assert body == {
        "searchType": "DOCUMENT",
        "pattern": "01234567000100",
        "startPeriod": None,
        "endPeriod": None,
        "period": None,
        "ordering": "NEWEST",
        "limit": "10",
        "offset": "0",
    }


@responses.activate
def test_search_not_found_handles_empty_object():
    responses.post(f"{HOST}/api/public/2.0/search", json=search_response(0, []))
    assert make_client().search("x") == []


@responses.activate
def test_search_paginates_by_offset():
    def callback(request):
        offset = json.loads(request.body)["offset"]
        if offset == "0":
            docs = [{"id": str(i), "name": f"n{i}"} for i in range(10)]
        else:
            docs = [{"id": "10", "name": "n10"}, {"id": "11", "name": "n11"}]
        return 200, {}, json.dumps(search_response(12, docs))

    responses.add_callback(responses.POST, f"{HOST}/api/public/2.0/search", callback=callback, content_type="application/json")
    hits = make_client().search("n")
    assert len(hits) == 12
    assert len(responses.calls) == 2


@responses.activate
def test_search_with_solr_unavailable_is_an_error():
    responses.post(f"{HOST}/api/public/2.0/search", json=search_response(0, [], solr=False))
    with pytest.raises(FluigError) as info:
        make_client().search("x")
    assert info.value.kind == "transient"


@responses.activate
def test_list_folder_documents_paginates():
    def callback(request):
        page = int(query(request)["page"][0])
        assert query(request)["pageSize"] == ["1000"]
        assert query(request)["order"] == ["documentId"]
        return 200, {}, json.dumps({"totalpages": 2, "totalrecords": "2", "currpage": page, "invdata": [{"documentId": page}]})

    responses.add_callback(
        responses.GET, f"{HOST}/content-management/api/v2/folders/1239/documents", callback=callback, content_type="application/json"
    )
    docs = make_client().list_folder_documents(1239)
    assert [d["documentId"] for d in docs] == [1, 2]


@responses.activate
def test_list_topics_and_document_types():
    responses.get(
        f"{HOST}/ecm/api/rest/ecm/topic/list",
        json={"invdata": [{"topicPK": {"companyId": 1, "topicId": 2}, "description": "Qualificação de Fornecedor"}], "totalpages": 1, "currpage": 0},
    )

    def types_callback(request):
        page = int(query(request)["page"][0])
        assert query(request)["rows"] == ["100"]
        item = {"documentTypePK": {"companyId": 1, "typeId": "Geral" if page == 1 else "Financeiro"}, "description": "x"}
        return 200, {}, json.dumps({"totalpages": 2, "invdata": [item]})

    responses.add_callback(
        responses.GET,
        f"{HOST}/ecm/api/rest/ecm/crud/list/dm.business.DocumentTypeBI",
        callback=types_callback,
        content_type="application/json",
    )
    client = make_client()
    assert client.list_topics() == [(2, "Qualificação de Fornecedor")]
    assert client.list_document_types() == [("Geral", "x"), ("Financeiro", "x")]


@responses.activate
def test_check_connection_reports_clock_skew():
    responses.get(
        f"{HOST}/ecm/api/rest/ecm/topic/list",
        json={"invdata": [], "totalpages": 1},
        headers={"Date": "Mon, 01 Jan 2024 00:00:00 GMT"},
    )
    responses.get(f"{HOST}/ecm/api/rest/ecm/crud/list/dm.business.DocumentTypeBI", json={"invdata": [], "totalpages": 1})
    report = make_client().check_connection()
    assert report.clock_skew_s is not None and report.clock_skew_s < -3600
    assert (report.document_types, report.topics) == (0, 0)
