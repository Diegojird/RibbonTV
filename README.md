# RibbonTV · Beta 2

Aplicación para Windows x64 que permite consultar y controlar dispositivos Android TV y Google TV desde una red local.

## Usar la beta

Extrae el paquete completo y ejecuta `RibbonTV.exe`. Consulta la [guía de inicio](LEEME-BETA2-WINDOWS.txt) para configurar la conexión y revisar las limitaciones.

## Novedades de v0.9.0-beta.2

- Diagnóstico por dispositivo de métricas, aplicaciones, mando ADB y FastRemote.
- Detección de capturas disponibles, vacías o con indicios de protección en cada intento.
- Simulación de navegación sin ejecutar comandos en la televisión.
- Historial local de verificaciones físicas independiente por transporte. Un diagnóstico compatible no concede permisos de modificación.
- Gestión de aplicaciones por acción, cambio guiado entre Google y Projectivy con respaldo del estado de inicio, mantenimiento y restauración de las tres escalas de animación.
- Las ventanas consultan permisos de shell, restricciones, servicios y la identidad del usuario 0 en cada diagnóstico. Los cambios requieren confirmación y una nueva comprobación. Los comandos disponibles por sí solos nunca autorizan escrituras.

## Alcance de la validación

En TCL BeyondTV con Android 11 se probaron la detención, desactivación y activación de PrendeTV, las animaciones y su restauración desde JSON, y el recorrido Projectivy → Google → Projectivy. El firmware puede dar prioridad a Google aunque el rol HOME figure asignado a Projectivy. Solo se devuelve Google al estado desactivado si así constaba en el respaldo local, con confirmación y tras verificar Projectivy. La desinstalación y limpieza de caché no se probaron físicamente.

FastRemote tuvo respuesta en 25 de 26 teclas. Entradas se envía por ADB. Los registros locales de verificación están ligados a la identidad y firmware, y no se distribuyen en el ZIP.

Los perfiles Sony BRAVIA, Xiaomi Mi Box y NVIDIA SHIELD son datos sintéticos de pruebas. No certifican esos modelos. La gestión se limita a Android 10 o posterior con un único usuario y respuestas reconocibles. El firmware puede denegar acciones concretas. La restauración desde JSON no reinstala aplicaciones ni cambia el inicio.

## Compilar en Windows

Ejecuta `Construir-RibbonTV.cmd` con Python de 64 bits e Internet. Se ha probado la compilación con Python 3.14 en Windows 11. El proceso instala las dependencias, prepara Platform-Tools, construye el ejecutable, comprueba su arranque sin conexión y genera el ZIP y su SHA-256 en `dist`.

## Pruebas

En un entorno con las dependencias de `requirements-windows-build.txt` y pytest, ejecuta `python -m pytest -q`. El ejecutable admite `--smoke-test` para comprobar el arranque sin detectar dispositivos.

El código de RibbonTV se distribuye bajo la [licencia MIT](LICENSE). Los componentes externos mantienen sus propias licencias.
