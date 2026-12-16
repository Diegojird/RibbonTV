# RibbonTV — Alpha 3.4

Se añade un control remoto flotante a Obsidian sin cambiar el motor FastRemote
ni duplicar la conexión con Android TV.

## Actualizar
1. Cierra la versión anterior, conserva un respaldo de ella y extrae este ZIP
   sobre la carpeta actual. No elimines .venv, .git o platform-tools.
2. Inicia el programa con `.\.venv\Scripts\python.exe main.py`.
3. En Inicio o en la página de Control remoto pulsa **Separar ↗**.

## Uso
- La ventana es independiente del dashboard: puedes minimizar la ventana
  principal y seguir controlando la TV.
- **Siempre visible** viene activado al inicio y puede desactivarse. La
  preferencia, posición y tamaño de la ventana se guardan localmente.
- **Volver al panel** reancla el mismo mando y restaura la ventana principal.
  Cerrar el mando con X también lo devuelve al panel.
- Usa las flechas, Enter, Backspace, Home y +/- con el foco dentro del mando.
- Los tres accesos editables siguen usando ADB; por seguridad, se reservan
  las operaciones ADB a un módulo por vez. Las teclas FastRemote no dependen
  de esas operaciones. Las métricas no se consultan mientras Inicio está minimizado.
- No se inicia un segundo proceso ni una segunda sesión con la TV. Al cerrar
  RibbonTV, se cierra el mando flotante y su conexión.
- No se vuelve a vincular si el certificado anterior sigue autorizado.

## Validación
Ejecuta `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
Las pruebas Qt de ventana flotante requieren PySide6 en el equipo donde se ejecutan.
