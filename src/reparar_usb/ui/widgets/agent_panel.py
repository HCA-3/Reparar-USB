"""Panel del Centro del Agente Inteligente: métricas, laboratorio de entrenamiento y aprendizaje online."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from reparar_usb.agent import AgentMemoryStore
from reparar_usb.domain import AgentStats

from .agent_chat import ProcessProgressBar


class AgentPanel(QWidget):
    """Muestra la evolución del agente, su base aprendida y controles de entrenamiento local/online."""

    train_requested = Signal(int)
    sync_online_requested = Signal()

    def __init__(self, store: AgentMemoryStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self._build_ui()
        self.refresh_stats()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        hdr = QLabel("Agente Autónomo de Diagnóstico y Autoaprendizaje")
        hdr.setObjectName("TitleLarge")
        sub = QLabel(
            "El agente opera principalmente de forma local (SQLite), aprende de cada memoria real que repara, "
            "puede entrenarse en su laboratorio simulado y descargar conocimiento oficial de internet cuando lo necesite."
        )
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        layout.addWidget(hdr)
        layout.addWidget(sub)

        # Tarjetas de métricas del agente
        grid = QGridLayout()
        grid.setSpacing(10)
        self.val_level = self._stat_card(grid, 0, 0, "Nivel del Agente", "Aprendiz")
        self.val_cases = self._stat_card(grid, 0, 1, "Episodios Totales", "0 (0 reales / 0 sim)")
        self.val_rate = self._stat_card(grid, 0, 2, "Tasa de Éxito", "0%")
        self.val_sigs = self._stat_card(grid, 1, 0, "Patrones Aprendidos", "0 firmas")
        self.val_online = self._stat_card(grid, 1, 1, "Conocimiento Online", "0 docs verificados")
        self.val_vendors = self._stat_card(grid, 1, 2, "Fabricantes USB en Caché", "0 VIDs")
        layout.addLayout(grid)

        # Controles de entrenamiento
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        c_layout = QVBoxLayout(ctrl_card)
        c_layout.setSpacing(10)

        row = QHBoxLayout()
        row.addWidget(QLabel("Escenarios de laboratorio:"))
        self.episodes_spin = QSpinBox()
        self.episodes_spin.setRange(5, 200)
        self.episodes_spin.setSingleStep(5)
        self.episodes_spin.setValue(20)
        row.addWidget(self.episodes_spin)

        self.train_btn = QPushButton("Entrenar Agente en Laboratorio (Local)")
        self.train_btn.setObjectName("PrimaryBtn")
        self.train_btn.clicked.connect(lambda: self.train_requested.emit(self.episodes_spin.value()))
        row.addWidget(self.train_btn)

        self.sync_btn = QPushButton("Descargar Conocimiento y Entrenar desde Internet")
        self.sync_btn.setObjectName("SuccessBtn")
        self.sync_btn.clicked.connect(self.sync_online_requested.emit)
        row.addWidget(self.sync_btn)
        row.addStretch()
        c_layout.addLayout(row)

        self.progress = ProcessProgressBar("Listo para entrenar al agente")
        c_layout.addWidget(self.progress)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(130)
        self.log_box.setPlaceholderText("Registro de entrenamiento y descarga de conocimiento del agente...")
        c_layout.addWidget(self.log_box)
        layout.addWidget(ctrl_card)

        # Tabla de estrategias aprendidas
        tbl_card = QFrame()
        tbl_card.setObjectName("Card")
        t_layout = QVBoxLayout(tbl_card)
        t_title = QLabel("Conocimiento Aprendido por Firma de Síntomas (Modelo Bayesiano)")
        t_title.setObjectName("SectionTitle")
        t_layout.addWidget(t_title)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Firma de Síntomas", "Estrategia", "Éxitos", "Fallos", "Prob. Éxito"]
        )
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        t_layout.addWidget(self.table)
        layout.addWidget(tbl_card, 1)

    def _stat_card(self, grid: QGridLayout, row: int, col: int, title: str, initial: str) -> QLabel:
        card = QFrame()
        card.setObjectName("Card")
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 10, 14, 10)
        lbl_t = QLabel(title)
        lbl_t.setObjectName("Muted")
        lbl_v = QLabel(initial)
        lbl_v.setStyleSheet("font-size: 16px; font-weight: 700; color: #0f172a; background: transparent;")
        box.addWidget(lbl_t)
        box.addWidget(lbl_v)
        grid.addWidget(card, row, col)
        return lbl_v

    def set_busy(self, busy: bool) -> None:
        self.train_btn.setEnabled(not busy)
        self.sync_btn.setEnabled(not busy)
        self.episodes_spin.setEnabled(not busy)

    def append_log(self, text: str) -> None:
        self.log_box.appendPlainText(text)

    def set_progress(self, value: int, stage_text: str | None = None, state: str = "normal") -> None:
        self.progress.set_progress(value, stage_text, state=state)

    def refresh_stats(self) -> None:
        stats: AgentStats = self.store.get_stats()
        self.val_level.setText(stats.experience_level)
        self.val_cases.setText(
            f"{stats.total_episodes} ({stats.real_episodes} reales / {stats.simulated_episodes} sim)"
        )
        self.val_rate.setText(f"{stats.success_rate}%")
        self.val_sigs.setText(f"{stats.known_signatures} firmas")
        self.val_online.setText(f"{stats.online_knowledge_count} docs")
        self.val_vendors.setText(f"{stats.usb_vendors_cached} fabricantes")

        rows = self.store.list_top_learned_strategies(limit=25)
        self.table.setRowCount(len(rows))
        for idx, item in enumerate(rows):
            self.table.setItem(idx, 0, QTableWidgetItem(str(item["symptom_signature"])))
            self.table.setItem(idx, 1, QTableWidgetItem(str(item["strategy_id"])))
            self.table.setItem(idx, 2, QTableWidgetItem(str(item["successes"])))
            self.table.setItem(idx, 3, QTableWidgetItem(str(item["failures"])))
            prob_pct = f"{round(float(item['prob']) * 100, 1)}%"
            self.table.setItem(idx, 4, QTableWidgetItem(prob_pct))
        self.table.resizeRowsToContents()
