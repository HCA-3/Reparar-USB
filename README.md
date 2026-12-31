# Reparar-USB — Suite Inteligente de Diagnóstico y Reparación de Memorias

Aplicación de escritorio para Windows (Python + PySide6) diseñada para diagnosticar, reparar y monitorear memorias de almacenamiento (**USB, Pendrive, tarjetas SD/MicroSD, SSD NVMe/SATA y discos externos**), con **agente inteligente autoentrenable (local + expansión online)** y comparativa visual de **Antes y Después**.

---

## Inicio Rápido (Doble Clic)

1. Abre la carpeta única portable **`RepararUSB_Ejecutable/`**.
2. Haz doble clic en **`RepararUSB.exe`** (Windows solicitará permisos de Administrador automáticamente para poder ejecutar `diskpart`, `chkdsk`, `Repair-Volume`, `fsutil` y `pnputil`).
3. En el primer inicio, revisa y acepta los **Permisos y la Política de Privacidad de Datos** (garantía de cero extracción de datos: internet solo se usa opcionalmente para descargar documentación técnica y entrenar al agente).
4. Sigue el **Tutorial Interactivo paso a paso** (también disponible en cualquier momento desde el botón **"Tutorial"** en la barra superior).
5. Conecta tu memoria USB, Pendrive, tarjeta SD o SSD externo: aparecerá automáticamente en el panel izquierdo con su **Estado Actual** y diagnóstico del agente.

> Consulta la documentación completa de privacidad y guía en [docs/03_politica_privacidad_y_tutorial.md](docs/03_politica_privacidad_y_tutorial.md).

> Si deseas recompilar el ejecutable tras modificar el código fuente, ejecuta:
> ```powershell
> .\scripts\build_portable.ps1
> ```

---

## Funcionalidades Principales

- **Detección en tiempo real y Estado Actual:** Salud (0–100%), tipo de memoria, sistema de archivos, partición, estado de escritura, fabricante USB (VID/PID) y telemetría **S.M.A.R.T.** (desgaste NAND, temperatura, errores, estado TRIM).
- **Reparación integral de fallas lógicas:**
  - Limpieza de virus de accesos directos y recuperación de archivos ocultos (`attrib -h -s -r /s /d` + cuarentena de `.lnk`/`autorun.inf`).
  - Reparación de sistema de archivos sin pérdida de datos (`CHKDSK /f /x`).
  - Desbloqueo de protección contra escritura por software (Registro `WriteProtect` + `Diskpart`).
  - Reconstrucción de particiones RAW o espacio sin asignar (`Diskpart clean` + partición al 100% + formato óptimo `exFAT`/`NTFS`/`FAT32`).
  - **Detector y reparador de capacidad falsa (Fake USB/SD):** verifica escritura/lectura real con SHA-256 y permite limitar la partición a la capacidad física real.
  - **Optimización SSD TRIM:** activa y ejecuta `Optimize-Volume -ReTrim`.
  - **Reinicio seguro de controlador USB PnP.**
- **Detección estricta de daño de hardware:** identifica bloqueos físicos NAND irreversibles, estado `0 bytes / No Media` persistente y S.M.A.R.T. crítico para detener escrituras peligrosas y proteger tus datos.
- **Escudo Anti-Accidentes y Modo Rescate:** bloquea siempre modificaciones destructivas sobre el disco del sistema (`C:`), exige confirmación antes de formatear y ofrece respaldo rápido previo en `data/respaldos/`.
- **Comparativa visual Antes vs. Después + Reporte HTML:** medidores de salud lado a lado, tabla de cambios, pasos ejecutados y exportación automática en `data/reportes/`.
- **Agente Inteligente con Autoaprendizaje Local + Conocimiento Online:**
  - Aprende de cada memoria real reparada guardando su experiencia en `data/agent_memory.db` (SQLite con modelo Bayesiano).
  - Incluye **Laboratorio de Entrenamiento Simulado** integrado para entrenar al agente sin arriesgar discos reales.
  - Cuando encuentra síntomas nuevos o se solicita manualmente, consulta fuentes oficiales en internet (**Microsoft Learn** y **USB IDs**), valida los comandos contra una lista blanca de seguridad y entrena su base local.

---

## Arquitectura de Carpetas

```text
Reparar-USB/
├── RepararUSB_Ejecutable/          # Carpeta única portable lista para doble clic (RepararUSB.exe)
├── docs/                           # Investigación técnica y diseño de arquitectura
│   ├── 01_investigacion_reparacion.md
│   └── 02_arquitectura_y_agente.md
├── scripts/
│   └── build_portable.ps1          # Compilador portable en una sola carpeta (--onedir --uac-admin)
├── src/
│   └── reparar_usb/
│       ├── main.py                 # Punto de entrada de la app
│       ├── config/                 # Configuración, permisos, privacidad y rutas portables
│       ├── assets/                 # Logo HCA-3 (marca de agua transparente e ícono .ico)
│       ├── domain/                 # Modelos y enumeraciones puras
│       ├── infrastructure/         # Motores Windows (Detector, SafetyGuard, Diskpart, CHKDSK, FakeCapacity, Backup)
│       ├── agent/                  # Agente diagnóstico, memoria SQLite, investigador online y laboratorio simulado
│       ├── application/            # Orquestador de flujos y exportador HTML Antes/Después
│       └── ui/                     # Interfaz gráfica PySide6 (Ventana principal, Medidor, Antes/Después, Agente, Historial)
├── tests/                          # Pruebas automatizadas (pytest)
├── requirements.txt
└── pyproject.toml
```

---

## Desarrollo y Pruebas

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
```
