"""Package manager for the selected Android TV (user 0)."""
from PySide6.QtCore import QProcess, QTimer, Qt, QSize
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QListWidget, QListWidgetItem, QListView, QStackedWidget, QGridLayout, QFrame,
)
from ui.chrome import QMessageBox
from ui.cinema import panel, AppTileDelegate, app_name, app_icon_name
from ui.obsidian import ResponsiveRow, icon
from core.apps import INVENTORY, verification_read, action_args, policy_confirmed_args, action_result
from core.adb import result_from_output
from core.capabilities import detect_inventory_capabilities, default_capabilities
from dataclasses import replace
from core.device_policy import observation_hint, record_observation, DevicePolicy, policy_read, split_policy

READ_ONLY = 'Solo lectura. No se ha verificado el permiso para modificar aplicaciones.'


class AppsDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.device_policy = DevicePolicy()
        self.capabilities = default_capabilities()
        self.packages = []
        self.operation = None
        self.timed_out = False
        self.pending_action = None
        self.setProperty('appsSurface', True)
        # Prefer the variable text face installed in Windows 11. The fallback
        # avoids a missing-font substitution on older Windows and Linux.
        families = QFontDatabase().families()
        font = next((name for name in ('Segoe UI Variable Text', 'Segoe UI Variable', 'Segoe UI', 'DejaVu Sans')
                     if name in families), self.font().family())
        if font in families:
            self.setStyleSheet('QDialog[appsSurface="true"], QDialog[appsSurface="true"] QWidget { font-family: "' + font + '"; }')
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
        self.search.setObjectName('appSearch')
        self.search.addAction(icon('search'), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText('Buscar aplicación o paquete…')
        self.filter = QComboBox()
        self.filter.setObjectName('appFilter')
        self.filter.addItems(['Todas', 'De usuario', 'Del sistema', 'Desactivadas', 'Protegidas', 'Multimedia del sistema'])
        self.filter.setMinimumWidth(140)
        self.refresh_button = QPushButton(icon('refresh'), 'Actualizar')
        self.refresh_button.setObjectName('appToolbarAction')
        self.refresh_button.setIconSize(QSize(18,18))
        tools.addWidget(self.search, 1)
        tools.addWidget(self.filter)
        tools.addWidget(self.refresh_button)
        self.view_button = QPushButton(icon('list'), 'Ver lista')
        self.view_button.setObjectName('appToolbarAction')
        self.view_button.setIconSize(QSize(18,18))
        self.view_button.setAutoDefault(False)
        tools.addWidget(self.view_button)
        layout.addLayout(tools)
        frame, content = panel()
        counts = QHBoxLayout()
        self.count = QLabel('Sin inventario')
        self.count.setObjectName('cardTitle')
        counts.addWidget(self.count, 1)
        self.inventory_summary = QLabel('—')
        self.inventory_summary.setObjectName('muted')
        self.inventory_summary.setWordWrap(True)
        counts.addWidget(self.inventory_summary)
        content.addLayout(counts)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['Paquete', 'Tipo', 'Estado', 'Protección'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, 4):
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setObjectName('cinemaTable')
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(35)
        self.gallery = QListWidget()
        self.gallery.setObjectName('cinemaGallery')
        self.gallery.setViewMode(QListView.ViewMode.IconMode)
        self.gallery.setFlow(QListView.Flow.LeftToRight)
        self.gallery.setResizeMode(QListView.ResizeMode.Adjust)
        self.gallery.setMovement(QListView.Movement.Static)
        self.gallery.setWrapping(True)
        self.gallery.setUniformItemSizes(True)
        self.gallery.setGridSize(QSize(190, 110))
        self.gallery.setItemDelegate(AppTileDelegate(self.gallery))
        self.gallery.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.views = QStackedWidget()
        self.views.setObjectName('transparentPanel')
        self.views.addWidget(self.gallery)
        self.views.addWidget(self.table)
        self.views.setMinimumHeight(275)
        content.addWidget(self.views, 1)
        inspector, inspect = panel('Aplicación seleccionada', 'apps')
        inspect.setSpacing(10)
        profile = QHBoxLayout()
        profile.setSpacing(10)
        self.app_emblem = QLabel()
        self.app_emblem.setObjectName('appSelectedIcon')
        self.app_emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.app_emblem.setFixedSize(48, 48)
        self.app_emblem.setPixmap(icon('apps').pixmap(QSize(28,28)))
        profile.addWidget(self.app_emblem)
        self.app_heading = QLabel('Sin selección')
        self.app_heading.setObjectName('appSelectedName')
        self.app_heading.setWordWrap(True)
        self.app_heading.setTextFormat(Qt.TextFormat.PlainText)
        profile.addWidget(self.app_heading, 1)
        inspect.addLayout(profile)
        badges = QHBoxLayout()
        badges.setSpacing(6)
        self.app_status = QLabel('—')
        self.app_status.setObjectName('appStatusBadge')
        self.app_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.app_status.setToolTip('Habilitada no significa que se esté ejecutando.')
        self.app_scope = QLabel('Sin selección')
        self.app_scope.setObjectName('appScopeBadge')
        self.app_scope.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.app_scope.setWordWrap(True)
        badges.addWidget(self.app_status)
        badges.addWidget(self.app_scope)
        badges.addStretch()
        inspect.addLayout(badges)

        def field(title, initial):
            row = QFrame()
            row.setObjectName('appInfoRow')
            body = QVBoxLayout(row)
            body.setContentsMargins(10, 7, 10, 7)
            body.setSpacing(3)
            caption = QLabel(title)
            caption.setObjectName('appFieldTitle')
            body.addWidget(caption)
            value = QLabel(initial)
            value.setObjectName('appFieldValue')
            value.setWordWrap(True)
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            body.addWidget(value)
            inspect.addWidget(row)
            return value

        self.app_detail = field('Paquete Android', 'Selecciona una aplicación.')
        self.app_type = field('Tipo de aplicación', '—')
        self.app_hint = QLabel('Selecciona una app para ver las acciones disponibles.')
        self.app_hint.setObjectName('muted')
        self.app_hint.setWordWrap(True)
        self.app_hint.setTextFormat(Qt.TextFormat.PlainText)
        inspect.addWidget(self.app_hint)
        actions = QGridLayout()
        actions.setSpacing(7)
        self.buttons = {}
        for i, (action, label) in enumerate([('stop','Detener'), ('disable','Desactivar'), ('enable','Activar'), ('uninstall','Desinstalar')]):
            button = QPushButton(icon(action), label)
            button.setAutoDefault(False)
            button.setIconSize(QSize(19,19))
            button.setObjectName('appDanger' if action == 'uninstall' else 'appAction')
            button.clicked.connect(lambda checked=False, a=action: self.request_action(a))
            self.buttons[action] = button
            actions.addWidget(button, i//2, i%2)
        inspect.addLayout(actions)
        inspect.addStretch(1)
        inspector.setMinimumWidth(292)
        browser = ResponsiveRow(threshold=840)
        browser.add(frame, 3)
        browser.add(inspector, 1)
        layout.addWidget(browser, 1)
        note = QLabel('Consultar paquetes no autoriza cambios. Los componentes esenciales, los launchers '
                      'y Moonlight permanecen protegidos.')
        note.setObjectName('muted')
        note.setWordWrap(True)
        safety, safety_box = panel('Protección de aplicaciones', 'shield', radius=13)
        safety_box.addWidget(note)
        layout.addWidget(safety)
        self.status = QLabel('Preparando inventario…')
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        footer = QHBoxLayout()
        footer.addWidget(self.status, 1)
        close = QPushButton('Volver al Dashboard')
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        footer.addWidget(close)
        layout.addLayout(footer)
        self.process = QProcess(self)
        self.process.finished.connect(self.on_finished)
        self.process.errorOccurred.connect(self.on_error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.on_timeout)
        self.search.textChanged.connect(self.render)
        self.filter.currentIndexChanged.connect(self.render)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.gallery.itemSelectionChanged.connect(self.update_buttons)
        self.view_button.clicked.connect(self.change_view)
        self.refresh_button.clicked.connect(self.refresh)
        self.update_buttons()
        QTimer.singleShot(0, self.refresh)

    def change_view(self):
        selected = self.selected()
        index = 1 - self.views.currentIndex()
        self.views.setCurrentIndex(index)
        self.view_button.setText('Ver mosaicos' if index else 'Ver lista')
        self.view_button.setIcon(icon('apps' if index else 'list'))
        if not selected:
            self.table.clearSelection()
            self.gallery.clearSelection()
        if selected:
            for row in range(self.gallery.count()):
                if self.gallery.item(row).data(Qt.ItemDataRole.UserRole) == selected.name:
                    if index:
                        self.table.selectRow(row)
                    else:
                        self.gallery.setCurrentRow(row)
                    break
        self.update_buttons()

    def selected(self):
        if self.views.currentIndex() == 0:
            item = self.gallery.currentItem()
            name = item.data(Qt.ItemDataRole.UserRole) if item and item.isSelected() else None
            return next((p for p in self.packages if p.name == name), None)
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        name = item.text() if item and self.table.selectedItems() else None
        return next((p for p in self.packages if p.name == name), None)

    def render(self, *_):
        old = self.selected()
        query = self.search.text().strip().casefold()
        mode = self.filter.currentIndex()
        visible = [p for p in self.packages if (query in p.name.casefold() or query in app_name(p.name).casefold()) and (
            mode == 0 or (mode == 1 and not p.system) or (mode == 2 and p.system) or
            (mode == 3 and p.disabled) or (mode == 4 and not p.editable) or (mode == 5 and p.scope == 'media'))]
        # Installed streaming shortcuts first, then the complete actual inventory.
        favorites = {'com.netflix.ninja': 0, 'com.google.android.youtube.tv': 1,
                     'com.amazon.amazonvideo.livingroom': 2}
        visible.sort(key=lambda p: (favorites.get(p.name, 3), p.name.casefold()))
        self.gallery.blockSignals(True)
        self.gallery.clear()
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(visible))
        policy = self.device_policy
        for row, p in enumerate(visible):
            access = {'user': 'Editable', 'media': 'Gestión limitada', 'protected': 'Solo lectura'}[p.scope]
            if not policy.allow_package_changes:
                access = 'Protegida' if not p.editable else 'Solo lectura'
            status = ('Desactivada' if p.disabled else 'Activada') + (' · ' + access if access != 'Editable' else '')
            tile = QListWidgetItem(app_name(p.name))
            tile.setData(Qt.ItemDataRole.UserRole, p.name)
            tile.setData(Qt.ItemDataRole.UserRole + 1, status)
            tile.setToolTip(p.name + ' · ' + status)
            self.gallery.addItem(tile)
            for col, value in enumerate((p.name, 'Sistema' if p.system else 'Usuario',
                                         'Desactivada' if p.disabled else 'Activada',
                                         access)):
                item = QTableWidgetItem(value)
                self.table.setItem(row, col, item)
            if old and p.name == old.name:
                self.table.selectRow(row)
                self.gallery.setCurrentRow(row)
        self.gallery.blockSignals(False)
        self.table.blockSignals(False)
        self.count.setText(f'{len(visible)} de {len(self.packages)} paquetes')
        self.inventory_summary.setText(f'{sum(not p.system for p in self.packages)} de usuario  ·  {sum(p.disabled for p in self.packages)} desactivadas')
        self.update_buttons()

    def update_buttons(self):
        p = self.selected()
        if p is None:
            self.app_heading.setText('Sin selección')
            self.app_emblem.setPixmap(icon('apps').pixmap(QSize(28,28)))
            self.app_detail.setText('Selecciona una aplicación.')
            self.app_type.setText('—')
            self.app_status.setText('—')
            self.app_scope.setText('Sin selección')
            self.app_hint.setText('Selecciona una app para ver las acciones disponibles.')
            self.app_status.setStyleSheet('')
            self.app_scope.setStyleSheet('')
        else:
            self.app_heading.setText(app_name(p.name))
            self.app_emblem.setPixmap(icon(app_icon_name(p.name)).pixmap(QSize(28,28)))
            self.app_detail.setText(p.name)
            self.app_type.setText('Aplicación del sistema' if p.system else 'Aplicación de usuario')
            self.app_status.setText('Desactivada' if p.disabled else 'Activada')
            self.app_status.setStyleSheet('color: #f4d2a1; border-color: #b99770;' if p.disabled else
                                          'color: #c8f2d4; border-color: #69a987;')
            self.app_scope.setText({'user':'Editable', 'media':'Gestión limitada', 'protected':'Protegida'}[p.scope])
            self.app_scope.setStyleSheet('color: #f1c9e0;' if p.scope == 'media' else
                                         'color: #e2d6e0;' if p.scope == 'protected' else 'color: #c8f2d4;')
            self.app_hint.setText({
                'protected': 'Solo lectura por seguridad. No se permite modificar este paquete.',
                'media': 'Puedes detenerla, activarla o desactivarla. No se permite desinstalarla.',
                'user': 'Desactivar conserva los datos. Desinstalar puede borrarlos.',
            }[p.scope])
            if p.editable and not any(self.device_policy.permits(a) and p.can_apply(a) for a in p.permissions):
                self.app_scope.setText('Solo lectura')
                self.app_scope.setStyleSheet('')
                self.app_hint.setText(READ_ONLY)
        for action, button in self.buttons.items():
            allowed = bool(
                self.device_policy.permits(action)
                and self.operation is None
                and p is not None
                and p.can_apply(action)
            )
            button.setEnabled(allowed)
            if self.operation:
                tooltip = 'Espera a que termine la operación actual.'
            elif not p:
                tooltip = 'Selecciona una aplicación.'
            elif action not in p.permissions:
                tooltip = 'Acción bloqueada por las reglas de protección.'
            elif not self.device_policy.permits(action):
                tooltip = READ_ONLY
            elif not allowed:
                tooltip = 'No disponible en el estado actual.'
            else:
                tooltip = button.text() + ' la aplicación seleccionada. ' + observation_hint(self.device_policy.identity, action, p.name)
            button.setToolTip(tooltip)
        self.refresh_button.setEnabled(self.operation is None)

    def set_status(self, text, color='#94a3b8'):
        self.status.setStyleSheet(f'color: {color};')
        self.status.setText(text)

    def start(self, operation, args):
        if self.operation is not None:
            return
        if operation in ('inventory', 'preflight', 'verify'):
            query = verification_read(*self.pending_action) if operation == 'verify' and self.pending_action else INVENTORY
            if args != ['-s', self.serial, 'shell', policy_read(query)]:
                return
        else:
            if not self.pending_action or operation != self.pending_action[1]:
                return
            if args != policy_confirmed_args(self.serial, self.pending_action[0], self.packages,
                                             operation, self.device_policy):
                return
        self.operation = operation
        self.timed_out = False
        self.update_buttons()
        self.timeout.start(25000)
        self.process.start(self.adb, args)

    def refresh(self):
        if self.operation is not None:
            return
        self.device_policy = DevicePolicy()
        self.capabilities = default_capabilities()
        self.packages = []
        self.render()
        self.set_status('Consultando paquetes…')
        self.start('inventory', ['-s', self.serial, 'shell', policy_read(INVENTORY)])

    def request_action(self, action):
        p = self.selected()
        if (
            not self.device_policy.permits(action)
            or self.operation is not None
            or p is None
            or not p.can_apply(action)
        ):
            return
        message = {
            'stop': 'Detener cerrará la aplicación si está abierta. Podrás volver a abrirla.',
            'disable': 'Desactivar oculta o inhabilita la aplicación para el usuario 0. No borra sus datos y se puede revertir con Activar.',
            'enable': 'Activar volverá a habilitar esta aplicación para el usuario 0.',
            'uninstall': 'Desinstalar para el usuario 0 puede borrar sus datos y ajustes. Quizá debas instalarla de nuevo.',
        }[action]
        if p.scope == 'media':
            message += '\n\nEs una aplicación multimedia del sistema. No se eliminará del sistema.'
        answer = QMessageBox.question(self, 'Confirmar operación', f'{app_name(p.name)} · {p.name}\n\n{message}\n\n¿Continuar?',
                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            action_args(self.serial, p, action)
        except ValueError as error:
            self.set_status(str(error), '#f87171')
            return
        # Read the actual inventory again before any write; HOME/system/state
        # may have changed while the confirmation was open.
        self.pending_action = (p, action)
        self.set_status(f'Verificando permisos y estado de {app_name(p.name)}…')
        self.start('preflight', ['-s', self.serial, 'shell', policy_read(INVENTORY)])

    def on_timeout(self):
        self.timed_out = True
        self.process.kill()

    def fail(self, message):
        self.timeout.stop()
        self.operation = None
        self.pending_action = None
        self.device_policy = DevicePolicy()
        self.capabilities = default_capabilities()
        self.packages = []
        self.render()
        self.set_status(message + ' Actualiza el inventario antes de continuar.', '#f87171')

    def on_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.fail('No se pudo ejecutar ADB: ' + self.process.errorString())

    def on_finished(self, code, exit_status):
        raw_out = bytes(self.process.readAllStandardOutput())
        raw_err = bytes(self.process.readAllStandardError())
        operation = self.operation
        self.timeout.stop()
        self.operation = None
        if operation is None:
            return
        result = result_from_output(raw_out, raw_err, code, exit_status == QProcess.ExitStatus.NormalExit)
        if self.timed_out or not result.ok:
            self.fail('Tiempo de espera agotado. No se confirmó el estado.' if self.timed_out else 'No se pudo confirmar el resultado de ADB.')
            return
        if operation in ('inventory', 'preflight', 'verify'):
            try:
                body, policy = split_policy(result.text)
                if operation != 'inventory' and policy.identity != self.device_policy.identity:
                    raise ValueError('Cambió la identidad o la autorización del dispositivo.')
                body, _, evidence = body.partition("@@STOP@@")
                self.device_policy = policy
                self.packages, self.capabilities = detect_inventory_capabilities(
                    body, self.capabilities
                )
                self.packages = [replace(p, protected=True) if p.name in policy.protected else p
                                 for p in self.packages]
            except ValueError as error:
                self.fail(str(error))
                return
            self.render()
            if operation == 'preflight' and self.pending_action:
                baseline, action = self.pending_action
                try:
                    args = policy_confirmed_args(
                        self.serial,
                        baseline,
                        self.packages,
                        action,
                        self.device_policy,
                    )
                except ValueError as error:
                    self.pending_action = None
                    self.set_status(str(error), '#f87171')
                    return
                self.set_status(f'Ejecutando: {app_name(baseline.name)}…')
                self.start(action, args)
            elif operation == 'verify' and self.pending_action:
                baseline, action = self.pending_action
                self.pending_action = None
                message, ok = action_result(self.packages, baseline.name, action, evidence)
                if ok:
                    record_observation(policy.identity, action, baseline.name)
                self.set_status(message, '#4ade80' if ok else '#fbbf24')
            else:
                self.pending_action = None
                self.set_status('Inventario actualizado. ' + ('Cada acción requiere confirmación.' if self.device_policy.allow_package_changes else READ_ONLY), '#4ade80')
        else:
            combined = (result.text + '\n' + result.error_text).strip()
            if any(word in combined.casefold() for word in ('failure', 'exception', 'error', 'not allowed', 'denied')):
                self.fail(combined)
                return
            self.set_status('Comando recibido. Verificando el inventario de la TV…')
            self.start('verify', ['-s', self.serial, 'shell', policy_read(verification_read(*self.pending_action))])

    def done(self, result):
        if self.operation not in (None, 'inventory'):
            return
        self.timeout.stop()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.blockSignals(True)
            self.process.kill()
            self.process.waitForFinished(1000)
        super().done(result)
