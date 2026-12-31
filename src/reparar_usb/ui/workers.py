"""Hilos en segundo plano (QThread) para mantener la interfaz siempre fluida."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QThread, Signal


class TaskWorker(QThread):
    """Ejecuta una función arbitraria en segundo plano emitiendo logs, progreso %, alertas y resultado."""

    log_signal = Signal(str)
    progress_signal = Signal(int)
    stage_progress_signal = Signal(int, str)
    problem_signal = Signal(str, str, str)
    result_signal = Signal(object)
    error_signal = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            result = self._fn(
                *self._args,
                **self._kwargs,
            )
            self.result_signal.emit(result)
        except Exception as exc:
            self.error_signal.emit(str(exc))
