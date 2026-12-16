"""Persistent, non-blocking ADB key channel; never replays ambiguous key presses."""
import time
from uuid import uuid4
from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from core.fast_remote import PressQueue, shell_args, key_line, read_ack


class FastKeys(QObject):
    feedback = Signal(str, bool)
    idle = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.queue = PressQueue()
        self.proc = None
        self.target = None
        self.current = None
        self.token = None
        self.buffer = b''
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.fail('El mando agotó el tiempo de espera. No se repetirán las teclas.'))

    @property
    def busy(self):
        return self.current is not None or bool(self.queue.items)

    def enqueue(self, adb, serial, action, label):
        try:
            args = shell_args(serial)
        except ValueError as exc:
            self.feedback.emit(str(exc), False)
            return False
        if not adb:
            return False
        target = (adb, serial)
        if self.target != target:
            self.cancel()
        if not self.queue.put(action, label):
            self.feedback.emit('Mando ocupado: no se añadió esa pulsación.', False)
            return False
        if self.proc is None:
            self.target = target
            p = QProcess(self)
            self.proc = p
            p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            p.started.connect(lambda: self.started(p))
            p.readyReadStandardOutput.connect(lambda: self.read(p))
            p.finished.connect(lambda *a: self.exited(p))
            p.errorOccurred.connect(lambda err: self.error(p, err))
            self.timer.start(5000)
            p.start(adb, args)
        elif self.proc.state() == QProcess.ProcessState.Running:
            self.pump()
        return True

    def started(self, p):
        if p is self.proc:
            self.timer.stop()
            self.pump()

    def pump(self):
        if self.current is not None or self.proc is None or self.proc.state() != QProcess.ProcessState.Running:
            return
        self.current, skipped = self.queue.pop()
        if skipped:
            self.feedback.emit(f'{skipped} pulsación(es) caducadas para evitar retrasos acumulados.', False)
        if self.current is None:
            self.idle.emit()
        else:
            self.dispatch()

    def dispatch(self):
        self.token = uuid4().hex
        self.buffer = b''
        self.timer.start(5000)
        if self.proc.write(key_line(self.current.action, self.token)) < 0:
            self.fail('No se pudo enviar la tecla. Comprueba la conexión.')

    def read(self, p):
        if p is not self.proc:
            return
        data = bytes(p.readAllStandardOutput())
        if self.current is None:
            return
        self.buffer += data
        if len(self.buffer) > 65536:
            self.fail('Respuesta inesperada del mando.')
            return
        code = read_ack(self.buffer, self.token)
        if code is None:
            return
        self.timer.stop()
        press, self.current = self.current, None
        self.token = None
        self.buffer = b''
        if code != 0:
            self.fail(f'Android rechazó la tecla {press.label} (código {code}).')
            return
        ms = round((time.monotonic() - press.at) * 1000)
        self.feedback.emit(f'{press.label} · ADB {ms} ms', True)
        self.pump()

    def exited(self, p):
        if p is self.proc:
            pending = self.busy
            self.cancel()
            if pending:
                self.feedback.emit('Se perdió el canal del mando. No se repetirán las teclas.', False)
            self.idle.emit()

    def error(self, p, error):
        if p is self.proc:
            self.fail('Error en el canal del mando: ' + p.errorString())

    def fail(self, message):
        self.cancel()
        self.feedback.emit(message, False)
        self.idle.emit()

    def cancel(self):
        self.timer.stop()
        self.current = self.token = None
        self.buffer = b''
        self.queue.clear()
        p, self.proc = self.proc, None
        self.target = None
        if p is not None:
            if p.state() == QProcess.ProcessState.NotRunning:
                p.deleteLater()
            else:
                p.finished.connect(p.deleteLater)
                p.kill()
                if p.state() == QProcess.ProcessState.NotRunning:
                    p.deleteLater()
