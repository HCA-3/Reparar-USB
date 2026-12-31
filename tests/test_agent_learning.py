"""Pruebas del agente de diagnóstico, detección de hardware y autoaprendizaje en SQLite."""

from pathlib import Path

from reparar_usb.agent import AgentMemoryStore, AgentTrainingLab, DiagnosticAgent
from reparar_usb.domain import DriveSnapshot, FailureCategory, MediaKind, SmartTelemetry
from reparar_usb.infrastructure.drive_detector import compute_health_score


def test_agent_detects_hardware_no_media_and_blocks_destructive(tmp_path: Path) -> None:
    store = AgentMemoryStore(tmp_path / "agent.db")
    agent = DiagnosticAgent(store)

    dead_usb = DriveSnapshot(
        disk_number=3,
        friendly_name="Generic USB 0B",
        media_kind=MediaKind.USB,
        size_bytes=0,
        no_media=True,
        operational_status="No Media",
    )
    dead_usb.health_score, dead_usb.issues_detected = compute_health_score(dead_usb)

    diag = agent.diagnose(dead_usb)
    plan = agent.build_repair_plan(dead_usb, diag)

    assert diag.is_hardware_failure is True
    assert diag.category == FailureCategory.HARDWARE_NO_MEDIA
    assert plan.blocked_reason != ""
    assert plan.requires_destructive_confirmation is False


def test_agent_detects_smart_critical_ssd(tmp_path: Path) -> None:
    store = AgentMemoryStore(tmp_path / "agent.db")
    agent = DiagnosticAgent(store)

    bad_ssd = DriveSnapshot(
        disk_number=1,
        friendly_name="Old SSD 240GB",
        media_kind=MediaKind.SSD,
        size_bytes=240 * 1024**3,
        allocated_bytes=240 * 1024**3,
        drive_letter="D",
        file_system="NTFS",
        smart=SmartTelemetry(
            supported=True,
            health_status="Unhealthy",
            wear_percent=99,
            read_errors_total=120,
        ),
    )
    bad_ssd.health_score, bad_ssd.issues_detected = compute_health_score(bad_ssd)

    diag = agent.diagnose(bad_ssd)
    assert diag.is_hardware_failure is True
    assert diag.category == FailureCategory.HARDWARE_SMART_CRITICAL


def test_agent_plans_non_destructive_for_shortcut_malware(tmp_path: Path) -> None:
    store = AgentMemoryStore(tmp_path / "agent.db")
    agent = DiagnosticAgent(store)

    infected = DriveSnapshot(
        disk_number=2,
        friendly_name="Kingston 32GB",
        media_kind=MediaKind.USB,
        size_bytes=32 * 1024**3,
        allocated_bytes=32 * 1024**3,
        drive_letter="E",
        file_system="FAT32",
        has_hidden_shortcut_malware=True,
        suspicious_files_count=5,
        readable=True,
        writable=True,
    )
    infected.health_score, infected.issues_detected = compute_health_score(infected)

    diag = agent.diagnose(infected)
    plan = agent.build_repair_plan(infected, diag)

    assert diag.category == FailureCategory.SHORTCUT_MALWARE
    assert diag.is_hardware_failure is False
    assert plan.requires_destructive_confirmation is False
    assert len(plan.actions) >= 2


def test_training_lab_improves_agent_experience(tmp_path: Path) -> None:
    store = AgentMemoryStore(tmp_path / "agent.db")
    agent = DiagnosticAgent(store)
    lab = AgentTrainingLab(agent)

    stats_before = agent.get_stats()
    assert stats_before.total_episodes == 0

    summary = lab.run_training_session(episodes=15)
    stats_after = agent.get_stats()

    assert summary.episodes_run == 15
    assert summary.successes > 0
    assert summary.hardware_correctly_blocked > 0
    assert stats_after.total_episodes == 15
    assert stats_after.known_signatures >= 5
    assert stats_after.experience_level != "Aprendiz Inicial"
