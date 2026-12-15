"""Export/import configuration snapshots without blocking the GUI thread."""
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QProcess, QTimer, QThread, Signal, Slot, QSaveFile, QIODevice
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QPlainTextEdit, QFileDialog, QMessageBox)
from core.backups import snapshot, encode, decode, restore_animations, MAX_FILE
from core.optimizer import KEYS
from core.launchers import INVENTORY_READ, run_shell


class RestoreWorker(QThread):
    outcome = Signal(str, bool)
    def __init__(self, adb, serial, saved, parent=None):
        super().__init__(parent)
        self.adb, self.serial, self.saved = adb, serial, saved

    def run(self):
        try:
            result = restore_animations(lambda cmd: run_shell(self.adb, self.serial, cmd), self.saved)
            self.outcome.emit(result, False)
        except Exception as exc:
            self.outcome.emit(str(exc), True)


class BackupsDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.current = self.saved = self.process = self.worker = None
        self.setWindowTitle('RibbonTV | Respaldo y restauración')
        self.resize(850, 640)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel('Respaldo y restauración')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        layout.addWidget(QLabel(f'Dispositivo: {serial} · Usuario Android 0'))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview, 1)
        row = QHBoxLayout()
        self.read_button = QPushButton('Actualizar diagnóstico')
        self.export_button = QPushButton('Exportar JSON')
        self.import_button = QPushButton('Abrir respaldo')
        self.restore_button = QPushButton('Restaurar animaciones')
        for button in (self.read_button, self.export_button, self.import_button, self.restore_button):
            button.setAutoDefault(False)
            row.addWidget(button)
        layout.addLayout(row)
        note = QLabel('Guarda las tres animaciones y un inventario de paquetes y launcher. Solo se restauran las animaciones; '
                      'no se instalan, eliminan ni desactivan aplicaciones. No es una copia completa de Android. '
                      'El archivo contiene una identidad derivada y nombres de aplicaciones; no lo publiques.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        self.status = QLabel('Listo.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        layout.addWidget(self.close_button)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout_read)
        self.read_button.clicked.connect(self.refresh)
        self.export_button.clicked.connect(self.export_file)
        self.import_button.clicked.connect(self.import_file)
        self.restore_button.clicked.connect(self.restore)
        self.close_button.clicked.connect(self.reject)
        self.controls()
        QTimer.singleShot(0, self.refresh)

    def controls(self):
        idle = self.process is None and self.worker is None
        self.read_button.setEnabled(idle)
        self.export_button.setEnabled(idle and self.current is not None)
        self.import_button.setEnabled(idle)
        self.restore_button.setEnabled(idle and self.current is not None and self.saved is not None and self.current['identity'] == self.saved['identity'])
        self.close_button.setEnabled(self.worker is None)
        self.close_button.setText('Cancelar lectura y volver' if self.process is not None else 'Volver al Dashboard')

    def show_status(self, msg, error=False):
        self.status.setText(msg)
        self.status.setStyleSheet('color: #f87171;' if error else 'color: #4ade80;')

    def render(self):
        lines = []
        for label, data in (('ESTADO ACTUAL', self.current), ('ARCHIVO IMPORTADO', self.saved)):
            lines.append(label)
            if data is None:
                lines.extend(['Sin datos.', ''])
                continue
            inv = data['inventory']
            lines.extend([f'Fecha UTC: {data["created_utc"]}',
                          'Animaciones (ventana / transición / duración): ' + ' / '.join(data['animations'][k] for k in KEYS),
                          f'Inicio: {inv["home"] or "No determinado"}',
                          f'Paquetes instalados: {len(inv["installed"])} · Desactivados: {len(inv["disabled"])}', ''])
        if self.current and self.saved:
            if self.current['identity'] != self.saved['identity']:
                lines.append('El archivo corresponde a otra identidad. Restauración bloqueada.')
            else:
                old, new = self.saved['inventory'], self.current['inventory']
                for label, items in (('Paquetes nuevos desde el respaldo', set(new['installed']) - set(old['installed'])),
                                     ('Paquetes ausentes', set(old['installed']) - set(new['installed'])),
                                     ('Desactivados desde el respaldo', set(new['disabled']) - set(old['disabled'])),
                                     ('Ya no desactivados', set(old['disabled']) - set(new['disabled']))):
                    lines.extend([label + ':', *(sorted(items) or ['Ninguno']), ''])
        self.preview.setPlainText('\n'.join(lines))
        self.controls()

    def refresh(self):
        if self.process is not None or self.worker is not None:
            return
        self.current = None
        self.render()
        p = QProcess(self)
        self.process = p
        p.finished.connect(self.read_finished)
        p.errorOccurred.connect(self.read_error)
        self.controls()
        self.show_status('Leyendo configuración e inventario…')
        self.timer.start(15000)
        p.start(self.adb, ['-s', self.serial, 'shell', INVENTORY_READ])

    def release(self, kill=False):
        self.timer.stop()
        p, self.process = self.process, None
        if p is not None:
            for signal in (p.finished, p.errorOccurred):
                try:
                    signal.disconnect()
                except (RuntimeError, TypeError):
                    pass
            if p.state() == QProcess.ProcessState.NotRunning:
                p.deleteLater()
            else:
                p.finished.connect(p.deleteLater)
                if kill:
                    p.kill()
                if p.state() == QProcess.ProcessState.NotRunning:
                    p.deleteLater()
        self.controls()

    def timeout_read(self):
        self.release(kill=True)
        self.show_status('ADB no respondió en 15 segundos. Reintenta o vuelve al Dashboard.', True)

    def read_error(self, error):
        if self.process is not None and error == QProcess.ProcessError.FailedToStart:
            msg = self.process.errorString()
            self.release(kill=True)
            self.show_status(msg, True)

    def read_finished(self, code, status):
        if self.process is None:
            return
        out = bytes(self.process.readAllStandardOutput())
        err = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace')
        self.release()
        try:
            if code != 0 or status != QProcess.ExitStatus.NormalExit or err.strip():
                raise RuntimeError(err.strip() or 'Error ADB.')
            if len(out) > MAX_FILE:
                raise ValueError('Respuesta demasiado grande.')
            self.current = snapshot(out.decode('utf-8', errors='replace'))
            self.render()
            self.show_status('Diagnóstico actualizado. No se modificó nada.')
        except Exception as exc:
            self.show_status(str(exc), True)

    def export_file(self):
        if self.current is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Exportar respaldo', 'RibbonTV-respaldo-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '.json', 'JSON (*.json)')
        if not path:
            return
        try:
            if not path.lower().endswith('.json'):
                raise ValueError('Selecciona un nombre terminado en .json.')
            raw = encode(self.current)
            f = QSaveFile(path)
            if not f.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(f.errorString())
            if f.write(raw) != len(raw):
                f.cancelWriting()
                raise OSError('Escritura incompleta.')
            if not f.commit():
                raise OSError(f.errorString())
            self.show_status('Respaldo guardado: ' + path)
        except Exception as exc:
            self.show_status(str(exc), True)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir respaldo', '', 'JSON (*.json)')
        if not path:
            return
        self.saved = None
        try:
            with Path(path).open('rb') as f:
                self.saved = decode(f.read(MAX_FILE + 1))
            self.show_status('Archivo cargado. No se modificó nada.')
        except Exception as exc:
            self.show_status('Archivo rechazado: ' + str(exc), True)
        self.render()

    def restore(self):
        if not self.restore_button.isEnabled():
            return
        if QMessageBox.question(self, 'Restaurar animaciones', '¿Restaurar únicamente las tres animaciones del archivo? '
                                'Se guardarán los valores actuales en Optimizador. No se cambiarán aplicaciones ni launcher.',
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.worker = RestoreWorker(self.adb, self.serial, self.saved, self)
        self.worker.outcome.connect(self.restore_outcome)
        self.worker.finished.connect(self.worker_finished)
        self.controls()
        self.show_status('Verificando identidad y restaurando. No desconectes la TV…')
        self.worker.start()

    @Slot(str, bool)
    def restore_outcome(self, message, error):
        self.current = None
        self.render()
        self.show_status(message + ' Actualiza el diagnóstico para consultar el estado actual.', error)

    @Slot()
    def worker_finished(self):
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.deleteLater()
        self.controls()

    def done(self, result):
        if self.worker is not None:
            return
        self.release(kill=True)
        super().done(result)
