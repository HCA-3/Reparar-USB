"""Pruebas del exportador de reportes Antes vs. Después en HTML y detección de comandos online."""

from pathlib import Path

from reparar_usb.agent.online_knowledge import OnlineKnowledgeResearcher
from reparar_usb.application import export_before_after_html
from reparar_usb.domain import (
    BeforeAfterReport,
    DiagnosisResult,
    DriveSnapshot,
    FailureCategory,
    MediaKind,
    RepairStepResult,
    RepairStrategyId,
    StepStatus,
)


def test_export_before_after_html(tmp_path: Path) -> None:
    before = DriveSnapshot(
        disk_number=2,
        friendly_name="SanDisk 64GB",
        media_kind=MediaKind.USB,
        size_bytes=64 * 1024**3,
        drive_letter="E",
        file_system="RAW",
        health_score=30,
        issues_detected=["Sistema de archivos RAW"],
    )
    after = DriveSnapshot(
        disk_number=2,
        friendly_name="SanDisk 64GB",
        media_kind=MediaKind.USB,
        size_bytes=64 * 1024**3,
        free_bytes=63 * 1024**3,
        drive_letter="E",
        file_system="exFAT",
        readable=True,
        writable=True,
        health_score=100,
        issues_detected=[],
    )
    diag = DiagnosisResult(
        category=FailureCategory.RAW_OR_CORRUPT_PARTITION,
        is_hardware_failure=False,
        severity="Alta",
        summary="Sistema de archivos RAW.",
        technical_details="Reconstruido en exFAT.",
        symptom_signature="usb|raw_fs",
        confidence=0.9,
        agent_reasoning="Regla RAW.",
    )
    report = BeforeAfterReport(
        report_id="REP-TEST01",
        before=before,
        after=after,
        diagnosis=diag,
        steps=[
            RepairStepResult(
                strategy_id=RepairStrategyId.REBUILD_PARTITION_AND_FORMAT,
                title="Reconstruir partición",
                status=StepStatus.SUCCESS,
                message="Formateado OK",
                duration_sec=4.2,
            )
        ],
        overall_success=True,
        health_delta=70,
        reward_score=0.95,
        agent_learning_note="Estrategia reforzada.",
    )

    html_file = export_before_after_html(report, tmp_path)
    assert html_file.exists()
    content = html_file.read_text(encoding="utf-8")
    assert "Antes vs. Después" in content
    assert "SanDisk 64GB" in content
    assert "30%" in content
    assert "100%" in content
    assert "REPARACIÓN EXITOSA" in content


def test_online_command_extractor_only_keeps_safe_commands() -> None:
    strat, cmds = OnlineKnowledgeResearcher._extract_safe_commands_and_strategy(
        "Use Optimize-Volume ReTrim and DisableDeleteNotify for SSD TRIM maintenance",
        RepairStrategyId.REPAIR_VOLUME_CHKDSK,
    )
    assert strat == RepairStrategyId.OPTIMIZE_SSD_TRIM
    assert any("Optimize-Volume" in c for c in cmds)
    assert any("fsutil" in c for c in cmds)
