"""Tela 6 — Execução: piloto, workers, horário de parada, Iniciar/Pausar/Parar, progresso e log."""
from __future__ import annotations

from datetime import datetime, timedelta
from datetime import time as dtime
from pathlib import Path

from PySide6.QtCore import QTime, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
)

from docbridge.engine import LoadEngine, RunOptions
from docbridge.history import fornecedor_keys, write_execution_summary
from docbridge.progress import ProgressTracker, fmt_bytes, fmt_duration
from docbridge.reports import estimate
from docbridge.ui.runner import LoadRunner
from docbridge.ui.widgets import Page, help_label, status_label

ALL_SUPPLIERS = "(todos os fornecedores)"
LOG_LINES = 500

REASONS = {
    "CONCLUIDA": ("info", "Execução concluída."),
    "PARADA": ("info", "Execução parada. Clique em Iniciar para continuar de onde parou."),
    "HORARIO": ("info", "Horário de parada atingido. Clique em Iniciar para continuar de onde parou."),
    "AUTENTICACAO": (
        "error",
        "O Fluig recusou as credenciais (HTTP 401) e a execução foi interrompida para não marcar arquivos como "
        "falha. Confira as chaves e o relógio na etapa 1 e clique em Iniciar de novo.",
    ),
    "FALHAS_SEGUIDAS": (
        "warning",
        "Muitas falhas seguidas: a execução foi pausada. Veja o log; resolvido o problema, clique em Iniciar.",
    ),
}


class ExecutionPage(Page):
    title = "Execução"
    event_received = Signal(str, str, str)

    def __init__(self, session, dialogs, tasks, parent=None, *, engine_factory=None, timer_ms: int = 1000) -> None:
        super().__init__(session, dialogs, tasks, parent)
        self.engine_factory = engine_factory or (lambda s: LoadEngine(s.db, s.client, s.events, s.settings))
        self.runner: LoadRunner | None = None
        self.tracker: ProgressTracker | None = None
        self.last_result = None
        self._after_finish = None
        layout = QVBoxLayout(self)
        self.header = status_label()
        layout.addWidget(self.header)

        options = QGroupBox("Opções desta execução")
        form = QFormLayout(options)
        self.workers = QSpinBox()
        self.workers.setRange(1, 16)
        self.workers.setToolTip("Envios em paralelo")
        self.limit = QSpinBox()
        self.limit.setRange(0, 10_000_000)
        self.limit.setSpecialValueText("sem limite")
        self.limit.setToolTip("Piloto: processa só os N primeiros arquivos que faltam")
        self.supplier = QComboBox()
        self.supplier.setToolTip("Piloto: processa só um fornecedor")
        stop_row = QHBoxLayout()
        self.stop_enabled = QCheckBox("Parar às")
        self.stop_time = QTimeEdit(QTime(7, 0))
        self.stop_time.setDisplayFormat("HH:mm")
        self.stop_time.setEnabled(False)
        self.stop_enabled.toggled.connect(self.stop_time.setEnabled)
        stop_row.addWidget(self.stop_enabled)
        stop_row.addWidget(self.stop_time)
        stop_row.addStretch()
        form.addRow("Workers", self.workers)
        form.addRow("Limite de arquivos (piloto)", self.limit)
        form.addRow("Fornecedor (piloto)", self.supplier)
        form.addRow("Horário", stop_row)
        form.addRow("", help_label("No horário de parada, a ferramenta deixa de pegar arquivos novos e encerra limpo."))
        layout.addWidget(options)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("Iniciar")
        self.start_button.clicked.connect(self.start)
        self.pause_button = QPushButton("Pausar")
        self.pause_button.clicked.connect(self.toggle_pause)
        self.stop_button = QPushButton("Parar")
        self.stop_button.setToolTip("Parada limpa: termina os envios em andamento")
        self.stop_button.clicked.connect(self.stop)
        for button in (self.start_button, self.pause_button, self.stop_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.state = status_label()
        layout.addWidget(self.state)

        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        grid = QGridLayout()
        self.counters: dict[str, QLabel] = {}
        for column, (key, label) in enumerate(
            (("done", "Enviados"), ("failed", "Falhas"), ("pending", "Pendentes"), ("volume", "Volume"), ("speed", "Velocidade"), ("eta", "Previsão de término"))
        ):
            grid.addWidget(QLabel(label), 0, column)
            value = QLabel("—")
            value.setStyleSheet("font-weight: bold;")
            grid.addWidget(value, 1, column)
            self.counters[key] = value
        layout.addLayout(grid)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(LOG_LINES)
        layout.addWidget(self.log, 1)

        self.event_received.connect(self._append_event)
        self._listener = self.event_received.emit
        self.timer = QTimer(self)
        self.timer.setInterval(timer_ms)
        self.timer.timeout.connect(self.refresh_counters)
        self._set_running(False)

    # ---- ciclo da etapa ----------------------------------------------

    def enter(self) -> None:
        s = self.session
        carga = s.db.one("SELECT * FROM carga WHERE id = ?", (s.carga_id,))
        self.header.setText(
            f"Carga {carga['id']} — {Path(carga['arquivo_csv']).name} · pasta de destino {carga['pasta_destino_id']} · "
            f"editar após publicar: {'sim' if carga['editar_apos_publicar'] else 'não'}"
        )
        if not self.busy():
            self.workers.setValue(s.settings.workers)
            self.supplier.clear()
            self.supplier.addItem(ALL_SUPPLIERS, None)
            for key in fornecedor_keys(s.db, s.carga_id):
                self.supplier.addItem(key, key)
            self.tracker = ProgressTracker(s.db, s.carga_id)
            self.refresh_counters()

    def busy(self) -> bool:
        return self.runner is not None

    def can_advance(self) -> bool:
        return not self.busy()

    def can_back(self) -> bool:
        return not self.busy() and self.session.summary is not None

    def back(self) -> None:
        self.go.emit(self.index - 2)

    # ---- opções e confirmação ----------------------------------------

    def run_options(self) -> RunOptions:
        stop_at = None
        if self.stop_enabled.isChecked():
            t = self.stop_time.time()
            stop_at = dtime(t.hour(), t.minute())
        return RunOptions(
            workers=self.workers.value(),
            limit=self.limit.value() or None,
            fornecedor_chave=self.supplier.currentData(),
            stop_at=stop_at,
        )

    def confirmation_text(self, options: RunOptions) -> str:
        s = self.session
        est = estimate(s.db, s.carga_id, s.settings, options.workers)
        files = min(est.files, options.limit) if options.limit else est.files
        lines = [
            f"Arquivos a processar: {files}" + (f" de {est.files} (piloto)" if files != est.files else ""),
            f"Volume total pendente: {fmt_bytes(est.bytes)}",
            f"Fornecedor: {options.fornecedor_chave or 'todos'}",
            f"Workers: {options.workers}",
            f"Parar às: {options.stop_at.strftime('%H:%M') if options.stop_at else 'não'}",
            f"Tempo estimado para a carga pendente: {fmt_duration(est.parallel_s)}",
            "",
            "Os arquivos serão gravados no Fluig. Iniciar?",
        ]
        return "\n".join(lines)

    # ---- controles ---------------------------------------------------

    def start(self) -> None:
        s = self.session
        if s.client is None:
            self.dialogs.error("Sem credenciais", "Informe as credenciais e teste a conexão na etapa 1.")
            return
        options = self.run_options()
        if not self.dialogs.confirm("Iniciar a carga", self.confirmation_text(options)):
            return
        engine = self.engine_factory(s)
        self.tracker = ProgressTracker(s.db, s.carga_id)
        self.runner = LoadRunner(engine, s.carga_id, options, self)
        self.runner.finished_run.connect(self._finished)
        self.runner.failed.connect(self._failed)
        s.events.add_listener(self._listener)
        self.log.appendPlainText(f"{datetime.now():%H:%M:%S} Execução iniciada")
        self._set_running(True)
        self.runner.start()
        self.timer.start()

    def toggle_pause(self) -> None:
        if self.runner is None:
            return
        if self.pause_button.text() == "Pausar":
            self.runner.pause()
            self.pause_button.setText("Retomar")
            self.state.setText("Pausado: os envios em andamento terminam e nenhum novo começa.")
        else:
            self.runner.resume()
            self.pause_button.setText("Pausar")
            self.state.setText("Enviando…")

    def stop(self) -> None:
        if self.runner is None:
            return
        self.runner.stop()
        self.runner.resume()
        self.stop_button.setEnabled(False)
        self.pause_button.setEnabled(False)
        self.state.setText("Parando: aguardando os envios em andamento terminarem…")

    def stop_for_close(self, callback) -> None:
        """Fechar a janela durante a carga: parada limpa e depois callback (seção 7)."""
        self._after_finish = callback
        self.stop()

    def _set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.pause_button.setEnabled(running)
        self.stop_button.setEnabled(running)
        self.pause_button.setText("Pausar")
        for widget in (self.workers, self.limit, self.supplier, self.stop_enabled, self.stop_time):
            widget.setEnabled(not running and (widget is not self.stop_time or self.stop_enabled.isChecked()))
        self.state.setText("Enviando…" if running else "")
        self.changed.emit()

    def _append_event(self, nivel: str, tipo: str, mensagem: str) -> None:
        self.log.appendPlainText(f"{datetime.now():%H:%M:%S} {nivel} {tipo} {mensagem}")

    def refresh_counters(self) -> None:
        if self.tracker is None:
            return
        snap = self.tracker.snapshot()
        self.progress.setValue(snap.percent)
        self.counters["done"].setText(f"{snap.done} de {snap.total}")
        self.counters["failed"].setText(str(snap.failed))
        self.counters["pending"].setText(str(snap.pending))
        self.counters["volume"].setText(f"{fmt_bytes(snap.bytes_done)} de {fmt_bytes(snap.bytes_total)}")
        if snap.files_per_min is None:
            self.counters["speed"].setText("—")
            self.counters["eta"].setText("—")
        else:
            self.counters["speed"].setText(f"{snap.files_per_min:.0f} arq/min · {fmt_bytes(snap.bytes_per_s)}/s")
            finish = datetime.now() + timedelta(seconds=snap.eta_s)
            self.counters["eta"].setText(f"{fmt_duration(snap.eta_s)} (≈ {finish:%d/%m %H:%M})")

    # ---- fim da execução ---------------------------------------------

    def _cleanup(self) -> None:
        self.timer.stop()
        self.session.events.remove_listener(self._listener)
        if self.runner is not None:
            self.runner.wait()
            self.runner.deleteLater()
        self.runner = None
        self._set_running(False)
        self.refresh_counters()

    def _finished(self, result) -> None:
        self.last_result = result
        self._cleanup()
        path = write_execution_summary(self.session.db, result.execucao_id, self.session.reports_dir)
        kind, message = REASONS.get(result.reason, ("info", result.reason))
        counts = ", ".join(f"{k}: {v}" for k, v in sorted(result.counts.items()))
        self.log.appendPlainText(f"{datetime.now():%H:%M:%S} {message}")
        if self._after_finish is not None:
            callback, self._after_finish = self._after_finish, None
            callback()
            return
        text = f"{message}\n\nArquivos da carga: {counts}\nResumo gravado em:\n{path}"
        getattr(self.dialogs, kind)("Execução", text)

    def _failed(self, exc: Exception) -> None:
        self._cleanup()
        if self._after_finish is not None:
            callback, self._after_finish = self._after_finish, None
            callback()
            return
        self.dialogs.error("Execução não iniciada", str(exc))
