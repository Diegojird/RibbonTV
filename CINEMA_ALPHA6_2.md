# RibbonTV · Obsidian Cinema — v0.9.0-alpha.6.2

Actualización estética del control remoto (base alpha.6.1).

- Navegación y multimedia: seis iconos vectoriales originales, con texto alternativo y tooltip. Mismas acciones de Android, sin emoji.
- Indicador pequeño de conexión: verde en FastRemote listo o ADB autorizado seleccionado; rojo cuando no está listo. Los detalles del transporte permanecen en Conexión.
- "Usar ADB" / "Usar FastRemote", reconexión y vinculación disponibles en Conexión. Las opciones necesarias para recuperar FastRemote también aparecen en el mando cuando no está listo.
- Tres accesos directos editables en pirámide. El lápiz circular abre el editor, sin encabezado adicional.
- Avisos de acciones importantes y errores temporales, sin fila permanente. No se interrumpe la navegación con avisos por cada tecla. El resultado de entrada de texto y números vuelve a su estado normal al pasar unos segundos.
- El mando flotante tiene esquinas redondeadas y no tiene barra de título ni herramientas visibles. Arrastra desde el punto de conexión o un espacio libre. Clic derecho para activar/desactivar Siempre visible, volver al panel, minimizar o cerrar (acoplar). Esc o Alt+F4 también permiten acoplarlo cuando no hay una operación en curso. El dashboard conserva Mostrar mando y Volver a acoplar. El mando no crea otra sesión FastRemote ni otro proceso.
- Se mantienen teclado, números, las acciones de Android, la paleta Obsidian y los demás módulos. El núcleo de FastRemote y ADB de alpha.6.1 no cambia.

## Instalar
Cerrar RibbonTV, conservar una copia de la carpeta anterior y descomprimir encima de la carpeta del proyecto (reemplazar los archivos). Desde la terminal de VS Code de RibbonTV:
```powershell
.\.venv\Scripts\python.exe main.py
```
El entorno virtual, los certificados y las preferencias locales existentes deben conservarse.

## Verificación
- 82 tests ejecutados con éxito en Linux mediante un puente temporal de PyQt5 para las interfaces Qt; el puente NO está incluido en el producto. Se verificaron los módulos principales, el controlador compartido, la nueva ventana sin marco, avisos, conmutación de transporte, accesos, teclado y números.
- Python estándar: 82 tests encontrados, 67 pasaron, 15 omitidos por falta de PySide6.
- Capturas de prueba offscreen con TV simulada para comprobar la composición y el mando.
- Pendiente: comprobar el renderizado, el arrastre, el menú de clic derecho y la latencia real en Windows/PySide6 y en la TCL del usuario. El aspecto del vidrio es una aproximación pintada, no refracción del escritorio.
