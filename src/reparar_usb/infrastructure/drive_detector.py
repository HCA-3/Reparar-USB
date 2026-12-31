"""Detector en tiempo real de unidades de almacenamiento en Windows (USB, SD, SSD, HDD)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import winreg
from pathlib import Path
from typing import Any

from reparar_usb.domain import DriveSnapshot, MediaKind, SmartTelemetry

from .command_runner import run_command, run_powershell

_PS_DISCOVERY_SCRIPT = r"""
$regWriteProtect = $false
try {
    $val = Get-ItemPropertyValue -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies' -Name 'WriteProtect' -ErrorAction SilentlyContinue
    if ($val -eq 1) { $regWriteProtect = $true }
} catch {}

$trimEnabled = $null
try {
    $fsutilOut = (fsutil behavior query DisableDeleteNotify) -join "`n"
    if ($fsutilOut -match '=\s*0') { $trimEnabled = $true }
    elseif ($fsutilOut -match '=\s*1') { $trimEnabled = $false }
} catch {}

$physMap = @{}
try {
    foreach ($p in (Get-PhysicalDisk -ErrorAction SilentlyContinue)) {
        $rel = $null
        try { $rel = $p | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue } catch {}
        $physMap[[string]$p.DeviceId] = [PSCustomObject]@{
            MediaType = [string]$p.MediaType
            BusType = [string]$p.BusType
            HealthStatus = [string]$p.HealthStatus
            OperationalStatus = ([string]($p.OperationalStatus -join ', '))
            Wear = if ($rel) { $rel.Wear } else { $null }
            Temperature = if ($rel) { $rel.Temperature } else { $null }
            ReadErrorsTotal = if ($rel) { $rel.ReadErrorsTotal } else { $null }
            WriteErrorsTotal = if ($rel) { $rel.WriteErrorsTotal } else { $null }
            PowerOnHours = if ($rel) { $rel.PowerOnHours } else { $null }
        }
    }
} catch {}

$wmiDisks = @{}
try {
    foreach ($w in (Get-CimInstance Win32_DiskDrive -ErrorAction SilentlyContinue)) {
        $wmiDisks[[int]$w.Index] = [PSCustomObject]@{
            PNPDeviceID = [string]$w.PNPDeviceID
            Status = [string]$w.Status
            MediaType = [string]$w.MediaType
            InterfaceType = [string]$w.InterfaceType
        }
    }
} catch {}

$disks = Get-Disk -ErrorAction SilentlyContinue | Sort-Object Number
$results = @()

foreach ($d in $disks) {
    $num = [int]$d.Number
    $parts = @()
    try { $parts = @(Get-Partition -DiskNumber $num -ErrorAction SilentlyContinue) } catch {}

    $allocated = 0
    $letter = ""
    $volLabel = ""
    $fs = ""
    $freeBytes = 0
    $volHealth = ""

    foreach ($pt in $parts) {
        if ($pt.Size) { $allocated += [int64]$pt.Size }
        if ($pt.DriveLetter -and -not $letter) {
            $letter = [string]$pt.DriveLetter
            try {
                $v = Get-Volume -DriveLetter $pt.DriveLetter -ErrorAction SilentlyContinue
                if ($v) {
                    $volLabel = [string]$v.FileSystemLabel
                    $fs = [string]$v.FileSystem
                    if (-not $fs) { $fs = [string]$v.FileSystemType }
                    if ($v.SizeRemaining) { $freeBytes = [int64]$v.SizeRemaining }
                    $volHealth = [string]$v.HealthStatus
                }
            } catch {}
        }
    }

    if (-not $fs -and $parts.Count -gt 0) {
        foreach ($pt in $parts) {
            try {
                $v = $pt | Get-Volume -ErrorAction SilentlyContinue
                if ($v -and $v.FileSystem) {
                    $fs = [string]$v.FileSystem
                    $volLabel = [string]$v.FileSystemLabel
                    if ($v.SizeRemaining) { $freeBytes = [int64]$v.SizeRemaining }
                    break
                }
            } catch {}
        }
    }

    $phys = $physMap[[string]$num]
    $wmi = $wmiDisks[$num]

    $results += [PSCustomObject]@{
        Number = $num
        FriendlyName = [string]$d.FriendlyName
        SerialNumber = ([string]$d.SerialNumber).Trim()
        BusType = [string]$d.BusType
        Size = [int64]$d.Size
        AllocatedSize = [int64]$allocated
        FreeBytes = [int64]$freeBytes
        DriveLetter = $letter
        VolumeLabel = $volLabel
        FileSystem = $fs
        VolumeHealth = $volHealth
        PartitionStyle = [string]$d.PartitionStyle
        OperationalStatus = ([string]($d.OperationalStatus -join ', '))
        IsOffline = [bool]$d.IsOffline
        IsReadOnly = [bool]$d.IsReadOnly
        IsBoot = [bool]$d.IsBoot
        IsSystem = [bool]$d.IsSystem
        MediaType = if ($phys) { $phys.MediaType } elseif ($wmi) { $wmi.MediaType } else { "Unspecified" }
        HealthStatus = if ($phys) { $phys.HealthStatus } else { [string]$d.HealthStatus }
        SmartWear = if ($phys) { $phys.Wear } else { $null }
        SmartTemp = if ($phys) { $phys.Temperature } else { $null }
        SmartReadErrors = if ($phys) { $phys.ReadErrorsTotal } else { $null }
        SmartWriteErrors = if ($phys) { $phys.WriteErrorsTotal } else { $null }
        SmartPowerOnHours = if ($phys) { $phys.PowerOnHours } else { $null }
        PNPDeviceID = if ($wmi) { $wmi.PNPDeviceID } else { "" }
        PNPStatus = if ($wmi) { $wmi.Status } else { "OK" }
        RegistryWriteProtect = $regWriteProtect
        TrimEnabled = $trimEnabled
    }
}

$results | ConvertTo-Json -Depth 4 -Compress
"""


def _classify_media_kind(item: dict[str, Any]) -> MediaKind:
    name = (item.get("FriendlyName") or "").lower()
    bus = (item.get("BusType") or "").lower()
    media = (item.get("MediaType") or "").lower()
    pnp = (item.get("PNPDeviceID") or "").lower()

    if any(tok in name for tok in ("sd ", "sdhc", "sdxc", "microsd", "card reader", "mmc")) or bus == "sd":
        return MediaKind.SD
    if "ssd" in media or "nvme" in bus or "ssd" in name or "nvme" in name:
        return MediaKind.SSD
    if bus == "usb":
        size_gb = (item.get("Size") or 0) / (1024**3)
        if "hdd" in media or ("hdd" in name) or size_gb >= 512:
            return MediaKind.EXTERNAL
        return MediaKind.USB
    if "hdd" in media or bus in ("sata", "ata", "sas", "raid"):
        return MediaKind.HDD
    if "usbstor" in pnp:
        return MediaKind.USB
    return MediaKind.UNKNOWN


def _extract_vid_pid(pnp_id: str) -> str:
    if not pnp_id:
        return ""
    vid = re.search(r"VID_([0-9A-Fa-f]{4})", pnp_id)
    pid = re.search(r"PID_([0-9A-Fa-f]{4})", pnp_id)
    if vid and pid:
        return f"VID_{vid.group(1).upper()}&PID_{pid.group(1).upper()}"
    return ""


def _check_registry_write_protect() -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\StorageDevicePolicies",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "WriteProtect")
            return int(value) == 1
    except OSError:
        return False


def _scan_shortcut_malware(drive_letter: str) -> tuple[bool, int]:
    """Escanea de forma segura y rápida la raíz del volumen buscando virus de accesos directos."""
    if not drive_letter:
        return False, 0
    root = Path(f"{drive_letter.upper()}:\\")
    if not root.exists():
        return False, 0

    suspicious_count = 0
    hidden_dirs = 0
    lnk_files = 0
    has_autorun = False

    try:
        with os.scandir(root) as entries:
            for entry in entries:
                name_lower = entry.name.lower()
                if name_lower in ("system volume information", "$recycle.bin", "recycler"):
                    continue
                if name_lower == "autorun.inf":
                    has_autorun = True
                    suspicious_count += 1
                elif name_lower.endswith((".lnk", ".vbs", ".vbe", ".js", ".jse", ".scr")):
                    suspicious_count += 1
                    if name_lower.endswith(".lnk"):
                        lnk_files += 1
                try:
                    attrs = entry.stat().st_file_attributes
                    # FILE_ATTRIBUTE_HIDDEN = 0x2, FILE_ATTRIBUTE_SYSTEM = 0x4
                    if entry.is_dir() and (attrs & 0x2) and (attrs & 0x4):
                        hidden_dirs += 1
                except (OSError, AttributeError):
                    pass
    except OSError:
        return False, 0

    detected = (hidden_dirs > 0 and lnk_files > 0) or has_autorun or (lnk_files >= 3)
    return detected, suspicious_count + hidden_dirs


def _probe_drive_access(drive_letter: str, allow_write_probe: bool) -> tuple[bool, bool, float, float]:
    """Comprueba lectura/escritura real sin modificar datos del usuario."""
    if not drive_letter:
        return False, False, 0.0, 0.0
    root = Path(f"{drive_letter.upper()}:\\")
    if not root.exists():
        return False, False, 0.0, 0.0

    readable = False
    writable = False
    read_speed = 0.0
    write_speed = 0.0

    try:
        next(os.scandir(root), None)
        readable = True
    except OSError:
        return False, False, 0.0, 0.0

    if not allow_write_probe:
        return readable, True, 0.0, 0.0

    probe_file = root / ".__reparar_usb_probe__.tmp"
    payload = os.urandom(256 * 1024)  # 256 KB
    expected_hash = hashlib.sha256(payload).hexdigest()

    try:
        t0 = time.perf_counter()
        with open(probe_file, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        t_write = max(0.001, time.perf_counter() - t0)
        write_speed = round((len(payload) / (1024**2)) / t_write, 2)

        t1 = time.perf_counter()
        with open(probe_file, "rb") as fh:
            back = fh.read()
        t_read = max(0.001, time.perf_counter() - t1)
        read_speed = round((len(back) / (1024**2)) / t_read, 2)

        writable = hashlib.sha256(back).hexdigest() == expected_hash
    except OSError:
        writable = False
    finally:
        try:
            if probe_file.exists():
                probe_file.unlink()
        except OSError:
            pass

    return readable, writable, read_speed, write_speed


def compute_health_score(snapshot: DriveSnapshot) -> tuple[int, list[str]]:
    """Calcula un puntaje explicable de salud (0–100) y lista de hallazgos."""
    score = 100
    issues: list[str] = []

    if snapshot.no_media or snapshot.size_bytes == 0:
        issues.append("Capacidad 0 bytes o 'Sin medios' (posible fallo de controlador/NAND)")
        return 5, issues

    if snapshot.smart.health_status.lower() == "unhealthy":
        score -= 70
        issues.append("S.M.A.R.T. reporta estado CRÍTICO (Unhealthy)")
    elif snapshot.smart.health_status.lower() == "warning":
        score -= 25
        issues.append("S.M.A.R.T. reporta advertencia de desgaste/errores")

    if snapshot.smart.wear_percent is not None:
        if snapshot.smart.wear_percent >= 95:
            score -= 60
            issues.append(f"Desgaste crítico de memoria NAND ({snapshot.smart.wear_percent}%)")
        elif snapshot.smart.wear_percent >= 80:
            score -= 20
            issues.append(f"Desgaste elevado de memoria NAND ({snapshot.smart.wear_percent}%)")

    if (snapshot.smart.read_errors_total or 0) > 0 or (snapshot.smart.write_errors_total or 0) > 0:
        score -= 20
        issues.append(
            f"Errores S.M.A.R.T. registrados (Lectura: {snapshot.smart.read_errors_total or 0}, "
            f"Escritura: {snapshot.smart.write_errors_total or 0})"
        )

    if snapshot.is_offline:
        score -= 35
        issues.append("El disco está en estado Sin conexión (Offline)")

    if snapshot.file_system.upper() == "RAW" or snapshot.partition_style.upper() == "RAW":
        score -= 50
        issues.append("Sistema de archivos RAW o tabla de particiones dañada")
    elif not snapshot.drive_letter:
        score -= 30
        issues.append("Partición sin letra de unidad asignada (invisible en Explorador)")

    if snapshot.is_readonly:
        score -= 35
        issues.append("Atributo de solo lectura (Protección contra escritura activa)")

    if snapshot.registry_write_protect:
        score -= 25
        issues.append("Política WriteProtect activa en el Registro de Windows")

    if snapshot.unallocated_ratio >= 0.25:
        pct = int(snapshot.unallocated_ratio * 100)
        score -= 20
        issues.append(f"Espacio sin asignar relevante ({pct}% del disco sin particionar)")

    if snapshot.has_hidden_shortcut_malware:
        score -= 30
        issues.append(
            f"Posible virus de accesos directos / archivos ocultos ({snapshot.suspicious_files_count} elementos)"
        )

    if snapshot.fake_capacity_detected:
        score -= 45
        issues.append("Capacidad falsa detectada (la memoria corrompe datos al llenar espacio)")

    if snapshot.media_kind == MediaKind.SSD and snapshot.smart.trim_enabled is False:
        score -= 10
        issues.append("TRIM desactivado para unidades SSD")

    if snapshot.pnp_status.upper() not in ("OK", "UNKNOWN", ""):
        score -= 25
        issues.append(f"Error de controlador PnP: {snapshot.pnp_status}")

    if snapshot.drive_letter and not snapshot.readable:
        score -= 40
        issues.append("No se puede leer la raíz de la unidad")
    elif snapshot.drive_letter and not snapshot.writable and not snapshot.is_system_or_boot:
        score -= 35
        issues.append("La unidad no permite escritura (bloqueo lógico o desgaste NAND)")

    return max(0, min(100, score)), issues


class DriveDetector:
    """Escanea los discos conectados al sistema y construye `DriveSnapshot` completos."""

    def list_drives(self, probe_write: bool = False) -> list[DriveSnapshot]:
        res = run_powershell(_PS_DISCOVERY_SCRIPT, timeout=35)
        if not res.ok or not res.stdout.strip():
            return self._fallback_wmic_or_psutil()

        try:
            raw = json.loads(res.stdout.strip())
        except json.JSONDecodeError:
            return self._fallback_wmic_or_psutil()

        items = raw if isinstance(raw, list) else [raw]
        snapshots: list[DriveSnapshot] = []

        for item in items:
            media_kind = _classify_media_kind(item)
            size_bytes = int(item.get("Size") or 0)
            op_status = str(item.get("OperationalStatus") or "Online")
            no_media = size_bytes == 0 or "no media" in op_status.lower()
            is_system = bool(item.get("IsBoot") or item.get("IsSystem"))
            drive_letter = str(item.get("DriveLetter") or "").strip().rstrip(":").upper()
            if drive_letter == os.environ.get("SystemDrive", "C:").rstrip(":").upper():
                is_system = True

            smart = SmartTelemetry(
                supported=any(
                    item.get(k) is not None
                    for k in ("SmartWear", "SmartTemp", "SmartReadErrors", "SmartWriteErrors", "SmartPowerOnHours")
                )
                or str(item.get("HealthStatus") or "").lower() in ("healthy", "warning", "unhealthy"),
                health_status=str(item.get("HealthStatus") or "Unknown"),
                operational_status=op_status,
                wear_percent=item.get("SmartWear"),
                temperature_c=item.get("SmartTemp"),
                read_errors_total=item.get("SmartReadErrors"),
                write_errors_total=item.get("SmartWriteErrors"),
                power_on_hours=item.get("SmartPowerOnHours"),
                trim_enabled=item.get("TrimEnabled"),
            )

            file_system = str(item.get("FileSystem") or "").strip()
            part_style = str(item.get("PartitionStyle") or "Unknown").strip()
            if not file_system and drive_letter and not no_media:
                file_system = "RAW"

            is_removable = media_kind in (MediaKind.USB, MediaKind.SD, MediaKind.EXTERNAL) or (
                str(item.get("BusType") or "").lower() == "usb"
            )

            # Solo hacemos inspección profunda rápida en unidades no del SO
            shortcut_found, suspicious_cnt = (False, 0)
            if drive_letter and not is_system and file_system.upper() != "RAW":
                shortcut_found, suspicious_cnt = _scan_shortcut_malware(drive_letter)

            allow_write = probe_write and not is_system and file_system.upper() != "RAW" and not bool(item.get("IsReadOnly"))
            readable, writable, r_speed, w_speed = _probe_drive_access(drive_letter, allow_write_probe=allow_write)
            if is_system and drive_letter:
                readable, writable = True, True

            snap = DriveSnapshot(
                disk_number=int(item.get("Number", -1)),
                friendly_name=str(item.get("FriendlyName") or f"Disco {item.get('Number')}"),
                media_kind=media_kind,
                bus_type=str(item.get("BusType") or "Unknown"),
                serial_number=str(item.get("SerialNumber") or ""),
                vid_pid=_extract_vid_pid(str(item.get("PNPDeviceID") or "")),
                size_bytes=size_bytes,
                allocated_bytes=int(item.get("AllocatedSize") or 0),
                free_bytes=int(item.get("FreeBytes") or 0),
                drive_letter=drive_letter,
                volume_label=str(item.get("VolumeLabel") or ""),
                file_system=file_system,
                partition_style=part_style,
                operational_status=op_status,
                is_offline=bool(item.get("IsOffline")),
                is_readonly=bool(item.get("IsReadOnly")),
                registry_write_protect=bool(item.get("RegistryWriteProtect")) or _check_registry_write_protect(),
                is_system_or_boot=is_system,
                is_removable=is_removable,
                no_media=no_media,
                pnp_status=str(item.get("PNPStatus") or "OK"),
                pnp_instance_id=str(item.get("PNPDeviceID") or ""),
                has_hidden_shortcut_malware=shortcut_found,
                suspicious_files_count=suspicious_cnt,
                readable=readable,
                writable=writable,
                read_speed_mb_s=r_speed,
                write_speed_mb_s=w_speed,
                smart=smart,
            )
            snap.health_score, snap.issues_detected = compute_health_score(snap)
            snapshots.append(snap)

        # Priorizar memorias extraíbles arriba y disco del sistema al final
        snapshots.sort(key=lambda d: (d.is_system_or_boot, not d.is_removable, d.disk_number))
        return snapshots

    def inspect_disk(self, disk_number: int, probe_write: bool = True) -> DriveSnapshot | None:
        for snap in self.list_drives(probe_write=probe_write):
            if snap.disk_number == disk_number:
                return snap
        return None

    def _fallback_wmic_or_psutil(self) -> list[DriveSnapshot]:
        """Fallback seguro usando psutil si PowerShell Storage no responde."""
        import psutil

        snapshots: list[DriveSnapshot] = []
        sys_drive = os.environ.get("SystemDrive", "C:").rstrip(":").upper()
        for idx, part in enumerate(psutil.disk_partitions(all=True)):
            letter = part.device.rstrip(":\\/").upper()
            try:
                usage = psutil.disk_usage(part.mountpoint)
                total, free = usage.total, usage.free
            except OSError:
                total, free = 0, 0
            is_sys = letter == sys_drive
            snap = DriveSnapshot(
                disk_number=idx,
                friendly_name=f"Unidad {letter}: ({part.fstype or 'RAW'})",
                media_kind=MediaKind.USB if "removable" in part.opts.lower() else MediaKind.UNKNOWN,
                size_bytes=total,
                allocated_bytes=total,
                free_bytes=free,
                drive_letter=letter,
                file_system=part.fstype or "RAW",
                is_system_or_boot=is_sys,
                is_removable="removable" in part.opts.lower(),
                readable=total > 0,
                writable=total > 0,
            )
            snap.health_score, snap.issues_detected = compute_health_score(snap)
            snapshots.append(snap)
        return snapshots
