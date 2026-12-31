# Política de Privacidad, Permisos y Guía Rápida de Uso — Reparar-USB (HCA-3)

## 1. Política de Privacidad y Protección de Datos

En **Reparar-USB** garantizamos transparencia total y respeto absoluto por tus archivos y dispositivos:

1. **Cero extracción de datos del dispositivo:**
   - La aplicación **no extrae, copia hacia el exterior, sube, analiza remotamente ni comparte ningún archivo, documento, foto, video ni dato personal** de tus memorias USB, pendrives, tarjetas SD/MicroSD, SSD, discos externos ni de tu equipo.
2. **Uso exclusivo y unidireccional de internet (solo descarga técnica):**
   - Reparar-USB funciona principalmente de forma **100% local y sin conexión**.
   - Únicamente cuando tú lo autorizas, la aplicación accede a internet con el **único fin de descargar información técnica pública oficial** (documentación de comandos de almacenamiento de **Microsoft Learn** y catálogo público de fabricantes **USB IDs**) para entrenar localmente al agente inteligente, mejorar el diagnóstico y optimizar las reparaciones.
   - **En ningún caso se envían archivos, nombres de documentos ni datos personales hacia internet.**
   - Todo comando obtenido pasa por una lista blanca estricta de seguridad (`SafetyGuard`) antes de guardarse.
3. **Almacenamiento estrictamente local y control total:**
   - Permisos y consentimiento: `data/user_consent.json`
   - Memoria de aprendizaje del agente: `data/agent_memory.db`
   - Reportes Antes y Después (HTML): `data/reportes/`
   - Respaldos preventivos (Modo Rescate): `data/respaldos/`
   - Puedes desactivar el acceso a internet en cualquier momento desde la barra superior o el botón **"Privacidad y Permisos"**, y eliminar por completo tu historial local borrando la carpeta `data/`.

---

## 2. Permisos Solicitados al Iniciar

Al abrir **Reparar-USB** por primera vez, aparece la ventana de **Permisos y Política de Privacidad** donde el usuario debe revisar y aceptar:

1. **Diagnóstico de unidades conectadas:** lectura de estado, particiones, sistema de archivos, fabricante (`VID/PID`) y telemetría S.M.A.R.T.
2. **Ejecución controlada de herramientas de reparación Windows:** `CHKDSK`, `Diskpart`, `Repair-Volume`, `Attrib`, `TRIM` y `PnP`, siempre con el disco del sistema (`C:`) bloqueado y pidiendo confirmación antes de formatear.
3. **Aprendizaje online del agente (opcional):** descarga exclusivamente información técnica oficial para entrenar al agente local.

---

## 3. Tutorial Interactivo Integrado (6 Pasos)

Al aceptar los permisos iniciales (o en cualquier momento desde el botón **"Tutorial"** en la barra superior), la aplicación abre una guía visual interactiva de 6 pantallas:

1. **Qué puede reparar Reparar-USB:** fallas lógicas reparables, límite físico de hardware y Escudo Anti-Accidentes (`C:` protegido).
2. **Conecta tu memoria y revisa el Estado Actual:** panel lateral redimensionable con detección automática mostrando el **nombre/etiqueta de tu memoria**, modelo físico, medidor circular de salud (0–100%), S.M.A.R.T. y fabricante.
3. **Chatbot del Agente, Alertas y Progreso en %:** cómo conversar con el agente, leer alertas de problemas destacadas en rojo/ámbar, seguir el porcentaje exacto del proceso (`0%`–`100%`) y confirmar con respaldo rápido previo (Modo Rescate).
4. **Comparativa Visual Antes y Después:** medidores lado a lado, tabla de cambios y exportación de reportes HTML.
5. **Herramientas Especiales:** detector/reparador de Capacidad Falsa (Fake USB/SD), limpiador de virus de accesos directos y optimización SSD TRIM.
6. **Agente Autoentrenable y Privacidad Total:** Laboratorio de Entrenamiento Simulado local, descarga técnica oficial opcional y garantía de cero extracción de datos.
