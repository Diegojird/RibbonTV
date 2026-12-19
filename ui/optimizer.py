"""Read, preview, back up, apply and verify animation changes asynchronously."""
import traceback

from core.device_policy import observation_hint, record_observation, DevicePolicy, policy_read, split_policy, require_permission
from PySide6.QtCore import QProcess, QTimer, Qt, QSize, QThread, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QComboBox,
                               QFrame, QGridLayout, QProgressBar)
from ui.chrome import QMessageBox
from ui.cinema import AnimationDial, panel
from ui.obsidian import ASSETS, ResponsiveRow, icon, glyph
from core.optimizer import (KEYS, PROFILES, READ, parse_state, matches,
                            write_command, load_backup, save_backup, clear_backup)


from core.maintenance import DISK, maintain
from core.adb import run_shell

class MaintenanceWorker(QThread):
    outcome = Signal(str, bool)
    def __init__(self, adb, serial, identity, action, parent):
        super().__init__(parent)
        self.adb, self.serial, self.identity, self.action = adb, serial, identity, action
    def run(self):
        try:
            def command(cmd):
                if cmd not in (READ, DISK):
                    require_permission(lambda query: run_shell(self.adb, self.serial, query),
                                       self.identity, self.action)
                return run_shell(self.adb, self.serial, cmd)
            self.outcome.emit(maintain(command, self.identity, self.action), False)
        except Exception as exc:
            self.outcome.emit(str(exc), True)


class OptimizerDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.device_policy = DevicePolicy()
        self.state = None
        self.backup = None
        self.operation = None
        self.maintenance_worker = None
        self.intent = None
        self.target = None
        self.expected_identity = None
        self.setProperty('optimizerSurface', True)
        families = QFontDatabase().families()
        font = next((name for name in ('Segoe UI Variable Text', 'Segoe UI Variable', 'Segoe UI', 'DejaVu Sans')
                     if name in families), self.font().family())
        if font in families:
            self.setStyleSheet('QDialog[optimizerSurface="true"], QDialog[optimizerSurface="true"] QWidget { font-family: "' + font + '"; }')
        self.setWindowTitle('RibbonTV | Optimizador')
        self.resize(960, 730)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(17, 8, 17, 10)
        layout.setSpacing(8)
        title = QLabel('Optimizador del sistema')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        device = QLabel(f'Dispositivo: {serial} · Usuario Android 0')
        device.setObjectName('muted')
        layout.addWidget(device)

        visuals, visual_layout = panel('Animaciones del sistema', 'optimizer')
        visual_layout.setContentsMargins(13, 9, 13, 9)
        visual_layout.setSpacing(5)
        row_dials = QHBoxLayout()
        row_dials.setContentsMargins(0, 0, 0, 0)
        row_dials.setSpacing(5)
        self.dials = []
        for label, graphic, color in (('Ventana','window','#d48a9f'),('Transición','transition','#bf8ac4'),('Duración','clock','#ec9d89')):
            dial = AnimationDial(label, graphic, color)
            self.dials.append(dial)
            row_dials.addWidget(dial, 1)
        visual_layout.addLayout(row_dials)
        layout.addWidget(visuals)

        profiles, profile_layout = panel('Perfil de animación', 'sliders')
        profile_layout.setContentsMargins(13, 9, 13, 9)
        profile_layout.setSpacing(7)
        self.profile = QComboBox()
        self.profile.setObjectName('optimizerProfile')
        arrow = (ASSETS / 'icons' / 'chevron-down.svg').as_posix()
        self.profile.setStyleSheet(f'QComboBox#optimizerProfile::down-arrow {{ image: url("{arrow}"); width: 16px; height: 16px; }}')
        self.profile.addItems(list(PROFILES))
        self.profile.setCurrentIndex(1)
        profile_layout.addWidget(self.profile)
        note = QLabel('Cambia las tres escalas de animación. No aumenta FPS ni garantiza liberar RAM.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        profile_layout.addWidget(note)
        self.apply_button = self.action('Aplicar perfil', 'enable')
        self.restore_button = self.action('Restaurar valores previos', 'warning', 'optimizerRestore')
        self.restore_button.setToolTip('Restaura exactamente los valores guardados antes del primer cambio. Se verifican la identidad y el resultado.')
        profile_layout.addWidget(self.apply_button)
        profile_layout.addWidget(self.restore_button)
        profile_layout.addStretch(1)

        diagnostics, diagnostic_layout = panel('Diagnóstico y respaldo', 'backups')
        diagnostic_layout.setContentsMargins(13, 9, 13, 9)
        diagnostic_layout.setSpacing(6)
        meters = QGridLayout()
        meters.setHorizontalSpacing(9)
        meters.setVerticalSpacing(7)
        meters.setColumnStretch(1, 1)
        self.memory, self.ram_bar = self.make_metric(meters, 0, 'RAM disponible', 'optimizerRam')
        self.swap, self.swap_bar = self.make_metric(meters, 1, 'Swap libre', 'optimizerSwap')
        diagnostic_layout.addLayout(meters)
        self.recovery, self.recovery_values = self.info_row(diagnostic_layout, 'backups', 'Respaldo local')
        self.identity_label, self.identity_detail = self.info_row(diagnostic_layout, 'identity', 'Identificación')
        self.read_button = self.action('Actualizar diagnóstico', 'refresh')
        diagnostic_layout.addWidget(self.read_button)
        self.detail_row = ResponsiveRow(threshold=960)
        self.detail_row.add(profiles, 1)
        self.detail_row.add(diagnostics, 1)
        layout.addWidget(self.detail_row)

        maintenance, maintenance_layout = panel('Mantenimiento','sliders')
        maintenance_layout.setContentsMargins(13,8,13,8)
        maintenance_layout.setSpacing(7)
        self.maintenance_buttons = []
        maintenance_cards = QHBoxLayout()
        maintenance_cards.setSpacing(8)
        for text, graphic, label, action in (
            ('Limpiar caché','broom','Ejecutar','cache'),
            ('Almacenamiento','disk','Gestionar','storage'),
            ('Optimización','optimizer','Ver perfil','profile')):
            frame = QFrame()
            frame.setObjectName('optimizerMaintenanceRow')
            box = QVBoxLayout(frame)
            box.setContentsMargins(9,6,9,6)
            box.setSpacing(5)
            row = QHBoxLayout()
            row.addWidget(glyph(graphic, 21))
            name=QLabel(text)
            name.setWordWrap(True)
            row.addWidget(name,1)
            button=QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False,a=action:self.maintenance(a))
            box.addLayout(row)
            box.addWidget(button)
            button.setProperty('action', action)
            self.maintenance_buttons.append(button)
            maintenance_cards.addWidget(frame, 1)
        maintenance_layout.addLayout(maintenance_cards)
        layout.addWidget(maintenance)

        note = QLabel('Cada acción requiere permiso y confirmación. Se respaldan las animaciones antes del primer cambio.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        footer = QHBoxLayout()
        self.status = QLabel('Leyendo configuración…')
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.reject)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        layout.addStretch(1)
        self.process = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.on_timeout)
        self.read_button.clicked.connect(self.refresh)
        self.apply_button.clicked.connect(self.apply)
        self.restore_button.clicked.connect(self.restore)
        self.controls()
        QTimer.singleShot(0, self.refresh)

    def action(self, text, graphic, name='optimizerAction'):
        button = QPushButton(icon(graphic), text)
        button.setIconSize(QSize(19, 19))
        button.setObjectName(name)
        button.setAutoDefault(False)
        return button

    def make_metric(self, layout, row, name, bar_name):
        label = QLabel(name)
        label.setObjectName('optimizerField')
        bar = QProgressBar()
        bar.setObjectName(bar_name)
        bar.setRange(0, 1000)
        bar.setValue(0)
        bar.setTextVisible(False)
        bar.setMinimumWidth(45)
        bar.setAccessibleName(name)
        value = QLabel('—')
        value.setObjectName('optimizerMetricValue')
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        value.setMinimumWidth(118)
        layout.addWidget(label, row, 0)
        layout.addWidget(bar, row, 1)
        layout.addWidget(value, row, 2)
        return value, bar

    def info_row(self, layout, graphic, name):
        frame = QFrame()
        frame.setObjectName('optimizerInfoRow')
        content = QVBoxLayout(frame)
        content.setContentsMargins(8, 3, 8, 3)
        content.setSpacing(2)
        row = QHBoxLayout()
        row.addWidget(glyph(graphic, 19))
        row.addWidget(QLabel(name), 1)
        badge = QLabel('—')
        badge.setObjectName('optimizerBadge')
        row.addWidget(badge)
        content.addLayout(row)
        detail = QLabel('')
        detail.setObjectName('optimizerDetail')
        detail.setWordWrap(True)
        detail.hide()
        content.addWidget(detail)
        layout.addWidget(frame)
        return badge, detail

    def set_info(self, badge, detail, label, text='', color='#d6bace'):
        badge.setText(label)
        badge.setStyleSheet(f'background: rgba(43,31,46,168); border: 1px solid {color}; border-radius: 9px; padding: 2px 7px; font-size: 12px; color: {color};')
        detail.setText(text)
        detail.setVisible(bool(text))
        badge.setToolTip(text or label)

    def set_metric(self, value, bar, available, total, decimals):
        if available is None or total is None:
            value.setText('—')
            bar.setValue(0)
            bar.setToolTip('Sin lectura')
            return
        value.setText(f'{available/1024:.{decimals}f} / {total/1024:.{decimals}f} MiB')
        bar.setValue(round(1000 * min(1, max(0, available/total))) if total > 0 else 0)
        bar.setToolTip(f'{bar.value()/10:g}% disponible' if total > 0 else 'Sin espacio de intercambio configurado' if bar is self.swap_bar else 'Capacidad no disponible')

    def clear_visuals(self):
        for dial in self.dials:
            dial.set_value(None)
        self.set_metric(self.memory, self.ram_bar, None, None, 0)
        self.set_metric(self.swap, self.swap_bar, None, None, 1)
        self.set_info(self.recovery, self.recovery_values, '—')
        self.set_info(self.identity_label, self.identity_detail, '—')

    def controls(self):
        idle = self.operation is None and self.maintenance_worker is None
        writable = idle and self.device_policy.allow_settings_changes
        for button in self.maintenance_buttons:
            button.setEnabled(idle and self.device_policy.permits(button.property('action')) and bool(self.state and self.state[0] and self.state[3] == 'android_id'))
        if self.state:
            self.apply_button.setToolTip(observation_hint(self.state[0], 'apply'))
            self.restore_button.setToolTip(observation_hint(self.state[0], 'restore'))
        self.apply_button.setEnabled(writable and self.state is not None and self.state[0] is not None)
        self.restore_button.setEnabled(writable and self.state is not None and self.state[0] is not None and self.backup is not None)
        self.read_button.setEnabled(idle)
        self.profile.setEnabled(writable)
        self.close_button.setEnabled(idle or self.operation == "read")
        self.close_button.setText("Cancelar lectura y volver" if self.operation == "read" else "Volver al Dashboard")

    def maintenance(self, action):
        if not self.device_policy.permits(action):
            return
        if self.operation is not None or self.maintenance_worker is not None or not self.state or not self.state[0] or self.state[3] != 'android_id':
            return
        if action == 'profile':
            self.profile.setFocus()
            self.profile.showPopup()
            return
        title = 'Limpiar caché' if action == 'cache' else 'Gestionar almacenamiento'
        note = ('Android intentará liberar hasta 512 MiB adicionales de caché elegible. No se borran cuentas, datos de aplicaciones ni paquetes. Puede que no se libere espacio.' if action == 'cache' else
                'Se abrirán los ajustes de almacenamiento de la TV. Podrás revisar las aplicaciones. RibbonTV no eliminará archivos.')
        if QMessageBox.question(self, title, note, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.maintenance_worker = MaintenanceWorker(self.adb,self.serial,self.state[0],action,self)
        self.maintenance_worker.outcome.connect(self.maintenance_outcome, Qt.ConnectionType.QueuedConnection)
        self.maintenance_worker.finished.connect(self.maintenance_finished)
        self.controls()
        self.message('Ejecutando mantenimiento…','#c7a5cb')
        self.maintenance_worker.start()

    def maintenance_outcome(self,message,error):
        self.message(message,'#f87171' if error else '#4ade80')

    def maintenance_finished(self):
        worker,self.maintenance_worker = self.maintenance_worker,None
        if worker:
            worker.deleteLater()
        self.controls()

    def message(self, text, color='#4ade80'):
        self.status.setText(text)
        self.status.setStyleSheet(f'color: {color};')

    def start(self, operation, command):
        if operation == 'write':
            if (not self.device_policy.allow_settings_changes or self.intent not in ('apply', 'restore')
                    or self.expected_identity != self.device_policy.identity or command != write_command(self.target)):
                return
        elif operation in ('read', 'preflight', 'verify') and command == READ:
            command = policy_read(READ)
        else:
            return
        if self.process is not None:
            self.fail('Ya existe una operación activa.')
            return
        self.operation = operation
        self.controls()
        try:
            process = QProcess(self)
            self.process = process
            process.finished.connect(lambda code, status, p=process: self.on_finished(p, code, status))
            process.errorOccurred.connect(lambda error, p=process: self.on_error(p, error))
            self.timer.start(15000)
            process.start(self.adb, ['-s', self.serial, 'shell', command])
        except Exception as exc:
            traceback.print_exc()
            self.fail('No se pudo iniciar ADB: ' + str(exc))

    def release_process(self, kill=False):
        self.timer.stop()
        process = self.process
        self.process = None
        if process is not None:
            process.blockSignals(True)
            if kill and process.state() != QProcess.ProcessState.NotRunning:
                process.kill()
            process.deleteLater()

    def refresh(self):
        if self.operation is None:
            self.state = None
            self.device_policy = DevicePolicy()
            self.clear_visuals()
            self.intent = None
            self.message('Leyendo configuración…', '#94a3b8')
            self.start('read', READ)

    def apply(self):
        if not self.device_policy.allow_settings_changes:
            return
        if self.operation is not None or not self.state or not self.state[0]:
            return
        profile = self.profile.currentText()
        target = dict.fromkeys(KEYS, PROFILES[profile])
        if matches(self.state[1], target):
            self.message('Este perfil ya está activo. No se modificó nada.')
            return
        if QMessageBox.question(self, 'Aplicar perfil', f'¿Aplicar {profile}? Se guardará la configuración original si aún no hay respaldo.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.begin_change('apply', target)

    def restore(self):
        if not self.device_policy.allow_settings_changes:
            return
        if self.operation is not None or not self.state or not self.state[0] or self.backup is None:
            return
        if QMessageBox.question(self, 'Restaurar animaciones', '¿Restaurar exactamente los valores guardados antes del primer cambio?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.begin_change('restore', dict(self.backup))

    def begin_change(self, intent, target):
        if not self.device_policy.allow_settings_changes:
            return
        if not self.state or self.state[3] != 'android_id' or self.state[0] != self.device_policy.identity:
            return
        self.intent, self.target, self.expected_identity = intent, target, self.state[0]
        self.message('Verificando dispositivo antes de cambiar…', '#94a3b8')
        self.start('preflight', READ)

    def display(self, state, backup):
        self.state, self.backup = state, backup
        identity, values, m, method, _ = state
        self.set_metric(self.memory, self.ram_bar, m['MemAvailable'], m['MemTotal'], 0)
        self.set_metric(self.swap, self.swap_bar, m['SwapFree'], m['SwapTotal'], 1)
        for dial, key in zip(self.dials, KEYS):
            dial.set_value(values[key])
        if backup is not None:
            self.set_info(self.recovery, self.recovery_values, 'Disponible',
                          'Valores guardados: ' + ' / '.join(backup[k] for k in KEYS), '#8ce0ab')
        elif identity:
            self.set_info(self.recovery, self.recovery_values, 'Sin respaldo', 'Se guardará antes del primer cambio.')
        else:
            self.set_info(self.recovery, self.recovery_values, 'No verificable', 'Identidad no confirmada.', '#e8bd8c')
        if method == 'android_id':
            self.set_info(self.identity_label, self.identity_detail, 'Android ID válido', '', '#8ce0ab')
        elif method == 'serial':
            self.set_info(self.identity_label, self.identity_detail, 'Serie alternativa', 'Solo lectura. Se requiere Android ID.', '#e8bd8c')
        else:
            self.set_info(self.identity_label, self.identity_detail, 'Solo lectura', 'No se encontró una identidad verificable.', '#e8bd8c')

    def on_timeout(self):
        if self.operation is not None:
            self.fail('ADB no respondió en 15 segundos.')

    def fail(self, text):
        self.release_process(kill=True)
        self.operation = None
        self.intent = None
        self.state = None
        self.clear_visuals()
        self.message(text + ' Actualiza el diagnóstico. Si hubo cambios parciales, el respaldo se conserva.', '#f87171')
        self.controls()

    def on_error(self, process, error):
        if process is not self.process:
            return
        self.fail('Error de ADB: ' + process.errorString())

    def on_finished(self, process, code, status):
        if process is not self.process:
            return
        op = self.operation
        self.operation = None
        try:
            out = bytes(process.readAllStandardOutput()).decode(errors='replace')
            err = bytes(process.readAllStandardError()).decode(errors='replace').strip()
            self.release_process()
            if code != 0 or status != QProcess.ExitStatus.NormalExit:
                self.fail(err or 'Error de ADB.')
                return
        except Exception as exc:
            traceback.print_exc()
            self.fail('Error leyendo respuesta: ' + str(exc))
            return
        try:
            if op == 'write':
                self.message('Verificando los valores aplicados…', '#94a3b8')
                self.start('verify', READ)
                return
            out, policy = split_policy(out)
            state = parse_state(out)
            self.device_policy = policy.bound(state[0])
            if op == 'preflight' and (not self.device_policy.allow_settings_changes
                                      or not matches(state[1], self.state[1])):
                raise ValueError('Cambió el permiso o la configuración de animaciones.')
            identity, values, _, method, _ = state
            if op in ('preflight', 'verify') and (not identity or identity != self.expected_identity):
                raise ValueError('Cambió la identidad del dispositivo; operación bloqueada.')
            backup = load_backup(identity) if identity else None
            self.display(state, backup)
            if op == 'preflight':
                if self.intent == 'apply':
                    save_backup(identity, values)
                    if load_backup(identity) is None:
                        raise ValueError('No se pudo verificar el respaldo.')
                elif backup is None or not matches(backup, self.target):
                    raise ValueError('El respaldo cambió o ya no existe.')
                self.message('Respaldo verificado. Aplicando cambios…', '#94a3b8')
                self.start('write', write_command(self.target))
                return
            if op == 'verify':
                if not matches(values, self.target):
                    raise ValueError('Los valores leídos no coinciden con el perfil solicitado.')
                record_observation(identity, self.intent)
                if self.intent == 'restore':
                    clear_backup(identity)
                    self.display(state, None)
                    self.message('Configuración original restaurada y verificada.')
                else:
                    self.message('Perfil aplicado y verificado. Puedes restaurar los valores anteriores.')
                self.intent = None
            else:
                if not identity:
                    self.message('Diagnóstico actualizado en modo de solo lectura. No se encontró una identidad válida; no se permiten cambios.', '#fbbf24')
                elif not self.device_policy.actions:
                    self.message('Diagnóstico actualizado. Modo de solo lectura.', '#fbbf24')
                else:
                    self.message('Diagnóstico actualizado. No se modificó nada.')
        except Exception as exc:
            traceback.print_exc()
            self.fail(str(exc))
            return
        self.controls()

    def done(self, result):
        if self.maintenance_worker is not None or self.operation not in (None, 'read'):
            return  # Preserve the backup/write/verify sequence; each step has a timeout.
        self.release_process(kill=True)
        self.operation = None
        super().done(result)
