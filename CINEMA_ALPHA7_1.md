# RibbonTV v0.9.0-alpha.7.1 — Obsidian Cinema

## Cambios
- Ventana principal sin marco nativo, con una sola barra propia: esquinas redondeadas, logotipo, nombre RibbonTV y controles vectoriales de minimizar, maximizar/restaurar y cerrar. La versión se conserva en el pie. La ventana conserva arrastre, doble clic y redimensionamiento por la esquina. Si ves otra barra de una ventana distinta detrás, cierra la instancia anterior de RibbonTV antes de iniciar esta versión.
- Teclado de escritura y pad numérico rediseñados con esquinas realmente transparentes, vidrio de tonos malva, campo de texto de vidrio y teclas táctiles; el pad numérico tiene botones circulares. Ambos tienen cierre y pin de «Siempre visible».
- Las dos ventanas son independientes y no modales. Se pueden arrastrar desde su encabezado, alternar, abrir a la vez y mantener visibles al navegar por los módulos o separar/acoplar el mando. Volver a abrir un teclado existente lo trae al frente en lugar de duplicarlo. El texto en composición se conserva mientras siga abierto, y no se guarda en disco.
- Para evitar enviar a otro dispositivo por accidente, se mantiene fija la TV y el modo de transporte mientras haya un teclado abierto. Los envíos incompatibles durante una operación quedan bloqueados; en ADB se mantiene la protección cuando un módulo está abierto, por lo que puede ser necesario volver a Inicio para enviar. FastRemote sigue siendo independiente de la lectura de métricas. Cerrar RibbonTV retira los teclados abiertos cuando no hay un envío en curso.
- Nuevo desplazamiento global propio: hilo rosa-lavanda de vidrio líquido con una sola esfera desplazable, combinación B (Gota) con color de C (Luz). Se dibuja vectorialmente, sin pista rectangular ni flechas, y funciona horizontal y verticalmente en los controles QScrollBar de RibbonTV. Clic en la línea, arrastre de la esfera, rueda y navegación estándar de teclado. El círculo indica la posición relativa del contenido, no su longitud visible. Los diálogos de archivos nativos del sistema operativo conservan su diseño.
- No se modifica el fondo ni el motor de FastRemote.

## Pruebas
95 pruebas automatizadas superadas con la capa de compatibilidad Qt5 en Linux (76 pruebas correctas sin Qt y 19 omitidas). Se revisaron capturas reales de la ejecución simulada y las interacciones de las barras horizontal/vertical, los dos teclados no modales, el cierre protegido, la conservación del texto y la navegación.
Los cuatro archivos del motor FastRemote/NativeRemote son idénticos a alpha.7.
Pendiente comprobar la composición de ventanas transparentes y el protocolo real en Windows con PySide6 nativo y la televisión TCL del usuario.

## Inicio
Cierra cualquier instancia anterior, conserva el respaldo de alpha.7 y extrae el ZIP sobre una copia de tu carpeta RibbonTV con su entorno virtual y dependencias instalados.

```powershell
.\.venv\Scripts\python.exe main.py
```
