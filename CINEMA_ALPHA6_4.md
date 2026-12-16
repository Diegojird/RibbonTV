# RibbonTV v0.9.0-alpha.6.4 — Obsidian Cinema

## Aplicaciones
- Tipografía Segoe UI Variable Text / Segoe UI Variable cuando está disponible; Segoe UI o DejaVu Sans como alternativas.
- Buscador, filtro y botones con acabado de vidrio, iconos vectoriales y barras de desplazamiento más finas. Detalle con icono, nombre, estado, permisos y datos técnicos agrupados.
- Las aplicaciones de usuario no protegidas admiten detener, desactivar, activar y desinstalar según su estado.
- Netflix (`com.netflix.ninja`), YouTube (`com.google.android.youtube.tv`) y Prime Video (`com.amazon.amazonvideo.livingroom`) del sistema admiten detener, activar y desactivar, previa confirmación. No se permite su desinstalación.
- Componentes protegidos, launchers, Moonlight y otros paquetes de sistema continúan en solo lectura. Antes de cada modificación se consulta el inventario actual y se comprueba que la selección y sus permisos no hayan cambiado. Tras activar, desactivar o desinstalar, se comprueba el resultado en el inventario. Detener informa del resultado del comando, no garantiza que la app no se reinicie.
- Si el firmware rechaza una consulta o una operación ADB, se muestra el error; no se anula la protección ni se cambia el método de control remoto.

## Verificación
- 88 pruebas en el entorno Qt de compatibilidad (Linux, PyQt5); 72 pruebas de Python ejecutadas y 16 omitidas sin Qt.
- Vistas comprobadas con inventario simulado en ventanas de 1460 × 880 y 1060 × 700. El detalle se ubica debajo de la cuadrícula en ventanas estrechas.
- Falta verificar la versión nativa de PySide6 en Windows y las operaciones reales en la TCL. Realizar una prueba reversible con una aplicación multimedia, sin modificar componentes esenciales.

## Inicio en Windows
Desde la carpeta del proyecto, con el entorno virtual instalado:

```powershell
.\.venv\Scripts\python.exe main.py
```
