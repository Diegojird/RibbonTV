"""Virtual remote shared by the dashboard and the dedicated remote page."""
from ui.adb_runner import AdbRunner
from ui.fast_remote import FastKeys
from ui.chrome import QMessageBox
from ui.cinema import CircularPad, panel
from ui.obsidian import icon
from ui.remote_input import NumberPad, TextKeyboard
from PySide6.QtCore import QSettings, Qt, Signal, QSize, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QGridLayout, QLabel, QPushButton,
    QHBoxLayout, QLineEdit, QFormLayout, QDialogButtonBox, QSizePolicy)
from core.remote_capabilities import ADB_KEY_CONTEXT, NATIVE_KEY_CONTEXT
from core.remote import (DEFAULT_SHORTCUTS, CATEGORIES, validate_shortcut,
    resolve_app_args, app_component, launch_app_args, validate_text, text_args, key_args)


def read_shortcuts():
    settings = QSettings('RibbonTV', 'RibbonTV Manager')
    values = []
    for i, default in enumerate(DEFAULT_SHORTCUTS):
        try:
            values.append(validate_shortcut(settings.value(f'remote/slot{i}/label', default[0]),
                                            settings.value(f'remote/slot{i}/package', default[1])))
        except ValueError:
            values.append(default)
    return values


class ShortcutEditor(QDialog):
    def __init__(self, shortcuts, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Editar accesos directos')
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setObjectName('ribbonPrompt')
        self.resize(560, 350)
        layout = QVBoxLayout(self)
        heading=QLabel('Editar accesos directos')
        heading.setObjectName('ribbonPromptTitle')
        layout.addWidget(heading)
        hint = QLabel('Personaliza los tres botones. Usa el nombre del paquete que aparece en Aplicaciones. Los cambios se guardan solo en este equipo.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        form = QFormLayout()
        self.fields = []
        for i, (label, package) in enumerate(shortcuts):
            name, target = QLineEdit(label), QLineEdit(package)
            name.setMaxLength(24)
            form.addRow(f'Botón {i + 1}', name)
            form.addRow('Paquete Android', target)
            self.fields.append((name, target))
        layout.addLayout(form)
        reset = QPushButton('Restaurar Netflix, YouTube y Prime Video')
        reset.clicked.connect(self.reset)
        layout.addWidget(reset)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('Guardar')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancelar')
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def reset(self):
        for (name, package), (n, p) in zip(self.fields, DEFAULT_SHORTCUTS):
            name.setText(n)
            package.setText(p)

    def save(self):
        try:
            values = [validate_shortcut(n.text(), p.text()) for n, p in self.fields]
        except ValueError as exc:
            QMessageBox.warning(self, 'Acceso inválido', str(exc))
            return
        settings = QSettings('RibbonTV', 'RibbonTV Manager')
        for i, (label, package) in enumerate(values):
            settings.setValue(f'remote/slot{i}/label', label)
            settings.setValue(f'remote/slot{i}/package', package)
        settings.sync()
        self.accept()


class RemoteDialog(QDialog):
    text_result = Signal(bool, str)
    activity_changed = Signal()

    def __init__(self, adb, serial, parent=None, compact=False, before_send=None, direct=None, detach=None, before_native=None):
        super().__init__(parent)
        self.adb = adb
        self.serial = serial
        self.before_send = before_send
        self.before_native = before_native
        self.direct = direct
        self.compact = compact
        self.floating = False
        self.passive_diagnostic = ""
        self.fastremote_summary = ""
        self.has_detach = detach is not None
        self.setWindowTitle('RibbonTV | Control remoto')
        self.resize(460, 520)
        self.setModal(not compact)
        self.buttons = []
        self.key_buttons = []
        self.verified_adb_keys = frozenset()
        self.native_keys_observed = False
        self.key_mode = False
        self.action_label = ''
        self.busy = False
        self.aux_dialogs = {}
        self.phase = 'key'
        self.package = None
        self.category_index = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*( (10, 10, 10, 10) if compact else (24, 24, 24, 24)))
        layout.setSpacing(7 if compact else 12)
        self.title = title = QLabel('Control remoto')
        title.setObjectName('cardTitle' if compact else 'remoteTitle')
        title_row = QHBoxLayout()
        title_row.addWidget(title, 1)
        self.connection_indicator = QLabel('●')
        self.connection_indicator.setObjectName('remoteConnectionDot')
        self.connection_indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.connection_indicator.setFixedSize(20, 20)
        self.connection_indicator.setAccessibleName('Estado de conexión')
        title_row.addWidget(self.connection_indicator)
        self.detach_button = QPushButton('Separar ↗')
        self.detach_button.setObjectName('compactRemoteKey')
        self.detach_button.setAutoDefault(False)
        self.detach_button.setToolTip('Abrir un mando flotante independiente del dashboard')
        if detach is not None:
            self.detach_button.clicked.connect(detach)
        else:
            self.detach_button.hide()
        title_row.addWidget(self.detach_button)
        layout.addLayout(title_row)
        self.device = QLabel(self)
        self.device.setObjectName('muted')
        self.device.setWordWrap(True)
        self.device.hide()  # Connection details live in Conexión, not on the remote.
        self.transport_status = QLabel(self)
        self.transport_status.setWordWrap(True)
        self.transport_status.setObjectName('muted')
        self.transport_status.hide()
        transport_row = QHBoxLayout()
        self.connect_native_button = QPushButton('Reconectar')
        self.pair_native_button = QPushButton('Vincular')
        self.mode_button = QPushButton('Usar ADB', self)
        self.mode_button.hide()
        for button in (self.connect_native_button, self.pair_native_button, self.mode_button):
            button.setObjectName('compactRemoteKey')
            button.setAutoDefault(False)
            if button is not self.mode_button:
                transport_row.addWidget(button)
        self.connect_native_button.clicked.connect(lambda: self.direct.reconnect() if self.direct else None)
        self.pair_native_button.clicked.connect(lambda: self.direct.reconnect(pair=True) if self.direct else None)
        self.mode_button.clicked.connect(lambda: self.direct.toggle() if self.direct else None)
        layout.addLayout(transport_row)
        pin_row = QHBoxLayout()
        self.pin_input = QLineEdit()
        self.pin_input.setPlaceholderText('Código de la TV')
        self.pin_input.setMaxLength(6)
        self.pin_button = QPushButton('Aceptar')
        self.pin_button.setObjectName('compactRemoteKey')
        self.pin_button.setAutoDefault(False)
        self.pin_button.clicked.connect(self.submit_native_pin)
        self.pin_input.returnPressed.connect(self.submit_native_pin)
        pin_row.addWidget(self.pin_input, 1)
        pin_row.addWidget(self.pin_button)
        layout.addLayout(pin_row)
        # Same native button signals and repeat timings, new circular geometry.
        direction_pad = CircularPad(174 if compact else 260)
        self.direction_pad = direction_pad
        def connect_key(button, action, label):
            button.remote_action = action
            button.setToolTip({'input':'Abrir selector de entradas de la TV por ADB', 'rewind':'Retroceder','play_pause':'Reproducir / pausar','forward':'Avanzar'}.get(action,label))
            button.base_hint = button.toolTip()
            button.setAutoDefault(False)
            button.pressed.connect(lambda a=action, l=label: self.send(a, l))
            if action in ('up', 'down', 'left', 'right', 'vol_up', 'vol_down'):
                button.setAutoRepeat(True)
                button.setAutoRepeatDelay(350)
                button.setAutoRepeatInterval(140)
            self.key_buttons.append(button)
            self.buttons.append(button)

        for action, button in direction_pad.keys.items():
            connect_key(button, action, button.text())

        def control_row(keys, icon_only=False):
            row = QHBoxLayout()
            row.setSpacing(6)
            for label, action in keys:
                button = QPushButton('' if icon_only else label)
                if icon_only:
                    button.setIcon(icon(action))
                    button.setIconSize(QSize(21 if compact else 25, 21 if compact else 25))
                    button.setAccessibleName(label)
                button.setObjectName('compactRemoteKey' if compact else 'remoteKey')
                button.setMinimumHeight(30 if compact else 43)
                connect_key(button, action, label)
                row.addWidget(button, 1)
            return row

        nav = control_row((('Atrás','back'),('Inicio','home'),('Entradas','input')), icon_only=True)
        volume = control_row((('Vol −','vol_down'),('Silencio','mute'),('Vol +','vol_up')))
        media = control_row((('Retroceder','rewind'), ('Reproducir / pausar','play_pause'),
                             ('Avanzar','forward')), icon_only=True)
        extras = QHBoxLayout()
        self.numbers_button = QPushButton('Números')
        self.numbers_button.setIcon(icon('numpad'))
        self.keyboard_button = QPushButton('Teclado')
        self.keyboard_button.setIcon(icon('keyboard'))
        for button in (self.numbers_button, self.keyboard_button):
            button.setIconSize(QSize(19,19))
        for button in (self.numbers_button, self.keyboard_button):
            button.setObjectName('compactRemoteKey' if compact else 'remoteKey')
            button.setAutoDefault(False)
            button.setMinimumHeight(33 if compact else 43)
            extras.addWidget(button, 1)
        self.numbers_button.clicked.connect(lambda: self.open_aux(NumberPad))
        self.keyboard_button.clicked.connect(lambda: self.open_aux(TextKeyboard))
        if compact:
            layout.addLayout(nav)
            layout.addWidget(direction_pad, 0, Qt.AlignmentFlag.AlignHCenter)
            layout.addLayout(volume)
            layout.addLayout(media)
            layout.addLayout(extras)
        else:
            frame, surface = panel()
            surface.setContentsMargins(24, 20, 24, 20)
            controller = QHBoxLayout()
            controller.setSpacing(30)
            controller.addWidget(direction_pad, 0, Qt.AlignmentFlag.AlignCenter)
            controls = QVBoxLayout()
            controls.addStretch()
            controls.addLayout(nav)
            controls.addLayout(volume)
            controls.addLayout(media)
            controls.addLayout(extras)
            controls.addStretch()
            controller.addLayout(controls, 1)
            surface.addLayout(controller)
            layout.addWidget(frame)
        if not compact:
            shortcuts_frame, shortcuts_body = panel(radius=18)
            layout.addWidget(shortcuts_frame)
        else:
            shortcuts_body = layout
        self.edit_button = QPushButton()
        self.edit_button.setObjectName('remoteEdit')
        self.edit_button.setFixedSize(30 if compact else 36, 30 if compact else 36)
        self.edit_button.setIcon(icon('edit'))
        self.edit_button.setIconSize(QSize(17, 17))
        self.edit_button.setToolTip('Editar accesos directos')
        self.edit_button.setAccessibleName('Editar accesos directos')
        self.edit_button.setAutoDefault(False)
        self.edit_button.clicked.connect(self.edit_shortcuts)
        self.shortcut_buttons = []
        triangle = QGridLayout()
        self.shortcut_grid = triangle
        triangle.setSpacing(6)
        for col in range(4):
            triangle.setColumnStretch(col, 1)
        for i in range(3):
            button = QPushButton()
            button.setObjectName('shortcutKey')
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, index=i: self.open_shortcut(index))
            self.shortcut_buttons.append(button)
            self.buttons.append(button)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setMinimumHeight(34 if compact else 42)
            # One centered shortcut above two, in both versions of the remote.
            r, c = ((0, 1), (1, 0), (1, 2))[i]
            triangle.addWidget(button, r, c, 1, 2)
        triangle.addWidget(self.edit_button, 0, 3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        shortcuts_body.addLayout(triangle)
        # Keep the result available for the input dialogs, without reserving a status row.
        self.status = QLabel('Listo para enviar comandos.', self)
        self.status.hide()
        self.toast = QLabel(self)
        self.toast.setObjectName('remoteToast')
        self.toast.setWordWrap(True)
        self.toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast.setTextFormat(Qt.TextFormat.PlainText)
        self.toast.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.toast.hide()
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.toast.hide)
        if not compact:
            note = QLabel('Entradas y multimedia dependen del firmware y de la aplicación activa. No se envían comandos de encendido o apagado.')
            note.setWordWrap(True)
            note.setObjectName('muted')
            layout.addWidget(note)
            close_button = QPushButton('Volver al Dashboard')
            close_button.setAutoDefault(False)
            close_button.clicked.connect(self.reject)
            layout.addWidget(close_button)
        self.keys = FastKeys(self)
        self.keys.feedback.connect(self.key_feedback)
        self.keys.idle.connect(self.key_idle)
        if self.direct is not None:
            self.direct.changed.connect(self.transport_changed)
            self.direct.feedback.connect(self.native_feedback)
        self.runner = AdbRunner(self)
        self.runner.completed.connect(self.on_finished)
        self.reload_shortcuts()
        self.set_target(adb, serial)
        # Arrow shortcuts only on the remote panel; do not capture PIN/editor text.
        self.hotkeys = []
        for key, action, label in (
            ('Up', 'up', '↑'), ('Down', 'down', '↓'), ('Left', 'left', '←'),
            ('Right', 'right', '→'), ('Return', 'ok', 'OK'), ('Backspace', 'back', 'Atrás'),
            ('Home', 'home', 'Inicio'), ('+', 'vol_up', 'Vol +'), ('-', 'vol_down', 'Vol −'),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda a=action, l=label: self.keyboard_send(a, l))
            self.hotkeys.append(shortcut)
        self.transport_changed()

    def keyboard_send(self, action, label):
        if self.pin_input.isVisible() or self.aux_open:
            return
        self.send(action, label)

    @property
    def aux_open(self):
        return bool(self.aux_dialogs)

    @property
    def using_native(self):
        return self.direct is not None and self.direct.mode == 'native'

    def native_feedback(self, text, ok):
        if self.using_native and self.isVisible():
            self.key_feedback(text, ok)

    def submit_native_pin(self):
        if self.direct is not None:
            self.direct.submit_pin(self.pin_input.text())
            self.pin_input.clear()

    def set_verified_adb_keys(self, actions):
        self.verified_adb_keys = frozenset(actions).intersection(ADB_KEY_CONTEXT)
        self.update_key_hints()

    def apply_key_hint(self, button, action):
        detail = 'Sin verificar'
        if self.using_native:
            detail = 'Sin verificar en FastRemote'
            if self.native_keys_observed and action in NATIVE_KEY_CONTEXT:
                detail = 'Verificada por FastRemote · ' + NATIVE_KEY_CONTEXT[action]
            elif action == 'input':
                detail += ' · Se envía por ADB' + (' (verificada por ADB)' if action in self.verified_adb_keys else '')
        elif action in self.verified_adb_keys:
            detail = 'Verificada por ADB · ' + ADB_KEY_CONTEXT[action]
        button.setToolTip(f'{button.base_hint} · {detail}')
        button.setAccessibleDescription(detail)

    def update_key_hints(self):
        for button in self.key_buttons:
            self.apply_key_hint(button, button.remote_action)
        for dialog in self.aux_dialogs.values():
            dialog.update_key_hints()

    def transport_changed(self):
        self.update_key_hints()
        direct = self.direct
        native = self.using_native
        state = direct.state if direct else 'none'
        if native:
            if hasattr(self, 'keys') and not self.keys.busy:
                self.keys.cancel()
            self.transport_status.setText(direct.message)
            self.transport_status.setStyleSheet('color: ' + ('#4ade80' if state == 'ready' else '#fbbf24') + ';')
        else:
            self.transport_status.setText('ADB · respaldo' if self.serial else '')
            self.transport_status.setStyleSheet('color: #b6a8b6;')
        self.mode_button.hide()
        connected = bool(self.serial and (state == 'ready' if native else self.adb))
        color = '#57df93' if connected else '#f87171'
        self.connection_indicator.setStyleSheet(f'color: {color}; font-size: 16px; background: transparent;')
        self.update_connection_hint()

        self.mode_button.setText('Usar ADB' if native else 'Usar FastRemote')
        self.connect_native_button.setVisible(native and state in ('error', 'missing'))
        self.pair_native_button.setVisible(native and state in ('unpaired', 'error'))
        pin_visible = native and state == 'pairing'
        self.pin_input.setVisible(pin_visible)
        self.pin_button.setVisible(pin_visible)
        if not pin_visible:
            self.pin_input.clear()
        for shortcut in getattr(self, 'hotkeys', ()):
            shortcut.setEnabled(not pin_visible and not self.aux_open)
        self.set_busy(self.busy, self.key_mode)

    def update_connection_hint(self):
        direct = self.direct
        native = self.using_native
        connected = bool(self.serial and (direct.state == 'ready' if native else self.adb))
        self.connection_indicator.setToolTip(
            (direct.message if native and direct else
             'ADB · TV autorizada' if connected else 'Sin conexión a la TV') +
            ('\n' + self.passive_diagnostic if self.passive_diagnostic else '') +
            ('\n' + self.fastremote_summary if self.fastremote_summary else '') +
            ('\nArrastra para mover · Clic derecho para opciones' if self.floating else ''))
        self.connection_indicator.setAccessibleDescription('Conectado' if connected else 'Desconectado')

    def set_floating(self, floating):
        self.floating = floating
        self.title.setVisible(not floating)
        self.detach_button.setVisible(not floating and self.has_detach)
        if self.compact:
            # Enlarge just the detached visual layout, without replacing any
            # key widgets, signals, repeat timing, or transport session.
            if not hasattr(self, '_docked_button_heights'):
                self._docked_button_heights = {
                    button: button.minimumHeight()
                    for button in self.findChildren(QPushButton)
                    if button.objectName() in ('compactRemoteKey','shortcutKey')
                }
            for button, original in self._docked_button_heights.items():
                button.setMinimumHeight(max(original, 41) if floating else original)
            self.layout().setSpacing(12 if floating else 7)
            self.layout().setContentsMargins(*( (12, 13, 12, 10) if floating else (10, 10, 10, 10)))
            self.shortcut_grid.setSpacing(9 if floating else 6)
            self.layout().invalidate()
            self.updateGeometry()
        self.toast.hide()
        self.transport_changed()

    def position_toast(self):
        width = max(1, min(self.width() - 24, 400))
        self.toast.setFixedWidth(width)
        height = max(32, self.toast.heightForWidth(width))
        self.toast.setFixedHeight(height)
        self.toast.move((self.width() - width) // 2, max(0, self.height() - height - 5))

    def show_notice(self, message, ok):
        # Ordinary successful key presses need no overlay. Only significant
        # actions and errors produce a notice, so navigation stays unobstructed.
        if not self.isVisible() or self.aux_open:
            return
        self.toast.setText(message)
        self.toast.setStyleSheet(
            'QLabel#remoteToast { background: #2a222d; border: 1px solid ' +
            ('#609c7c; color: #bceacb;' if ok else '#b87583; color: #ffc9ca;') +
            ' border-radius: 10px; padding: 6px 8px; font-size: 12px; }')
        self.position_toast()
        self.toast.show()
        self.toast.raise_()
        self.toast_timer.start(1600 if ok else 3500)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'toast') and self.toast.isVisible():
            self.position_toast()

    def reload_shortcuts(self):
        self.shortcuts = read_shortcuts()
        for button, (label, package) in zip(self.shortcut_buttons, self.shortcuts):
            button.setText(label)
            button.setToolTip(f'{label} · {package}')

    def edit_shortcuts(self):
        if self.busy:
            return
        if ShortcutEditor(self.shortcuts, self).exec() == QDialog.DialogCode.Accepted:
            self.reload_shortcuts()

    def set_target(self, adb, serial):
        if self.busy or (self.aux_open and (serial != self.serial or adb != self.adb)):
            return
        if serial != self.serial or adb != self.adb:
            self.native_keys_observed = False
            self.set_verified_adb_keys(())
            self.passive_diagnostic = ""
            self.fastremote_summary = ""
            self.keys.cancel()
            self.status.setStyleSheet('')
            self.status.setText('Listo para enviar comandos.' if serial else 'Conecta una TV para utilizar el mando.')
        self.adb, self.serial = adb, serial
        self.device.setText(f'Dispositivo: {serial}' if serial else 'Sin TV autorizada')
        if self.direct is not None:
            self.direct.select(serial)
        self.set_busy(False)
        self.transport_changed()

    def set_busy(self, busy, keys=False):
        self.busy = busy
        self.key_mode = busy and keys
        for button in self.buttons:
            if getattr(button, 'remote_action', None) == 'input':
                enabled = bool(self.serial and self.adb and not busy)
            elif button in self.key_buttons and self.using_native:
                enabled = bool(self.serial and self.direct.state == 'ready' and not busy)
            else:
                enabled = bool(self.serial and self.adb) and (not busy or (keys and button in self.key_buttons))
            button.setEnabled(enabled)
        ready = bool(self.serial and (self.direct.state == 'ready' if self.using_native else self.adb))
        for button in (self.numbers_button, self.keyboard_button):
            button.setEnabled(ready and not busy)
        self.edit_button.setEnabled(not busy)
        self.detach_button.setEnabled(not busy)
        for button in (self.mode_button, self.connect_native_button, self.pair_native_button):
            button.setEnabled(not busy and not self.aux_open)
        self.mode_button.setEnabled(bool(self.direct and self.direct.host) and not busy and not self.aux_open)
        self.activity_changed.emit()

    def begin(self, label):
        if self.busy or not self.serial or not self.adb:
            return False
        if self.before_send and not self.before_send():
            self.key_feedback('Hay una operación en curso. Intenta de nuevo al terminar.', False)
            return False
        self.action_label = label
        self.status.setStyleSheet('')
        self.status.setText(f'Enviando: {label}…')
        self.set_busy(True)
        return True

    def send(self, action, label):
        if action == 'input':
            # Some TV firmware ignores TV_INPUT delivered through the native
            # remote service. Try shell injection once, without changing the
            # user's FastRemote mode or selecting a particular HDMI blindly.
            if not self.begin('entradas'):
                self.key_feedback('Conecta una TV por ADB y espera a que termine la operación.', False)
                return False
            self.phase = 'input_selector'
            if not self.runner.start(self.adb, key_args(self.serial, 'input'), 6000):
                self.complete('ADB ocupado. No se envió el selector.', '#f87171')
                return False
            return True
        if self.using_native:
            if self.busy or (self.before_native and not self.before_native()):
                self.key_feedback('Espera a que termine la operación en curso.', False)
                return False
            accepted = self.direct.send(action, label)
            if not accepted:
                self.key_feedback('FastRemote ocupado o desconectado; vuelve a intentar.', False)
            return accepted
        if self.busy and not self.key_mode:
            self.key_feedback('Hay otra operación en curso.', False)
            return False
        if not self.busy:
            if not self.serial or not self.adb:
                self.key_feedback('Conecta una TV para enviar teclas.', False)
                return False
            if self.before_send and not self.before_send():
                self.key_feedback('Hay una operación en curso. Intenta de nuevo al terminar.', False)
                return False
            self.set_busy(True, keys=True)
        self.status.setStyleSheet('')
        self.status.setText(f'Enviando: {label}…')
        accepted = self.keys.enqueue(self.adb, self.serial, action, label)
        if not accepted and not self.keys.busy:
            self.set_busy(False)
        return accepted

    def open_aux(self, dialog_class):
        existing = self.aux_dialogs.get(dialog_class)
        if existing is not None:
            existing.showNormal() if existing.isMinimized() else existing.show()
            existing.raise_()
            existing.activateWindow()
            return existing
        if self.busy or not self.serial:
            return None
        if self.using_native and self.direct.state != 'ready':
            return None
        self.toast.hide()
        dialog = dialog_class(self)
        self.aux_dialogs[dialog_class] = dialog
        dialog.finished.connect(lambda _result, cls=dialog_class, d=dialog: self.aux_finished(cls,d))
        self.transport_changed()
        dialog.center_near_remote()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def aux_finished(self, dialog_class, dialog):
        if self.aux_dialogs.get(dialog_class) is dialog:
            self.aux_dialogs.pop(dialog_class)
        dialog.deleteLater()
        self.transport_changed()

    def close_aux(self):
        for dialog in list(self.aux_dialogs.values()):
            dialog.close()
        return not self.aux_open

    def send_text(self, text):
        if self.busy:
            self.key_feedback('Hay otra operación en curso.', False)
            return False
        try:
            text = validate_text(text)
            if not self.using_native:
                args = text_args(self.serial, text)
        except ValueError as exc:
            self.key_feedback(str(exc), False)
            return False

        if self.using_native:
            if self.before_native and not self.before_native():
                self.key_feedback('Espera a que termine la operación en curso.', False)
                return False
            if not self.serial or self.direct.state != 'ready':
                self.key_feedback('FastRemote no está conectado.', False)
                return False
            self.phase = 'native_text'
            self.set_busy(True)
            self.status.setText('Enviando texto…')
            if not self.direct.send_text(text, self.finish_text):
                self.complete('FastRemote no está disponible. No se envió texto.', '#f87171')
                return False
            return True

        if not self.begin('texto'):
            return False
        self.phase = 'text'
        if not self.runner.start(self.adb, args, 10000):
            self.complete('ADB ocupado. No se envió texto.', '#f87171')
            return False
        return True

    def finish_text(self, ok, message):
        self.complete(message, '#4ade80' if ok else '#f87171')
        self.text_result.emit(ok, message)

    def key_feedback(self, text, ok):
        self.status.setText(text)
        self.status.setStyleSheet('color: ' + ('#4ade80' if ok else '#f87171') + ';')
        if not ok:
            self.show_notice(text, False)

    def key_idle(self):
        if self.key_mode:
            self.set_busy(False)

    def open_shortcut(self, index):
        label, package = self.shortcuts[index]
        if not self.begin(label):
            return
        self.package = package
        self.category_index = 0
        self.resolve_shortcut()

    def resolve_shortcut(self):
        self.phase = 'resolve'
        self.runner.start(self.adb, resolve_app_args(self.serial, self.package, CATEGORIES[self.category_index]), 8000)

    def complete(self, message, color):
        self.phase = 'key'
        self.set_busy(False)
        self.status.setText(message)
        self.status.setStyleSheet(f'color: {color};')
        self.show_notice(message, color == '#4ade80')

    def on_finished(self, result):
        if self.phase == 'input_selector':
            self.complete('Tecla de entradas enviada por ADB. Comprueba el selector en la TV.' if result.ok else
                          'No se pudo enviar la tecla de entradas por ADB.', '#4ade80' if result.ok else '#f87171')
            return
        if self.phase == 'text':
            # Do not display raw ADB errors: they might include the typed text.
            self.finish_text(result.ok, 'Texto enviado por ADB. Comprueba el campo de la TV.' if result.ok else
                'No se pudo confirmar el envío. Revisa la TV antes de reintentar.')
            return
        if not result.ok:
            self.complete(result.error, '#f87171')
        elif self.phase == 'resolve':
            component = app_component(result.text, self.package)
            if component:
                self.phase = 'launch'
                self.runner.start(self.adb, launch_app_args(self.serial, self.package, component, CATEGORIES[self.category_index]), 12000)
            elif self.category_index == 0:
                self.category_index = 1
                self.resolve_shortcut()
            else:
                self.complete(f'{self.action_label}: no está instalada, está desactivada o no tiene actividad de inicio.', '#f87171')
        elif self.phase == 'launch':
            if 'status: timeout' in result.text.lower():
                self.complete(f'{self.action_label}: Android agotó el tiempo de inicio.', '#f87171')
            else:
                self.complete(f'Solicitud de apertura enviada: {self.action_label}', '#4ade80')
        else:
            self.complete(f'Comando enviado: {self.action_label}', '#4ade80')

    def reject(self):
        if not self.compact:
            super().reject()

    def done(self, result):
        if self.compact or self.busy and self.aux_open:
            return
        self.close_aux()
        self.runner.cancel()
        self.keys.cancel()
        self.set_busy(False)
        super().done(result)
