# RibbonTV Obsidian — Alpha 3.3

## Actualización
1. Cierra RibbonTV y el mando de prueba independiente.
2. Conserva un respaldo de tu carpeta actual y extrae este ZIP sobre ella.
   No borres .venv, .git ni platform-tools.
3. Si aún no instalaste la dependencia:
   ` .\.venv\Scripts\python.exe -m pip install -r requirements-fastremote.txt `
4. Ejecuta ` .\.venv\Scripts\python.exe main.py `.

## Mando
- En Beta 2, seleccionar una TV consulta el servicio de Android, la biblioteca local y la presencia de los archivos de vinculación. Pulsa Usar FastRemote para iniciar la conexión por IPv4 privada. Reutiliza el certificado de la prueba,
  guardado en %LOCALAPPDATA%\RibbonTV\FastRemote-test\<IP>, no en el repositorio.
- Si la TV pide autorización, pulsa Vincular e introduce el código de 6 caracteres.
- En caso de pérdida de conexión pulsa Reconectar. El modo ADB de respaldo es explícito.
- Los dos paneles comparten un solo canal directo y no esperan las consultas de métricas.
- Usa flechas, Enter, Backspace, Home, + y - con foco en el mando. Las pulsaciones del ratón
  tienen repetición en flechas y volumen.
- Netflix, YouTube y Prime Video siguen siendo editables; su apertura usa ADB y puede tardar lo que
  demore la aplicación en arrancar.
- FastRemote informa del envío al canal, no del tiempo hasta que la pantalla cambia.
- El mando sigue ligado al dispositivo ADB seleccionado en esta versión; no se requiere ADB para
  las pulsaciones nativas, pero el resto del dashboard conserva su arquitectura.

## Validación
Pruebas: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
En TCL BeyondTV se verificaron 25 teclas por FastRemote y 26 por ADB. Entradas utiliza ADB, incluso durante una sesión nativa.
