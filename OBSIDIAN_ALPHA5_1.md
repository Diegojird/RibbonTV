# RibbonTV · Obsidian Alpha 5.1

Actualización visual de Alpha 5.

- Un solo fondo morado con el listón de satén original, extendido detrás del dashboard. Se eliminan las tiras recortadas del encabezado y la barra lateral.
- Paneles con degradados violetas translúcidos, indicadores redondeados, mejor contraste y jerarquía tipográfica.
- Navegación más ancha y etiqueta de respaldo dividida en dos líneas.
- El fondo se renderiza y se almacena en una imagen local, que solo vuelve a generarse si cambia el tamaño o la escala de pantalla. No es un fondo animado.
- Sin nuevas dependencias, consultas adicionales a la TV ni cambios al transporte FastRemote, ADB o el mando flotante.

## Instalación
Cierra la aplicación y extrae el ZIP sobre la carpeta RibbonTV conservando tu entorno virtual y configuración. En PowerShell de VS Code:

```powershell
.\.venv\Scripts\python.exe main.py
```

## Validación
75 pruebas: 62 aprobadas y 13 omitidas por ausencia de PySide6 en el entorno de construcción. Se verificó la compilación Python. La presentación final en Windows y la operación física con la TV se deben comprobar allí.
