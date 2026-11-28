"""Arquivo da carga com o mesmo nome de um já publicado na pasta: substituir ou acrescentar (tela 5)."""
from __future__ import annotations

import sqlite3

from docbridge.db import Database
from docbridge.events import EventLog
from docbridge.names import allocate_name, name_key

ACTIONS = ("SUBSTITUIR", "ACRESCENTAR")


class ConflictError(Exception):
    """Decisão de conflito inválida."""


def pending_conflicts(db: Database, carga_id: int) -> list[sqlite3.Row]:
    return db.query(
        "SELECT a.*, o.nome_publicado AS nome_existente, o.document_id AS document_id_existente, "
        "o.enviado_em AS enviado_em_existente, f.chave "
        "FROM arquivo a JOIN arquivo o ON o.id = a.conflita_com_id JOIN fornecedor f ON f.id = a.fornecedor_id "
        "WHERE a.carga_id = ? AND a.status = 'PENDENTE' AND a.acao_conflito IS NULL ORDER BY a.id",
        (carga_id,),
    )


def decide_conflicts(db: Database, events: EventLog, carga_id: int, decisions: dict[int, str]) -> None:
    with db.transaction():
        for arquivo_id, acao in decisions.items():
            if acao not in ACTIONS:
                raise ConflictError(f"Ação inválida: {acao}")
            row = db.one("SELECT * FROM arquivo WHERE id = ? AND carga_id = ?", (arquivo_id, carga_id))
            if row is None or row["conflita_com_id"] is None:
                raise ConflictError(f"O arquivo {arquivo_id} não tem conflito nesta carga")
            if acao == "SUBSTITUIR":
                alvo = row["conflita_com_id"]
                if db.one("SELECT 1 FROM arquivo WHERE substitui_id = ? AND id <> ?", (alvo, arquivo_id)):
                    raise ConflictError("Dois arquivos não podem substituir o mesmo documento")
                antigo = db.one("SELECT nome_publicado FROM arquivo WHERE id = ?", (alvo,))
                db.execute(
                    "UPDATE arquivo SET acao_conflito = 'SUBSTITUIR', substitui_id = ?, nome_publicado = ? WHERE id = ?",
                    (alvo, antigo["nome_publicado"], arquivo_id),
                )
            else:
                taken = {
                    name_key(r["nome_publicado"])
                    for r in db.query(
                        "SELECT nome_publicado FROM arquivo WHERE fornecedor_id = ? AND nome_publicado IS NOT NULL "
                        "AND status NOT IN ('REJEITADO', 'SUBSTITUIDO')",
                        (row["fornecedor_id"],),
                    )
                }
                nome = allocate_name(row["nome_original"], taken)
                db.execute(
                    "UPDATE arquivo SET acao_conflito = 'ACRESCENTAR', nome_publicado = ? WHERE id = ?",
                    (nome, arquivo_id),
                )
            events.emit(
                "INFO",
                "CONFLITO_DECIDIDO",
                f"{row['nome_original']}: {acao}",
                fornecedor_id=row["fornecedor_id"],
                arquivo_id=arquivo_id,
            )


def decide_all(db: Database, events: EventLog, carga_id: int, acao: str) -> int:
    decisions = {row["id"]: acao for row in pending_conflicts(db, carga_id)}
    decide_conflicts(db, events, carga_id, decisions)
    return len(decisions)
