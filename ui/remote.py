"""Virtual remote: one asynchronous key event at a time."""
from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import QDialog, QVBoxLayout, QGridLayout, QLabel, QPushButton
from core.remote import key_args


class RemoteDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb = adb
        self.serial = serial
        self.setWindowTitle('RibbonTV | Control remoto')
        self.resize(460, 520)
        self.setModal(True)
        self.buttons = []
        self.timed_out = False
        self.action_label = ''
        self.busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel('Control remoto')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        device = QLabel(f'Dispositivo: {serial}')
        device.setObjectName('muted')
        device.setWordWrap(True)
        layout.addWidget(device)
        grid = QGridLayout()
        grid.setSpacing(8)
        for row, col, label, action in (
            (0, 0, 'Atrás', 'back'), (0, 1, 'Inicio', 'home'), (0, 2, 'Entradas', 'input'),
            (1, 1, '↑', 'up'), (2, 0, '←', 'left'), (2, 1, 'OK', 'ok'),
            (2, 2, '→', 'right'), (3, 1, '↓', 'down'),
            (4, 0, 'Vol −', 'vol_down'), (4, 1, 'Silencio', 'mute'), (4, 2, 'Vol +', 'vol_up'),
            (5, 0, 'Retroceder', 'rewind'), (5, 1, 'Play/Pausa', 'play_pause'), (5, 2, 'Avanzar', 'forward'),
        ):
            button = QPushButton(label)
            button.setObjectName('remoteKey')
            button.setMinimumHeight(42)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, a=action, l=label: self.send(a, l))
            grid.addWidget(button, row, col)
            self.buttons.append(button)
        layout.addLayout(grid)
        self.status = QLabel('Listo para enviar comandos.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        note = QLabel('Entradas y multimedia dependen del firmware y de la aplicación activa. No se envían comandos de encendido o apagado.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        close_button = QPushButton('Volver al Dashboard')
        close_button.setAutoDefault(False)
        close_button.clicked.connect(self.reject)
        layout.addWidget(close_button)
        self.process = QProcess(self)
        self.process.finished.connect(self.on_finished)
        self.process.errorOccurred.connect(self.on_error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.on_timeout)

    def set_busy(self, busy):
        self.busy = busy
        for button in self.buttons:
            button.setEnabled(not busy)

    def send(self, action, label):
        if self.busy:
            return
        self.timed_out = False
        self.action_label = label
        self.status.setStyleSheet('')
        self.status.setText(f'Enviando: {label}…')
        self.set_busy(True)
        self.timeout.start(5000)
        self.process.start(self.adb, key_args(self.serial, action))

    def on_timeout(self):
        self.timed_out = True
        self.process.kill()

    def complete(self, message, color):
        self.timeout.stop()
        self.set_busy(False)
        self.status.setText(message)
        self.status.setStyleSheet(f'color: {color};')

    def on_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.complete('No se pudo ejecutar ADB: ' + self.process.errorString(), '#f87171')

    def on_finished(self, code, exit_status):
        errors = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace').strip()
        output = bytes(self.process.readAllStandardOutput()).decode('utf-8', errors='replace').strip()
        if self.timed_out:
            self.complete('Tiempo de espera agotado. Comprueba la conexión.', '#f87171')
        elif code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
            self.complete(errors or output or 'Error de ADB. Comprueba la conexión.', '#f87171')
        else:
            self.complete(f'Comando enviado: {self.action_label}', '#4ade80')

    def done(self, result):
        self.timeout.stop()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.blockSignals(True)
            self.process.kill()
            self.process.waitForFinished(1000)
        super().done(result)
