from docbridge.fluig.edit import build_edit_payload, edit_succeeded

UPLOAD = {
    "companyId": 1,
    "documentId": 1240,
    "version": 1000,
    "parentDocumentId": 1239,
    "documentDescription": "teste.pdf",
    "phisicalFile": "teste.pdf",
    "documentType": "2",
    "publicDocument": False,
}

REQUIRED = {"companyId", "documentId", "version", "parentDocumentId", "documentDescription", "documentType", "principalFileName"}


def test_minimal_payload_has_required_fields_and_inherits_security():
    payload = build_edit_payload(UPLOAD, {})
    assert REQUIRED <= payload.keys()
    assert payload["inheritSecurity"] is True
    assert payload["principalFileName"] == "teste.pdf"
    assert payload["infGeralVO"] == {"documentId": 1240}
    assert "documentTypeId" not in payload


def test_full_payload():
    values = {
        "documentTypeId": "Financeiro",
        "topicId": "2",
        "additionalComments": "Carga histórica",
        "versionDescription": "Carga inicial",
        "keyWord": "fornecedor",
        "validationStartDate": "27/11/2026",
        "expirationDate": "27/11/2030",
    }
    payload = build_edit_payload(UPLOAD, values)
    assert payload["documentTypeId"] == "Financeiro"
    assert payload["infGeralVO"] == {
        "documentId": 1240,
        "documentTypeId": "Financeiro",
        "additionalComments": "Carga histórica",
        "versionDescription": "Carga inicial",
        "keyWord": "fornecedor",
        "validationStartDate": "27/11/2026",
        "topicId": 2,
        "expires": True,
        "expirationDate": "27/11/2030",
    }


def test_never_sends_security_or_visibility_fields():
    payload = build_edit_payload(UPLOAD, {"documentTypeId": "Geral"})
    forbidden = {"securityPermissionVOs", "securityRestrictionVOs", "publicDocument", "privateDocument"}
    assert not forbidden & payload.keys()
    assert not forbidden & payload["infGeralVO"].keys()


def test_payload_from_listing_item_uses_defaults():
    item = {"documentId": 1240, "version": 1000, "parentDocumentId": 1239, "documentDescription": "a.pdf", "physicalFileName": "a.pdf"}
    payload = build_edit_payload(item, {}, company_id=7)
    assert payload["companyId"] == 7
    assert payload["documentType"] == "2"
    assert payload["principalFileName"] == "a.pdf"


def test_edit_succeeded():
    assert edit_succeeded({"documentId": "1240", "version": "1000", "msgId": "Document Edited:teste.pdf"}, 1240)
    assert not edit_succeeded({"documentId": "9", "msgId": "Document Edited:x"}, 1240)
    assert not edit_succeeded({"documentId": "1240", "msgId": "Erro"}, 1240)
    assert not edit_succeeded({}, 1240)
