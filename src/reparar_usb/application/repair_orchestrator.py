"""Orquestador principal de casos de uso: escaneo, diagnóstico, reparación y reporte Antes/Después."""

from __future__ import annotations

import copy
import uuid
from typing import Callable

from reparar_usb.agent import (
    AgentMemoryStore,
    AgentTrainingLab,
    DiagnosticAgent,
    OnlineKnowledgeResearcher,
    OnlineSyncResult,
    TrainingSummary,
)
from reparar_usb.config import AppSettings
from reparar_usb.domain import (
    BeforeAfterReport,
    DiagnosisResult,
    DriveSnapshot,
    RepairPlan,
    RepairStepResult,
    RepairStrategyId,
    StepStatus,
)
from reparar_usb.infrastructure import (
    DriveDetector,
    FakeCapacityResult,
    SafetyGuard,
    WindowsRepairEngine,
    compute_health_score,
    test_real_capacity,
)

from .report_exporter import export_before_after_html


class RepairOrchestrator:
    """Coordina detector, agente inteligente, motor Windows y exportación de reportes."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings
        self.safety = SafetyGuard(settings.protected_system_letters)
        self.detector = DriveDetector()
        self.memory = AgentMemoryStore(settings.db_path)
        self.researcher = OnlineKnowledgeResearcher(
            self.memory,
            timeout_sec=settings.online_timeout_sec,
        )
        self.agent = DiagnosticAgent(self.memory, self.researcher)
        self.training_lab = AgentTrainingLab(self.agent)
        self.engine = WindowsRepairEngine(self.safety, settings.backups_dir)

    def scan_drives(self, probe_write: bool = False) -> list[DriveSnapshot]:
        return self.detector.list_drives(probe_write=probe_write)

    def inspect_drive_deep(self, disk_number: int) -> DriveSnapshot | None:
        return self.detector.inspect_disk(disk_number, probe_write=True)

    def diagnose_and_plan(
        self,
        drive: DriveSnapshot,
        allow_internet: bool = True,
        log_cb: Callable[[str], None] | None = None,
    ) -> tuple[DiagnosisResult, RepairPlan, OnlineSyncResult | None]:
        diagnosis = self.agent.diagnose(drive)
        online_res: OnlineSyncResult | None = None

        if allow_internet and diagnosis.needs_online_research:
            online_res = self.agent.auto_research_if_needed(
                drive,
                diagnosis,
                allow_internet=True,
                log_cb=log_cb,
            )
            if online_res and online_res.entries_learned > 0:
                diagnosis = self.agent.diagnose(drive)

        plan = self.agent.build_repair_plan(drive, diagnosis)
        return diagnosis, plan, online_res

    def execute_repair_plan(
        self,
        before_drive: DriveSnapshot,
        plan: RepairPlan,
        destructive_confirmed: bool = False,
        run_backup_first: bool = True,
        log_cb: Callable[[str], None] | None = None,
        progress_cb: Callable[[int], None] | None = None,
    ) -> BeforeAfterReport:
        """Ejecuta el plan completo, mide el estado DESPUÉS, entrena al agente y exporta HTML."""
        # Captura profunda justo antes de tocar el disco
        fresh_before = self.detector.inspect_disk(before_drive.disk_number, probe_write=True) or copy.deepcopy(before_drive)
        if before_drive.fake_capacity_detected:
            fresh_before.fake_capacity_detected = True
            fresh_before.verified_real_bytes = before_drive.verified_real_bytes
            fresh_before.health_score, fresh_before.issues_detected = compute_health_score(fresh_before)

        steps_results: list[RepairStepResult] = []
        backup_path = ""
        current_drive = copy.deepcopy(fresh_before)
        actions = [
            a
            for a in plan.actions
            if run_backup_first or a.strategy_id != RepairStrategyId.BACKUP_READABLE_FILES
        ]
        total = max(1, len(actions))

        hardware_confirmed = plan.diagnosis.is_hardware_failure
        for idx, action in enumerate(actions):
            if progress_cb:
                progress_cb(int((idx / total) * 85))

            try:
                res = self.engine.execute_action(
                    drive=current_drive,
                    action=action,
                    destructive_confirmed=destructive_confirmed,
                    log_cb=log_cb,
                )
            except Exception as exc:
                res = RepairStepResult(
                    strategy_id=action.strategy_id,
                    title=action.title,
                    status=StepStatus.BLOCKED,
                    message=str(exc),
                )

            steps_results.append(res)
            if log_cb:
                log_cb(f"[{res.status.value.upper()}] {res.title}: {res.message}")

            if action.strategy_id == RepairStrategyId.BACKUP_READABLE_FILES and res.status == StepStatus.SUCCESS:
                backup_path = res.raw_output

            if res.status == StepStatus.BLOCKED:
                hardware_confirmed = True
                break

            # Refrescar vista de la unidad después de cambios estructurales o montaje
            if action.strategy_id in (
                RepairStrategyId.BRING_ONLINE_AND_ASSIGN,
                RepairStrategyId.REBUILD_PARTITION_AND_FORMAT,
                RepairStrategyId.FIX_FAKE_CAPACITY_PARTITION,
                RepairStrategyId.RESTART_USB_PNP,
            ):
                refreshed = self.detector.inspect_disk(before_drive.disk_number, probe_write=False)
                if refreshed:
                    current_drive = refreshed

        if progress_cb:
            progress_cb(92)
        if log_cb:
            log_cb("Midiendo estado final (DESPUÉS) y actualizando aprendizaje del agente...")

        after_drive = self.detector.inspect_disk(before_drive.disk_number, probe_write=True) or current_drive
        if hardware_confirmed and after_drive.health_score > 25:
            after_drive.health_score = 20
            after_drive.issues_detected.append("Bloqueo físico de hardware confirmado")

        overall_success = (
            (not hardware_confirmed)
            and after_drive.health_score >= 80
            and (after_drive.health_score >= fresh_before.health_score)
        )

        report = BeforeAfterReport(
            report_id=f"REP-{uuid.uuid4().hex[:10].upper()}",
            before=fresh_before,
            after=after_drive,
            diagnosis=plan.diagnosis,
            steps=steps_results,
            backup_path=backup_path,
            overall_success=overall_success,
            hardware_fault_confirmed=hardware_confirmed,
        )
        self.agent.learn_from_outcome(report, is_simulated=False)

        # Guardar reporte HTML automáticamente en data/reportes/
        try:
            export_before_after_html(report, self.settings.reports_dir)
        except OSError:
            pass

        if progress_cb:
            progress_cb(100)
        return report

    def run_fake_capacity_test(
        self,
        drive: DriveSnapshot,
        max_test_mb: int = 256,
        progress_cb: Callable[[str, int], None] | None = None,
    ) -> FakeCapacityResult:
        if self.safety.is_protected_system_drive(drive):
            return FakeCapacityResult(
                completed=False,
                is_fake=False,
                reported_free_bytes=drive.free_bytes,
                tested_bytes=0,
                verified_valid_bytes=0,
                corrupted_at_bytes=None,
                write_speed_mb_s=0.0,
                read_speed_mb_s=0.0,
                message="Protección de seguridad: no se ejecuta prueba de capacidad falsa sobre el disco del sistema.",
            )
        return test_real_capacity(
            drive_letter=drive.drive_letter,
            max_test_mb=max_test_mb,
            progress_cb=progress_cb,
        )

    def train_agent_simulated(
        self,
        episodes: int = 20,
        progress_cb: Callable[[str, int], None] | None = None,
    ) -> TrainingSummary:
        return self.training_lab.run_training_session(episodes=episodes, progress_cb=progress_cb)

    def sync_agent_online(
        self,
        log_cb: Callable[[str], None] | None = None,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> OnlineSyncResult:
        return self.researcher.sync_full_knowledge_pack(log_cb=log_cb, progress_cb=progress_cb)
