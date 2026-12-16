# RibbonTV v0.9.0-alpha.7.3 — Obsidian Cinema

- Mando flotante: nuevo formato vertical (310 × 600 en la simulación), teclas más espaciadas, sin barra de título, indicador de conexión y botón pequeño Acoplar. El menú contextual conserva Siempre visible, Volver al panel y Minimizar, con iconos y acabado Cinema. La antigua acción redundante de acoplar se sustituye por el botón visible. Al acoplar se recuperan las proporciones del mando del panel, sin cambiar el controlador compartido. En pantallas pequeñas se adapta al área disponible y permite desplazarse si es necesario.
- Conexión: selectores de dispositivos autorizados, detectados y guardados, campo IP y PIN con acabado de cristal degradado; desplegables redondeados, selección rosa y flechas vectoriales. No se cambia la detección, el emparejamiento ni el almacenamiento de dispositivos.
- Rendimiento: curvas suaves CPU/RAM/almacenamiento, resplandor, rellenos ligeros y selector de intervalo integrado. Pasar el cursor permite ver las cifras reales registradas; el cursor indica los períodos sin lectura. La transición visual de 240 ms mueve el eje temporal, no modifica ni crea mediciones. No se unen intervalos sin datos.
- Verificación: 98 pruebas correctas en Linux con capa de compatibilidad Qt5; 76 pruebas sin Qt correctas (22 omitidas). Se verificaron visualmente el mando, el menú, los selectores y la gráfica con datos simulados. Sin cambios al motor FastRemote, ADB ni al almacenamiento de métricas. El efecto cristal resulta de degradados y transparencias, no de desenfoque nativo de Windows.
- Pendiente validar con PySide6 nativo en Windows y la TV física.

Cierra la versión anterior antes de extraer el ZIP. Conserva la copia anterior para poder regresar a ella.
