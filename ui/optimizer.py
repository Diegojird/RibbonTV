"""Read, preview, back up, apply and verify animation changes asynchronously."""
import traceback

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QComboBox, QMessageBox, QInputDialog)
from core.optimizer import (KEYS, PROFILES, READ, parse_state, matches,
                            write_command, load_backup, save_backup, clear_backup)


class OptimizerDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.state = None
        self.backup = None
        self.operation = None
        self.intent = None
        self.target = None
        self.expected_identity = None
        self.confirmed_identity = None
        self.setWindowTitle('RibbonTV | Optimizador')
        self.resize(720, 510)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel('Optimizador del sistema')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        device = QLabel(f'Dispositivo: {serial} · Usuario Android 0')
        device.setObjectName('muted')
        layout.addWidget(device)
        self.memory = QLabel('Memoria: —')
        self.memory.setWordWrap(True)
        layout.addWidget(self.memory)
        self.current = QLabel('Animaciones actuales: —')
        self.current.setWordWrap(True)
        layout.addWidget(self.current)
        self.recovery = QLabel('Respaldo: —')
        self.recovery.setWordWrap(True)
        layout.addWidget(self.recovery)
        self.identity_label = QLabel('Identificación: —')
        self.identity_label.setWordWrap(True)
        layout.addWidget(self.identity_label)
        self.profile = QComboBox()
        self.profile.addItems(list(PROFILES))
        self.profile.setCurrentIndex(1)
        layout.addWidget(self.profile)
        row = QHBoxLayout()
        self.apply_button = QPushButton('Aplicar perfil')
        self.restore_button = QPushButton('Restaurar valores previos')
        self.read_button = QPushButton('Actualizar diagnóstico')
        for button in (self.apply_button, self.restore_button, self.read_button):
            button.setAutoDefault(False)
            row.addWidget(button)
        layout.addLayout(row)
        note = QLabel('Cambia solamente las tres escalas de animación de Android. '
                      'No libera RAM de forma garantizada ni aumenta FPS. '
                      'No se detienen ni se desactivan servicios. El respaldo original se conserva '
                      'en este Windows hasta que se restaure y verifique.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        self.status = QLabel('Leyendo configuración…')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.reject)
        layout.addWidget(self.close_button)
        self.process = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.on_timeout)
        self.read_button.clicked.connect(self.refresh)
        self.apply_button.clicked.connect(self.apply)
        self.restore_button.clicked.connect(self.restore)
        self.controls()
        QTimer.singleShot(0, self.refresh)

    def controls(self):
        idle = self.operation is None
        self.apply_button.setEnabled(idle and self.state is not None and self.state[0] is not None)
        self.restore_button.setEnabled(idle and self.state is not None and self.state[0] is not None and self.backup is not None)
        self.read_button.setEnabled(idle)
        self.profile.setEnabled(idle)
        self.close_button.setEnabled(idle or self.operation == "read")
        self.close_button.setText("Cancelar lectura y volver" if self.operation == "read" else "Volver al Dashboard")

    def message(self, text, color='#4ade80'):
        self.status.setText(text)
        self.status.setStyleSheet(f'color: {color};')

    def start(self, operation, command):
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
            self.intent = None
            self.message('Leyendo configuración…', '#94a3b8')
            self.start('read', READ)

    def apply(self):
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
        if self.operation is not None or not self.state or not self.state[0] or self.backup is None:
            return
        if QMessageBox.question(self, 'Restaurar animaciones', '¿Restaurar exactamente los valores guardados antes del primer cambio?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.begin_change('restore', dict(self.backup))

    def begin_change(self, intent, target):
        identity, _, _, method, serial = self.state
        if not identity:
            return
        if method == 'serial' and self.confirmed_identity != identity:
            entered, accepted = QInputDialog.getText(self, 'Verificar número de serie',
                'Se necesita verificar el número de serie interno de Android. Escribe el S/N de '
                'Información del producto de tu TV. Si es distinto al interno, no podremos '
                'verificarlo por este método. Se compara localmente y no se guarda.')
            if not accepted:
                return
            if entered.strip().upper() != serial:
                self.message('El número de serie no coincide. No se modificó nada.', '#f87171')
                return
            self.confirmed_identity = identity
        self.intent, self.target, self.expected_identity = intent, target, self.state[0]
        self.message('Verificando dispositivo antes de cambiar…', '#94a3b8')
        self.start('preflight', READ)

    def display(self, state, backup):
        self.state, self.backup = state, backup
        identity, values, m, method, _ = state
        self.memory.setText(f'RAM disponible: {m["MemAvailable"]/1024:.0f} de {m["MemTotal"]/1024:.0f} MiB  |  '
                            f'Swap libre: {m["SwapFree"]/1024:.1f} de {m["SwapTotal"]/1024:.1f} MiB')
        self.current.setText('Animaciones actuales: ventana ' + values[KEYS[0]] +
                             '  |  transición ' + values[KEYS[1]] + '  |  duración ' + values[KEYS[2]])
        self.identity_label.setText({'android_id': 'Identificación: Android ID válido.', 'serial': 'Identificación: número de serie alternativo; requiere verificar el S/N antes de modificar.', 'none': 'Identificación: no verificable; solo lectura.'}[method])
        self.recovery.setText('Respaldo local: disponible (' + ' / '.join(backup[k] for k in KEYS) + ')' if backup is not None else ('Respaldo local: todavía no hay cambios registrados para esta identidad.' if identity else 'Respaldo local: no verificable sin identidad.'))

    def on_timeout(self):
        if self.operation is not None:
            self.fail('ADB no respondió en 15 segundos.')

    def fail(self, text):
        self.release_process(kill=True)
        self.operation = None
        self.intent = None
        self.state = None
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
                self.fail(err or out.strip() or 'Error de ADB.')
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
            state = parse_state(out)
            identity, values, _, method, _ = state
            if op in ('preflight', 'verify') and (not identity or identity != self.expected_identity):
                raise ValueError('Cambió la identidad del dispositivo; operación bloqueada.')
            backup = load_backup(identity) if identity else None
            self.display(state, backup)
            if op == 'preflight':
                if self.intent == 'apply':
                    save_backup(identity, values)
                elif backup is None or not matches(backup, self.target):
                    raise ValueError('El respaldo cambió o ya no existe.')
                self.message('Respaldo verificado. Aplicando cambios…', '#94a3b8')
                self.start('write', write_command(self.target))
                return
            if op == 'verify':
                if not matches(values, self.target):
                    raise ValueError('Los valores leídos no coinciden con el perfil solicitado.')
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
                elif method == 'serial':
                    self.message('Diagnóstico actualizado. Verifica el número de serie de la TV al aplicar o restaurar.', '#fbbf24')
                else:
                    self.message('Diagnóstico actualizado. No se modificó nada.')
        except Exception as exc:
            traceback.print_exc()
            self.fail(str(exc))
            return
        self.controls()

    def done(self, result):
        if self.operation not in (None, 'read'):
            return  # Preserve the backup/write/verify sequence; each step has a timeout.
        self.release_process(kill=True)
        self.operation = None
        super().done(result)
