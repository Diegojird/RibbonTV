# RibbonTV v0.9.0-alpha.6.1 · Cinema

## Mando refinado
La cruceta usa un único lienzo vectorial suavizado, con mayor tamaño, reflejos satinados, doble contorno luminoso y flechas dibujadas con trazos redondeados. Las máscaras antiguas se mantienen exclusivamente para las zonas de clic; no recortan el dibujo visible. Las pulsaciones siguen usando el mismo transporte, señales y repetición de teclas.

## Nuevos accesos
- Números: ventana con 0–9, Borrar y Enter. Envía KEYCODE_0...KEYCODE_9 inmediatamente por FastRemote o el modo ADB elegido. También acepta los números del teclado físico cuando está abierta.
- Teclado: campo de escritura local, pegar texto y teclado virtual QWERTY español (mayúsculas, ñ, acentos, espacio, borrar). Selecciona un campo de texto en la TV, escribe y pulsa **Enviar texto a la TV** o Enter. El texto se envía como un solo lote; Enter en TV y Borrar en TV son acciones independientes.
- FastRemote usa el método de texto IME de la biblioteca cuando está disponible, o el formato text: de versiones compatibles. Si no funciona, puede probarse ADB manualmente. ADB admite una lista de caracteres ASCII seguros y espacios; no admite todos los acentos, signos o campos de texto. No se reintenta automáticamente ni se cambia de transporte tras un fallo ambiguo. La TV y su aplicación deben aceptar la entrada. No hay registro ni almacenamiento de las frases en RibbonTV. Evita contraseñas: el campo local es visible.
- Los dos accesos existen en Inicio, página del mando y mando flotante, sin nuevas dependencias.

## Instalación
Cerrar RibbonTV y extraer sobre la carpeta vigente, conservar .venv y configuración, ejecutar:

```powershell
.\.venv\Scripts\python.exe main.py
```

## Validación
82 pruebas: 67 aprobadas, 15 omitidas por ausencia de PySide6. Compilación Python e integridad del ZIP verificadas. Prueba adicional con un adaptador temporal de Qt 5 (no se distribuye): render del Inicio y las dos ventanas, comprobación de clics en las cinco zonas, teclado numérico, lote de texto único, validación de caracteres, bloqueo de segundo envío y resultado. Pendiente probar el protocolo IME, los números y las ventanas con PySide6 y la TCL real.
