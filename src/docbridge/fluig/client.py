"""Cliente HTTP do Fluig: só os endpoints do apêndice da especificação. OAuth 1.0 na query string."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import requests
from oauthlib.oauth1 import SIGNATURE_HMAC, SIGNATURE_TYPE_QUERY
from requests_oauthlib import OAuth1
from requests_toolbelt.multipart.encoder import MultipartEncoder

HttpHook = Callable[[str, str, "int | None"], None]


class FluigError(Exception):
    def __init__(self, status: int | None, body: str, context: str = "") -> None:
        self.status = status
        self.body = body
        self.context = context
        detail = f"HTTP {status}" if status is not None else body
        super().__init__(f"{context}: {detail}" if context else detail)

    @property
    def kind(self) -> str:
        if self.status == 401:
            return "auth"
        if self.status is None or self.status in (408, 429) or self.status >= 500:
            return "transient"
        return "permanent"


@dataclass
class ConnectionReport:
    clock_skew_s: float | None
    document_types: int
    topics: int


class FluigClient:
    def __init__(
        self,
        host: str,
        consumer_key: str,
        consumer_secret: str,
        token: str,
        token_secret: str,
        *,
        timeout: tuple[float, float] = (10, 300),
        session: requests.Session | None = None,
        on_http: HttpHook | None = None,
    ) -> None:
        self.base = host.rstrip("/")
        self.timeout = timeout
        self.on_http = on_http
        self.session = session or requests.Session()
        self.session.auth = OAuth1(
            consumer_key,
            consumer_secret,
            token,
            token_secret,
            signature_method=SIGNATURE_HMAC,
            signature_type=SIGNATURE_TYPE_QUERY,
        )
        self.session.headers["Accept"] = "application/json"

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        url = self.base + path
        try:
            response = self.session.request(method, url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            if self.on_http:
                self.on_http(method, url, None)
            raise FluigError(None, str(exc), f"{method} {path}") from exc
        if self.on_http:
            self.on_http(method, url, response.status_code)
        if response.status_code >= 400:
            raise FluigError(response.status_code, response.text[:2000], f"{method} {path}")
        return response

    def create_folder(self, parent_id: int, alias: str) -> dict:
        return self._request("POST", f"/content-management/api/v2/folders/{parent_id}", json={"alias": alias}).json()

    def search(self, pattern: str, limit: int = 10) -> list[dict]:
        hits: list[dict] = []
        offset = 0
        while True:
            body = {
                "searchType": "DOCUMENT",
                "pattern": pattern,
                "startPeriod": None,
                "endPeriod": None,
                "period": None,
                "ordering": "NEWEST",
                "limit": str(limit),
                "offset": str(offset),
            }
            content = self._request("POST", "/api/public/2.0/search", json=body).json().get("content") or {}
            if content.get("solrAvailable") is False:
                raise FluigError(None, "solrAvailable=false", "POST /api/public/2.0/search")
            page: list[dict] = []
            for item in content.get("items") or []:
                page.extend(item.get("DOCUMENT") or [])
            hits.extend(page)
            offset += limit
            if not page or offset >= int(content.get("totalHits") or 0):
                return hits

    def list_folder_documents(self, folder_id: int, page_size: int = 1000) -> list[dict]:
        documents: list[dict] = []
        page = 1
        while True:
            data = self._request(
                "GET",
                f"/content-management/api/v2/folders/{folder_id}/documents",
                params={"order": "documentId", "page": page, "pageSize": page_size},
            ).json()
            documents.extend(data.get("invdata") or [])
            if page >= int(data.get("totalpages") or 0):
                return documents
            page += 1

    def probe_folder(self, folder_id: int) -> int:
        """Confirma o acesso à pasta lendo só a primeira página (1 item). Devolve o total de documentos."""
        data = self._request(
            "GET",
            f"/content-management/api/v2/folders/{folder_id}/documents",
            params={"order": "documentId", "page": 1, "pageSize": 1},
        ).json()
        return int(data.get("totalrecords") or 0)

    def _topics_response(self) -> requests.Response:
        return self._request("GET", "/ecm/api/rest/ecm/topic/list")

    def list_topics(self) -> list[tuple[int, str]]:
        data = self._topics_response().json()
        return [(int(t["topicPK"]["topicId"]), t["description"]) for t in data.get("invdata") or []]

    def list_document_types(self, rows: int = 100) -> list[tuple[str, str]]:
        types: list[tuple[str, str]] = []
        page = 1
        while True:
            data = self._request(
                "GET",
                "/ecm/api/rest/ecm/crud/list/dm.business.DocumentTypeBI",
                params={"offset": 0, "_search": "false", "rows": rows, "page": page, "sidx": "", "sord": "asc"},
            ).json()
            types.extend((t["documentTypePK"]["typeId"], t["description"]) for t in data.get("invdata") or [])
            if page >= int(data.get("totalpages") or 1):
                return types
            page += 1

    def check_connection(self) -> ConnectionReport:
        response = self._topics_response()
        topics = response.json().get("invdata") or []
        skew = None
        if response.headers.get("Date"):
            server = parsedate_to_datetime(response.headers["Date"])
            skew = (server - datetime.now(timezone.utc)).total_seconds()
        return ConnectionReport(clock_skew_s=skew, document_types=len(self.list_document_types()), topics=len(topics))

    def upload_publish(self, folder_id: int, file_name: str, path: str | Path) -> dict:
        with open(path, "rb") as handle:
            encoder = MultipartEncoder(fields={"file": (file_name, handle, "application/octet-stream")})
            response = self._request(
                "POST",
                f"/content-management/api/v2/documents/upload/{quote(file_name, safe='')}/{folder_id}/publish",
                data=encoder,
                headers={"Content-Type": encoder.content_type},
            )
        return response.json()

    def edit_document(self, payload: dict) -> dict:
        return self._request("POST", "/ecm/api/rest/ecm/documentPublisher/editDocument", json=payload).json()

    def delete_document(self, document_id: int) -> None:
        self._request("DELETE", f"/content-management/api/v2/documents/{document_id}")
