# RibbonTV v0.9.0-alpha.6 · Obsidian Cinema

Concepto elegido: C · Obsidian Cinema. Se conserva el inicio de Alpha 5.2, fondo satinado original y superficies de vidrio. Se modernizan las seis páginas con el mismo sistema visual y controles Qt nativos.

- **Mando:** cruceta circular de cinco botones con zonas de clic separadas. Misma gestión de señales al pulsar, repetición, teclas de acceso rápido y FastRemote. Cambio en Inicio, módulo y mando flotante. Netflix, YouTube y Prime Video siguen siendo editables y están en pirámide.
- **Aplicaciones:** mosaicos por inventario real, nombres reconocibles para algunos paquetes, monogramas locales sin descargar APK, estados y selector de tabla/mosaicos. Se mantienen filtros, selección, protección de sistema y confirmaciones.
- **Optimizador:** tres diales de lectura de las escalas de Android, diagnóstico, selector de perfil y restauración verificada. No se implementan limpiadores de caché ni cambios de procesos nuevos.
- **Launchers:** tarjetas para Projectivy y Google Android TV, con ilustraciones de referencia y estados consultados; acciones y recuperación de emergencia ya existentes.
- **Capturas:** vista previa y hasta cuatro capturas de la sesión, sujetas al límite de tamaño existente; selección, copia y exportación de PNG real. No se almacena historial permanente ni se simula contenido de la TV.
- **Respaldo:** dos flujos separados, diagnóstico/exportación e importación/restauración de animaciones; identidad, confirmaciones y comparación de inventarios preservadas. No es una copia completa de Android.

## Instalación

Cierra RibbonTV, extrae la versión sobre la carpeta del programa conservando .venv, platform-tools y la configuración, y ejecuta:

```powershell
.\.venv\Scripts\python.exe main.py
```

## Validación

- Compilación Python y archivo ZIP comprobados.
- Suite de 76 pruebas: 62 aprobadas, 14 omitidas por ausencia de PySide6 en el entorno de construcción.
- Prueba complementaria sin TV: las siete pantallas se construyeron y renderizaron usando un adaptador temporal PyQt5/Qt 5 (no incluido ni necesario para RibbonTV); se verificó selección y protección de aplicaciones, cambio de vista y señal de una tecla circular.
- Pendiente: ejecución real con PySide6 y Windows, pares Bluetooth/red, ADB y FastRemote en la TCL. La apariencia es una adaptación del concepto aprobado, no una reproducción píxel a píxel.
