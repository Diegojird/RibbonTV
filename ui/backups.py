"""Export/import configuration snapshots without blocking the GUI thread."""
from pathlib import Path
from datetime import datetime
from core.device_policy import observation_hint, record_observation, DevicePolicy, policy_read, split_policy, require_permission
from PySide6.QtCore import QProcess, QTimer, QThread, Signal, Slot, QSaveFile, QIODevice, Qt, QSettings, QStandardPaths
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QPlainTextEdit, QFileDialog, QFrame, QWidget, QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from ui.chrome import QMessageBox
from ui.cinema import panel
from ui.obsidian import ResponsiveRow, icon
from PySide6.QtGui import QColor
from core.backups import snapshot, encode, decode, restore_animations, MAX_FILE
from core.optimizer import KEYS, READ
from core.launchers import INVENTORY_READ, run_shell


class RestoreWorker(QThread):
    outcome = Signal(str, bool)
    def __init__(self, adb, serial, saved, parent=None):
        super().__init__(parent)
        self.adb, self.serial, self.saved = adb, serial, saved

    def run(self):
        try:
            def command(cmd):
                if cmd not in (READ, 'am get-current-user'):
                    require_permission(lambda query: run_shell(self.adb, self.serial, query),
                                       self.saved['identity'], 'profile')
                return run_shell(self.adb, self.serial, cmd)
            result = restore_animations(command, self.saved)
            if result.startswith('Animaciones restauradas'):
                record_observation(self.saved['identity'], 'import')
            self.outcome.emit(result, False)
        except Exception as exc:
            self.outcome.emit(str(exc), True)


class BackupsDialog(QDialog):
    def __init__(self, adb, serial, parent=None):
        super().__init__(parent)
        self.adb, self.serial = adb, serial
        self.device_policy = DevicePolicy()
        self.current = self.saved = self.process = self.worker = None
        self.settings = QSettings('RibbonTV','Backups')
        self.folder = self.settings.value('folder',QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)) or str(Path.home())
        self.backup_path=None
        self.setWindowTitle('RibbonTV | Respaldo y restauración')
        self.resize(850, 640)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(7)
        title = QLabel('Respaldo y restauración')
        title.setObjectName('remoteTitle')
        layout.addWidget(title)
        layout.addWidget(QLabel(f'Dispositivo: {serial} · Usuario Android 0'))
        flows = ResponsiveRow(threshold=690)
        create, create_layout = panel('Crear respaldo', 'backups')
        create_layout.setContentsMargins(12,8,12,8)
        create_layout.setSpacing(6)
        description = QLabel('Exportar las animaciones e inventario a un archivo JSON local.')
        description.setWordWrap(True)
        create_layout.addWidget(description)
        recover, recover_layout = panel('Restaurar respaldo', 'refresh')
        recover_layout.setContentsMargins(12,8,12,8)
        recover_layout.setSpacing(6)
        description = QLabel('Compara un JSON con esta TV. Solo se restauran animaciones con permiso y confirmación.')
        description.setWordWrap(True)
        recover_layout.addWidget(description)
        self.file_label = QLabel('Ningún archivo abierto')
        self.file_label.setWordWrap(True)
        self.file_label.setObjectName('muted')
        detail = QWidget()
        detail.setObjectName('transparentPanel')
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.setSpacing(8)
        compare, compare_box=panel('Comparar configuración','sliders')
        self.comparison_table=QTableWidget(7,3)
        self.comparison_table.setHorizontalHeaderLabels(['Parámetro','Actual','Respaldo'])
        self.comparison_table.verticalHeader().hide()
        self.comparison_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.comparison_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.comparison_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.comparison_table.setObjectName('cinemaTable')
        self.comparison_table.verticalHeader().setDefaultSectionSize(25)
        self.comparison_table.setMinimumHeight(218)
        for row,label in enumerate(('Fecha UTC','Ventana','Transición','Duración','Launcher','Apps instaladas','Apps desactivadas')):
            self.comparison_table.setItem(row,0,QTableWidgetItem(label))
        compare_box.addWidget(self.comparison_table)
        history, history_box=panel('Respaldos locales','backups')
        self.history_list=QListWidget()
        self.history_list.setMinimumHeight(208)
        self.history_list.setObjectName('backupHistory')
        self.history_list.itemClicked.connect(self.history_selected)
        history_box.addWidget(self.history_list)
        comparison=ResponsiveRow(threshold=730)
        comparison.add(history,2)
        comparison.add(compare,3)
        detail_layout.addWidget(comparison)
        self.comparison_status = QLabel('Abre un respaldo para comparar sus datos con los actuales.')
        self.comparison_status.setWordWrap(True)
        self.comparison_status.setObjectName('muted')
        compare_row = QHBoxLayout()
        compare_row.addWidget(self.comparison_status, 1)
        self.details_button = QPushButton('Ver información completa y diferencias')
        self.details_button.setAutoDefault(False)
        self.details_button.setCheckable(True)
        compare_row.addWidget(self.details_button)
        detail_layout.addLayout(compare_row)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMinimumHeight(165)
        self.preview.hide()
        self.details_button.toggled.connect(self.preview.setVisible)
        self.details_button.toggled.connect(lambda shown: self.details_button.setText(
            'Ocultar detalles' if shown else 'Ver información completa y diferencias'))
        detail_layout.addWidget(self.preview, 1)
        self.read_button = QPushButton('Actualizar diagnóstico')
        self.export_button = QPushButton('Crear respaldo JSON')
        self.import_button = QPushButton('Abrir respaldo')
        self.restore_button = QPushButton('Restaurar animaciones')
        for button in (self.read_button, self.export_button, self.import_button, self.restore_button):
            button.setAutoDefault(False)
        self.read_button.setIcon(icon('refresh'))
        self.export_button.setIcon(icon('backups'))
        create_buttons = QHBoxLayout()
        create_buttons.addWidget(self.read_button)
        create_buttons.addWidget(self.export_button)
        create_buttons.addStretch()
        create_layout.addLayout(create_buttons)
        recover_buttons = QHBoxLayout()
        recover_buttons.addWidget(self.import_button)
        recover_buttons.addWidget(self.restore_button)
        recover_buttons.addStretch()
        recover_layout.addLayout(recover_buttons)
        self.restore_button.setObjectName('optimizerRestore')
        recover_layout.addWidget(self.file_label)
        flows.add(create, 1)
        flows.add(recover, 1)
        layout.addWidget(flows)
        folder, folder_box=panel()
        folder_box.setContentsMargins(12,5,12,5)
        folder_row=QHBoxLayout()
        folder_row.addWidget(QLabel('Carpeta de destino'))
        self.folder_label=QLabel(str(self.folder))
        self.folder_label.setWordWrap(True)
        self.folder_label.setObjectName('muted')
        folder_row.addWidget(self.folder_label,1)
        self.folder_button=QPushButton('Elegir carpeta')
        self.folder_button.clicked.connect(self.choose_folder)
        folder_row.addWidget(self.folder_button)
        folder_box.addLayout(folder_row)
        layout.addWidget(folder)
        layout.addWidget(detail, 1)
        note = QLabel('Guarda las tres animaciones y un inventario de paquetes y launcher. Solo se restauran las animaciones; '
                      'no se instalan, eliminan ni desactivan aplicaciones. No es una copia completa de Android. '
                      'El archivo contiene una identidad derivada y nombres de aplicaciones; no lo publiques.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        safety, safety_box = panel('Alcance y privacidad del respaldo', 'shield', radius=14)
        safety_box.setContentsMargins(12,7,12,7)
        safety_box.setSpacing(5)
        safety_box.addWidget(note)
        layout.addWidget(safety)
        self.status = QLabel('Listo.')
        self.status.setWordWrap(True)
        footer = QHBoxLayout()
        footer.addWidget(self.status, 1)
        self.close_button = QPushButton('Volver al Dashboard')
        self.close_button.setAutoDefault(False)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout_read)
        self.read_button.clicked.connect(self.refresh)
        self.export_button.clicked.connect(self.export_file)
        self.import_button.clicked.connect(self.import_file)
        self.restore_button.clicked.connect(self.restore)
        self.close_button.clicked.connect(self.reject)
        self.load_history()
        self.controls()
        QTimer.singleShot(0, self.refresh)

    def controls(self):
        idle = self.process is None and self.worker is None
        self.read_button.setEnabled(idle)
        self.folder_button.setEnabled(idle)
        self.history_list.setEnabled(idle)
        self.export_button.setEnabled(idle and self.current is not None)
        self.import_button.setEnabled(idle)
        self.restore_button.setToolTip(observation_hint(self.current['identity'], 'import') if self.current else '')
        self.restore_button.setEnabled(self.device_policy.allow_settings_changes and idle and self.current is not None and self.saved is not None and self.current['identity'] == self.saved['identity'])
        self.close_button.setEnabled(self.worker is None)
        self.close_button.setText('Cancelar lectura y volver' if self.process is not None else 'Volver al Dashboard')

    def show_status(self, msg, error=False):
        self.status.setText(msg)
        self.status.setStyleSheet('color: #f87171;' if error else 'color: #4ade80;')

    def comparison_values(self,data):
        if not data:
            return ['—']*7
        inv=data['inventory']
        home=inv['home'] or 'No determinado'
        pkg=home.split('/')[0]
        name={'com.spocky.projengmenu':'Projectivy','com.google.android.tvlauncher':'Android TV (Google)'}.get(pkg,pkg)
        return [data['created_utc'].replace('T',' ')[:19],
                *[data['animations'][k] for k in KEYS],
                name,str(len(inv['installed'])),str(len(inv['disabled']))]

    def render(self):
        current=self.comparison_values(self.current)
        saved=self.comparison_values(self.saved)
        same_identity=bool(self.current and self.saved and self.current['identity']==self.saved['identity'])
        for i,(a,b) in enumerate(zip(current,saved)):
            self.comparison_table.setItem(i,1,QTableWidgetItem(a))
            item=QTableWidgetItem(b)
            if same_identity and i>0:
                if i in (1,2,3):
                    from decimal import Decimal
                    equal = a==b or (a!='null' and b!='null' and Decimal(a)==Decimal(b))
                elif i==4:
                    equal=self.current['inventory']['home']==self.saved['inventory']['home']
                elif i==5:
                    equal=set(self.current['inventory']['installed'])==set(self.saved['inventory']['installed'])
                else:
                    equal=set(self.current['inventory']['disabled'])==set(self.saved['inventory']['disabled'])
                item.setForeground(QColor('#8ce0ab' if equal else '#f4bf86'))
                item.setToolTip('Coincide' if equal else 'Diferente · consulta detalles técnicos')
            self.comparison_table.setItem(i,2,item)
        self.comparison_status.setText('Abre un respaldo para comparar sus datos con los actuales.')
        self.comparison_status.setStyleSheet('')
        lines = []
        for label, data in (('ESTADO ACTUAL', self.current), ('ARCHIVO IMPORTADO', self.saved)):
            lines.append(label)
            if data is None:
                lines.extend(['Sin datos.', ''])
                continue
            inv = data['inventory']
            lines.extend([f'Fecha UTC: {data["created_utc"]}',
                          'Animaciones (ventana / transición / duración): ' + ' / '.join(data['animations'][k] for k in KEYS),
                          f'Inicio: {inv["home"] or "No determinado"}',
                          f'Paquetes instalados: {len(inv["installed"])} · Desactivados: {len(inv["disabled"])}', ''])
        if self.current and self.saved:
            if self.current['identity'] != self.saved['identity']:
                lines.append('El archivo corresponde a otra identidad. Restauración bloqueada.')
                self.comparison_status.setText('El archivo corresponde a otra identidad. Restauración bloqueada.')
                self.comparison_status.setStyleSheet('color: #f4acb1;')
            else:
                self.comparison_status.setText('Identidad verificada · Restauración disponible.' if self.device_policy.allow_settings_changes else 'Identidad verificada · Solo lectura.')
                self.comparison_status.setStyleSheet('color: #bceacb;')
                old, new = self.saved['inventory'], self.current['inventory']
                for label, items in (('Paquetes nuevos desde el respaldo', set(new['installed']) - set(old['installed'])),
                                     ('Paquetes ausentes', set(old['installed']) - set(new['installed'])),
                                     ('Desactivados desde el respaldo', set(new['disabled']) - set(old['disabled'])),
                                     ('Ya no desactivados', set(old['disabled']) - set(new['disabled']))):
                    lines.extend([label + ':', *(sorted(items) or ['Ninguno']), ''])
        self.preview.setPlainText('\n'.join(lines))
        self.controls()

    def refresh(self):
        if self.process is not None or self.worker is not None:
            return
        self.current = None
        self.render()
        p = QProcess(self)
        self.process = p
        p.finished.connect(self.read_finished)
        p.errorOccurred.connect(self.read_error)
        self.controls()
        self.show_status('Leyendo configuración e inventario…')
        self.timer.start(15000)
        p.start(self.adb, ['-s', self.serial, 'shell', policy_read(INVENTORY_READ)])

    def release(self, kill=False):
        self.timer.stop()
        p, self.process = self.process, None
        if p is not None:
            for signal in (p.finished, p.errorOccurred):
                try:
                    signal.disconnect()
                except (RuntimeError, TypeError):
                    pass
            if p.state() == QProcess.ProcessState.NotRunning:
                p.deleteLater()
            else:
                p.finished.connect(p.deleteLater)
                if kill:
                    p.kill()
                if p.state() == QProcess.ProcessState.NotRunning:
                    p.deleteLater()
        self.controls()

    def timeout_read(self):
        self.release(kill=True)
        self.show_status('ADB no respondió en 15 segundos. Reintenta o vuelve al Dashboard.', True)

    def read_error(self, error):
        if self.process is not None and error == QProcess.ProcessError.FailedToStart:
            msg = self.process.errorString()
            self.release(kill=True)
            self.show_status(msg, True)

    def read_finished(self, code, status):
        if self.process is None:
            return
        out = bytes(self.process.readAllStandardOutput())
        err = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace')
        self.release()
        try:
            if code != 0 or status != QProcess.ExitStatus.NormalExit or err.strip():
                raise RuntimeError(err.strip() or 'Error ADB.')
            if len(out) > MAX_FILE:
                raise ValueError('Respuesta demasiado grande.')
            body, policy = split_policy(out.decode('utf-8', errors='replace'))
            self.current = snapshot(body)
            self.device_policy = policy.bound(self.current['identity'])
            self.render()
            self.show_status('Diagnóstico actualizado. No se modificó nada.')
        except Exception as exc:
            self.show_status(str(exc), True)

    def choose_folder(self):
        path=QFileDialog.getExistingDirectory(self,'Carpeta de respaldos',str(self.folder))
        if path:
            self.folder=path
            self.settings.setValue('folder',path)
            self.folder_label.setText(path)
            self.load_history()

    def load_history(self):
        self.history_list.clear()
        try:
            files=sorted((p for p in Path(self.folder).glob('RibbonTV*.json') if p.is_file()),
                         key=lambda p:p.stat().st_mtime,reverse=True)[:100]
            for path in files:
                st=path.stat()
                item=QListWidgetItem(f'{path.name}\n{datetime.fromtimestamp(st.st_mtime):%d/%m/%Y %H:%M} · {st.st_size/1024:.1f} KiB')
                item.setData(Qt.ItemDataRole.UserRole,str(path))
                self.history_list.addItem(item)
        except OSError:
            pass
        if not self.history_list.count():
            item=QListWidgetItem('Sin respaldos en esta carpeta')
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.history_list.addItem(item)

    def history_selected(self,item):
        path=item.data(Qt.ItemDataRole.UserRole)
        if path and self.process is None and self.worker is None:
            self.load_file(path)

    def export_file(self):
        if self.current is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Exportar respaldo', str(Path(self.folder)/('RibbonTV-respaldo-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '.json')), 'JSON (*.json)')
        if not path:
            return
        try:
            if not path.lower().endswith('.json'):
                raise ValueError('Selecciona un nombre terminado en .json.')
            raw = encode(self.current)
            f = QSaveFile(path)
            if not f.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(f.errorString())
            if f.write(raw) != len(raw):
                f.cancelWriting()
                raise OSError('Escritura incompleta.')
            if not f.commit():
                raise OSError(f.errorString())
            self.folder=str(Path(path).parent)
            self.settings.setValue('folder',self.folder)
            self.folder_label.setText(self.folder)
            self.load_history()
            self.show_status('Respaldo guardado: ' + path)
        except Exception as exc:
            self.show_status(str(exc), True)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir respaldo', str(self.folder), 'JSON (*.json)')
        if not path:
            return
        self.load_file(path)

    def load_file(self,path):
        self.saved = None
        try:
            with Path(path).open('rb') as f:
                self.saved = decode(f.read(MAX_FILE + 1))
            self.backup_path=path
            self.file_label.setText('Archivo: ' + Path(path).name)
            self.show_status('Archivo cargado. No se modificó nada.')
        except Exception as exc:
            self.backup_path=None
            self.file_label.setText('Ningún archivo válido abierto')
            self.show_status('Archivo rechazado: ' + str(exc), True)
        self.render()

    def restore(self):
        if not self.device_policy.allow_settings_changes or not self.restore_button.isEnabled():
            return
        if QMessageBox.question(self, 'Restaurar animaciones', '¿Restaurar únicamente las tres animaciones del archivo? '
                                'Se guardarán los valores actuales en Optimizador. No se cambiarán aplicaciones ni launcher.',
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.worker = RestoreWorker(self.adb, self.serial, self.saved, self)
        self.worker.outcome.connect(self.restore_outcome)
        self.worker.finished.connect(self.worker_finished)
        self.controls()
        self.show_status('Verificando identidad y restaurando. No desconectes la TV…')
        self.worker.start()

    @Slot(str, bool)
    def restore_outcome(self, message, error):
        self.current = None
        self.render()
        self.show_status(message + ' Actualiza el diagnóstico para consultar el estado actual.', error)

    @Slot()
    def worker_finished(self):
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.deleteLater()
        self.controls()

    def done(self, result):
        if self.worker is not None:
            return
        self.release(kill=True)
        super().done(result)
