"""Gera as imagens do manual de operação (docs/manual/imagens) com dados fictícios.

Uso, com o ambiente de desenvolvimento ativado (`pip install -e .[dev]`):

    python scripts/capturas_manual.py

A janela de verdade é aberta contra o Fluig falso dos testes (tests/fakes.py): nenhum
acesso à rede, nenhum dado real. Rode de novo sempre que uma tela mudar.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
# nome de usuário e pastas neutros: as imagens não mostram quem gerou nem onde
os.environ["LOGNAME"] = "operador"
DEMO = Path(os.environ.get("DOCBRIDGE_DEMO", r"C:\Cargas\demo" if sys.platform == "win32" else "/tmp/cargas/demo"))

import keyring  # noqa: E402
from fakes import FakeDialogs, FakeFluig, MemoryKeyring  # noqa: E402
from helpers import write_load_csv  # noqa: E402
from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from docbridge.engine import LoadEngine  # noqa: E402
from docbridge.ui.main_window import (  # noqa: E402
    CONEXAO,
    CONFLITOS,
    EXECUCAO,
    HISTORICO,
    IMPORTAR,
    PROPRIEDADES,
    VALIDACAO,
    MainWindow,
    RecentProjects,
)
from docbridge.ui.session import Session  # noqa: E402
from docbridge.ui.tasks import TaskRunner  # noqa: E402

OUT = ROOT / "docs" / "manual" / "imagens"
SIZE = (1180, 760)
HOST = "https://fluig.example.com"
CHAVE_A = "01234567000100"
CHAVE_B = "98765432000199"
CHAVE_C = "11222333000181"


class SlowFluig(FakeFluig):
    """Fluig falso com envio lento, para fotografar a execução em andamento."""

    delay = 0.0

    def upload_publish(self, folder_id, file_name, path):
        time.sleep(self.delay)
        return super().upload_publish(folder_id, file_name, path)


def pump(seconds: float = 0.05) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)


def shot(widget: QWidget, name: str) -> None:
    pump()
    widget.grab().save(str(OUT / f"{name}.png"))
    print(f"  {name}.png")


def make_csv(folder: Path, name: str, rows: list[tuple[str, str, str, str]], *, missing: set[str] = frozenset()) -> Path:
    """rows: (pasta, nome_arquivo, categoria, id_origem). Nomes em `missing` não são criados em disco."""
    source = folder / f"origem-{Path(name).stem}"
    source.mkdir(exist_ok=True)
    data = []
    for index, (pasta, nome, categoria, origem) in enumerate(rows):
        physical = source / f"{index:04d}-{nome}"
        if nome not in missing:
            physical.write_bytes(f"conteúdo de demonstração {index}".encode() * 50)
        data.append(
            {
                "pasta": pasta,
                "caminho_arquivo": str(physical),
                "nome_arquivo": nome,
                "categoria": categoria,
                "id_origem": origem,
            }
        )
    return write_load_csv(folder / name, data)


def wait_run(window: MainWindow, *, snapshot_at: int | None = None, fluig: SlowFluig | None = None) -> None:
    """Espera a carga terminar; com snapshot_at, fotografa quando esse número de arquivos já foi enviado."""
    taken = snapshot_at is None
    while window.busy():
        pump(0.05)
        if not taken and fluig is not None and len(fluig.docs) >= snapshot_at:
            window.pages[EXECUCAO].refresh_counters()
            shot(window, "06-execucao-andamento")
            taken = True


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    keyring.set_keyring(MemoryKeyring())
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)  # tema claro fixo, independente do tema do sistema
    app.setPalette(app.style().standardPalette())

    shutil.rmtree(DEMO, ignore_errors=True)
    DEMO.mkdir(parents=True)
    try:
        run(app, DEMO)
    finally:
        shutil.rmtree(DEMO, ignore_errors=True)
    print("Pronto.")


def run(app: QApplication, tmp: Path) -> None:
    if True:
        fluig = SlowFluig()
        dialogs = FakeDialogs()
        session = Session(client_factory=lambda s, c, e: fluig)
        recent = RecentProjects(QSettings(str(tmp / "ui.ini"), QSettings.IniFormat))
        window = MainWindow(session, dialogs=dialogs, tasks=TaskRunner(synchronous=True), recent=recent)
        window.pages[EXECUCAO].engine_factory = lambda s: LoadEngine(s.db, s.client, s.events, s.settings, sleep=lambda x: None)
        window.resize(*SIZE)
        window.show()

        print("Gerando imagens em", OUT)
        shot(window, "00-inicio")

        # ---- tela 1 -------------------------------------------------
        dialogs.files = [str(tmp / "projeto-demonstracao.db")]
        window.new_project()
        conn = window.pages[CONEXAO]
        conn.host.setText(HOST)
        for field, value in (
            (conn.consumer_key, "chave-consumidor"),
            (conn.consumer_secret, "segredo-consumidor"),
            (conn.token, "token-integracao"),
            (conn.token_secret, "segredo-token"),
        ):
            field.setText(value)
        shot(window, "01-conexao-preenchida")
        conn.test_button.click()
        shot(window, "01-conexao-testada")
        window.next_button.click()

        # ---- tela 2 -------------------------------------------------
        rows = [
            (CHAVE_A, "contrato-social.pdf", "contrato", "ORI-1001"),
            (CHAVE_A, "certidao-negativa.pdf", "certidao", "ORI-1002"),
            (CHAVE_A, "Contrato-Social.pdf", "contrato", "ORI-1003"),
            (CHAVE_A, "nota-fiscal-2041.pdf", "nota", "ORI-1004"),
            (CHAVE_B, "contrato-prestacao.pdf", "contrato", "ORI-2001"),
            (CHAVE_B, "nota-fiscal-3310.pdf", "nota", "ORI-2002"),
            (CHAVE_B, "balanco-2025.pdf", "outros", "ORI-2003"),
            (CHAVE_C, "alvara-funcionamento.pdf", "certidao", "ORI-3001"),
            (CHAVE_C, "nota-fiscal-0877.pdf", "nota", "ORI-3002"),
            (CHAVE_C, "contrato-fornecimento.pdf", "contrato", "ORI-3003"),
        ]
        first_csv = make_csv(tmp, "carga-inicial.csv", rows, missing={"balanco-2025.pdf"})
        imp = window.pages[IMPORTAR]
        imp.destination.setText("1104")
        imp.verify_button.click()
        dialogs.files = [str(first_csv)]
        imp.choose_button.click()
        shot(window, "02-importar-csv")
        window.next_button.click()

        # ---- tela 3 -------------------------------------------------
        props = window.pages[PROPRIEDADES]
        props.edit_box.setChecked(True)
        props.document_type.setCurrentIndex(max(props.document_type.findText("Financeiro"), 0))
        props.keywords.setText("migração 2026")
        props.version_description.setText("Carga inicial")
        props.rule_column.setCurrentText("categoria")
        props.rule_equals.setText("contrato")
        props.rule_attribute.setCurrentIndex(props.rule_attribute.findData("documentTypeId"))
        props.rule_value_list.setCurrentIndex(max(props.rule_value_list.findText("Contratos"), 0))
        props.add_rule()
        shot(window, "03-propriedades")
        window.next_button.click()

        # ---- tela 4 -------------------------------------------------
        shot(window, "04-validacao")
        window.next_button.click()

        # ---- tela 6 -------------------------------------------------
        execution = window.pages[EXECUCAO]
        execution.workers.setValue(2)
        shot(window, "06-execucao-pronta")
        fluig.delay = 0.35
        execution.start_button.click()
        wait_run(window, snapshot_at=3, fluig=fluig)
        fluig.delay = 0.0
        shot(window, "06-execucao-concluida")
        window.next_button.click()

        # ---- carga incremental: tela 5 ------------------------------
        session.start_new_import()
        window.goto(IMPORTAR)
        second_csv = make_csv(
            tmp,
            "carga-complementar.csv",
            [
                (CHAVE_A, "certidao-negativa.pdf", "certidao", "ORI-1002"),
                (CHAVE_B, "nota-fiscal-3310.pdf", "nota", "ORI-2002"),
                (CHAVE_C, "alvara-funcionamento.pdf", "certidao", "ORI-3001"),
                (CHAVE_C, "nota-fiscal-0912.pdf", "nota", "ORI-3004"),
            ],
        )
        dialogs.files = [str(second_csv)]
        imp.choose_button.click()
        imp.destination.setText("1104")
        imp.verify_button.click()
        window.next_button.click()
        window.next_button.click()  # propriedades padrão
        window.next_button.click()  # validação → conflitos
        assert window.pages_stack.currentIndex() == CONFLITOS, "a carga complementar deveria ter conflitos"
        conflicts = window.pages[CONFLITOS]
        conflicts.table.selectRow(0)
        conflicts.set_action(conflicts.selected_rows(), "SUBSTITUIR")
        conflicts.table.clearSelection()
        shot(window, "05-conflitos")
        conflicts.set_action(conflicts.proxy.source_rows()[1:], "ACRESCENTAR")
        window.next_button.click()
        execution.start_button.click()
        wait_run(window)
        window.next_button.click()

        # ---- tela 7 -------------------------------------------------
        history = window.pages[HISTORICO]
        shot(window, "07-historico")
        # um documento apagado direto no GED aparece como divergência
        removed = next(d for d in fluig.docs.values() if d["documentDescription"] == "nota-fiscal-0877.pdf")
        del fluig.docs[removed["documentId"]]
        history.reconcile_button.click()
        history.tabs.setCurrentIndex(history.tabs.count() - 1)
        shot(window, "07-reconciliacao")

        window.show_manual()
        window.manual_dialog.resize(900, 640)
        shot(window.manual_dialog, "08-manual-no-app")
        window.manual_dialog.close()

        window.close()
        session.close()


if __name__ == "__main__":
    main()
