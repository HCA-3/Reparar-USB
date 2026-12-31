# Política de Privacidad, Permisos y Guía Rápida de Uso

## 1. Política de Privacidad y Protección de Datos

En **Reparar-USB** garantizamos transparencia total sobre cómo se maneja la información:

1. **Cero extracción de datos del dispositivo:**
   - La aplicación **no extrae, copia hacia el exterior, sube ni comparte ningún archivo, documento, foto, video ni dato personal** de tus memorias USB, pendrives, tarjetas SD/MicroSD, SSD, discos externos ni de tu equipo.
2. **Uso exclusivo y unidireccional de internet (solo descarga técnica):**
   - Reparar-USB opera principalmente de manera **100% local**.
   - Cuando el usuario autoriza el aprendizaje online, la conexión a internet se utiliza **únicamente para descargar documentación técnica oficial** (Microsoft Learn sobre comandos de almacenamiento y catálogo público de fabricantes USB `usb.ids`) con el fin exclusivo de entrenar al agente inteligente para diagnosticar y reparar memorias de forma más precisa.
   - **Nunca se envía información personal ni contenido de tus dispositivos hacia internet.**
3. **Almacenamiento estrictamente local:**
   - Consentimiento y preferencias: `data/user_consent.json`
   - Memoria de entrenamiento del agente: `data/agent_memory.db`
   - Reportes Antes/Después: `data/reportes/`
   - Respaldos preventivos (Modo Rescate): `data/respaldos/`

---

## 2. Permisos Solicitados al Iniciar

Al abrir **Reparar-USB** por primera vez, aparece una pantalla de bienvenida donde el usuario debe revisar y aceptar:

1. **Diagnóstico de unidades conectadas:** lectura de estado, particiones, sistema de archivos y telemetría S.M.A.R.T.
2. **Ejecución controlada de herramientas de reparación Windows:** `CHKDSK`, `Diskpart`, `Repair-Volume`, `Attrib`, `TRIM` y `PnP`, siempre con el disco del sistema (`C:`) bloqueado y solicitando confirmación antes de cualquier formateo.
3. **Aprendizaje online del agente (opcional):** permite descargar conocimiento técnico oficial para entrenar al agente local (puede activarse o desactivarse en cualquier momento).

---

## 3. Tutorial Interactivo Integrado

Al aceptar los permisos iniciales (o en cualquier momento desde el botón **"Tutorial"** en la barra superior), la aplicación abre una guía paso a paso de 6 pantallas que explica:

1. Qué fallas lógicas repara la app y cuándo detiene escrituras por daño físico de hardware.
2. Cómo conectar una memoria y leer su **Estado Actual** (medidor de salud, S.M.A.R.T., fabricante).
3. Cómo usar **"Diagnosticar y Reparar con Agente"** con respaldo rápido previo y confirmación segura.
4. Cómo interpretar la pestaña **Antes y Después** y exportar reportes en HTML.
5. Cómo usar el detector/reparador de **Capacidad Falsa (Fake USB/SD)** y el **Modo Rescate**.
6. Cómo entrenar al agente en el **Laboratorio Simulado** o descargar conocimiento técnico oficial manteniendo privacidad total.
