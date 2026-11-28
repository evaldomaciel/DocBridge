"""Credenciais OAuth: só em memória ou no cofre do sistema operacional, nunca na aplicação (RNF06)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import keyring
import keyring.errors

from docbridge.events import EventLog
from docbridge.fluig import FluigClient
from docbridge.settings import Settings

SERVICE = "DocBridge"


@dataclass(frozen=True, repr=False)
class Credentials:
    consumer_key: str
    consumer_secret: str
    token: str
    token_secret: str

    def __repr__(self) -> str:
        return "Credentials(****)"


def remember(project_id: str, creds: Credentials) -> None:
    keyring.set_password(SERVICE, project_id, json.dumps(asdict(creds)))


def recall(project_id: str) -> Credentials | None:
    raw = keyring.get_password(SERVICE, project_id)
    return Credentials(**json.loads(raw)) if raw else None


def forget(project_id: str) -> None:
    try:
        keyring.delete_password(SERVICE, project_id)
    except keyring.errors.PasswordDeleteError:
        pass


def make_client(settings: Settings, creds: Credentials, events: EventLog | None = None) -> FluigClient:
    return FluigClient(
        settings.host,
        creds.consumer_key,
        creds.consumer_secret,
        creds.token,
        creds.token_secret,
        on_http=events.log_http if events is not None else None,
    )
