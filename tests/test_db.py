import pytest

from docbridge.settings import Settings, open_project, save_settings


def test_open_project_creates_schema_and_project_id(tmp_path):
    db, settings = open_project(tmp_path / "projeto.db")
    tables = {r["name"] for r in db.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"configuracao", "carga", "fornecedor", "arquivo", "execucao", "evento"} <= tables
    assert len(settings.project_id) == 36
    db.close()


def test_settings_roundtrip(tmp_path):
    db, settings = open_project(tmp_path / "projeto.db")
    settings.host = "https://fluig.example.com"
    settings.workers = 4
    save_settings(db, settings)
    db.close()

    db2, again = open_project(tmp_path / "projeto.db")
    assert again.host == "https://fluig.example.com"
    assert again.workers == 4
    assert again.project_id == settings.project_id
    db2.close()


def test_defaults_match_reference_environment():
    s = Settings()
    assert s.upload_limit_bytes == 200 * 1024 * 1024
    assert s.page_size == 1000
    assert s.search_page_size == 10
    assert s.max_retries == 5


def test_settings_never_hold_secrets():
    names = {f for f in Settings.__dataclass_fields__}
    assert not any("secret" in n or "token" in n or "consumer" in n for n in names)


def test_wal_mode(tmp_path):
    db, _ = open_project(tmp_path / "projeto.db")
    assert db.one("PRAGMA journal_mode")[0] == "wal"
    db.close()


def test_transaction_rolls_back_on_error(tmp_path):
    db, _ = open_project(tmp_path / "projeto.db")
    with pytest.raises(RuntimeError):
        with db.transaction() as conn:
            conn.execute("INSERT INTO configuracao (chave, valor) VALUES ('x', '1')")
            raise RuntimeError("falhou")
    assert db.one("SELECT * FROM configuracao WHERE chave = 'x'") is None
    db.close()
