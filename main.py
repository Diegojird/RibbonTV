import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QFrame, QProgressBar, QLineEdit,
)

from core.metrics import parse_snapshot, cpu_percent
from core.devices import endpoint, authorized_devices
from ui.remote import RemoteDialog
from ui.apps import AppsDialog
from ui.optimizer import OptimizerDialog
from ui.launchers import LaunchersDialog
from ui.screenshots import ScreenshotsDialog
from ui.backups import BackupsDialog

ROOT = Path(__file__).resolve().parent
SNAPSHOT = (
    'echo @@MODEL@@; getprop ro.product.model; '
    'echo @@BRAND@@; getprop ro.product.manufacturer; '
    'echo @@ANDROID@@; getprop ro.build.version.release; '
    'echo @@CPU@@; cat /proc/stat; '
    'echo @@RAM@@; cat /proc/meminfo; '
    'echo @@DISK@@; df -k /data'
)


def find_adb():
    for path in (ROOT / 'platform-tools' / 'adb.exe',
                 ROOT.parent / 'platform-tools' / 'adb.exe'):
        if path.is_file():
            return str(path)
    return shutil.which('adb')


class MetricCard(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setObjectName('card')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        label = QLabel(title)
        label.setObjectName('cardTitle')
        self.value = QLabel('—')
        self.value.setObjectName('metric')
        self.detail = QLabel('Sin datos')
        self.detail.setWordWrap(True)
        self.detail.setObjectName('muted')
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        for widget in (label, self.value, self.bar, self.detail):
            layout.addWidget(widget)

    def update_metric(self, percent, detail):
        self.value.setText('—' if percent is None else f'{percent:.1f}%')
        self.bar.setValue(0 if percent is None else max(0, min(100, round(percent))))
        self.detail.setText(detail)


class RibbonTV(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('RibbonTV Manager v0.8.0 | Dashboard')
        self.resize(1000, 660)
        self.setMinimumSize(760, 560)
        self.adb = find_adb()
        self.previous_cpu = None
        self.operation = None
        self.timed_out = False
        self.pending_connection = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(18)
        title = QLabel('RibbonTV')
        title.setObjectName('title')
        subtitle = QLabel('Android TV Management Center  /  Dashboard')
        subtitle.setObjectName('muted')
        self.status = QLabel('● Buscando dispositivos...')
        self.status.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.status)

        controls = QHBoxLayout()
        self.devices = QComboBox()
        self.devices.setMinimumWidth(250)
        self.detect_button = QPushButton('Detectar dispositivos')
        self.refresh_button = QPushButton('Actualizar')
        self.refresh_button.setEnabled(False)
        controls.addWidget(self.devices, 1)
        controls.addWidget(self.detect_button)
        controls.addWidget(self.refresh_button)
        layout.addLayout(controls)

        connection = QHBoxLayout()
        self.address = QLineEdit()
        self.address.setPlaceholderText('IP de la TV (ej. 192.168.1.50:5555)')
        self.connect_button = QPushButton('Conectar')
        self.disconnect_button = QPushButton('Desconectar')
        self.disconnect_button.setEnabled(False)
        connection.addWidget(self.address, 1)
        connection.addWidget(self.connect_button)
        connection.addWidget(self.disconnect_button)
        layout.addLayout(connection)
        self.connection_info = QLabel('Conexión directa ADB · Puerto predeterminado: 5555')
        self.connection_info.setObjectName('muted')
        self.connection_info.setWordWrap(True)
        layout.addWidget(self.connection_info)

        self.info = QLabel('Dispositivo: —    |    Android: —')
        self.info.setWordWrap(True)
        self.info.setObjectName('deviceInfo')
        layout.addWidget(self.info)

        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.cpu = MetricCard('CPU')
        self.ram = MetricCard('Memoria RAM')
        self.disk = MetricCard('Almacenamiento')
        for card in (self.cpu, self.ram, self.disk):
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        self.remote_button = QPushButton('Abrir control remoto')
        self.remote_button.setEnabled(False)
        self.remote_button.clicked.connect(self.open_remote)
        modules = QHBoxLayout()
        modules.addWidget(self.remote_button, 1)
        self.apps_button = QPushButton('Administrar aplicaciones')
        self.apps_button.setEnabled(False)
        self.apps_button.clicked.connect(self.open_apps)
        modules.addWidget(self.apps_button, 1)
        self.optimizer_button = QPushButton("Optimizador")
        self.optimizer_button.setEnabled(False)
        self.optimizer_button.clicked.connect(self.open_optimizer)
        modules.addWidget(self.optimizer_button, 1)
        layout.addLayout(modules)
        self.launchers_button = QPushButton('Administrar launchers')
        self.launchers_button.setEnabled(False)
        self.launchers_button.clicked.connect(self.open_launchers)
        extra_modules = QHBoxLayout()
        extra_modules.addWidget(self.launchers_button, 1)
        self.screenshots_button = QPushButton('Capturas de pantalla')
        self.screenshots_button.setEnabled(False)
        self.screenshots_button.clicked.connect(self.open_screenshots)
        extra_modules.addWidget(self.screenshots_button, 1)
        self.backups_button = QPushButton("Respaldo y restauración")
        self.backups_button.setEnabled(False)
        self.backups_button.clicked.connect(self.open_backups)
        extra_modules.addWidget(self.backups_button, 1)
        layout.addLayout(extra_modules)
        layout.addStretch()
        footer = QLabel('Actualización cada 3 segundos · Métricas de solo lectura')
        footer.setObjectName('muted')
        layout.addWidget(footer)

        self.process = QProcess(self)
        self.process.finished.connect(self.on_finished)
        self.process.errorOccurred.connect(self.on_error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.on_timeout)
        self.poll = QTimer(self)
        self.poll.setInterval(3000)
        self.poll.timeout.connect(self.refresh)
        self.detect_button.clicked.connect(self.detect)
        self.refresh_button.clicked.connect(self.refresh)
        self.devices.currentIndexChanged.connect(self.device_changed)
        self.connect_button.clicked.connect(self.connect_tv)
        self.disconnect_button.clicked.connect(self.disconnect_tv)
        self.address.returnPressed.connect(self.connect_tv)
        self.poll.start()
        QTimer.singleShot(0, self.detect)

    def open_backups(self):
        serial = self.devices.currentData()
        if self.operation is not None or not serial or not self.adb:
            return
        self.poll.stop()
        dialog = BackupsDialog(self.adb, serial, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.poll.start()
            self.refresh()

    def open_screenshots(self):
        serial = self.devices.currentData()
        if self.operation is not None or not serial or not self.adb:
            return
        self.poll.stop()
        dialog = ScreenshotsDialog(self.adb, serial, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.poll.start()
            self.refresh()

    def open_launchers(self):
        serial = self.devices.currentData()
        if self.operation is not None or not serial or not self.adb:
            return
        self.poll.stop()
        dialog = LaunchersDialog(self.adb, serial, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.poll.start()
            self.refresh()

    def open_optimizer(self):
        serial = self.devices.currentData()
        if self.operation is not None or not serial or not self.adb:
            return
        self.poll.stop()
        dialog = OptimizerDialog(self.adb, serial, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.poll.start()
            self.refresh()

    def open_apps(self):
        serial = self.devices.currentData()
        if self.operation is not None or not serial or not self.adb:
            return
        self.poll.stop()
        dialog = AppsDialog(self.adb, serial, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.poll.start()
            self.refresh()

    def open_remote(self):
        serial = self.devices.currentData()
        if self.operation is not None or not serial or not self.adb:
            return
        self.poll.stop()
        dialog = RemoteDialog(self.adb, serial, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.poll.start()
            self.refresh()

    def set_status(self, text, color):
        self.status.setText('● ' + text)
        self.status.setStyleSheet(f'color: {color};')

    def clear_metrics(self):
        self.previous_cpu = None
        self.info.setText('Dispositivo: —    |    Android: —')
        for card in (self.cpu, self.ram, self.disk):
            card.update_metric(None, 'Sin datos')

    def start(self, operation, args):
        if self.operation is not None:
            return
        if not self.adb:
            self.set_status('No se encontró ADB. Revisa platform-tools.', '#f87171')
            return
        self.operation = operation
        self.timed_out = False
        self.devices.setEnabled(False)
        self.remote_button.setEnabled(False)
        self.apps_button.setEnabled(False)
        self.optimizer_button.setEnabled(False)
        self.launchers_button.setEnabled(False)
        self.screenshots_button.setEnabled(False)
        self.backups_button.setEnabled(False)
        self.detect_button.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.connect_button.setEnabled(False)
        self.disconnect_button.setEnabled(False)
        self.address.setEnabled(False)
        self.timeout.start(20000 if operation == 'connect' else 10000)
        self.process.start(self.adb, args)

    def detect(self):
        self.start('detect', ['devices', '-l'])

    def connect_tv(self):
        if self.operation is not None:
            return
        try:
            target = endpoint(self.address.text())
        except ValueError:
            self.connection_info.setText('Introduce una IPv4 local válida y, opcionalmente, un puerto (1–65535).')
            return
        if not self.adb:
            self.set_status('No se encontró ADB.', '#f87171')
            return
        self.pending_connection = ('connect', target)
        self.connection_info.setText(f'Conectando a {target}… Acepta la autorización en la TV si aparece.')
        self.start('connect', ['connect', target])

    def disconnect_tv(self):
        if self.operation is not None:
            return
        target = self.devices.currentData()
        if not target or ':' not in target:
            return
        self.pending_connection = ('disconnect', target)
        self.connection_info.setText(f'Desconectando {target}…')
        self.start('disconnect', ['disconnect', target])

    def device_changed(self, _index):
        self.clear_metrics()
        self.refresh_button.setEnabled(bool(self.devices.currentData()))
        self.remote_button.setEnabled(bool(self.devices.currentData()))
        self.apps_button.setEnabled(bool(self.devices.currentData()))
        self.optimizer_button.setEnabled(bool(self.devices.currentData()))
        self.launchers_button.setEnabled(bool(self.devices.currentData()))
        self.screenshots_button.setEnabled(bool(self.devices.currentData()))
        self.backups_button.setEnabled(bool(self.devices.currentData()))
        self.disconnect_button.setEnabled(':' in (self.devices.currentData() or ''))
        self.refresh()

    def refresh(self):
        serial = self.devices.currentData()
        if serial:
            self.start('snapshot', ['-s', serial, 'shell', SNAPSHOT])

    def end_operation(self):
        self.timeout.stop()
        self.operation = None
        self.devices.setEnabled(True)
        self.detect_button.setEnabled(True)
        self.refresh_button.setEnabled(bool(self.devices.currentData()))
        self.remote_button.setEnabled(bool(self.devices.currentData()))
        self.apps_button.setEnabled(bool(self.devices.currentData()))
        self.optimizer_button.setEnabled(bool(self.devices.currentData()))
        self.launchers_button.setEnabled(bool(self.devices.currentData()))
        self.screenshots_button.setEnabled(bool(self.devices.currentData()))
        self.backups_button.setEnabled(bool(self.devices.currentData()))
        self.connect_button.setEnabled(True)
        self.address.setEnabled(True)
        self.disconnect_button.setEnabled(':' in (self.devices.currentData() or ''))

    def on_timeout(self):
        self.timed_out = True
        self.process.kill()

    def on_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.clear_metrics()
            self.set_status('No se pudo ejecutar ADB: ' + self.process.errorString(), '#f87171')
            self.pending_connection = None
            self.end_operation()

    def on_finished(self, code, exit_status):
        output = bytes(self.process.readAllStandardOutput()).decode('utf-8', errors='replace')
        errors = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace')
        operation = self.operation
        self.end_operation()
        if self.timed_out or code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
            self.clear_metrics()
            reason = 'Tiempo de espera agotado' if self.timed_out else (errors.strip() or 'Error de ADB')
            self.set_status(reason, '#f87171')
            if self.pending_connection:
                self.connection_info.setText('No se pudo verificar la conexión: ' + reason)
                self.pending_connection = None
            return
        if operation in ('connect', 'disconnect'):
            self.connection_info.setText((output + errors).strip() or 'Verificando conexión…')
            self.detect()
            return
        if operation == 'detect':
            old = self.devices.currentData()
            found = authorized_devices(output)
            if self.pending_connection:
                action, target = self.pending_connection
                self.pending_connection = None
                if action == 'connect':
                    if target in found:
                        old = target
                        self.connection_info.setText(f'{target}: conectado y autorizado.')
                    else:
                        self.connection_info.setText(f'{target}: sin autorización o sin conexión. Revisa la TV y vuelve a conectar.')
                else:
                    self.connection_info.setText(f'{target}: desconectado de ADB.' if target not in found else f'{target}: sigue conectado.')
            self.devices.blockSignals(True)
            self.devices.clear()
            for serial in found:
                self.devices.addItem(serial, serial)
            if old in found:
                self.devices.setCurrentIndex(found.index(old))
            self.devices.blockSignals(False)
            self.clear_metrics()
            self.refresh_button.setEnabled(bool(found))
            self.remote_button.setEnabled(bool(found))
            self.apps_button.setEnabled(bool(found))
            self.optimizer_button.setEnabled(bool(found))
            self.launchers_button.setEnabled(bool(found))
            self.screenshots_button.setEnabled(bool(found))
            self.backups_button.setEnabled(bool(found))
            self.disconnect_button.setEnabled(':' in (self.devices.currentData() or ''))
            if found:
                self.set_status(f'{len(found)} dispositivo(s) autorizado(s)', '#4ade80')
                self.refresh()
            else:
                self.set_status('Sin dispositivos ADB autorizados', '#f87171')
        elif operation == 'snapshot':
            try:
                data = parse_snapshot(output)
            except (KeyError, IndexError, ValueError, StopIteration):
                self.clear_metrics()
                self.set_status('No se pudieron leer todas las métricas del dispositivo', '#fbbf24')
                return
            cpu = cpu_percent(self.previous_cpu, data.cpu)
            self.previous_cpu = data.cpu
            self.cpu.update_metric(cpu, 'Calculando primera muestra...' if cpu is None else 'Uso entre las últimas dos lecturas')
            used = data.ram_total - data.ram_available
            self.ram.update_metric(100 * used / data.ram_total,
                f'{data.ram_available / 1024:.0f} MiB disponibles de {data.ram_total / 1024:.0f} MiB')
            disk_used = data.disk_total - data.disk_available
            self.disk.update_metric(100 * disk_used / data.disk_total,
                f'{data.disk_available / 1048576:.1f} GiB libres de {data.disk_total / 1048576:.1f} GiB en /data')
            self.info.setText(f'{data.manufacturer} · {data.model}    |    Android {data.android}')
            self.set_status('Dispositivo conectado · Datos actualizados', '#4ade80')

    def closeEvent(self, event):
        self.poll.stop()
        self.timeout.stop()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.blockSignals(True)
            self.process.kill()
            self.process.waitForFinished(1000)
        super().closeEvent(event)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    theme = ROOT / 'theme.qss'
    if theme.is_file():
        app.setStyleSheet(theme.read_text(encoding='utf-8'))
    window = RibbonTV()
    window.show()
    sys.exit(app.exec())
