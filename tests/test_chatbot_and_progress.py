"""Pruebas del Chatbot del Agente, alertas de problemas y barra de progreso porcentual."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from reparar_usb.domain import (
    AgentStats,
    DiagnosisResult,
    DriveSnapshot,
    FailureCategory,
    MediaKind,
    RepairPlan,
)
from reparar_usb.ui.widgets import AgentChatWidget, ProcessProgressBar


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_process_progress_bar_updates_percentage_and_states() -> None:
    _ensure_qapp()
    pb = ProcessProgressBar("Esperando")
    assert pb.pct_lbl.text() == "0%"

    pb.set_progress(47, "Reparando volumen...", state="normal")
    assert pb.pct_lbl.text() == "47%"
    assert pb.bar.value() == 47
    assert "Reparando" in pb.stage_lbl.text()

    pb.set_progress(100, "Error detectado", state="error")
    assert pb.pct_lbl.text() == "100%"
    assert pb.bar.value() == 100


def test_agent_chatbot_replies_and_problem_alerts() -> None:
    _ensure_qapp()

    hw_drive = DriveSnapshot(
        disk_number=3,
        friendly_name="USB Generica 0B",
        media_kind=MediaKind.USB,
        size_bytes=0,
        no_media=True,
        health_score=5,
        issues_detected=["Capacidad 0 bytes"],
    )
    hw_diag = DiagnosisResult(
        category=FailureCategory.HARDWARE_NO_MEDIA,
        is_hardware_failure=True,
        severity="Crítica (Hardware)",
        summary="Fallo físico probable: 0 bytes.",
        technical_details="Controlador sin comunicación con NAND.",
        symptom_signature="usb|no_media",
        confidence=0.95,
        agent_reasoning="Regla hardware.",
    )
    plan = RepairPlan(diagnosis=hw_diag, blocked_reason="Daño físico confirmado.")
    stats = AgentStats(total_episodes=25, real_episodes=5, simulated_episodes=20, success_rate=92.0, experience_level="Técnico Intermedio")

    chat = AgentChatWidget(context_provider=lambda: (hw_drive, hw_diag, plan, stats))

    # Pregunta sobre daño físico
    reply_hw, kind_hw, _ = chat.generate_reply("¿Es daño físico?")
    assert kind_hw == "error"
    assert "DAÑO FÍSICO" in reply_hw

    # Pregunta sobre privacidad
    reply_priv, kind_priv, _ = chat.generate_reply("¿Vas a extraer mis datos?")
    assert kind_priv == "info"
    assert "NO extrae" in reply_priv

    # Pregunta sobre experiencia del agente
    reply_stats, _, _ = chat.generate_reply("¿Cuánto has aprendido?")
    assert "Técnico Intermedio" in reply_stats
    assert "25" in reply_stats

    # Alerta de problema y porcentaje
    before_count = chat.messages_layout.count()
    chat.add_problem_message("Bloqueo NAND", "No permite escribir.", "Reemplazar memoria.")
    assert chat.messages_layout.count() == before_count + 1

    chat.update_progress(72, "Verificando integridad...", state="normal")
    assert chat.progress_widget.pct_lbl.text() == "72%"
    assert "72%" in chat.bot_status_pill.text()


def test_drive_volume_label_appears_prominently() -> None:
    named = DriveSnapshot(
        disk_number=2,
        friendly_name="Kingston DataTraveler 3.0",
        media_kind=MediaKind.USB,
        drive_letter="E",
        volume_label="MI_USB_TRABAJO",
    )
    assert named.preferred_name == "MI_USB_TRABAJO"
    assert "MI_USB_TRABAJO" in named.display_title
    assert "Kingston DataTraveler 3.0" in named.display_title

    unnamed = DriveSnapshot(
        disk_number=3,
        friendly_name="SanDisk Ultra",
        media_kind=MediaKind.USB,
        drive_letter="F",
        volume_label="",
    )
    assert unnamed.preferred_name == "SanDisk Ultra"
    assert "SanDisk Ultra" in unnamed.display_title
