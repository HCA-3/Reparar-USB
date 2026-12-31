"""Enumeraciones del dominio de diagnóstico y reparación de almacenamiento."""

from __future__ import annotations

from enum import Enum


class MediaKind(str, Enum):
    USB = "USB / Pendrive"
    SD = "Tarjeta SD / MicroSD"
    SSD = "SSD"
    HDD = "Disco Duro (HDD)"
    EXTERNAL = "Almacenamiento Externo"
    UNKNOWN = "Desconocido"


class FailureCategory(str, Enum):
    HEALTHY = "healthy"
    SHORTCUT_MALWARE = "shortcut_malware"
    FILESYSTEM_CORRUPTION = "filesystem_corruption"
    UNASSIGNED_OR_OFFLINE = "unassigned_or_offline"
    SOFT_WRITE_PROTECT = "soft_write_protect"
    RAW_OR_CORRUPT_PARTITION = "raw_or_corrupt_partition"
    UNALLOCATED_SPACE = "unallocated_space"
    FAKE_CAPACITY = "fake_capacity"
    SSD_DEGRADED = "ssd_degraded"
    PNP_DRIVER_ISSUE = "pnp_driver_issue"
    HARDWARE_NAND_LOCK = "hardware_nand_lock"
    HARDWARE_NO_MEDIA = "hardware_no_media"
    HARDWARE_SMART_CRITICAL = "hardware_smart_critical"
    UNKNOWN_LOGICAL = "unknown_logical"


class RepairRisk(str, Enum):
    SAFE = "Seguro (sin pérdida de datos)"
    MODERATE = "Moderado (modifica atributos/sistema)"
    DESTRUCTIVE = "Destructivo (borra/formatea la memoria)"
    BLOCKED_HARDWARE = "Bloqueado (daño físico de hardware)"


class RepairStrategyId(str, Enum):
    BRING_ONLINE_AND_ASSIGN = "bring_online_and_assign"
    CLEAR_SOFT_READONLY = "clear_soft_readonly"
    CLEAN_SHORTCUT_VIRUS = "clean_shortcut_virus"
    REPAIR_VOLUME_CHKDSK = "repair_volume_chkdsk"
    OPTIMIZE_SSD_TRIM = "optimize_ssd_trim"
    RESTART_USB_PNP = "restart_usb_pnp"
    BACKUP_READABLE_FILES = "backup_readable_files"
    REBUILD_PARTITION_AND_FORMAT = "rebuild_partition_and_format"
    FIX_FAKE_CAPACITY_PARTITION = "fix_fake_capacity_partition"
    VERIFY_READ_WRITE = "verify_read_write"
    DETECT_HARDWARE_LOCK = "detect_hardware_lock"


class StepStatus(str, Enum):
    PENDING = "pendiente"
    RUNNING = "ejecutando"
    SUCCESS = "exitoso"
    SKIPPED = "omitido"
    FAILED = "fallido"
    BLOCKED = "bloqueado"
