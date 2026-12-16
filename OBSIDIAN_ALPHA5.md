# RibbonTV Obsidian — Alpha 5

Reconstrucción del dashboard de escritorio tomando como objetivo el diseño Obsidian
aprobado del proyecto Ribbon. No se reemplazó el funcionamiento del control.

## Cambios
- Arte de listón satinado en la cabecera y la barra lateral, con insignia Ribbon.
- Tarjeta central con ilustración de televisión, modelo/Android, launcher,
  paquetes instalados y desactivados (usuario Android 0).
- CPU, RAM y almacenamiento en tarjetas horizontales con porcentajes reales.
- Rendimiento y escalas de animación del sistema en paneles vecinos; si el espacio
  es estrecho, los paneles pueden apilarse o desplazarse.
- Acciones rápidas en tarjetas de icono grande, incluidas conexión y control remoto.
- Estado ADB, tamaño de pantalla informado por Android y hora de la última métrica.
- Paleta Obsidian de rosa coral, cobre, lavanda y negros cálidos.
- La información adicional es una lectura ADB única y cancelable cada 60 segundos
  como máximo, además de actualizaciones manuales o al retornar de un módulo.
  Si no está disponible, se muestra un guion en lugar de un valor inventado.
- FastRemote, la ventana flotante, accesos editables y operaciones anteriores se mantienen.

La ventana conserva la barra de título nativa de Windows. No se simulan botones de
notificaciones, voz o alimentación. El mando circular y la pantalla de ajustes
corresponden a la siguiente etapa.

## Instalación
Cierra RibbonTV y haz respaldo de la carpeta actual. Extrae el ZIP sobre ella
conservando .venv, .git y platform-tools. Ejecuta:
` .\.venv\Scripts\python.exe main.py `
No necesita una dependencia nueva.

## Verificación
Espera una primera lectura de métricas y después la tarjeta de información de la TV.
Prueba las acciones rápidas, FastRemote y el mando flotante. Las pruebas de interfaz
necesitan PySide6 instalado; el motor y el procesamiento del resumen se probaron
por separado.

## Arte nuevo
Se generó con ImageGen integrado, no con una API de pago ni un recurso de terceros:
- `assets/obsidian-tv.png`: televisión realista de marco grafito con paisaje
  original de montañas al atardecer rosa, melocotón y violeta, sobre transparencia.
  Prompt: "Use case: product-mockup. Asset type: small product image for RibbonTV Obsidian desktop dashboard. Generate a photorealistic front-view smart television, landscape 16:9 black display with slim graphite bezel, two small angled feet, displaying an original dramatic mountain landscape at pink-purple sunset with peach light on the horizon. Subtle peach and lavender reflections on the thin edges, premium dark tech aesthetic. Isolated entire television including feet, centered, tightly framed, no cast shadow outside the object, transparent background. No text, logos, labels, controls, or watermark. It will be displayed at roughly 220 x 140 pixels, so maintain an easily recognizable television silhouette and clean edges."
- `assets/obsidian-ribbon.png`: listón satinado metálico horizontal en una curva S,
  con rosas, lavandas y melocotones, destinado a la cabecera y barra lateral.
  Prompt: "Use case: stylized-concept. Asset type: decorative ribbon art for RibbonTV Obsidian desktop software dashboard. A single long, elegant continuous silk-satin ribbon sweeping left to right in a wide flowing S-wave, with a couple of graceful twists revealing both sides. Extremely refined 3D metallic satin finish, fine silky anisotropic texture, softly luminous thin edges. Gradient from champagne peach through dusty rose and purple-lavender to coral peach. Horizontal panoramic composition, ribbon wide enough to see its physical volume; clean edges, no other objects, no text, no logos. Transparent background so it can be layered over near-black plum surfaces. The ribbon should resemble premium luxury interface ornament, not a tangled bow or multiple bands. One smooth flowing broad strip, crest in left-middle, dip center-right, ends extend outward toward both sides."
- `assets/obsidian-mark.png`: emblema del listón recreado a partir de la referencia visual
  seleccionada por el usuario. Prompt: "Use case: background-extraction. Asset type: RibbonTV Obsidian app logo, user-owned original design. The supplied image is the previously approved RibbonTV dashboard design. Isolate and recreate ONLY the large ribbon emblem above the word RibbonTV in the upper-left sidebar (not the tiny title-bar logo). Keep the same flowing R-like silhouette and loop topology, asymmetric top loop, crossing ribbon stroke and sweeping rightward tail. Precisely match the champagne peach, pink coral, purple lavender and satin-metallic texture of the original emblem, softly illuminated edges, 3-D folds. Provide only the standalone ribbon symbol on genuine transparent background, no letters, words, frame, UI or other elements, centered and tightly framed with small transparent margin."
