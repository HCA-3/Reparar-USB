# Investigación Técnica: Diagnóstico y Reparación de Memorias (USB, Pendrive, SD, SSD, HDD)

Este documento resume los mecanismos técnicos para diagnosticar y reparar unidades de almacenamiento en Windows, diferenciando claramente entre **fallas reparables por software** y **daños físicos de hardware**.

---

## 1. Principio Fundamental: Software (Reparable) vs. Hardware (Irreparable)

Antes de ejecutar cualquier escritura o reparación sobre una memoria, el sistema debe determinar si el fallo es **lógico** o **físico**. Ejecutar reparaciones intensivas sobre hardware moribundo acelera la pérdida definitiva de la unidad.

### A. Fallas Lógicas / Software (100% Reparables)

| Categoría | Síntomas típicos | Causa raíz | Estrategia de reparación | Preserva datos |
| :--- | :--- | :--- | :--- | :--- |
| **1. Virus de accesos directos / archivos ocultos** | Carpetas reemplazadas por `.lnk`, archivos "desaparecidos" pero espacio ocupado | Malware que activa atributos `+h +s +r` y crea `autorun.inf` o scripts `.vbs`/`.lnk` | Limpiar atributos (`attrib -h -s -r /s /d`) y poner en cuarentena/eliminar `.lnk` maliciosos y `autorun.inf` | Sí |
| **2. Errores del sistema de archivos** | "Hay un problema con esta unidad", archivos corruptos, desconexión insegura | Tablas FAT/MFT inconsistentes o clústeres huérfanos | `Repair-Volume -Scan` / `chkdsk X: /f` (y `/r /x` si hay sectores defectuosos lógicos) | Sí |
| **3. Partición sin letra o volumen desmontado** | El disco aparece en Administrador de Discos pero no en el Explorador | Falta de letra de unidad o volumen offline | `Set-Disk -IsOffline $false` y asignación de letra (`Add-PartitionAccessPath` / `diskpart assign`) | Sí |
| **4. Protección contra escritura por software** | Error "El disco está protegido contra escritura" al guardar o formatear | Bandera `ReadOnly` a nivel de disco/volumen o política en Registro de Windows (`StorageDevicePolicies\WriteProtect = 1`) | `diskpart` (`attributes disk clear readonly`, `attributes volume clear readonly`) + corrección de Registro + prueba de escritura real | Sí |
| **5. Unidad en formato RAW / tabla de particiones corrupta** | Windows pide "Formatee el disco en la unidad X:" o marca sistema de archivos `RAW` | Sector de arranque (VBR) o tabla MBR/GPT dañada | 1) Diagnóstico no destructivo y respaldo/recuperación si el usuario desea conservar datos.<br>2) Reconstrucción limpia: `diskpart clean`, inicialización MBR/GPT, partición primaria y formato (`exFAT`/`NTFS`/`FAT32`) | Opcional (según modo) |
| **6. Espacio no asignado o particiones múltiples rotas** | Una USB de 64 GB solo muestra 2 GB o espacio sin asignar (ej. tras usarla como ISO booteable) | Tabla de particiones con layout de imagen híbrida o espacio no asignado | `Clear-Disk` / `diskpart clean` + recrear partición primaria usando el 100% de la capacidad real | No (requiere confirmación) |
| **7. Capacidad falsa (Fake USB / SD clonada)** | Reporta ej. 512 GB o 2 TB, pero los archivos se corrompen al pasar de cierto límite | Firmware manipulado para reportar sectores inexistentes (sobrescritura circular) | Prueba controlada de escritura/verificación por bloques (estilo H2testw/F3) para detectar la frontera real y crear una partición limitada exactamente a la **capacidad física real** | No (requiere confirmación) |
| **8. Degradación de rendimiento en SSD** | SSD lento en escritura, latencia alta | TRIM desactivado o bloques sin optimizar | Verificar `fsutil behavior query DisableDeleteNotify`, habilitar TRIM si está en `1` y ejecutar `Optimize-Volume -ReTrim` (nunca desfragmentar SSD) | Sí |
| **9. Fallo lógico de controlador USB en Windows** | Dispositivo con advertencia en Administrador de Dispositivos o puerto colgado | Estado inconsistente del stack USB PnP | Reinicio controlado del dispositivo PnP (`Restart-PnpDevice` / `pnputil`) | Sí |

---

### B. Fallas de Hardware (Detectar y Detener — NO Forzar Reparación)

| Síntoma verificado | Qué ocurre físicamente | Cómo confirmarlo automáticamente | Acción correcta del sistema |
| :--- | :--- | :--- | :--- |
| **Bloqueo Read-Only persistente tras limpiar flags** | Memoria NAND desgastada: el controlador agotó bloques de reserva y activó bloqueo permanente de solo lectura | Se ejecuta `clear readonly` y se verifica Registro = 0, pero una prueba de escritura sigue fallando o el atributo regresa a `ReadOnly` | **Diagnóstico: Daño físico (desgaste NAND).** Bloquear reparaciones destructivas y sugerir copia de seguridad en solo lectura + reemplazo. |
| **Capacidad `0 bytes` o estado `Sin medios (No Media)` persistente** | Fallo del chip controlador, pérdida de comunicación con la NAND o tabla interna de firmware irrecuperable | `Size == 0` o `OperationalStatus == No Media` persistente incluso tras reinicio PnP | **Diagnóstico: Daño físico de controlador/NAND.** No es reparable por comandos del SO (requiere laboratorio o herramientas MP de fábrica de alto riesgo). |
| **S.M.A.R.T. Crítico (SSD / HDD)** | Degradación severa de celdas NAND, sectores reasignados críticos o fallo mecánico | `HealthStatus == Unhealthy`, `Wear >= 95%`, `ReadErrorsTotal` / `WriteErrorsTotal` elevados o temperatura crítica | **Diagnóstico: Riesgo inminente de fallo de hardware.** Recomendar respaldo inmediato y reemplazo. |
| **Errores de E/S cíclicos / desconexiones súbitas** | Falla eléctrica, soldaduras fracturadas o controlador sobrecalentado | Desaparición del dispositivo durante lectura/escaneo o múltiples errores CRC/I/O | **Diagnóstico: Posible fallo físico o de puerto/cable.** Sugerir probar otro puerto USB directo a la placa madre y, si persiste, clasificar como hardware. |

---

## 2. Herramientas Nativas y Telemetría en Windows

Para máxima confiabilidad sin depender de programas propietarios de terceros:

1. **Enumeración y telemetría de discos:**
   - PowerShell Storage Module (`Get-Disk`, `Get-Partition`, `Get-Volume`, `Get-PhysicalDisk`, `Get-StorageReliabilityCounter`).
   - WMI/CIM (`Win32_DiskDrive`, `Win32_LogicalDisk`, `Win32_PnPEntity` para VID/PID).
   - Opcional avanzado: integración con `smartctl` (smartmontools, open-source) para lectura profunda de atributos S.M.A.R.T. en SSD/HDD internos y puentes USB compatibles.
2. **Reparación no destructiva:**
   - `attrib` (recuperación de archivos ocultos por virus).
   - `Repair-Volume` / `chkdsk` (reparación de estructura de archivos y sectores lógicos).
   - `diskpart` (`attributes disk clear readonly`, `online disk`, `assign`).
   - `Optimize-Volume -ReTrim` y `fsutil` (mantenimiento SSD).
3. **Reparación estructural (con confirmación explícita):**
   - `diskpart` (`clean`, `convert mbr/gpt`, `create partition primary`, `format fs=exfat|ntfs|fat32 quick`, `assign`).
   - Motor propio de prueba de integridad y capacidad real (escritura/lectura con checksum SHA-256/CRC32 por zonas para detectar memorias falsas y reparticionar al tamaño real).

---

## 3. Reglas de Seguridad Obligatorias

1. **Protección absoluta del disco del sistema operativo:** Ninguna acción destructiva puede ejecutarse sobre el disco que contiene `C:\` (`IsBoot == True` o `IsSystem == True`).
2. **Escalamiento progresivo:** Siempre intentar primero soluciones **no destructivas**. Si se requiere borrado/formateo (ej. RAW o limpieza de tabla), pedir confirmación explícita del usuario mostrando el nombre exacto, tamaño y número de disco.
3. **Verificación real (Antes vs. Después):** Toda reparación debe validarse midiendo el estado antes y después, incluyendo una prueba segura de escritura/lectura/verificación cuando la unidad sea escribible.
