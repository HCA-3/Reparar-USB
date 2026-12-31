"""Ventana principal de Reparar-USB: limpia, amigable y enfocada en Estado Actual + Antes/Después."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from reparar_usb import APP_NAME, __version__
from reparar_usb.agent import OnlineSyncResult, TrainingSummary
from reparar_usb.application import RepairOrchestrator
from reparar_usb.config import ConsentManager, UserConsent
from reparar_usb.domain import BeforeAfterReport, DiagnosisResult, DriveSnapshot, RepairPlan, StepStatus
from reparar_usb.infrastructure import FakeCapacityResult, is_admin
from reparar_usb.infrastructure.backup_service import BackupResult, quick_backup_drive
from reparar_usb.infrastructure.drive_detector import compute_health_score

from .dialogs import ConsentDialog, TutorialDialog
from .widgets import AgentChatWidget, AgentPanel, BeforeAfterView, HealthGauge, HistoryPanel, WatermarkOverlay
from .workers import TaskWorker


class MainWindow(QMainWindow):
    """Interfaz principal con detección automática de memorias y agente inteligente."""

    def __init__(
        self,
        orchestrator: RepairOrchestrator,
        consent_manager: ConsentManager | None = None,
    ) -> None:
        super().__init__()
        self.orchestrator = orchestrator
        self.consent_manager = consent_manager or ConsentManager(orchestrator.settings.data_dir)
        self._consent: UserConsent = self.consent_manager.load()
        self._drives: list[DriveSnapshot] = []
        self._selected_disk_number: int | None = None
        self._current_diagnosis: DiagnosisResult | None = None
        self._current_plan: RepairPlan | None = None
        self._last_announced_disk: tuple[int, str] | None = None
        self._active_worker: TaskWorker | None = None
        self._scan_worker: TaskWorker | None = None
        self._is_busy = False

        self.setWindowTitle(f"{APP_NAME} v{__version__} — Diagnóstico y Reparación Inteligente de Memorias")
        self.resize(1340, 850)
        self.setMinimumSize(1080, 700)

        self._build_ui()
        self._watermark = WatermarkOverlay(self, width_px=126, opacity=0.25, margin=18)
        self._setup_auto_refresh()
        self.refresh_drives()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_v = QVBoxLayout(root)
        main_v.setContentsMargins(0, 0, 0, 0)
        main_v.setSpacing(0)

        # 1) Barra superior
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setMinimumHeight(68)
        h_row = QHBoxLayout(header)
        h_row.setContentsMargins(16, 10, 16, 10)
        h_row.setSpacing(10)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(2)
        brand_lbl = QLabel(f"{APP_NAME}")
        brand_lbl.setStyleSheet("font-size: 18px; font-weight: 800; color: #1d4ed8; background: transparent;")
        brand_sub = QLabel("Reparación inteligente de USB, Pendrive, SD, SSD y Discos Externos")
        brand_sub.setObjectName("Muted")
        brand_col.addWidget(brand_lbl)
        brand_col.addWidget(brand_sub)
        h_row.addLayout(brand_col, 1)

        self.internet_chk = QCheckBox("Aprendizaje online")
        self.internet_chk.setChecked(self._consent.allow_online_agent_training)
        self.internet_chk.setToolTip(
            "Si está activo, el agente solo descarga documentación oficial para entrenarse y mejorar diagnósticos. Nunca extrae ni sube datos."
        )
        self.internet_chk.stateChanged.connect(self._on_internet_toggle)
        h_row.addWidget(self.internet_chk)

        admin_ok = is_admin()
        self.admin_pill = QLabel("Administrador" if admin_ok else "Sin Admin (solo diagnóstico)")
        self.admin_pill.setObjectName("PillOk" if admin_ok else "PillWarn")
        h_row.addWidget(self.admin_pill)

        self.tutorial_btn = QPushButton("Tutorial")
        self.tutorial_btn.setToolTip("Abrir guía interactiva paso a paso de cómo funciona la aplicación")
        self.tutorial_btn.clicked.connect(self.open_tutorial)
        h_row.addWidget(self.tutorial_btn)

        self.privacy_btn = QPushButton("Privacidad")
        self.privacy_btn.setToolTip("Ver Política de Privacidad de Datos y administrar permisos")
        self.privacy_btn.clicked.connect(self.open_privacy_and_permissions)
        h_row.addWidget(self.privacy_btn)

        self.refresh_btn = QPushButton("Actualizar")
        self.refresh_btn.setToolTip("Volver a escanear las memorias conectadas")
        self.refresh_btn.clicked.connect(self.refresh_drives)
        h_row.addWidget(self.refresh_btn)

        main_v.addWidget(header)

        # 2) Cuerpo principal con divisor ajustable (QSplitter): Barra lateral izquierda + Pestañas derechas
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(2)
        splitter.setChildrenCollapsible(False)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(310)
        sidebar.setMaximumWidth(460)
        s_col = QVBoxLayout(sidebar)
        s_col.setContentsMargins(12, 14, 12, 12)
        s_col.setSpacing(10)

        s_hdr = QHBoxLayout()
        s_title = QLabel("Memorias Conectadas")
        s_title.setObjectName("SectionTitle")
        self.drive_count_pill = QLabel("0")
        self.drive_count_pill.setObjectName("PillInfo")
        s_hdr.addWidget(s_title, 1)
        s_hdr.addWidget(self.drive_count_pill)
        s_col.addLayout(s_hdr)

        s_hint = QLabel("Conecta tu USB, SD o SSD y aparecerá con su nombre y salud actual.")
        s_hint.setObjectName("Muted")
        s_hint.setWordWrap(True)
        s_col.addWidget(s_hint)

        self.drive_list = QListWidget()
        self.drive_list.setWordWrap(True)
        self.drive_list.setUniformItemSizes(False)
        self.drive_list.setSpacing(4)
        self.drive_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.drive_list.currentRowChanged.connect(self._on_drive_selected)
        s_col.addWidget(self.drive_list, 1)

        self.status_footer = QLabel("Listo.")
        self.status_footer.setObjectName("Muted")
        self.status_footer.setWordWrap(True)
        s_col.addWidget(self.status_footer)

        splitter.addWidget(sidebar)

        # Pestañas principales
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        self.dashboard_tab = self._build_dashboard_tab()
        self.before_after_view = BeforeAfterView(self.orchestrator.settings.reports_dir)
        self.agent_panel = AgentPanel(self.orchestrator.memory)
        self.agent_panel.train_requested.connect(self._on_train_agent)
        self.agent_panel.sync_online_requested.connect(self._on_sync_online)
        self.history_panel = HistoryPanel(
            self.orchestrator.memory,
            self.orchestrator.settings.reports_dir,
            self.orchestrator.settings.backups_dir,
        )

        self.tabs.addTab(self.dashboard_tab, "Estado Actual y Reparación")
        self.tabs.addTab(self.before_after_view, "Antes y Después")
        self.tabs.addTab(self.agent_panel, "Agente Inteligente")
        self.tabs.addTab(self.history_panel, "Historial")

        splitter.addWidget(self.tabs)
        splitter.setSizes([340, 1000])
        main_v.addWidget(splitter, 1)

    def _build_dashboard_tab(self) -> QWidget:
        wrapper = QWidget()
        outer = QVBoxLayout(wrapper)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(14)

        # Tarjeta principal de Estado Actual
        hero = QFrame()
        hero.setObjectName("Card")
        hero_row = QHBoxLayout(hero)
        hero_row.setContentsMargins(18, 16, 18, 16)
        hero_row.setSpacing(18)

        self.current_gauge = HealthGauge(caption="ACTUAL", size=128)
        hero_row.addWidget(self.current_gauge)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)

        top_line = QHBoxLayout()
        top_line.setSpacing(10)
        self.drive_title_lbl = QLabel("Selecciona una memoria en el panel izquierdo")
        self.drive_title_lbl.setObjectName("TitleLarge")
        self.drive_title_lbl.setWordWrap(True)
        self.drive_badge_pill = QLabel("En espera")
        self.drive_badge_pill.setObjectName("PillInfo")
        top_line.addWidget(self.drive_title_lbl, 1)
        top_line.addWidget(self.drive_badge_pill, 0, Qt.AlignmentFlag.AlignTop)
        info_col.addLayout(top_line)

        self.drive_meta_lbl = QLabel("Conecta cualquier USB, Pendrive, SD, SSD o disco externo.")
        self.drive_meta_lbl.setObjectName("Muted")
        self.drive_meta_lbl.setWordWrap(True)
        info_col.addWidget(self.drive_meta_lbl)

        # Grid de especificaciones en tiempo real (espaciado flexible con ajuste de texto)
        specs = QGridLayout()
        specs.setHorizontalSpacing(20)
        specs.setVerticalSpacing(10)
        specs.setColumnStretch(0, 1)
        specs.setColumnStretch(1, 1)
        specs.setColumnStretch(2, 1)
        self.spec_name = self._spec_item(specs, 0, 0, "Nombre / Etiqueta:")
        self.spec_fs = self._spec_item(specs, 0, 1, "Sistema de archivos:")
        self.spec_size = self._spec_item(specs, 0, 2, "Capacidad / Libre:")
        self.spec_part = self._spec_item(specs, 1, 0, "Partición / Bus:")
        self.spec_rw = self._spec_item(specs, 1, 1, "Lectura / Escritura:")
        self.spec_smart = self._spec_item(specs, 1, 2, "S.M.A.R.T. / Desgaste:")
        self.spec_extra = self._spec_item(specs, 2, 0, "Protección / TRIM:")
        info_col.addLayout(specs)
        hero_row.addLayout(info_col, 1)
        layout.addWidget(hero)

        # Tarjeta de Diagnóstico del Agente
        self.diag_box = QFrame()
        self.diag_box.setObjectName("AlertInfo")
        d_col = QVBoxLayout(self.diag_box)
        d_col.setContentsMargins(16, 12, 16, 12)
        d_col.setSpacing(6)

        d_hdr = QHBoxLayout()
        self.diag_title = QLabel("Diagnóstico Inteligente del Agente")
        self.diag_title.setObjectName("SectionTitle")
        self.diag_conf_pill = QLabel("Confianza: --")
        self.diag_conf_pill.setObjectName("PillInfo")
        d_hdr.addWidget(self.diag_title, 1)
        d_hdr.addWidget(self.diag_conf_pill)
        d_col.addLayout(d_hdr)

        self.diag_summary = QLabel("Selecciona una unidad para analizarla automáticamente.")
        self.diag_summary.setWordWrap(True)
        self.diag_summary.setStyleSheet("font-weight: 600; background: transparent;")
        self.diag_details = QLabel("")
        self.diag_details.setWordWrap(True)
        self.diag_details.setStyleSheet("color: #334155; background: transparent;")
        self.diag_reasoning = QLabel("")
        self.diag_reasoning.setObjectName("Muted")
        self.diag_reasoning.setWordWrap(True)
        d_col.addWidget(self.diag_summary)
        d_col.addWidget(self.diag_details)
        d_col.addWidget(self.diag_reasoning)
        layout.addWidget(self.diag_box)

        # Barra de acciones principales
        act_card = QFrame()
        act_card.setObjectName("Card")
        a_col = QVBoxLayout(act_card)
        a_col.setContentsMargins(16, 14, 16, 14)
        a_col.setSpacing(10)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.repair_btn = QPushButton("Diagnosticar y Reparar con Agente")
        self.repair_btn.setObjectName("PrimaryBtn")
        self.repair_btn.setEnabled(False)
        self.repair_btn.clicked.connect(self._on_start_repair)
        btn_row.addWidget(self.repair_btn)

        self.fake_test_btn = QPushButton("Probar Capacidad Real (Fake USB)")
        self.fake_test_btn.setEnabled(False)
        self.fake_test_btn.clicked.connect(self._on_run_fake_test)
        btn_row.addWidget(self.fake_test_btn)

        self.backup_btn = QPushButton("Respaldo Rápido (Modo Rescate)")
        self.backup_btn.setEnabled(False)
        self.backup_btn.clicked.connect(self._on_quick_backup)
        btn_row.addWidget(self.backup_btn)

        btn_row.addStretch()
        a_col.addLayout(btn_row)

        self.plan_preview_lbl = QLabel("Plan sugerido por el agente: —")
        self.plan_preview_lbl.setWordWrap(True)
        self.plan_preview_lbl.setStyleSheet("color: #334155; background: transparent;")
        a_col.addWidget(self.plan_preview_lbl)

        layout.addWidget(act_card)

        # Chatbot interactivo del Agente con progreso porcentual y alertas de problemas
        self.agent_chat = AgentChatWidget(context_provider=self._chat_context)
        self.agent_chat.quick_action_requested.connect(self._on_chat_quick_action)
        layout.addWidget(self.agent_chat)

        layout.addStretch()
        return wrapper

    def _spec_item(self, grid: QGridLayout, row: int, col: int, title: str) -> QLabel:
        box = QVBoxLayout()
        box.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("Muted")
        v = QLabel("—")
        v.setWordWrap(True)
        v.setStyleSheet("font-weight: 600; color: #0f172a; background: transparent;")
        box.addWidget(t)
        box.addWidget(v)
        grid.addLayout(box, row, col, Qt.AlignmentFlag.AlignTop)
        return v

    def _setup_auto_refresh(self) -> None:
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(self.orchestrator.settings.poll_interval_ms)
        self._poll_timer.timeout.connect(self._auto_refresh_tick)
        self._poll_timer.start()

    def _auto_refresh_tick(self) -> None:
        if self._is_busy or (self._scan_worker and self._scan_worker.isRunning()):
            return
        self.refresh_drives(silent=True)

    def refresh_drives(self, silent: bool = False) -> None:
        if self._scan_worker and self._scan_worker.isRunning():
            return
        if not silent:
            self.status_footer.setText("Escaneando memorias conectadas...")
        worker = TaskWorker(self.orchestrator.scan_drives, False)
        worker.result_signal.connect(self._on_drives_loaded)
        worker.error_signal.connect(lambda err: self.status_footer.setText(f"Error escaneando: {err}"))
        self._scan_worker = worker
        worker.start()

    def _on_drives_loaded(self, drives: list[DriveSnapshot]) -> None:
        # Preservar marca de capacidad falsa si el usuario acaba de correr la prueba en esta sesión
        prev_fake = {
            d.disk_number: (d.fake_capacity_detected, d.verified_real_bytes)
            for d in self._drives
            if d.fake_capacity_detected
        }
        for d in drives:
            if d.disk_number in prev_fake:
                d.fake_capacity_detected, d.verified_real_bytes = prev_fake[d.disk_number]
                d.health_score, d.issues_detected = compute_health_score(d)

        self._drives = drives
        self.drive_count_pill.setText(str(len(drives)))
        self.status_footer.setText(f"Último escaneo: {len(drives)} unidad(es) detectada(s).")

        self.drive_list.blockSignals(True)
        self.drive_list.clear()
        restore_row = 0
        for idx, drv in enumerate(drives):
            tag = " [SISTEMA]" if drv.is_system_or_boot else ""
            letter = f"{drv.drive_letter}:" if drv.drive_letter else "Sin letra"
            vol_label = (drv.volume_label or "").strip()
            if vol_label:
                line1 = f"{vol_label} ({letter}){tag}"
                line2 = f"{drv.friendly_name}"
            else:
                line1 = f"{drv.friendly_name} ({letter}){tag}"
                line2 = f"Disco {drv.disk_number} • Sin etiqueta asignada"
            line3 = f"{drv.media_kind.value} • {drv.size_gb} GB • {drv.file_system or 'RAW'} • Salud: {drv.health_score}%"
            text = f"{line1}\n{line2}\n{line3}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, drv.disk_number)
            self.drive_list.addItem(item)
            if self._selected_disk_number == drv.disk_number:
                restore_row = idx
        self.drive_list.blockSignals(False)

        if drives:
            self.drive_list.setCurrentRow(restore_row)
            self._on_drive_selected(restore_row)

    def _current_drive(self) -> DriveSnapshot | None:
        row = self.drive_list.currentRow()
        if 0 <= row < len(self._drives):
            return self._drives[row]
        return None

    def _on_drive_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._drives):
            return
        drv = self._drives[row]
        self._selected_disk_number = drv.disk_number
        self._render_drive_details(drv)

    def _render_drive_details(self, drv: DriveSnapshot) -> None:
        self.current_gauge.set_score(drv.health_score, "ACTUAL")
        self.drive_title_lbl.setText(drv.display_title)

        vendor = self.orchestrator.memory.lookup_vendor(drv.vid_pid)
        vendor_txt = f" | Fabricante USB: {vendor}" if vendor else ""
        self.drive_meta_lbl.setText(
            f"Tipo: {drv.media_kind.value} | Bus: {drv.bus_type} | Estado: {drv.operational_status}"
            + (f" | {drv.vid_pid}" if drv.vid_pid else "")
            + vendor_txt
        )

        if drv.is_system_or_boot:
            self._set_pill(self.drive_badge_pill, "Sistema Protegido", "PillInfo")
        elif drv.health_score >= 80:
            self._set_pill(self.drive_badge_pill, "Saludable", "PillOk")
        elif drv.health_score >= 50:
            self._set_pill(self.drive_badge_pill, "Requiere Reparación", "PillWarn")
        else:
            self._set_pill(self.drive_badge_pill, "Estado Crítico", "PillDanger")

        vol_label = (drv.volume_label or "").strip()
        self.spec_name.setText(vol_label if vol_label else "Sin nombre (etiqueta vacía)")
        self.spec_fs.setText(drv.file_system or "RAW / Sin formato")
        self.spec_size.setText(f"{drv.size_gb} GB / {drv.free_gb} GB libre")
        self.spec_part.setText(f"{drv.partition_style} / {drv.bus_type}")
        self.spec_rw.setText(f"{'OK' if drv.readable else 'Fallo'} / {'OK' if drv.writable else 'Bloqueada'}")

        if drv.smart.supported:
            wear = f"{drv.smart.wear_percent}%" if drv.smart.wear_percent is not None else "N/D"
            temp = f" • {drv.smart.temperature_c}°C" if drv.smart.temperature_c is not None else ""
            self.spec_smart.setText(f"{drv.smart.health_status} (Desgaste: {wear}{temp})")
        else:
            self.spec_smart.setText("No soportado por el controlador USB")

        ro_txt = "Solo lectura" if (drv.is_readonly or drv.registry_write_protect) else "Normal"
        trim_txt = "TRIM ON" if drv.smart.trim_enabled else ("TRIM OFF" if drv.smart.trim_enabled is False else "N/A")
        self.spec_extra.setText(f"{ro_txt} / {trim_txt}")

        # Diagnóstico instantáneo local del agente
        diag = self.orchestrator.agent.diagnose(drv)
        plan = self.orchestrator.agent.build_repair_plan(drv, diag)
        self._current_diagnosis = diag
        self._current_plan = plan

        self.diag_summary.setText(diag.summary)
        self.diag_details.setText(diag.technical_details)
        self.diag_reasoning.setText(f"Razonamiento del agente: {diag.agent_reasoning}")
        self._set_pill(self.diag_conf_pill, f"Confianza {int(diag.confidence * 100)}%", "PillInfo")

        if diag.is_hardware_failure:
            self.diag_box.setObjectName("AlertDanger")
        elif diag.severity in ("Alta", "Media"):
            self.diag_box.setObjectName("AlertWarn")
        elif diag.severity == "OK":
            self.diag_box.setObjectName("AlertSuccess")
        else:
            self.diag_box.setObjectName("AlertInfo")
        self.diag_box.style().unpolish(self.diag_box)
        self.diag_box.style().polish(self.diag_box)

        if plan.blocked_reason and not plan.actions:
            self.plan_preview_lbl.setText(f"Acción bloqueada por seguridad: {plan.blocked_reason}")
        elif plan.actions:
            lines = [
                f"{idx + 1}. {a.title} ({a.risk.value} • éxito est. {int(a.estimated_success_prob * 100)}%)"
                for idx, a in enumerate(plan.actions)
            ]
            self.plan_preview_lbl.setText("Plan propuesto por el agente:\n" + "\n".join(lines))
        else:
            self.plan_preview_lbl.setText("No se requieren acciones de reparación.")

        can_operate = not self._is_busy
        self.repair_btn.setEnabled(can_operate and not (drv.is_system_or_boot and plan.requires_destructive_confirmation))
        self.fake_test_btn.setEnabled(can_operate and bool(drv.drive_letter) and not drv.is_system_or_boot and drv.file_system.upper() != "RAW")
        self.backup_btn.setEnabled(can_operate and bool(drv.drive_letter) and drv.readable and not drv.is_system_or_boot and drv.file_system.upper() != "RAW")

        # Anunciar en el Chatbot cuando se selecciona una memoria con fallas o cambios de estado
        announce_key = (drv.disk_number, diag.symptom_signature)
        if self._last_announced_disk != announce_key:
            self._last_announced_disk = announce_key
            if diag.is_hardware_failure:
                self.agent_chat.add_problem_message(
                    f"Posible daño físico de hardware en '{drv.friendly_name}'",
                    diag.summary + " " + diag.technical_details,
                    "No fuerces escrituras ni formateos. Si aún permite lectura, usa 'Respaldo Rápido' para rescatar archivos.",
                )
            elif drv.health_score < 80:
                self.agent_chat.add_agent_message(
                    f"Detecté problemas en '{drv.friendly_name}' (Salud: {drv.health_score}%): {diag.summary}\n"
                    "Pulsa 'Diagnosticar y Reparar con Agente' o pregúntame aquí por el plan paso a paso.",
                    kind="warning",
                )
            elif not drv.is_system_or_boot:
                self.agent_chat.add_agent_message(
                    f"Memoria lista: '{drv.friendly_name}' ({drv.size_gb} GB, {drv.file_system or 'RAW'}) — Salud actual: {drv.health_score}%.",
                    kind="success",
                )

    def _chat_context(self):
        return (
            self._current_drive(),
            self._current_diagnosis,
            self._current_plan,
            self.orchestrator.memory.get_stats(),
        )

    def _on_chat_quick_action(self, action: str) -> None:
        if self._is_busy:
            self.agent_chat.add_agent_message(
                "Hay un proceso en ejecución actualmente. Espera a que llegue al 100% para iniciar otra acción.",
                kind="warning",
            )
            return
        if action == "repair":
            self._on_start_repair()
        elif action == "fake_test":
            self._on_run_fake_test()
        elif action == "train":
            self.tabs.setCurrentWidget(self.agent_panel)
            self._on_train_agent(self.agent_panel.episodes_spin.value())
        elif action == "sync_online":
            self.tabs.setCurrentWidget(self.agent_panel)
            self._on_sync_online()

    def _set_busy(self, busy: bool, status_msg: str = "") -> None:
        self._is_busy = busy
        self.refresh_btn.setEnabled(not busy)
        self.repair_btn.setEnabled(not busy)
        self.fake_test_btn.setEnabled(not busy)
        self.backup_btn.setEnabled(not busy)
        self.agent_panel.set_busy(busy)
        if status_msg:
            self.status_footer.setText(status_msg)

    def _on_start_repair(self) -> None:
        drv = self._current_drive()
        if not drv or not self._current_plan:
            return

        if not is_admin():
            self.agent_chat.add_problem_message(
                "Faltan permisos de Administrador",
                "Windows bloquea comandos como Diskpart, CHKDSK, Registro y TRIM si la aplicación no corre elevada.",
                "Cierra la app y ábrela con doble clic desde RepararUSB_Ejecutable\\RepararUSB.exe aceptando el aviso UAC.",
            )
            self.agent_chat.update_progress(0, "Permisos de Administrador requeridos", state="warning")
            QMessageBox.warning(
                self,
                "Permisos de Administrador requeridos",
                "Para reparar discos (Diskpart, CHKDSK, Registro, TRIM) debes abrir Reparar-USB como Administrador.\n\n"
                "Al ejecutar RepararUSB.exe con doble clic, Windows te pedirá permisos automáticamente.",
            )
            return

        if drv.is_system_or_boot and self._current_plan.requires_destructive_confirmation:
            self.agent_chat.add_problem_message(
                "Escudo Anti-Accidentes activado",
                f"El disco '{drv.friendly_name}' contiene el sistema operativo Windows (C:).",
                "Selecciona una memoria USB, SD o unidad externa para realizar reparaciones estructurales.",
            )
            QMessageBox.critical(
                self,
                "Escudo Anti-Accidentes",
                "No se permiten operaciones destructivas ni de formateo sobre el disco del sistema operativo.",
            )
            return

        destructive_confirmed = False
        run_backup_first = True

        if self._current_plan.requires_destructive_confirmation:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Confirmación de Reparación Estructural")
            backup_note = (
                "Se hará primero un respaldo rápido de los archivos legibles en data/respaldos/."
                if self._current_plan.can_backup_first
                else "La memoria está en RAW o no permite lectura directa, por lo que no hay archivos legibles para respaldo rápido."
            )
            box.setText(
                f"La reparación de '{drv.friendly_name}' (Disco {drv.disk_number}, {drv.size_gb} GB) "
                f"requiere reconstruir la tabla de particiones y formatear.\n\n"
                f"{backup_note}\n\n"
                "¿Confirmas que esta es la memoria correcta y deseas continuar?"
            )
            chk = QCheckBox("Hacer respaldo rápido antes de formatear (si hay archivos legibles)")
            chk.setChecked(self._current_plan.can_backup_first)
            chk.setEnabled(self._current_plan.can_backup_first)
            box.setCheckBox(chk)
            box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if box.exec() != QMessageBox.StandardButton.Yes:
                self.agent_chat.add_agent_message("Reparación estructural cancelada por el usuario. No se modificó ningún dato.", kind="info")
                return
            destructive_confirmed = True
            run_backup_first = chk.isChecked()

        self.agent_chat.add_agent_message(
            f"Iniciando diagnóstico profundo y reparación para '{drv.friendly_name}' (Disco {drv.disk_number})...",
            kind="info",
        )
        self.agent_chat.update_progress(5, "Iniciando diagnóstico del agente...")
        self._set_busy(True, f"Reparando {drv.friendly_name}...")

        allow_net = self.internet_chk.isChecked()

        def task() -> BeforeAfterReport:
            def log_fn(msg: str) -> None:
                worker.log_signal.emit(msg)

            def prog_fn(pct: int) -> None:
                worker.stage_progress_signal.emit(pct, f"Reparando '{drv.friendly_name}'...")

            worker.stage_progress_signal.emit(10, "Analizando estado ANTES y consultando experiencia del agente...")
            diag, plan, online_res = self.orchestrator.diagnose_and_plan(
                drv,
                allow_internet=allow_net,
                log_cb=log_fn,
            )
            if online_res and online_res.entries_learned > 0:
                log_fn(f"[ONLINE] Agente actualizado con {online_res.entries_learned} referencia(s) antes de reparar.")
            elif online_res and not online_res.online_available:
                worker.problem_signal.emit(
                    "Sin acceso a internet durante la consulta",
                    "No se pudo conectar a Microsoft Learn; el agente continuará con su base local.",
                    "Puedes seguir reparando offline sin problema.",
                )

            return self.orchestrator.execute_repair_plan(
                before_drive=drv,
                plan=plan,
                destructive_confirmed=destructive_confirmed,
                run_backup_first=run_backup_first,
                log_cb=log_fn,
                progress_cb=prog_fn,
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(self._on_worker_chat_log)
        worker.stage_progress_signal.connect(lambda pct, txt: self.agent_chat.update_progress(pct, txt))
        worker.problem_signal.connect(self.agent_chat.add_problem_message)
        worker.result_signal.connect(self._on_repair_finished)
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_worker_chat_log(self, msg: str) -> None:
        upper = msg.upper()
        if "[FALLIDO]" in upper or "[BLOQUEADO]" in upper or "ERROR" in upper:
            self.agent_chat.add_problem_message("Incidencia durante el proceso", msg, "El agente evaluará el siguiente paso seguro.")
        elif "[EXITOSO]" in upper:
            self.agent_chat.add_agent_message(msg, kind="success")
        else:
            self.agent_chat.add_agent_message(msg, kind="normal")

    def _on_repair_finished(self, report: BeforeAfterReport) -> None:
        self._set_busy(False, f"Reparación finalizada ({report.report_id}).")
        failed_steps = [s for s in report.steps if s.status in (StepStatus.FAILED, StepStatus.BLOCKED)]
        if report.hardware_fault_confirmed:
            self.agent_chat.update_progress(100, "Detenido por fallo físico de hardware confirmado", state="error")
            self.agent_chat.add_problem_message(
                f"Daño físico de hardware confirmado en '{report.before.friendly_name}'",
                report.agent_learning_note,
                "Respalda cualquier archivo legible cuanto antes y reemplaza la memoria.",
            )
        elif report.overall_success:
            sign = "+" if report.health_delta >= 0 else ""
            self.agent_chat.update_progress(100, "Reparación completada con éxito (100%)", state="success")
            self.agent_chat.add_agent_message(
                f"¡Reparación completada! Salud: {report.before.health_score}% -> {report.after.health_score}% ({sign}{report.health_delta} pts).\n"
                f"{report.agent_learning_note}",
                kind="success",
            )
        else:
            self.agent_chat.update_progress(100, "Proceso terminado con incidencias", state="warning")
            details = "; ".join(f"{s.title}: {s.message}" for s in failed_steps) or report.agent_learning_note
            self.agent_chat.add_problem_message(
                "La memoria presentó problemas durante la reparación",
                details,
                "Revisa la pestaña 'Antes y Después' o intenta conectar la memoria en un puerto USB trasero directo a la placa madre.",
            )

        self.before_after_view.show_report(report)
        self.agent_panel.refresh_stats()
        self.history_panel.refresh()
        self.refresh_drives()
        self.tabs.setCurrentWidget(self.before_after_view)

    def _on_run_fake_test(self) -> None:
        drv = self._current_drive()
        if not drv or not drv.drive_letter:
            return
        self.agent_chat.add_agent_message(
            f"Iniciando prueba de capacidad real (Fake USB) en {drv.drive_letter}: (hasta 256 MB verificados SHA-256)...",
            kind="info",
        )
        self.agent_chat.update_progress(0, "Preparando bloques de verificación SHA-256...")
        self._set_busy(True, "Probando capacidad real de la memoria...")

        def task() -> FakeCapacityResult:
            return self.orchestrator.run_fake_capacity_test(
                drv,
                max_test_mb=256,
                progress_cb=lambda msg, pct: (
                    worker.stage_progress_signal.emit(pct, msg),
                    worker.log_signal.emit(f"[{pct}%] {msg}") if pct in (25, 50, 75, 100) else None,
                ),
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(lambda m: self.agent_chat.add_agent_message(m, kind="normal"))
        worker.stage_progress_signal.connect(lambda pct, txt: self.agent_chat.update_progress(pct, txt))
        worker.result_signal.connect(lambda res: self._on_fake_test_done(drv.disk_number, res))
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_fake_test_done(self, disk_number: int, res: FakeCapacityResult) -> None:
        self._set_busy(False, "Prueba de capacidad finalizada.")
        if not res.completed:
            self.agent_chat.update_progress(100, "Prueba de capacidad interrumpida por problema", state="error")
            self.agent_chat.add_problem_message(
                "No se pudo completar la prueba de capacidad real",
                res.message,
                "Verifica que la unidad tenga al menos 4 MB libres y no esté protegida contra escritura.",
            )
        elif res.is_fake:
            self.agent_chat.update_progress(100, "¡Capacidad falsa o corrupción detectada!", state="error")
            self.agent_chat.add_problem_message(
                "¡Capacidad falsa detectada en la memoria!",
                res.message,
                "Ahora puedes pulsar 'Diagnosticar y Reparar con Agente' para limitar la partición a la capacidad física real.",
            )
        else:
            self.agent_chat.update_progress(100, "Integridad verificada sin errores (100%)", state="success")
            self.agent_chat.add_agent_message(res.message, kind="success")

        for d in self._drives:
            if d.disk_number == disk_number:
                d.read_speed_mb_s = res.read_speed_mb_s
                d.write_speed_mb_s = res.write_speed_mb_s
                if res.is_fake:
                    d.fake_capacity_detected = True
                    d.verified_real_bytes = res.verified_valid_bytes
                    d.health_score, d.issues_detected = compute_health_score(d)
                self._render_drive_details(d)
                break

        QMessageBox.information(self, "Resultado de Capacidad Real", res.message)

    def _on_quick_backup(self) -> None:
        drv = self._current_drive()
        if not drv or not drv.drive_letter:
            return
        self.agent_chat.add_agent_message(f"Iniciando respaldo rápido (Modo Rescate) desde {drv.drive_letter}:\\...", kind="info")
        self.agent_chat.update_progress(15, f"Copiando archivos legibles desde {drv.drive_letter}:\\...")
        self._set_busy(True, "Respaldando archivos legibles...")

        def task() -> BackupResult:
            return quick_backup_drive(
                drive_letter=drv.drive_letter,
                backups_root=self.orchestrator.settings.backups_dir,
                drive_label=drv.volume_label or drv.friendly_name,
                progress_cb=lambda msg: worker.stage_progress_signal.emit(60, msg),
            )

        worker = TaskWorker(task)
        worker.stage_progress_signal.connect(lambda pct, txt: self.agent_chat.update_progress(pct, txt))
        worker.result_signal.connect(self._on_backup_done)
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_backup_done(self, res: BackupResult) -> None:
        self._set_busy(False, "Respaldo finalizado.")
        if res.success:
            self.agent_chat.update_progress(100, "Respaldo rápido completado (100%)", state="success")
            self.agent_chat.add_agent_message(res.message, kind="success")
        else:
            self.agent_chat.update_progress(100, "Problema durante el respaldo", state="error")
            self.agent_chat.add_problem_message(
                "No se pudo completar el respaldo rápido",
                res.message,
                "Si la memoria está en formato RAW, Windows no permite lectura directa de carpetas.",
            )
        QMessageBox.information(self, "Respaldo Rápido", res.message)

    def _on_train_agent(self, episodes: int) -> None:
        self._set_busy(True, f"Entrenando agente en laboratorio ({episodes} escenarios)...")
        self.agent_panel.set_progress(0, f"Iniciando laboratorio ({episodes} escenarios)...")
        self.agent_chat.update_progress(0, f"Entrenando agente en laboratorio ({episodes} escenarios)...")
        self.agent_panel.append_log(f"--- Iniciando sesión de autoentrenamiento ({episodes} episodios) ---")

        def task() -> TrainingSummary:
            return self.orchestrator.train_agent_simulated(
                episodes=episodes,
                progress_cb=lambda msg, pct: (
                    worker.log_signal.emit(f"[{pct}%] {msg}"),
                    worker.stage_progress_signal.emit(pct, msg),
                ),
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(self.agent_panel.append_log)
        worker.stage_progress_signal.connect(self._on_agent_progress)
        worker.result_signal.connect(self._on_train_done)
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_agent_progress(self, pct: int, stage_text: str) -> None:
        self.agent_panel.set_progress(pct, stage_text)
        self.agent_chat.update_progress(pct, stage_text)

    def _on_train_done(self, summary: TrainingSummary) -> None:
        self._set_busy(False, "Entrenamiento de laboratorio completado.")
        done_msg = (
            f"COMPLETADO: {summary.episodes_run} episodios | Éxitos lógicos: {summary.successes} | "
            f"Hardware protegido: {summary.hardware_correctly_blocked} | "
            f"Ganancia media de salud: +{summary.avg_health_gain} pts | Recompensa media: {summary.avg_reward}"
        )
        self.agent_panel.set_progress(100, "Entrenamiento completado (100%)", state="success")
        self.agent_chat.update_progress(100, "Entrenamiento completado (100%)", state="success")
        self.agent_panel.append_log(done_msg)
        self.agent_chat.add_agent_message(done_msg, kind="success")
        self.agent_panel.refresh_stats()
        self.history_panel.refresh()
        drv = self._current_drive()
        if drv:
            self._render_drive_details(drv)

    def _on_sync_online(self) -> None:
        if not self.internet_chk.isChecked():
            reply = QMessageBox.question(
                self,
                "Descarga de conocimiento desactivada",
                "Actualmente tienes desactivada la descarga online de entrenamiento.\n\n"
                "Recuerda que Reparar-USB NO extrae ni envía ningún dato de tus memorias; "
                "solo descarga documentación técnica oficial para entrenar al agente.\n\n"
                "¿Deseas habilitarla ahora y descargar el conocimiento?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.agent_chat.add_agent_message("Descarga online cancelada. El agente sigue trabajando 100% en local.", kind="info")
                return
            self.internet_chk.setChecked(True)

        self._set_busy(True, "Descargando conocimiento oficial desde internet...")
        self.agent_panel.set_progress(5, "Conectando a fuentes técnicas oficiales...")
        self.agent_chat.update_progress(5, "Conectando a fuentes técnicas oficiales...")
        self.agent_panel.append_log(
            "--- Conectando a internet (solo descarga técnica, cero extracción de datos) ---"
        )

        def task() -> OnlineSyncResult:
            return self.orchestrator.sync_agent_online(
                log_cb=worker.log_signal.emit,
                progress_cb=lambda pct, txt: worker.stage_progress_signal.emit(pct, txt),
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(self.agent_panel.append_log)
        worker.stage_progress_signal.connect(self._on_agent_progress)
        worker.result_signal.connect(self._on_sync_done)
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_internet_toggle(self) -> None:
        self._consent.allow_online_agent_training = self.internet_chk.isChecked()
        if self._consent.accepted:
            self.consent_manager.save(self._consent)

    def open_tutorial(self) -> None:
        dlg = TutorialDialog(parent=self)
        dlg.exec()
        self.consent_manager.mark_tutorial_completed()
        self._consent = self.consent_manager.load()

    def open_privacy_and_permissions(self) -> None:
        dlg = ConsentDialog(current_consent=self._consent, is_first_run=False, parent=self)
        if dlg.exec():
            updated = dlg.result_consent()
            self.consent_manager.save(updated)
            self._consent = self.consent_manager.load()
            self.internet_chk.blockSignals(True)
            self.internet_chk.setChecked(self._consent.allow_online_agent_training)
            self.internet_chk.blockSignals(False)
            self.status_footer.setText("Preferencias de permisos y privacidad guardadas.")

    def _on_sync_done(self, res: OnlineSyncResult) -> None:
        self._set_busy(False, "Sincronización online finalizada.")
        for note in res.notes:
            self.agent_panel.append_log(note)
        if res.online_available:
            self.agent_panel.set_progress(100, "Conocimiento descargado y entrenado (100%)", state="success")
            self.agent_chat.update_progress(100, "Conocimiento descargado y entrenado (100%)", state="success")
            self.agent_chat.add_agent_message("\n".join(res.notes), kind="success")
        else:
            self.agent_panel.set_progress(100, "Sin conexión a internet (modo local activo)", state="warning")
            self.agent_chat.update_progress(100, "Sin conexión a internet (modo local activo)", state="warning")
            self.agent_chat.add_problem_message(
                "No se pudo conectar a internet para descargar conocimiento",
                "\n".join(res.notes),
                "Verifica tu conexión de red o continúa trabajando sin problemas con la base local del agente.",
            )
        self.agent_panel.refresh_stats()
        drv = self._current_drive()
        if drv:
            self._render_drive_details(drv)

    def _on_task_error(self, err: str) -> None:
        self._set_busy(False, f"Error: {err}")
        self.agent_chat.update_progress(100, "Error en la operación", state="error")
        self.agent_panel.set_progress(100, "Error en la operación", state="error")
        self.agent_chat.add_problem_message(
            "Error inesperado durante el proceso",
            err,
            "Revisa la conexión física de la memoria e intenta nuevamente.",
        )
        QMessageBox.critical(self, "Error en la operación", err)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "_watermark") and self._watermark is not None:
            self._watermark.reposition()

    def closeEvent(self, event) -> None:  # noqa: N802
        if hasattr(self, "_poll_timer") and self._poll_timer.isActive():
            self._poll_timer.stop()
        for worker in (self._scan_worker, self._active_worker):
            if worker is not None and worker.isRunning():
                worker.wait(5000)
        super().closeEvent(event)

    @staticmethod
    def _set_pill(label: QLabel, text: str, style_id: str) -> None:
        label.setText(text)
        label.setObjectName(style_id)
        label.style().unpolish(label)
        label.style().polish(label)
