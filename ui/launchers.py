"""Launcher inventory and guided Google/Projectivy switch."""
from PySide6.QtCore import QThread, Signal, QTimer, Qt, QProcess, Slot
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                              QPlainTextEdit, QMessageBox)
from core.launchers import (GOOGLE, PROJECTIVY, ORIGINAL, ALTERNATIVE, canonical,
                            inspect, switch, run_shell, INVENTORY_READ, parse_inventory)


class LauncherWorker(QThread):
    result = Signal(object, str)
    failed = Signal(str)

    def __init__(self, adb, serial, state=None, target=None, parent=None):
        super().__init__(parent)
        self.adb, self.serial, self.state, self.target = adb, serial, state, target

    def run(self):
        def command(cmd):
            return run_shell(self.adb, self.serial, cmd)
        try:
            if self.target:
                state, message = switch(command, self.state, self.target)
            else:
                state, message = inspect(command), 'Inventario actualizado. No se modificó nada.'
            self.result.emit(state, message)
        except Exception as exc:
            self.failed.emit(str(exc))


class LaunchersDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.state = None
        self.worker = None
        self.read_process = None
        self.read_timer = QTimer(self)
        self.read_timer.setSingleShot(True)
        self.read_timer.timeout.connect(self.read_timeout)
        self.setWindowTitle('RibbonTV | Administrador de launchers')
        self.resize(820, 610)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel('Administrador de launchers')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        layout.addWidget(QLabel(f'Dispositivo: {serial} · Usuario Android 0'))
        self.home = QLabel('Inicio predeterminado: —')
        self.home.setWordWrap(True)
        layout.addWidget(self.home)
        self.inventory = QPlainTextEdit()
        self.inventory.setReadOnly(True)
        self.inventory.setPlaceholderText('Consultando interfaces HOME…')
        layout.addWidget(self.inventory, 1)
        row = QHBoxLayout()
        self.projectivy = QPushButton('Usar Projectivy')
        self.original = QPushButton('Restaurar inicio Google')
        self.refresh_button = QPushButton('Actualizar inventario')
        for button in (self.projectivy, self.original, self.refresh_button):
            button.setAutoDefault(False)
            row.addWidget(button)
        layout.addLayout(row)
        note = QLabel('Solo se permite cambiar entre Google Android TV y Projectivy. No se desinstalan paquetes. '
                      'Si Google conserva la prioridad, se desactiva solo su launcher tras verificar Projectivy. '
                      'Una desconexión de ADB puede impedir recuperar automáticamente el inicio.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        recovery = QLabel('Emergencia en la misma TV (ADB):\nadb shell pm enable --user 0 com.google.android.tvlauncher')
        recovery.setWordWrap(True)
        recovery.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(recovery)
        self.status = QLabel('Leyendo configuración…')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        layout.addWidget(self.close_button)
        self.close_button.clicked.connect(self.reject)
        self.refresh_button.clicked.connect(lambda: self.start())
        self.projectivy.clicked.connect(lambda: self.request(ALTERNATIVE))
        self.original.clicked.connect(lambda: self.request(ORIGINAL))
        self.controls()
        QTimer.singleShot(0, self.start)

    def controls(self):
        idle = self.worker is None and self.read_process is None
        state = self.state
        ready = bool(idle and state and state.supported and {GOOGLE, PROJECTIVY} <= state.installed)
        self.projectivy.setEnabled(bool(ready and state.current != canonical(ALTERNATIVE) and
                                        PROJECTIVY not in state.disabled and canonical(ALTERNATIVE) in state.homes))
        self.original.setEnabled(bool(ready and state.current != canonical(ORIGINAL)))
        self.refresh_button.setEnabled(idle)
        self.close_button.setEnabled(self.worker is None)
        self.close_button.setText("Cancelar lectura y volver" if self.read_process is not None else "Volver al Dashboard")

    def request(self, target):
        if self.worker or self.read_process is not None or not self.state or not self.state.supported:
            return
        text = ('Projectivy debe estar instalado. Si Google mantiene prioridad, se desactivará temporalmente '
                'su launcher. Si ADB se desconecta, puede ser necesario reactivarlo manualmente.' if target == ALTERNATIVE else
                'Se reactivará el launcher original de Google si está desactivado y se seleccionará como inicio. '
                'Projectivy permanecerá instalado.')
        if QMessageBox.question(self, 'Confirmar cambio de inicio', text,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.start(target)

    def start(self, target=None):
        if self.worker is not None or self.read_process is not None:
            return
        self.status.setText('Verificando y cambiando inicio…' if target else 'Leyendo inventario…')
        self.status.setStyleSheet('color: #94a3b8;')
        if target is None:
            self.state = None
            try:
                process = QProcess(self)
                self.read_process = process
                process.finished.connect(self.read_completed)
                process.errorOccurred.connect(self.read_error)
                self.controls()
                self.read_timer.start(15000)
                process.start(self.adb, ['-s', self.serial, 'shell', INVENTORY_READ])
            except Exception as exc:
                self.end_read(kill=True)
                self.failure(str(exc))
                self.controls()
            return
        try:
            worker = LauncherWorker(self.adb, self.serial, self.state, target, self)
            self.worker = worker
            worker.result.connect(self.display, Qt.ConnectionType.QueuedConnection)
            worker.failed.connect(self.failure, Qt.ConnectionType.QueuedConnection)
            worker.finished.connect(self.worker_completed, Qt.ConnectionType.QueuedConnection)
            self.controls()
            worker.start()
        except Exception as exc:
            if self.worker is not None and not self.worker.isRunning():
                self.worker.deleteLater()
                self.worker = None
            self.failure(str(exc))
            self.controls()

    def end_read(self, kill=False):
        self.read_timer.stop()
        process, self.read_process = self.read_process, None
        if process is not None:
            process.blockSignals(True)
            if kill and process.state() != QProcess.ProcessState.NotRunning:
                process.kill()
            process.deleteLater()

    def read_timeout(self):
        if self.read_process is not None:
            self.end_read(kill=True)
            self.failure('ADB no respondió en 15 segundos.')
            self.controls()

    def read_error(self, error):
        if self.read_process is None:
            return
        message = self.read_process.errorString()
        self.end_read(kill=True)
        self.failure('Error de ADB: ' + message)
        self.controls()

    def read_completed(self, code, exit_status):
        process = self.read_process
        if process is None:
            return
        try:
            out = bytes(process.readAllStandardOutput()).decode(errors='replace')
            err = bytes(process.readAllStandardError()).decode(errors='replace').strip()
            if code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
                raise RuntimeError(err or 'ADB devolvió un error al consultar los launchers.')
            self.display(parse_inventory(out), 'Inventario actualizado. No se modificó nada.')
        except Exception as exc:
            self.failure(str(exc))
        finally:
            self.end_read()
            self.controls()

    def display(self, state, message):
        self.state = state
        self.home.setText('Inicio predeterminado: ' + (state.current or 'No determinado'))
        lines = []
        for pkg, label in ((GOOGLE, 'Google Android TV'), (PROJECTIVY, 'Projectivy')):
            status = ('No instalado' if pkg not in state.installed else 'Desactivado' if pkg in state.disabled else 'Activado')
            lines.append(f'{label}: {status}')
        lines.extend(['', 'Actividades HOME habilitadas:', *state.homes])
        self.inventory.setPlainText('\n'.join(lines))
        self.status.setText(message if state.supported else message + ' Identidad, usuario o launcher no compatible: solo lectura.')
        self.status.setStyleSheet('color: #4ade80;' if state.supported else 'color: #fbbf24;')

    def failure(self, message):
        self.state = None
        self.home.setText('Inicio predeterminado: sin verificar')
        self.inventory.clear()
        self.status.setText(message + '\nActualiza el inventario antes de otro cambio.')
        self.status.setStyleSheet('color: #f87171;')

    @Slot()
    def worker_completed(self):
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.deleteLater()
        self.controls()

    def done(self, result):
        if self.worker is not None:
            return  # No abandonar una transición de launcher a mitad de ejecución.
        self.end_read(kill=True)
        super().done(result)
