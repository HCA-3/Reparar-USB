"""Módulo de investigación online controlada para ampliar y entrenar al agente local.

Cuando el agente encuentra un síntoma desconocido, un fabricante USB no registrado
o el usuario solicita actualizar conocimientos, este módulo consulta fuentes técnicas
oficiales (Microsoft Learn Storage Docs y base pública de USB IDs), extrae solo
comandos validados por la lista blanca `SafetyGuard`, guarda el conocimiento en SQLite
y refuerza los pesos Bayesianos del agente.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from reparar_usb.domain import KnowledgeEntry, RepairStrategyId
from reparar_usb.infrastructure.safety import SafetyGuard

from .memory_store import AgentMemoryStore


@dataclass
class OnlineSyncResult:
    online_available: bool
    entries_learned: int = 0
    vendors_updated: int = 0
    strategies_reinforced: int = 0
    sources_consulted: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# Mapa de temas -> consultas técnicas oficiales de Windows Storage + estrategia asociada
_RESEARCH_PLAYBOOKS: list[tuple[str, str, str, RepairStrategyId, list[str]]] = [
    (
        "Reparación de errores lógicos CHKDSK / Repair-Volume",
        "raw_or_corrupt|filesystem_corruption",
        "chkdsk repair-volume windows disk corruption",
        RepairStrategyId.REPAIR_VOLUME_CHKDSK,
        ["chkdsk X: /f /x", "Repair-Volume -DriveLetter X -OfflineScanAndFix"],
    ),
    (
        "Reconstrucción de partición RAW con Diskpart",
        "raw_fs",
        "diskpart clean create partition primary format windows",
        RepairStrategyId.REBUILD_PARTITION_AND_FORMAT,
        ["diskpart", "Clear-Disk", "Initialize-Disk", "Format-Volume"],
    ),
    (
        "Desbloqueo de protección contra escritura (ReadOnly)",
        "readonly",
        "diskpart attributes disk clear readonly StorageDevicePolicies",
        RepairStrategyId.CLEAR_SOFT_READONLY,
        ["diskpart", "Set-Disk -IsReadOnly $false"],
    ),
    (
        "Optimización TRIM y salud S.M.A.R.T. para SSD",
        "trim_disabled",
        "Optimize-Volume ReTrim Get-StorageReliabilityCounter fsutil DisableDeleteNotify",
        RepairStrategyId.OPTIMIZE_SSD_TRIM,
        [
            "fsutil behavior set DisableDeleteNotify 0",
            "Optimize-Volume -DriveLetter X -ReTrim",
            "Get-StorageReliabilityCounter",
        ],
    ),
    (
        "Recuperación de atributos ocultos por virus de accesos directos",
        "shortcut_malware",
        "attrib command windows remove hidden system attributes",
        RepairStrategyId.CLEAN_SHORTCUT_VIRUS,
        ["attrib -h -s -r /s /d"],
    ),
    (
        "Reinicio seguro de dispositivos USB PnP",
        "pnp_error",
        "pnputil restart-device windows storage usb",
        RepairStrategyId.RESTART_USB_PNP,
        ["pnputil /restart-device", "Restart-PnpDevice"],
    ),
]


class OnlineKnowledgeResearcher:
    """Consulta internet solo cuando se necesita, valida comandos y entrena al agente."""

    MS_LEARN_SEARCH_API = (
        "https://learn.microsoft.com/api/search?search={query}&locale=es-es&$top=3"
    )
    USB_IDS_URLS = (
        "https://raw.githubusercontent.com/systemd/systemd/main/hwdb.d/usb.ids",
        "http://www.linux-usb.org/usb.ids",
    )

    def __init__(self, store: AgentMemoryStore, timeout_sec: float = 8.0) -> None:
        self.store = store
        self.timeout_sec = timeout_sec

    def _http_get_text(self, url: str, max_bytes: int = 450_000) -> str | None:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Reparar-USB-Agent/1.0 (+https://github.com/HCA-3/Reparar-USB)",
                "Accept": "application/json, text/plain;q=0.9, */*;q=0.5",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read(max_bytes)
                return raw.decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError):
            return None

    def research_symptom(
        self,
        query: str,
        symptom_signature: str,
        fallback_strategy: RepairStrategyId,
        log_cb: Callable[[str], None] | None = None,
    ) -> OnlineSyncResult:
        """Investiga en internet un síntoma específico y entrena el agente local."""
        result = OnlineSyncResult(online_available=False)
        encoded = urllib.parse.quote(query)
        url = self.MS_LEARN_SEARCH_API.format(query=encoded)
        if log_cb:
            log_cb(f"Consultando documentación oficial Microsoft Learn: '{query}'...")

        text = self._http_get_text(url, max_bytes=200_000)
        if not text:
            result.notes.append("Sin conexión a internet o Microsoft Learn no respondió; operando 100% en modo local.")
            return result

        result.online_available = True
        result.sources_consulted.append("Microsoft Learn API")

        try:
            payload = json.loads(text)
            docs = payload.get("results", []) if isinstance(payload, dict) else []
        except json.JSONDecodeError:
            docs = []

        for doc in docs[:3]:
            title = str(doc.get("title") or query).strip()
            doc_url = str(doc.get("url") or url).strip()
            desc = re.sub(r"<[^>]+>", "", str(doc.get("description") or "")).strip()
            inferred_strategy, verified_cmds = self._extract_safe_commands_and_strategy(
                f"{title} {desc} {query}",
                fallback_strategy,
            )
            entry = KnowledgeEntry(
                topic=title[:140],
                symptom_signature=symptom_signature,
                source_name="Microsoft Learn",
                source_url=doc_url,
                recommended_strategy=inferred_strategy.value,
                summary=desc[:400] or f"Referencia técnica oficial sobre {title}.",
                verified_commands=verified_cmds,
            )
            self.store.save_online_knowledge(entry)
            self.store.record_strategy_feedback(
                symptom_signature=symptom_signature,
                strategy_id=inferred_strategy.value,
                success=True,
                reward=0.45,
            )
            result.entries_learned += 1
            result.strategies_reinforced += 1

        if result.entries_learned > 0:
            result.notes.append(
                f"Se descargaron {result.entries_learned} referencias oficiales y se entrenó el agente para '{symptom_signature}'."
            )
        else:
            result.notes.append("Conexión exitosa, pero no se encontraron artículos nuevos relevantes.")
        return result

    def sync_full_knowledge_pack(
        self,
        log_cb: Callable[[str], None] | None = None,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> OnlineSyncResult:
        """Sincroniza documentación oficial de comandos Windows + base de fabricantes USB."""
        aggregate = OnlineSyncResult(online_available=False)
        total_steps = len(_RESEARCH_PLAYBOOKS) + 1

        for idx, (topic, sig, query, strategy, base_cmds) in enumerate(_RESEARCH_PLAYBOOKS):
            pct = int((idx / total_steps) * 100)
            if progress_cb:
                progress_cb(pct, f"Descargando conocimiento ({idx + 1}/{total_steps}): {topic}...")
            if log_cb:
                log_cb(f"[{pct}%] Investigando en línea: {topic}...")
            partial = self.research_symptom(query, sig, strategy)
            if partial.online_available:
                aggregate.online_available = True
                if "Microsoft Learn API" not in aggregate.sources_consulted:
                    aggregate.sources_consulted.append("Microsoft Learn API")
            aggregate.entries_learned += partial.entries_learned
            aggregate.strategies_reinforced += partial.strategies_reinforced

            # Asegurar que los comandos verificados del playbook queden vinculados al conocimiento
            safe_cmds = [c for c in base_cmds if SafetyGuard.validate_safe_command_string(c)]
            if partial.online_available and safe_cmds:
                self.store.save_online_knowledge(
                    KnowledgeEntry(
                        topic=topic,
                        symptom_signature=sig,
                        source_name="Microsoft Learn + Playbook Verificado",
                        source_url=f"https://learn.microsoft.com/search/?terms={urllib.parse.quote(query)}",
                        recommended_strategy=strategy.value,
                        summary=f"Procedimiento verificado con comandos seguros: {', '.join(safe_cmds)}",
                        verified_commands=safe_cmds,
                    )
                )

        # Actualizar diccionario de fabricantes USB (VID -> Fabricante)
        vendor_pct = int(((total_steps - 1) / total_steps) * 100)
        if progress_cb:
            progress_cb(vendor_pct, "Descargando catálogo oficial de fabricantes USB (usb.ids)...")
        if log_cb:
            log_cb(f"[{vendor_pct}%] Descargando catálogo actualizado de fabricantes/controladores USB (usb.ids)...")
        vendors = self._fetch_usb_vendors()
        if vendors:
            aggregate.online_available = True
            aggregate.vendors_updated = self.store.upsert_usb_vendors(vendors)
            aggregate.sources_consulted.append("USB IDs Database")
            aggregate.notes.append(
                f"Catálogo de fabricantes USB actualizado ({aggregate.vendors_updated} fabricantes cargados)."
            )

        if progress_cb:
            progress_cb(
                100,
                "Entrenamiento online completado"
                if aggregate.online_available
                else "Sin conexión a internet (operando en modo local)",
            )

        if aggregate.online_available:
            aggregate.notes.insert(
                0,
                f"Entrenamiento online completado: {aggregate.entries_learned} documentos analizados, "
                f"{aggregate.strategies_reinforced} estrategias reforzadas.",
            )
        else:
            aggregate.notes.append(
                "No se detectó acceso a internet. El agente continuará operando con su base local."
            )
        return aggregate

    def _fetch_usb_vendors(self) -> dict[str, str]:
        for url in self.USB_IDS_URLS:
            raw = self._http_get_text(url, max_bytes=380_000)
            if not raw:
                continue
            vendors: dict[str, str] = {}
            for line in raw.splitlines():
                if not line or line.startswith("#") or line.startswith("\t"):
                    continue
                if line.startswith("C "):
                    break
                match = re.match(r"^([0-9a-fA-F]{4})\s{2,}(.+)$", line)
                if match:
                    vendors[match.group(1).upper()] = match.group(2).strip()
                    if len(vendors) >= 600:
                        break
            if vendors:
                return vendors
        return {}

    @staticmethod
    def _extract_safe_commands_and_strategy(
        text: str,
        fallback: RepairStrategyId,
    ) -> tuple[RepairStrategyId, list[str]]:
        lowered = text.lower()
        candidates: list[str] = []
        strategy = fallback

        if "chkdsk" in lowered or "repair-volume" in lowered:
            candidates.extend(["chkdsk X: /f /x", "Repair-Volume -DriveLetter X -OfflineScanAndFix"])
            strategy = RepairStrategyId.REPAIR_VOLUME_CHKDSK
        if "readonly" in lowered or "writeprotect" in lowered:
            candidates.append("diskpart")
            strategy = RepairStrategyId.CLEAR_SOFT_READONLY
        if "clean" in lowered or "partition" in lowered or "format" in lowered:
            candidates.extend(["diskpart", "Clear-Disk", "Initialize-Disk", "Format-Volume"])
            if fallback == RepairStrategyId.REBUILD_PARTITION_AND_FORMAT:
                strategy = RepairStrategyId.REBUILD_PARTITION_AND_FORMAT
        if "trim" in lowered or "optimize-volume" in lowered or "disabledeletenotify" in lowered:
            candidates.extend(["fsutil behavior set DisableDeleteNotify 0", "Optimize-Volume -DriveLetter X -ReTrim"])
            strategy = RepairStrategyId.OPTIMIZE_SSD_TRIM
        if "attrib" in lowered:
            candidates.append("attrib -h -s -r /s /d")
            strategy = RepairStrategyId.CLEAN_SHORTCUT_VIRUS
        if "pnputil" in lowered or "pnpdevice" in lowered:
            candidates.append("pnputil /restart-device")
            strategy = RepairStrategyId.RESTART_USB_PNP

        verified = []
        for cmd in dict.fromkeys(candidates):
            if SafetyGuard.validate_safe_command_string(cmd):
                verified.append(cmd)
        return strategy, verified
