"""Corpo mínimo do editDocument (spec P28): 7 campos obrigatórios + inheritSecurity + campos preenchidos."""
from __future__ import annotations

INF_GERAL_TEXT_FIELDS = ("additionalComments", "versionDescription", "keyWord", "validationStartDate")


def build_edit_payload(upload: dict, values: dict, company_id: int = 1) -> dict:
    document_id = int(upload["documentId"])
    description = upload.get("documentDescription") or upload.get("physicalFileName") or upload.get("phisicalFile")
    payload: dict = {
        "companyId": int(upload.get("companyId") or company_id),
        "documentId": document_id,
        "version": int(upload.get("version") or 1000),
        "parentDocumentId": int(upload["parentDocumentId"]),
        "documentDescription": description,
        "documentType": str(upload.get("documentType") or "2"),
        "principalFileName": upload.get("phisicalFile") or upload.get("physicalFileName") or description,
        "inheritSecurity": True,
    }
    inf: dict = {"documentId": document_id}
    if "documentTypeId" in values:
        payload["documentTypeId"] = values["documentTypeId"]
        inf["documentTypeId"] = values["documentTypeId"]
    for key in INF_GERAL_TEXT_FIELDS:
        if key in values:
            inf[key] = values[key]
    if "topicId" in values:
        inf["topicId"] = int(values["topicId"])
    if "expirationDate" in values:
        inf["expires"] = True
        inf["expirationDate"] = values["expirationDate"]
    payload["infGeralVO"] = inf
    return payload


def edit_succeeded(response: dict, document_id: int) -> bool:
    return str(response.get("msgId", "")).startswith("Document Edited") and str(response.get("documentId")) == str(document_id)
