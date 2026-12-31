"""Widget Chatbot interactivo del Agente HCA-3 con burbujas, alertas de problemas y progreso %."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from reparar_usb.domain import AgentStats, DiagnosisResult, DriveSnapshot, RepairPlan


class ProcessProgressBar(QFrame):
    """Barra de progreso limpia con etiqueta de estado y porcentaje grande siempre visible."""

    def __init__(self, initial_text: str = "En espera", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        col = QVBoxLayout(self)
        col.setContentsMargins(12, 10, 12, 10)
        col.setSpacing(6)

        top = QHBoxLayout()
        self.stage_lbl = QLabel(initial_text)
        self.stage_lbl.setStyleSheet("font-weight: 600; color: #1e293b; background: transparent;")
        self.stage_lbl.setWordWrap(True)

        self.pct_lbl = QLabel("0%")
        self.pct_lbl.setStyleSheet(
            "font-size: 16px; font-weight: 800; color: #2563eb; background: transparent;"
        )
        top.addWidget(self.stage_lbl, 1)
        top.addWidget(self.pct_lbl)
        col.addLayout(top)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setFormat("%p%")
        self.bar.setTextVisible(True)
        self.bar.setFixedHeight(20)
        col.addWidget(self.bar)

    def set_progress(self, percent: int, stage_text: str | None = None, state: str = "normal") -> None:
        val = max(0, min(100, int(percent)))
        self.bar.setValue(val)
        self.pct_lbl.setText(f"{val}%")
        if stage_text is not None:
            self.stage_lbl.setText(stage_text)

        color_map = {
            "normal": "#2563eb",
            "success": "#16a34a",
            "warning": "#d97706",
            "error": "#dc2626",
        }
        color = color_map.get(state, "#2563eb")
        self.pct_lbl.setStyleSheet(
            f"font-size: 16px; font-weight: 800; color: {color}; background: transparent;"
        )
        self.bar.setStyleSheet(
            f"QProgressBar {{ border: 1px solid #cbd5e1; border-radius: 8px; background: #e2e8f0; "
            f"text-align: center; font-weight: 700; color: #0f172a; }}"
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 7px; }}"
        )


class AgentChatWidget(QFrame):
    """Interfaz conversacional tipo Chatbot para el Agente de Diagnóstico y Reparación."""

    quick_action_requested = Signal(str)  # "repair" | "fake_test" | "train" | "sync_online" | "diagnose"

    def __init__(
        self,
        context_provider: Callable[[], tuple[DriveSnapshot | None, DiagnosisResult | None, RepairPlan | None, AgentStats]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._context_provider = context_provider
        self._build_ui()
        self.add_agent_message(
            "¡Hola! Soy el Agente Inteligente de Reparar-USB (HCA-3).\n"
            "Conecta una memoria o pregúntame qué le ocurre, cómo repararla o si presenta daño físico. "
            "Si surge cualquier problema durante un proceso, te lo explicaré aquí paso a paso.",
            kind="info",
        )

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        # Cabecera del Chatbot
        hdr = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel("Chat del Agente Inteligente")
        title.setObjectName("SectionTitle")
        sub = QLabel("Asistente conversacional de diagnóstico, alertas de problemas y progreso en vivo")
        sub.setObjectName("Muted")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        hdr.addLayout(title_box, 1)

        self.bot_status_pill = QLabel("En línea • Listo")
        self.bot_status_pill.setObjectName("PillOk")
        hdr.addWidget(self.bot_status_pill)

        clear_btn = QPushButton("Limpiar chat")
        clear_btn.setFixedHeight(28)
        clear_btn.clicked.connect(self.clear_messages)
        hdr.addWidget(clear_btn)
        layout.addLayout(hdr)

        # Barra de progreso porcentual siempre visible
        self.progress_widget = ProcessProgressBar("Listo para diagnosticar o reparar")
        layout.addWidget(self.progress_widget)

        # Área de conversación con burbujas
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(270)
        self.scroll.setStyleSheet("QScrollArea { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; }")

        self.messages_container = QWidget()
        self.messages_container.setStyleSheet("background: #f8fafc;")
        self.messages_layout = QVBoxLayout(self.messages_container)
        self.messages_layout.setContentsMargins(12, 12, 12, 12)
        self.messages_layout.setSpacing(8)
        self.messages_layout.addStretch()
        self.scroll.setWidget(self.messages_container)
        layout.addWidget(self.scroll, 1)

        # Botones rápidos de conversación
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        quick_prompts = [
            ("¿Qué tiene esta memoria?", "¿Qué tiene esta memoria?"),
            ("¿Es daño físico?", "¿Es daño físico o reparable?"),
            ("Ver plan", "Explícame el plan de reparación"),
            ("Estado del agente", "¿Cuánto has aprendido?"),
        ]
        for label, prompt_text in quick_prompts:
            chip = QPushButton(label)
            chip.setFixedHeight(28)
            chip.setStyleSheet(
                "QPushButton { background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; "
                "border-radius: 14px; padding: 2px 10px; font-size: 12px; font-weight: 600; }"
                "QPushButton:hover { background: #dbeafe; }"
            )
            chip.clicked.connect(lambda _checked=False, p=prompt_text: self._send_user_text(p))
            chips_row.addWidget(chip)
        chips_row.addStretch()
        layout.addLayout(chips_row)

        # Entrada de texto del usuario
        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("Pregúntale al agente (ej: '¿por qué está en RAW?', 'reparar', 'entrenar')...")
        self.input_edit.setStyleSheet(
            "QLineEdit { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px 10px; }"
            "QLineEdit:focus { border: 2px solid #2563eb; }"
        )
        self.input_edit.returnPressed.connect(self._on_send_clicked)
        input_row.addWidget(self.input_edit, 1)

        self.send_btn = QPushButton("Enviar")
        self.send_btn.setObjectName("PrimaryBtn")
        self.send_btn.clicked.connect(self._on_send_clicked)
        input_row.addWidget(self.send_btn)
        layout.addLayout(input_row)

    def set_bot_status(self, text: str, pill_style: str = "PillOk") -> None:
        self.bot_status_pill.setText(text)
        self.bot_status_pill.setObjectName(pill_style)
        self.bot_status_pill.style().unpolish(self.bot_status_pill)
        self.bot_status_pill.style().polish(self.bot_status_pill)

    def update_progress(self, percent: int, stage_text: str | None = None, state: str = "normal") -> None:
        self.progress_widget.set_progress(percent, stage_text, state=state)
        if state == "error":
            self.set_bot_status(f"Problema detectado ({percent}%)", "PillDanger")
        elif state == "warning":
            self.set_bot_status(f"Advertencia ({percent}%)", "PillWarn")
        elif percent >= 100 and state == "success":
            self.set_bot_status("Completado (100%)", "PillOk")
        elif 0 < percent < 100:
            self.set_bot_status(f"Procesando {percent}%...", "PillInfo")
        else:
            self.set_bot_status("En línea • Listo", "PillOk")

    def add_user_message(self, text: str) -> None:
        self._append_bubble(sender="Tú", text=text, is_user=True, kind="user")

    def add_agent_message(self, text: str, kind: str = "normal") -> None:
        """Agrega un mensaje del agente. kind: normal | info | success | warning | error."""
        sender_map = {
            "normal": "Agente HCA-3",
            "info": "Agente HCA-3",
            "success": "Agente HCA-3 • Éxito",
            "warning": "Agente HCA-3 • Advertencia",
            "error": "Agente HCA-3 • Problema Detectado",
        }
        self._append_bubble(
            sender=sender_map.get(kind, "Agente HCA-3"),
            text=text,
            is_user=False,
            kind=kind,
        )

    def add_problem_message(self, title: str, detail: str, suggestion: str = "") -> None:
        """Muestra una burbuja de problema/error claramente destacada en el chat."""
        parts = [f"Problema: {title}", detail]
        if suggestion:
            parts.append(f"Recomendación del agente: {suggestion}")
        self.add_agent_message("\n".join(parts), kind="error")

    def clear_messages(self) -> None:
        while self.messages_layout.count() > 1:
            item = self.messages_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.add_agent_message("Chat reiniciado. Estoy listo para ayudarte con tu memoria.", kind="info")

    def _append_bubble(self, sender: str, text: str, is_user: bool, kind: str) -> None:
        row_widget = QWidget()
        row_widget.setStyleSheet("background: transparent;")
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)

        bubble = QFrame()
        bubble.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        bubble.setMaximumWidth(640)

        styles = {
            "user": "background: #2563eb; color: #ffffff; border-radius: 12px; border: none;",
            "normal": "background: #ffffff; color: #0f172a; border-radius: 12px; border: 1px solid #e2e8f0;",
            "info": "background: #eff6ff; color: #0f172a; border-radius: 12px; border: 1px solid #bfdbfe;",
            "success": "background: #f0fdf4; color: #14532d; border-radius: 12px; border: 1px solid #86efac;",
            "warning": "background: #fffbeb; color: #78350f; border-radius: 12px; border: 1px solid #fcd34d;",
            "error": "background: #fef2f2; color: #7f1d1d; border-radius: 12px; border: 2px solid #f87171;",
        }
        bubble.setStyleSheet(f"QFrame {{ {styles.get(kind, styles['normal'])} }}")

        b_col = QVBoxLayout(bubble)
        b_col.setContentsMargins(12, 8, 12, 8)
        b_col.setSpacing(3)

        stamp = datetime.now().strftime("%H:%M:%S")
        meta_color = "#dbeafe" if is_user else ("#b91c1c" if kind == "error" else "#64748b")
        meta = QLabel(f"{sender} • {stamp}")
        meta.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {meta_color}; background: transparent; border: none;")
        b_col.addWidget(meta)

        body_color = "#ffffff" if is_user else ("#7f1d1d" if kind == "error" else "#0f172a")
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setStyleSheet(f"font-size: 13px; color: {body_color}; background: transparent; border: none;")
        b_col.addWidget(body)

        if is_user:
            row.addStretch()
            row.addWidget(bubble)
        else:
            row.addWidget(bubble)
            row.addStretch()

        insert_pos = max(0, self.messages_layout.count() - 1)
        self.messages_layout.insertWidget(insert_pos, row_widget)

        # Desplazar automáticamente al final
        vbar = self.scroll.verticalScrollBar()
        vbar.setValue(vbar.maximum() + 200)

    def _on_send_clicked(self) -> None:
        text = self.input_edit.text().strip()
        if not text:
            return
        self.input_edit.clear()
        self._send_user_text(text)

    def _send_user_text(self, text: str) -> None:
        self.add_user_message(text)
        reply, kind, action = self.generate_reply(text)
        self.add_agent_message(reply, kind=kind)
        if action:
            self.quick_action_requested.emit(action)

    def generate_reply(self, user_text: str) -> tuple[str, str, str | None]:
        """Genera una respuesta conversacional contextual del agente local."""
        q = user_text.lower().strip()
        drive, diag, plan, stats = self._context_provider()

        if any(k in q for k in ("privacidad", "datos", "robar", "extraer", "subir")):
            return (
                "Tranquilo: Reparar-USB NO extrae ni envía ningún archivo ni dato personal de tus memorias. "
                "Cuando activas internet, únicamente descargo documentación técnica oficial de Microsoft Learn y "
                "catálogo público de fabricantes USB para entrenarme y diagnosticar mejor.",
                "info",
                None,
            )

        if any(k in q for k in ("aprendido", "nivel", "experiencia", "estadistica", "entrenamiento")):
            return (
                f"Mi nivel actual es '{stats.experience_level}'. "
                f"He analizado {stats.total_episodes} casos ({stats.real_episodes} reales y {stats.simulated_episodes} simulados) "
                f"con una tasa de éxito del {stats.success_rate}%. Conozco {stats.known_signatures} firmas de fallas, "
                f"{stats.online_knowledge_count} referencias técnicas online y {stats.usb_vendors_cached} fabricantes USB.",
                "info",
                None,
            )

        if "entrenar" in q and "internet" not in q:
            return (
                "Voy a abrir una sesión de entrenamiento en el laboratorio simulado para mejorar mi precisión sin tocar tus discos reales.",
                "info",
                "train",
            )

        if any(k in q for k in ("internet", "descargar conocimiento", "actualizar agente")):
            return (
                "Iniciando consulta segura a fuentes técnicas oficiales (Microsoft Learn y USB IDs) para reforzar mi base local.",
                "info",
                "sync_online",
            )

        if drive is None or diag is None:
            return (
                "Aún no has seleccionado ninguna memoria. Conecta tu USB, SD o SSD y haz clic sobre ella en el panel izquierdo para diagnosticarla.",
                "warning",
                None,
            )

        if any(k in q for k in ("hardware", "fisico", "físico", "dañada", "muerta", "sirve")):
            if diag.is_hardware_failure:
                return (
                    f"Sí, detecté indicadores críticos de DAÑO FÍSICO en '{drive.friendly_name}': {diag.summary}\n"
                    f"Detalle: {diag.technical_details}\n"
                    "Por seguridad bloqueé el formateo y las escrituras pesadas para no agravar el fallo.",
                    "error",
                    None,
                )
            return (
                f"Buenas noticias: '{drive.friendly_name}' NO muestra signos críticos de daño físico de hardware. "
                f"Diagnóstico actual: {diag.summary} (Confianza: {int(diag.confidence * 100)}%). "
                "Es un caso manejable por software.",
                "success",
                None,
            )

        if any(k in q for k in ("plan", "pasos", "como reparar", "cómo reparar", "solucion", "solución")):
            if plan and plan.actions:
                steps_txt = "\n".join(
                    f"{i + 1}. {a.title} ({a.risk.value} — éxito est. {int(a.estimated_success_prob * 100)}%)"
                    for i, a in enumerate(plan.actions)
                )
                return (
                    f"Este es mi plan recomendado para '{drive.friendly_name}':\n{steps_txt}\n"
                    + ("Antes de cualquier formateo te pediré confirmación y ofreceré respaldo rápido." if plan.requires_destructive_confirmation else "Todos los pasos son seguros y no destructivos."),
                    "info",
                    None,
                )
            return (
                f"No hay acciones destructivas habilitadas para '{drive.friendly_name}'. "
                + (plan.blocked_reason if plan and plan.blocked_reason else "La memoria se encuentra saludable."),
                "warning" if (plan and plan.blocked_reason) else "success",
                None,
            )

        if any(k in q for k in ("falsa", "fake", "capacidad real")):
            return (
                f"Puedo verificar la capacidad física real de '{drive.friendly_name}' escribiendo y validando bloques SHA-256 sin borrar tus archivos actuales.",
                "info",
                "fake_test",
            )

        if any(k in q for k in ("reparar", "arreglar", "solucionar")) and "?" not in q:
            return (
                f"Perfecto, iniciaré el flujo de reparación guiado para '{drive.friendly_name}'.",
                "info",
                "repair",
            )

        # Respuesta por defecto: diagnóstico completo de la memoria seleccionada
        issues_txt = (
            "\nHallazgos: " + "; ".join(drive.issues_detected)
            if drive.issues_detected
            else "\nNo se detectaron fallas activas."
        )
        kind = "error" if diag.is_hardware_failure else ("warning" if drive.health_score < 80 else "success")
        return (
            f"Análisis de '{drive.friendly_name}' (Salud actual: {drive.health_score}%):\n"
            f"• Diagnóstico: {diag.summary}\n"
            f"• Explicación: {diag.technical_details}"
            f"{issues_txt}\n"
            f"• Confianza del agente: {int(diag.confidence * 100)}% (casos previos similares: {diag.learned_from_cases}).",
            kind,
            None,
        )
