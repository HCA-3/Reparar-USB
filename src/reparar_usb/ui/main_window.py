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
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from reparar_usb import APP_NAME, __version__
from reparar_usb.agent import OnlineSyncResult, TrainingSummary
from reparar_usb.application import RepairOrchestrator
from reparar_usb.config import ConsentManager, UserConsent
from reparar_usb.domain import BeforeAfterReport, DiagnosisResult, DriveSnapshot, RepairPlan
from reparar_usb.infrastructure import FakeCapacityResult, is_admin
from reparar_usb.infrastructure.backup_service import BackupResult, quick_backup_drive
from reparar_usb.infrastructure.drive_detector import compute_health_score

from .dialogs import ConsentDialog, TutorialDialog
from .widgets import AgentPanel, BeforeAfterView, HealthGauge, HistoryPanel, WatermarkOverlay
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
        self._active_worker: TaskWorker | None = None
        self._scan_worker: TaskWorker | None = None
        self._is_busy = False

        self.setWindowTitle(f"{APP_NAME} v{__version__} — Diagnóstico y Reparación Inteligente de Memorias")
        self.resize(1220, 780)
        self.setMinimumSize(1020, 660)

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
        header.setFixedHeight(64)
        h_row = QHBoxLayout(header)
        h_row.setContentsMargins(18, 8, 18, 8)
        h_row.setSpacing(12)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        brand_lbl = QLabel(f"{APP_NAME}")
        brand_lbl.setStyleSheet("font-size: 18px; font-weight: 800; color: #1d4ed8; background: transparent;")
        brand_sub = QLabel("Reparación inteligente de USB, Pendrive, SD, SSD y Discos Externos")
        brand_sub.setObjectName("Muted")
        brand_col.addWidget(brand_lbl)
        brand_col.addWidget(brand_sub)
        h_row.addLayout(brand_col, 1)

        self.internet_chk = QCheckBox("Aprendizaje online (solo descarga técnica)")
        self.internet_chk.setChecked(self._consent.allow_online_agent_training)
        self.internet_chk.setToolTip(
            "Si está activo, el agente solo descarga documentación oficial para entrenarse y mejorar diagnósticos. Nunca extrae ni sube datos."
        )
        self.internet_chk.stateChanged.connect(self._on_internet_toggle)
        h_row.addWidget(self.internet_chk)

        admin_ok = is_admin()
        self.admin_pill = QLabel("Modo Administrador" if admin_ok else "Sin permisos Admin (solo diagnóstico)")
        self.admin_pill.setObjectName("PillOk" if admin_ok else "PillWarn")
        h_row.addWidget(self.admin_pill)

        self.tutorial_btn = QPushButton("Tutorial")
        self.tutorial_btn.setToolTip("Abrir guía interactiva paso a paso de cómo funciona la aplicación")
        self.tutorial_btn.clicked.connect(self.open_tutorial)
        h_row.addWidget(self.tutorial_btn)

        self.privacy_btn = QPushButton("Privacidad y Permisos")
        self.privacy_btn.setToolTip("Ver Política de Privacidad de Datos y administrar permisos")
        self.privacy_btn.clicked.connect(self.open_privacy_and_permissions)
        h_row.addWidget(self.privacy_btn)

        self.refresh_btn = QPushButton("Actualizar Memorias")
        self.refresh_btn.clicked.connect(self.refresh_drives)
        h_row.addWidget(self.refresh_btn)

        main_v.addWidget(header)

        # 2) Cuerpo principal: Barra lateral izquierda + Pestañas derechas
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(300)
        s_col = QVBoxLayout(sidebar)
        s_col.setContentsMargins(10, 14, 10, 12)
        s_col.setSpacing(8)

        s_hdr = QHBoxLayout()
        s_title = QLabel("Memorias Conectadas")
        s_title.setObjectName("SectionTitle")
        self.drive_count_pill = QLabel("0")
        self.drive_count_pill.setObjectName("PillInfo")
        s_hdr.addWidget(s_title, 1)
        s_hdr.addWidget(self.drive_count_pill)
        s_col.addLayout(s_hdr)

        s_hint = QLabel("Conecta tu USB, SD o SSD y aparecerá automáticamente aquí.")
        s_hint.setObjectName("Muted")
        s_hint.setWordWrap(True)
        s_col.addWidget(s_hint)

        self.drive_list = QListWidget()
        self.drive_list.currentRowChanged.connect(self._on_drive_selected)
        s_col.addWidget(self.drive_list, 1)

        self.status_footer = QLabel("Listo.")
        self.status_footer.setObjectName("Muted")
        self.status_footer.setWordWrap(True)
        s_col.addWidget(self.status_footer)

        body.addWidget(sidebar)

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

        body.addWidget(self.tabs, 1)
        main_v.addLayout(body, 1)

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
        self.drive_title_lbl = QLabel("Selecciona una memoria en el panel izquierdo")
        self.drive_title_lbl.setObjectName("TitleLarge")
        self.drive_badge_pill = QLabel("En espera")
        self.drive_badge_pill.setObjectName("PillInfo")
        top_line.addWidget(self.drive_title_lbl, 1)
        top_line.addWidget(self.drive_badge_pill)
        info_col.addLayout(top_line)

        self.drive_meta_lbl = QLabel("Conecta cualquier USB, Pendrive, SD, SSD o disco externo.")
        self.drive_meta_lbl.setObjectName("Muted")
        self.drive_meta_lbl.setWordWrap(True)
        info_col.addWidget(self.drive_meta_lbl)

        # Grid de especificaciones en tiempo real
        specs = QGridLayout()
        specs.setHorizontalSpacing(18)
        specs.setVerticalSpacing(6)
        self.spec_fs = self._spec_item(specs, 0, 0, "Sistema de archivos:")
        self.spec_size = self._spec_item(specs, 0, 1, "Capacidad / Libre:")
        self.spec_part = self._spec_item(specs, 0, 2, "Partición / Bus:")
        self.spec_rw = self._spec_item(specs, 1, 0, "Lectura / Escritura:")
        self.spec_smart = self._spec_item(specs, 1, 1, "S.M.A.R.T. / Desgaste:")
        self.spec_extra = self._spec_item(specs, 1, 2, "Protección / TRIM:")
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

        self.repair_progress = QProgressBar()
        self.repair_progress.setRange(0, 100)
        self.repair_progress.setValue(0)
        a_col.addWidget(self.repair_progress)

        self.live_log = QPlainTextEdit()
        self.live_log.setReadOnly(True)
        self.live_log.setMinimumHeight(150)
        self.live_log.setPlaceholderText("Aquí aparecerá el progreso paso a paso en tiempo real...")
        a_col.addWidget(self.live_log)

        layout.addWidget(act_card)
        layout.addStretch()
        return wrapper

    def _spec_item(self, grid: QGridLayout, row: int, col: int, title: str) -> QLabel:
        box = QVBoxLayout()
        box.setSpacing(1)
        t = QLabel(title)
        t.setObjectName("Muted")
        v = QLabel("—")
        v.setStyleSheet("font-weight: 600; color: #0f172a; background: transparent;")
        box.addWidget(t)
        box.addWidget(v)
        grid.addLayout(box, row, col)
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
            tag = " [SISTEMA PROTEGIDO]" if drv.is_system_or_boot else ""
            letter = f"{drv.drive_letter}:" if drv.drive_letter else "Sin letra"
            text = (
                f"{drv.friendly_name}{tag}\n"
                f"{drv.media_kind.value} • {letter} • {drv.size_gb} GB • {drv.file_system or 'RAW'}\n"
                f"Salud actual: {drv.health_score}%"
            )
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
            QMessageBox.warning(
                self,
                "Permisos de Administrador requeridos",
                "Para reparar discos (Diskpart, CHKDSK, Registro, TRIM) debes abrir Reparar-USB como Administrador.\n\n"
                "Al ejecutar RepararUSB.exe con doble clic, Windows te pedirá permisos automáticamente.",
            )
            return

        if drv.is_system_or_boot and self._current_plan.requires_destructive_confirmation:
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
                return
            destructive_confirmed = True
            run_backup_first = chk.isChecked()

        self.live_log.clear()
        self.repair_progress.setValue(5)
        self._set_busy(True, f"Reparando {drv.friendly_name}...")

        allow_net = self.internet_chk.isChecked()

        def task() -> BeforeAfterReport:
            def log_fn(msg: str) -> None:
                worker.log_signal.emit(msg)

            def prog_fn(pct: int) -> None:
                worker.progress_signal.emit(pct)

            diag, plan, online_res = self.orchestrator.diagnose_and_plan(
                drv,
                allow_internet=allow_net,
                log_cb=log_fn,
            )
            if online_res and online_res.entries_learned > 0:
                log_fn(f"[ONLINE] Agente actualizado con {online_res.entries_learned} referencia(s) antes de reparar.")
            return self.orchestrator.execute_repair_plan(
                before_drive=drv,
                plan=plan,
                destructive_confirmed=destructive_confirmed,
                run_backup_first=run_backup_first,
                log_cb=log_fn,
                progress_cb=prog_fn,
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(self.live_log.appendPlainText)
        worker.progress_signal.connect(self.repair_progress.setValue)
        worker.result_signal.connect(self._on_repair_finished)
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_repair_finished(self, report: BeforeAfterReport) -> None:
        self._set_busy(False, f"Reparación finalizada ({report.report_id}).")
        self.repair_progress.setValue(100)
        self.before_after_view.show_report(report)
        self.agent_panel.refresh_stats()
        self.history_panel.refresh()
        self.refresh_drives()
        self.tabs.setCurrentWidget(self.before_after_view)

    def _on_run_fake_test(self) -> None:
        drv = self._current_drive()
        if not drv or not drv.drive_letter:
            return
        self.live_log.clear()
        self.live_log.appendPlainText(
            f"Iniciando prueba de integridad y capacidad real en {drv.drive_letter}: (hasta 256 MB verificados SHA-256)..."
        )
        self.repair_progress.setValue(0)
        self._set_busy(True, "Probando capacidad real de la memoria...")

        def task() -> FakeCapacityResult:
            return self.orchestrator.run_fake_capacity_test(
                drv,
                max_test_mb=256,
                progress_cb=lambda msg, pct: (worker.log_signal.emit(msg), worker.progress_signal.emit(pct)),
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(self.live_log.appendPlainText)
        worker.progress_signal.connect(self.repair_progress.setValue)
        worker.result_signal.connect(lambda res: self._on_fake_test_done(drv.disk_number, res))
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_fake_test_done(self, disk_number: int, res: FakeCapacityResult) -> None:
        self._set_busy(False, "Prueba de capacidad finalizada.")
        self.repair_progress.setValue(100)
        self.live_log.appendPlainText(res.message)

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
        self.live_log.clear()
        self.live_log.appendPlainText(f"Iniciando respaldo rápido desde {drv.drive_letter}:\\...")
        self._set_busy(True, "Respaldando archivos legibles...")

        def task() -> BackupResult:
            return quick_backup_drive(
                drive_letter=drv.drive_letter,
                backups_root=self.orchestrator.settings.backups_dir,
                drive_label=drv.volume_label or drv.friendly_name,
                progress_cb=worker.log_signal.emit,
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(self.live_log.appendPlainText)
        worker.result_signal.connect(self._on_backup_done)
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_backup_done(self, res: BackupResult) -> None:
        self._set_busy(False, "Respaldo finalizado.")
        self.live_log.appendPlainText(res.message)
        QMessageBox.information(self, "Respaldo Rápido", res.message)

    def _on_train_agent(self, episodes: int) -> None:
        self._set_busy(True, f"Entrenando agente en laboratorio ({episodes} escenarios)...")
        self.agent_panel.set_progress(0)
        self.agent_panel.append_log(f"--- Iniciando sesión de autoentrenamiento ({episodes} episodios) ---")

        def task() -> TrainingSummary:
            return self.orchestrator.train_agent_simulated(
                episodes=episodes,
                progress_cb=lambda msg, pct: (worker.log_signal.emit(msg), worker.progress_signal.emit(pct)),
            )

        worker = TaskWorker(task)
        worker.log_signal.connect(self.agent_panel.append_log)
        worker.progress_signal.connect(self.agent_panel.set_progress)
        worker.result_signal.connect(self._on_train_done)
        worker.error_signal.connect(self._on_task_error)
        self._active_worker = worker
        worker.start()

    def _on_train_done(self, summary: TrainingSummary) -> None:
        self._set_busy(False, "Entrenamiento de laboratorio completado.")
        self.agent_panel.set_progress(100)
        self.agent_panel.append_log(
            f"COMPLETADO: {summary.episodes_run} episodios | Éxitos lógicos: {summary.successes} | "
            f"Hardware protegido: {summary.hardware_correctly_blocked} | "
            f"Ganancia media de salud: +{summary.avg_health_gain} pts | Recompensa media: {summary.avg_reward}"
        )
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
                return
            self.internet_chk.setChecked(True)

        self._set_busy(True, "Descargando conocimiento oficial desde internet...")
        self.agent_panel.set_progress(15)
        self.agent_panel.append_log(
            "--- Conectando a internet (solo descarga técnica, cero extracción de datos) ---"
        )

        def task() -> OnlineSyncResult:
            return self.orchestrator.sync_agent_online(log_cb=worker.log_signal.emit)

        worker = TaskWorker(task)
        worker.log_signal.connect(self.agent_panel.append_log)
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
        self.agent_panel.set_progress(100)
        for note in res.notes:
            self.agent_panel.append_log(note)
        self.agent_panel.refresh_stats()
        drv = self._current_drive()
        if drv:
            self._render_drive_details(drv)

    def _on_task_error(self, err: str) -> None:
        self._set_busy(False, f"Error: {err}")
        self.live_log.appendPlainText(f"[ERROR] {err}")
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
