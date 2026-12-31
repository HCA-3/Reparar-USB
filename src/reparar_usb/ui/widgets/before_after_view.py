"""Vista comparativa visual ANTES vs. DESPUÉS con exportación de reporte HTML."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from reparar_usb.application import export_before_after_html
from reparar_usb.domain import BeforeAfterReport

from .health_gauge import HealthGauge


class BeforeAfterView(QWidget):
    """Muestra la comparación lado a lado del estado antes y después de la reparación."""

    def __init__(self, reports_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.reports_dir = reports_dir
        self._current_report: BeforeAfterReport | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Cabecera del reporte
        header_row = QHBoxLayout()
        title_box = QVBoxLayout()
        self.title_lbl = QLabel("Comparativa Antes y Después")
        self.title_lbl.setObjectName("TitleLarge")
        self.subtitle_lbl = QLabel("Ejecuta una reparación para ver la evolución detallada de tu memoria.")
        self.subtitle_lbl.setObjectName("Muted")
        title_box.addWidget(self.title_lbl)
        title_box.addWidget(self.subtitle_lbl)
        header_row.addLayout(title_box, 1)

        self.verdict_pill = QLabel("Sin reporte aún")
        self.verdict_pill.setObjectName("PillInfo")
        header_row.addWidget(self.verdict_pill)

        self.export_btn = QPushButton("Abrir / Exportar Reporte HTML")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._on_export_html)
        header_row.addWidget(self.export_btn)
        layout.addLayout(header_row)

        # Tarjetas lado a lado ANTES vs DESPUÉS
        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        self.before_card, self.before_gauge, self.before_summary = self._make_side_card("ANTES DE REPARAR")
        self.after_card, self.after_gauge, self.after_summary = self._make_side_card("DESPUÉS DE REPARAR")
        cards_row.addWidget(self.before_card, 1)
        cards_row.addWidget(self.after_card, 1)
        layout.addLayout(cards_row)

        # Nota de autoaprendizaje del agente
        self.learning_box = QFrame()
        self.learning_box.setObjectName("AlertInfo")
        lb_layout = QVBoxLayout(self.learning_box)
        self.learning_title = QLabel("Aprendizaje del Agente")
        self.learning_title.setObjectName("SectionTitle")
        self.learning_text = QLabel("Cuando finalice una reparación, aquí verás qué aprendió el agente.")
        self.learning_text.setWordWrap(True)
        self.learning_text.setStyleSheet("background: transparent;")
        lb_layout.addWidget(self.learning_title)
        lb_layout.addWidget(self.learning_text)
        layout.addWidget(self.learning_box)

        # Tabla comparativa detallada
        table_card = QFrame()
        table_card.setObjectName("Card")
        t_layout = QVBoxLayout(table_card)
        t_lbl = QLabel("Detalle Técnico Comparativo")
        t_lbl.setObjectName("SectionTitle")
        t_layout.addWidget(t_lbl)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Parámetro", "Antes", "Después"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setMinimumHeight(310)
        t_layout.addWidget(self.table)
        layout.addWidget(table_card)

        # Pasos ejecutados
        steps_card = QFrame()
        steps_card.setObjectName("Card")
        s_layout = QVBoxLayout(steps_card)
        s_lbl = QLabel("Pasos Ejecutados por el Agente")
        s_lbl.setObjectName("SectionTitle")
        s_layout.addWidget(s_lbl)

        self.steps_table = QTableWidget(0, 4)
        self.steps_table.setHorizontalHeaderLabels(["Estado", "Acción", "Resultado", "Duración"])
        self.steps_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.steps_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.steps_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.steps_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.steps_table.verticalHeader().setVisible(False)
        self.steps_table.setWordWrap(True)
        self.steps_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.steps_table.setMinimumHeight(180)
        s_layout.addWidget(self.steps_table)
        layout.addWidget(steps_card)
        layout.addStretch()

    def _make_side_card(self, label: str) -> tuple[QFrame, HealthGauge, QLabel]:
        card = QFrame()
        card.setObjectName("Card")
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 14, 16, 14)
        row.setSpacing(14)

        gauge = HealthGauge(caption=label.split()[0], size=116)
        row.addWidget(gauge)

        text_col = QVBoxLayout()
        hdr = QLabel(label)
        hdr.setObjectName("SectionTitle")
        summary = QLabel("Sin datos capturados.")
        summary.setWordWrap(True)
        summary.setStyleSheet("background: transparent; color: #334155;")
        text_col.addWidget(hdr)
        text_col.addWidget(summary, 1)
        row.addLayout(text_col, 1)
        return card, gauge, summary

    def show_report(self, report: BeforeAfterReport) -> None:
        self._current_report = report
        self.export_btn.setEnabled(True)

        before = report.before
        after = report.after
        sign = "+" if report.health_delta >= 0 else ""

        self.title_lbl.setText(f"Antes vs. Después — {before.display_title}")
        self.subtitle_lbl.setText(
            f"Reporte {report.report_id} | {report.created_at} | Tipo: {before.media_kind.value}"
            + (f" | Respaldo: {report.backup_path}" if report.backup_path else "")
        )

        if report.overall_success:
            self.verdict_pill.setText(f"REPARADA ({sign}{report.health_delta} pts)")
            self.verdict_pill.setObjectName("PillOk")
        elif report.hardware_fault_confirmed:
            self.verdict_pill.setText("DAÑO DE HARDWARE CONFIRMADO")
            self.verdict_pill.setObjectName("PillDanger")
        else:
            self.verdict_pill.setText(f"MEJORA PARCIAL ({sign}{report.health_delta} pts)")
            self.verdict_pill.setObjectName("PillWarn")
        self.verdict_pill.style().unpolish(self.verdict_pill)
        self.verdict_pill.style().polish(self.verdict_pill)

        self.before_gauge.set_score(before.health_score, "ANTES")
        self.after_gauge.set_score(after.health_score, "DESPUÉS")

        self.before_summary.setText(
            "\n".join(f"• {i}" for i in before.issues_detected) or "• Sin incidencias detectadas."
        )
        self.after_summary.setText(
            "\n".join(f"• {i}" for i in after.issues_detected) or "• Memoria sana, montada y verificada."
        )

        self.learning_text.setText(
            f"{report.agent_learning_note}\n"
            f"Recompensa de entrenamiento: {report.reward_score:.2f} | Firma: {report.diagnosis.symptom_signature}"
        )

        rows = [
            ("Salud General", f"{before.health_score}%", f"{after.health_score}%"),
            ("Letra de Unidad", f"{before.drive_letter}:" if before.drive_letter else "Sin letra", f"{after.drive_letter}:" if after.drive_letter else "Sin letra"),
            ("Sistema de Archivos", before.file_system or "RAW", after.file_system or "RAW"),
            ("Tabla de Particiones", before.partition_style, after.partition_style),
            ("Capacidad / Libre", f"{before.size_gb} GB / {before.free_gb} GB", f"{after.size_gb} GB / {after.free_gb} GB"),
            ("Solo Lectura (ReadOnly)", "Sí" if before.is_readonly else "No", "Sí" if after.is_readonly else "No"),
            ("Acceso Lectura / Escritura", f"{'OK' if before.readable else 'Fallo'} / {'OK' if before.writable else 'Fallo'}", f"{'OK' if after.readable else 'Fallo'} / {'OK' if after.writable else 'Fallo'}"),
            ("Virus Accesos Directos", "Detectado" if before.has_hidden_shortcut_malware else "Limpio", "Detectado" if after.has_hidden_shortcut_malware else "Limpio"),
            ("Velocidad Lectura / Escritura", f"{before.read_speed_mb_s} / {before.write_speed_mb_s} MB/s", f"{after.read_speed_mb_s} / {after.write_speed_mb_s} MB/s"),
            ("S.M.A.R.T. / TRIM", f"{before.smart.health_status} / TRIM={before.smart.trim_enabled}", f"{after.smart.health_status} / TRIM={after.smart.trim_enabled}"),
        ]
        self.table.setRowCount(len(rows))
        for r_idx, (param, b_val, a_val) in enumerate(rows):
            self.table.setItem(r_idx, 0, QTableWidgetItem(param))
            self.table.setItem(r_idx, 1, QTableWidgetItem(b_val))
            item_after = QTableWidgetItem(a_val)
            if b_val != a_val:
                item_after.setForeground(Qt.GlobalColor.darkGreen)
            self.table.setItem(r_idx, 2, item_after)

        self.table.resizeRowsToContents()

        self.steps_table.setRowCount(len(report.steps))
        for idx, st in enumerate(report.steps):
            self.steps_table.setItem(idx, 0, QTableWidgetItem(st.status.value.upper()))
            self.steps_table.setItem(idx, 1, QTableWidgetItem(st.title))
            self.steps_table.setItem(idx, 2, QTableWidgetItem(st.message))
            self.steps_table.setItem(idx, 3, QTableWidgetItem(f"{st.duration_sec}s"))
        self.steps_table.resizeRowsToContents()

    def _on_export_html(self) -> None:
        if not self._current_report:
            return
        try:
            path = export_before_after_html(self._current_report, self.reports_dir)
            os.startfile(str(path))
        except Exception as exc:
            QMessageBox.warning(self, "Error al exportar", f"No se pudo abrir el reporte HTML: {exc}")
