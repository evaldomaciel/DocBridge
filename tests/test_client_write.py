import json

import pytest
import responses

from docbridge.fluig import FluigClient, FluigError

HOST = "https://fluig.example.com"


def make_client():
    return FluigClient(HOST, "ck", "cs", "tk", "ts")


@responses.activate
def test_upload_publish_encodes_name_and_streams_multipart(tmp_path):
    path = tmp_path / "0000000001$Alteração 2.pdf"
    path.write_bytes(b"%PDF-1.4 conteudo")
    url = f"{HOST}/content-management/api/v2/documents/upload/Altera%C3%A7%C3%A3o%202.pdf/1239/publish"
    responses.post(url, json={"documentId": 1241, "version": 1000, "crc": 2762158315})
    result = make_client().upload_publish(1239, "Alteração 2.pdf", path)
    assert result["documentId"] == 1241
    request = responses.calls[0].request
    content_type = request.headers["Content-Type"]
    # requests-oauthlib 2.x devolve os valores de cabeçalho como bytes
    if isinstance(content_type, bytes):
        content_type = content_type.decode()
    assert content_type.startswith("multipart/form-data; boundary=")
    assert "oauth_signature=" in request.url


def test_upload_publish_missing_file_raises_oserror(tmp_path):
    with pytest.raises(FileNotFoundError):
        make_client().upload_publish(1, "x.pdf", tmp_path / "nao-existe.pdf")


@responses.activate
def test_edit_document_posts_json():
    responses.post(
        f"{HOST}/ecm/api/rest/ecm/documentPublisher/editDocument",
        json={"documentId": "1240", "version": "1000", "msgId": "Document Edited:teste.pdf"},
    )
    payload = {"companyId": 1, "documentId": 1240}
    assert make_client().edit_document(payload)["msgId"] == "Document Edited:teste.pdf"
    assert json.loads(responses.calls[0].request.body) == payload


@responses.activate
def test_delete_document_ok_with_empty_body():
    responses.delete(f"{HOST}/content-management/api/v2/documents/1241", status=204)
    assert make_client().delete_document(1241) is None


@pytest.mark.parametrize("status", [404, 500])
@responses.activate
def test_delete_document_errors(status):
    responses.delete(f"{HOST}/content-management/api/v2/documents/1241", status=status, body="{Documento com id {0} não foi encontrado.}")
    with pytest.raises(FluigError) as info:
        make_client().delete_document(1241)
    assert info.value.status == status
    assert "não foi encontrado" in info.value.body
