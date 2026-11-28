"""Trabalho fora da thread da janela (seção 3): a janela só recebe o resultado por sinal."""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

Done = Callable[[Any], None]
Failed = Callable[[Exception], None]


class _Job(QRunnable):
    def __init__(self, runner: "TaskRunner", job_id: int, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.runner = runner
        self.job_id = job_id
        self.fn = fn

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as exc:  # o erro volta para a janela, que decide a mensagem
            self.runner._failed.emit(self.job_id, exc)
        else:
            self.runner._done.emit(self.job_id, result)


class TaskRunner(QObject):
    """run(fn, on_done, on_error): fn roda numa thread do pool; os callbacks, na thread da janela.

    Com synchronous=True (testes), fn e callbacks rodam na hora, na mesma thread.
    """

    _done = Signal(int, object)
    _failed = Signal(int, object)
    busy_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None, *, synchronous: bool = False) -> None:
        super().__init__(parent)
        self.synchronous = synchronous
        self._pool = QThreadPool(self)
        self._callbacks: dict[int, tuple[Done, Failed | None]] = {}
        self._next_id = 0
        self._done.connect(self._on_done)
        self._failed.connect(self._on_failed)

    @property
    def busy(self) -> bool:
        return bool(self._callbacks)

    def run(self, fn: Callable[[], Any], on_done: Done, on_error: Failed | None = None) -> None:
        if self.synchronous:
            try:
                result = fn()
            except Exception as exc:
                if on_error is None:
                    raise
                on_error(exc)
            else:
                on_done(result)
            return
        self._next_id += 1
        self._callbacks[self._next_id] = (on_done, on_error)
        if len(self._callbacks) == 1:
            self.busy_changed.emit(True)
        self._pool.start(_Job(self, self._next_id, fn))

    def _pop(self, job_id: int) -> tuple[Done, Failed | None]:
        callbacks = self._callbacks.pop(job_id)
        if not self._callbacks:
            self.busy_changed.emit(False)
        return callbacks

    @Slot(int, object)
    def _on_done(self, job_id: int, result: Any) -> None:
        on_done, _ = self._pop(job_id)
        on_done(result)

    @Slot(int, object)
    def _on_failed(self, job_id: int, exc: Exception) -> None:
        _, on_error = self._pop(job_id)
        if on_error is None:
            raise exc
        on_error(exc)

    def wait(self) -> None:
        self._pool.waitForDone()
