"""Servicio de respaldo rápido (Modo Rescate) previo a reparaciones destructivas."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .safety import SafetyGuard


@dataclass
class BackupResult:
    success: bool
    destination_dir: str
    files_copied: int
    bytes_copied: int
    files_failed: int
    message: str


def quick_backup_drive(
    drive_letter: str,
    backups_root: Path,
    drive_label: str = "memoria",
    max_total_bytes: int = 4 * 1024**3,
    progress_cb: Callable[[str], None] | None = None,
) -> BackupResult:
    """Copia archivos legibles de una unidad antes de formatear/reconstruir particiones."""
    try:
        src_root = SafetyGuard.safe_drive_root(drive_letter)
    except Exception as exc:
        return BackupResult(False, "", 0, 0, 0, str(exc))

    if not src_root.exists():
        return BackupResult(
            False,
            "",
            0,
            0,
            0,
            f"La unidad {drive_letter}: no está accesible para lectura directa (puede estar en RAW).",
        )

    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in drive_label).strip("_") or "memoria"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = backups_root / f"respaldo_{drive_letter.upper()}_{safe_name}_{stamp}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    files_copied = 0
    files_failed = 0
    bytes_copied = 0
    skipped_system = {"System Volume Information", "$RECYCLE.BIN", "RECYCLER"}

    for root, dirs, files in os.walk(src_root):
        dirs[:] = [d for d in dirs if d not in skipped_system]
        rel = Path(root).relative_to(src_root)
        target_sub = dest_dir / rel
        target_sub.mkdir(parents=True, exist_ok=True)

        for fname in files:
            src_file = Path(root) / fname
            # Evita copiar accesos directos sospechosos o autorun durante el rescate
            if fname.lower() in ("autorun.inf", "desktop.ini"):
                continue
            try:
                fsize = src_file.stat().st_size
                if bytes_copied + fsize > max_total_bytes:
                    return BackupResult(
                        True,
                        str(dest_dir),
                        files_copied,
                        bytes_copied,
                        files_failed,
                        f"Respaldo parcial completado (límite de seguridad {max_total_bytes // (1024**3)} GB alcanzado). "
                        f"Copiados {files_copied} archivos en {dest_dir}.",
                    )
                shutil.copy2(src_file, target_sub / fname)
                files_copied += 1
                bytes_copied += fsize
                if progress_cb and files_copied % 10 == 0:
                    progress_cb(f"Respaldando... {files_copied} archivos copiados")
            except OSError:
                files_failed += 1

    if files_copied == 0 and files_failed == 0:
        return BackupResult(
            True,
            str(dest_dir),
            0,
            0,
            0,
            "No se encontraron archivos legibles en la memoria para respaldar.",
        )

    mb = round(bytes_copied / (1024**2), 2)
    return BackupResult(
        True,
        str(dest_dir),
        files_copied,
        bytes_copied,
        files_failed,
        f"Respaldo completado: {files_copied} archivos ({mb} MB) guardados en {dest_dir}"
        + (f" ({files_failed} no legibles)." if files_failed else "."),
    )
