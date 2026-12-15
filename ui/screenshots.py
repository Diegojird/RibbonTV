"""On-demand screenshots. No files or settings are written to Android TV."""
from datetime import datetime

from PySide6.QtCore import QByteArray, QProcess, QSaveFile, QIODevice, QTimer, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QPushButton, QSizePolicy, QVBoxLayout)

from core.screenshots import capture_args, png_dimensions, MAX_PNG_BYTES


class ScreenshotsDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.process = None
        self.data = b''
        self.image = QImage()
        self.buffer = bytearray()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.capture_timeout)
        self.setWindowTitle('RibbonTV | Capturas de pantalla')
        self.resize(900, 690)
        self.setMinimumSize(560, 440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel('Capturas de pantalla')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        layout.addWidget(QLabel(f'Dispositivo: {serial}'))
        self.preview = QLabel('Pulsa Capturar pantalla para obtener una imagen de tu TV.')
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setMinimumSize(200, 160)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.preview.setStyleSheet('background: #181b24; border: 1px solid #303544; border-radius: 10px;')
        layout.addWidget(self.preview, 1)
        self.details = QLabel('Sin captura')
        self.details.setObjectName('muted')
        layout.addWidget(self.details)
        row = QHBoxLayout()
        self.capture_button = QPushButton('Capturar pantalla')
        self.save_button = QPushButton('Guardar PNG')
        self.copy_button = QPushButton('Copiar imagen')
        self.cancel_button = QPushButton('Cancelar captura')
        for button in (self.capture_button, self.save_button, self.copy_button, self.cancel_button):
            button.setAutoDefault(False)
            row.addWidget(button)
        layout.addLayout(row)
        note = QLabel('Solo lectura. Las capturas se mantienen en memoria hasta guardarlas o copiarlas. '
                      'Las aplicaciones con contenido protegido pueden aparecer en negro.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        self.status = QLabel('Listo para capturar.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        layout.addWidget(self.close_button)
        self.capture_button.clicked.connect(self.capture)
        self.save_button.clicked.connect(self.save_png)
        self.copy_button.clicked.connect(self.copy_image)
        self.cancel_button.clicked.connect(self.cancel_capture)
        self.close_button.clicked.connect(self.reject)
        self.controls()

    def controls(self):
        idle = self.process is None
        self.capture_button.setEnabled(idle)
        self.save_button.setEnabled(idle and not self.image.isNull())
        self.copy_button.setEnabled(idle and not self.image.isNull())
        self.cancel_button.setEnabled(not idle)

    def show_status(self, text, error=False):
        self.status.setText(text)
        self.status.setStyleSheet('color: #f87171;' if error else 'color: #4ade80;')

    def capture(self):
        if self.process is not None:
            return
        try:
            args = capture_args(self.serial)
            process = QProcess(self)
            self.process = process
            self.buffer.clear()
            process.readyReadStandardOutput.connect(self.read_output)
            process.finished.connect(self.capture_finished)
            process.errorOccurred.connect(self.capture_error)
            self.controls()
            self.show_status('Capturando pantalla…')
            self.timer.start(15000)
            process.start(self.adb, args)
        except Exception as exc:
            self.stop_process(kill=True)
            self.show_status(str(exc), True)

    def read_output(self):
        if self.process is None:
            return
        self.buffer.extend(bytes(self.process.readAllStandardOutput()))
        if len(self.buffer) > MAX_PNG_BYTES:
            self.stop_process(kill=True)
            self.show_status('La captura superó el tamaño permitido.', True)

    def stop_process(self, kill=False):
        self.timer.stop()
        process, self.process = self.process, None
        if process is not None:
            process.blockSignals(True)
            if kill and process.state() != QProcess.ProcessState.NotRunning:
                process.kill()
            # Keep the process alive until Qt reports that it actually stopped.
            if process.state() == QProcess.ProcessState.NotRunning:
                process.deleteLater()
            else:
                process.blockSignals(False)
                for signal in (process.readyReadStandardOutput, process.finished, process.errorOccurred):
                    try:
                        signal.disconnect()
                    except (RuntimeError, TypeError):
                        pass
                process.finished.connect(process.deleteLater)
                if process.state() == QProcess.ProcessState.NotRunning:
                    process.deleteLater()
        self.buffer.clear()
        self.controls()

    def capture_timeout(self):
        if self.process is not None:
            self.stop_process(kill=True)
            self.show_status('ADB no respondió en 15 segundos. Puedes reintentar o cerrar.', True)

    def cancel_capture(self):
        if self.process is not None:
            self.stop_process(kill=True)
            self.show_status('Captura cancelada. No se modificó la TV.')

    def capture_error(self, error):
        if self.process is not None and error == QProcess.ProcessError.FailedToStart:
            message = self.process.errorString()
            self.stop_process(kill=True)
            self.show_status('No se pudo ejecutar ADB: ' + message, True)

    def capture_finished(self, code, exit_status):
        if self.process is None:
            return
        self.read_output()
        if self.process is None:
            return
        errors = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace').strip()
        data = bytes(self.buffer)
        self.stop_process()
        if code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
            self.show_status('No se pudo capturar: ' + (errors[:500] or 'Error de ADB'), True)
            return
        try:
            width, height = png_dimensions(data)
            image = QImage.fromData(QByteArray(data))
            if image.isNull() or image.width() != width or image.height() != height:
                raise ValueError('No se pudo decodificar la imagen PNG.')
        except (ValueError, RuntimeError) as exc:
            self.show_status(str(exc), True)
            return
        self.data, self.image = data, image
        self.details.setText(f'{width} × {height} píxeles · PNG · {len(data) / 1024:.0f} KiB')
        self.update_preview()
        self.controls()
        self.show_status('Captura obtenida. Puedes guardarla o copiarla.')

    def update_preview(self):
        if not self.image.isNull():
            size = self.preview.contentsRect().size()
            if size.width() > 0 and size.height() > 0:
                self.preview.setPixmap(QPixmap.fromImage(self.image).scaled(
                    size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'preview'):
            self.update_preview()

    def save_png(self):
        if self.process is not None or not self.data:
            return
        dialog = QFileDialog(self, 'Guardar captura PNG')
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter('Imagen PNG (*.png)')
        dialog.setDefaultSuffix('png')
        dialog.selectFile('RibbonTV-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '.png')
        if not dialog.exec():
            return
        path = dialog.selectedFiles()[0]
        output = QSaveFile(path)
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            self.show_status('No se pudo guardar: ' + output.errorString(), True)
            return
        if output.write(self.data) != len(self.data):
            output.cancelWriting()
            self.show_status('No se pudo escribir la imagen completa.', True)
            return
        if not output.commit():
            self.show_status('No se pudo guardar: ' + output.errorString(), True)
            return
        self.show_status('Captura guardada: ' + path)

    def copy_image(self):
        if self.process is None and not self.image.isNull():
            QApplication.clipboard().setImage(self.image)
            self.show_status('Imagen copiada al portapapeles.')

    def done(self, result):
        if self.process is not None:
            self.stop_process(kill=True)
        super().done(result)
