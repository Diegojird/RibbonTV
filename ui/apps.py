"""Package manager for the selected Android TV (user 0)."""
from PySide6.QtCore import QProcess, QTimer, Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QMessageBox,
)
from core.apps import INVENTORY, parse_inventory, action_args


class AppsDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.packages = []
        self.operation = None
        self.timed_out = False
        self.notice = ''
        self.setWindowTitle('RibbonTV | Administrador de aplicaciones')
        self.resize(900, 650)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel('Administrador de aplicaciones')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        device = QLabel(f'Dispositivo: {serial} · Usuario Android 0')
        device.setObjectName('muted')
        layout.addWidget(device)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText('Buscar por nombre de paquete (Netflix, etc.)')
        self.filter = QComboBox()
        self.filter.addItems(['Todas', 'De usuario', 'Del sistema', 'Desactivadas', 'Protegidas'])
        self.refresh_button = QPushButton('Actualizar')
        tools.addWidget(self.search, 1)
        tools.addWidget(self.filter)
        tools.addWidget(self.refresh_button)
        layout.addLayout(tools)
        self.count = QLabel('Sin inventario')
        self.count.setObjectName('muted')
        layout.addWidget(self.count)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['Paquete', 'Tipo', 'Estado', 'Protección'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, 4):
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        self.buttons = {}
        for action, label in [('stop','Detener'), ('disable','Desactivar'), ('enable','Activar'), ('uninstall','Desinstalar')]:
            button = QPushButton(label)
            button.setAutoDefault(False)
            if action == 'uninstall':
                button.setObjectName('dangerButton')
            button.clicked.connect(lambda checked=False, a=action: self.request_action(a))
            self.buttons[action] = button
            actions.addWidget(button)
        layout.addLayout(actions)
        note = QLabel('Solo se modifican aplicaciones de usuario no protegidas. Los paquetes del sistema, los launchers y Moonlight se muestran en modo de lectura. Desinstalar puede borrar datos.')
        note.setObjectName('muted')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.status = QLabel('Preparando inventario…')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        close = QPushButton('Volver al Dashboard')
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        layout.addWidget(close)
        self.process = QProcess(self)
        self.process.finished.connect(self.on_finished)
        self.process.errorOccurred.connect(self.on_error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.on_timeout)
        self.search.textChanged.connect(self.render)
        self.filter.currentIndexChanged.connect(self.render)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.refresh_button.clicked.connect(self.refresh)
        self.update_buttons()
        QTimer.singleShot(0, self.refresh)

    def selected(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        name = item.text() if item and self.table.selectedItems() else None
        return next((p for p in self.packages if p.name == name), None)

    def render(self, *_):
        old = self.selected()
        query = self.search.text().strip().casefold()
        mode = self.filter.currentIndex()
        visible = [p for p in self.packages if query in p.name.casefold() and (
            mode == 0 or (mode == 1 and not p.system) or (mode == 2 and p.system) or
            (mode == 3 and p.disabled) or (mode == 4 and not p.editable))]
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(visible))
        for row, p in enumerate(visible):
            for col, value in enumerate((p.name, 'Sistema' if p.system else 'Usuario',
                                         'Desactivada' if p.disabled else 'Activada',
                                         'Solo lectura' if not p.editable else '—')):
                item = QTableWidgetItem(value)
                self.table.setItem(row, col, item)
            if old and p.name == old.name:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        self.count.setText(f'{len(visible)} de {len(self.packages)} paquetes')
        self.update_buttons()

    def update_buttons(self):
        p = self.selected()
        allowed = self.operation is None and p is not None and p.editable
        for action, button in self.buttons.items():
            button.setEnabled(bool(allowed and (action == 'uninstall' or
                              (action == 'enable' and p.disabled) or
                              (action in ('stop','disable') and not p.disabled))))
        self.refresh_button.setEnabled(self.operation is None)

    def set_status(self, text, color='#94a3b8'):
        self.status.setStyleSheet(f'color: {color};')
        self.status.setText(text)

    def start(self, operation, args):
        if self.operation is not None:
            return
        self.operation = operation
        self.timed_out = False
        self.update_buttons()
        self.timeout.start(25000)
        self.process.start(self.adb, args)

    def refresh(self):
        if self.operation is not None:
            return
        self.set_status('Consultando paquetes…')
        self.start('inventory', ['-s', self.serial, 'shell', INVENTORY])

    def request_action(self, action):
        p = self.selected()
        if self.operation is not None or p is None or not p.editable:
            return
        if action in ('disable', 'uninstall'):
            message = ('Desactivar conserva los datos y se puede revertir con Activar.' if action == 'disable'
                       else 'Desinstalar para el usuario 0 puede borrar los datos y ajustes de esta aplicación. Para recuperarla quizá debas instalarla de nuevo.')
            answer = QMessageBox.question(self, 'Confirmar operación', f'{p.name}\n\n{message}\n\n¿Continuar?',
                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            args = action_args(self.serial, p, action)
        except ValueError as error:
            self.set_status(str(error), '#f87171')
            return
        self.notice = ''
        self.set_status(f'Ejecutando: {p.name}…')
        self.start(action, args)

    def on_timeout(self):
        self.timed_out = True
        self.process.kill()

    def fail(self, message):
        self.timeout.stop()
        self.operation = None
        self.notice = ''
        self.packages = []
        self.render()
        self.set_status(message + ' Actualiza el inventario antes de continuar.', '#f87171')

    def on_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.fail('No se pudo ejecutar ADB: ' + self.process.errorString())

    def on_finished(self, code, exit_status):
        out = bytes(self.process.readAllStandardOutput()).decode('utf-8', errors='replace').strip()
        err = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace').strip()
        operation = self.operation
        self.timeout.stop()
        self.operation = None
        if self.timed_out or code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
            self.fail('Tiempo de espera agotado.' if self.timed_out else (err or out or 'Error de ADB.'))
            return
        if operation == 'inventory':
            try:
                self.packages = parse_inventory(out)
            except ValueError as error:
                self.fail(str(error))
                return
            self.render()
            self.set_status(self.notice or 'Inventario actualizado.', '#4ade80')
            self.notice = ''
        else:
            combined = (out + '\n' + err).strip()
            if any(word in combined.casefold() for word in ('failure', 'exception', 'error', 'not allowed', 'denied')):
                self.fail(combined)
                return
            self.notice = 'Comando ejecutado. Inventario actualizado: ' + (out or 'verifica el estado en la tabla.')
            self.refresh()

    def done(self, result):
        self.timeout.stop()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.blockSignals(True)
            self.process.kill()
            self.process.waitForFinished(1000)
        super().done(result)
