"""Reusable asynchronous Qt ADB job. One active command per runner."""
from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from core.adb import AdbResult, result_from_output, validate_args


class AdbRunner(QObject):
    completed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._process = None
        self._timed_out = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._timeout)

    @property
    def busy(self):
        return self._process is not None

    def start(self, adb, args, timeout_ms=15000):
        if self.busy:
            return False
        try:
            args = validate_args(args)
            if not adb or timeout_ms <= 0:
                raise ValueError('ADB o tiempo de espera inválido.')
        except (ValueError, TypeError) as exc:
            self.completed.emit(AdbResult(error=str(exc)))
            return True
        p = QProcess(self)
        self._process = p
        self._timed_out = False
        p.finished.connect(lambda code, status, proc=p: self._finished(proc, code, status))
        p.errorOccurred.connect(lambda error, proc=p: self._error(proc, error))
        self._timer.start(timeout_ms)
        p.start(adb, args)
        return True

    def _timeout(self):
        p = self._process
        if p is not None:
            self._timed_out = True
            p.kill()
            # Report timeout immediately; no synchronous waiting on GUI thread.
            if self._process is p:
                self._complete(p, AdbResult(error='Tiempo de espera agotado. Comprueba la conexión.'))

    def _error(self, p, error):
        if p is self._process and error == QProcess.ProcessError.FailedToStart:
            self._complete(p, AdbResult(error='No se pudo ejecutar ADB: ' + p.errorString()))

    def _finished(self, p, code, status):
        if p is not self._process:
            return
        out = bytes(p.readAllStandardOutput())
        err = bytes(p.readAllStandardError())
        result = (AdbResult(out, err, 'Tiempo de espera agotado. Comprueba la conexión.')
                  if self._timed_out else result_from_output(out, err, code, status == QProcess.ExitStatus.NormalExit))
        self._complete(p, result)

    def _release(self, p):
        self._timer.stop()
        self._process = None
        if p.state() == QProcess.ProcessState.NotRunning:
            p.deleteLater()
        else:
            p.finished.connect(p.deleteLater)
            p.kill()
            if p.state() == QProcess.ProcessState.NotRunning:
                p.deleteLater()

    def _complete(self, p, result):
        if p is not self._process:
            return
        self._release(p)
        self.completed.emit(result)

    def cancel(self):
        """Discard a pending read/key event without notifying a closing window."""
        p = self._process
        if p is not None:
            self._release(p)
