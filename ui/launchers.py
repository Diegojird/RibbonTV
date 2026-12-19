"""Launcher inventory and guided Google/Projectivy switch."""
from PySide6.QtCore import QThread, Signal, QTimer, Qt, QProcess, Slot
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                              QPlainTextEdit, QApplication, QFrame, QSizePolicy, QWidget)
from ui.chrome import QMessageBox
from ui.cinema import panel
from PySide6.QtGui import QPixmap
from ui.obsidian import ASSETS, picture, glyph, ResponsiveRow, icon
from core.device_policy import observation_hint, record_observation, DevicePolicy, policy_read, split_policy, require_permission
from core.launchers import (GOOGLE, PROJECTIVY, ORIGINAL, ALTERNATIVE, canonical,
                            inspect, switch, run_shell, can_restore, DISABLE_GOOGLE, ROLE_READ, GOOGLE_READ, INVENTORY_COMMANDS, LAUNCHER_READ, parse_launcher_inventory, discovered_launchers)


class LauncherWorker(QThread):
    result = Signal(object, str)
    failed = Signal(str)

    def __init__(self, adb, serial, state=None, target=None, parent=None, restore=False):
        super().__init__(parent)
        self.restore = restore
        self.adb, self.serial, self.state, self.target = adb, serial, state, target

    def run(self):
        def command(cmd):
            if cmd not in (*INVENTORY_COMMANDS, ROLE_READ, GOOGLE_READ):
                require_permission(lambda probe: run_shell(self.adb, self.serial, probe),
                                   self.state.identity, 'launcher')
                if cmd == DISABLE_GOOGLE or cmd.startswith('pm enable '):
                    require_permission(lambda probe: run_shell(self.adb, self.serial, probe),
                                       self.state.identity, 'disable')
            return run_shell(self.adb, self.serial, cmd)
        try:
            if self.target:
                state, message = switch(command, self.state, self.target, backed=True, restore=self.restore)
                state = parse_launcher_inventory(run_shell(self.adb, self.serial, LAUNCHER_READ))
                if state.identity != self.state.identity or state.current != canonical(self.target):
                    raise RuntimeError('No se confirmó el inicio tras actualizar el inventario.')
                record_observation(state.identity, self.target)
            else:
                state, message = inspect(command), 'Inventario actualizado. No se modificó nada.'
            self.result.emit(state, message)
        except Exception as exc:
            self.failed.emit(str(exc))


class LauncherArt(QLabel):
    def __init__(self, filename):
        super().__init__()
        self.source=QPixmap(str(ASSETS/filename))
        self.setObjectName('launcherPhoto')
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(145)
        self.setMaximumHeight(235)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Expanding)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not self.source.isNull():
            self.setPixmap(self.source.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation))


class LaunchersDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.device_policy = DevicePolicy()
        self.state = None
        self.worker = None
        self.read_process = None
        self.read_timer = QTimer(self)
        self.read_timer.setSingleShot(True)
        self.read_timer.timeout.connect(self.read_timeout)
        self.setWindowTitle('RibbonTV | Administrador de launchers')
        self.resize(820, 610)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        title = QLabel('Administrador de launchers')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        layout.addWidget(QLabel(f'Dispositivo: {serial} · Usuario Android 0'))
        current, current_layout = panel('Inicio predeterminado', 'home', radius=15)
        self.home = QLabel('—')
        self.home.setWordWrap(True)
        self.home.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.home.setObjectName('cinemaValue')
        current_layout.addWidget(self.home)
        layout.addWidget(current)
        choices = ResponsiveRow(threshold=670)
        self.launcher_cards = []
        self.launcher_states = []
        self.launcher_actions = []
        for name, graphic in (('Projectivy','launchers'), ('Android TV (Google)','home')):
            card, card_layout = panel(radius=20)
            splash=LauncherArt('obsidian-tv.png' if name=='Projectivy' else 'launcher-night.png')
            card_layout.addWidget(splash,1)
            art_note=QLabel('Vista ilustrativa')
            art_note.setObjectName('muted')
            art_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card_layout.addWidget(art_note)
            name_row=QHBoxLayout()
            name_row.addWidget(glyph(graphic,25))
            heading=QLabel(name)
            heading.setObjectName('cinemaHeading')
            heading.setWordWrap(True)
            name_row.addWidget(heading,1)
            state_label=QLabel('Sin verificar')
            state_label.setObjectName('cinemaLauncherState')
            state_label.setWordWrap(True)
            name_row.addWidget(state_label)
            card_layout.addLayout(name_row)
            action_row = QHBoxLayout()
            card_layout.addLayout(action_row)
            self.launcher_actions.append(action_row)
            self.launcher_cards.append(card)
            self.launcher_states.append(state_label)
            choices.add(card, 1)
        layout.addWidget(choices)
        self.extra_cards=QVBoxLayout()
        layout.addLayout(self.extra_cards)
        details, details_layout = panel('Inventario HOME', 'launchers')
        self.inventory = QPlainTextEdit()
        self.inventory.setReadOnly(True)
        self.inventory.setPlaceholderText('Consultando interfaces HOME…')
        self.inventory.setMinimumHeight(93)
        self.inventory.setMaximumHeight(115)
        self.inventory.setObjectName('readableInventory')
        self.inventory.hide()
        details_layout.addWidget(self.inventory, 1)
        self.inventory_toggle=QPushButton('Mostrar detalles ▾')
        self.inventory_toggle.setCheckable(True)
        self.inventory_toggle.toggled.connect(self.inventory.setVisible)
        self.inventory_toggle.toggled.connect(lambda on:self.inventory_toggle.setText('Ocultar detalles ▴' if on else 'Mostrar detalles ▾'))
        details_layout.itemAt(0).layout().addWidget(self.inventory_toggle)
        layout.addWidget(details)
        row = QHBoxLayout()
        self.projectivy = QPushButton('Usar Projectivy')
        self.original = QPushButton('Restaurar inicio Google')
        self.refresh_button = QPushButton('Actualizar inventario')
        for button in (self.projectivy, self.original, self.refresh_button):
            button.setAutoDefault(False)
        self.launcher_actions[0].addWidget(self.projectivy)
        self.launcher_actions[1].addWidget(self.original)
        self.refresh_button.setIcon(icon('refresh'))
        details_layout.itemAt(0).layout().addWidget(self.refresh_button)
        note = QLabel('La consulta de actividades HOME permite identificar el inicio actual. '
                      'Cambiarlo requiere autorización verificada para este dispositivo.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        safety, safety_layout = panel('Seguridad del cambio', 'shield', radius=14)
        safety_layout.addWidget(note)
        recovery_header = QLabel('Emergencia en la misma TV (ADB)')
        recovery_header.setObjectName('cardTitle')
        safety_layout.addWidget(recovery_header)
        recovery = QFrame()
        recovery.setObjectName('infoRow')
        recovery_row = QHBoxLayout(recovery)
        recovery_row.setContentsMargins(10, 6, 10, 6)
        self.recovery_command = 'adb shell pm enable --user 0 com.google.android.tvlauncher'
        recovery_text = QLabel(self.recovery_command)
        recovery_text.setWordWrap(True)
        recovery_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        recovery_row.addWidget(recovery_text, 1)
        copy = QPushButton('Copiar')
        copy.setAutoDefault(False)
        def copy_recovery():
            QApplication.clipboard().setText(self.recovery_command)
            copy.setText('Copiado')
            copy_timer.start(1400)
        copy_timer = QTimer(copy)
        copy_timer.setSingleShot(True)
        copy_timer.timeout.connect(lambda: copy.setText('Copiar'))
        copy.clicked.connect(copy_recovery)
        recovery_row.addWidget(copy)
        safety_layout.addWidget(recovery)
        safety_toggle=QPushButton('Seguridad y recuperación ▾')
        safety_toggle.setCheckable(True)
        safety_toggle.toggled.connect(safety.setVisible)
        safety_toggle.toggled.connect(lambda on:safety_toggle.setText('Seguridad y recuperación ▴' if on else 'Seguridad y recuperación ▾'))
        safety.hide()
        layout.addWidget(safety_toggle)
        layout.addWidget(safety)
        self.status = QLabel('Leyendo configuración…')
        self.status.setWordWrap(True)
        footer = QHBoxLayout()
        footer.addWidget(self.status, 1)
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        self.close_button.clicked.connect(self.reject)
        self.refresh_button.clicked.connect(lambda: self.start())
        self.projectivy.clicked.connect(lambda: self.request(ALTERNATIVE))
        self.original.clicked.connect(lambda: self.request(ORIGINAL))
        self.controls()
        QTimer.singleShot(0, self.start)

    def controls(self):
        idle = self.worker is None and self.read_process is None
        state = self.state
        ready = bool(self.device_policy.allow_launcher_changes and idle and state and state.supported and {GOOGLE, PROJECTIVY} <= state.installed
                     and {canonical(ORIGINAL), canonical(ALTERNATIVE)} <= set(state.all_homes or state.homes))
        needs_restore = bool(state and GOOGLE not in state.disabled and can_restore(state.identity))
        self.projectivy.setEnabled(bool(ready and (not needs_restore or self.device_policy.permits('disable')) and (needs_restore or state.current != canonical(ALTERNATIVE)) and
                                        PROJECTIVY not in state.disabled and canonical(ALTERNATIVE) in state.homes))
        self.original.setEnabled(bool(ready and state.current != canonical(ORIGINAL) and (GOOGLE not in state.disabled or self.device_policy.permits('disable'))))
        self.refresh_button.setEnabled(idle)
        self.close_button.setEnabled(self.worker is None)
        self.close_button.setText("Cancelar lectura y volver" if self.read_process is not None else "Volver al Dashboard")

    def request(self, target):
        if not self.device_policy.allow_launcher_changes:
            return
        if self.worker or self.read_process is not None or not self.state or not self.state.supported:
            return
        if target not in (ORIGINAL, ALTERNATIVE) or not (
                self.projectivy if target == ALTERNATIVE else self.original).isEnabled():
            return
        text = ('Se abrirá Projectivy y se solicitará seleccionarlo como inicio. Google seguirá habilitado.' if target == ALTERNATIVE else
                'Se reactivará el launcher original de Google si está desactivado y se seleccionará como inicio. '
                'Projectivy permanecerá instalado.')
        restore = target == ALTERNATIVE and can_restore(self.state.identity)
        if restore:
            text = ('¿Restaurar el inicio guardado? Se comprobará Projectivy y se devolverá Google '
                    'al estado desactivado que tenía antes del cambio. Si falla, revisa el inicio con ADB.')
        elif target == ORIGINAL and GOOGLE in self.state.disabled:
            text += ' Se guardará el estado de inicio para poder volver a Projectivy.'
        if QMessageBox.question(self, 'Confirmar cambio de inicio', text,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.start(target, restore=restore)

    def start(self, target=None, *, restore=False):
        if target is not None and not self.device_policy.allow_launcher_changes:
            return
        if self.worker is not None or self.read_process is not None:
            return
        self.status.setText('Verificando y cambiando inicio…' if target else 'Leyendo inventario…')
        self.status.setStyleSheet('color: #94a3b8;')
        if target is None:
            self.state = None
            self.clear_extra()
            for card in self.launcher_cards:
                card.setProperty('activeLauncher',False)
                card.update()
            for label in self.launcher_states:
                label.setText('Consultando…')
                label.setStyleSheet('')
            try:
                process = QProcess(self)
                self.read_process = process
                process.finished.connect(self.read_completed)
                process.errorOccurred.connect(self.read_error)
                self.controls()
                self.read_timer.start(15000)
                process.start(self.adb, ['-s', self.serial, 'shell', policy_read(LAUNCHER_READ)])
            except Exception as exc:
                self.end_read(kill=True)
                self.failure(str(exc))
                self.controls()
            return
        try:
            worker = LauncherWorker(self.adb, self.serial, self.state, target, self, restore=restore)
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
            body, policy = split_policy(out)
            state = parse_launcher_inventory(body)
            self.device_policy = policy.bound(state.identity)
            self.display(state, 'Inventario actualizado. No se modificó nada.')
        except Exception as exc:
            self.failure(str(exc))
        finally:
            self.end_read()
            self.controls()

    def display(self, state, message):
        self.state = state
        self.projectivy.setToolTip(observation_hint(state.identity, ALTERNATIVE))
        self.original.setToolTip(observation_hint(state.identity, ORIGINAL))
        active_pkg=state.current.split('/')[0] if state.current else None
        self.home.setText({PROJECTIVY:'Projectivy',GOOGLE:'Android TV (Google)'}.get(active_pkg,active_pkg or 'No determinado'))
        self.home.setToolTip(state.current or 'No determinado')
        recovery = GOOGLE not in state.disabled and can_restore(state.identity)
        self.projectivy.setText('Restaurar Projectivy' if recovery else 'En uso' if active_pkg == PROJECTIVY else 'Usar Projectivy')
        self.original.setText('En uso' if active_pkg==GOOGLE else 'Restaurar inicio Google')
        for card,label,package,target in zip(self.launcher_cards,self.launcher_states,(PROJECTIVY,GOOGLE),(ALTERNATIVE,ORIGINAL)):
            active = active_pkg == package
            card.setProperty('activeLauncher',active)
            card.update()
            installed = package in state.installed
            text = 'Actual · activo' if active else ('No instalado' if not installed else 'Desactivado' if package in state.disabled else 'Disponible')
            label.setText(text)
            label.setStyleSheet('color: #b6edc7;' if active else 'color: #d8c5d2;')
        self.clear_extra()
        for package in discovered_launchers(state):
            card,box=panel(package,'launchers',radius=14)
            card.setProperty('activeLauncher',package==active_pkg)
            status=QLabel(('Actual · activo' if package==active_pkg else 'Desactivado' if package in state.disabled else 'Disponible')+' · Solo lectura')
            status.setWordWrap(True)
            box.addWidget(status)
            self.extra_cards.addWidget(card)
        lines = []
        for pkg, label in ((GOOGLE, 'Google Android TV'), (PROJECTIVY, 'Projectivy')):
            status = ('No instalado' if pkg not in state.installed else 'Desactivado' if pkg in state.disabled else 'Activado')
            lines.append(f'{label}: {status}')
        lines.extend(['', 'Actividades HOME habilitadas:', *('• ' + home for home in state.homes),
                      '', 'Otras actividades HOME detectadas:', *('• '+home for home in state.all_homes if home not in state.homes)])
        self.inventory.setPlainText('\n'.join(lines))
        if state.supported and not self.device_policy.allow_launcher_changes:
            message += ' Solo lectura. No se ha verificado el permiso para cambiar el inicio.'
        self.status.setText(message if state.supported else message + ' Identidad, usuario o launcher no compatible: solo lectura.')
        self.status.setStyleSheet('color: #4ade80;' if state.supported else 'color: #fbbf24;')

    def clear_extra(self):
        while self.extra_cards.count():
            w=self.extra_cards.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()

    def failure(self, message):
        self.state = None
        self.clear_extra()
        for card in self.launcher_cards:
            card.setProperty('activeLauncher',False)
            card.update()
        self.home.setText('Sin verificar')
        for label in self.launcher_states:
            label.setText('Sin verificar')
            label.setStyleSheet('')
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
