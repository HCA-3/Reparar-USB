# Arquitectura del Sistema y Diseño del Agente de Autoaprendizaje

## 1. Arquitectura General (Clean / Modular)

La aplicación se organiza por capas desacopladas para mantener el código ordenado, testable y compilable a una sola carpeta portable ejecutable con doble clic:

```text
Reparar-USB/
├── RepararUSB_Ejecutable/              # (Generado) Carpeta única portable con RepararUSB.exe + _internal/ + data/
├── docs/                               # Investigación técnica, arquitectura, privacidad y tutorial
│   ├── 01_investigacion_reparacion.md
│   ├── 02_arquitectura_y_agente.md
│   └── 03_politica_privacidad_y_tutorial.md
├── scripts/
│   └── build_portable.ps1              # Compilador portable (--onedir --windowed --uac-admin --icon --add-data)
├── src/
│   └── reparar_usb/
│       ├── main.py                     # Arranque, consentimiento inicial, ícono HCA-3 y lanzamiento del tutorial
│       ├── assets/                     # Logo HCA-3 (logo_hca3_watermark.png, logo_hca3_icon.png, logo_hca3.ico)
│       ├── config/                     # settings.py (rutas portables/assets) y consent.py (permisos y privacidad)
│       ├── domain/                     # enums.py y models.py (DriveSnapshot, DiagnosisResult, RepairPlan, BeforeAfterReport)
│       ├── infrastructure/             # safety.py, command_runner.py, drive_detector.py, repair_engines.py, fake_capacity.py, backup_service.py
│       ├── agent/                      # diagnostic_agent.py, memory_store.py, online_knowledge.py, simulator.py
│       ├── application/                # repair_orchestrator.py y report_exporter.py (HTML Antes/Después)
│       └── ui/                         # main_window.py, dialogs.py, theme.py, workers.py
│           └── widgets/                # agent_chat.py (Chatbot + %), health_gauge.py, before_after_view.py, agent_panel.py, history_panel.py, watermark_overlay.py
└── tests/                              # Suite pytest (15 pruebas unitarias e integración)
    ├── test_safety.py
    ├── test_agent_learning.py
    ├── test_chatbot_and_progress.py
    ├── test_consent_and_privacy.py
    └── test_report_exporter.py
```

---

## 2. Diseño del Agente Inteligente (Local + Expansión Online Segura)

El agente opera **principalmente de forma local y sin conexión**, guardando su memoria en `data/agent_memory.db` (SQLite portable), y cuenta con un módulo opcional de **investigación online unidireccional** (solo descarga técnica, cero extracción de datos).

### Ciclo Operativo del Agente (OODA + Autoentrenamiento)

1. **Observar (Snapshot ANTES):**
   - `DriveDetector` captura una fotografía completa (`DriveSnapshot`): tipo de medio (`USB`, `SD`, `SSD`, `HDD`, `EXTERNAL`), bus, `VID/PID`, capacidad, espacio libre, tabla de particiones, sistema de archivos, banderas `Offline`/`ReadOnly`/`WriteProtect`, S.M.A.R.T. (`HealthStatus`, `Wear`, `Temperature`, errores, `TRIM`), presencia de virus de accesos directos y acceso real de lectura/escritura.
   - Calcula un **Puntaje de Salud (0–100%)** y una `symptom_signature()` estable.

2. **Diagnosticar (Clasificación Híbrida):**
   - **Capa 1 — Reglas de Hardware y Seguridad:** Detecta `0 bytes / No Media`, `SMART Unhealthy` o desgaste NAND `>= 95%` y bloquea acciones destructivas.
   - **Capa 2 — Memoria Episódica y Fabricantes (`memory_store.py`):** Consulta casos previos con la misma firma de síntomas y traduce el `VID/PID` al fabricante/controlador USB.
   - **Capa 3 — Scoring Bayesiano Beta-Binomial + UCB:** Estima la probabilidad de éxito de cada estrategia según los resultados reales y simulados acumulados.

3. **Expansión Online Segura (`online_knowledge.py` — Opcional):**
   - Si el usuario autoriza el aprendizaje online y el agente detecta poca experiencia en una firma nueva (o el usuario pulsa *"Descargar Conocimiento y Entrenar desde Internet"*):
     - Consulta únicamente la API oficial de búsqueda de **Microsoft Learn** y el catálogo público de **USB IDs** (`usb.ids`).
     - Filtra cualquier comando detectado mediante la lista blanca estricta `SafetyGuard.validate_safe_command_string()`.
     - Almacena las referencias en la tabla `online_knowledge` de SQLite, actualiza `usb_vendors` y refuerza los pesos Bayesianos locales.
   - **Privacidad garantizada:** Nunca se suben archivos, rutas locales ni datos personales del dispositivo.

4. **Actuar, Verificar y Aprender (Snapshot DESPUÉS):**
   - `RepairOrchestrator` ejecuta el `RepairPlan` en un hilo de fondo (`TaskWorker`), respetando siempre la confirmación explícita antes de formatear y el respaldo previo en `data/respaldos/`.
   - Captura un nuevo `DriveSnapshot` (**DESPUÉS**), calcula `ΔSalud` y la recompensa real, actualiza `strategy_stats` y `episodes` en SQLite y genera automáticamente el informe HTML en `data/reportes/`.

5. **Laboratorio de Entrenamiento Simulado (`simulator.py`):**
   - Incluye 10 arquetipos realistas de fallas (virus de accesos directos, RAW, ReadOnly software vs. bloqueo NAND físico, SSD sin TRIM, post-ISO sin asignar, capacidad falsa, disco offline, 0 bytes No Media y S.M.A.R.T. crítico) para entrenar al agente de forma segura sin arriesgar discos reales.

---

## 3. Interfaz de Escritorio y Empaquetado Portable

- **Bienvenida y Gobernanza (`dialogs.py`):**
  - `ConsentDialog`: permisos iniciales y Política de Privacidad de Datos (guardados en `data/user_consent.json`).
  - `TutorialDialog`: guía interactiva de 6 pasos accesible al inicio y desde el botón **"Tutorial"**.
- **Ventana Principal (`main_window.py`):**
  - Panel lateral redimensionable (`QSplitter`) con detección automática en tiempo real, mostrando el **nombre/etiqueta del volumen** de cada memoria primero junto a su modelo físico y salud actual.
  - 4 pestañas limpias y responsivas con ajuste automático de espacios y filas: **Estado Actual y Reparación**, **Antes y Después**, **Agente Inteligente** e **Historial**.
  - **Chatbot del Agente (`agent_chat.py`):** interfaz conversacional con burbujas, chips de preguntas rápidas, alertas visuales de problemas/errores y componente `ProcessProgressBar` que muestra siempre el porcentaje exacto (`0%` a `100%`) y etapa actual.
  - **Marca de agua HCA-3 (`watermark_overlay.py`):** superposición translúcida en la esquina inferior derecha con `WA_TransparentForMouseEvents` para no interferir con la interacción.
- **Carpeta Ejecutable Única (`scripts/build_portable.ps1`):**
  - Compila con `PyInstaller --onedir --windowed --uac-admin --icon logo_hca3.ico --add-data assets` en `RepararUSB_Ejecutable/RepararUSB.exe`, incluyendo elevación UAC automática y preservando siempre la carpeta `data/` del usuario entre compilaciones.
