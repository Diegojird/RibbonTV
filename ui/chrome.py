"""Reusable RibbonTV window chrome and Spanish confirmation dialogs."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QDialog, QLabel, QPushButton, QHBoxLayout, QVBoxLayout,
                               QFrame, QMessageBox as NativeMessageBox, QSizeGrip,
                               QLineEdit, QInputDialog as NativeInputDialog)
from ui.obsidian import picture, glyph, icon


def chrome_icon(name, tooltip, size=32):
    button = QPushButton(icon(name), '')
    button.setObjectName('chromeClose' if name == 'close' else 'chromeButton')
    button.setIconSize(QSize(18,18))
    button.setFixedSize(size,size)
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setAutoDefault(False)
    return button


class DragHeader(QFrame):
    """Move only from the header, preserving all clickable child controls."""
    def __init__(self, window, maximize=False):
        super().__init__(window)
        self.owner = window
        self.maximize = maximize
        self.origin = None

    def toggle(self):
        self.owner.showNormal() if self.owner.isMaximized() else self.owner.showMaximized()

    def mouseDoubleClickEvent(self, event):
        if self.maximize and event.button() == Qt.MouseButton.LeftButton:
            self.toggle()
            event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.owner.windowHandle()
            if handle is not None and hasattr(handle, 'startSystemMove') and handle.startSystemMove():
                self.origin = None
            elif not self.owner.isMaximized():
                point = event.globalPosition().toPoint() if hasattr(event,'globalPosition') else event.globalPos()
                self.origin = point - self.owner.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            point = event.globalPosition().toPoint() if hasattr(event,'globalPosition') else event.globalPos()
            self.owner.move(point - self.origin)

    def mouseReleaseEvent(self, event):
        self.origin = None


class TitleBar(DragHeader):
    def __init__(self, window):
        super().__init__(window, maximize=True)
        self.setObjectName('ribbonTitleBar')
        self.setFixedHeight(42)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 3, 7, 3)
        layout.setSpacing(7)
        logo = picture('obsidian-mark.png', 39, 30)
        logo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(logo)
        title = QLabel('RibbonTV')
        title.setObjectName('ribbonChromeTitle')
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(title, 1)
        for name, tip, slot in (('minimize','Minimizar', window.showMinimized),
                                ('maximize','Maximizar o restaurar', self.toggle),
                                ('close','Cerrar', window.close)):
            button = chrome_icon(name,tip)
            if name == 'maximize':
                self.max_button = button
            button.clicked.connect(slot)
            layout.addWidget(button)

    def sync_state(self):
        maximized = self.owner.isMaximized()
        self.max_button.setIcon(icon('restore' if maximized else 'maximize'))
        self.max_button.setToolTip('Restaurar' if maximized else 'Maximizar')
        self.max_button.setAccessibleName(self.max_button.toolTip())


class RibbonPrompt(QDialog):
    def __init__(self, parent, title, text, warning=False, accept='Aplicar', cancel=True, input_text=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setObjectName('ribbonPrompt')
        self.setModal(True)
        self.setMinimumWidth(430)
        self.setMaximumWidth(630)
        box = QVBoxLayout(self)
        box.setContentsMargins(23,20,23,20)
        box.setSpacing(15)
        header = QHBoxLayout()
        header.addWidget(glyph('warning' if warning else 'shield', 32))
        heading = QLabel(title)
        heading.setObjectName('ribbonPromptTitle')
        heading.setWordWrap(True)
        header.addWidget(heading,1)
        close = QPushButton('×')
        close.setObjectName('chromeClose')
        close.setFixedSize(34,30)
        close.setAccessibleName('Cancelar')
        close.clicked.connect(self.reject)
        header.addWidget(close)
        box.addLayout(header)
        body = QLabel(text)
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setWordWrap(True)
        box.addWidget(body)
        self.input = None
        if input_text is not None:
            self.input = QLineEdit(input_text)
            box.addWidget(self.input)
        actions = QHBoxLayout()
        actions.addStretch()
        if cancel:
            no = QPushButton('Cancelar')
            no.setAutoDefault(False)
            no.clicked.connect(self.reject)
            actions.addWidget(no)
        yes = QPushButton(accept)
        yes.setObjectName('optimizerRestore' if warning else 'cinemaPrimary')
        yes.setAutoDefault(False)
        yes.clicked.connect(self.accept)
        actions.addWidget(yes)
        box.addLayout(actions)
        if cancel:
            no.setFocus()
        else:
            yes.setFocus()


class QMessageBox:
    """Keep the existing yes/no contract; default and Escape always cancel."""
    StandardButton = NativeMessageBox.StandardButton

    @staticmethod
    def question(parent, title, text, buttons=None, default=None):
        warning = any(word in title.lower() for word in ('restaur', 'confirm', 'limpi', 'eliminar'))
        label = 'Restaurar' if 'restaur' in title.lower() else 'Aplicar' if 'perfil' in title.lower() else 'Continuar'
        p = RibbonPrompt(parent,title,text,warning,label)
        return QMessageBox.StandardButton.Yes if p.exec() == QDialog.DialogCode.Accepted else QMessageBox.StandardButton.No

    @staticmethod
    def warning(parent,title,text):
        RibbonPrompt(parent,title,text,True,'Aceptar',False).exec()


class QInputDialog:
    @staticmethod
    def getText(parent,title,text,**kwargs):
        p = RibbonPrompt(parent,title,text,False,'Aceptar',True,kwargs.get('text',''))
        accepted = p.exec() == QDialog.DialogCode.Accepted
        return p.input.text(), accepted
