"""Frameless detached remote; the original controller and session are borrowed."""
from PySide6.QtCore import QByteArray, QEvent, QPoint, Qt, QSettings, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QFrame, QScrollArea, QMenu, QPushButton
from ui.obsidian import GlassFrame, icon


class FloatingRemoteWindow(QWidget):
    reattach_requested = Signal()

    def __init__(self, remote, owner, settings=None):
        settings = settings if settings is not None else QSettings('RibbonTV', 'RibbonTV Manager')
        always_on_top = settings.value('remote/floating/alwaysOnTop', True, type=bool)
        flags = Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
        if always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.settings = settings
        self.owner = owner
        self.setObjectName('floatingRemoteWindow')
        self.setWindowTitle('RibbonTV | Mando flotante')  # Taskbar only.
        self.setWindowIcon(owner.windowIcon())
        self.setMinimumSize(276, 330)
        self.remote = remote
        self._returned = False
        self._drag_offset = None
        self.restore_dashboard = False

        # Secondary options remain accessible by right click without a toolbar.
        self.menu = QMenu(self)
        self.menu.setObjectName('floatingOptions')
        self.menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.menu.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.pin_button = QAction(icon('pin' if always_on_top else 'pin-off'), 'Siempre visible', self)
        self.pin_button.setCheckable(True)
        self.pin_button.setChecked(always_on_top)
        self.pin_button.toggled.connect(self.set_always_on_top)
        self.menu.addAction(self.pin_button)
        self.reattach_button = QAction(icon('restore'), 'Volver al panel', self)
        self.reattach_button.triggered.connect(self.return_to_panel)
        self.menu.addAction(self.reattach_button)
        self.menu.addAction(icon('minimize'), 'Minimizar', self.showMinimized)
        self.escape = QShortcut(QKeySequence('Esc'), self)
        self.escape.setContext(Qt.ShortcutContext.WindowShortcut)
        self.escape.activated.connect(self.close)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName('floatingRemoteScroll')
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.viewport().setObjectName('floatingRemoteViewport')
        self.card = GlassFrame(radius=26)
        self.card.setObjectName('card')
        self.content = QVBoxLayout(self.card)
        self.content.setContentsMargins(7, 6, 7, 13)
        self.content.setSpacing(3)
        self.scroll.setWidget(self.card)
        outer.addWidget(self.scroll, 1)

        remote.setParent(self.card, Qt.WindowType.Widget)
        remote.set_floating(True)
        self.content.addWidget(remote)
        self.acoplar_button = QPushButton('Acoplar')
        self.acoplar_button.setObjectName('floatingDock')
        self.acoplar_button.setFixedSize(112, 32)
        self.acoplar_button.setAutoDefault(False)
        self.acoplar_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.acoplar_button.setToolTip('Volver a colocar el mando en RibbonTV')
        self.acoplar_button.clicked.connect(self.return_to_panel)
        self.content.addWidget(self.acoplar_button,0,Qt.AlignmentFlag.AlignHCenter)
        remote.activity_changed.connect(self.update_acoplar)
        self.update_acoplar()
        remote.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        remote.show()
        # Drag only the background or indicator, never a key/edit field.
        self._drag_surfaces = {self, self.card, self.scroll.viewport(), remote, remote.connection_indicator}
        remote.connection_indicator.setCursor(Qt.CursorShape.SizeAllCursor)
        self._filtered = list(set([*self._drag_surfaces, *remote.findChildren(QWidget)]))
        for widget in self._filtered:
            widget.installEventFilter(self)

        self.content.activate()
        self.adjustSize()
        desired = max(550, self.card.sizeHint().height()+2)
        width = max(310, self.card.minimumSizeHint().width()+2)
        self.resize(width, desired)
        saved = self.settings.value('remote/floating/longGeometry')
        restored = isinstance(saved, QByteArray) and not saved.isEmpty() and self.restoreGeometry(saved)
        if not restored:
            # Keep the old position, but adopt the newly approved proportions.
            legacy = self.settings.value('remote/floating/framelessGeometry')
            restored = isinstance(legacy, QByteArray) and not legacy.isEmpty() and self.restoreGeometry(legacy)
            self.resize(width, desired)
            if not restored:
                screen = owner.screen() or QApplication.primaryScreen()
                if screen is not None:
                    area = screen.availableGeometry()
                    self.move(area.x() + max(0, area.width() - self.width() - 24),
                              area.y() + max(0, (area.height() - self.height()) // 2))

    def update_acoplar(self):
        self.acoplar_button.setEnabled(self.remote is not None and not self.remote.busy)

    @staticmethod
    def global_point(event):
        return event.globalPosition().toPoint() if hasattr(event, 'globalPosition') else event.globalPos()

    def eventFilter(self, widget, event):
        kind = event.type()
        if kind == QEvent.Type.ContextMenu:
            if self.remote is not None:
                self.menu.popup(self.global_point(event))
            return True
        if widget in self._drag_surfaces:
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_offset = self.global_point(event) - self.frameGeometry().topLeft()
                return True
            if kind == QEvent.Type.MouseMove and self._drag_offset is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    self.move(self.global_point(event) - self._drag_offset)
                    return True
                self._drag_offset = None
            if kind == QEvent.Type.MouseButtonRelease and self._drag_offset is not None:
                self._drag_offset = None
                self.ensure_on_screen()
                return True
        return super().eventFilter(widget, event)

    def show_remote(self):
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.ensure_on_screen()
        self.raise_()
        self.activateWindow()
        if self.remote is not None:
            self.remote.setFocus(Qt.FocusReason.OtherFocusReason)

    def ensure_on_screen(self):
        frame = self.frameGeometry()
        screens = QApplication.screens()
        if not screens:
            return
        # Preserve the monitor with the largest overlap; on short screens the
        # container scrolls rather than hiding keys or the Acoplar button.
        def overlap(screen):
            rect = frame.intersected(screen.availableGeometry())
            return rect.width()*rect.height()
        screen = max(screens,key=overlap)
        if not overlap(screen):
            screen = self.owner.screen() or QApplication.primaryScreen()
        area=screen.availableGeometry()
        self.resize(max(self.minimumWidth(), min(self.width(), area.width())),
                    max(self.minimumHeight(), min(self.height(), area.height())))
        self.move(max(area.x(), min(self.x(), area.x()+max(0,area.width()-self.width()))),
                  max(area.y(), min(self.y(), area.y()+max(0,area.height()-self.height()))))

    def set_always_on_top(self, checked):
        self.pin_button.setIcon(icon('pin' if checked else 'pin-off'))
        self.settings.setValue('remote/floating/alwaysOnTop', bool(checked))
        geometry = self.geometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        self.show()
        self.setGeometry(geometry)
        self.ensure_on_screen()

    def return_to_panel(self):
        self.restore_dashboard = True
        if not self.close():
            self.restore_dashboard = False

    def take_remote(self):
        remote, self.remote = self.remote, None
        if remote is not None:
            remote.activity_changed.disconnect(self.update_acoplar)
            for widget in self._filtered:
                widget.removeEventFilter(self)
            self._filtered.clear()
            self._drag_surfaces.clear()
            self.content.removeWidget(remote)
            remote.hide()
            remote.set_floating(False)
            remote.connection_indicator.unsetCursor()
        return remote

    def closeEvent(self, event):
        if not self._returned:
            if self.remote is not None and self.remote.busy and not self.owner.closing:
                self.remote.show_notice('Espera a que termine la operación del mando.', False)
                event.ignore()
                return
            self._returned = True
            self.settings.setValue('remote/floating/longGeometry', self.saveGeometry())
            self.settings.setValue('remote/floating/alwaysOnTop', self.pin_button.isChecked())
            self.settings.sync()
            self.reattach_requested.emit()
        event.accept()
