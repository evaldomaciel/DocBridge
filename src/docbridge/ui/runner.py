"""Execução da carga numa thread própria; progresso e fim chegam à janela por sinais."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from docbridge.engine import LoadEngine, RunOptions


class LoadRunner(QThread):
    progress = Signal(object)  # dict status -> quantidade
    finished_run = Signal(object)  # RunResult
    failed = Signal(object)  # Exception

    def __init__(self, engine: LoadEngine, carga_id: int, options: RunOptions, parent=None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.carga_id = carga_id
        self.options = options

    def run(self) -> None:
        try:
            result = self.engine.run(self.carga_id, self.options, on_progress=self.progress.emit)
        except Exception as exc:  # erro antes de começar (ex.: conflitos sem decisão) ou inesperado
            self.failed.emit(exc)
        else:
            self.finished_run.emit(result)

    def pause(self) -> None:
        self.engine.pause()

    def resume(self) -> None:
        self.engine.resume()

    def stop(self) -> None:
        self.engine.request_stop()
