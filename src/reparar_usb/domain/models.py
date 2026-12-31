"""Modelos de datos del dominio: instantáneas de discos, diagnósticos y reportes."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .enums import (
    FailureCategory,
    MediaKind,
    RepairRisk,
    RepairStrategyId,
    StepStatus,
)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class SmartTelemetry:
    supported: bool = False
    health_status: str = "Unknown"  # Healthy | Warning | Unhealthy | Unknown
    operational_status: str = "Unknown"
    wear_percent: int | None = None
    temperature_c: int | None = None
    read_errors_total: int | None = None
    write_errors_total: int | None = None
    power_on_hours: int | None = None
    trim_enabled: bool | None = None


@dataclass
class DriveSnapshot:
    """Fotografía completa del estado de una unidad en un instante dado."""

    disk_number: int
    friendly_name: str
    media_kind: MediaKind = MediaKind.UNKNOWN
    bus_type: str = "Unknown"
    serial_number: str = ""
    vid_pid: str = ""
    size_bytes: int = 0
    allocated_bytes: int = 0
    free_bytes: int = 0
    drive_letter: str = ""
    volume_label: str = ""
    file_system: str = ""  # NTFS | FAT32 | exFAT | RAW | ""
    partition_style: str = "Unknown"  # MBR | GPT | RAW
    operational_status: str = "Online"
    is_offline: bool = False
    is_readonly: bool = False
    registry_write_protect: bool = False
    is_system_or_boot: bool = False
    is_removable: bool = True
    no_media: bool = False
    pnp_status: str = "OK"
    pnp_instance_id: str = ""
    has_hidden_shortcut_malware: bool = False
    suspicious_files_count: int = 0
    readable: bool = False
    writable: bool = False
    read_speed_mb_s: float = 0.0
    write_speed_mb_s: float = 0.0
    fake_capacity_detected: bool = False
    verified_real_bytes: int | None = None
    smart: SmartTelemetry = field(default_factory=SmartTelemetry)
    issues_detected: list[str] = field(default_factory=list)
    health_score: int = 100
    captured_at: str = field(default_factory=now_iso)

    @property
    def size_gb(self) -> float:
        return round(self.size_bytes / (1024**3), 2) if self.size_bytes > 0 else 0.0

    @property
    def free_gb(self) -> float:
        return round(self.free_bytes / (1024**3), 2) if self.free_bytes > 0 else 0.0

    @property
    def unallocated_ratio(self) -> float:
        if self.size_bytes <= 0:
            return 0.0
        unallocated = max(0, self.size_bytes - self.allocated_bytes)
        return round(unallocated / self.size_bytes, 3)

    @property
    def preferred_name(self) -> str:
        """Nombre principal visible: etiqueta de la memoria si tiene, o el modelo físico."""
        label = (self.volume_label or "").strip()
        if label:
            return label
        return self.friendly_name

    @property
    def display_title(self) -> str:
        letter = f"({self.drive_letter}:)" if self.drive_letter else "(Sin letra)"
        label = (self.volume_label or "").strip()
        if label:
            return f"{label} {letter} — {self.friendly_name}"
        return f"Disco {self.disk_number} {letter} — {self.friendly_name}"

    def symptom_signature(self) -> str:
        """Firma estable de síntomas usada por el agente para indexar y aprender."""
        flags: list[str] = []
        if self.no_media or self.size_bytes == 0:
            flags.append("no_media")
        if self.smart.health_status.lower() == "unhealthy" or (
            self.smart.wear_percent is not None and self.smart.wear_percent >= 95
        ):
            flags.append("smart_critical")
        if self.is_offline:
            flags.append("offline")
        if not self.drive_letter and self.size_bytes > 0:
            flags.append("no_letter")
        if self.is_readonly or self.registry_write_protect:
            flags.append("readonly")
        if self.file_system.upper() == "RAW" or self.partition_style.upper() == "RAW":
            flags.append("raw_fs")
        if self.size_bytes > 0 and self.unallocated_ratio >= 0.25:
            flags.append("unallocated")
        if self.has_hidden_shortcut_malware:
            flags.append("shortcut_malware")
        if self.fake_capacity_detected:
            flags.append("fake_capacity")
        if self.media_kind == MediaKind.SSD and self.smart.trim_enabled is False:
            flags.append("trim_disabled")
        if self.pnp_status.upper() not in ("OK", "UNKNOWN", ""):
            flags.append("pnp_error")
        if self.drive_letter and not self.writable and not self.is_readonly:
            flags.append("write_fail")
        if not flags:
            flags.append("healthy")
        return f"{self.media_kind.name.lower()}|{'+'.join(sorted(flags))}"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["media_kind"] = self.media_kind.value
        return data


@dataclass
class StrategyAction:
    strategy_id: RepairStrategyId
    title: str
    description: str
    risk: RepairRisk
    estimated_success_prob: float = 0.75
    requires_confirmation: bool = False
    command_preview: str = ""
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class DiagnosisResult:
    category: FailureCategory
    is_hardware_failure: bool
    severity: str  # "OK" | "Baja" | "Media" | "Alta" | "Crítica (Hardware)"
    summary: str
    technical_details: str
    symptom_signature: str
    confidence: float
    agent_reasoning: str
    needs_online_research: bool = False
    recommended_filesystem: str = "exFAT"
    learned_from_cases: int = 0


@dataclass
class RepairPlan:
    diagnosis: DiagnosisResult
    actions: list[StrategyAction] = field(default_factory=list)
    requires_destructive_confirmation: bool = False
    can_backup_first: bool = False
    blocked_reason: str = ""


@dataclass
class RepairStepResult:
    strategy_id: RepairStrategyId
    title: str
    status: StepStatus
    message: str
    raw_output: str = ""
    duration_sec: float = 0.0
    executed_at: str = field(default_factory=now_iso)


@dataclass
class BeforeAfterReport:
    report_id: str
    before: DriveSnapshot
    after: DriveSnapshot
    diagnosis: DiagnosisResult
    steps: list[RepairStepResult] = field(default_factory=list)
    backup_path: str = ""
    overall_success: bool = False
    hardware_fault_confirmed: bool = False
    health_delta: int = 0
    reward_score: float = 0.0
    agent_learning_note: str = ""
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "created_at": self.created_at,
            "overall_success": self.overall_success,
            "hardware_fault_confirmed": self.hardware_fault_confirmed,
            "health_delta": self.health_delta,
            "reward_score": self.reward_score,
            "backup_path": self.backup_path,
            "agent_learning_note": self.agent_learning_note,
            "diagnosis": {
                "category": self.diagnosis.category.value,
                "is_hardware_failure": self.diagnosis.is_hardware_failure,
                "severity": self.diagnosis.severity,
                "summary": self.diagnosis.summary,
                "technical_details": self.diagnosis.technical_details,
                "symptom_signature": self.diagnosis.symptom_signature,
                "confidence": self.diagnosis.confidence,
                "agent_reasoning": self.diagnosis.agent_reasoning,
            },
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "steps": [
                {
                    "strategy_id": s.strategy_id.value,
                    "title": s.title,
                    "status": s.status.value,
                    "message": s.message,
                    "duration_sec": s.duration_sec,
                    "executed_at": s.executed_at,
                }
                for s in self.steps
            ],
        }


@dataclass
class KnowledgeEntry:
    topic: str
    symptom_signature: str
    source_name: str
    source_url: str
    recommended_strategy: str
    summary: str
    verified_commands: list[str] = field(default_factory=list)
    fetched_at: str = field(default_factory=now_iso)


@dataclass
class AgentStats:
    total_episodes: int = 0
    real_episodes: int = 0
    simulated_episodes: int = 0
    success_rate: float = 0.0
    known_signatures: int = 0
    online_knowledge_count: int = 0
    usb_vendors_cached: int = 0
    experience_level: str = "Aprendiz"
