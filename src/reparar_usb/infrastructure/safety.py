"""Capa de seguridad estricta para impedir operaciones peligrosas o destructivas."""

from __future__ import annotations

import os
import re
from pathlib import Path

from reparar_usb.domain import DriveSnapshot, RepairRisk, StrategyAction


class SafetyViolationError(RuntimeError):
    """Error lanzado cuando una operación viola una política de seguridad."""


# Lista blanca estricta de comandos que la aplicación o conocimiento descargado puede referenciar.
ALLOWED_COMMAND_PREFIXES: tuple[str, ...] = (
    "chkdsk",
    "diskpart",
    "attrib",
    "fsutil",
    "repair-volume",
    "optimize-volume",
    "get-disk",
    "get-physicaldisk",
    "get-storagereliabilitycounter",
    "get-partition",
    "get-volume",
    "set-disk",
    "clear-disk",
    "initialize-disk",
    "new-partition",
    "format-volume",
    "add-partitionaccesspath",
    "restart-pnpdevice",
    "pnputil",
)

FORBIDDEN_COMMAND_PATTERNS: tuple[str, ...] = (
    r"invoke-webrequest",
    r"invoke-expression",
    r"\biex\b",
    r"downloadstring",
    r"encodedcommand",
    r"\bdel\s+/[sqf]",
    r"remove-item\s+.*-recurse",
    r"bcdedit",
    r"reg\s+delete",
    r"format\s+c:",
    r"select\s+disk\s+0\b",
)


class SafetyGuard:
    """Valida cualquier acción sobre discos antes de tocar el sistema."""

    def __init__(self, protected_letters: tuple[str, ...] = ("C",)) -> None:
        sys_drive = os.environ.get("SystemDrive", "C:").rstrip(":").upper()
        letters = {letter.upper().rstrip(":") for letter in protected_letters}
        if sys_drive:
            letters.add(sys_drive)
        self.protected_letters = frozenset(letters)

    def is_protected_system_drive(self, drive: DriveSnapshot) -> bool:
        if drive.is_system_or_boot:
            return True
        if drive.drive_letter and drive.drive_letter.upper().rstrip(":") in self.protected_letters:
            return True
        return False

    def assert_action_allowed(
        self,
        drive: DriveSnapshot,
        action: StrategyAction,
        destructive_confirmed: bool = False,
    ) -> None:
        """Verifica que la acción sea segura sobre el disco indicado."""
        if action.risk == RepairRisk.BLOCKED_HARDWARE:
            raise SafetyViolationError(
                "Acción bloqueada: el dispositivo presenta daño físico de hardware."
            )

        is_sys = self.is_protected_system_drive(drive)
        if is_sys and action.risk in (RepairRisk.DESTRUCTIVE, RepairRisk.MODERATE):
            raise SafetyViolationError(
                f"Bloqueo de seguridad: el disco del sistema ({drive.display_title}) "
                "está protegido contra modificaciones destructivas o estructurales."
            )

        if action.risk == RepairRisk.DESTRUCTIVE and not destructive_confirmed:
            raise SafetyViolationError(
                f"Se requiere confirmación explícita del usuario antes de ejecutar '{action.title}'."
            )

    @staticmethod
    def validate_safe_command_string(command_text: str) -> bool:
        """Valida si un comando aprendido/descargado pertenece a la lista blanca segura."""
        cleaned = command_text.strip()
        if not cleaned:
            return False
        lowered = cleaned.lower()
        for bad_pattern in FORBIDDEN_COMMAND_PATTERNS:
            if re.search(bad_pattern, lowered):
                return False
        return any(lowered.startswith(prefix) for prefix in ALLOWED_COMMAND_PREFIXES)

    @staticmethod
    def safe_drive_root(drive_letter: str) -> Path:
        letter = drive_letter.strip().rstrip(":\\/").upper()
        if len(letter) != 1 or not letter.isalpha():
            raise SafetyViolationError(f"Letra de unidad inválida: {drive_letter!r}")
        return Path(f"{letter}:\\")
