"""On-demand screenshots. No files or settings are written to Android TV."""
from datetime import datetime
from pathlib import Path

from core.capabilities import CapabilityStatus
from core.screenshots import SECURE_LAYER_READ, has_secure_layer
from ui.adb_runner import AdbRunner
from PySide6.QtCore import Signal, QByteArray, QProcess, QSaveFile, QIODevice, QTimer, Qt, QSize, QRectF, QSettings, QStandardPaths
from PySide6.QtGui import QImage, QPixmap, QIcon, QPainter, QBrush
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QPushButton, QSizePolicy, QVBoxLayout, QToolButton, QGridLayout, QScrollArea, QWidget, QFrame)

from ui.cinema import panel
from ui.obsidian import ResponsiveRow, icon
from ui.chrome import QMessageBox
from core.screenshots import capture_args, png_dimensions, MAX_PNG_BYTES


class CapturePreview(QLabel):
    """Use the actual capture aspect ratio, so a wide image can fill its panel.

    The gallery keeps the original PNG bytes; only display pixmaps are scaled.
    """
    EMPTY = 'Pulsa Capturar pantalla para obtener una imagen de tu TV.'
    INSET = 4  # logical pixels inside the preview frame
    RADIUS = 12  # match the inner curve of the 15 px frame

    def __init__(self):
        super().__init__(self.EMPTY)
        self.source = QImage()
        self.render_key = None
        self.setObjectName('cinemaPreview')
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumWidth(240)
        self.setMinimumHeight(180)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def set_source(self, image):
        self.source = image
        self.render_key = None
        if image.isNull():
            self.clear()
            self.setText(self.EMPTY)
        self.fit_image()

    def fit_image(self):
        width = self.width()
        if width < 200:
            return
        # Reserve a true 16:9 canvas for typical TVs, and bound unusually tall
        # images so their complete contents remain visible without a giant page.
        aspect = 9/16 if self.source.isNull() else self.source.height()/self.source.width()
        aspect = max(.42, min(.78, aspect))
        content = self.contentsRect()
        usable_width = max(1, content.width()-2*self.INSET)
        vertical_frame = self.height()-content.height()
        target_height = max(170, round(usable_width*aspect)+vertical_frame+2*self.INSET)
        if self.minimumHeight() != target_height or self.maximumHeight() != target_height:
            self.setFixedHeight(target_height)
        if self.source.isNull():
            return
        size = self.contentsRect().size()
        if size.width() > 0 and size.height() > 0:
            key = (self.source.cacheKey(), size.width(), size.height(), self.devicePixelRatioF())
            if key != self.render_key:
                self.render_key = key
                ratio = self.devicePixelRatioF()
                scaled = QPixmap.fromImage(self.source).scaled(
                    max(1,round((size.width()-2*self.INSET)*ratio)),
                    max(1,round((size.height()-2*self.INSET)*ratio)),
                    Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                # Paint only the display copy. Keep the original image and PNG
                # untouched for saving, clipboard and the enlarged viewer.
                rounded = QPixmap(scaled.size())
                rounded.fill(Qt.GlobalColor.transparent)
                painter = QPainter(rounded)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(scaled))
                radius = min(self.RADIUS*ratio, scaled.width()/2, scaled.height()/2)
                painter.drawRoundedRect(
                    QRectF(0,0,scaled.width(),scaled.height()), radius, radius)
                painter.end()
                rounded.setDevicePixelRatio(ratio)
                self.setPixmap(rounded)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_image()


class ScreenshotsDialog(QDialog):
    capability_changed = Signal(str, object)

    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.layer_check = AdbRunner(self)
        self.layer_check.completed.connect(self.layer_check_finished)
        self.capture_status = CapabilityStatus.UNKNOWN
        self.process = None
        self.data = b''
        self.image = QImage()
        self.buffer = bytearray()
        self.recent = []
        self.thumb_buttons = []
        self.selected_index = -1
        self.settings = QSettings('RibbonTV','Captures')
        self.folder = self.settings.value('folder', QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)) or str(Path.home())
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.capture_timeout)
        self.setWindowTitle('RibbonTV | Capturas de pantalla')
        self.resize(900, 690)
        self.setMinimumSize(560, 440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(6)
        title = QLabel('Capturas de pantalla')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        layout.addWidget(QLabel(f'Dispositivo: {serial}'))
        preview_frame, preview_layout = panel()
        preview_layout.setContentsMargins(10,8,10,8)
        preview_layout.setSpacing(6)
        self.preview = CapturePreview()
        preview_layout.addWidget(self.preview)
        self.full_button = QPushButton('Ampliar imagen')
        info, info_layout = panel('Información de captura','display')
        info_layout.setContentsMargins(12,8,12,8)
        info_layout.setSpacing(6)
        grid = QGridLayout()
        grid.setColumnStretch(1,1)
        self.capture_fields={}
        for i,key in enumerate(('Resolución','Formato','Tamaño','Fecha','Hora')):
            label=QLabel(key)
            label.setObjectName('cinemaField')
            value=QLabel('—')
            value.setObjectName('cinemaValue')
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(label,i,0)
            grid.addWidget(value,i,1)
            self.capture_fields[key]=value
        info_layout.addLayout(grid)
        self.details = QLabel('Sin captura')
        self.details.setObjectName('muted')
        self.details.hide()
        self.capture_button = QPushButton(icon('screenshots'),'Capturar pantalla')
        self.capture_button.setObjectName('cinemaPrimary')
        self.save_button = QPushButton(icon('backups'),'Guardar PNG')
        self.copy_button = QPushButton('Copiar imagen')
        self.cancel_button = QPushButton('Cancelar captura')
        self.delete_button = QPushButton(icon('uninstall'),'Eliminar de la galería')
        for button in (self.capture_button,self.save_button,self.copy_button,self.cancel_button,self.delete_button,self.full_button):
            button.setAutoDefault(False)
        info_layout.addWidget(self.capture_button)
        info_layout.addWidget(self.full_button)
        info_layout.addWidget(self.save_button)
        info_layout.addWidget(self.copy_button)
        info_layout.addWidget(self.delete_button)
        info_layout.addWidget(self.cancel_button)
        primary=ResponsiveRow(threshold=720)
        preview_column=QWidget()
        preview_column.setObjectName('transparentPanel')
        previews=QVBoxLayout(preview_column)
        previews.setContentsMargins(0,0,0,0)
        previews.setSpacing(8)
        previews.addWidget(preview_frame)
        actions_column=QWidget()
        actions_column.setObjectName('transparentPanel')
        actions_column.setMinimumWidth(235)
        actions=QVBoxLayout(actions_column)
        actions.setContentsMargins(0,0,0,0)
        actions.setSpacing(8)
        actions.addWidget(info)
        primary.add(preview_column, 7)
        primary.add(actions_column,3)
        layout.addWidget(primary)
        gallery, gallery_layout=panel('Capturas de esta sesión','screenshots')
        gallery_layout.setContentsMargins(12,7,12,7)
        gallery_layout.setSpacing(5)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedHeight(90)
        scroll.horizontalScrollBar().rangeChanged.connect(
            lambda low, high: scroll.setFixedHeight(108 if high > low else 90))
        container=QWidget()
        container.setObjectName('transparentPanel')
        self.thumbs=QHBoxLayout(container)
        self.thumbs.setContentsMargins(0,0,0,0)
        self.thumbs.addStretch(1)
        scroll.setWidget(container)
        gallery_layout.addWidget(scroll)
        previews.addWidget(gallery)
        previews.addStretch(1)
        folder, folder_layout=panel('Carpeta de destino','backups')
        folder_layout.setContentsMargins(12,7,12,7)
        folder_layout.setSpacing(5)
        self.folder_label=QLabel(str(self.folder))
        self.folder_label.setWordWrap(True)
        self.folder_label.setObjectName('muted')
        folder_layout.addWidget(self.folder_label)
        self.folder_button=QPushButton('Elegir carpeta')
        folder_layout.addWidget(self.folder_button)
        actions.addWidget(folder)
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        actions.addWidget(self.close_button)
        actions.addStretch(1)
        note = QLabel('Solo lectura. Las capturas se mantienen en memoria hasta guardarlas o copiarlas. '
                      'Las aplicaciones con contenido protegido pueden aparecer en negro.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        self.status = QLabel('La captura se verificará al solicitarla.')
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch(1)
        self.capture_button.clicked.connect(self.capture)
        self.save_button.clicked.connect(self.save_png)
        self.copy_button.clicked.connect(self.copy_image)
        self.cancel_button.clicked.connect(self.cancel_capture)
        self.close_button.clicked.connect(self.reject)
        self.full_button.clicked.connect(self.full_preview)
        self.delete_button.clicked.connect(self.remove_recent)
        self.folder_button.clicked.connect(self.choose_folder)
        self.controls()

    def controls(self):
        idle = self.process is None and not self.layer_check.busy
        self.capture_button.setEnabled(idle)
        self.save_button.setEnabled(idle and not self.image.isNull())
        self.copy_button.setEnabled(idle and not self.image.isNull())
        self.cancel_button.setEnabled(not idle)
        self.cancel_button.setVisible(not idle)
        self.full_button.setEnabled(idle and not self.image.isNull())
        self.delete_button.setEnabled(idle and self.selected_index >= 0)
        self.folder_button.setEnabled(idle)
        for button in self.thumb_buttons:
            button.setEnabled(idle)

    def show_status(self, text, error=False):
        self.status.setText(text)
        self.status.setStyleSheet('color: #f87171;' if error else 'color: #4ade80;')

    def set_capture_status(self, status):
        self.capture_status = status
        protected = status is CapabilityStatus.POSSIBLY_PROTECTED
        failed = status is CapabilityStatus.UNAVAILABLE
        self.capture_button.setText('Reintentar captura' if failed or protected else 'Capturar pantalla')
        if protected:
            self.status.setText('Posible contenido protegido. La última captura llegó vacía y Android informó '
                                'de una capa segura. Prueba en otra pantalla.')
            self.status.setStyleSheet('color: #fbbf24;')
        elif failed:
            self.show_status('Captura no disponible. Puedes reintentar.', True)
        elif status is CapabilityStatus.AVAILABLE:
            self.show_status('La última captura fue válida. Se verificará de nuevo al capturar.')

    def publish_capture_status(self, status):
        self.set_capture_status(status)
        self.capability_changed.emit(self.serial, status)

    def layer_check_finished(self, result):
        self.controls()
        if result.ok and not result.error_text.strip() and has_secure_layer(result.text):
            self.publish_capture_status(CapabilityStatus.POSSIBLY_PROTECTED)
        else:
            self.capture_failed('La TV devolvió una captura vacía. Puedes reintentar.',
                                CapabilityStatus.UNAVAILABLE)

    def capture_failed(self, message, status=CapabilityStatus.UNKNOWN):
        self.publish_capture_status(status)
        self.show_status('Captura no disponible. ' + message, True)

    def capture(self):
        if self.process is not None or self.layer_check.busy:
            return
        try:
            args = capture_args(self.serial)
            process = QProcess(self)
            self.process = process
            self.buffer.clear()
            # Keep previous images in the gallery only, never as the new result.
            self.selected_index = -1
            for button in self.thumb_buttons:
                button.setChecked(False)
            self.data = b''
            self.image = QImage()
            self.preview.set_source(self.image)
            for field in self.capture_fields.values():
                field.setText('—')
            process.readyReadStandardOutput.connect(self.read_output)
            process.finished.connect(self.capture_finished)
            process.errorOccurred.connect(self.capture_error)
            self.controls()
            # The foreground surface may have changed since the last attempt.
            self.publish_capture_status(CapabilityStatus.UNKNOWN)
            self.show_status('Capturando pantalla…')
            self.timer.start(15000)
            process.start(self.adb, args)
        except Exception as exc:
            self.stop_process(kill=True)
            self.capture_failed(str(exc))

    def read_output(self):
        if self.process is None:
            return
        self.buffer.extend(bytes(self.process.readAllStandardOutput()))
        if len(self.buffer) > MAX_PNG_BYTES:
            self.stop_process(kill=True)
            self.capture_failed('La captura superó el tamaño permitido.', CapabilityStatus.UNAVAILABLE)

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
            self.capture_failed('ADB no respondió en 15 segundos. Puedes reintentar o cerrar.')

    def cancel_capture(self):
        if self.layer_check.busy:
            self.layer_check.cancel()
            self.controls()
            self.capture_failed('Captura vacía. Diagnóstico cancelado.', CapabilityStatus.UNAVAILABLE)
        elif self.process is not None:
            self.stop_process(kill=True)
            self.show_status('Captura cancelada. No se modificó la TV.')

    def capture_error(self, error):
        if self.process is not None and error == QProcess.ProcessError.FailedToStart:
            message = self.process.errorString()
            self.stop_process(kill=True)
            self.capture_failed('No se pudo ejecutar ADB: ' + message)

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
            self.capture_failed('No se pudo capturar: ' + (errors[:500] or 'Error de ADB'))
            return
        if not data:
            if errors:
                self.capture_failed(errors[:500])
                return
            self.show_status('Captura vacía. Comprobando si hay capas seguras…')
            self.layer_check.start(self.adb, ['-s', self.serial, 'shell', SECURE_LAYER_READ], 5000)
            self.controls()
            return
        try:
            width, height = png_dimensions(data)
            image = QImage.fromData(QByteArray(data))
            if image.isNull() or image.width() != width or image.height() != height:
                raise ValueError('No se pudo decodificar la imagen PNG.')
        except (ValueError, RuntimeError) as exc:
            self.capture_failed(str(exc), CapabilityStatus.UNAVAILABLE)
            return
        self.data, self.image = data, image
        thumb = QPixmap.fromImage(image).scaled(130, 74, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation)
        self.recent.insert(0, (data, thumb, width, height, datetime.now()))
        self.selected_index=0
        self.recent = self.recent[:4]
        while len(self.recent) > 1 and sum(len(x[0]) for x in self.recent) > MAX_PNG_BYTES:
            self.recent.pop()
        self.render_thumbnails()
        self.set_details(self.recent[0])
        self.update_preview()
        self.controls()
        self.publish_capture_status(CapabilityStatus.AVAILABLE)
        self.show_status('Captura disponible. Puedes guardarla o copiarla.')

    def render_thumbnails(self):
        for button in self.thumb_buttons:
            self.thumbs.removeWidget(button)
            button.deleteLater()
        self.thumb_buttons = []
        for i, (_, thumb, width, height, captured) in enumerate(self.recent):
            button = QToolButton()
            button.setObjectName('captureThumb')
            button.setIcon(QIcon(thumb))
            button.setIconSize(QSize(130, 73))
            button.setCheckable(True)
            button.setChecked(i==self.selected_index)
            button.setToolTip(f'Captura {i+1} · {width} × {height}')
            button.clicked.connect(lambda checked=False, index=i: self.open_recent(index))
            self.thumbs.insertWidget(i, button)
            self.thumb_buttons.append(button)

    def open_recent(self, index):
        if self.process is not None or self.layer_check.busy or not 0 <= index < len(self.recent):
            return
        data, _, width, height, captured = self.recent[index]
        image = QImage.fromData(QByteArray(data))
        if image.isNull():
            return
        self.data, self.image = data, image
        self.selected_index=index
        self.set_details(self.recent[index])
        for i,button in enumerate(self.thumb_buttons): button.setChecked(i==index)
        self.update_preview()
        self.controls()
        self.show_status('Captura de esta sesión seleccionada.')

    def set_details(self,entry):
        data,_,width,height,captured=entry
        for key,value in zip(self.capture_fields,(f'{width} × {height}','PNG',f'{len(data)/1024:.0f} KiB',captured.strftime('%d/%m/%Y'),captured.strftime('%H:%M:%S'))):
            self.capture_fields[key].setText(value)

    def choose_folder(self):
        path=QFileDialog.getExistingDirectory(self,'Carpeta de capturas',str(self.folder))
        if path:
            self.folder=path
            self.settings.setValue('folder',path)
            self.folder_label.setText(path)

    def remove_recent(self):
        if self.process is not None or not 0<=self.selected_index<len(self.recent):
            return
        if QMessageBox.question(self,'Eliminar de la galería','Se elimina solo esta captura de la sesión. Los PNG ya guardados no se borran.') != QMessageBox.StandardButton.Yes:
            return
        self.recent.pop(self.selected_index)
        self.selected_index=-1
        self.render_thumbnails()
        if self.recent:
            self.open_recent(0)
        else:
            self.data=b''
            self.image=QImage()
            self.preview.set_source(self.image)
            for value in self.capture_fields.values(): value.setText('—')
            self.controls()
        self.show_status('Captura retirada de la galería.')

    def full_preview(self):
        if self.image.isNull():
            return
        viewer=QDialog(self)
        viewer.setWindowTitle('RibbonTV | Vista ampliada')
        viewer.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        box=QVBoxLayout(viewer)
        label=QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        screen=QApplication.primaryScreen()
        area=screen.availableGeometry()
        label.setPixmap(QPixmap.fromImage(self.image).scaled(area.width()-50,area.height()-95,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        box.addWidget(label,1)
        close=QPushButton('Cerrar vista ampliada · Esc')
        close.clicked.connect(viewer.reject)
        box.addWidget(close)
        viewer.resize(area.width()-25,area.height()-25)
        viewer.exec()

    def update_preview(self):
        self.preview.set_source(self.image)

    def save_png(self):
        if self.process is not None or not self.data:
            return
        dialog = QFileDialog(self, 'Guardar captura PNG')
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter('Imagen PNG (*.png)')
        dialog.setDefaultSuffix('png')
        dialog.setDirectory(str(self.folder))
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
        self.folder=str(Path(path).parent)
        self.settings.setValue('folder',self.folder)
        self.folder_label.setText(self.folder)
        self.show_status('Captura guardada: ' + path)

    def copy_image(self):
        if self.process is None and not self.image.isNull():
            QApplication.clipboard().setImage(self.image)
            self.show_status('Imagen copiada al portapapeles.')

    def done(self, result):
        self.layer_check.cancel()
        if self.process is not None:
            self.stop_process(kill=True)
        super().done(result)
