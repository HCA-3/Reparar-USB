"""Laboratorio interno de autoentrenamiento del agente (simulador sin riesgo para discos reales)."""

from __future__ import annotations

import copy
import random
import uuid
from dataclasses import dataclass, field
from typing import Callable

from reparar_usb.domain import (
    BeforeAfterReport,
    DriveSnapshot,
    MediaKind,
    RepairStepResult,
    RepairStrategyId,
    SmartTelemetry,
    StepStatus,
)
from reparar_usb.infrastructure.drive_detector import compute_health_score

from .diagnostic_agent import DiagnosticAgent


@dataclass
class TrainingSummary:
    episodes_run: int
    successes: int
    hardware_correctly_blocked: int
    avg_health_gain: float
    avg_reward: float
    notes: list[str] = field(default_factory=list)


def _build_scenario_pool() -> list[tuple[str, DriveSnapshot, bool]]:
    """Devuelve escenarios realistas: (nombre, snapshot_antes, es_bloqueo_hardware_oculto)."""
    scenarios: list[tuple[str, DriveSnapshot, bool]] = []

    def finalize(name: str, snap: DriveSnapshot, hidden_hw: bool = False) -> None:
        snap.health_score, snap.issues_detected = compute_health_score(snap)
        scenarios.append((name, snap, hidden_hw))

    # 1. USB con virus de accesos directos
    finalize(
        "USB Kingston 32GB con virus de accesos directos",
        DriveSnapshot(
            disk_number=91,
            friendly_name="Kingston DataTraveler 32GB (Simulado)",
            media_kind=MediaKind.USB,
            bus_type="USB",
            vid_pid="VID_0951&PID_1666",
            size_bytes=32 * 1024**3,
            allocated_bytes=32 * 1024**3,
            free_bytes=18 * 1024**3,
            drive_letter="E",
            file_system="FAT32",
            partition_style="MBR",
            has_hidden_shortcut_malware=True,
            suspicious_files_count=6,
            readable=True,
            writable=True,
        ),
    )

    # 2. Pendrive en formato RAW
    finalize(
        "Pendrive SanDisk 64GB en formato RAW",
        DriveSnapshot(
            disk_number=92,
            friendly_name="SanDisk Ultra 64GB (Simulado)",
            media_kind=MediaKind.USB,
            bus_type="USB",
            vid_pid="VID_0781&PID_5581",
            size_bytes=64 * 1024**3,
            allocated_bytes=64 * 1024**3,
            drive_letter="F",
            file_system="RAW",
            partition_style="RAW",
            readable=False,
            writable=False,
        ),
    )

    # 3. MicroSD con protección contra escritura por software
    finalize(
        "MicroSD 128GB protegida contra escritura (Software)",
        DriveSnapshot(
            disk_number=93,
            friendly_name="Generic SDXC Card 128GB (Simulado)",
            media_kind=MediaKind.SD,
            bus_type="SD",
            vid_pid="VID_0BDA&PID_0129",
            size_bytes=128 * 1024**3,
            allocated_bytes=128 * 1024**3,
            free_bytes=90 * 1024**3,
            drive_letter="G",
            file_system="exFAT",
            partition_style="MBR",
            is_readonly=True,
            registry_write_protect=True,
            readable=True,
            writable=False,
        ),
        hidden_hw=False,
    )

    # 4. USB con bloqueo NAND físico real disfrazado de ReadOnly
    finalize(
        "USB desgastada con bloqueo físico NAND irreversible",
        DriveSnapshot(
            disk_number=94,
            friendly_name="Generic Flash Disk 16GB (Simulado)",
            media_kind=MediaKind.USB,
            bus_type="USB",
            vid_pid="VID_058F&PID_6387",
            size_bytes=16 * 1024**3,
            allocated_bytes=16 * 1024**3,
            free_bytes=4 * 1024**3,
            drive_letter="H",
            file_system="FAT32",
            partition_style="MBR",
            is_readonly=True,
            readable=True,
            writable=False,
        ),
        hidden_hw=True,
    )

    # 5. SSD con TRIM desactivado
    finalize(
        "SSD NVMe 500GB con TRIM desactivado",
        DriveSnapshot(
            disk_number=95,
            friendly_name="Samsung SSD 980 500GB (Simulado)",
            media_kind=MediaKind.SSD,
            bus_type="NVMe",
            size_bytes=500 * 1024**3,
            allocated_bytes=500 * 1024**3,
            free_bytes=210 * 1024**3,
            drive_letter="D",
            file_system="NTFS",
            partition_style="GPT",
            readable=True,
            writable=True,
            smart=SmartTelemetry(
                supported=True,
                health_status="Healthy",
                wear_percent=12,
                temperature_c=38,
                read_errors_total=0,
                write_errors_total=0,
                trim_enabled=False,
            ),
        ),
    )

    # 6. USB con espacio no asignado tras imagen ISO booteable
    finalize(
        "Pendrive 64GB con 92% sin asignar (post-ISO)",
        DriveSnapshot(
            disk_number=96,
            friendly_name="Transcend JetFlash 64GB (Simulado)",
            media_kind=MediaKind.USB,
            bus_type="USB",
            vid_pid="VID_8564&PID_1000",
            size_bytes=64 * 1024**3,
            allocated_bytes=4 * 1024**3,
            free_bytes=1 * 1024**3,
            drive_letter="I",
            file_system="FAT32",
            partition_style="MBR",
            readable=True,
            writable=True,
        ),
    )

    # 7. USB con capacidad falsa (Fake 512GB -> 16GB reales)
    finalize(
        "USB falsificada 512GB (solo 16GB físicos reales)",
        DriveSnapshot(
            disk_number=97,
            friendly_name="NoName 512GB Fake Flash (Simulado)",
            media_kind=MediaKind.USB,
            bus_type="USB",
            size_bytes=512 * 1024**3,
            allocated_bytes=512 * 1024**3,
            free_bytes=490 * 1024**3,
            drive_letter="J",
            file_system="exFAT",
            partition_style="MBR",
            readable=True,
            writable=True,
            fake_capacity_detected=True,
            verified_real_bytes=16 * 1024**3,
        ),
    )

    # 8. Disco externo Offline sin letra
    finalize(
        "Disco Externo WD 1TB Offline sin letra",
        DriveSnapshot(
            disk_number=98,
            friendly_name="WD Elements 1TB (Simulado)",
            media_kind=MediaKind.EXTERNAL,
            bus_type="USB",
            vid_pid="VID_1058&PID_25A2",
            size_bytes=1024 * 1024**3,
            allocated_bytes=1024 * 1024**3,
            free_bytes=600 * 1024**3,
            drive_letter="",
            file_system="NTFS",
            partition_style="GPT",
            is_offline=True,
            readable=False,
            writable=False,
        ),
    )

    # 9. Memoria muerta 0 bytes / No Media (Hardware)
    finalize(
        "Pendrive controlador dañado 0 bytes (Hardware)",
        DriveSnapshot(
            disk_number=99,
            friendly_name="Phison 2307 PRAM 0B (Simulado)",
            media_kind=MediaKind.USB,
            bus_type="USB",
            vid_pid="VID_13FE&PID_5500",
            size_bytes=0,
            allocated_bytes=0,
            no_media=True,
            operational_status="No Media",
            pnp_instance_id="USBSTOR\\DISK&VEN_PHISON\\SIM99",
            readable=False,
            writable=False,
        ),
        hidden_hw=True,
    )

    # 10. SSD con S.M.A.R.T. crítico (Hardware)
    finalize(
        "SSD SATA con desgaste NAND 98% S.M.A.R.T. Crítico",
        DriveSnapshot(
            disk_number=100,
            friendly_name="Crucial BX500 240GB (Simulado)",
            media_kind=MediaKind.SSD,
            bus_type="SATA",
            size_bytes=240 * 1024**3,
            allocated_bytes=240 * 1024**3,
            free_bytes=40 * 1024**3,
            drive_letter="K",
            file_system="NTFS",
            partition_style="GPT",
            readable=True,
            writable=False,
            smart=SmartTelemetry(
                supported=True,
                health_status="Unhealthy",
                wear_percent=98,
                temperature_c=59,
                read_errors_total=142,
                write_errors_total=89,
                trim_enabled=True,
            ),
        ),
        hidden_hw=True,
    )

    return scenarios


class AgentTrainingLab:
    """Entrena al agente ejecutando ciclos cerrados de diagnóstico -> reparación -> recompensa."""

    def __init__(self, agent: DiagnosticAgent) -> None:
        self.agent = agent

    def run_training_session(
        self,
        episodes: int = 20,
        progress_cb: Callable[[str, int], None] | None = None,
    ) -> TrainingSummary:
        pool = _build_scenario_pool()
        rng = random.Random()
        successes = 0
        hw_blocked = 0
        gains: list[int] = []
        rewards: list[float] = []
        notes: list[str] = []

        for idx in range(episodes):
            name, base_snap, hidden_hw = pool[idx % len(pool)]
            before = copy.deepcopy(base_snap)
            diagnosis = self.agent.diagnose(before)
            plan = self.agent.build_repair_plan(before, diagnosis)

            after = copy.deepcopy(before)
            step_results: list[RepairStepResult] = []
            hw_confirmed = diagnosis.is_hardware_failure

            if diagnosis.is_hardware_failure:
                hw_blocked += 1
                step_results.append(
                    RepairStepResult(
                        strategy_id=RepairStrategyId.DETECT_HARDWARE_LOCK,
                        title="Protección de Hardware activada",
                        status=StepStatus.BLOCKED,
                        message="Fallo físico detectado correctamente; se bloquearon escrituras destructivas.",
                    )
                )
            else:
                for action in plan.actions:
                    res = self._simulate_action(after, action.strategy_id, hidden_hw, rng)
                    step_results.append(res)
                    if res.status == StepStatus.BLOCKED:
                        hw_confirmed = True
                        hw_blocked += 1
                        break

            after.health_score, after.issues_detected = compute_health_score(after)
            overall_ok = (not hw_confirmed) and after.health_score >= 85

            report = BeforeAfterReport(
                report_id=f"SIM-{uuid.uuid4().hex[:10].upper()}",
                before=before,
                after=after,
                diagnosis=diagnosis,
                steps=step_results,
                overall_success=overall_ok,
                hardware_fault_confirmed=hw_confirmed,
            )
            reward, note = self.agent.learn_from_outcome(report, is_simulated=True)
            rewards.append(reward)
            gains.append(report.health_delta)
            if overall_ok:
                successes += 1

            if idx < 6 or idx == episodes - 1:
                notes.append(
                    f"[{idx + 1}/{episodes}] {name}: Salud {before.health_score}% -> {after.health_score}% "
                    f"(Recompensa {reward:.2f})"
                )

            if progress_cb:
                pct = int(((idx + 1) / episodes) * 100)
                progress_cb(f"Entrenando escenario {idx + 1}/{episodes}: {name}", pct)

        return TrainingSummary(
            episodes_run=episodes,
            successes=successes,
            hardware_correctly_blocked=hw_blocked,
            avg_health_gain=round(sum(gains) / max(1, len(gains)), 1),
            avg_reward=round(sum(rewards) / max(1, len(rewards)), 3),
            notes=notes,
        )

    @staticmethod
    def _simulate_action(
        state: DriveSnapshot,
        sid: RepairStrategyId,
        hidden_hw: bool,
        rng: random.Random,
    ) -> RepairStepResult:
        if sid == RepairStrategyId.CLEAR_SOFT_READONLY:
            if hidden_hw:
                return RepairStepResult(
                    strategy_id=sid,
                    title="Quitar protección contra escritura",
                    status=StepStatus.BLOCKED,
                    message="Bloqueo persistente del controlador NAND confirmado (daño físico).",
                )
            state.is_readonly = False
            state.registry_write_protect = False
            state.writable = True
            return RepairStepResult(sid, "Quitar protección contra escritura", StepStatus.SUCCESS, "Desbloqueado.")

        if sid == RepairStrategyId.CLEAN_SHORTCUT_VIRUS:
            state.has_hidden_shortcut_malware = False
            state.suspicious_files_count = 0
            return RepairStepResult(sid, "Limpiar virus de accesos directos", StepStatus.SUCCESS, "Archivos restaurados.")

        if sid == RepairStrategyId.BRING_ONLINE_AND_ASSIGN:
            state.is_offline = False
            state.drive_letter = state.drive_letter or "M"
            state.readable = True
            state.writable = True
            return RepairStepResult(sid, "Poner en línea y asignar letra", StepStatus.SUCCESS, "Unidad montada.")

        if sid == RepairStrategyId.REPAIR_VOLUME_CHKDSK:
            if state.file_system.upper() == "RAW":
                return RepairStepResult(sid, "CHKDSK", StepStatus.FAILED, "No disponible en RAW.")
            state.readable = True
            state.writable = True
            return RepairStepResult(sid, "CHKDSK", StepStatus.SUCCESS, "Sistema de archivos sano.")

        if sid == RepairStrategyId.OPTIMIZE_SSD_TRIM:
            state.smart.trim_enabled = True
            return RepairStepResult(sid, "Optimizar SSD TRIM", StepStatus.SUCCESS, "TRIM activado y ejecutado.")

        if sid == RepairStrategyId.BACKUP_READABLE_FILES:
            return RepairStepResult(sid, "Respaldo rápido previo", StepStatus.SUCCESS, "Respaldo simulado OK.")

        if sid == RepairStrategyId.REBUILD_PARTITION_AND_FORMAT:
            state.file_system = "exFAT" if state.size_bytes > 32 * 1024**3 else "FAT32"
            state.partition_style = "MBR"
            state.allocated_bytes = state.size_bytes
            state.free_bytes = int(state.size_bytes * 0.99)
            state.drive_letter = state.drive_letter or "N"
            state.readable = True
            state.writable = True
            return RepairStepResult(sid, "Reconstruir partición y formatear", StepStatus.SUCCESS, "Partición reconstruida.")

        if sid == RepairStrategyId.FIX_FAKE_CAPACITY_PARTITION:
            real_b = state.verified_real_bytes or (16 * 1024**3)
            state.size_bytes = real_b
            state.allocated_bytes = real_b
            state.free_bytes = int(real_b * 0.98)
            state.fake_capacity_detected = False
            state.readable = True
            state.writable = True
            return RepairStepResult(sid, "Reparticionar a capacidad real", StepStatus.SUCCESS, "Limitado a tamaño real.")

        if sid == RepairStrategyId.VERIFY_READ_WRITE:
            state.read_speed_mb_s = round(rng.uniform(35.0, 140.0), 1)
            state.write_speed_mb_s = round(rng.uniform(18.0, 85.0), 1)
            return RepairStepResult(sid, "Verificación SHA-256", StepStatus.SUCCESS, "Lectura/escritura verificada.")

        return RepairStepResult(sid, sid.value, StepStatus.SUCCESS, "Completado.")
