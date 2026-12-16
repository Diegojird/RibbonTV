# RibbonTV · Obsidian Alpha 5.2 (Liquid Glass)

Revisión visual de Alpha 5.1.

- Regresa la paleta original: grafito oscuro, rosa viejo, lavanda y cobre. Los indicadores conservan sus acentos de CPU, RAM y almacenamiento.
- Se conserva exactamente el encuadre, ángulo y opacidad del listón de Alpha 5.1, pero se elimina el tinte morado sobre el PNG original.
- Los paneles principales, el mando acoplado y flotante, la cápsula de conexión y la barra inferior incorporan una superficie de vidrio con reflejos en los bordes. Los botones conservan su funcionamiento y reciben un acabado satinado.
- GlassFrame dibuja una versión suavizada del fondo de RibbonTV, una capa oscura translúcida y dos bordes de luz. El fondo y su versión suavizada se almacenan en caché y se recalculan al redimensionar o cambiar la escala. El mando flotante emplea un fondo oscuro local.
- Es una interpretación visual ligera del vidrio líquido, no refracción óptica real ni una reproducción del sistema gráfico de un teléfono.
- No requiere dependencias nuevas ni cambia FastRemote, ADB, el descubrimiento, los accesos directos o la frecuencia de métricas.

## Instalación
Cierra RibbonTV, extrae el ZIP sobre la carpeta del programa y conserva la carpeta .venv y tu configuración. En la terminal PowerShell de VS Code:

```powershell
.\.venv\Scripts\python.exe main.py
```

## Validación
62 pruebas aprobadas, 13 omitidas (requieren PySide6). Compilación Python e integridad del ZIP verificadas. La apariencia de Qt y la conexión física se deben comprobar en Windows.
