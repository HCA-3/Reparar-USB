"""Motores reales de reparación de memorias en Windows (Diskpart, CHKDSK, Attrib, TRIM, PnP)."""

from __future__ import annotations

import hashlib
import os
import shutil
import time
import winreg
from pathlib import Path
from typing import Callable

from reparar_usb.domain import (
    DriveSnapshot,
    RepairStepResult,
    RepairStrategyId,
    StepStatus,
    StrategyAction,
)

from .backup_service import quick_backup_drive
from .command_runner import run_command, run_powershell
from .fake_capacity import test_real_capacity
from .safety import SafetyGuard


class WindowsRepairEngine:
    """Ejecuta estrategias de reparación sobre memorias físicas respetando `SafetyGuard`."""

    def __init__(self, safety: SafetyGuard, backups_dir: Path) -> None:
        self.safety = safety
        self.backups_dir = backups_dir

    def execute_action(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        destructive_confirmed: bool = False,
        log_cb: Callable[[str], None] | None = None,
    ) -> RepairStepResult:
        self.safety.assert_action_allowed(
            drive=drive,
            action=action,
            destructive_confirmed=destructive_confirmed,
        )

        started = time.perf_counter()
        if log_cb:
            log_cb(f"Ejecutando: {action.title}...")

        handler_map = {
            RepairStrategyId.BRING_ONLINE_AND_ASSIGN: self._bring_online_and_assign,
            RepairStrategyId.CLEAR_SOFT_READONLY: self._clear_soft_readonly,
            RepairStrategyId.CLEAN_SHORTCUT_VIRUS: self._clean_shortcut_virus,
            RepairStrategyId.REPAIR_VOLUME_CHKDSK: self._repair_volume_chkdsk,
            RepairStrategyId.OPTIMIZE_SSD_TRIM: self._optimize_ssd_trim,
            RepairStrategyId.RESTART_USB_PNP: self._restart_usb_pnp,
            RepairStrategyId.BACKUP_READABLE_FILES: self._backup_readable_files,
            RepairStrategyId.REBUILD_PARTITION_AND_FORMAT: self._rebuild_partition_and_format,
            RepairStrategyId.FIX_FAKE_CAPACITY_PARTITION: self._fix_fake_capacity_partition,
            RepairStrategyId.VERIFY_READ_WRITE: self._verify_read_write,
            RepairStrategyId.DETECT_HARDWARE_LOCK: self._detect_hardware_lock,
        }
        handler = handler_map.get(action.strategy_id)
        if not handler:
            return RepairStepResult(
                strategy_id=action.strategy_id,
                title=action.title,
                status=StepStatus.SKIPPED,
                message="Estrategia no implementada.",
                duration_sec=round(time.perf_counter() - started, 2),
            )

        status, message, raw = handler(drive, action, log_cb)
        return RepairStepResult(
            strategy_id=action.strategy_id,
            title=action.title,
            status=status,
            message=message,
            raw_output=raw,
            duration_sec=round(time.perf_counter() - started, 2),
        )

    def _run_diskpart(self, script_lines: list[str], timeout: int = 180) -> tuple[bool, str]:
        script = "\n".join(script_lines + ["exit"]) + "\n"
        res = run_command(["diskpart.exe"], timeout=timeout, stdin_text=script)
        return res.ok, res.combined_output

    def _bring_online_and_assign(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        ps = (
            f"Set-Disk -Number {drive.disk_number} -IsOffline $false -ErrorAction SilentlyContinue; "
            f"$parts = Get-Partition -DiskNumber {drive.disk_number} -ErrorAction SilentlyContinue | "
            f"Where-Object {{ -not $_.DriveLetter -and $_.Type -ne 'Reserved' }}; "
            f"foreach ($p in $parts) {{ $p | Add-PartitionAccessPath -AssignDriveLetter -ErrorAction SilentlyContinue }}"
        )
        res = run_powershell(ps, timeout=45)
        if res.ok:
            return (
                StepStatus.SUCCESS,
                f"Disco {drive.disk_number} puesto en línea y letra de unidad asignada.",
                res.combined_output,
            )

        ok, out = self._run_diskpart(
            [
                f"select disk {drive.disk_number}",
                "online disk noerr",
                "select partition 1",
                "assign",
            ]
        )
        if ok:
            return StepStatus.SUCCESS, "Disco puesto en línea y letra asignada vía Diskpart.", out
        return StepStatus.FAILED, "No fue posible montar o asignar letra al volumen.", out

    def _clear_soft_readonly(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        logs: list[str] = []
        # 1) Limpiar política de Registro de Windows si existía
        try:
            with winreg.CreateKeyEx(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\StorageDevicePolicies",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.SetValueEx(key, "WriteProtect", 0, winreg.REG_DWORD, 0)
            logs.append("Registro StorageDevicePolicies\\WriteProtect establecido en 0.")
        except OSError as exc:
            logs.append(f"Aviso de Registro (puede requerir Administrador): {exc}")

        # 2) Limpiar bandera ReadOnly en Diskpart (disco y volumen)
        lines = [
            f"select disk {drive.disk_number}",
            "attributes disk clear readonly noerr",
        ]
        if drive.drive_letter:
            lines.extend(
                [
                    f"select volume {drive.drive_letter}",
                    "attributes volume clear readonly noerr",
                ]
            )
        ok, out = self._run_diskpart(lines, timeout=60)
        logs.append(out)

        # 3) Comprobar si realmente se desbloqueó
        check_ps = f"(Get-Disk -Number {drive.disk_number}).IsReadOnly"
        chk = run_powershell(check_ps, timeout=20)
        still_ro = chk.stdout.strip().lower() == "true"

        if still_ro:
            return (
                StepStatus.BLOCKED,
                "El controlador de la memoria mantuvo el bloqueo de solo lectura tras limpiar software/Registro. "
                "Esto indica desgaste físico irreversible de memoria NAND (hardware).",
                "\n".join(logs),
            )
        if ok:
            return (
                StepStatus.SUCCESS,
                "Protección contra escritura por software eliminada correctamente.",
                "\n".join(logs),
            )
        return StepStatus.FAILED, "No se pudo limpiar la protección contra escritura.", "\n".join(logs)

    def _clean_shortcut_virus(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        if not drive.drive_letter:
            return StepStatus.SKIPPED, "La unidad no tiene letra asignada para limpiar atributos.", ""

        root = SafetyGuard.safe_drive_root(drive.drive_letter)
        logs: list[str] = []

        # 1) Restaurar visibilidad de carpetas y archivos reales
        attrib_res = run_command(
            ["cmd.exe", "/c", f'attrib -h -s -r /s /d "{root}*.*"'],
            timeout=120,
        )
        logs.append(attrib_res.combined_output)

        # 2) Mover a cuarentena/eliminar autorun.inf y accesos directos maliciosos en raíz
        removed = 0
        quarantine_dir = self.backups_dir / "cuarentena_malware" / f"disco_{drive.disk_number}_{int(time.time())}"
        try:
            with os.scandir(root) as entries:
                for entry in entries:
                    lname = entry.name.lower()
                    if lname in ("autorun.inf",) or lname.endswith((".lnk", ".vbs", ".vbe", ".jse")):
                        quarantine_dir.mkdir(parents=True, exist_ok=True)
                        src = Path(entry.path)
                        try:
                            shutil.move(str(src), str(quarantine_dir / entry.name))
                            removed += 1
                        except OSError:
                            try:
                                src.unlink(missing_ok=True)
                                removed += 1
                            except OSError:
                                pass
        except OSError as exc:
            return StepStatus.FAILED, f"Error inspeccionando archivos en {root}: {exc}", "\n".join(logs)

        return (
            StepStatus.SUCCESS,
            f"Atributos ocultos restaurados y {removed} archivo(s) sospechoso(s) (.lnk/autorun/scripts) puestos en cuarentena.",
            "\n".join(logs),
        )

    def _repair_volume_chkdsk(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        if not drive.drive_letter:
            return StepStatus.SKIPPED, "Sin letra de unidad para ejecutar CHKDSK.", ""
        if drive.file_system.upper() == "RAW":
            return (
                StepStatus.SKIPPED,
                "CHKDSK no aplica sobre sistemas de archivos RAW; se requiere reconstrucción de partición.",
                "",
            )

        deep = bool(action.params.get("deep_sector_scan", False))
        flags = ["/f", "/r", "/x"] if deep else ["/f", "/x"]
        if log_cb:
            log_cb(f"Ejecutando chkdsk {drive.drive_letter}: {' '.join(flags)}...")

        res = run_command(
            ["chkdsk.exe", f"{drive.drive_letter}:"] + flags,
            timeout=600 if deep else 240,
            stdin_text="Y\n",
        )
        out = res.combined_output
        lowered = out.lower()
        if "raw" in lowered and "not available" in lowered:
            return StepStatus.FAILED, "Windows reportó volumen RAW; CHKDSK no puede repararlo.", out
        if res.ok or "windows has made corrections" in lowered or "ha realizado correcciones" in lowered or "found no problems" in lowered or "no encontró problemas" in lowered:
            return StepStatus.SUCCESS, f"Sistema de archivos en {drive.drive_letter}: verificado y reparado.", out
        return StepStatus.FAILED, f"CHKDSK finalizó con código {res.returncode}.", out

    def _optimize_ssd_trim(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        logs: list[str] = []
        trim_res = run_command(["fsutil.exe", "behavior", "set", "DisableDeleteNotify", "0"], timeout=30)
        logs.append(trim_res.combined_output)

        if drive.drive_letter:
            opt_res = run_powershell(
                f"Optimize-Volume -DriveLetter {drive.drive_letter} -ReTrim -Verbose",
                timeout=180,
            )
            logs.append(opt_res.combined_output)
            if opt_res.ok:
                return (
                    StepStatus.SUCCESS,
                    f"TRIM habilitado y optimización ReTrim ejecutada en {drive.drive_letter}:.",
                    "\n".join(logs),
                )
            return StepStatus.FAILED, "No se pudo completar ReTrim en el volumen.", "\n".join(logs)

        if trim_res.ok:
            return StepStatus.SUCCESS, "TRIM global de Windows habilitado correctamente.", "\n".join(logs)
        return StepStatus.FAILED, "No se pudo habilitar TRIM.", "\n".join(logs)

    def _restart_usb_pnp(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        if not drive.pnp_instance_id:
            return StepStatus.SKIPPED, "No se detectó identificador PnP para reiniciar el dispositivo.", ""

        res = run_command(
            ["pnputil.exe", "/restart-device", drive.pnp_instance_id],
            timeout=45,
        )
        if res.ok:
            time.sleep(2.0)
            return StepStatus.SUCCESS, "Controlador/dispositivo PnP reiniciado correctamente.", res.combined_output
        return StepStatus.FAILED, "No se pudo reiniciar el dispositivo PnP.", res.combined_output

    def _backup_readable_files(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        if not drive.drive_letter or drive.file_system.upper() == "RAW":
            return (
                StepStatus.SKIPPED,
                "La unidad no tiene sistema de archivos montado para respaldo rápido directo.",
                "",
            )
        result = quick_backup_drive(
            drive_letter=drive.drive_letter,
            backups_root=self.backups_dir,
            drive_label=drive.volume_label or drive.friendly_name,
            progress_cb=log_cb,
        )
        if result.success:
            return StepStatus.SUCCESS, result.message, result.destination_dir
        return StepStatus.FAILED, result.message, ""

    def _rebuild_partition_and_format(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        fs = str(action.params.get("filesystem", "exfat")).lower()
        if fs not in ("exfat", "ntfs", "fat32"):
            fs = "exfat"
        part_style = "gpt" if drive.size_bytes >= 2 * (1024**4) else "mbr"
        label = str(action.params.get("label", "MEMORIA_OK"))[:11]

        lines = [
            f"select disk {drive.disk_number}",
            "online disk noerr",
            "attributes disk clear readonly noerr",
            "clean",
            f"convert {part_style}",
            "create partition primary",
            f'format fs={fs} quick label="{label}"',
            "assign",
        ]
        ok, out = self._run_diskpart(lines, timeout=300)
        if ok:
            time.sleep(1.5)
            return (
                StepStatus.SUCCESS,
                f"Tabla {part_style.upper()} reconstruida y formateada en {fs.upper()} correctamente.",
                out,
            )
        return (
            StepStatus.FAILED,
            "Diskpart no pudo reconstruir o formatear la memoria (revise si existe bloqueo físico de hardware).",
            out,
        )

    def _fix_fake_capacity_partition(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        verified_bytes = action.params.get("verified_real_bytes") or drive.verified_real_bytes
        if not verified_bytes and drive.drive_letter:
            cap_res = test_real_capacity(
                drive.drive_letter,
                max_test_mb=int(action.params.get("max_test_mb", 256)),
                progress_cb=(lambda msg, _pct: log_cb(msg)) if log_cb else None,
            )
            if not cap_res.completed:
                return StepStatus.FAILED, cap_res.message, ""
            if not cap_res.is_fake:
                return StepStatus.SUCCESS, f"No se detectó capacidad falsa. {cap_res.message}", ""
            verified_bytes = cap_res.verified_valid_bytes

        if not verified_bytes or verified_bytes < 16 * 1024 * 1024:
            return (
                StepStatus.BLOCKED,
                "La capacidad física válida es menor a 16 MB; la memoria NAND está severamente dañada o falsificada.",
                "",
            )

        # Dejar un margen de seguridad del 5% por debajo del límite corrupto
        safe_mb = max(16, int((verified_bytes * 0.95) // (1024**2)))
        fs = "fat32" if safe_mb <= 30000 else "exfat"
        lines = [
            f"select disk {drive.disk_number}",
            "attributes disk clear readonly noerr",
            "clean",
            "convert mbr",
            f"create partition primary size={safe_mb}",
            f'format fs={fs} quick label="REAL_{safe_mb}MB"',
            "assign",
        ]
        ok, out = self._run_diskpart(lines, timeout=300)
        if ok:
            return (
                StepStatus.SUCCESS,
                f"Memoria limitada de forma segura a su capacidad física real ({safe_mb} MB en {fs.upper()}) "
                "para evitar futura corrupción de archivos.",
                out,
            )
        return StepStatus.FAILED, "No se pudo reparticionar a la capacidad real.", out

    def _verify_read_write(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        if not drive.drive_letter:
            return StepStatus.FAILED, "La memoria sigue sin letra de unidad asignada.", ""
        root = SafetyGuard.safe_drive_root(drive.drive_letter)
        if not root.exists():
            return StepStatus.FAILED, f"La ruta {root} no responde tras la reparación.", ""

        probe_file = root / ".__reparar_usb_verify__.tmp"
        payload = os.urandom(1024 * 1024)  # 1 MB
        expected = hashlib.sha256(payload).hexdigest()
        try:
            t0 = time.perf_counter()
            with open(probe_file, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            w_s = round(1.0 / max(0.001, time.perf_counter() - t0), 2)

            t1 = time.perf_counter()
            with open(probe_file, "rb") as fh:
                got = fh.read()
            r_s = round(1.0 / max(0.001, time.perf_counter() - t1), 2)

            if hashlib.sha256(got).hexdigest() != expected:
                return (
                    StepStatus.FAILED,
                    "Error de integridad: los datos leídos no coinciden con los escritos (posible NAND defectuosa o capacidad falsa).",
                    "",
                )
            return (
                StepStatus.SUCCESS,
                f"Prueba de escritura/lectura exitosa (1 MB verificado SHA-256 | Escritura: {w_s} MB/s | Lectura: {r_s} MB/s).",
                "",
            )
        except OSError as exc:
            return (
                StepStatus.BLOCKED,
                f"Escritura rechazada por el dispositivo ({exc}). Posible bloqueo físico de hardware.",
                str(exc),
            )
        finally:
            try:
                if probe_file.exists():
                    probe_file.unlink()
            except OSError:
                pass

    def _detect_hardware_lock(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[StepStatus, str, str]:
        return (
            StepStatus.BLOCKED,
            "Se confirmaron indicadores de fallo físico de hardware. El agente detuvo escrituras para evitar daños mayores.",
            "",
        )
