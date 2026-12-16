# RibbonTV v0.9.0-alpha.7.4 — Obsidian Cinema

- Único cambio visual: la vista previa de Capturas tiene una máscara antialias de 12 píxeles lógicos de radio y 4 píxeles de margen dentro del marco. Conserva su ajuste proporcional; el tamaño del lienzo se calcula teniendo en cuenta el margen.
- La máscara se aplica solamente a la copia de presentación. Los bytes PNG originales, la resolución, el portapapeles y la vista ampliada no se alteran.
- Verificación: 99 pruebas correctas en Linux con capa de compatibilidad Qt5, con nueva prueba de transparencia en las cuatro esquinas, contenido original, ajuste proporcional, margen y portapapeles a escalas 100% y 150%. Revisada visualmente la vista previa en la aplicación. Pendiente validar con PySide6 nativo en Windows y TV física.
- Sin cambios al motor ADB, FastRemote ni a los otros apartados.

Cierra la versión anterior antes de extraer el archivo ZIP.
