# RibbonTV v0.9.0-alpha.7.6 — Recuperación FastRemote / Obsidian Cinema

La prueba física de la 7.5 reveló un caso diferente al inicialmente simulado: la red regresaba y se recuperaban las métricas ADB, pero el indicador de FastRemote seguía verde sin que la TV respondiera. Cambiar a ADB funcionaba; regresar a FastRemote no.

- FastRemote inicia ahora el supervisor de conexión de androidtvremote2 mediante `keep_reconnecting()` después del establecimiento de la sesión autenticada. El ejemplo oficial del proyecto utiliza ese método para activar la supervisión; la mera inscripción al callback no lo arrancaba en RibbonTV.
- Se conserva el reintento de la 7.5 como respaldo. Si se crea una sesión nueva, se cancela el supervisor anterior y se descarta la conexión antigua. Los callbacks de sesiones obsoletas se ignoran. No se reenvían teclas ni texto.
- Una lectura de métricas ADB fallida seguida de una lectura correcta permite detectar el caso de sesión nativa aparentemente verde: se renueva una sola vez si la TV seleccionada y la generación de la conexión nativa siguen siendo las mismas. Si FastRemote ya recuperó su disponibilidad, no se renueva por esta señal. No se cambia de transporte automáticamente.
- Al cambiar voluntariamente a ADB se cierra la sesión nativa; al regresar a FastRemote se crea una conexión nueva con las credenciales existentes, en vez de reutilizar la sesión potencialmente bloqueada.
- El botón Reconectar FastRemote queda disponible en Conexión también cuando su indicador está verde. Sin cambios en los otros apartados, la comunicación ADB ni el diseño aprobado.
- Pruebas: 102 correctas (77 sin Qt, 25 omitidas en ejecución sin Qt). Incluye una nueva prueba del supervisor de la biblioteca y una integración que reproduce una sesión verde cuyos comandos se pierden sin excepción, recuperación por métricas ADB, reconexión explícita y cambio de modo. Las pruebas son simuladas en Linux, con compatibilidad Qt5; no sustituyen la validación con Windows, PySide6 nativo y la TV real. El paquete exacto de terceros no estuvo instalado en este entorno.

Referencia para verificar la API: https://github.com/tronikos/androidtvremote2/blob/main/src/demo.py

Prueba: cierra la 7.5 y abre esta versión. En FastRemote comprueba un par de teclas antes de desconectar la TV de la red. Restablece la red pasados 30 segundos; espera a que reaparezcan las métricas y hasta dos minutos adicionales. Comprueba el indicador y el mando. Si no responde, usa el botón **Reconectar FastRemote** en Conexión, sin cambiar a ADB, y reporta el mensaje que aparece y si vuelve a funcionar. No es necesario volver a vincular salvo que realmente se solicite autorización.
