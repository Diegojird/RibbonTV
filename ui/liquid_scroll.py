"""Global, DPI-independent liquid track + glass bead for native scrollbars.

Keep Qt's own range, signals, wheel, keyboard, and accessibility. Only paint
and map pointer gestures to the round marker instead of a proportional thumb.
"""
from PySide6.QtCore import QObject, QEvent, Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QRadialGradient, QLinearGradient
from PySide6.QtWidgets import QApplication, QScrollBar


def travel(bar):
    vertical = bar.orientation() == Qt.Orientation.Vertical
    length = bar.height() if vertical else bar.width()
    cross = bar.width() if vertical else bar.height()
    radius = max(1., min(5.5, (cross - 4.) / 2, (length - 4.) / 2))
    start = radius + 2.
    end = max(start, length - start)
    reverse = bool(bar.invertedAppearance()) ^ (
        not vertical and bar.layoutDirection() == Qt.LayoutDirection.RightToLeft)
    return vertical, cross / 2., radius, start, end, reverse


def marker(bar):
    vertical, cross, radius, lo, hi, reverse = travel(bar)
    span = bar.maximum() - bar.minimum()
    fraction = (bar.sliderPosition() - bar.minimum()) / span if span else 0.
    pos = lo + (hi - lo) * (1. - fraction if reverse else fraction)
    return (QPointF(cross, pos) if vertical else QPointF(pos, cross)), radius


def paint_liquid(bar):
    if bar.maximum() <= bar.minimum():
        return
    vertical, cross, r, lo, hi, _ = travel(bar)
    center, _ = marker(bar)
    p = QPainter(bar)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    a, b = (QPointF(cross, lo), QPointF(cross, hi)) if vertical else (QPointF(lo, cross), QPointF(hi, cross))
    hover = bar.underMouse() or bar.isSliderDown()
    track = QLinearGradient(a, b)
    track.setColorAt(0, QColor('#b87ba8'))
    track.setColorAt(.48, QColor('#ef9ddc'))
    track.setColorAt(1, QColor('#b979ad'))
    p.setPen(QPen(QBrush(track), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(a, b)
    p.setPen(QPen(QColor(255, 221, 252, 125), .65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(a, b)
    # One glass sphere, a narrow halo and a small reflected highlight.
    p.setPen(Qt.PenStyle.NoPen)
    halo = QRadialGradient(center, r + 2.4)
    halo.setColorAt(0, QColor(255, 119, 217, 124 if hover else 66))
    halo.setColorAt(1, QColor(255, 119, 217, 0))
    p.setBrush(QBrush(halo))
    p.drawEllipse(center, r+2.4, r+2.4)
    bead = QRadialGradient(center + QPointF(-r*.36, -r*.45), r*1.75)
    bead.setColorAt(0, QColor('#fff0fc'))
    bead.setColorAt(.28, QColor('#efaddf'))
    bead.setColorAt(.57, QColor('#b666ae'))
    bead.setColorAt(.82, QColor('#d88bc9'))
    bead.setColorAt(1, QColor('#fbc2ea'))
    p.setBrush(QBrush(bead))
    p.setPen(QPen(QColor('#fbd0ed' if hover else '#e6a5d6'), .85))
    p.drawEllipse(center, r, r)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 243, 255, 190))
    p.drawEllipse(center + QPointF(-r*.32, -r*.35), r*.26, r*.15)
    p.end()


class LiquidScrollbars(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.drag = None

    @staticmethod
    def coordinate(bar, event):
        point = event.position() if hasattr(event, 'position') else event.localPos()
        return point.y() if bar.orientation() == Qt.Orientation.Vertical else point.x()

    @staticmethod
    def move_to(bar, axis):
        _, _, _, lo, hi, reverse = travel(bar)
        if hi <= lo:
            return
        fraction = max(0., min(1., (axis-lo)/(hi-lo)))
        if reverse:
            fraction = 1. - fraction
        pos = bar.minimum() + round(fraction*(bar.maximum()-bar.minimum()))
        bar.setSliderPosition(pos)

    def eventFilter(self, bar, event):
        if not isinstance(bar, QScrollBar):
            return False
        kind = event.type()
        if kind == QEvent.Type.Paint:
            paint_liquid(bar)
            return True
        if kind in (QEvent.Type.Enter, QEvent.Type.Leave):
            bar.update()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            if not bar.isEnabled() or bar.maximum() <= bar.minimum():
                return False
            axis = self.coordinate(bar, event)
            center, radius = marker(bar)
            current = center.y() if bar.orientation() == Qt.Orientation.Vertical else center.x()
            # Grabbing the bead preserves its offset; clicking the line jumps.
            offset = axis-current if abs(axis-current) <= radius+3 else 0.
            self.drag = (bar, offset)
            bar.setSliderDown(True)
            self.move_to(bar, axis-offset)
            bar.update()
            return True
        if self.drag is not None and self.drag[0] is bar:
            if kind == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
                self.move_to(bar, self.coordinate(bar, event)-self.drag[1])
                return True
            if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                self.move_to(bar, self.coordinate(bar, event)-self.drag[1])
                self.drag = None
                bar.setSliderDown(False)
                bar.update()
                return True
            if kind in (QEvent.Type.Hide, QEvent.Type.UngrabMouse):
                self.drag = None
                bar.setSliderDown(False)
        return False


def install_liquid_scrollbars():
    app = QApplication.instance()
    if app is not None and getattr(app, '_ribbon_liquid_scrollbars', None) is None:
        app._ribbon_liquid_scrollbars = LiquidScrollbars(app)
        app.installEventFilter(app._ribbon_liquid_scrollbars)


def uninstall_liquid_scrollbars():
    app=QApplication.instance()
    if app is not None:
        controller=getattr(app,'_ribbon_liquid_scrollbars',None)
        if controller is not None:
            app.removeEventFilter(controller)
            controller.drag=None
            app._ribbon_liquid_scrollbars=None
            controller.deleteLater()
