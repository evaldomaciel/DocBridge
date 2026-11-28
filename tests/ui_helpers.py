from pathlib import Path

from helpers import write_load_csv

from docbridge.credentials import Credentials
from docbridge.importer import ImportOptions, Mapping, import_csv

HOST = "https://fluig.example.com"
CREDS = Credentials("ck", "cs", "tk", "ts")
CNPJ = "01234567000100"
OUTRO = "98765432000199"
DESTINO = 1104
MAPPING = Mapping(pasta="pasta", caminho="caminho_arquivo", nome="nome_arquivo")


def connect(session):
    session.settings.host = HOST
    session.set_credentials(CREDS, remember_them=False)
    session.test_connection()


def make_csv(tmp_path: Path, files, *, name="carga.csv", extra=None) -> Path:
    """files: lista de (chave, nome, conteúdo); extra: colunas a mais iguais em todas as linhas."""
    source = tmp_path / f"origem-{name}"
    source.mkdir(exist_ok=True)
    rows = []
    for index, (chave, nome, content) in enumerate(files):
        physical = source / f"{index:010d}${nome}"
        physical.write_bytes(content)
        row = {"pasta": chave, "caminho_arquivo": str(physical), "nome_arquivo": nome}
        row.update(extra or {})
        rows.append(row)
    return write_load_csv(tmp_path / name, rows)


def import_into(session, tmp_path, files, *, name="carga.csv", edit=None):
    """Importa direto pelo núcleo e deixa a sessão como a tela 3 deixaria."""
    csv_path = make_csv(tmp_path, files, name=name)
    session.load_csv(csv_path)
    session.draft.pasta_destino_id = DESTINO
    session.draft.mapping = MAPPING
    session.edit = edit
    summary = import_csv(session.db, csv_path, ImportOptions(DESTINO, MAPPING, edit), session.settings, session.events)
    session.carga_id = summary.carga_id
    session.summary = summary
    return summary
