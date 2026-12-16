# RibbonTV v0.9.0-alpha.7 — Obsidian Cinema

## Diseño
- Barra de ventana principal propia, con logotipo, minimizar, maximizar/restaurar, cerrar y arrastre. La esquina inferior derecha permite redimensionar. El mando flotante conserva su diseño independiente.
- Confirmaciones en español, con estilo de vidrio y cancelación por defecto. Los selectores de archivos y carpetas conservan la interfaz del sistema operativo.
- Barras de desplazamiento horizontales y verticales de todo RibbonTV: pulgar redondeado morado, pista discreta sin textura ni flechas. Incluye paneles, tablas, listas y cuadros de texto.

## Conexión
- Guarda endpoints IPv4 autorizados, nombres y modelos en la configuración local de Windows. Puedes conectar, renombrar, olvidar un registro desconectado y marcar una TV preferida. No se guardan credenciales nuevas.
- Al iniciar, selecciona la preferida o la última si está autorizada; si no hay dispositivos autorizados intenta conectar una sola vez a esa dirección guardada. No realiza reconexiones repetitivas.
- La búsqueda explícita combina mDNS y comprobación TCP del puerto 5555 (máximo dos subredes locales, hasta 508 direcciones). Los candidatos no necesariamente son TV ni ADB. No se conectan sin selección del usuario. El PC y la TV deben poder comunicarse por la red local, por Wi-Fi o Ethernet. IPv6, puertos dinámicos sin mDNS, redes aisladas y cambio de IP pueden impedir detectar la TV. La entrada manual se conserva.

## Optimizador
- Tres indicadores, perfiles de animación y diagnóstico existente; mantenimiento con botones reales y confirmaciones.
- Limpiar caché solicita a Android hasta 512 MiB adicionales de espacio disponible con su función de caché; compara el espacio antes y después. No usa pm clear, no desinstala aplicaciones y no borra cuentas. El espacio recuperado depende del firmware y del contenido elegible.
- Gestionar almacenamiento abre los ajustes de almacenamiento de la TV cuando el firmware admite esa actividad. No elimina archivos.
- Optimización dirige al perfil de animación. Se preserva la restauración verificada de los valores previos.

## Launchers
- Dos tarjetas grandes con ilustraciones y borde iluminado para el launcher activo. Los paquetes HOME adicionales detectados aparecen con información de estado, sin acción de cambio hasta que se valide su compatibilidad.
- Inventario y procedimiento de emergencia desplegables. Se mantienen las mismas protecciones de cambios entre Projectivy y Google.

## Capturas
- Vista previa grande con resolución, formato, tamaño, fecha y hora; galería de esta sesión, ampliación, copia, exportación PNG y selección de carpeta persistente.
- Eliminar de la galería retira únicamente la imagen en memoria. No borra PNG guardados. Se conservan hasta cuatro capturas en memoria y no hay capturas automáticas.

## Respaldos
- Historial de hasta 100 archivos RibbonTV*.json de la carpeta elegida, comparación por parámetro y detalles de diferencias.
- Solo se restauran las tres escalas de animación de un archivo validado de la misma identidad. No se restauran aplicaciones, datos ni el launcher; se conservan sus datos para diagnóstico.

## Pruebas
- 93 pruebas automatizadas correctas en Linux con capa de compatibilidad Qt5; en el entorno sin Qt, 76 correctas y 17 omitidas.
- Capturas de ejecución con datos simulados a 1480×900 y 1060×700. Los módulos revisados no presentan desplazamiento horizontal a 1060×700. El desplazamiento vertical responde al contenido.
- Motores core/fast_remote.py, core/native_remote.py, ui/fast_remote.py y ui/native_remote.py verificados idénticos a alpha.6.5.
- Falta verificar en Windows con PySide6 nativo y en la TCL real. Las imágenes de launcher son ilustrativas, el soporte de caché y de ajustes de almacenamiento depende de Android.

## Probar en Windows
Conserva la versión anterior y tus datos de configuración. Extrae el contenido del ZIP en la carpeta de RibbonTV, o en una copia de prueba con sus dependencias, y ejecuta desde PowerShell:

```powershell
.\.venv\Scripts\python.exe main.py
```
