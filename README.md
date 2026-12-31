# Reparar-USB — Suite Inteligente de Diagnóstico y Reparación de Memorias

Aplicación de escritorio para Windows diseñada para diagnosticar, reparar y monitorear memorias de almacenamiento (**USB, Pendrive, tarjetas SD/MicroSD, SSD NVMe/SATA y discos externos**), incorporando un **agente inteligente con autoaprendizaje local** y comparativa visual de **Antes y Después**.

## Objetivos del Proyecto

1. **Cobertura integral de fallas lógicas y de software:** Resolver problemas de sistema de archivos, particiones RAW, protección contra escritura por software, virus de accesos directos, capacidad falsa (memorias clonadas), optimización TRIM/SSD y errores de montaje.
2. **Detección estricta de daño de hardware:** Identificar cuándo una memoria tiene fallo físico real (NAND agotada con bloqueo permanente de controlador, fallo de controlador `0 bytes / No Media`, S.M.A.R.T. crítico) para evitar daños mayores y alertar claramente al usuario.
3. **Agente de diagnóstico con autoentrenamiento:** Un agente local que analiza síntomas, selecciona el plan de reparación más seguro, valida los resultados reales (Antes vs. Después) y aprende de cada caso para mejorar sus decisiones futuras.
4. **Interfaz limpia, amigable y segura:** Panel en tiempo real del estado de las memorias conectadas, bloqueo de seguridad para el disco del sistema operativo y una sola carpeta ejecutable lista para iniciar con doble clic.

## Documentación

- [Investigación Técnica de Reparación de Memorias](docs/01_investigacion_reparacion.md)
- [Arquitectura del Sistema y Diseño del Agente](docs/02_arquitectura_y_agente.md)

## Estado del Proyecto

- [x] Fase 1: Investigación técnica y diseño de arquitectura
- [ ] Fase 2: Motor de diagnóstico y reparación Windows
- [ ] Fase 3: Agente inteligente con autoaprendizaje local (SQLite)
- [ ] Fase 4: Interfaz gráfica limpia (Estado en vivo + Antes/Después)
- [ ] Fase 5: Empaquetado en carpeta ejecutable única (doble clic) y pruebas
