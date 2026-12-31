"""Configuración portable de la aplicación.

Cuando se ejecuta desde la carpeta compilada (`RepararUSB.exe`), todos los datos
(base de conocimiento del agente, reportes, respaldos y registros) se guardan
en una subcarpeta `data/` al lado del ejecutable para mantener todo en una sola
carpeta portable y ordenada.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def resolve_app_root() -> Path:
    """Devuelve la carpeta raíz portable de ejecución."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # src/reparar_usb/config/settings.py -> raíz del proyecto
    return Path(__file__).resolve().parents[3]


def resolve_asset_path(filename: str) -> Path:
    """Resuelve la ruta de un recurso estático (assets/) tanto en desarrollo como compilado."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / "reparar_usb" / "assets" / filename
            if candidate.exists():
                return candidate
        return Path(sys.executable).resolve().parent / "_internal" / "reparar_usb" / "assets" / filename
    return Path(__file__).resolve().parents[1] / "assets" / filename


@dataclass(frozen=True)
class AppSettings:
    app_name: str
    version: str
    app_root: Path
    data_dir: Path
    db_path: Path
    reports_dir: Path
    backups_dir: Path
    logs_dir: Path
    online_timeout_sec: float = 10.0
    poll_interval_ms: int = 3500
    protected_system_letters: tuple[str, ...] = ("C",)

    def ensure_directories(self) -> None:
        for directory in (
            self.data_dir,
            self.reports_dir,
            self.backups_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


_SETTINGS_CACHE: AppSettings | None = None


def get_settings(override_root: Path | None = None) -> AppSettings:
    global _SETTINGS_CACHE
    if override_root is not None:
        data_dir = override_root / "data"
        settings = AppSettings(
            app_name="Reparar-USB",
            version="1.0.0",
            app_root=override_root,
            data_dir=data_dir,
            db_path=data_dir / "agent_memory.db",
            reports_dir=data_dir / "reportes",
            backups_dir=data_dir / "respaldos",
            logs_dir=data_dir / "logs",
        )
        settings.ensure_directories()
        return settings

    if _SETTINGS_CACHE is None:
        env_root = os.environ.get("REPARAR_USB_HOME")
        root = Path(env_root).resolve() if env_root else resolve_app_root()
        data_dir = root / "data"
        _SETTINGS_CACHE = AppSettings(
            app_name="Reparar-USB",
            version="1.0.0",
            app_root=root,
            data_dir=data_dir,
            db_path=data_dir / "agent_memory.db",
            reports_dir=data_dir / "reportes",
            backups_dir=data_dir / "respaldos",
            logs_dir=data_dir / "logs",
        )
        _SETTINGS_CACHE.ensure_directories()
    return _SETTINGS_CACHE
