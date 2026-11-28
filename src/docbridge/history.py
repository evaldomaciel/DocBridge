"""Consultas do histórico de cargas para as telas (sem Qt): lista, eventos, descarte e resumo."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from docbridge.db import Database

PENDING_STATUSES = ("PENDENTE", "ENVIANDO", "FALHA", "EDICAO_PENDENTE")
DONE_STATUSES = ("ENVIADO", "SUBSTITUIDO", "REMOCAO_FALHOU")


@dataclass
class CargaInfo:
    id: int
    arquivo_csv: str
    importada_em: str
    usuario: str
    maquina: str
    pasta_destino_id: int
    linhas: int
    editar: bool
    execucoes: int
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def nome(self) -> str:
        return Path(self.arquivo_csv).name

    @property
    def enviados(self) -> int:
        return sum(self.counts.get(s, 0) for s in DONE_STATUSES)

    @property
    def pendentes(self) -> int:
        return sum(self.counts.get(s, 0) for s in PENDING_STATUSES)

    @property
    def falhas(self) -> int:
        return self.counts.get("FALHA", 0) + self.counts.get("EDICAO_PENDENTE", 0)

    @property
    def rejeitados(self) -> int:
        return self.counts.get("REJEITADO", 0)

    @property
    def estado(self) -> str:
        if self.execucoes == 0:
            return "Importada"
        if self.pendentes:
            return "Em andamento"
        return "Concluída"


def list_cargas(db: Database) -> list[CargaInfo]:
    result = []
    for r in db.query("SELECT * FROM carga ORDER BY id DESC"):
        counts = {
            c["status"]: c["n"]
            for c in db.query("SELECT status, COUNT(*) AS n FROM arquivo WHERE carga_id = ? GROUP BY status", (r["id"],))
        }
        execucoes = db.one("SELECT COUNT(*) FROM execucao WHERE carga_id = ?", (r["id"],))[0]
        result.append(
            CargaInfo(
                id=r["id"],
                arquivo_csv=r["arquivo_csv"],
                importada_em=r["importada_em"],
                usuario=r["usuario"],
                maquina=r["maquina"],
                pasta_destino_id=r["pasta_destino_id"],
                linhas=r["linhas"],
                editar=bool(r["editar_apos_publicar"]),
                execucoes=execucoes,
                counts=counts,
            )
        )
    return result


def carga_events(db: Database, carga_id: int, nivel: str | None = None, limit: int = 1000) -> list[sqlite3.Row]:
    """Eventos das execuções da carga e dos arquivos dela, do mais novo para o mais antigo."""
    sql = (
        "SELECT * FROM evento WHERE (execucao_id IN (SELECT id FROM execucao WHERE carga_id = ?) "
        "OR arquivo_id IN (SELECT id FROM arquivo WHERE carga_id = ?))"
    )
    params: list = [carga_id, carga_id]
    if nivel:
        sql += " AND nivel = ?"
        params.append(nivel)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return db.query(sql, params)


def discard_carga(db: Database, carga_id: int) -> None:
    """Desfaz uma importação que ainda não foi enviada (voltar da tela 4 para mudar o mapeamento)."""
    if db.one("SELECT 1 FROM execucao WHERE carga_id = ?", (carga_id,)):
        raise ValueError("Esta carga já teve execução e não pode ser descartada")
    if db.one("SELECT 1 FROM arquivo WHERE carga_id = ? AND status NOT IN ('PENDENTE', 'REJEITADO')", (carga_id,)):
        raise ValueError("Esta carga já tem arquivos enviados e não pode ser descartada")
    with db.transaction() as conn:
        conn.execute("DELETE FROM evento WHERE arquivo_id IN (SELECT id FROM arquivo WHERE carga_id = ?)", (carga_id,))
        conn.execute("DELETE FROM arquivo WHERE carga_id = ?", (carga_id,))
        conn.execute("DELETE FROM carga WHERE id = ?", (carga_id,))
        conn.execute(
            "DELETE FROM fornecedor WHERE folder_id IS NULL "
            "AND id NOT IN (SELECT fornecedor_id FROM arquivo WHERE fornecedor_id IS NOT NULL)"
        )


def fornecedor_keys(db: Database, carga_id: int) -> list[str]:
    """Chaves (ex.: CNPJ) com arquivos a enviar na carga — para o piloto de um fornecedor (RF12)."""
    placeholders = ", ".join("?" for _ in PENDING_STATUSES)
    return [
        r["chave"]
        for r in db.query(
            f"SELECT DISTINCT f.chave FROM arquivo a JOIN fornecedor f ON f.id = a.fornecedor_id "
            f"WHERE a.carga_id = ? AND a.status IN ({placeholders}) ORDER BY f.chave",
            (carga_id, *PENDING_STATUSES),
        )
    ]


def csv_columns(db: Database, carga_id: int) -> list[str]:
    """Colunas do CSV original da carga (guardadas em linha_csv) — para a exportação do vínculo."""
    row = db.one("SELECT linha_csv FROM arquivo WHERE carga_id = ? ORDER BY id LIMIT 1", (carga_id,))
    return list(json.loads(row["linha_csv"]).keys()) if row else []


def carga_rows(db: Database, carga_id: int) -> list[sqlite3.Row]:
    """Linhas da carga para a tabela da tela 4."""
    return db.query(
        "SELECT a.id, a.linha, f.chave, a.nome_original, a.nome_publicado, a.status, a.motivo, a.conflita_com_id "
        "FROM arquivo a LEFT JOIN fornecedor f ON f.id = a.fornecedor_id WHERE a.carga_id = ? ORDER BY a.linha",
        (carga_id,),
    )


def is_network_path(path: str | Path) -> bool:
    """Caminho de rede (UNC). O banco do projeto nunca deve ficar no compartilhamento (seção 4)."""
    text = str(path)
    return text.startswith("\\\\") or text.startswith("//")


def _mb(n: int) -> str:
    return f"{n / (1024 * 1024):.1f} MB"


def execution_summary(db: Database, execucao_id: int) -> str:
    ex = db.one("SELECT * FROM execucao WHERE id = ?", (execucao_id,))
    if ex is None:
        raise ValueError(f"Execução {execucao_id} não encontrada")
    carga = db.one("SELECT * FROM carga WHERE id = ?", (ex["carga_id"],))
    sent = db.one(
        "SELECT COUNT(*) AS n, COALESCE(SUM(tamanho_bytes), 0) AS b FROM arquivo "
        "WHERE execucao_id = ? AND status IN ('ENVIADO', 'SUBSTITUIDO', 'REMOCAO_FALHOU')",
        (execucao_id,),
    )
    trash = db.one(
        "SELECT COUNT(*) AS n, COALESCE(SUM(o.tamanho_bytes), 0) AS b FROM arquivo a "
        "JOIN arquivo o ON o.id = a.substitui_id WHERE a.execucao_id = ? AND o.status = 'SUBSTITUIDO'",
        (execucao_id,),
    )
    counts = db.query(
        "SELECT status, COUNT(*) AS n FROM arquivo WHERE carga_id = ? GROUP BY status ORDER BY status", (ex["carga_id"],)
    )
    levels = db.query(
        "SELECT nivel, COUNT(*) AS n FROM evento WHERE execucao_id = ? GROUP BY nivel ORDER BY nivel", (execucao_id,)
    )
    lines = [
        f"DocBridge — resumo da execução {execucao_id}",
        "",
        f"Carga: {ex['carga_id']} ({Path(carga['arquivo_csv']).name})",
        f"Pasta de destino: {carga['pasta_destino_id']}",
        f"Iniciada em: {ex['iniciada_em']}",
        f"Finalizada em: {ex['finalizada_em'] or '-'}",
        f"Resultado: {ex['resultado'] or '-'}",
        f"Usuário: {ex['usuario']}  Máquina: {ex['maquina']}",
        "",
        f"Enviados nesta execução: {sent['n']} ({_mb(sent['b'])})",
        f"Enviados à lixeira por substituição: {trash['n']} ({_mb(trash['b'])}) — esvaziar a lixeira do Fluig",
        "",
        "Arquivos da carga por estado:",
        *[f"  {r['status']}: {r['n']}" for r in counts],
        "",
        "Eventos desta execução:",
        *[f"  {r['nivel']}: {r['n']}" for r in levels],
    ]
    return "\n".join(lines) + "\n"


def write_execution_summary(db: Database, execucao_id: int, reports_dir: str | Path) -> Path:
    """Grava relatorios/resumo-<execucao>.txt (seção 8)."""
    folder = Path(reports_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"resumo-{execucao_id}.txt"
    path.write_text(execution_summary(db, execucao_id), encoding="utf-8")
    return path
