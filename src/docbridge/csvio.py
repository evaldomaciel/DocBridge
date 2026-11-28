"""Leitura do CSV de carga e gravação dos CSVs gerados pela ferramenta."""
from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
DELIMITERS = (";", ",", "\t")

TEMPLATE_HEADERS = ["pasta", "caminho_arquivo", "nome_arquivo", "id_origem", "tamanho_arquivo", "data_expiracao"]
TEMPLATE_EXAMPLE = [
    "01234567000100",
    r"\\servidor-origem\Arquivos\0000000001$Contrato Social.pdf",
    "Contrato Social.pdf",
    "1",
    "191859",
    "31/12/2030",
]


class CsvError(Exception):
    """CSV que não pode ser importado."""


@dataclass
class CsvData:
    headers: list[str]
    rows: list[dict[str, str]]
    delimiter: str
    encoding: str
    sha256: str


def _decode(raw: bytes) -> tuple[str, str]:
    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise CsvError("Codificação do CSV não reconhecida")


def _detect_delimiter(header_line: str) -> str:
    counts = {d: header_line.count(d) for d in DELIMITERS}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else ";"


def read_csv(path: str | Path) -> CsvData:
    raw = Path(path).read_bytes()
    text, encoding = _decode(raw)
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        raise CsvError("O CSV está vazio ou não tem cabeçalho")
    delimiter = _detect_delimiter(lines[0])
    table = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    headers = [h.strip() for h in table[0]]
    if any(not h for h in headers):
        raise CsvError("O cabeçalho tem coluna sem nome")
    repeated = sorted({h for h in headers if headers.count(h) > 1})
    if repeated:
        raise CsvError(f"O cabeçalho tem colunas repetidas: {', '.join(repeated)}")
    rows: list[dict[str, str]] = []
    for cells in table[1:]:
        if not any(c.strip() for c in cells):
            continue
        cells = cells + [""] * (len(headers) - len(cells))
        rows.append(dict(zip(headers, cells)))
    return CsvData(headers, rows, delimiter, encoding, hashlib.sha256(raw).hexdigest())


def write_csv(path: str | Path, headers: list[str], rows: Iterable[Iterable[object]]) -> int:
    count = 0
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(headers)
        for row in rows:
            writer.writerow(["" if value is None else value for value in row])
            count += 1
    return count


def write_template(path: str | Path) -> None:
    write_csv(path, TEMPLATE_HEADERS, [TEMPLATE_EXAMPLE])
