"""Importa o CSV de uma carga para o banco, validando cada linha (telas 2 a 4)."""
from __future__ import annotations

import getpass
import hashlib
import json
import platform
from dataclasses import asdict, dataclass, field
from pathlib import Path

from docbridge.csvio import CsvError, read_csv
from docbridge.dates import parse_date
from docbridge.db import Database, now_iso
from docbridge.events import EventLog
from docbridge.names import allocate_name, name_key
from docbridge.rules import EditOptions, count_rule_hits, resolve_edit_values
from docbridge.settings import Settings

NOT_FOUND = "Documento não encontrado"


@dataclass
class Mapping:
    pasta: str
    caminho: str
    nome: str
    id_origem: str | None = None
    tamanho: str | None = None
    expiracao: str | None = None

    def columns(self) -> list[str]:
        return [c for c in asdict(self).values() if c]

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "Mapping":
        return cls(**json.loads(text))


@dataclass
class ImportOptions:
    pasta_destino_id: int
    mapping: Mapping
    edit: EditOptions | None = None


@dataclass
class ImportSummary:
    carga_id: int
    total: int = 0
    ok: int = 0
    rejeitados: int = 0
    renomeados: int = 0
    conflitos: int = 0
    avisos: list[str] = field(default_factory=list)
    rule_hits: list[int] = field(default_factory=list)


def file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def suspicious_folder_keys(values: list[str]) -> list[str]:
    """Chaves numéricas com 13 dígitos: provável CNPJ que perdeu o zero à esquerda no Excel."""
    return sorted({v for v in values if v.isdigit() and len(v) == 13})


def _check_file(row: dict[str, str], options: ImportOptions, settings: Settings) -> tuple[str | None, int | None]:
    m = options.mapping
    if not row.get(m.pasta, "").strip():
        return "Valor da coluna de pasta vazio", None
    if not row.get(m.nome, "").strip():
        return "Nome do arquivo vazio", None
    path_text = row.get(m.caminho, "").strip()
    if not path_text:
        return "Caminho do arquivo vazio", None
    path = Path(path_text)
    try:
        if not path.is_file():
            return NOT_FOUND, None
        size = path.stat().st_size
    except OSError:
        return NOT_FOUND, None
    if size > settings.upload_limit_bytes:
        return f"Arquivo acima do limite ({size} > {settings.upload_limit_bytes} bytes)", size
    if m.tamanho and row.get(m.tamanho, "").strip():
        try:
            expected = int(row[m.tamanho].strip())
        except ValueError:
            return "Tamanho esperado não é um número", size
        if expected != size:
            return f"Tamanho diferente do esperado ({size} ≠ {expected} bytes)", size
    return None, size


def _resolve_values(row: dict[str, str], options: ImportOptions) -> tuple[str | None, dict | None]:
    if options.edit is None:
        return None, None
    try:
        values = resolve_edit_values(row, options.edit, options.mapping.expiracao)
    except ValueError:
        return "Data de expiração inválida", None
    if "expirationDate" in values and "validationStartDate" in values:
        if parse_date(values["expirationDate"]) < parse_date(str(values["validationStartDate"])):
            return "Data de expiração anterior ao início de validade", None
    return None, values


def _fornecedor_id(db: Database, pasta_destino_id: int, chave: str) -> int:
    db.execute(
        "INSERT INTO fornecedor (pasta_destino_id, chave, status, atualizado_em) VALUES (?, ?, 'PENDENTE', ?) "
        "ON CONFLICT(pasta_destino_id, chave) DO NOTHING",
        (pasta_destino_id, chave, now_iso()),
    )
    return int(db.one("SELECT id FROM fornecedor WHERE pasta_destino_id = ? AND chave = ?", (pasta_destino_id, chave))["id"])


def _existing_names(db: Database, fornecedor_id: int, carga_id: int) -> tuple[set[str], dict[str, int]]:
    rows = db.query(
        "SELECT id, nome_publicado, status FROM arquivo WHERE fornecedor_id = ? AND carga_id <> ? "
        "AND nome_publicado IS NOT NULL AND status NOT IN ('REJEITADO', 'SUBSTITUIDO') ORDER BY id",
        (fornecedor_id, carga_id),
    )
    taken = {name_key(r["nome_publicado"]) for r in rows}
    published = {name_key(r["nome_publicado"]): r["id"] for r in rows if r["status"] in ("ENVIADO", "EDICAO_PENDENTE")}
    return taken, published


def import_csv(
    db: Database,
    csv_path: str | Path,
    options: ImportOptions,
    settings: Settings,
    events: EventLog,
    *,
    usuario: str | None = None,
    maquina: str | None = None,
) -> ImportSummary:
    data = read_csv(csv_path)
    missing = [c for c in options.mapping.columns() if c not in data.headers]
    if missing:
        raise CsvError(f"Colunas não encontradas no CSV: {', '.join(missing)}")
    if options.edit is not None:
        for rule in options.edit.rules:
            if rule.column not in data.headers:
                raise CsvError(f"Regra de classificação usa coluna inexistente: {rule.column}")

    m = options.mapping
    with db.transaction():
        carga_id = db.insert(
            "INSERT INTO carga (arquivo_csv, sha256_csv, linhas, importada_em, usuario, maquina, pasta_destino_id, "
            "mapeamento, editar_apos_publicar, edicao) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(Path(csv_path).resolve()),
                data.sha256,
                len(data.rows),
                now_iso(),
                usuario or getpass.getuser(),
                maquina or platform.node(),
                options.pasta_destino_id,
                m.to_json(),
                1 if options.edit is not None else 0,
                options.edit.to_json() if options.edit is not None else None,
            ),
        )
        summary = ImportSummary(carga_id=carga_id, total=len(data.rows))
        if options.edit is None and m.expiracao:
            summary.avisos.append("Coluna de expiração mapeada, mas a edição está desligada: as datas não serão aplicadas")
        suspicious = suspicious_folder_keys([r.get(m.pasta, "").strip() for r in data.rows])
        if suspicious:
            summary.avisos.append(
                (f"{len(suspicious)} valor da coluna de pasta tem" if len(suspicious) == 1 else f"{len(suspicious)} valores da coluna de pasta têm")
                + f" 13 dígitos (zero à esquerda perdido?). Ex.: {suspicious[0]}"
            )
        for aviso in summary.avisos:
            events.emit("AVISO", "IMPORTACAO_AVISO", aviso)
        if options.edit is not None:
            summary.rule_hits = count_rule_hits(data.rows, options.edit)

        fornecedores: dict[str, int] = {}
        taken: dict[int, set[str]] = {}
        published: dict[int, dict[str, int]] = {}
        seen: set[tuple[int, str]] = set()

        for index, row in enumerate(data.rows):
            chave = row.get(m.pasta, "").strip()
            nome = row.get(m.nome, "").strip()
            caminho = row.get(m.caminho, "").strip()
            motivo, size = _check_file(row, options, settings)
            values = None
            if motivo is None:
                motivo, values = _resolve_values(row, options)

            fornecedor_id = None
            if chave:
                if chave not in fornecedores:
                    fornecedores[chave] = _fornecedor_id(db, options.pasta_destino_id, chave)
                fornecedor_id = fornecedores[chave]
                if fornecedor_id not in taken:
                    taken[fornecedor_id], published[fornecedor_id] = _existing_names(db, fornecedor_id, carga_id)
                if motivo is None and (fornecedor_id, caminho) in seen:
                    motivo = "Linha duplicada no CSV (mesmo arquivo e mesma pasta)"

            sha = None
            if motivo is None:
                try:
                    sha = file_sha256(Path(caminho))
                except OSError:
                    motivo = NOT_FOUND

            conflita_com = None
            publicado = None
            if motivo is None:
                seen.add((fornecedor_id, caminho))
                conflita_com = published[fornecedor_id].get(name_key(nome))
                if conflita_com is None:
                    publicado = allocate_name(nome, taken[fornecedor_id])
                else:
                    summary.conflitos += 1

            arquivo_id = db.insert(
                "INSERT INTO arquivo (carga_id, fornecedor_id, linha, id_origem, linha_csv, caminho_local, nome_original, "
                "nome_publicado, tamanho_bytes, sha256, status, motivo, conflita_com_id, edicao_valores) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    carga_id,
                    fornecedor_id,
                    index + 2,
                    row.get(m.id_origem, "").strip() or None if m.id_origem else None,
                    json.dumps(row, ensure_ascii=False),
                    caminho,
                    nome,
                    publicado,
                    size,
                    sha,
                    "REJEITADO" if motivo else "PENDENTE",
                    motivo,
                    conflita_com,
                    json.dumps(values, ensure_ascii=False) if values is not None else None,
                ),
            )
            if motivo:
                summary.rejeitados += 1
                if motivo == NOT_FOUND:
                    events.emit("AVISO", "DOCUMENTO_NAO_ENCONTRADO", f"Linha {index + 2}: {caminho}", arquivo_id=arquivo_id)
            else:
                summary.ok += 1
                if publicado is not None and publicado != nome:
                    summary.renomeados += 1
                    events.emit(
                        "INFO",
                        "ARQUIVO_RENOMEADO",
                        f"'{nome}' será publicado como '{publicado}'",
                        fornecedor_id=fornecedor_id,
                        arquivo_id=arquivo_id,
                    )
    return summary
