from pathlib import Path

from docbridge.csvio import write_csv
from docbridge.importer import ImportOptions, ImportSummary, Mapping, import_csv

DESTINO = 1104
MAPPING = Mapping(pasta="pasta", caminho="caminho_arquivo", nome="nome_arquivo")


def write_load_csv(path: Path, rows: list[dict[str, str]], headers: list[str] | None = None) -> Path:
    headers = headers or list(rows[0].keys())
    write_csv(path, headers, [[row.get(h, "") for h in headers] for row in rows])
    return path


def simple_load(tmp_path, project, files, *, edit=None, csv_name="carga.csv") -> ImportSummary:
    """files: lista de (chave_da_pasta, nome_do_arquivo, conteúdo)."""
    db, settings, events = project
    source = tmp_path / "origem"
    source.mkdir(exist_ok=True)
    rows = []
    for index, (chave, nome, content) in enumerate(files):
        physical = source / f"{csv_name}-{index:010d}${nome}"
        physical.write_bytes(content)
        rows.append({"pasta": chave, "caminho_arquivo": str(physical), "nome_arquivo": nome})
    csv_path = write_load_csv(tmp_path / csv_name, rows)
    options = ImportOptions(pasta_destino_id=DESTINO, mapping=MAPPING, edit=edit)
    return import_csv(db, csv_path, options, settings, events)
