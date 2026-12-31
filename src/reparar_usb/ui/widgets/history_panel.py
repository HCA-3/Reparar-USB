"""Panel de historial de reparaciones y accesos directos a carpetas de reportes/respaldos."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from reparar_usb.agent import AgentMemoryStore


class HistoryPanel(QWidget):
    """Muestra el registro histórico de diagnósticos y reparaciones Antes/Después."""

    def __init__(
        self,
        store: AgentMemoryStore,
        reports_dir: Path,
        backups_dir: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.reports_dir = reports_dir
        self.backups_dir = backups_dir
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel("Historial de Reparaciones y Reportes")
        title.setObjectName("TitleLarge")
        top.addWidget(title, 1)

        self.show_sim_chk = QCheckBox("Incluir entrenamientos simulados")
        self.show_sim_chk.stateChanged.connect(lambda _: self.refresh())
        top.addWidget(self.show_sim_chk)

        btn_rep = QPushButton("Abrir carpeta Reportes HTML")
        btn_rep.clicked.connect(lambda: self._open_dir(self.reports_dir))
        top.addWidget(btn_rep)

        btn_bkp = QPushButton("Abrir carpeta Respaldos")
        btn_bkp.clicked.connect(lambda: self._open_dir(self.backups_dir))
        top.addWidget(btn_bkp)
        layout.addLayout(top)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Fecha", "Origen", "Dispositivo", "Tipo", "Antes -> Después", "Resultado", "Nota del Agente"]
        )
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        c_layout.addWidget(self.table)
        layout.addWidget(card, 1)

    def refresh(self) -> None:
        include_sim = self.show_sim_chk.isChecked()
        rows = self.store.list_recent_episodes(limit=60, include_simulated=include_sim)
        self.table.setRowCount(len(rows))
        for idx, ep in enumerate(rows):
            origin = "Simulado" if ep["is_simulated"] else "Real"
            sign = "+" if int(ep["health_delta"]) >= 0 else ""
            before_after = f"{ep['before_health']}% -> {ep['after_health']}% ({sign}{ep['health_delta']})"
            verdict = (
                "Exitosa"
                if ep["overall_success"]
                else ("Hardware" if ep["hardware_fault"] else "Parcial")
            )
            self.table.setItem(idx, 0, QTableWidgetItem(str(ep["created_at"])))
            self.table.setItem(idx, 1, QTableWidgetItem(origin))
            self.table.setItem(idx, 2, QTableWidgetItem(str(ep["disk_name"])))
            self.table.setItem(idx, 3, QTableWidgetItem(str(ep["media_kind"])))
            self.table.setItem(idx, 4, QTableWidgetItem(before_after))
            self.table.setItem(idx, 5, QTableWidgetItem(verdict))
            self.table.setItem(idx, 6, QTableWidgetItem(str(ep["learning_note"])))
        self.table.resizeRowsToContents()

    @staticmethod
    def _open_dir(path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(str(path))
