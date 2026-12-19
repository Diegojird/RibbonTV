"""Modeless, independently movable input pads. Text is composed locally."""
from PySide6.QtCore import Qt, QTimer, QSize, QRectF, QPointF
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QLabel, QPushButton, QLineEdit, QSizePolicy, QApplication)
from PySide6.QtGui import QPainter, QPainterPath, QPen, QBrush, QColor, QLinearGradient, QRadialGradient
from ui.chrome import DragHeader, chrome_icon
from ui.obsidian import icon
from core.remote import MAX_TEXT


def action_button(text, callback, height=40, graphic=None):
    button = QPushButton(text)
    if graphic:
        button.setIcon(icon(graphic))
        button.setIconSize(QSize(18,18))
    button.setObjectName('inputPadKey')
    button.setMinimumHeight(height)
    button.setAutoDefault(False)
    button.clicked.connect(callback)
    return button


class InputWindow(QDialog):
    def __init__(self, remote, title):
        # Stable independent top level: remains visible even when the dashboard's
        # remote is reparented, hidden or detached. Remote owns its lifecycle.
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.remote = remote
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setObjectName('remoteInputDialog')
        self.setWindowTitle('RibbonTV · '+title)
        self.setWindowIcon(remote.window().windowIcon())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(19,16,19,18)
        layout.setSpacing(10)
        header = DragHeader(self)
        header.setObjectName('inputWindowHeader')
        row = QHBoxLayout(header)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(7)
        label = QLabel(title)
        label.setObjectName('inputWindowTitle')
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(label,1)
        self.pin_button = chrome_icon('pin','Siempre visible',32)
        self.pin_button.setObjectName('inputWindowPin')
        self.pin_button.setCheckable(True)
        self.pin_button.toggled.connect(self.set_always_on_top)
        row.addWidget(self.pin_button)
        self.close_button = chrome_icon('close','Cerrar',32)
        self.close_button.setObjectName('inputWindowClose')
        self.close_button.clicked.connect(self.reject)
        row.addWidget(self.close_button)
        layout.addWidget(header)
        self.content_layout=layout

    def paintEvent(self, event):
        if self.width()<3 or self.height()<3:
            return
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box=QRectF(1,1,self.width()-2,self.height()-2)
        shape=QPainterPath()
        shape.addRoundedRect(box,24,24)
        p.save()
        p.setClipPath(shape)
        base=QLinearGradient(box.topLeft(),box.bottomRight())
        base.setColorAt(0,QColor(86,59,83,246))
        base.setColorAt(.3,QColor(46,32,48,245))
        base.setColorAt(.7,QColor(27,20,32,249))
        base.setColorAt(1,QColor(64,41,59,247))
        p.fillRect(box,QBrush(base))
        glow=QRadialGradient(QPointF(box.width()*.12,0),max(1.,box.width()*.64))
        glow.setColorAt(0,QColor(226,154,208,80))
        glow.setColorAt(1,QColor(226,154,208,0))
        p.fillRect(box,QBrush(glow))
        p.restore()
        rim=QLinearGradient(box.topLeft(),box.bottomRight())
        rim.setColorAt(0,QColor('#e5b8d8'))
        rim.setColorAt(.45,QColor('#72536d'))
        rim.setColorAt(1,QColor('#c49cb9'))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(rim),1.4))
        p.drawPath(shape)
        p.setPen(QPen(QColor(255,215,238,55),.8))
        p.drawRoundedRect(box.adjusted(2,2,-2,-2),22,22)
        p.end()

    def center_near_remote(self):
        screen = self.remote.window().screen() or QApplication.primaryScreen()
        if screen is not None:
            area=screen.availableGeometry()
            self.adjustSize()
            self.move(area.x()+max(0,(area.width()-self.width())//2),
                      area.y()+max(0,(area.height()-self.height())//2))

    def set_always_on_top(self, enabled):
        place=self.geometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
        self.show()
        self.setGeometry(place)
        self.raise_()


class NumberPad(InputWindow):
    def __init__(self, remote):
        super().__init__(remote, 'Teclado numérico')
        self.setObjectName('remoteInputDialog')
        self.setMinimumWidth(288)
        self.resize(310,430)
        layout=self.content_layout
        help_label = QLabel('Pulsa los números o usa las teclas del PC. Se envían directamente a la TV.')
        help_label.setObjectName('muted')
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.digit_buttons = {}
        self.command_buttons = []
        for i in range(1, 10):
            b = self.number_key(str(i), lambda _checked=False, n=i: self.press_digit(n))
            self.digit_buttons[i] = b
            grid.addWidget(b, (i-1)//3, (i-1)%3)
        zero = self.number_key('0', lambda: self.press_digit(0))
        self.digit_buttons[0] = zero
        grid.addWidget(self.number_key('', lambda: self.press('delete', 'Borrar'), 'delete','Borrar'), 3, 0)
        grid.addWidget(zero, 3, 1)
        grid.addWidget(self.number_key('', lambda: self.press('enter', 'Enter'), 'enter','Enter'), 3, 2)
        grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(grid)
        self.feedback = QLabel('Listo para enviar números.')
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.feedback_timer = QTimer(self)
        self.feedback_timer.setSingleShot(True)
        self.feedback_timer.timeout.connect(self.clear_feedback)
        remote.keys.feedback.connect(self.show_feedback)
        if remote.direct is not None:
            remote.direct.feedback.connect(self.show_feedback)
        remote.activity_changed.connect(self.update_controls)
        self.update_controls()

    def update_key_hints(self):
        for button in self.command_buttons:
            self.remote.apply_key_hint(button, button.remote_action)

    def update_controls(self):
        usable = not self.remote.busy or self.remote.key_mode
        for button in self.command_buttons:
            button.setEnabled(usable)

    def number_key(self,text,callback,graphic=None,tooltip=None):
        button=action_button(text,callback,68,graphic)
        button.setObjectName('inputNumberKey')
        button.setFixedSize(68,68)
        button.remote_action = graphic if graphic else 'digit_' + text
        button.base_hint = tooltip or text
        self.command_buttons.append(button)
        if tooltip:
            button.setToolTip(tooltip)
            button.setAccessibleName(tooltip)
        return button

    def clear_feedback(self):
        self.feedback.setText('Listo para enviar números.')
        self.feedback.setStyleSheet('')

    def show_feedback(self, message, ok):
        self.feedback.setText(message)
        self.feedback.setStyleSheet('color: #b9e7c6;' if ok else 'color: #f2aaa8;')
        self.feedback_timer.start(1600 if ok else 3500)

    def press_digit(self, digit):
        self.press(f'digit_{digit}', str(digit))

    def press(self, action, label):
        self.feedback.setText(f'Enviando: {label}…')
        self.feedback.setStyleSheet('')
        if not self.remote.send(action, label):
            self.show_feedback(self.remote.status.text() or 'No se pudo enviar.', False)

    def keyPressEvent(self, event):
        if event.text() in tuple(str(n) for n in range(10)):
            self.press_digit(int(event.text()))
            return
        if event.key() == Qt.Key.Key_Backspace:
            self.press('delete', 'Borrar')
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.press('enter', 'Enter')
            return
        super().keyPressEvent(event)


class TextKeyboard(InputWindow):
    """Local composition and explicit batch send. Does not store or log text."""
    def __init__(self, remote):
        super().__init__(remote, 'Teclado de escritura')
        self.pending = False
        self.uppercase = False
        self.letter_buttons = []
        self.local_buttons = []
        self.setMinimumWidth(590)
        self.resize(650, 475)
        layout = self.content_layout
        hint = QLabel('Selecciona primero el campo de texto en tu TV. Escribe con el teclado del PC o con estas teclas y envía la frase completa.')
        hint.setWordWrap(True)
        hint.setObjectName('muted')
        layout.addWidget(hint)
        self.editor = QLineEdit()
        self.editor.setPlaceholderText('Escribir o pegar texto…')
        self.editor.setMaxLength(MAX_TEXT)
        self.editor.setMinimumHeight(48)
        self.editor.setObjectName('remoteTextEdit')
        layout.addWidget(self.editor)
        self.count = QLabel('0 / 256')
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.count.setObjectName('muted')
        self.editor.textChanged.connect(self.update_controls)
        layout.addWidget(self.count)
        for chars in ('1234567890', 'qwertyuiop', 'asdfghjklñ', 'zxcvbnm', 'áéíóúü.,?!'):
            row = QHBoxLayout()
            row.setSpacing(5)
            # Compact centered rows; every character also available on the PC.
            row.addStretch()
            for char in chars:
                b = action_button(char, lambda _checked=False, c=char: self.insert(c), 40)
                b.setFixedWidth(45)
                self.local_buttons.append(b)
                if char.isalpha():
                    self.letter_buttons.append((b, char))
                row.addWidget(b)
            row.addStretch()
            layout.addLayout(row)
        controls = QHBoxLayout()
        self.shift = action_button('', self.toggle_shift, graphic='shift')
        self.shift.setCheckable(True)
        self.shift.setToolTip('Mayúsculas')
        self.shift.setAccessibleName('Mayúsculas')
        controls.addWidget(self.shift)
        space = action_button('Espacio', lambda: self.insert(' '))
        back = action_button('', self.editor.backspace, graphic='delete')
        back.setAccessibleName('Borrar carácter')
        back.setToolTip('Borrar carácter')
        clear = action_button('', self.editor.clear, graphic='clear')
        clear.setToolTip('Limpiar texto local')
        clear.setAccessibleName('Limpiar texto local')
        self.local_buttons.extend((self.shift, space, back, clear))
        controls.addWidget(space, 3)
        controls.addWidget(back)
        controls.addWidget(clear)
        layout.addLayout(controls)
        actions = QHBoxLayout()
        self.send_button = action_button('Enviar texto a la TV', self.submit, 44, 'send')
        self.send_button.setObjectName('inputPadSend')
        actions.addWidget(self.send_button, 2)
        self.enter_button = action_button('Enter TV', lambda: self.tv_key('enter', 'Enter'), graphic='enter')
        self.delete_button = action_button('Borrar TV', lambda: self.tv_key('delete', 'Borrar'), graphic='delete')
        self.enter_button.base_hint = self.enter_button.text()
        self.delete_button.base_hint = self.delete_button.text()
        self.send_button.setToolTip('Envío de texto libre sin verificar')
        actions.addWidget(self.enter_button)
        actions.addWidget(self.delete_button)
        layout.addLayout(actions)
        self.feedback = QLabel('FastRemote' if remote.using_native else 'ADB: letras sin acento y signos compatibles.')
        if remote.using_native:
            self.feedback.setText('FastRemote: el resultado depende del campo de la TV. No se envía mientras escribes.')
        self.feedback.setWordWrap(True)
        self.feedback.setObjectName('muted')
        self.feedback_default = self.feedback.text()
        self.feedback_timer = QTimer(self)
        self.feedback_timer.setSingleShot(True)
        self.feedback_timer.timeout.connect(self.clear_feedback)
        layout.addWidget(self.feedback)
        remote.text_result.connect(self.result)
        remote.keys.feedback.connect(self.key_result)
        if remote.direct is not None:
            remote.direct.feedback.connect(self.key_result)
        self.editor.returnPressed.connect(self.submit)
        remote.activity_changed.connect(self.update_controls)
        self.update_controls()
        self.editor.setFocus()

    def update_key_hints(self):
        self.remote.apply_key_hint(self.enter_button, 'enter')
        self.remote.apply_key_hint(self.delete_button, 'delete')

    def update_controls(self, *_):
        if not hasattr(self, 'send_button'):
            return
        self.count.setText(f'{len(self.editor.text())} / {MAX_TEXT}')
        self.send_button.setEnabled(bool(self.editor.text()) and not self.pending and not self.remote.busy)
        ready = not self.pending and (not self.remote.busy or self.remote.key_mode)
        self.enter_button.setEnabled(ready)
        self.delete_button.setEnabled(ready)
        self.close_button.setEnabled(not self.pending)
        self.pin_button.setEnabled(not self.pending)
        self.editor.setReadOnly(self.pending)
        for button in self.local_buttons:
            button.setEnabled(not self.pending)

    def insert(self, char):
        if not self.pending:
            self.editor.insert(char.upper() if self.uppercase else char)
            self.editor.setFocus()

    def toggle_shift(self):
        if self.pending:
            return
        self.uppercase = not self.uppercase
        for button, char in self.letter_buttons:
            button.setText(char.upper() if self.uppercase else char)
        self.editor.setFocus()

    def submit(self):
        if self.pending or not self.editor.text():
            return
        self.pending = True
        self.feedback_timer.stop()
        self.feedback.setText('Enviando texto…')
        self.feedback.setStyleSheet('')
        self.update_controls()
        # The transport invokes result() exactly once if it accepts this send.
        if not self.remote.send_text(self.editor.text()):
            self.result(False, self.remote.status.text() or 'No se pudo iniciar el envío.')

    def result(self, ok, message):
        if not self.pending:
            return
        self.pending = False
        self.feedback.setText(message)
        self.feedback.setStyleSheet('color: #b9e7c6;' if ok else 'color: #f2aaa8;')
        self.feedback_timer.start(1600 if ok else 3500)
        if ok:
            self.editor.clear()
        self.update_controls()
        self.editor.setFocus()

    def clear_feedback(self):
        if not self.pending:
            self.feedback.setText(self.feedback_default)
            self.feedback.setStyleSheet('')

    def key_result(self, message, ok):
        if not self.pending:
            self.feedback.setText(message)
            self.feedback.setStyleSheet('color: #b9e7c6;' if ok else 'color: #f2aaa8;')
            self.feedback_timer.start(1600 if ok else 3500)

    def tv_key(self, action, label):
        if not self.pending:
            if not self.remote.send(action, label):
                self.key_result(self.remote.status.text(), False)

    def reject(self):
        if not self.pending:
            super().reject()

    def closeEvent(self, event):
        if self.pending:
            event.ignore()
        else:
            super().closeEvent(event)
