"""Autodiagnóstico: `DocBridge --diagnostico <arquivo>` confere se o executável gerado tem tudo de que precisa.

Usado pelo scripts/build.py logo depois do PyInstaller e útil no suporte (o usuário roda e envia o arquivo).
O relatório não contém credenciais nem dados de projeto.
"""
from __future__ import annotations

import platform
import sqlite3
import ssl
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from docbridge import __version__


@dataclass(frozen=True)
class Check:
    name: str
    level: str  # "ok", "aviso" ou "erro"
    detail: str


def _resources() -> Check:
    from docbridge.assets import manual_text, resource_path

    missing = [n for n in ("docbridge.png", "docbridge.ico") if not resource_path(n).is_file()]
    if missing or "## Tela 1" not in manual_text():
        return Check("recursos", "erro", f"faltando: {', '.join(missing) or 'conteúdo do manual'}")
    return Check("recursos", "ok", "manual e ícones presentes")


def _interface() -> Check:
    from PySide6 import __version__ as pyside_version
    from PySide6.QtWidgets import QApplication

    from docbridge.ui.main_window import MainWindow
    from docbridge.ui.session import Session

    if QApplication.instance() is None:
        return Check("interface", "erro", "QApplication não foi criada")
    session = Session()
    window = MainWindow(session)
    pages = len(window.pages)
    window.manual_action.trigger()
    window.manual_dialog.close()
    window.deleteLater()
    session.close()
    if pages != 7:
        return Check("interface", "erro", f"{pages} telas montadas, esperado 7")
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    if not QTranslator().load(QLocale("pt_BR"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        return Check("interface", "aviso", "traduções do Qt ausentes: botões padrão aparecem em inglês")
    return Check("interface", "ok", f"7 telas montadas; PySide6 {pyside_version}; plataforma {QApplication.platformName()}")


def _https() -> Check:
    import requests.certs

    bundle = Path(requests.certs.where())
    if not bundle.is_file():
        return Check("https", "erro", f"certificados das autoridades não encontrados em {bundle}")
    context = ssl.create_default_context(cafile=str(bundle))
    if not context.get_ca_certs():
        return Check("https", "erro", "lista de autoridades certificadoras vazia")
    return Check("https", "ok", f"{ssl.OPENSSL_VERSION}; {len(context.get_ca_certs())} autoridades")


def _database() -> Check:
    from docbridge.settings import open_project

    with tempfile.TemporaryDirectory() as folder:
        db, settings = open_project(Path(folder) / "diagnostico.db")
        mode = db.one("PRAGMA journal_mode")[0]
        db.close()
    return Check("banco", "ok", f"SQLite {sqlite3.sqlite_version}; journal {mode}")


def _vault() -> Check:
    import keyring

    backend = keyring.get_keyring()
    name = f"{type(backend).__module__}.{type(backend).__name__}"
    priority = getattr(backend, "priority", 0)
    if "fail" in name.lower() or (isinstance(priority, (int, float)) and priority <= 0):
        return Check(
            "cofre",
            "aviso",
            f"nenhum cofre do sistema disponível ({name}): \"Lembrar credenciais\" não funciona e as chaves "
            "ficam só na memória",
        )
    return Check("cofre", "ok", name)


def run_checks() -> list[Check]:
    checks = []
    probes = {"recursos": _resources, "interface": _interface, "https": _https, "banco": _database, "cofre": _vault}
    for name, probe in probes.items():
        try:
            checks.append(probe())
        except Exception as exc:  # o objetivo é relatar, não interromper
            checks.append(Check(name, "erro", f"{type(exc).__name__}: {exc}"))
    return checks


def write_report(path: str | Path, checks: list[Check]) -> int:
    """Grava o relatório e devolve o código de saída: 1 se algum item deu erro."""
    frozen = "executável" if getattr(sys, "frozen", False) else "código-fonte"
    lines = [
        f"DocBridge {__version__} ({frozen})",
        f"Sistema: {platform.platform()}; Python {platform.python_version()}",
        "",
    ]
    lines += [f"[{c.level}] {c.name}: {c.detail}" for c in checks]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if any(c.level == "erro" for c in checks) else 0
