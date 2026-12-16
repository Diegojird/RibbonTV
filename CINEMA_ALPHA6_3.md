# RibbonTV · Obsidian Cinema — alpha 6.3

Base: alpha 6.2. Siete cambios acordados en la revisión de las capturas.

1. **Entradas:** el botón envía una vez el evento Android TV_INPUT mediante ADB dirigido a la televisión seleccionada, en lugar del canal nativo de FastRemote. Android documenta KEYCODE_TV_INPUT (178) como tecla de selección de entradas. Se informa de que se envió la tecla, NO de que se abrió el selector: el firmware puede ignorar el evento. No se elige ningún HDMI concreto automáticamente. Si la TCL sigue ignorando el evento, será necesario identificar el código o mecanismo de su mando físico. Referencia: https://developer.android.com/reference/android/view/KeyEvent#KEYCODE_TV_INPUT
2. **Mando separado:** silueta vectorial decorativa del control y botones de vidrio compactos para mostrar y volver a acoplar.
3. **Conexión:** tarjeta de la televisión, IP/modelo/estado, dispositivos autorizados, detección mDNS, conexión manual, FastRemote/ADB, vinculación y reconexión en tarjetas adaptables. mDNS no reemplaza la conexión manual en televisiones que no anuncian ADB. Actualizar métricas también funciona desde Conexión. Se bloquean cambios de objetivo mientras se procesa una operación del mando o se utiliza su teclado.
4. **Menú Control remoto:** abre directamente el mando flotante único sin cambiar la sección visible; su control integrado se conserva en Inicio. Las operaciones ADB del mando siguen protegidas contra concurrencia con otros módulos: si hay un módulo abierto, vuelve a Inicio/Conexión antes de enviar el selector o un acceso directo que use ADB. El control nativo sigue utilizando FastRemote.
5. **Aplicaciones:** mosaicos compactos, pictogramas de categorías, nombres legibles de paquetes reconocidos (el identificador real siempre se conserva), filtros existentes, panel de selección y acciones, estado e instrucciones de seguridad. Los pictogramas son propios, no iconos oficiales extraídos de APK. No cambia el inventario ni las reglas de protección/desinstalación.
6. **Launchers:** tarjetas compactas con estado activo, inventario HOME íntegro, código de emergencia copiable y advertencias de seguridad. No cambia el procedimiento de cambio ni de recuperación.
7. **Respaldo:** acciones agrupadas, datos actuales e importados en campos comparables, resumen de identidad, información completa y diferencias desplegables, advertencias de alcance y privacidad. Solo se restauran las animaciones tras confirmar la identidad; no es un respaldo completo de Android.

## Instalación
Cerrar RibbonTV; conservar una copia de alpha 6.2 y descomprimir los archivos encima de la carpeta del proyecto. Mantener el entorno virtual y preferencias. Ejecutar en PowerShell desde la carpeta:

```powershell
.\.venv\Scripts\python.exe main.py
```

## Verificación
- Pruebas estándar: 82 detectadas, 67 pasaron, 15 omitidas al no estar instalado PySide6.
- Pruebas de integración: las 82 pasaron en Linux usando una capa temporal de compatibilidad PyQt5 (no incluida en el programa). Incluye el nuevo acceso directo, sesión compartida, envío de TV_INPUT por ADB sin modificar FastRemote, protecciones de paquetes, identidad de respaldo y modelo de launcher.
- Se renderizaron cinco vistas del programa a 1460×880 y 1060×700 con datos simulados; en ventanas pequeñas se puede desplazar verticalmente.
- Pendiente: validación de PySide6 en Windows, respuesta real del selector de entradas de la TCL y latencia real. No se modificó el núcleo de FastRemote ni los procedimientos centrales de ADB, launchers y respaldo.
