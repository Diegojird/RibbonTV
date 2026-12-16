# RibbonTV v0.9.0-alpha.6.5 — Obsidian Cinema

## Optimizador
- Tres indicadores circulares completos de vidrio, pintados con vectores y con iconos de ventana, transición y duración. Usan la escala real leída de Android; el arco representa 0–2× y se satura al superar ese intervalo. Una escala sin valor explícito se muestra como tal.
- Perfil de animación y diagnóstico en tarjetas contiguas que se apilan en anchuras reducidas. Selector de vidrio, botón de aplicación y restauración en ámbar.
- Barras de RAM disponible y swap libre, con valores numéricos. Respaldo local, valores guardados e identificación en filas con indicadores de estado.
- Los indicadores se limpian al refrescar o cuando falla la consulta, para no mostrar datos antiguos como vigentes.
- Se conserva el fondo, la navegación, las confirmaciones y el flujo original de respaldo, escritura y verificación. No se cambia FastRemote ni ADB.
- Las opciones «Limpiar caché de aplicaciones» y «Liberar almacenamiento» son informativas y se muestran como Pendiente. No envían comandos. No se agregan limpiadores ni modificaciones de paquetes.

## Verificación
- 89 pruebas automatizadas correctas en Linux con una capa de compatibilidad Qt5; 72 pruebas sin Qt ejecutadas correctamente, 17 omitidas.
- Se revisaron capturas de ejecución con datos simulados a 1480×900, 1300×800 y 1060×700, además del apilado en anchuras menores. La vista no requiere desplazamiento a 1480×900.
- Falta verificar en PySide6 nativo en Windows y en la TCL real.

## Inicio en Windows

Desde la carpeta del proyecto, con las dependencias instaladas:

```powershell
.\.venv\Scripts\python.exe main.py
```
