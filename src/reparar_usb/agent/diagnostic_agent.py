"""Agente autónomo de diagnóstico, planificación y autoaprendizaje para memorias."""

from __future__ import annotations

from typing import Callable

from reparar_usb.domain import (
    AgentStats,
    BeforeAfterReport,
    DiagnosisResult,
    DriveSnapshot,
    FailureCategory,
    MediaKind,
    RepairPlan,
    RepairRisk,
    RepairStepResult,
    RepairStrategyId,
    StepStatus,
    StrategyAction,
)

from .memory_store import AgentMemoryStore
from .online_knowledge import OnlineKnowledgeResearcher, OnlineSyncResult


class DiagnosticAgent:
    """Agente híbrido: reglas de seguridad + memoria episódica + Bayesiano + investigación online."""

    def __init__(
        self,
        store: AgentMemoryStore,
        researcher: OnlineKnowledgeResearcher | None = None,
    ) -> None:
        self.store = store
        self.researcher = researcher or OnlineKnowledgeResearcher(store)

    def diagnose(self, snap: DriveSnapshot) -> DiagnosisResult:
        sig = snap.symptom_signature()
        past_cases = self.store.get_signature_experience_count(sig)
        vendor = self.store.lookup_vendor(snap.vid_pid)
        vendor_note = f"Fabricante/Controlador detectado: {vendor}. " if vendor else ""
        online_notes = self.store.find_online_knowledge(sig, limit=2)
        knowledge_hint = (
            f" Respaldado por {len(online_notes)} referencia(s) técnica(s) en caché."
            if online_notes
            else ""
        )

        # 1) Chequeos estrictos de HARDWARE (detener escrituras destructivas)
        if snap.no_media or snap.size_bytes == 0:
            return DiagnosisResult(
                category=FailureCategory.HARDWARE_NO_MEDIA,
                is_hardware_failure=True,
                severity="Crítica (Hardware)",
                summary="Fallo físico probable: memoria reporta 0 bytes o 'Sin medios (No Media)'.",
                technical_details=(
                    f"{vendor_note}El controlador USB/flash responde al sistema, pero no comunica una capacidad NAND válida. "
                    "Primero puede probarse un reinicio de puerto/PnP; si persiste, es fallo físico del controlador o chip NAND."
                ),
                symptom_signature=sig,
                confidence=0.94,
                agent_reasoning=(
                    f"Regla crítica de hardware activada (size=0 / no_media). Casos previos similares: {past_cases}.{knowledge_hint}"
                ),
                needs_online_research=(vendor is None and bool(snap.vid_pid)),
                learned_from_cases=past_cases,
            )

        if snap.smart.health_status.lower() == "unhealthy" or (
            snap.smart.wear_percent is not None and snap.smart.wear_percent >= 95
        ):
            return DiagnosisResult(
                category=FailureCategory.HARDWARE_SMART_CRITICAL,
                is_hardware_failure=True,
                severity="Crítica (Hardware)",
                summary="Daño físico inminente detectado por telemetría S.M.A.R.T.",
                technical_details=(
                    f"{vendor_note}Estado S.M.A.R.T.: {snap.smart.health_status}, "
                    f"Desgaste NAND: {snap.smart.wear_percent}%, "
                    f"Errores lectura/escritura: {snap.smart.read_errors_total}/{snap.smart.write_errors_total}. "
                    "No se recomienda forzar reparaciones pesadas; respalde sus datos de inmediato."
                ),
                symptom_signature=sig,
                confidence=0.96,
                agent_reasoning=(
                    f"Telemetría S.M.A.R.T. supera el umbral físico seguro. Casos similares analizados: {past_cases}.{knowledge_hint}"
                ),
                needs_online_research=False,
                learned_from_cases=past_cases,
            )

        # 2) Fallas lógicas / software (100% reparables por software salvo bloqueo NAND)
        rec_fs = self._recommend_filesystem(snap)

        if snap.fake_capacity_detected:
            return DiagnosisResult(
                category=FailureCategory.FAKE_CAPACITY,
                is_hardware_failure=False,
                severity="Alta",
                summary="Memoria con capacidad falsa detectada (sobrescritura/corrupción al llenar).",
                technical_details=(
                    f"{vendor_note}La prueba de integridad detectó corrupción antes de alcanzar el tamaño reportado. "
                    "El agente puede crear una partición exacta a la capacidad física real verificada para volverla usable sin corrupción."
                ),
                symptom_signature=sig,
                confidence=0.92,
                agent_reasoning=f"Corrupción determinista verificada por bloques. Experiencia previa: {past_cases} caso(s).{knowledge_hint}",
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.is_readonly or snap.registry_write_protect:
            return DiagnosisResult(
                category=FailureCategory.SOFT_WRITE_PROTECT,
                is_hardware_failure=False,
                severity="Media",
                summary="Memoria protegida contra escritura (Read-Only).",
                technical_details=(
                    f"{vendor_note}Se intentará eliminar la política de Registro WriteProtect y las banderas ReadOnly en disco/volumen. "
                    "Si el controlador rechaza la escritura después del desbloqueo, el agente confirmará desgaste físico NAND."
                ),
                symptom_signature=sig,
                confidence=min(0.95, 0.78 + 0.02 * min(past_cases, 8)),
                agent_reasoning=f"Atributo ReadOnly/WriteProtect activo. El agente validará si es software o bloqueo NAND real (casos previos: {past_cases}).{knowledge_hint}",
                needs_online_research=(past_cases == 0 and not online_notes),
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.has_hidden_shortcut_malware:
            return DiagnosisResult(
                category=FailureCategory.SHORTCUT_MALWARE,
                is_hardware_failure=False,
                severity="Media",
                summary=f"Posible virus de accesos directos / archivos ocultos ({snap.suspicious_files_count} sospechosos).",
                technical_details=(
                    f"{vendor_note}Se detectaron carpetas ocultas del sistema y/o accesos directos `.lnk` o `autorun.inf`. "
                    "Reparable sin borrar tus archivos reales mediante limpieza de atributos y cuarentena."
                ),
                symptom_signature=sig,
                confidence=0.91,
                agent_reasoning=f"Patrón clásico de malware de accesos directos. Reparación no destructiva priorizada (casos previos: {past_cases}).{knowledge_hint}",
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.is_offline or (not snap.drive_letter and snap.allocated_bytes > 0 and snap.file_system.upper() != "RAW"):
            return DiagnosisResult(
                category=FailureCategory.UNASSIGNED_OR_OFFLINE,
                is_hardware_failure=False,
                severity="Media",
                summary="Memoria sin conexión (Offline) o sin letra de unidad asignada.",
                technical_details=(
                    f"{vendor_note}La memoria es reconocida físicamente ({snap.size_gb} GB) pero Windows no la muestra en el Explorador. "
                    "Reparable sin pérdida de datos poniéndola en línea y asignándole una letra."
                ),
                symptom_signature=sig,
                confidence=0.90,
                agent_reasoning=f"Partición existente sin montaje visible. Prioridad no destructiva (casos previos: {past_cases}).{knowledge_hint}",
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.file_system.upper() == "RAW" or snap.partition_style.upper() == "RAW":
            return DiagnosisResult(
                category=FailureCategory.RAW_OR_CORRUPT_PARTITION,
                is_hardware_failure=False,
                severity="Alta",
                summary="Sistema de archivos RAW o tabla de particiones corrupta.",
                technical_details=(
                    f"{vendor_note}Windows no reconoce el sistema de archivos actual ({snap.file_system or 'RAW'}). "
                    f"CHKDSK no funciona sobre RAW; la reparación requiere reconstruir tabla y formatear en {rec_fs} (con confirmación previa)."
                ),
                symptom_signature=sig,
                confidence=min(0.95, 0.85 + 0.015 * min(past_cases, 6)),
                agent_reasoning=f"Estado RAW detectado. Se planifica limpieza y reconstrucción limpia tras confirmación del usuario (casos previos: {past_cases}).{knowledge_hint}",
                needs_online_research=(past_cases == 0 and not online_notes),
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.unallocated_ratio >= 0.25:
            pct = int(snap.unallocated_ratio * 100)
            return DiagnosisResult(
                category=FailureCategory.UNALLOCATED_SPACE,
                is_hardware_failure=False,
                severity="Media",
                summary=f"Espacio sin asignar elevado ({pct}% de la memoria sin aprovechar).",
                technical_details=(
                    f"{vendor_note}Común tras usar la memoria como instalador booteable (ISO) o tras particionado incompleto. "
                    f"Se recomienda respaldo rápido previo y reconstrucción de una partición única al 100% en {rec_fs}."
                ),
                symptom_signature=sig,
                confidence=0.88,
                agent_reasoning=f"Proporción no asignada={pct}%. Ofrece respaldo antes de recuperar el 100% del espacio (casos previos: {past_cases}).{knowledge_hint}",
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.pnp_status.upper() not in ("OK", "UNKNOWN", ""):
            return DiagnosisResult(
                category=FailureCategory.PNP_DRIVER_ISSUE,
                is_hardware_failure=False,
                severity="Media",
                summary=f"Anomalía en el controlador PnP de Windows ({snap.pnp_status}).",
                technical_details=f"{vendor_note}Se reiniciará el dispositivo PnP y se validará el sistema de archivos.",
                symptom_signature=sig,
                confidence=0.82,
                agent_reasoning=f"Estado PnP anómalo ({snap.pnp_status}). Experiencia previa: {past_cases} casos.{knowledge_hint}",
                needs_online_research=(past_cases == 0 and not online_notes),
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.media_kind == MediaKind.SSD and snap.smart.trim_enabled is False:
            return DiagnosisResult(
                category=FailureCategory.SSD_DEGRADED,
                is_hardware_failure=False,
                severity="Baja",
                summary="SSD con TRIM desactivado (posible degradación de velocidad).",
                technical_details=(
                    f"{vendor_note}Habilitar TRIM y ejecutar ReTrim recupera el rendimiento de escritura y prolonga la vida del SSD."
                ),
                symptom_signature=sig,
                confidence=0.93,
                agent_reasoning=f"SSD saludable pero sin TRIM. Reparación 100% segura sin borrado (casos previos: {past_cases}).{knowledge_hint}",
                recommended_filesystem="NTFS",
                learned_from_cases=past_cases,
            )

        if snap.drive_letter and (not snap.readable or not snap.writable):
            return DiagnosisResult(
                category=FailureCategory.FILESYSTEM_CORRUPTION,
                is_hardware_failure=False,
                severity="Alta",
                summary="Errores lógicos de lectura/escritura o estructura del sistema de archivos.",
                technical_details=(
                    f"{vendor_note}La unidad tiene letra ({snap.drive_letter}:) pero falla al leer o escribir. "
                    "Primero se intentará reparación no destructiva (CHKDSK / desbloqueo) y verificación de escritura."
                ),
                symptom_signature=sig,
                confidence=0.80,
                agent_reasoning=f"Fallo de acceso lógico detectado. Se inicia escalamiento seguro (casos previos: {past_cases}).{knowledge_hint}",
                needs_online_research=(past_cases == 0 and not online_notes),
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        if snap.issues_detected:
            return DiagnosisResult(
                category=FailureCategory.UNKNOWN_LOGICAL,
                is_hardware_failure=False,
                severity="Baja",
                summary="Se detectaron alertas menores que requieren verificación lógica.",
                technical_details=f"{vendor_note}Hallazgos: {'; '.join(snap.issues_detected)}.",
                symptom_signature=sig,
                confidence=0.72,
                agent_reasoning=f"Síntoma poco común; se sugiere verificación CHKDSK y consulta online si persiste.{knowledge_hint}",
                needs_online_research=True,
                recommended_filesystem=rec_fs,
                learned_from_cases=past_cases,
            )

        return DiagnosisResult(
            category=FailureCategory.HEALTHY,
            is_hardware_failure=False,
            severity="OK",
            summary="La memoria se encuentra saludable y operativa.",
            technical_details=(
                f"{vendor_note}No se detectaron fallas lógicas ni alertas críticas de hardware. "
                "Puedes ejecutar mantenimiento preventivo, prueba de capacidad real o verificación de velocidad."
            ),
            symptom_signature=sig,
            confidence=0.95,
            agent_reasoning=f"Todos los chequeos lógicos y de montaje superados (Salud: {snap.health_score}%).{knowledge_hint}",
            recommended_filesystem=rec_fs,
            learned_from_cases=past_cases,
        )

    def build_repair_plan(
        self,
        snap: DriveSnapshot,
        diagnosis: DiagnosisResult,
        include_backup_when_destructive: bool = True,
        allow_destructive_fallback: bool = True,
    ) -> RepairPlan:
        """Genera un plan paso a paso ordenado por seguridad y probabilidad aprendida."""
        sig = diagnosis.symptom_signature

        if diagnosis.is_hardware_failure:
            actions: list[StrategyAction] = []
            if diagnosis.category == FailureCategory.HARDWARE_NO_MEDIA and snap.pnp_instance_id:
                prob, _ = self.store.get_strategy_score(sig, RepairStrategyId.RESTART_USB_PNP.value)
                actions.append(
                    StrategyAction(
                        strategy_id=RepairStrategyId.RESTART_USB_PNP,
                        title="Intento seguro: Reiniciar controlador USB PnP",
                        description="Única acción no invasiva para descartar puerto o driver bloqueado antes de confirmar daño físico.",
                        risk=RepairRisk.SAFE,
                        estimated_success_prob=prob,
                        command_preview=f"pnputil /restart-device {snap.pnp_instance_id}",
                    )
                )
            return RepairPlan(
                diagnosis=diagnosis,
                actions=actions,
                requires_destructive_confirmation=False,
                can_backup_first=snap.readable and bool(snap.drive_letter),
                blocked_reason=(
                    "Se detectó posible daño físico de hardware. El agente bloqueó el formateo y las escrituras "
                    "intensivas para proteger los datos restantes."
                ),
            )

        actions = []
        cat = diagnosis.category
        fs = diagnosis.recommended_filesystem

        def add_action(
            sid: RepairStrategyId,
            title: str,
            desc: str,
            risk: RepairRisk,
            cmd: str,
            requires_conf: bool = False,
            params: dict | None = None,
        ) -> None:
            prob, _ = self.store.get_strategy_score(sig, sid.value)
            actions.append(
                StrategyAction(
                    strategy_id=sid,
                    title=title,
                    description=desc,
                    risk=risk,
                    estimated_success_prob=prob,
                    requires_confirmation=requires_conf,
                    command_preview=cmd,
                    params=params or {},
                )
            )

        if cat == FailureCategory.PNP_DRIVER_ISSUE:
            add_action(
                RepairStrategyId.RESTART_USB_PNP,
                "Reiniciar dispositivo y controlador USB (PnP)",
                "Restablece el estado del controlador USB en Windows sin tocar tus datos.",
                RepairRisk.SAFE,
                f"pnputil /restart-device {snap.pnp_instance_id}",
            )

        if cat == FailureCategory.UNASSIGNED_OR_OFFLINE:
            add_action(
                RepairStrategyId.BRING_ONLINE_AND_ASSIGN,
                "Poner disco en línea y asignar letra de unidad",
                "Hace visible nuevamente la memoria en el Explorador sin borrar datos.",
                RepairRisk.SAFE,
                f"Set-Disk -Number {snap.disk_number} -IsOffline $false; Add-PartitionAccessPath -AssignDriveLetter",
            )

        if cat == FailureCategory.SOFT_WRITE_PROTECT:
            add_action(
                RepairStrategyId.CLEAR_SOFT_READONLY,
                "Quitar protección contra escritura (Registro y Diskpart)",
                "Limpia WriteProtect en Registro y atributos ReadOnly del disco/volumen.",
                RepairRisk.MODERATE,
                f"diskpart: select disk {snap.disk_number} -> attributes disk clear readonly",
            )
            if snap.drive_letter and snap.file_system.upper() != "RAW":
                add_action(
                    RepairStrategyId.REPAIR_VOLUME_CHKDSK,
                    "Reparar errores lógicos del sistema de archivos (CHKDSK)",
                    "Verifica y corrige inconsistencias de archivos tras liberar la escritura.",
                    RepairRisk.SAFE,
                    f"chkdsk {snap.drive_letter}: /f /x",
                )

        if cat == FailureCategory.SHORTCUT_MALWARE:
            add_action(
                RepairStrategyId.CLEAN_SHORTCUT_VIRUS,
                "Desocultar archivos y poner en cuarentena accesos directos maliciosos",
                "Ejecuta attrib -h -s -r /s /d y mueve `.lnk`/autorun sospechosos a cuarentena.",
                RepairRisk.MODERATE,
                f"attrib -h -s -r /s /d {snap.drive_letter}:\\*.*",
            )
            add_action(
                RepairStrategyId.REPAIR_VOLUME_CHKDSK,
                "Verificar integridad de carpetas y sistema de archivos",
                "Asegura que el malware no haya dejado sectores lógicos corruptos.",
                RepairRisk.SAFE,
                f"chkdsk {snap.drive_letter}: /f /x",
            )

        if cat == FailureCategory.FILESYSTEM_CORRUPTION or cat == FailureCategory.UNKNOWN_LOGICAL:
            if snap.is_readonly or snap.registry_write_protect:
                add_action(
                    RepairStrategyId.CLEAR_SOFT_READONLY,
                    "Desbloquear atributos de solo lectura",
                    "Elimina posibles bloqueos lógicos antes de reparar.",
                    RepairRisk.MODERATE,
                    f"diskpart: select disk {snap.disk_number} -> attributes disk clear readonly",
                )
            add_action(
                RepairStrategyId.REPAIR_VOLUME_CHKDSK,
                "Reparación lógica profunda (CHKDSK /f /x)",
                "Repara tablas de archivos, índices corruptos y clústeres perdidos sin formatear.",
                RepairRisk.SAFE,
                f"chkdsk {snap.drive_letter}: /f /x",
            )

        if cat == FailureCategory.SSD_DEGRADED:
            add_action(
                RepairStrategyId.OPTIMIZE_SSD_TRIM,
                "Habilitar TRIM y optimizar SSD (ReTrim)",
                "Activa DisableDeleteNotify=0 y ejecuta Optimize-Volume -ReTrim.",
                RepairRisk.SAFE,
                f"fsutil behavior set DisableDeleteNotify 0; Optimize-Volume -DriveLetter {snap.drive_letter} -ReTrim",
            )

        if cat in (FailureCategory.RAW_OR_CORRUPT_PARTITION, FailureCategory.UNALLOCATED_SPACE):
            if include_backup_when_destructive and snap.readable and snap.drive_letter and snap.file_system.upper() != "RAW":
                add_action(
                    RepairStrategyId.BACKUP_READABLE_FILES,
                    "Respaldo rápido previo (Modo Rescate)",
                    "Copia archivos legibles a una carpeta segura del PC antes de reconstruir la memoria.",
                    RepairRisk.SAFE,
                    f"Respaldo seguro desde {snap.drive_letter}:\\ -> data/respaldos/",
                )
            if allow_destructive_fallback:
                add_action(
                    RepairStrategyId.REBUILD_PARTITION_AND_FORMAT,
                    f"Reconstruir tabla de particiones y formatear en {fs}",
                    "Limpia la tabla dañada, crea una partición primaria al 100% y formatea en limpio.",
                    RepairRisk.DESTRUCTIVE,
                    f"diskpart: select disk {snap.disk_number} -> clean -> create partition primary -> format fs={fs.lower()} quick -> assign",
                    requires_conf=True,
                    params={"filesystem": fs},
                )

        if cat == FailureCategory.FAKE_CAPACITY:
            if include_backup_when_destructive and snap.readable and snap.drive_letter:
                add_action(
                    RepairStrategyId.BACKUP_READABLE_FILES,
                    "Respaldo rápido previo de archivos legibles",
                    "Salva archivos sanos antes de limitar la memoria a su capacidad física real.",
                    RepairRisk.SAFE,
                    f"Respaldo seguro desde {snap.drive_letter}:\\ -> data/respaldos/",
                )
            add_action(
                RepairStrategyId.FIX_FAKE_CAPACITY_PARTITION,
                "Reparticionar a la capacidad física real verificada",
                "Elimina el espacio falso inexistente para que la memoria nunca vuelva a corromper archivos.",
                RepairRisk.DESTRUCTIVE,
                f"diskpart: select disk {snap.disk_number} -> clean -> create partition primary size=<REAL_MB> -> format",
                requires_conf=True,
                params={"verified_real_bytes": snap.verified_real_bytes},
            )

        if cat == FailureCategory.HEALTHY:
            if snap.media_kind == MediaKind.SSD:
                add_action(
                    RepairStrategyId.OPTIMIZE_SSD_TRIM,
                    "Optimización preventiva TRIM (SSD)",
                    "Mantiene la velocidad y vida útil del SSD.",
                    RepairRisk.SAFE,
                    f"Optimize-Volume -DriveLetter {snap.drive_letter} -ReTrim",
                )
            elif snap.drive_letter and not snap.is_system_or_boot:
                add_action(
                    RepairStrategyId.REPAIR_VOLUME_CHKDSK,
                    "Chequeo preventivo de integridad (CHKDSK /f /x)",
                    "Verifica que no haya errores ocultos en el sistema de archivos.",
                    RepairRisk.SAFE,
                    f"chkdsk {snap.drive_letter}: /f /x",
                )

        # Siempre cerrar con verificación real de escritura/lectura en memorias no del SO
        if not snap.is_system_or_boot and actions:
            add_action(
                RepairStrategyId.VERIFY_READ_WRITE,
                "Validación final de lectura/escritura (SHA-256)",
                "Escribe y verifica un bloque de prueba para confirmar que la memoria quedó 100% operativa.",
                RepairRisk.SAFE,
                "Prueba temporal SHA-256 (1 MB) + limpieza automática",
            )

        # Ordenar acciones no destructivas con igual prioridad por probabilidad aprendida,
        # preservando el orden lógico (respaldo antes de destruir, verificación al final).
        requires_dest = any(a.risk == RepairRisk.DESTRUCTIVE for a in actions)
        can_backup = snap.readable and bool(snap.drive_letter) and snap.file_system.upper() != "RAW"

        return RepairPlan(
            diagnosis=diagnosis,
            actions=actions,
            requires_destructive_confirmation=requires_dest,
            can_backup_first=can_backup,
        )

    def auto_research_if_needed(
        self,
        snap: DriveSnapshot,
        diagnosis: DiagnosisResult,
        allow_internet: bool = True,
        log_cb: Callable[[str], None] | None = None,
    ) -> OnlineSyncResult | None:
        """Si el agente detecta poca experiencia o un caso nuevo, investiga online y se entrena."""
        if not allow_internet or not diagnosis.needs_online_research:
            return None

        query_map = {
            FailureCategory.RAW_OR_CORRUPT_PARTITION: "diskpart clean create partition primary RAW volume windows",
            FailureCategory.SOFT_WRITE_PROTECT: "diskpart attributes disk clear readonly WriteProtect windows",
            FailureCategory.FILESYSTEM_CORRUPTION: "chkdsk Repair-Volume fix corrupt usb drive windows",
            FailureCategory.PNP_DRIVER_ISSUE: "pnputil restart-device usb storage error windows",
            FailureCategory.HARDWARE_NO_MEDIA: f"usb flash drive no media 0 bytes {snap.vid_pid}",
            FailureCategory.UNKNOWN_LOGICAL: "windows storage repair-volume diskpart troubleshooting",
        }
        query = query_map.get(diagnosis.category, "windows usb storage repair chkdsk diskpart")
        fallback_strat = (
            RepairStrategyId.REBUILD_PARTITION_AND_FORMAT
            if diagnosis.category == FailureCategory.RAW_OR_CORRUPT_PARTITION
            else RepairStrategyId.REPAIR_VOLUME_CHKDSK
        )
        return self.researcher.research_symptom(
            query=query,
            symptom_signature=diagnosis.symptom_signature,
            fallback_strategy=fallback_strat,
            log_cb=log_cb,
        )

    def learn_from_outcome(
        self,
        report: BeforeAfterReport,
        is_simulated: bool = False,
    ) -> tuple[float, str]:
        """Calcula recompensa real Antes vs. Después y actualiza los pesos del agente."""
        delta = report.after.health_score - report.before.health_score
        report.health_delta = delta

        # Determinar si se confirmó fallo físico (por ejemplo, bloqueo NAND tras clear readonly)
        if any(s.status == StepStatus.BLOCKED for s in report.steps):
            report.hardware_fault_confirmed = True

        if report.hardware_fault_confirmed:
            reward = 0.65  # Acertó al detenerse y proteger la unidad ante daño físico
            note = (
                "El agente confirmó un límite físico de hardware (bloqueo NAND o fallo crítico) "
                "y registró este perfil para detectarlo más rápido en el futuro."
            )
        elif report.overall_success and report.after.health_score >= 85:
            reward = min(1.0, 0.75 + max(0, delta) / 100.0)
            note = (
                f"Reparación exitosa (+{delta} pts de salud). El agente reforzó positivamente "
                f"las estrategias usadas para la firma '{report.diagnosis.symptom_signature}'."
            )
        elif delta > 0:
            reward = round(0.35 + (delta / 150.0), 3)
            note = (
                f"Mejora parcial (+{delta} pts de salud). El agente ajustó probabilidades para "
                f"priorizar estrategias complementarias en '{report.diagnosis.symptom_signature}'."
            )
        else:
            reward = 0.0
            note = (
                f"La estrategia no mejoró la salud ({delta} pts). El agente redujo la prioridad "
                f"de los pasos fallidos para '{report.diagnosis.symptom_signature}'."
            )

        report.reward_score = round(reward, 3)
        report.agent_learning_note = note

        sig = report.diagnosis.symptom_signature
        for step in report.steps:
            if step.status in (StepStatus.SKIPPED, StepStatus.PENDING):
                continue
            step_ok = step.status == StepStatus.SUCCESS
            self.store.record_strategy_feedback(
                symptom_signature=sig,
                strategy_id=step.strategy_id.value,
                success=step_ok,
                reward=reward if step_ok else 0.0,
            )

        self.store.save_episode(report, is_simulated=is_simulated)
        return report.reward_score, note

    def get_stats(self) -> AgentStats:
        return self.store.get_stats()

    @staticmethod
    def _recommend_filesystem(snap: DriveSnapshot) -> str:
        if snap.media_kind in (MediaKind.SSD, MediaKind.HDD, MediaKind.EXTERNAL):
            return "NTFS"
        if snap.size_bytes > 32 * (1024**3):
            return "exFAT"
        return "FAT32" if snap.size_bytes <= 16 * (1024**3) else "exFAT"
