"""Diálogos de bienvenida: Permisos + Política de Privacidad y Tutorial Interactivo paso a paso."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from reparar_usb import APP_NAME, __version__
from reparar_usb.config import PRIVACY_POLICY_HTML, UserConsent


class ConsentDialog(QDialog):
    """Ventana inicial de permisos y política de privacidad antes de usar la aplicación."""

    def __init__(
        self,
        current_consent: UserConsent,
        is_first_run: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._consent = current_consent
        self._is_first_run = is_first_run
        self.show_tutorial_after = is_first_run and not current_consent.tutorial_completed

        self.setWindowTitle(f"{APP_NAME} v{__version__} — Permisos y Política de Privacidad")
        self.setModal(True)
        self.resize(740, 650)
        self.setMinimumSize(640, 560)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        # Cabecera
        title = QLabel(
            f"Bienvenido a {APP_NAME}" if self._is_first_run else "Permisos y Política de Privacidad"
        )
        title.setObjectName("TitleLarge")
        sub = QLabel(
            "Antes de comenzar, revisa y autoriza los permisos necesarios y nuestra Política de Privacidad de Datos."
            if self._is_first_run
            else "Puedes consultar la Política de Privacidad y ajustar los permisos en cualquier momento."
        )
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(sub)

        # Tarjeta de Permisos solicitados
        perm_card = QFrame()
        perm_card.setObjectName("Card")
        p_col = QVBoxLayout(perm_card)
        p_col.setContentsMargins(16, 12, 16, 12)
        p_col.setSpacing(8)

        p_hdr = QLabel("1. Permisos necesarios para diagnosticar y reparar memorias")
        p_hdr.setObjectName("SectionTitle")
        p_col.addWidget(p_hdr)

        self.chk_diag = QCheckBox(
            "Permitir lectura de estado y diagnóstico de unidades conectadas (USB, Pendrive, SD, SSD, S.M.A.R.T.)"
        )
        self.chk_diag.setChecked(self._consent.allow_disk_diagnostics)
        self.chk_diag.stateChanged.connect(self._update_accept_state)
        p_col.addWidget(self.chk_diag)

        self.chk_repair = QCheckBox(
            "Permitir ejecutar herramientas de reparación de Windows (CHKDSK, Diskpart, Attrib, TRIM) "
            "siempre protegiendo el disco C: y pidiendo confirmación antes de formatear"
        )
        self.chk_repair.setChecked(self._consent.allow_repair_with_confirmation)
        self.chk_repair.stateChanged.connect(self._update_accept_state)
        p_col.addWidget(self.chk_repair)

        self.chk_online = QCheckBox(
            "Permitir conexión a internet SOLO para descargar información técnica oficial y entrenar al agente "
            "(opcional — nunca sube datos de tus dispositivos)"
        )
        self.chk_online.setChecked(self._consent.allow_online_agent_training)
        p_col.addWidget(self.chk_online)

        layout.addWidget(perm_card)

        # Tarjeta de Política de Privacidad
        priv_card = QFrame()
        priv_card.setObjectName("Card")
        pr_col = QVBoxLayout(priv_card)
        pr_col.setContentsMargins(16, 12, 16, 12)
        pr_col.setSpacing(8)

        pr_hdr = QLabel("2. Política de Privacidad de Datos (Garantía de Cero Extracción)")
        pr_hdr.setObjectName("SectionTitle")
        pr_col.addWidget(pr_hdr)

        browser = QTextBrowser()
        browser.setHtml(PRIVACY_POLICY_HTML)
        browser.setOpenExternalLinks(False)
        browser.setStyleSheet(
            "QTextBrowser { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px; }"
        )
        pr_col.addWidget(browser, 1)
        layout.addWidget(priv_card, 1)

        # Aceptación explícita + Tutorial inicial
        self.chk_accept_policy = QCheckBox(
            "He leído y acepto los permisos solicitados y la Política de Privacidad de Datos."
        )
        self.chk_accept_policy.setStyleSheet("font-weight: 700; color: #0f172a;")
        self.chk_accept_policy.setChecked(not self._is_first_run and self._consent.accepted)
        self.chk_accept_policy.stateChanged.connect(self._update_accept_state)
        layout.addWidget(self.chk_accept_policy)

        self.chk_show_tutorial = QCheckBox("Abrir el tutorial interactivo paso a paso al iniciar")
        self.chk_show_tutorial.setChecked(self.show_tutorial_after)
        self.chk_show_tutorial.setVisible(self._is_first_run)
        layout.addWidget(self.chk_show_tutorial)

        # Botones
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.reject_btn = QPushButton("Rechazar y Salir" if self._is_first_run else "Cancelar")
        self.reject_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.reject_btn)

        self.accept_btn = QPushButton(
            "Aceptar y Continuar" if self._is_first_run else "Guardar Preferencias"
        )
        self.accept_btn.setObjectName("PrimaryBtn")
        self.accept_btn.clicked.connect(self._on_accept)
        btn_row.addWidget(self.accept_btn)
        layout.addLayout(btn_row)

        self._update_accept_state()

    def _update_accept_state(self) -> None:
        ready = (
            self.chk_diag.isChecked()
            and self.chk_repair.isChecked()
            and self.chk_accept_policy.isChecked()
        )
        self.accept_btn.setEnabled(ready)

    def _on_accept(self) -> None:
        self.show_tutorial_after = self.chk_show_tutorial.isChecked()
        self.accept()

    def result_consent(self) -> UserConsent:
        return UserConsent(
            accepted=True,
            allow_disk_diagnostics=self.chk_diag.isChecked(),
            allow_repair_with_confirmation=self.chk_repair.isChecked(),
            allow_online_agent_training=self.chk_online.isChecked(),
            tutorial_completed=self._consent.tutorial_completed,
            accepted_at=self._consent.accepted_at,
        )


_TUTORIAL_STEPS: list[tuple[str, str, str, list[str]]] = [
    (
        "Paso 1 de 6 — ¿Qué puede reparar Reparar-USB?",
        "Repara memorias USB, Pendrive, tarjetas SD/MicroSD, SSD y discos externos.",
        "La aplicación analiza cualquier fallo lógico o de software y te indica con claridad cuándo una memoria tiene daño físico real.",
        [
            "Reparable por software: virus de accesos directos, sistema de archivos corrupto, formato RAW, espacio sin asignar, protección contra escritura por software, capacidad falsa y SSD sin TRIM.",
            "Límite físico de hardware: si el chip NAND se bloqueó permanentemente, reporta 0 bytes/Sin medios persistente o S.M.A.R.T. está crítico, el agente se detiene para evitar daños mayores.",
            "Escudo Anti-Accidentes: el disco de Windows (C:) siempre está protegido contra formateos accidentales.",
        ],
    ),
    (
        "Paso 2 de 6 — Conecta tu memoria y revisa el Estado Actual",
        "Detección automática en tiempo real en el panel izquierdo.",
        "Al conectar tu USB, SD o SSD, aparecerá automáticamente en la lista 'Memorias Conectadas' con su puntaje de salud (0–100%).",
        [
            "Haz clic sobre tu memoria en el panel izquierdo para ver todos sus datos técnicos en tiempo real.",
            "El medidor circular muestra la salud actual en semáforo (Verde: Sana, Amarillo: Reparable, Rojo: Crítica).",
            "Verás sistema de archivos, tabla de particiones, fabricante USB (VID/PID) y telemetría S.M.A.R.T. si el dispositivo la soporta.",
        ],
    ),
    (
        "Paso 3 de 6 — Chatbot del Agente, Alertas y Progreso en %",
        "Conversa con el agente, revisa problemas en vivo y sigue el porcentaje exacto (0–100%).",
        "El agente aparece como un Chatbot interactivo que explica cada paso, alerta si ocurre algún problema y muestra el porcentaje real del proceso.",
        [
            "Haz clic en 'Diagnosticar y Reparar con Agente' o pregúntale directamente en el chat (ej. '¿Qué tiene esta memoria?', '¿Es daño físico?', 'Ver plan').",
            "Si surge cualquier problema (daño físico, falta de permisos, error de escritura o falta de internet), el Chatbot mostrará una burbuja roja/ámbar de alerta con la recomendación exacta.",
            "La barra de progreso muestra siempre el porcentaje exacto (0% a 100%) junto con la etapa en curso, pidiendo confirmación y ofreciendo respaldo rápido antes de formatear.",
        ],
    ),
    (
        "Paso 4 de 6 — Comparativa Visual Antes y Después",
        "Comprueba claramente la mejora de tu memoria al terminar.",
        "Al finalizar cada reparación, la app cambia automáticamente a la pestaña 'Antes y Después'.",
        [
            "Verás dos medidores de salud lado a lado (ANTES vs. DESPUÉS) y la ganancia exacta de puntos.",
            "La tabla comparativa muestra qué cambió en sistema de archivos, lectura/escritura, velocidad y errores.",
            "Puedes abrir o compartir el informe completo en HTML con el botón 'Abrir / Exportar Reporte HTML'.",
        ],
    ),
    (
        "Paso 5 de 6 — Herramientas Especiales Incluidas",
        "Detección de memorias falsificadas, rescate rápido y mantenimiento SSD.",
        "Desde la pantalla principal tienes acceso directo a utilidades especializadas:",
        [
            "Probar Capacidad Real (Fake USB): escribe y verifica bloques con SHA-256 para descubrir si una USB/SD miente sobre su tamaño y limitar su partición al tamaño físico real.",
            "Respaldo Rápido (Modo Rescate): copia los archivos legibles a una carpeta segura local en tu PC.",
            "Limpieza de virus de accesos directos y optimización TRIM automática cuando el agente los detecta.",
        ],
    ),
    (
        "Paso 6 de 6 — Agente Autoentrenable y Privacidad Total",
        "Tu agente aprende con cada caso — sin extraer jamás tus datos personales.",
        "En la pestaña 'Agente Inteligente' puedes ver cuánto ha aprendido y entrenarlo todavía más.",
        [
            "Entrenamiento en Laboratorio (Local): entrena al agente con escenarios simulados de fallas sin tocar tus discos reales.",
            "Aprendizaje Online (Opcional): si lo autorizas, solo descarga documentación oficial de Microsoft Learn y fabricantes USB para entrenar al agente y mejorar sus diagnósticos.",
            "Privacidad garantizada: nunca se extraen ni envían archivos ni datos personales de tus memorias; todo se guarda localmente en la carpeta data/.",
        ],
    ),
]


class TutorialDialog(QDialog):
    """Guía interactiva paso a paso integrada dentro de la aplicación."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Tutorial Interactivo — Cómo usar {APP_NAME}")
        self.setModal(True)
        self.resize(700, 480)
        self.setMinimumSize(600, 420)
        self._build_ui()
        self._sync_nav()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        top = QHBoxLayout()
        self.step_pill = QLabel("Paso 1 de 6")
        self.step_pill.setObjectName("PillInfo")
        top.addWidget(QLabel("Guía Rápida de Uso"))
        top.addStretch()
        top.addWidget(self.step_pill)
        layout.addLayout(top)

        self.progress = QProgressBar()
        self.progress.setRange(1, len(_TUTORIAL_STEPS))
        self.progress.setValue(1)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)

        self.stack = QStackedWidget()
        for heading, subtitle, intro, bullets in _TUTORIAL_STEPS:
            self.stack.addWidget(self._make_page(heading, subtitle, intro, bullets))
        layout.addWidget(self.stack, 1)

        nav = QHBoxLayout()
        self.prev_btn = QPushButton("Anterior")
        self.prev_btn.clicked.connect(self._go_prev)
        nav.addWidget(self.prev_btn)

        nav.addStretch()

        self.close_btn = QPushButton("Saltar Tutorial")
        self.close_btn.clicked.connect(self.accept)
        nav.addWidget(self.close_btn)

        self.next_btn = QPushButton("Siguiente")
        self.next_btn.setObjectName("PrimaryBtn")
        self.next_btn.clicked.connect(self._go_next)
        nav.addWidget(self.next_btn)
        layout.addLayout(nav)

    @staticmethod
    def _make_page(heading: str, subtitle: str, intro: str, bullets: list[str]) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        col = QVBoxLayout(card)
        col.setContentsMargins(22, 18, 22, 18)
        col.setSpacing(10)

        h = QLabel(heading)
        h.setObjectName("TitleLarge")
        h.setWordWrap(True)
        col.addWidget(h)

        s = QLabel(subtitle)
        s.setStyleSheet("font-size: 14px; font-weight: 600; color: #1d4ed8; background: transparent;")
        s.setWordWrap(True)
        col.addWidget(s)

        i = QLabel(intro)
        i.setStyleSheet("color: #334155; background: transparent;")
        i.setWordWrap(True)
        col.addWidget(i)

        box = QFrame()
        box.setObjectName("AlertInfo")
        b_col = QVBoxLayout(box)
        b_col.setContentsMargins(14, 12, 14, 12)
        b_col.setSpacing(8)
        for item in bullets:
            lbl = QLabel(f"• {item}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #0f172a; background: transparent;")
            b_col.addWidget(lbl)
        col.addWidget(box)
        col.addStretch()
        return card

    def _go_prev(self) -> None:
        idx = self.stack.currentIndex()
        if idx > 0:
            self.stack.setCurrentIndex(idx - 1)
            self._sync_nav()

    def _go_next(self) -> None:
        idx = self.stack.currentIndex()
        if idx < self.stack.count() - 1:
            self.stack.setCurrentIndex(idx + 1)
            self._sync_nav()
        else:
            self.accept()

    def _sync_nav(self) -> None:
        idx = self.stack.currentIndex()
        total = self.stack.count()
        self.step_pill.setText(f"Paso {idx + 1} de {total}")
        self.progress.setValue(idx + 1)
        self.prev_btn.setEnabled(idx > 0)
        is_last = idx == total - 1
        self.next_btn.setText("Finalizar Tutorial" if is_last else "Siguiente")
        self.close_btn.setVisible(not is_last)
