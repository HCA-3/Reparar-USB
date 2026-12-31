"""Punto de entrada principal de la aplicación de escritorio Reparar-USB."""

from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from reparar_usb.application import RepairOrchestrator
from reparar_usb.config import ConsentManager, get_settings, resolve_asset_path
from reparar_usb.ui import APP_STYLESHEET, ConsentDialog, MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Reparar-USB")
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)

    icon_path = resolve_asset_path("logo_hca3_icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    settings = get_settings()
    consent_manager = ConsentManager(settings.data_dir)
    show_tutorial_on_start = False

    if consent_manager.needs_acceptance():
        dlg = ConsentDialog(current_consent=consent_manager.load(), is_first_run=True)
        if not dlg.exec():
            return 0
        consent_manager.save(dlg.result_consent())
        show_tutorial_on_start = dlg.show_tutorial_after

    orchestrator = RepairOrchestrator(settings)
    window = MainWindow(orchestrator, consent_manager=consent_manager)
    window.show()

    if show_tutorial_on_start:
        QTimer.singleShot(250, window.open_tutorial)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
