# Investigación Técnica: Diagnóstico y Reparación de Memorias (USB, Pendrive, SD, SSD, HDD)

Este documento resume los mecanismos técnicos para diagnosticar y reparar unidades de almacenamiento en Windows, diferenciando claramente entre **fallas reparables por software** y **daños físicos de hardware**, así como su implementación exacta dentro de **Reparar-USB**.

---

## 1. Principio Fundamental: Software (Reparable) vs. Hardware (Irreparable)

Antes de ejecutar cualquier escritura o reparación sobre una memoria, el sistema determina si el fallo es **lógico** o **físico**. Ejecutar reparaciones intensivas sobre hardware moribundo acelera la pérdida definitiva de la unidad.

### A. Fallas Lógicas / Software (Reparables por la aplicación)

| Categoría | Síntomas típicos | Causa raíz | Estrategia implementada | Preserva datos |
| :--- | :--- | :--- | :--- | :--- |
| **1. Virus de accesos directos / archivos ocultos** | Carpetas reemplazadas por `.lnk`, archivos ocultos pero espacio ocupado | Malware que activa atributos `+h +s +r` y crea `autorun.inf` o scripts `.vbs`/`.lnk` | Limpiar atributos (`attrib -h -s -r /s /d`) y mover `.lnk`/scripts/`autorun.inf` a cuarentena local | Sí |
| **2. Errores del sistema de archivos** | "Hay un problema con esta unidad", archivos corruptos, desconexión insegura | Tablas FAT/MFT inconsistentes o clústeres huérfanos | `chkdsk X: /f /x` (y modo profundo `/r` cuando se solicita) | Sí |
| **3. Partición sin letra o volumen desmontado** | El disco aparece en Administrador de Discos pero no en el Explorador | Falta de letra de unidad o volumen offline | `Set-Disk -IsOffline $false` y `Add-PartitionAccessPath -AssignDriveLetter` (fallback `diskpart`) | Sí |
| **4. Protección contra escritura por software** | Error "El disco está protegido contra escritura" al guardar o formatear | Bandera `ReadOnly` a nivel de disco/volumen o política en Registro (`StorageDevicePolicies\WriteProtect = 1`) | Limpiar Registro `WriteProtect = 0` + `diskpart` (`attributes disk/volume clear readonly`) + verificación real de escritura | Sí |
| **5. Unidad en formato RAW / tabla de particiones corrupta** | Windows pide "Formatee el disco en la unidad X:" o marca sistema de archivos `RAW` | Sector de arranque (VBR) o tabla MBR/GPT dañada | Confirmación explícita + `diskpart clean`, inicialización MBR/GPT, partición primaria y formato (`exFAT`/`NTFS`/`FAT32`) | Opcional (respaldo previo si hay lectura) |
| **6. Espacio no asignado o particiones rotas** | Una USB de 64 GB solo muestra 2 GB o espacio sin asignar (ej. tras usarla como ISO booteable) | Tabla de particiones con layout de imagen híbrida o espacio no asignado | Respaldo rápido previo (Modo Rescate) + `diskpart clean` + partición primaria al 100% | Respaldo previo opcional |
| **7. Capacidad falsa (Fake USB / SD clonada)** | Reporta ej. 512 GB o 2 TB, pero los archivos se corrompen al llenar espacio | Firmware manipulado para reportar sectores inexistentes (sobrescritura circular) | Prueba controlada de escritura/lectura con `SHA-256` por bloques (`fake_capacity.py`) y reparticionado exacto a la **capacidad física real** | Respaldo previo opcional |
| **8. Degradación de rendimiento en SSD** | SSD lento en escritura, latencia alta | TRIM desactivado o bloques sin optimizar | `fsutil behavior set DisableDeleteNotify 0` y `Optimize-Volume -DriveLetter X -ReTrim` (nunca desfragmentar SSD) | Sí |
| **9. Fallo lógico de controlador USB en Windows** | Dispositivo con advertencia en Administrador de Dispositivos o puerto colgado | Estado inconsistente del stack USB PnP | Reinicio controlado del dispositivo PnP (`pnputil /restart-device`) | Sí |

---

### B. Fallas de Hardware (Detectar y Detener — NO Forzar Reparación)

| Síntoma verificado | Qué ocurre físicamente | Cómo lo confirma el agente | Acción del sistema |
| :--- | :--- | :--- | :--- |
| **Bloqueo Read-Only persistente tras limpiar flags** | Memoria NAND desgastada: el controlador agotó bloques de reserva y activó bloqueo permanente de solo lectura | Tras limpiar `WriteProtect` y `diskpart clear readonly`, el disco permanece `IsReadOnly == True` o rechaza escritura | **Daño físico confirmado (desgaste NAND).** Bloquea reparaciones destructivas y sugiere copiar datos en solo lectura y reemplazar la unidad. |
| **Capacidad `0 bytes` o estado `Sin medios (No Media)` persistente** | Fallo del chip controlador, pérdida de comunicación con la NAND o firmware irrecuperable | `size_bytes == 0` o `OperationalStatus == No Media` | **Daño físico probable de controlador/NAND.** Solo permite reinicio no invasivo de PnP; bloquea cualquier formateo. |
| **S.M.A.R.T. Crítico (SSD / HDD)** | Degradación severa de celdas NAND, sectores reasignados críticos o fallo mecánico | `HealthStatus == Unhealthy` o `Wear >= 95%` con errores de lectura/escritura | **Riesgo inminente de fallo de hardware.** Alerta crítica para respaldar inmediatamente y reemplazar la unidad. |
| **Errores de E/S cíclicos / desconexiones súbitas** | Falla eléctrica, soldaduras fracturadas o controlador sobrecalentado | Fallos de escritura/verificación SHA-256 o pérdida del dispositivo | Sugiere probar puerto directo a la placa madre y reclasifica como fallo de hardware si persiste. |

---

## 2. Herramientas Nativas y Telemetría Utilizadas en Windows

1. **Detección y telemetría (`src/reparar_usb/infrastructure/drive_detector.py`):**
   - PowerShell Storage (`Get-Disk`, `Get-Partition`, `Get-Volume`, `Get-PhysicalDisk`, `Get-StorageReliabilityCounter`).
   - CIM/WMI (`Win32_DiskDrive` para `PNPDeviceID`, extracción de `VID/PID` y estado PnP).
   - Registro de Windows (`HKLM\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies\WriteProtect`) y `fsutil behavior query DisableDeleteNotify`.
   - Sonda segura de lectura/escritura y detección de patrones de virus de accesos directos.
2. **Motores de reparación (`src/reparar_usb/infrastructure/repair_engines.py`):**
   - `attrib`, `chkdsk`, `diskpart`, `fsutil`, `Optimize-Volume`, `Set-Disk`, `Add-PartitionAccessPath`, `pnputil`.
3. **Integridad de capacidad y rescate (`fake_capacity.py` y `backup_service.py`):**
   - Verificación determinista por bloques con hash `SHA-256` y medición de velocidades MB/s.
   - Respaldo rápido selectivo en `data/respaldos/` excluyendo archivos sospechosos (`autorun.inf`).

---

## 3. Reglas de Seguridad Obligatorias (`safety.py`)

1. **Escudo Anti-Accidentes:** Ninguna acción destructiva o moderada puede ejecutarse sobre el disco del sistema operativo (`IsBoot == True`, `IsSystem == True` o letra `C:`).
2. **Confirmación explícita:** Toda operación destructiva exige confirmación del usuario mostrando el nombre, número de disco y capacidad exacta, ofreciendo respaldo previo cuando hay archivos legibles.
3. **Lista blanca de comandos:** Todo comando obtenido desde internet para entrenamiento del agente pasa por `SafetyGuard.validate_safe_command_string()` antes de almacenarse.
4. **Verificación Antes vs. Después:** Toda reparación se valida midiendo el estado antes y después, incluyendo verificación SHA-256 de lectura/escritura cuando la memoria es escribible.
