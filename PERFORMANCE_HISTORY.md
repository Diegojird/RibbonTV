# RibbonTV Obsidian — Alpha 4

## Novedades
- Historial de CPU, memoria RAM y almacenamiento /data en Inicio.
- Vista de último minuto o últimos cinco minutos, sobre una escala fija de 0 a 100%.
- Las tres series utilizan los mismos porcentajes que sus tarjetas.
- Se usa la lectura ADB de Inicio que ya existe: una solicitud cada 3 segundos
  cuando el programa y la TV están disponibles. No se cambia FastRemote.
- La primera muestra de CPU necesita una segunda lectura. Las pausas, errores
  y las lecturas separadas por más de 7.5 segundos dejan huecos en las curvas.
- El historial se conserva en memoria durante la sesión; cambia de TV o cierra
  RibbonTV para reiniciarlo. No se exportan ni almacenan métricas en disco.
- El contenido de Inicio puede desplazarse en pantallas pequeñas y el mando
  permanece visible o flotante.

## Actualización
Cierra RibbonTV, guarda un respaldo y extrae el ZIP sobre tu carpeta actual.
No borres .venv, .git ni platform-tools. No requiere nuevas dependencias.

Ejecuta `.\.venv\Scripts\python.exe main.py`. Espera unas lecturas y cambia el
intervalo del gráfico para verificar el comportamiento.

Pruebas: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
El modelo de historial fue probado sin Qt; las pruebas de interfaz y el
renderizado real requieren PySide6.
