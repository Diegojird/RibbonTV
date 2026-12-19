import shutil
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, QSize, QSettings, QEvent, QProcess
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QFrame, QProgressBar, QLineEdit,
    QStackedWidget, QScrollArea, QSizePolicy, QSizeGrip,
)

from dataclasses import replace
from core.capabilities import CapabilityStatus, default_capabilities, detect_performance_metrics
from core.metrics import cpu_percent
from core.fastremote_diagnostic import authentication_reference, authentication_summary, diagnose_fastremote
from core.remote_capabilities import REMOTE_READ, RemoteEvidence, parse_remote_evidence, verified_adb_keys
from core.metric_history import MetricHistory, MAX_GAP
from core.dashboard_overview import Overview, OVERVIEW_READ, OVERVIEW_INTERVAL, parse_overview
from core.devices import endpoint, authorized_devices, advertised_adb_endpoints
from core.registry import load_records
from ui.discovery import DiscoveryWorker
from ui.chrome import TitleBar, QInputDialog, QMessageBox
from ui.liquid_scroll import install_liquid_scrollbars, uninstall_liquid_scrollbars
from ui.adb_runner import AdbRunner
from ui.remote import RemoteDialog
from ui.remote_verification import RemoteVerificationDialog
from ui.floating_remote import FloatingRemoteWindow
from ui.native_remote import DirectRemote
from ui.metric_chart import MetricHistoryCard
from ui.obsidian import ObsidianBackdrop, GlassFrame, SatinMeter, AnimationCard, ResponsiveRow, ActionStrip, action_tile, picture, glyph, glass_combo
from ui.cinema import panel, RemoteSilhouette
from ui.apps import AppsDialog
from ui.optimizer import OptimizerDialog
from ui.launchers import LaunchersDialog
from ui.screenshots import ScreenshotsDialog
from ui.backups import BackupsDialog

VERSION = '0.9.0-beta.2'
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'


def asset_icon(name):
    return QIcon(str(ASSETS / 'icons' / f'{name}.svg'))


def art(name, width, height):
    label = QLabel()
    label.setObjectName('ribbonArt')
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setFixedSize(width, height)
    icon = QIcon(str(ASSETS / name))
    label.setPixmap(icon.pixmap(QSize(width, height)))
    return label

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


class MetricCard(GlassFrame):
    def __init__(self, title, icon):
        super().__init__()
        self.setObjectName('card')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 13, 13, 12)
        layout.setSpacing(8)
        label = QLabel(title)
        label.setObjectName('metricTitle')
        label.setWordWrap(True)
        self.value = QLabel('—')
        self.value.setObjectName('metricCompact')
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.detail = QLabel('Sin datos')
        self.detail.setObjectName('metricDetail')
        self.detail.setWordWrap(True)
        heading = QHBoxLayout()
        heading.setSpacing(7)
        heading.addWidget(glyph(icon, 28))
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(label)
        text.addWidget(self.detail)
        heading.addLayout(text, 1)
        heading.addWidget(self.value)
        layout.addLayout(heading)
        self.bar = SatinMeter()
        layout.addWidget(self.bar)

    def update_metric(self, percent, detail):
        self.value.setText('—' if percent is None else f'{percent:.1f}%')
        self.bar.setValue(0 if percent is None else max(0, min(100, round(percent))))
        self.detail.setText(detail)


class RibbonTV(QWidget):
    def __init__(self, *, offline=False):
        super().__init__()
        self.setObjectName('ribbonRoot')
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        install_liquid_scrollbars()
        self.backdrop = ObsidianBackdrop()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(f'RibbonTV v{VERSION} — Obsidian Cinema')
        self.setWindowIcon(QIcon(str(ASSETS / 'ribbon-logo.svg')))
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else None
        self.resize(min(1480, area.width() - 24) if area else 1280,
                    min(860, area.height() - 36) if area else 800)
        self.setMinimumSize(1060, 700)
        self.adb = find_adb()
        self.direct = DirectRemote(self)
        self.previous_cpu = None
        self.history = MetricHistory()
        self.capabilities = default_capabilities()
        self.snapshot_target = None
        self.history_target = None
        self.overview = Overview()
        self.overview_attempt = None
        self.overview_target = None
        self.operation = None
        self.pending_connection = None
        self.registry_settings = QSettings('RibbonTV','Devices')
        self.records = load_records(self.registry_settings.value('records','{}'))
        self.last_device = self.registry_settings.value('last','') or ''
        self.preferred_device = self.registry_settings.value('preferred','') or ''
        self.auto_attempted = False
        self.scan_worker = None
        self.scan_result = None
        self.pending_section = None

        self.active_module = None
        self.module_scroll = None
        self.closing = False
        self.floating_remote = None
        shell = QVBoxLayout(self)
        shell.setContentsMargins(3,3,3,3)
        shell.setSpacing(0)
        self.chrome = TitleBar(self)
        shell.addWidget(self.chrome)
        root = QHBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        shell.addLayout(root, 1)
        # The grip overlays the lower-right corner instead of reserving
        # a full-width row that interrupted the sidebar.
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        self.sidebar = sidebar
        sidebar.setFixedWidth(228)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 14, 12, 16)
        side.setSpacing(5)
        logo = picture('obsidian-mark.png', 170, 108)
        side.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        brand = QLabel('RibbonTV')
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.setObjectName('brand')
        side.addWidget(brand)
        edition = QLabel('Android TV Manager')
        edition.setObjectName('eyebrow')
        edition.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side.addWidget(edition)
        side.addSpacing(12)
        self.nav = {}
        for key, text in (('home','Inicio'), ('connection','Conexión'),
                          ('remote','Control remoto'), ('apps','Aplicaciones'),
                          ('optimizer','Optimizador'), ('launchers','Launchers'),
                          ('screenshots','Capturas'), ('backups','Respaldo y\nrestauración')):
            button = QPushButton(asset_icon(key), text)
            button.setIconSize(QSize(21, 21))
            button.setObjectName('navButton')
            button.setCheckable(key != 'remote')
            button.setAutoExclusive(False)
            button.clicked.connect(lambda checked=False, k=key: self.navigate(k))
            side.addWidget(button)
            self.nav[key] = button
        side.addStretch()
        note = QLabel('Sin root · FastRemote + ADB')
        note.setObjectName('sidebarFooter')
        note.setWordWrap(True)
        side.addWidget(note)
        root.addWidget(sidebar)

        body = QVBoxLayout()
        body.setContentsMargins(17, 13, 17, 10)
        body.setSpacing(10)
        root.addLayout(body, 1)
        self.header = QFrame()
        self.header.setObjectName('dashboardHeader')
        header = QHBoxLayout(self.header)
        header.setContentsMargins(5, 6, 5, 6)
        header.setSpacing(14)
        heading = QVBoxLayout()
        heading.setSpacing(3)
        self.section_title = QLabel('Bienvenido a <span style="color:#efa5ba;">RibbonTV</span>')
        self.section_title.setTextFormat(Qt.TextFormat.RichText)
        self.section_title.setObjectName('title')
        self.section_title.setWordWrap(True)
        heading.addWidget(self.section_title)
        self.header_subtitle = QLabel('Gestión y optimización de tu Android TV')
        self.header_subtitle.setObjectName('subtitle')
        self.header_subtitle.setWordWrap(True)
        heading.addWidget(self.header_subtitle)
        header.addLayout(heading, 1)
        capsule = GlassFrame(radius=15)
        capsule.setObjectName('connectionCapsule')
        capsule_layout = QHBoxLayout(capsule)
        capsule_layout.setContentsMargins(11, 8, 11, 8)
        capsule_layout.setSpacing(10)
        capsule_layout.addWidget(glyph('display', 28))
        capsule_text = QVBoxLayout()
        capsule_text.setSpacing(2)
        self.header_device = QLabel('Android TV')
        self.header_device.setObjectName('capsuleTitle')
        self.header_device.setTextFormat(Qt.TextFormat.PlainText)
        self.header_device.setWordWrap(False)
        self.header_device.setMinimumWidth(116)
        self.header_device.setMaximumWidth(190)
        self.header_endpoint = QLabel('Sin TV seleccionada')
        self.header_endpoint.setObjectName('capsuleIP')
        self.header_endpoint.setTextFormat(Qt.TextFormat.PlainText)
        capsule_text.addWidget(self.header_device)
        capsule_text.addWidget(self.header_endpoint)
        capsule_layout.addLayout(capsule_text)
        self.status = QLabel('● Buscando')
        self.status.setObjectName('connectionBadge')
        capsule_layout.addWidget(self.status)
        header.addWidget(capsule)
        self.header_refresh = QPushButton(asset_icon('refresh'), '')
        self.header_refresh.setObjectName('headerButton')
        self.header_refresh.setIconSize(QSize(25, 25))
        self.header_refresh.setFixedSize(41, 41)
        self.header_refresh.setToolTip('Actualizar datos y conexión')
        self.header_refresh.clicked.connect(self.refresh_dashboard)
        header.addWidget(self.header_refresh)
        body.addWidget(self.header)
        self.stack = QStackedWidget()
        self.stack.setObjectName('dashboardStack')
        self.stack.setAutoFillBackground(False)
        body.addWidget(self.stack, 1)
        self.notice = QLabel('')
        self.notice.setWordWrap(True)
        self.notice.setObjectName('muted')
        body.addWidget(self.notice)
        footer = GlassFrame(radius=9)
        footer.setObjectName('dashboardFooter')
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(10, 6, 10, 6)
        footer_layout.setSpacing(12)
        self.footer_connection = QLabel('● Conexión ADB pendiente')
        self.footer_connection.setObjectName('footerConnection')
        footer_layout.addWidget(self.footer_connection)
        self.footer_resolution = QLabel('Pantalla: —')
        self.footer_resolution.setObjectName('footerText')
        self.footer_resolution.setToolTip('Tamaño de pantalla informado por Android (wm size)')
        footer_layout.addWidget(self.footer_resolution)
        footer_layout.addStretch(1)
        self.footer_updated = QLabel('Última lectura: —')
        self.footer_updated.setObjectName('footerText')
        footer_layout.addWidget(self.footer_updated)
        version = QLabel(f'RibbonTV v{VERSION} · Cinema')
        version.setObjectName('footerText')
        footer_layout.addWidget(version)
        body.addWidget(footer)

        self.home_page = QWidget()
        self.home_page.setObjectName('homePage')
        self.home_page.setAutoFillBackground(False)
        home_row = QHBoxLayout(self.home_page)
        home_row.setContentsMargins(0, 0, 0, 0)
        home_row.setSpacing(14)
        # Scroll only the content column on small screens; the remote stays visible.
        content_scroll = QScrollArea()
        content_scroll.setObjectName('dashboardScroll')
        content_scroll.viewport().setObjectName('dashboardViewport')
        content_scroll.viewport().setAutoFillBackground(False)
        content_scroll.setWidgetResizable(True)
        content_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.home_content = QWidget()
        self.home_content.setObjectName('homeContent')
        self.home_content.setAutoFillBackground(False)
        layout = QVBoxLayout(self.home_content)
        layout.setContentsMargins(0, 0, 2, 0)
        layout.setSpacing(12)
        content_scroll.setWidget(self.home_content)
        home_row.addWidget(content_scroll, 1)
        hero = GlassFrame(radius=20)
        hero.setObjectName('hero')
        hero_row = QHBoxLayout(hero)
        hero_row.setContentsMargins(16, 10, 16, 10)
        hero_row.setSpacing(20)
        hero_row.addWidget(picture('obsidian-tv.png', 238, 143))
        hero_layout = QVBoxLayout()
        hero_layout.setSpacing(7)
        self.info = QLabel('Android TV')
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        self.info.setObjectName('deviceInfo')
        hero_layout.addWidget(self.info)
        self.model_info = QLabel('Sin dispositivo seleccionado')
        self.model_info.setObjectName('subtitle')
        self.model_info.setTextFormat(Qt.TextFormat.PlainText)
        self.model_info.setWordWrap(True)
        hero_layout.addWidget(self.model_info)
        self.launcher_info = QLabel('Launcher: —')
        self.launcher_info.setObjectName('muted')
        self.launcher_info.setTextFormat(Qt.TextFormat.PlainText)
        self.launcher_info.setWordWrap(True)
        hero_layout.addWidget(self.launcher_info)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.apps_chip = QLabel('— apps')
        self.disabled_chip = QLabel('— desactivadas')
        self.apps_chip.setToolTip('Paquetes instalados para el usuario 0 de Android')
        self.disabled_chip.setToolTip('Paquetes desactivados para el usuario 0 de Android')
        for chip in (self.apps_chip, self.disabled_chip):
            chip.setObjectName('infoChip')
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chips.addWidget(chip)
        chips.addStretch(1)
        hero_layout.addLayout(chips)
        hero_row.addLayout(hero_layout, 1)
        layout.addWidget(hero)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.cpu = MetricCard('CPU', 'cpu')
        self.ram = MetricCard('RAM', 'ram')
        self.disk = MetricCard('Almacenamiento', 'disk')
        for card, color in ((self.cpu,'#edb2a3'), (self.ram,'#c3a6d8'), (self.disk,'#e6bf82')):
            card.value.setStyleSheet(f'color: {color};')
            card.bar.setAccent(color)
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        self.history_card = MetricHistoryCard(self.history)
        self.animation_card = AnimationCard()
        performance = ResponsiveRow(threshold=620)
        performance.add(self.history_card, 3)
        performance.add(self.animation_card, 2)
        layout.addWidget(performance)
        quick = GlassFrame(radius=17)
        quick.setObjectName('card')
        q = QVBoxLayout(quick)
        q.setContentsMargins(12, 10, 12, 12)
        q.setSpacing(8)
        label = QLabel('Acciones rápidas')
        label.setObjectName('cardTitle')
        q.addWidget(label)
        self.dashboard_refresh = action_tile('Actualizar\nconexión', 'refresh', 'Actualizar datos de la TV')
        self.dashboard_refresh.clicked.connect(self.refresh_dashboard)
        self.optimizer_button = action_tile('Optimizar\nsistema', 'optimizer', 'Diagnóstico y ajustes con confirmación')
        self.apps_button = action_tile('Gestionar\napps', 'apps', 'Administrar aplicaciones')
        self.launchers_button = action_tile('Gestionar\ninicio', 'launchers', 'Administrar launchers')
        self.screenshots_button = action_tile('Capturar\npantalla', 'screenshots', 'Capturar pantalla')
        self.backups_button = action_tile('Crear\nrespaldo', 'backups', 'Respaldo y restauración')
        self.remote_button = action_tile('Control\nremoto', 'remote', 'Control remoto')
        self.module_buttons = dict(zip(('remote','apps','optimizer','launchers','screenshots','backups'),
            (self.remote_button,self.apps_button,self.optimizer_button,self.launchers_button,self.screenshots_button,self.backups_button)))
        for key, button in self.module_buttons.items():
            button.setEnabled(False)
            button.clicked.connect(lambda checked=False, k=key: self.navigate(k))
        q.addWidget(ActionStrip((self.dashboard_refresh, self.optimizer_button, self.apps_button,
                self.launchers_button, self.screenshots_button, self.backups_button, self.remote_button)))
        layout.addWidget(quick)
        hint = QLabel('Las métricas se actualizan cada 3 segundos en Inicio. Los espacios del historial indican lecturas pausadas o no disponibles.')
        hint.setObjectName('muted')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch()
        remote_card = GlassFrame(radius=21)
        remote_card.setObjectName('remoteCard')
        remote_card.setMinimumWidth(284)
        remote_card.setMaximumWidth(320)
        self.remote_card = remote_card
        self.remote_layout = QVBoxLayout(remote_card)
        self.remote_layout.setContentsMargins(3, 3, 3, 3)
        self.home_remote = RemoteDialog(self.adb, '', remote_card, compact=True,
                                        before_send=self.before_home_remote, direct=self.direct,
                                        before_native=self.before_native_remote,
                                        detach=self.open_floating_remote)
        self.home_remote.setWindowFlags(Qt.WindowType.Widget)
        self.home_remote.setObjectName('homeRemote')
        self.remote_layout.addWidget(self.home_remote)
        self.floating_placeholder = QWidget(remote_card)
        self.floating_placeholder.setObjectName('floatingPlaceholder')
        placeholder = QVBoxLayout(self.floating_placeholder)
        placeholder.setContentsMargins(12, 12, 12, 12)
        placeholder.setSpacing(12)
        detached_title = QLabel('Control remoto')
        detached_title.setObjectName('cardTitle')
        placeholder.addWidget(detached_title)
        placeholder.addWidget(RemoteSilhouette(), 0, Qt.AlignmentFlag.AlignHCenter)
        detached_status = QLabel('● Mando flotante activo')
        detached_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detached_status.setStyleSheet('color: #c9a9c9;')
        placeholder.addWidget(detached_status)
        show_remote = QPushButton(asset_icon('remote'), 'Mostrar mando')
        show_remote.setObjectName('cinemaPrimary')
        show_remote.clicked.connect(self.open_floating_remote)
        placeholder.addWidget(show_remote)
        attach = QPushButton(asset_icon('back'), 'Volver a acoplar')
        attach.setObjectName('cinemaSecondary')
        attach.clicked.connect(self.close_floating_remote)
        placeholder.addWidget(attach)
        self.floating_placeholder.hide()
        self.remote_layout.addWidget(self.floating_placeholder)
        self.remote_layout.addStretch()
        home_row.addWidget(remote_card)
        self.stack.addWidget(self.home_page)

        self.connection_page = QWidget()
        self.connection_page.setObjectName('connectionPage')
        self.connection_page.setAutoFillBackground(False)
        connection_outer = QVBoxLayout(self.connection_page)
        connection_outer.setContentsMargins(0, 0, 0, 0)
        connection_scroll = QScrollArea()
        connection_scroll.setObjectName('dashboardScroll')
        connection_scroll.viewport().setObjectName('dashboardViewport')
        connection_scroll.setWidgetResizable(True)
        connection_scroll.setFrameShape(QFrame.Shape.NoFrame)
        connection_outer.addWidget(connection_scroll)
        connection_content = QWidget()
        connection_content.setObjectName('transparentPanel')
        connection_scroll.setWidget(connection_content)
        conn = QVBoxLayout(connection_content)
        conn.setContentsMargins(0, 0, 2, 0)
        conn.setSpacing(12)
        connected, connected_box = panel('Televisión seleccionada', 'display', radius=20)
        tv_row = QHBoxLayout()
        tv_row.addWidget(picture('obsidian-tv.png', 160, 96))
        identity = QVBoxLayout()
        self.connection_name = QLabel('Android TV')
        self.connection_name.setObjectName('cinemaHeading')
        self.connection_name.setTextFormat(Qt.TextFormat.PlainText)
        self.connection_model = QLabel('Sin TV seleccionada')
        self.connection_model.setWordWrap(True)
        self.connection_model.setTextFormat(Qt.TextFormat.PlainText)
        self.connection_address = QLabel('IP · —')
        self.connection_address.setTextFormat(Qt.TextFormat.PlainText)
        self.connection_state = QLabel('● Sin conexión')
        self.connection_state.setObjectName('muted')
        for label in (self.connection_name, self.connection_model, self.connection_address, self.connection_state):
            identity.addWidget(label)
        tv_row.addLayout(identity, 1)
        connected_box.addLayout(tv_row)
        conn.addWidget(connected)
        authorized, authorized_box = panel('Dispositivos autorizados', 'connection')
        discovery_card, discovery_box = panel('Buscar en red local', 'refresh')
        manual_card, manual_box = panel('Conexión manual', 'display')
        controls = QHBoxLayout()
        self.devices = glass_combo(QComboBox())
        self.devices.setObjectName('connectionGlassCombo')
        self.devices.setMinimumWidth(180)
        self.detect_button = QPushButton(asset_icon('refresh'), 'Actualizar ADB')
        self.detect_button.setToolTip('Actualizar dispositivos ADB autorizados')
        self.refresh_button = QPushButton(asset_icon('cpu'), 'Actualizar métricas')
        self.refresh_button.setEnabled(False)
        authorized_box.addWidget(self.devices)
        controls.addWidget(self.detect_button)
        controls.addWidget(self.refresh_button)
        controls.addStretch()
        authorized_box.addLayout(controls)
        self.detect_info = QLabel('Consulta conexiones ADB existentes; no busca televisiones nuevas en la red.')
        self.detect_info.setWordWrap(True)
        self.detect_info.setObjectName('muted')
        authorized_box.addWidget(self.detect_info)
        discovery = QHBoxLayout()
        self.discovery_results = glass_combo(QComboBox())
        self.discovery_results.setObjectName('connectionGlassCombo')
        self.discovery_results.addItem('Sin resultados de búsqueda', None)
        self.discovery_button = QPushButton('Buscar en red')
        self.use_address_button = QPushButton('Usar dirección')
        self.use_address_button.setEnabled(False)
        discovery_box.addWidget(self.discovery_results)
        discovery.addWidget(self.discovery_button)
        discovery.addWidget(self.use_address_button)
        discovery.addStretch()
        discovery_box.addLayout(discovery)
        self.discovery_info = QLabel('Busca anuncios mDNS y candidatos con ADB en la red local. No conecta sin tu selección.')
        self.discovery_info.setWordWrap(True)
        self.discovery_info.setObjectName('muted')
        discovery_box.addWidget(self.discovery_info)
        discovery_cards = ResponsiveRow(threshold=760)
        discovery_cards.add(authorized, 1)
        discovery_cards.add(discovery_card, 1)
        conn.addWidget(discovery_cards)
        saved, saved_box = panel('Dispositivos guardados','backups')
        self.saved_devices = glass_combo(QComboBox())
        self.saved_devices.setObjectName('connectionGlassCombo')
        saved_box.addWidget(self.saved_devices)
        saved_actions = QHBoxLayout()
        self.saved_connect = QPushButton('Conectar guardado')
        self.saved_rename = QPushButton('Renombrar')
        self.saved_forget = QPushButton('Olvidar')
        self.saved_favorite = QPushButton('Preferido')
        for button in (self.saved_connect,self.saved_rename,self.saved_forget,self.saved_favorite):
            saved_actions.addWidget(button)
        saved_box.addLayout(saved_actions)
        conn.addWidget(saved)
        self.saved_connect.clicked.connect(self.connect_saved)
        self.saved_rename.clicked.connect(self.rename_saved)
        self.saved_forget.clicked.connect(self.forget_saved)
        self.saved_favorite.clicked.connect(self.favorite_saved)
        self.render_saved()
        connection = QHBoxLayout()
        self.address = QLineEdit()
        self.address.setObjectName('connectionGlassInput')
        self.address.setPlaceholderText('IP local de la TV (puerto opcional)')
        self.connect_button = QPushButton('Conectar')
        self.disconnect_button = QPushButton('Desconectar')
        self.disconnect_button.setEnabled(False)
        manual_box.addWidget(self.address)
        connection.addWidget(self.connect_button)
        connection.addWidget(self.disconnect_button)
        connection.addStretch()
        manual_box.addLayout(connection)
        self.connection_info = QLabel('Conexión directa ADB · Puerto predeterminado: 5555')
        self.connection_info.setObjectName('muted')
        self.connection_info.setWordWrap(True)
        manual_box.addWidget(self.connection_info)
        transport, transport_box = panel('Modo de control remoto', 'remote')
        self.remote_connection_status = QLabel()
        self.remote_connection_status.setWordWrap(True)
        self.remote_connection_status.setObjectName('muted')
        transport_box.addWidget(self.remote_connection_status)
        self.remote_diagnostic = QLabel()
        self.remote_diagnostic.setObjectName('muted')
        self.remote_diagnostic.setWordWrap(True)
        self.remote_diagnostic.hide()
        transport_box.addWidget(self.remote_diagnostic)
        self.fastremote_previously_authenticated = False
        self.fastremote_keys_recorded = False
        self.fastremote_auth = QLabel()
        self.fastremote_auth.setWordWrap(True)
        self.fastremote_auth.hide()
        transport_box.addWidget(self.fastremote_auth)
        self.fastremote_diagnostic = QLabel()
        self.fastremote_diagnostic.setObjectName('muted')
        self.fastremote_diagnostic.setWordWrap(True)
        self.fastremote_diagnostic.setTextFormat(Qt.TextFormat.PlainText)
        self.fastremote_diagnostic.hide()
        transport_box.addWidget(self.fastremote_diagnostic)
        transport_actions = QHBoxLayout()
        self.remote_mode_button = QPushButton('Usar ADB')
        self.remote_mode_button.clicked.connect(self.toggle_remote_transport)
        self.remote_mode_badge = QLabel('FastRemote / ADB')
        self.remote_mode_badge.setObjectName('cinemaMode')
        transport_box.addWidget(self.remote_mode_badge)
        transport_actions.addWidget(self.remote_mode_button)
        self.remote_reconnect_button = QPushButton('Reconectar FastRemote')
        self.remote_reconnect_button.clicked.connect(lambda: self.direct.reconnect())
        transport_actions.addWidget(self.remote_reconnect_button)
        self.remote_pair_button = QPushButton('Vincular FastRemote')
        self.remote_pair_button.clicked.connect(lambda: self.direct.reconnect(pair=True))
        transport_actions.addWidget(self.remote_pair_button)
        transport_actions.addStretch()
        transport_box.addLayout(transport_actions)
        pin = QHBoxLayout()
        self.remote_pin = QLineEdit()
        self.remote_pin.setObjectName('connectionGlassInput')
        self.remote_pin.setPlaceholderText('Código mostrado en la TV')
        self.remote_pin.setMaxLength(6)
        self.remote_pin.returnPressed.connect(self.submit_remote_pin)
        self.remote_pin_button = QPushButton('Aceptar')
        self.remote_pin_button.clicked.connect(self.submit_remote_pin)
        pin.addWidget(self.remote_pin, 1)
        pin.addWidget(self.remote_pin_button)
        transport_box.addLayout(pin)
        self.remote_simulation_button = QPushButton('Simular navegación sin usar la TV')
        self.remote_simulation_button.clicked.connect(self.open_remote_simulation)
        transport_box.addWidget(self.remote_simulation_button)
        manage_cards = ResponsiveRow(threshold=760)
        manage_cards.add(manual_card, 1)
        manage_cards.add(transport, 1)
        conn.addWidget(manage_cards)
        def update_connection_glass(_value):
            for surface in connection_content.findChildren(GlassFrame):
                surface.update()
        connection_scroll.verticalScrollBar().valueChanged.connect(update_connection_glass)
        self.direct.changed.connect(self.update_remote_transport)
        self.home_remote.activity_changed.connect(self.update_remote_transport)
        self.home_remote.activity_changed.connect(self.update_connection_busy)
        self.update_remote_transport()
        conn.addStretch()
        self.stack.addWidget(self.connection_page)
        self.select_nav('home')

        self.remote_probe = AdbRunner(self)
        self.remote_probe.completed.connect(self.remote_probe_finished)
        self.remote_probe_target = None
        self.runner = AdbRunner(self)
        self.runner.completed.connect(self.on_finished)
        self.poll = QTimer(self)
        self.poll.setInterval(3000)
        self.poll.timeout.connect(self.refresh)
        self.detect_button.clicked.connect(self.detect)
        self.discovery_button.clicked.connect(self.discover)
        self.use_address_button.clicked.connect(self.use_discovered_address)
        self.refresh_button.clicked.connect(self.refresh_selected_metrics)
        self.devices.currentIndexChanged.connect(self.device_changed)
        self.connect_button.clicked.connect(self.connect_tv)
        self.disconnect_button.clicked.connect(self.disconnect_tv)
        self.address.returnPressed.connect(self.connect_tv)
        self.resize_grip = QSizeGrip(self)
        self.resize_grip.setObjectName('ribbonResizeGrip')
        self.resize_grip.setFixedSize(15, 12)
        self.position_resize_grip()
        if not offline:
            self.poll.start()
            QTimer.singleShot(0, self.detect)

    def paintEvent(self, event):
        if hasattr(self, 'backdrop'):
            self.backdrop.paint(self, 0 if self.isMaximized() else 16)
        else:
            super().paintEvent(event)

    def position_resize_grip(self):
        if hasattr(self, "resize_grip"):
            self.resize_grip.move(self.width()-17, self.height()-14)
            self.resize_grip.setVisible(not self.isMaximized())
            self.resize_grip.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_resize_grip()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "chrome"):
            self.chrome.sync_state()
            self.position_resize_grip()
            self.update()

    def select_nav(self, key):
        for name, button in self.nav.items():
            button.setChecked(name == key)
        self.section_title.setText('Bienvenido a <span style="color:#efa5ba;">RibbonTV</span>'
                                   if key == 'home' else self.nav[key].text().replace('\n', ' '))
        self.header_subtitle.setVisible(key == 'home')
        self.header_refresh.setVisible(key == 'home')
        self.current_section = key

    def remote_transport_available(self):
        return not (self.home_remote.busy or self.home_remote.aux_open or
                    (isinstance(self.active_module, RemoteDialog) and
                     (self.active_module.busy or self.active_module.aux_open)))

    def update_fastremote_auth(self):
        serial = self.devices.currentData()
        observed = False
        if not serial or self.direct.serial != serial:
            self.fastremote_auth.clear()
            self.fastremote_auth.hide()
            self.home_remote.fastremote_summary = ''
        else:
            state = self.direct.state if self.direct.mode == 'native' else None
            previous = self.fastremote_previously_authenticated and self.remote_probe_target == serial
            observed = previous and self.fastremote_keys_recorded and state != 'unpaired'
            message = authentication_summary(previous, state, observed)
            self.fastremote_auth.setText(message)
            self.fastremote_auth.show()
            self.home_remote.fastremote_summary = message
        if self.home_remote.native_keys_observed != observed:
            self.home_remote.native_keys_observed = observed
            self.home_remote.update_key_hints()
        self.home_remote.update_connection_hint()

    def update_remote_transport(self):
        self.update_fastremote_auth()
        direct = self.direct
        native = direct.mode == 'native'
        usable = bool(direct.host) and self.remote_transport_available()
        self.remote_connection_status.setText(direct.message if native else
            'ADB · modo activo' if direct.serial else 'Conecta una TV para utilizar el mando.')
        self.remote_mode_badge.setText('FastRemote · conexión rápida' if native else 'ADB · modo activo')
        self.remote_mode_badge.setStyleSheet('color: #bceacb;' if native and direct.state == 'ready' else 'color: #e3c1a2;')
        self.remote_mode_button.setText('Cambiar a ADB' if native else 'Usar FastRemote')
        self.remote_mode_button.setEnabled(usable)
        self.remote_reconnect_button.setVisible(native and direct.state in ('ready', 'error', 'missing'))
        self.remote_pair_button.setVisible(native and direct.state in ('unpaired', 'error'))
        self.remote_reconnect_button.setEnabled(usable)
        self.remote_pair_button.setEnabled(usable)
        pin_visible = native and direct.state == 'pairing'
        self.remote_pin.setVisible(pin_visible)
        self.remote_pin_button.setVisible(pin_visible)
        if not pin_visible:
            self.remote_pin.clear()

    def update_connection_busy(self):
        idle = self.operation is None and not self.home_remote.busy and not self.home_remote.aux_open
        for button in (self.devices, self.detect_button, self.discovery_button,
                       self.connect_button, self.address):
            button.setEnabled(idle)
        self.use_address_button.setEnabled(idle and bool(self.discovery_results.currentData()))
        self.refresh_button.setEnabled(self.operation is None and not self.home_remote.busy and bool(self.devices.currentData()))
        self.disconnect_button.setEnabled(idle and ':' in (self.devices.currentData() or ''))
        if hasattr(self,'saved_devices'):
            self.saved_devices.setEnabled(idle)
            for button in (self.saved_connect,self.saved_rename,self.saved_forget,self.saved_favorite):
                button.setEnabled(idle and bool(self.saved_devices.currentData()))

    def toggle_remote_transport(self):
        if self.remote_transport_available():
            self.direct.toggle()

    def submit_remote_pin(self):
        self.direct.submit_pin(self.remote_pin.text())
        self.remote_pin.clear()

    def before_native_remote(self):
        # FastRemote remains independent from dashboard metrics, but a module
        # actively modifying/querying the TV should finish before another send.
        if self.closing or self.operation not in (None,'snapshot','overview'):
            return False
        module = self.active_module
        if module is None:
            return True
        for name in ('operation','maintenance_worker','worker','read_process'):
            if getattr(module,name,None) is not None:
                return False
        process=getattr(module,'process',None)
        return process is None or process.state()==QProcess.ProcessState.NotRunning

    def before_home_remote(self):
        # Remote commands take priority over a cancellable dashboard read.
        if self.closing or self.active_module is not None or self.pending_section is not None:
            return False
        if self.operation in ('snapshot', 'overview'):
            self.runner.cancel()
            self.end_operation()
        return self.operation is None

    def open_floating_remote(self):
        if self.closing:
            return
        if self.floating_remote is not None:
            self.floating_remote.show_remote()
            return
        if self.home_remote.busy:
            self.notice.setText('Espera a que termine el comando antes de separar el mando.')
            return
        self.remote_layout.removeWidget(self.home_remote)
        self.home_remote.detach_button.hide()
        self.floating_placeholder.show()
        self.floating_remote = FloatingRemoteWindow(self.home_remote, self)
        self.floating_remote.reattach_requested.connect(self.reattach_remote)
        self.floating_remote.show_remote()

    def close_floating_remote(self):
        if self.floating_remote is not None:
            self.floating_remote.close()

    def reattach_remote(self):
        window, self.floating_remote = self.floating_remote, None
        if window is None:
            return
        remote = window.take_remote()
        if remote is not None:
            remote.setParent(self.remote_card, Qt.WindowType.Widget)
            self.remote_layout.insertWidget(0, remote)
            remote.detach_button.show()
            remote.show()
        self.floating_placeholder.hide()
        if window.restore_dashboard and not self.closing:
            if self.isMinimized():
                self.showNormal()
            self.raise_()
            self.activateWindow()
        window.deleteLater()

    def navigate(self, key):
        if key == 'remote':
            # The side menu is now an action; the visible page remains intact.
            self.select_nav(self.current_section)
            if not self.home_remote.serial and self.devices.currentData():
                self.home_remote.set_target(self.adb, self.devices.currentData())
            if not self.home_remote.serial and self.floating_remote is None:
                self.notice.setText('Conecta y autoriza una TV en Conexión.')
            self.open_floating_remote()
            return
        if self.home_remote.busy:
            self.select_nav(self.current_section)
            self.notice.setText('Espera a que termine el comando del control remoto.')
            return
        if key != 'home':
            self.home_remote.keys.cancel()
        if key in ('home', 'connection'):
            self.pending_section = None
            self.notice.clear()
        if key == self.current_section:
            self.select_nav(key)
            return
        self.select_nav(self.current_section)
        if self.active_module is not None:
            self.active_module.reject()
            if self.active_module is not None:
                self.notice.setText('Hay una operación en curso. Espera a que termine antes de cambiar de sección.')
                return
        if key in ('home', 'connection'):
            self.stack.setCurrentWidget(self.home_page if key == 'home' else self.connection_page)
            self.select_nav(key)
            self.notice.clear()
            if key == 'home':
                self.home_remote.reload_shortcuts()
                self.poll.start()
                self.refresh()
            else:
                self.update_remote_transport()
                self.poll.stop()
                if self.operation in ('snapshot', 'overview'):
                    self.runner.cancel()
                    self.end_operation()
            return
        if self.operation == 'overview':
            self.runner.cancel()
            self.end_operation()
        if self.operation is not None:
            if self.operation == 'snapshot':
                self.pending_section = key
                self.notice.setText('Abriendo ' + self.nav[key].text().replace('\n', ' ') + ' al terminar la lectura…')
            else:
                self.notice.setText('Hay una operación de conexión en curso. Vuelve a intentar al finalizar.')
            return
        serial = self.devices.currentData()
        if not serial or not self.adb:
            self.navigate('connection')
            self.notice.setText('Conecta y autoriza una televisión antes de abrir este módulo.')
            return
        classes = {'apps': AppsDialog, 'optimizer': OptimizerDialog,
                   'launchers': LaunchersDialog, 'screenshots': ScreenshotsDialog, 'backups': BackupsDialog}
        self.poll.stop()
        dialog = classes[key](self.adb, serial, self)
        if key == 'screenshots':
            dialog.set_capture_status(self.capabilities.screenshots)
            dialog.capability_changed.connect(self.capture_status_changed)
        # Reuse validated dialog logic, including its guarded done() methods.
        dialog.setModal(False)
        dialog.setWindowFlags(Qt.WindowType.Widget)
        dialog.setObjectName("cinemaModule")
        dialog.setAutoFillBackground(False)
        # The page header already names the module, so do not repeat its title.
        for label in dialog.findChildren(QLabel, 'remoteTitle'):
            label.hide()
        scroll = QScrollArea()
        scroll.setObjectName("cinemaScroll")
        if key in ('apps', 'optimizer'):
            scroll.setProperty('appsScroll', True)  # Matching slim Cinema scrollbar.
        scroll.viewport().setObjectName("cinemaViewport")
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(dialog)
        # When scroll content moves, redraw glass at its new wallpaper coordinates.
        def refresh_glass(_value):
            for surface in dialog.findChildren(GlassFrame):
                surface.update()
        scroll.verticalScrollBar().valueChanged.connect(refresh_glass)
        scroll.horizontalScrollBar().valueChanged.connect(refresh_glass)
        self.active_module = dialog
        self.module_scroll = scroll
        self.stack.addWidget(scroll)
        dialog.finished.connect(lambda _result, d=dialog: self.module_finished(d))
        self.stack.setCurrentWidget(scroll)
        dialog.show()
        self.select_nav(key)
        self.notice.clear()

    def module_finished(self, dialog):
        if dialog is not self.active_module:
            return
        scroll = self.module_scroll
        self.active_module = None
        self.module_scroll = None
        self.stack.setCurrentWidget(self.home_page)
        self.stack.removeWidget(scroll)
        scroll.deleteLater()
        self.select_nav('home')
        self.home_remote.reload_shortcuts()
        self.overview_attempt = None
        self.notice.clear()
        self.poll.start()
        # Avoid starting a new ADB operation in the middle of navigation.
        QTimer.singleShot(0, lambda: self.refresh() if self.current_section == 'home' else None)

    def set_status(self, text, color):
        connected = color == '#4ade80'
        label = 'Conectado' if connected else 'Revisar' if color == '#fbbf24' else 'Sin conexión'
        self.status.setText('● ' + label)
        self.status.setToolTip(text)
        self.status.setStyleSheet(f'color: {color}; border: 1px solid {color};')
        self.footer_connection.setText('● Conexión ADB activa' if connected else '● ' + label)
        self.footer_connection.setStyleSheet(f'color: {color};')
        self.footer_connection.setToolTip(text)
        self.connection_state.setText('● ' + label)
        self.connection_state.setStyleSheet(f'color: {color};')
        self.connection_state.setToolTip(text)
        self.connection_name.setText(self.header_device.text())
        self.connection_model.setText(self.model_info.text())
        self.connection_address.setText('IP / ADB · ' + self.header_endpoint.text())
        if not connected:
            self.notice.setText(text[:300])

    def apply_overview(self, overview):
        self.overview = overview
        self.apps_chip.setText(f'{overview.installed} apps' if overview.installed is not None else '— apps')
        self.disabled_chip.setText(f'{overview.disabled} desactivadas' if overview.disabled is not None else '— desactivadas')
        self.launcher_info.setText('Launcher: ' + (overview.launcher or '—'))
        self.animation_card.update_values(overview.animations)
        self.footer_resolution.setText('Pantalla: ' + (overview.resolution or '—'))

    def capture_status_changed(self, serial, status):
        if serial != self.devices.currentData():
            return
        self.capabilities = replace(self.capabilities, screenshots=status)
        label, hint = {
            CapabilityStatus.UNKNOWN: ('Capturar\npantalla', 'Captura sin verificar'),
            CapabilityStatus.UNAVAILABLE: ('Reintentar\ncaptura', 'Captura no disponible. Puedes reintentar.'),
            CapabilityStatus.POSSIBLY_PROTECTED: ('Posible\nprotección', 'Posible contenido protegido en el último intento. Puedes reintentar.'),
            CapabilityStatus.AVAILABLE: ('Captura\ndisponible', 'La última captura fue válida. Se comprobará de nuevo en cada intento.'),
        }[status]
        self.screenshots_button.setText(label)
        self.screenshots_button.setToolTip(hint)
        self.screenshots_button.setAccessibleName(hint)

    def open_remote_simulation(self):
        dialog = RemoteVerificationDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()

    def display_remote_evidence(self, evidence):
        self.capabilities = replace(self.capabilities, remote_control=evidence.status)
        record = self.registry_settings.value('navigation/' + evidence.identity, '') if evidence.identity else ''
        verified = verified_adb_keys(evidence, record)
        self.home_remote.set_verified_adb_keys(verified)
        details = [evidence.reason]
        if len(verified) == 26:
            details.append('ADB · 26 de 26 botones con respuesta observada. Avance y retroceso comprobados '
                           'en la vista previa de YouTube.')
        elif verified:
            details.append('Derecha e izquierda verificadas por ADB en Projectivy. Resto de botones sin verificar.')
        elif evidence.status is CapabilityStatus.PASSIVE_COMPATIBLE:
            details.append('Pulsaciones sin verificar por ADB.')
        if evidence.text_advertised:
            details.append('Android anuncia entrada de texto.')

        message = ' '.join(details)
        self.remote_diagnostic.setText(message)
        self.remote_diagnostic.setVisible(bool(message))
        self.home_remote.passive_diagnostic = message
        self.home_remote.update_connection_hint()

    def check_remote_capabilities(self):
        self.remote_probe.cancel()
        self.clear_fastremote_diagnostic()
        serial = self.devices.currentData()
        self.remote_probe_target = serial
        if not serial or not self.adb or self.closing:
            self.display_remote_evidence(RemoteEvidence(reason=''))
            return
        self.display_remote_evidence(RemoteEvidence(reason='Consultando requisitos del mando ADB…'))
        self.remote_probe.start(self.adb, ['-s', serial, 'shell', REMOTE_READ], 10000)

    def remote_probe_finished(self, result):
        if self.closing or not self.remote_probe_target or self.remote_probe_target != self.devices.currentData():
            return
        evidence = parse_remote_evidence(result.text) if result.ok and not result.error_text.strip() else RemoteEvidence()
        self.display_remote_evidence(evidence)
        status, summary = diagnose_fastremote(self.remote_probe_target, evidence)
        self.capabilities = replace(self.capabilities, fast_remote=status)
        reference = authentication_reference(self.remote_probe_target, evidence)
        self.fastremote_previously_authenticated = bool(
            reference and self.registry_settings.value('fastremoteAuth/' + evidence.identity, '') == reference
        )
        self.fastremote_keys_recorded = bool(
            self.fastremote_previously_authenticated and
            self.registry_settings.value('fastremoteKeys25v1/' + evidence.identity, '') == reference
        )
        self.update_fastremote_auth()
        self.fastremote_diagnostic.setText(summary)
        self.fastremote_diagnostic.show()

    def clear_fastremote_diagnostic(self):
        self.fastremote_previously_authenticated = False
        self.fastremote_keys_recorded = False
        self.update_fastremote_auth()
        self.capabilities = replace(self.capabilities, fast_remote=CapabilityStatus.UNKNOWN)
        self.fastremote_diagnostic.clear()
        self.fastremote_diagnostic.hide()

    def reset_capabilities(self):
        self.clear_fastremote_diagnostic()
        self.remote_probe.cancel()
        self.remote_probe_target = None
        self.display_remote_evidence(RemoteEvidence(reason=''))
        self.capabilities = default_capabilities()
        self.capture_status_changed(self.devices.currentData(), CapabilityStatus.UNKNOWN)

    def clear_metrics(self, reset_history=False):
        self.capabilities = replace(self.capabilities, performance_metrics=CapabilityStatus.UNKNOWN)
        self.previous_cpu = None
        target = self.devices.currentData()
        if reset_history or target != self.history_target:
            self.history.clear()
            self.history_target = target
        else:
            self.history.gap()
        self.overview_target = target
        self.overview_attempt = None
        self.apply_overview(Overview())
        self.history_card.redraw()
        self.header_endpoint.setText(target or 'Sin TV seleccionada')
        self.header_device.setText('Android TV')
        self.info.setText('Android TV')
        self.model_info.setText('Sin datos actuales' if target else 'Sin dispositivo seleccionado')
        self.footer_updated.setText('Última lectura: —')
        self.connection_name.setText(self.header_device.text())
        self.connection_model.setText(self.model_info.text())
        self.connection_address.setText('IP / ADB · ' + self.header_endpoint.text())
        for card in (self.cpu, self.ram, self.disk):
            card.update_metric(None, 'Sin datos')

    def refresh_dashboard(self):
        if self.current_section != 'home':
            return
        if self.operation == 'overview':
            self.runner.cancel()
            self.end_operation()
        self.overview_attempt = None
        if not self.devices.currentData():
            if self.operation is None:
                self.detect()
            return
        self.check_remote_capabilities()
        self.refresh()

    def refresh_overview(self):
        serial = self.devices.currentData()
        now = time.monotonic()
        if (not serial or self.closing or self.current_section != 'home' or self.isMinimized()
                or self.active_module is not None or self.pending_section is not None
                or self.operation is not None or self.home_remote.busy):
            return
        if self.overview_attempt is not None and now - self.overview_attempt < OVERVIEW_INTERVAL:
            return
        self.overview_attempt = now
        self.overview_target = serial
        self.start('overview', ['-s', serial, 'shell', OVERVIEW_READ])

    def start(self, operation, args):
        if self.operation is not None or self.home_remote.busy or (self.home_remote.aux_open and operation not in ('snapshot', 'overview')):
            return
        if not self.adb:
            self.set_status('No se encontró ADB. Revisa platform-tools.', '#f87171')
            return
        self.operation = operation
        if operation == 'snapshot':
            self.snapshot_target = args[1]
        self.devices.setEnabled(False)
        # A diagnostic read must not make the home navigation unclickable.
        for button in self.module_buttons.values():
            button.setEnabled(operation in ('snapshot', 'overview') and bool(self.devices.currentData()))
        self.detect_button.setEnabled(False)
        self.discovery_button.setEnabled(False)
        self.use_address_button.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.connect_button.setEnabled(False)
        self.disconnect_button.setEnabled(False)
        self.address.setEnabled(False)
        self.update_connection_busy()
        self.runner.start(self.adb, args, 20000 if operation == 'connect' else 10000)

    def detect(self):
        if self.operation is not None or self.home_remote.busy or self.home_remote.aux_open:
            self.detect_info.setText('Hay una consulta en curso. Vuelve a intentar al finalizar.')
            return
        if not self.adb:
            self.detect_info.setText('No se encontró ADB. Revisa platform-tools.')
            return
        self.detect_info.setText('Consultando conexiones ADB…')
        self.start('detect', ['devices', '-l'])

    def discover(self):
        if self.operation is not None or self.home_remote.busy or self.home_remote.aux_open:
            return
        if not self.adb:
            self.discovery_info.setText('No se encontró ADB.')
            return
        self.discovery_info.setText('Consultando anuncios ADB de la red local…')
        self.discovery_results.clear()
        self.discovery_results.addItem('Buscando…', None)
        self.start('discovery', ['mdns', 'services'])

    def persist_records(self):
        self.registry_settings.setValue('records',json.dumps(self.records,ensure_ascii=False))
        self.registry_settings.setValue('last',self.last_device)
        self.registry_settings.setValue('preferred',self.preferred_device)
        self.registry_settings.sync()

    def render_saved(self):
        previous = self.saved_devices.currentData()
        self.saved_devices.clear()
        for target,record in sorted(self.records.items()):
            label = record['name'] or record['model'] or target
            self.saved_devices.addItem(('★ ' if target==self.preferred_device else '')+label+' · '+target,target)
        if not self.records:
            self.saved_devices.addItem('Sin dispositivos guardados',None)
        if previous in self.records:
            self.saved_devices.setCurrentIndex(self.saved_devices.findData(previous))
        elif self.preferred_device in self.records:
            self.saved_devices.setCurrentIndex(self.saved_devices.findData(self.preferred_device))
        elif self.last_device in self.records:
            self.saved_devices.setCurrentIndex(self.saved_devices.findData(self.last_device))
        for button in (self.saved_connect,self.saved_rename,self.saved_forget,self.saved_favorite):
            button.setEnabled(bool(self.records) and self.operation is None)

    def remember_authorized(self, output, found):
        for line in output.splitlines():
            fields=line.split()
            if len(fields)<2 or fields[0] not in found:
                continue
            try:
                target=endpoint(fields[0])
            except ValueError:
                continue
            model=next((x[6:].replace('_',' ') for x in fields[2:] if x.startswith('model:')),'')
            old=self.records.get(target,{'name':'','model':''})
            self.records[target]={'name':old['name'],'model':model[:80] or old['model']}
        self.persist_records()
        self.render_saved()

    def connect_saved(self):
        target=self.saved_devices.currentData()
        if target and self.operation is None:
            self.address.setText(target)
            self.connect_tv()

    def rename_saved(self):
        target=self.saved_devices.currentData()
        if self.operation is not None or target not in self.records:
            return
        name,ok=QInputDialog.getText(self,'Renombrar TV','Nombre del dispositivo guardado:',text=self.records[target]['name'] or self.records[target]['model'])
        if ok and name.strip():
            self.records[target]['name']=name.strip()[:80]
            self.persist_records()
            self.render_saved()

    def forget_saved(self):
        target=self.saved_devices.currentData()
        if self.operation is not None or target not in self.records:
            return
        if self.devices.findData(target)>=0:
            self.connection_info.setText('Desconecta primero esta TV. Olvidarla no revoca la autorización ADB.')
            return
        if QMessageBox.question(self,'Olvidar dispositivo','Se eliminará solo el registro local; no se revoca ADB.') != QMessageBox.StandardButton.Yes:
            return
        self.records.pop(target)
        if self.last_device==target:
            self.last_device=''
        if self.preferred_device==target:
            self.preferred_device=''
        self.persist_records()
        self.render_saved()

    def favorite_saved(self):
        target=self.saved_devices.currentData()
        if target in self.records and self.operation is None:
            self.preferred_device=target
            self.persist_records()
            self.render_saved()
            self.connection_info.setText('TV preferida para el próximo inicio de RibbonTV.')

    def complete_scan(self, found, error):
        self.scan_result=(found,error)

    def scan_finished(self):
        worker,self.scan_worker=self.scan_worker,None
        if worker: worker.deleteLater()
        candidates,error=self.scan_result or ([], 'Búsqueda interrumpida')
        advertised=self.advertised_candidates
        self.discovery_results.clear()
        for target in dict.fromkeys(advertised+candidates):
            self.discovery_results.addItem(target+(' · mDNS' if target in advertised else ' · candidato TCP'), target)
        if not self.discovery_results.count():
            self.discovery_results.addItem('Sin candidatos',None)
        self.end_operation()
        self.discovery_info.setText(f'{len(set(advertised+candidates))} candidato(s). Selecciona y conecta para verificar autorización.' + (' Búsqueda local limitada: '+error if error else ''))

    def use_discovered_address(self):
        target = self.discovery_results.currentData()
        if target:
            self.address.setText(target)
            self.address.setFocus()

    def connect_tv(self):
        if self.operation is not None or self.home_remote.busy or self.home_remote.aux_open:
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
        if self.operation is not None or self.home_remote.busy or self.home_remote.aux_open:
            return
        target = self.devices.currentData()
        if not target or ':' not in target:
            return
        self.pending_connection = ('disconnect', target)
        self.connection_info.setText(f'Desconectando {target}…')
        self.start('disconnect', ['disconnect', target])

    def device_changed(self, _index):
        if self.home_remote.busy or self.home_remote.aux_open:
            self.devices.blockSignals(True)
            self.devices.setCurrentIndex(self.devices.findData(self.home_remote.serial))
            self.devices.blockSignals(False)
            return
        self.home_remote.set_target(self.adb, self.devices.currentData())
        if self.devices.currentData() in self.records:
            self.last_device=self.devices.currentData()
            self.persist_records()
            self.render_saved()
        self.reset_capabilities()
        self.check_remote_capabilities()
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

    def refresh_selected_metrics(self):
        serial = self.devices.currentData()
        if serial and self.active_module is None and not self.closing and not self.home_remote.busy:
            self.start('snapshot', ['-s', serial, 'shell', SNAPSHOT])

    def refresh(self):
        if self.isMinimized() or self.current_section != 'home':
            return
        serial = self.devices.currentData()
        if serial and self.active_module is None and not self.closing and self.pending_section is None and not self.home_remote.busy:
            self.start('snapshot', ['-s', serial, 'shell', SNAPSHOT])

    def end_operation(self):
        self.operation = None
        self.devices.setEnabled(True)
        self.detect_button.setEnabled(True)
        self.discovery_button.setEnabled(True)
        self.use_address_button.setEnabled(bool(self.discovery_results.currentData()))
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
        self.update_connection_busy()

    def on_finished(self, result):
        operation = self.operation
        self.handle_result(result)
        if operation == 'snapshot' and self.pending_section is not None:
            key, self.pending_section = self.pending_section, None
            if not self.closing and result.ok and self.previous_cpu is not None:
                self.navigate(key)
            else:
                self.notice.setText('No se abrió el módulo: comprueba la conexión y vuelve a intentar.')

    def handle_result(self, result):
        output = result.text
        errors = result.error_text
        operation = self.operation
        self.end_operation()
        if operation == 'snapshot' and self.snapshot_target != self.devices.currentData():
            return
        if operation == 'detect':
            self.reset_capabilities()
        if operation == 'overview':
            if self.overview_target == self.devices.currentData():
                try:
                    if not result.ok:
                        raise ValueError('Información de TV no disponible.')
                    self.apply_overview(parse_overview(output))
                except ValueError:
                    self.apply_overview(Overview())
            return
        if operation == 'discovery':
            self.advertised_candidates = advertised_adb_endpoints(output) if result.ok else []
            self.operation = 'lan_scan'
            self.discovery_info.setText('Buscando candidatos TCP en tu red local…')
            self.scan_result = None
            self.scan_worker = DiscoveryWorker(self)
            self.scan_worker.outcome.connect(self.complete_scan)
            self.scan_worker.finished.connect(self.scan_finished)
            self.update_connection_busy()
            self.scan_worker.start()
            return
        if not result.ok:
            if operation == 'snapshot':
                self.direct.adb_health(self.devices.currentData(), False)
            if operation == 'detect':
                self.detect_info.setText('No se pudo consultar ADB: ' + result.error)
            self.clear_metrics()
            self.set_status(result.error, '#f87171')
            if self.pending_connection:
                self.connection_info.setText('No se pudo verificar la conexión: ' + result.error)
                self.pending_connection = None
            return
        if operation in ('connect', 'disconnect'):
            self.connection_info.setText((output + errors).strip() or 'Verificando conexión…')
            self.detect()
            return
        if operation == 'detect':
            old = self.devices.currentData()
            found = authorized_devices(output)
            self.remember_authorized(output,found)
            if not self.auto_attempted:
                self.auto_attempted = True
                remembered = self.preferred_device if self.preferred_device in self.records else self.last_device
                if not self.pending_connection and remembered in found:
                    old = remembered
                elif not self.pending_connection and remembered in self.records and not found:
                    self.address.setText(remembered)
                    self.connect_tv()
                    return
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
            selected=self.devices.currentData()
            if selected in self.records:
                self.last_device=selected
                self.persist_records()
                self.render_saved()
            self.home_remote.set_target(self.adb, selected)
            self.check_remote_capabilities()
            states = [line.split() for line in output.splitlines() if len(line.split()) >= 2]
            unauthorized = sum(parts[1] == 'unauthorized' for parts in states)
            offline = sum(parts[1] == 'offline' for parts in states)
            self.detect_info.setText(f'Consulta terminada: {len(found)} autorizado(s), {unauthorized} sin autorización, {offline} fuera de línea. '
                                     'Para una TV nueva, introduce su IP en Conexión manual.')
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
                if self.current_section == 'home':
                    self.refresh()
            else:
                self.set_status('Sin dispositivos ADB autorizados', '#f87171')
        elif operation == 'snapshot':
            status, data = detect_performance_metrics(output)
            if data is None:
                self.clear_metrics()
                self.footer_updated.setText('Métricas no disponibles')
                self.set_status('Lectura incompleta o inválida. Vuelve a actualizar.', '#fbbf24')
            self.capabilities = replace(self.capabilities, performance_metrics=status)
            if data is None:
                return
            now = time.monotonic()
            target = self.devices.currentData()
            if target != self.history_target:
                self.history.clear()
                self.history_target = target
                self.previous_cpu = None
            last_at = self.history.last_at
            if last_at is not None and now - last_at > MAX_GAP:
                self.previous_cpu = None
            cpu = cpu_percent(self.previous_cpu, data.cpu)
            self.previous_cpu = data.cpu
            used = data.ram_total - data.ram_available
            disk_used = data.disk_total - data.disk_available
            sample = self.history.append(cpu, 100 * used / data.ram_total,
                                         100 * disk_used / data.disk_total, now)
            self.cpu.update_metric(sample.cpu, 'Esperando 2ª lectura' if sample.cpu is None else 'Uso reciente')
            self.ram.update_metric(sample.ram,
                f'{used / 1024:.0f} / {data.ram_total / 1024:.0f} MiB')
            self.disk.update_metric(sample.disk,
                f'{disk_used / 1048576:.1f} / {data.disk_total / 1048576:.1f} GiB')
            self.history_card.redraw()
            name = f'{data.manufacturer} Android TV'
            self.info.setText(name)
            self.header_device.setText(name)
            self.header_endpoint.setText(target or 'Sin TV seleccionada')
            self.model_info.setText(f'{data.model} · Android {data.android}')
            self.footer_updated.setText('Última lectura: ' + datetime.now().strftime('%H:%M:%S'))
            self.set_status('Dispositivo conectado · Métricas verificadas', '#4ade80')
            self.direct.adb_health(target, True)
            self.notice.clear()
            QTimer.singleShot(0, self.refresh_overview)

    def closeEvent(self, event):
        if self.scan_worker is not None:
            self.notice.setText("Espera a que termine la búsqueda local.")
            event.ignore()
            return
        if self.home_remote.aux_open and self.home_remote.busy:
            self.notice.setText('Espera a que termine el envío del teclado o pad numérico.')
            event.ignore()
            return
        if self.active_module is not None:
            self.active_module.reject()
            if self.active_module is not None:
                self.notice.setText('Espera a que finalice la modificación antes de cerrar RibbonTV.')
                event.ignore()
                return
        self.closing = True
        self.home_remote.close_aux()
        self.close_floating_remote()
        self.pending_section = None
        self.poll.stop()
        self.runner.cancel()
        self.remote_probe.cancel()
        self.home_remote.runner.cancel()
        self.home_remote.keys.cancel()
        self.direct.close()
        uninstall_liquid_scrollbars()
        super().closeEvent(event)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    theme = ROOT / 'theme.qss'
    if theme.is_file():
        app.setStyleSheet(theme.read_text(encoding='utf-8'))
    smoke = '--smoke-test' in sys.argv
    window = RibbonTV(offline=smoke)
    if smoke:
        from core.native_remote import load_backend
        load_backend()
        if (not theme.is_file() or window.windowIcon().pixmap(32, 32).isNull()
                or not window.adb or not Path(window.adb).is_file()):
            sys.exit(2)
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        QTimer.singleShot(500, window.close)
    window.show()
    sys.exit(app.exec())
