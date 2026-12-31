# Arquitectura del Sistema y Diseño del Agente de Autoaprendizaje

## 1. Arquitectura General (Clean / Modular)

La aplicación se organiza por capas desacopladas para facilitar mantenimiento, pruebas automatizadas y empaquetado en una sola carpeta ejecutable:

```text
Reparar-USB/
├── docs/                           # Investigación técnica y documentación de arquitectura
├── src/
│   └── reparar_usb/
│       ├── main.py                 # Punto de entrada y verificación de permisos Administrador
│       ├── config/                 # Constantes, perfiles de seguridad y rutas portables
│       ├── domain/                 # Entidades puras (DriveSnapshot, SymptomVector, RepairPlan, BeforeAfterReport)
│       ├── infrastructure/         # Adaptadores de Windows (WMI/PowerShell, SMART, Diskpart, CHKDSK, Attrib, FakeTest, TRIM)
│       ├── agent/                  # Agente autónomo de diagnóstico, planificación y autoentrenamiento (SQLite)
│       ├── application/            # Orquestador de flujos, guardias de seguridad y generación de reportes
│       └── ui/                     # Interfaz de escritorio moderna (PySide6)
│           ├── widgets/            # Tarjetas de estado, medidor de salud, comparador Antes/Después
│           ├── views/              # Dashboard, Detalle de Memoria, Centro del Agente, Historial
│           └── theme/              # Estilos limpios y amigables
├── tests/                          # Pruebas unitarias y simulador de discos con fallas
├── scripts/                        # Scripts de compilación hacia una carpeta única ejecutable
└── dist/                           # (Generado) Carpeta única portable con RepararUSB.exe
```

---

## 2. Diseño del Agente Inteligente con Autoaprendizaje

El agente opera **100% de forma local y determinista-adaptativa** (sin requerir APIs de pago ni conexión obligatoria a internet), guardando su conocimiento en una base de datos SQLite dentro de la carpeta de datos de la aplicación (`data/agent_memory.db`).

### Ciclo Operativo del Agente (OODA + Aprendizaje)

1. **Observar (Snapshot ANTES):**
   - Recolecta una huella estructurada del dispositivo (`DriveSnapshot`): tipo de medio (`USB`, `SD`, `SSD`, `HDD`), bus (`USB`, `NVMe`, `SATA`), capacidad reportada, estado operacional, estilo de partición (`MBR`, `GPT`, `RAW`, `Uninitialized`), sistema de archivos, estado `ReadOnly`, telemetría S.M.A.R.T. (`HealthStatus`, `Wear`, `Temperature`, `ReadErrors`, `WriteErrors`), presencia de archivos ocultos/accesos directos sospechosos y prueba rápida de lectura/escritura.
   - Calcula un **Índice de Salud (0 a 100)** explicable.

2. **Diagnosticar (Clasificación Híbrida):**
   - **Capa 1 — Reglas de Seguridad y Hardware:** Detecta indicadores críticos de hardware (ej. `0 bytes / No Media`, `SMART Unhealthy`, bloqueo NAND irreversible) y bloquea acciones peligrosas.
   - **Capa 2 — Memoria Episódica y Similitud de Casos (Case-Based Reasoning):** Busca en `agent_memory.db` casos históricos con la misma firma de síntomas y tipo de medio/bus.
   - **Capa 3 — Puntuación Adaptativa (Modelo Bayesiano Beta-Binomial + UCB):** Para cada estrategia aplicable, calcula su probabilidad estimada de éxito y nivel de confianza según los resultados reales obtenidos anteriormente.

3. **Actuar (Ejecución Escalonada y Adaptativa):**
   - Construye un `RepairPlan` ordenado de **menor riesgo (sin pérdida de datos)** a **mayor intervención (estructural con confirmación)**.
   - Si un paso no resuelve el problema o devuelve un error específico, el agente reevalúa el estado intermedio y selecciona el siguiente plan candidato (por ejemplo, si `clear readonly` reporta éxito pero la escritura sigue bloqueada, reclasifica el caso como bloqueo físico NAND).

4. **Verificar y Aprender (Snapshot DESPUÉS + Recompensa):**
   - Toma un nuevo `DriveSnapshot` completo (**DESPUÉS**).
   - Genera la comparativa **Antes vs. Después** (Δ Salud, estado de montaje, sistema de archivos, lectura/escritura, errores corregidos, velocidad).
   - Calcula la recompensa real del episodio:
     - Éxito total de reparación lógica (+1.0)
     - Mejora parcial (+0.4)
     - Sin efecto (0.0)
     - Falsa alarma / confirmación de fallo físico (actualiza el clasificador de hardware para detectarlo más rápido en el futuro)
   - Registra el episodio en `agent_memory.db`, actualiza los pesos de cada estrategia y recalibra las reglas aprendidas.
   - Incluye un **modo de entrenamiento simulado** (banco de escenarios sintéticos de fallas) para pre-entrenar y validar al agente sin arriesgar memorias reales.

---

## 3. Experiencia de Usuario (UI Limpia y Antes/Después)

- **Detección automática:** Al conectar una USB, SD o SSD externo, aparece inmediatamente en el panel lateral con su ícono, capacidad y semáforo de salud.
- **Vista de Estado Actual:** Muestra de forma clara y sin jerga innecesaria qué tiene la memoria hoy, si es seguro repararla y si existe riesgo de pérdida de datos.
- **Vista Antes y Después:** Comparación lado a lado de todas las métricas clave (Salud %, Sistema de Archivos, Acceso Escritura, Partición, Errores, Diagnóstico) con exportación de informe.
- **Carpeta Única Ejecutable:** Compilación portable (`PyInstaller --onedir --windowed --uac-admin`) que genera una sola carpeta con `RepararUSB.exe` listo para abrir con doble clic (solicitando automáticamente permisos de Administrador para `diskpart`/`chkdsk`/`Repair-Volume`).
