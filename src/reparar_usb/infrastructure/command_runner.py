"""Ejecución controlada y segura de comandos Windows / PowerShell sin ventanas emergentes."""

from __future__ import annotations

import ctypes
import subprocess
import time
from dataclasses import dataclass


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str
    duration_sec: float

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def combined_output(self) -> str:
        parts = [p.strip() for p in (self.stdout, self.stderr) if p and p.strip()]
        return "\n".join(parts)


def is_admin() -> bool:
    """Devuelve True si el proceso corre con privilegios de Administrador en Windows."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _hidden_creation_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_command(
    args: list[str],
    timeout: int = 120,
    stdin_text: str | None = None,
) -> CommandResult:
    """Ejecuta un comando nativo de Windows capturando salida en UTF-8/OEM."""
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            args,
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_hidden_creation_flags(),
        )
        return CommandResult(
            returncode=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            duration_sec=round(time.perf_counter() - started, 2),
        )
    except subprocess.TimeoutExpired as exc:
        return CommandResult(
            returncode=-1,
            stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
            stderr=f"Tiempo de espera agotado ({timeout}s) ejecutando: {' '.join(args)}",
            duration_sec=round(time.perf_counter() - started, 2),
        )
    except OSError as exc:
        return CommandResult(
            returncode=-2,
            stdout="",
            stderr=f"Error del sistema al ejecutar {' '.join(args)}: {exc}",
            duration_sec=round(time.perf_counter() - started, 2),
        )


def run_powershell(script: str, timeout: int = 60) -> CommandResult:
    """Ejecuta un bloque PowerShell limpio con salida UTF-8."""
    wrapped = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$ErrorActionPreference = 'Stop'; "
        + script
    )
    return run_command(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            wrapped,
        ],
        timeout=timeout,
    )
