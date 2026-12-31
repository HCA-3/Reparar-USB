"""Gestión persistente del consentimiento de permisos, privacidad y estado del tutorial."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

PRIVACY_POLICY_VERSION = "1.0"

PRIVACY_POLICY_HTML = """
<div style="font-family:'Segoe UI',Arial,sans-serif; color:#0f172a; line-height:1.55;">
  <h3 style="color:#1d4ed8; margin-top:0;">Política de Privacidad y Protección de Datos — Reparar-USB</h3>
  <p>
    En <strong>Reparar-USB</strong> tu privacidad y la seguridad de tus archivos son prioridad absoluta.
    Esta política explica de forma clara y transparente cómo opera la aplicación:
  </p>

  <h4 style="color:#0f172a; margin-bottom:4px;">1. Cero extracción de datos de tus dispositivos</h4>
  <p style="margin-top:0;">
    <strong>No se extrae, copia hacia el exterior, analiza remotamente ni comparte ningún dato personal ni archivo</strong>
    almacenado en tus memorias USB, pendrives, tarjetas SD/MicroSD, SSD, discos externos o equipo.
    Tus fotos, documentos, videos y archivos privados permanecen exclusivamente bajo tu control en tu computadora.
  </p>

  <h4 style="color:#0f172a; margin-bottom:4px;">2. Uso exclusivo de internet (solo descarga técnica para el agente)</h4>
  <p style="margin-top:0;">
    La aplicación funciona principalmente de forma <strong>100% local y sin conexión</strong>.
    Únicamente cuando tú lo autorizas, Reparar-USB accede a internet con el <strong>único propósito de descargar
    información técnica pública</strong> (documentación oficial de comandos de almacenamiento de Microsoft Learn y
    catálogo público de fabricantes USB) para:
  </p>
  <ul style="margin-top:4px;">
    <li>Entrenar localmente al agente inteligente con procedimientos oficiales de reparación.</li>
    <li>Mejorar la precisión del diagnóstico técnico de fallas lógicas vs. fallas de hardware.</li>
    <li>Identificar correctamente marcas y controladores de almacenamiento.</li>
  </ul>
  <p style="margin-top:4px;">
    <strong>En ningún caso se envían archivos del dispositivo, nombres de documentos ni datos personales a internet.</strong>
    Además, todo comando descargado pasa por una lista blanca estricta de seguridad antes de guardarse.
  </p>

  <h4 style="color:#0f172a; margin-bottom:4px;">3. Almacenamiento estrictamente local y control total</h4>
  <ul style="margin-top:4px;">
    <li><strong>Memoria del agente:</strong> guardada solo en tu equipo en <code>data/agent_memory.db</code>.</li>
    <li><strong>Reportes Antes y Después:</strong> guardados solo en tu equipo en <code>data/reportes/</code>.</li>
    <li><strong>Respaldos preventivos (Modo Rescate):</strong> guardados solo en tu equipo en <code>data/respaldos/</code> cuando tú lo solicitas.</li>
  </ul>
  <p style="margin-top:6px;">
    Puedes desactivar la descarga de conocimiento por internet en cualquier momento desde la barra superior,
    revisar tus permisos o eliminar la carpeta <code>data/</code> para borrar todo historial local de inmediato.
  </p>
</div>
"""


@dataclass
class UserConsent:
    accepted: bool = False
    policy_version: str = PRIVACY_POLICY_VERSION
    allow_disk_diagnostics: bool = True
    allow_repair_with_confirmation: bool = True
    allow_online_agent_training: bool = True
    tutorial_completed: bool = False
    accepted_at: str = ""


class ConsentManager:
    """Lee y guarda las preferencias de permisos y privacidad en `data/user_consent.json`."""

    def __init__(self, data_dir: Path) -> None:
        self.file_path = data_dir / "user_consent.json"

    def load(self) -> UserConsent:
        if not self.file_path.exists():
            return UserConsent()
        try:
            raw = json.loads(self.file_path.read_text(encoding="utf-8"))
            return UserConsent(
                accepted=bool(raw.get("accepted", False)),
                policy_version=str(raw.get("policy_version", "")),
                allow_disk_diagnostics=bool(raw.get("allow_disk_diagnostics", True)),
                allow_repair_with_confirmation=bool(raw.get("allow_repair_with_confirmation", True)),
                allow_online_agent_training=bool(raw.get("allow_online_agent_training", True)),
                tutorial_completed=bool(raw.get("tutorial_completed", False)),
                accepted_at=str(raw.get("accepted_at", "")),
            )
        except (OSError, json.JSONDecodeError):
            return UserConsent()

    def needs_acceptance(self) -> bool:
        consent = self.load()
        return (not consent.accepted) or (consent.policy_version != PRIVACY_POLICY_VERSION)

    def save(self, consent: UserConsent) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if consent.accepted and not consent.accepted_at:
            consent.accepted_at = datetime.now().isoformat(timespec="seconds")
        consent.policy_version = PRIVACY_POLICY_VERSION
        self.file_path.write_text(
            json.dumps(asdict(consent), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def mark_tutorial_completed(self) -> None:
        consent = self.load()
        consent.tutorial_completed = True
        self.save(consent)
