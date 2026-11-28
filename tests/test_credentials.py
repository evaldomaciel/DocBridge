import keyring
import keyring.errors
import pytest
from keyring.backend import KeyringBackend

from docbridge.credentials import SERVICE, Credentials, forget, make_client, recall, remember
from docbridge.settings import Settings


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.store = {}

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def get_password(self, service, username):
        return self.store.get((service, username))

    def delete_password(self, service, username):
        if (service, username) not in self.store:
            raise keyring.errors.PasswordDeleteError(username)
        del self.store[(service, username)]


@pytest.fixture
def memory_keyring():
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


CREDS = Credentials("ck", "segredo-consumer", "tk", "segredo-token")


def test_repr_hides_secrets():
    text = repr(CREDS)
    assert "segredo" not in text
    assert "ck" not in text


def test_remember_recall_forget(memory_keyring):
    remember("projeto-1", CREDS)
    assert ("DocBridge", "projeto-1") in memory_keyring.store
    assert SERVICE == "DocBridge"
    assert recall("projeto-1") == CREDS
    forget("projeto-1")
    assert recall("projeto-1") is None
    forget("projeto-1")


def test_recall_unknown_project(memory_keyring):
    assert recall("nao-existe") is None


def test_make_client_uses_settings_host():
    settings = Settings(host="https://fluig.example.com/")
    client = make_client(settings, CREDS)
    assert client.base == "https://fluig.example.com"
