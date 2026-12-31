# Reparar-USB — Suite Inteligente de Diagnóstico y Reparación de Memorias (HCA-3)

Aplicación de escritorio para Windows (**Python 3.11 + PySide6**) diseñada para diagnosticar, reparar y monitorear todo tipo de memorias de almacenamiento (**USB, Pendrive, tarjetas SD/MicroSD, SSD NVMe/SATA y discos externos**), incorporando un **agente inteligente autoentrenable (local + expansión online controlada)**, pantalla de **Permisos y Política de Privacidad**, **Tutorial Interactivo paso a paso**, comparativa visual de **Antes y Después** y marca de agua oficial **HCA-3**.

---

## Inicio Rápido (Doble Clic)

1. Abre la carpeta única portable **`RepararUSB_Ejecutable/`**.
2. Haz doble clic en **`RepararUSB.exe`** (incluye el ícono oficial **HCA-3** y solicita permisos de Administrador automáticamente mediante UAC para poder ejecutar `diskpart`, `chkdsk`, `Repair-Volume`, `fsutil` y `pnputil`).
3. En el primer inicio, revisa y acepta los **Permisos** y la **Política de Privacidad de Datos** (garantía de cero extracción de datos: internet solo se usa de forma opcional para descargar documentación técnica oficial y entrenar al agente).
4. Recorre el **Tutorial Interactivo de 6 pasos** (también disponible en cualquier momento desde el botón **"Tutorial"** en la barra superior).
5. Conecta tu memoria USB, Pendrive, tarjeta SD o SSD externo: aparecerá automáticamente en el panel izquierdo con su **Estado Actual** y el diagnóstico del agente.

> Para recompilar la carpeta ejecutable única tras editar el código fuente (conservando intacta tu carpeta `data/` con el aprendizaje, permisos y reportes):
> ```powershell
> .\scripts\build_portable.ps1
> ```

---

## Funcionalidades Principales

- **Estado Actual en Tiempo Real:** detección automática al conectar/desconectar unidades, panel lateral redimensionable (`QSplitter`) que muestra primero el **nombre/etiqueta de la memoria** (si tiene) junto a su modelo físico, medidor circular de salud (0–100%), tipo de medio, bus, sistema de archivos, tabla de particiones, lectura/escritura real, fabricante USB (`VID/PID`) y telemetría **S.M.A.R.T.** (desgaste NAND, temperatura, errores, TRIM), con espacios ajustables y ajuste de texto en todas las vistas y tablas.
- **Reparación Integral de Fallas Lógicas / Software:**
  - **Virus de accesos directos y archivos ocultos:** recuperación de atributos (`attrib -h -s -r /s /d`) y cuarentena de `.lnk`, `autorun.inf` y scripts sospechosos.
  - **Errores de sistema de archivos:** reparación sin pérdida de datos (`CHKDSK /f /x`).
  - **Protección contra escritura por software (`Read-Only`):** limpieza de Registro (`StorageDevicePolicies\WriteProtect`) y atributos en `Diskpart`.
  - **Unidades en RAW, sin letra, offline o con espacio sin asignar:** montaje, asignación de letra o reconstrucción limpia (`MBR/GPT` + `exFAT`/`NTFS`/`FAT32`) al 100% de la capacidad.
  - **Detector y reparador de capacidad falsa (Fake USB/SD):** verifica escritura y lectura real por bloques con `SHA-256` y permite limitar la partición a la capacidad física real para eliminar la corrupción.
  - **Optimización SSD TRIM:** habilita `DisableDeleteNotify=0` y ejecuta `Optimize-Volume -ReTrim`.
  - **Reinicio seguro de controlador USB PnP (`pnputil`).**
- **Límite Estricto de Hardware:** detecta bloqueo físico NAND irreversible, `0 bytes / No Media` persistente y S.M.A.R.T. crítico para detener escrituras destructivas y proteger los datos restantes.
- **Escudo Anti-Accidentes y Modo Rescate:** bloquea permanentemente operaciones destructivas sobre el disco del sistema (`C:`), exige confirmación explícita antes de formatear y ofrece respaldo rápido previo en `data/respaldos/`.
- **Comparativa Visual Antes vs. Después + Reporte HTML:** dos medidores de salud lado a lado, tabla de cambios, detalle de pasos ejecutados y exportación a informe HTML autónomo en `data/reportes/`.
- **Chatbot Interactivo del Agente + Progreso Porcentual (0–100%):**
  - El agente aparece como un **Chatbot conversacional** con burbujas, botones de consulta rápida y entrada de texto para preguntarle qué tiene la memoria, si es daño físico, cuál es el plan o cuánto ha aprendido.
  - Cuando detecta cualquier **problema o error** (daño físico, falta de permisos de Administrador, fallo de escritura, capacidad falsa o sin conexión a internet), muestra burbujas de alerta destacadas en rojo/ámbar con la causa y recomendación.
  - Muestra siempre el **porcentaje exacto del proceso (0% a 100%)** junto con la etapa en ejecución tanto en reparación, prueba de capacidad real, respaldo rápido, entrenamiento en laboratorio y descarga online.
  - Aprende de cada reparación real (modelo Bayesiano en SQLite `data/agent_memory.db`), incluye **Laboratorio de Entrenamiento Simulado** y descarga controlada de conocimiento técnico oficial (**Microsoft Learn** y **USB IDs**) validado por lista blanca (`SafetyGuard`).
- **Permisos, Privacidad de Datos y Tutorial Interactivo:**
  - Consentimiento explícito al primer inicio y botón **"Privacidad y Permisos"** siempre visible.
  - Garantía clara de **cero extracción de datos del dispositivo**.
  - Guía interactiva de 6 pasos accesible desde el botón **"Tutorial"**.
  - **Identidad visual HCA-3:** marca de agua translúcida fija en la esquina inferior derecha (sin bloquear clics) e ícono oficial en ventana y ejecutable.

---

## Documentación del Proyecto

- [01 — Investigación Técnica de Reparación de Memorias (Software vs. Hardware)](docs/01_investigacion_reparacion.md)
- [02 — Arquitectura del Sistema, Agente de Autoaprendizaje y Conocimiento Online](docs/02_arquitectura_y_agente.md)
- [03 — Política de Privacidad de Datos, Permisos y Tutorial de Uso](docs/03_politica_privacidad_y_tutorial.md)

---

## Arquitectura de Carpetas

```text
Reparar-USB/
├── RepararUSB_Ejecutable/              # (Generado) Carpeta única portable lista para doble clic (RepararUSB.exe)
├── docs/                               # Documentación técnica, arquitectura, privacidad y tutorial
│   ├── 01_investigacion_reparacion.md
│   ├── 02_arquitectura_y_agente.md
│   └── 03_politica_privacidad_y_tutorial.md
├── scripts/
│   └── build_portable.ps1              # Compilador portable (--onedir --windowed --uac-admin --icon)
├── src/
│   └── reparar_usb/
│       ├── main.py                     # Punto de entrada, permisos iniciales, ícono y arranque
│       ├── assets/                     # Logo HCA-3 (marca de agua PNG transparente e ícono .ico/.png)
│       ├── config/                     # Configuración portable (settings.py) y consentimiento/privacidad (consent.py)
│       ├── domain/                     # Modelos y enumeraciones puras (DriveSnapshot, Diagnosis, BeforeAfterReport)
│       ├── infrastructure/             # Motores Windows (Detector, SafetyGuard, RepairEngines, FakeCapacity, Backup)
│       ├── agent/                      # Agente diagnóstico, SQLite memory_store, online_knowledge y simulator
│       ├── application/                # Orquestador de flujos y exportador HTML Antes/Después
│       └── ui/                         # Interfaz PySide6 (MainWindow, Dialogs, Theme, Workers)
│           └── widgets/                # AgentChatWidget, ProcessProgressBar, HealthGauge, BeforeAfterView, AgentPanel, HistoryPanel, WatermarkOverlay
├── tests/                              # Pruebas automatizadas con pytest (15 pruebas)
│   ├── test_safety.py
│   ├── test_agent_learning.py
│   ├── test_chatbot_and_progress.py
│   ├── test_consent_and_privacy.py
│   └── test_report_exporter.py
├── requirements.txt
└── pyproject.toml
```

---

## Desarrollo, Pruebas y Compilación

```powershell
# 1. Crear entorno virtual e instalar dependencias
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Ejecutar suite completa de pruebas (15 pruebas)
.\.venv\Scripts\python.exe -m pytest -v

# 3. Ejecutar desde código fuente
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m reparar_usb.main

# 4. Compilar la carpeta ejecutable única portable (RepararUSB_Ejecutable/RepararUSB.exe)
.\scripts\build_portable.ps1
```
