"""Punto de entrada principal de la aplicación de escritorio Reparar-USB."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from reparar_usb.application import RepairOrchestrator
from reparar_usb.config import get_settings
from reparar_usb.ui import APP_STYLESHEET, MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Reparar-USB")
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)

    settings = get_settings()
    orchestrator = RepairOrchestrator(settings)

    window = MainWindow(orchestrator)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
