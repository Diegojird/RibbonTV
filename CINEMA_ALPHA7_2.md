# RibbonTV v0.9.0-alpha.7.2 — Obsidian Cinema

- Capturas: vista previa adaptable que ocupa aproximadamente el 70 % del área de dos columnas, mantiene la proporción del archivo original y utiliza casi todo el ancho del panel. El PNG original no se altera. La galería se coloca debajo de la imagen; acciones, información y carpeta de destino quedan a la derecha. Al estrechar la ventana, la vista sigue adaptándose y el desplazamiento vertical/horizontal de la galería se activa cuando corresponde.
- Ventana: el tirador inferior derecho ya no reserva una fila de ancho completo. La barra lateral llega hasta el margen inferior con esquina redondeada, sin la franja rectangular que cortaba el fondo. Se mantiene el tirador funcional.
- Pruebas: 96 correctas en el entorno Linux con capa Qt5 (76 pruebas sin Qt correctas, 20 omitidas). Verificado visualmente a 1480×900, 1480×820 y 1060×700. En la simulación a 1480×900, el contenido de la imagen mide aproximadamente 796×448 píxeles y la página no precisa desplazamiento. En tamaños menores se mantiene el desplazamiento vertical. Sin cambios al motor FastRemote, teclado o protocolo ADB.
- Pendiente validar en Windows con PySide6 nativo y TV TCL real.

Cierra la versión anterior antes de extraer y prueba desde PowerShell:

```powershell
.\.venv\Scripts\python.exe main.py
```
