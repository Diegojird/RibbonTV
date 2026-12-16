"""Cinema presentation components; never issue commands or query Android."""
import math
from PySide6.QtCore import Qt, QSize, QRectF, QPointF, QEvent
from PySide6.QtGui import (QPainter, QColor, QBrush, QPen, QLinearGradient,
                           QRadialGradient, QPainterPath, QRegion, QFont, QPixmap, QIcon)
from PySide6.QtWidgets import (QWidget, QPushButton, QSizePolicy, QLabel, QVBoxLayout,
                               QHBoxLayout, QStyledItemDelegate, QStyle)
from ui.obsidian import GlassFrame, glyph, icon

DIRECTIONS = {
    'up': (45, '↑', 90), 'left': (135, '←', 180),
    'down': (225, '↓', 270), 'right': (315, '→', 0),
    'ok': (None, 'OK', 0),
}
KNOWN_APPS = {
    'com.netflix.ninja': ('Netflix', '#b02c40'),
    'com.google.android.youtube.tv': ('YouTube', '#b13e50'),
    'com.amazon.amazonvideo.livingroom': ('Prime Video', '#28678c'),
    'com.android.tv.settings': ('Ajustes', '#786182'),
    'com.google.android.tvlauncher': ('Android TV', '#518271'),
    'com.android.vending': ('Play Store', '#518271'),
    'com.spocky.projengmenu': ('Projectivy', '#88617e'),
    'com.limelight': ('Moonlight', '#447d76'),
    'com.android.settings': ('Ajustes de Android', '#786182'),
    'android': ('Sistema Android', '#67877c'),
    'com.google.android.gms': ('Servicios de Google Play', '#7c769a'),
    'com.google.android.gsf': ('Marco de servicios de Google', '#7c769a'),
    'com.android.bluetooth': ('Bluetooth', '#547fa3'),
    'com.android.captiveportallogin': ('Acceso a redes Wi-Fi', '#547fa3'),
    'com.android.certinstaller': ('Certificados', '#6d8279'),
    'com.android.backupconfirm': ('Confirmación de respaldo', '#87718f'),
    'com.tcl.tv': ('Televisión TCL', '#9c6f72'),
    'com.tcl.tvinput': ('Entradas TCL', '#9c6f72'),
    'com.tcl.settings': ('Ajustes TCL', '#786182'),
    'com.tcl.miracast': ('Pantalla inalámbrica TCL', '#547fa3'),
    'com.tcl.ui_mediaCenter': ('Centro multimedia TCL', '#9a776d'),
    'com.google.android.webview': ('Android System WebView', '#7d769a'),
    'com.google.android.apps.mediashell': ('Chromecast integrado', '#8e7893'),
    'au.com.stan.and': ('Stan', '#566a8d'),
    'com.google.android.katniss': ('Asistente de Google', '#7d769a'),
}


def app_name(package):
    return KNOWN_APPS.get(package, (package, '#75607e'))[0]


def panel(title=None, graphic=None, radius=18):
    frame = GlassFrame(radius=radius)
    frame.setObjectName('card')
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(15, 13, 15, 13)
    layout.setSpacing(10)
    if title:
        row = QHBoxLayout()
        if graphic:
            row.addWidget(glyph(graphic, 23))
        label = QLabel(title)
        label.setObjectName('cardTitle')
        label.setWordWrap(True)
        row.addWidget(label, 1)
        layout.addLayout(row)
    return frame, layout


class DirectionKey(QPushButton):
    """Native, accessible hit target. Its mask is ONLY for input, never rendering."""
    def __init__(self, action, diameter, parent):
        start, label, _ = DIRECTIONS[action]
        super().__init__(label, parent)
        self.action = action
        self.setObjectName('cinemaDirection')
        self.setAccessibleName({'up':'Arriba','left':'Izquierda','down':'Abajo','right':'Derecha','ok':'Aceptar'}[action])
        self.setAutoDefault(False)
        self.setFixedSize(diameter, diameter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.path = self.shape_for(diameter, start)
        self.setMask(QRegion(self.path.toFillPolygon().toPolygon()))
        self.pressed.connect(parent.update)
        self.released.connect(parent.update)

    @staticmethod
    def shape_for(diameter, start):
        c = diameter / 2
        outer = c - 6
        inner = c * 0.47
        path = QPainterPath()
        if start is None:
            path.addEllipse(QPointF(c, c), inner, inner)
        else:
            o = QRectF(c-outer,c-outer,outer*2,outer*2)
            i = QRectF(c-inner,c-inner,inner*2,inner*2)
            path.arcMoveTo(o, start + .5)
            path.arcTo(o, start + .5, 89)
            angle = math.radians(start + 89.5)
            path.lineTo(c + inner * math.cos(angle), c - inner * math.sin(angle))
            path.arcTo(i, start + 89.5, -89)
            path.closeSubpath()
        return path

    def paintEvent(self, event):
        # The parent paints the complete disc with antialiasing, without clipping
        # its gradients or outlines against the integer-pixel hit-test masks.
        pass

    def event(self, event):
        result = super().event(event)
        if event.type() in (QEvent.Type.Enter, QEvent.Type.Leave,
                            QEvent.Type.EnabledChange, QEvent.Type.FocusIn,
                            QEvent.Type.FocusOut, QEvent.Type.MouseButtonPress,
                            QEvent.Type.MouseButtonRelease):
            parent = self.parentWidget()
            if parent is not None:
                parent.update()
        return result


class CircularPad(QWidget):
    """One vector-painted high-DPI satin disc; native keys retain original timing."""
    def __init__(self, diameter, parent=None):
        super().__init__(parent)
        self.setObjectName('transparentPanel')
        self.setFixedSize(diameter, diameter)
        self.keys = {}
        for action in ('up', 'left', 'right', 'down', 'ok'):
            key = DirectionKey(action, diameter, self)
            key.setGeometry(0, 0, diameter, diameter)
            self.keys[action] = key

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        d = float(self.width())
        c = d / 2
        outer = c - 6
        middle = c * .47
        disc = QRectF(c-outer, c-outer, 2*outer, 2*outer)
        # Soft shadow and reflected light; no raster bitmap or masked paint.
        shadow = QRadialGradient(QPointF(c, c+2), c)
        shadow.setColorAt(.73, QColor(14, 9, 17, 120))
        shadow.setColorAt(.95, QColor(14, 9, 17, 56))
        shadow.setColorAt(1, QColor(14, 9, 17, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(shadow))
        p.drawEllipse(QRectF(0, 1, d, d-1))

        face = QRadialGradient(QPointF(d*.32, d*.18), d*.87)
        for stop, color in ((0,'#b88fa7'),(.17,'#8e6680'),(.43,'#574155'),(.70,'#362a39'),(1,'#675069')):
            face.setColorAt(stop, QColor(color))
        p.setBrush(QBrush(face))
        rim = QLinearGradient(0, 0, d, d)
        for stop, color in ((0,'#fff0df'),(.20,'#e5acc7'),(.44,'#8c719f'),(.63,'#4e394e'),(.83,'#d998a5'),(1,'#f6bf9f')):
            rim.setColorAt(stop, QColor(color))
        p.setPen(QPen(QBrush(rim), 2.2))
        p.drawEllipse(disc)
        inner_rim = disc.adjusted(2.5, 2.5, -2.5, -2.5)
        p.setPen(QPen(QColor(255,234,245,60), .8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(inner_rim)

        # All sector effects are composited into one disc. Input masks are invisible.
        for action, key in self.keys.items():
            if action == 'ok':
                continue
            if not key.isEnabled():
                overlay = QColor(29,21,31,110)
            elif key.isDown():
                overlay = QColor(242,170,192,65)
            elif key.underMouse():
                overlay = QColor(248,222,234,32)
            else:
                overlay = QColor(0,0,0,0)
            if overlay.alpha():
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(overlay)
                p.drawPath(key.path)

        # Fine, closed-joint seams and a warm highlight. No hard pixel masks.
        for angle in (45,135,225,315):
            rad = math.radians(angle)
            start = QPointF(c+(middle+1)*math.cos(rad), c-(middle+1)*math.sin(rad))
            end = QPointF(c+(outer-3)*math.cos(rad), c-(outer-3)*math.sin(rad))
            p.setPen(QPen(QColor(24,15,25,130), 1.1))
            p.drawLine(start, end)
        p.setPen(QPen(QColor(255,230,242,112), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(inner_rim.adjusted(1,1,-1,-1), 53*16, 87*16)
        p.setPen(QPen(QColor(245,169,166,105), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(inner_rim.adjusted(1,1,-1,-1), 225*16, 93*16)

        # Recessed center with a distinct glossy button.
        p.setPen(QPen(QColor(26,17,30,180), 1.5))
        p.setBrush(QColor('#211824'))
        p.drawEllipse(QPointF(c,c), middle+1, middle+1)
        r = middle - 2.0
        core = QRadialGradient(QPointF(c-r*.30,c-r*.58), r*1.9)
        colors = ('#d5a2bc','#936b89','#493549') if self.keys['ok'].isDown() else ('#b58ca8','#77536f','#3c293e')
        for stop, color in zip((0,.40,1),colors):
            core.setColorAt(stop, QColor(color))
        p.setBrush(QBrush(core))
        p.setPen(QPen(QBrush(rim), 1.6))
        p.drawEllipse(QPointF(c,c), r,r)
        p.setPen(QPen(QColor(255,228,242,90), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(c-r+2,c-r+2,2*r-4,2*r-4), 50*16, 86*16)

        # Crisp vector chevrons, independent of fonts and Windows DPI.
        for action, angle in (('up',90), ('left',180), ('down',270), ('right',0)):
            key = self.keys[action]
            a = math.radians(angle)
            ux, uy = math.cos(a), -math.sin(a)
            vx, vy = -uy, ux
            rr = c*.72
            x, y = c+rr*ux, c+rr*uy
            w, h = d*.044, d*.036
            chevron = QPainterPath(QPointF(x-ux*h+vx*w,y-uy*h+vy*w))
            chevron.lineTo(x+ux*h,y+uy*h)
            chevron.lineTo(x-ux*h-vx*w,y-uy*h-vy*w)
            p.setPen(QPen(QColor('#fff1ef' if key.isEnabled() else '#a797a2'),
                          max(2.2,d*.014), Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(chevron)
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(round(d*.115))
        p.setFont(font)
        p.setPen(QColor('#fff4f2' if self.keys['ok'].isEnabled() else '#a797a2'))
        p.drawText(QRectF(c-r,c-r,2*r,2*r), Qt.AlignmentFlag.AlignCenter, 'OK')
        p.end()


class AnimationDial(QWidget):
    """Read-only visualization of a real Android scale; not a simulated slider."""
    def __init__(self, name, graphic, color, parent=None):
        super().__init__(parent)
        self.name, self.color = name, color
        self.emblem = icon(graphic)
        self.value = None
        self.unset = False
        self.setObjectName('transparentPanel')
        self.setMinimumSize(122, 158)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(name + ': sin lectura')
        self.setToolTip('Escala de animación actual. El arco abarca de 0× a 2×; el número indica el valor real.')

    def sizeHint(self):
        return QSize(200, 182)

    def set_value(self, value):
        self.unset = value == 'null'
        try:
            self.value = float(value)
            if not math.isfinite(self.value) or self.value < 0:
                self.value = None
        except (ValueError, TypeError):
            self.value = None
        self.setAccessibleName(self.name + ': ' + self.display_value())
        self.setToolTip('La escala no tiene un valor explícito (null).' if self.unset else 'Escala actual. El arco abarca de 0× a 2×; el número indica el valor real.')
        self.update()

    def display_value(self):
        return 'Sin valor' if self.unset else ('—' if self.value is None else f'{self.value:g}×')

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        d = min(self.width()-12, self.height()-10, 185)
        if d < 30:
            p.end()
            return
        x, y = (self.width()-d)/2, (self.height()-d)/2
        face = QRectF(x, y, d, d)
        center = face.center()
        width = max(8, d*.076)
        ring = face.adjusted(width/2+1, width/2+1, -width/2-1, -width/2-1)
        # Full satin ring on a recessed, softly lit face.
        shade = QRadialGradient(QPointF(x+d*.3, y+d*.19), d*.88)
        for stop, color in ((0,'#63475c'),(.29,'#42313f'),(.68,'#251c2a'),(1,'#3b2b3b')):
            shade.setColorAt(stop, QColor(color))
        p.setPen(QPen(QColor('#8a657c'), .85))
        p.setBrush(QBrush(shade))
        p.drawEllipse(face)
        track = QLinearGradient(face.topLeft(), face.bottomRight())
        track.setColorAt(0, QColor('#826275'))
        track.setColorAt(.45, QColor('#5a445a'))
        track.setColorAt(1, QColor('#483747'))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(track), width))
        p.drawEllipse(ring)
        p.setPen(QPen(QColor(255,225,238,65), .8))
        p.drawEllipse(face.adjusted(1,1,-1,-1))
        if self.value is not None and self.value > 0:
            # 0–2× clockwise from lower left; a value greater than 2× is
            # displayed numerically, with a saturated (complete) ring.
            fraction = min(1.0, max(0.0, self.value/2))
            start = 195
            span = -360*fraction
            base = QColor(self.color)
            gradient = QLinearGradient(face.topLeft(), face.bottomRight())
            gradient.setColorAt(0, base.lighter(145))
            gradient.setColorAt(.22, base.lighter(124))
            gradient.setColorAt(.65, base)
            gradient.setColorAt(1, base.darker(135))
            p.setPen(QPen(QColor(base.red(),base.green(),base.blue(),35), width+5,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(ring, start*16, round(span*16))
            p.setPen(QPen(QBrush(gradient), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(ring, start*16, round(span*16))
            # Specular highlight, plus a rounded marker at the exact arc end.
            p.setPen(QPen(QColor(255,232,241,105), 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(ring.adjusted(-width*.35,-width*.35,width*.35,width*.35), start*16, round(span*16))
            angle = math.radians(start+span)
            r = ring.width()/2
            dot = QPointF(center.x()+r*math.cos(angle), center.y()-r*math.sin(angle))
            p.setPen(QPen(base.lighter(145), .7))
            p.setBrush(base.lighter(119))
            p.drawEllipse(dot, width*.52, width*.52)
        emblem_size = round(d*.19)
        emblem = QRectF(center.x()-emblem_size/2, y+d*.23, emblem_size, emblem_size)
        self.emblem.paint(p, emblem.toRect())
        p.setPen(QColor('#f5e8ef'))
        font = QFont(self.font())
        font.setPixelSize(max(12,round(d*.083)))
        p.setFont(font)
        p.drawText(QRectF(x+5,y+d*.44,d-10,d*.15), Qt.AlignmentFlag.AlignCenter, self.name)
        font.setPixelSize(max(14,round(d*.105)) if self.unset else max(20,round(d*.145)))
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(x+5,y+d*.60,d-10,d*.20), Qt.AlignmentFlag.AlignCenter, self.display_value())
        p.end()


class RemoteSilhouette(QWidget):
    """Decorative, original rendering of the actual compact remote silhouette."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(152, 210)
        self.setObjectName('transparentPanel')
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(23, 4, 106, 200)
        fill = QLinearGradient(box.topLeft(), box.bottomRight())
        for stop, color in ((0, '#98768a'),(.25,'#5b4059'),(.73,'#2e2535'),(1,'#66506b')):
            fill.setColorAt(stop, QColor(color))
        p.setBrush(QBrush(fill))
        p.setPen(QPen(QColor('#d8aec2'), 1.5))
        p.drawRoundedRect(box, 23, 23)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#77dca0'))
        p.drawEllipse(QRectF(73, 15, 6, 6))
        p.setBrush(QColor('#503a55'))
        p.setPen(QPen(QColor('#c59fb9'), 1))
        p.drawEllipse(QRectF(40, 39, 72, 72))
        p.setBrush(QColor('#96728e'))
        p.drawEllipse(QRectF(57, 56, 38, 38))
        for y in (121, 137, 157, 174):
            p.setBrush(QColor('#6e526b'))
            for x in (34, 64, 94):
                p.drawRoundedRect(QRectF(x,y,24,10),4,4)
        p.end()


def app_icon_name(package):
    if package in ('com.netflix.ninja', 'com.google.android.youtube.tv', 'com.amazon.amazonvideo.livingroom', 'au.com.stan.and'):
        return 'play'
    if 'settings' in package:
        return 'optimizer'
    if 'bluetooth' in package or 'wifi' in package or 'captiveportal' in package:
        return 'connection'
    if 'backup' in package:
        return 'backups'
    if package in ('com.tcl.tvinput', 'com.tcl.tv', 'com.tcl.miracast', 'com.google.android.apps.mediashell', 'com.limelight'):
        return 'display'
    if package in ('com.spocky.projengmenu', 'com.google.android.tvlauncher'):
        return 'home'
    if package == 'com.android.certinstaller':
        return 'shield'
    return 'apps'


class AppTileDelegate(QStyledItemDelegate):
    """Compact, responsive glass cards; unknown packages retain their true IDs."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.icons = {}

    def sizeHint(self, option, index):
        return QSize(190, 110)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(4, 4, -4, -4)
        package = index.data(Qt.ItemDataRole.UserRole) or ''
        status = index.data(Qt.ItemDataRole.UserRole + 1) or ''
        disabled = status.startswith('Desactivada')
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        label, color = KNOWN_APPS.get(package, (package, '#75607e'))
        shade = QColor(color); shade.setAlpha(75)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0, shade)
        gradient.setColorAt(1, QColor(31,24,34,210))
        painter.setBrush(QBrush(gradient))
        painter.setPen(QPen(QColor('#f0bad0' if selected else '#927387'), 2 if selected else 1))
        painter.drawRoundedRect(rect, 13, 13)
        emblem = QRectF(rect.left()+11, rect.top()+10, 34, 34)
        painter.setBrush(QColor(24,18,28,160))
        painter.setPen(QPen(QColor('#b58caa'), .75))
        painter.drawRoundedRect(emblem, 9, 9)
        name = app_icon_name(package)
        if name not in self.icons:
            self.icons[name] = icon(name)
        self.icons[name].paint(painter, emblem.adjusted(7,7,-7,-7).toRect())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#e6bd89' if disabled else '#8ce0ab'))
        painter.drawEllipse(QRectF(rect.right()-17,rect.top()+15,7,7))
        painter.setPen(QColor('#fae9ef'))
        f=QFont(option.font); f.setBold(True); f.setPixelSize(13)
        painter.setFont(f)
        text_rect=rect.adjusted(11, 49, -10, -29)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(label, Qt.TextElideMode.ElideMiddle, int(text_rect.width())))
        f.setPixelSize(11); f.setBold(False); painter.setFont(f)
        painter.setPen(QColor('#e6bd89' if disabled else '#cce9d5'))
        status_rect=rect.adjusted(11, 74, -10, -7)
        painter.drawText(status_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(status, Qt.TextElideMode.ElideRight, int(status_rect.width())))
        painter.restore()
