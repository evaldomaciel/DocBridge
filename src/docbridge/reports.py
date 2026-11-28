"""Exportação do vínculo, relatórios em CSV, estimativa de tempo e reconciliação (tela 7)."""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from docbridge.csvio import write_csv
from docbridge.db import Database
from docbridge.names import name_key
from docbridge.settings import Settings

VINCULO_HEADERS = ["pasta", "nome_arquivo", "nome_publicado", "id_origem", "document_id", "versao", "folder_id", "enviado_em", "sha256"]

REPORTS: dict[str, tuple[list[str], str]] = {
    "rejeitados": (
        ["linha", "pasta", "caminho", "nome_arquivo", "motivo"],
        "SELECT a.linha, f.chave, a.caminho_local, a.nome_original, a.motivo FROM arquivo a "
        "LEFT JOIN fornecedor f ON f.id = a.fornecedor_id WHERE a.carga_id = ? AND a.status = 'REJEITADO' ORDER BY a.linha",
    ),
    "renomeados": (
        ["linha", "pasta", "nome_original", "nome_publicado"],
        "SELECT a.linha, f.chave, a.nome_original, a.nome_publicado FROM arquivo a JOIN fornecedor f ON f.id = a.fornecedor_id "
        "WHERE a.carga_id = ? AND a.nome_publicado IS NOT NULL AND a.nome_publicado <> a.nome_original ORDER BY a.linha",
    ),
    "falhas": (
        ["linha", "pasta", "nome_arquivo", "status", "http_status", "erro"],
        "SELECT a.linha, f.chave, a.nome_original, a.status, a.http_status, a.erro FROM arquivo a "
        "JOIN fornecedor f ON f.id = a.fornecedor_id WHERE a.carga_id = ? "
        "AND a.status IN ('FALHA', 'ENVIANDO', 'EDICAO_PENDENTE') ORDER BY a.linha",
    ),
    "substituidos": (
        ["pasta", "nome_arquivo", "document_id_antigo", "document_id_novo", "removido_em"],
        "SELECT f.chave, a.nome_publicado, o.document_id, a.document_id, o.removido_em FROM arquivo a "
        "JOIN arquivo o ON o.id = a.substitui_id JOIN fornecedor f ON f.id = a.fornecedor_id "
        "WHERE a.carga_id = ? AND o.status = 'SUBSTITUIDO' ORDER BY a.linha",
    ),
    "remocoes_pendentes": (
        ["pasta", "nome_arquivo", "document_id", "erro"],
        "SELECT f.chave, o.nome_publicado, o.document_id, o.erro FROM arquivo a JOIN arquivo o ON o.id = a.substitui_id "
        "JOIN fornecedor f ON f.id = o.fornecedor_id WHERE a.carga_id = ? AND o.status = 'REMOCAO_FALHOU' ORDER BY a.linha",
    ),
}


def export_vinculo(db: Database, path: str | Path, *, carga_id: int | None = None, extra_columns: Iterable[str] = ()) -> int:
    extra = list(extra_columns)
    sql = (
        "SELECT f.chave, a.nome_original, a.nome_publicado, a.id_origem, a.document_id, a.versao, f.folder_id, "
        "a.enviado_em, a.sha256, a.linha_csv FROM arquivo a JOIN fornecedor f ON f.id = a.fornecedor_id "
        "WHERE a.status = 'ENVIADO'"
    )
    params: list = []
    if carga_id is not None:
        sql += " AND a.carga_id = ?"
        params.append(carga_id)
    sql += " ORDER BY a.id"
    rows = []
    for r in db.query(sql, params):
        original = json.loads(r["linha_csv"])
        rows.append([r[i] for i in range(9)] + [original.get(c, "") for c in extra])
    return write_csv(path, VINCULO_HEADERS + extra, rows)


def export_report(db: Database, carga_id: int, kind: str, path: str | Path) -> int:
    headers, sql = REPORTS[kind]
    return write_csv(path, headers, [tuple(r) for r in db.query(sql, (carga_id,))])


@dataclass
class Estimate:
    files: int
    bytes: int
    folders_to_check: int
    folders_to_create: int
    requests: int
    sequential_s: float
    parallel_s: float


PENDING = "('PENDENTE', 'FALHA', 'ENVIANDO')"


def estimate(db: Database, carga_id: int, settings: Settings, workers: int, *, edit: bool | None = None) -> Estimate:
    """edit=None usa a opção da carga; True/False simula com ou sem a edição após publicar (RF03)."""
    files = db.one(
        f"SELECT COUNT(*) AS n, COALESCE(SUM(tamanho_bytes), 0) AS b FROM arquivo WHERE carga_id = ? AND status IN {PENDING}",
        (carga_id,),
    )
    edits_pending = db.one("SELECT COUNT(*) FROM arquivo WHERE carga_id = ? AND status = 'EDICAO_PENDENTE'", (carga_id,))[0]
    folders = db.one(
        f"SELECT COUNT(DISTINCT f.id) AS checar, COUNT(DISTINCT CASE WHEN f.folder_id IS NULL THEN f.id END) AS criar "
        f"FROM arquivo a JOIN fornecedor f ON f.id = a.fornecedor_id WHERE a.carga_id = ? AND a.status IN {PENDING}",
        (carga_id,),
    )
    edits = db.one("SELECT editar_apos_publicar FROM carga WHERE id = ?", (carga_id,))[0] if edit is None else edit
    n = files["n"]
    requests = n + folders["checar"] + folders["criar"] + ((n + edits_pending) if edits else 0)
    sequential = requests * settings.request_overhead_s + files["b"] / settings.throughput_bytes_s
    return Estimate(
        files=n,
        bytes=files["b"],
        folders_to_check=folders["checar"],
        folders_to_create=folders["criar"],
        requests=requests,
        sequential_s=sequential,
        parallel_s=sequential / max(1, workers),
    )


def estimate_draft(files: int, folders: int, total_bytes: int, settings: Settings, workers: int, *, edit: bool) -> float:
    """Segundos estimados antes de importar (tela 3): conta busca + criação para todas as pastas."""
    requests = files + 2 * folders + (files if edit else 0)
    sequential = requests * settings.request_overhead_s + total_bytes / settings.throughput_bytes_s
    return sequential / max(1, workers)


@dataclass
class Divergence:
    tipo: str
    pasta: str
    nome: str
    document_id: int | None


def reconcile(db: Database, client, *, carga_id: int | None = None, page_size: int = 1000) -> list[Divergence]:
    sql = "SELECT DISTINCT f.id, f.chave, f.folder_id FROM fornecedor f JOIN arquivo a ON a.fornecedor_id = f.id WHERE f.folder_id IS NOT NULL"
    params: list = []
    if carga_id is not None:
        sql += " AND a.carga_id = ?"
        params.append(carga_id)
    result: list[Divergence] = []
    for f in db.query(sql, params):
        docs = client.list_folder_documents(f["folder_id"], page_size)
        in_fluig = {int(d["documentId"]): d for d in docs}
        ours = db.query(
            "SELECT document_id, nome_publicado FROM arquivo WHERE fornecedor_id = ? AND document_id IS NOT NULL "
            "AND status IN ('ENVIADO', 'EDICAO_PENDENTE', 'REMOCAO_FALHOU')",
            (f["id"],),
        )
        our_ids = {r["document_id"] for r in ours}
        for r in ours:
            if r["document_id"] not in in_fluig:
                result.append(Divergence("FALTA_NO_FLUIG", f["chave"], r["nome_publicado"], r["document_id"]))
        for document_id, d in in_fluig.items():
            if document_id not in our_ids:
                result.append(Divergence("SOBRA_NO_FLUIG", f["chave"], d.get("physicalFileName") or d.get("documentDescription", ""), document_id))
        names = Counter(name_key(d.get("physicalFileName") or d.get("documentDescription") or "") for d in docs)
        for key, count in names.items():
            if count > 1:
                result.append(Divergence("NOME_REPETIDO", f["chave"], key, None))
    return result
