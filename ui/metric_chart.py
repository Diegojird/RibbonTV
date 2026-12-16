"""Lightweight, bounded QPainter history chart using only measured data."""
import time
from PySide6.QtCore import Qt, QSize, QPointF, QRectF, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont, QBrush, QLinearGradient
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QWidget, QSizePolicy

from ui.obsidian import GlassFrame, glass_combo

SERIES_STYLE = (
    ("cpu", "CPU", "#edb2a3", Qt.PenStyle.SolidLine),
    ("ram", "RAM", "#c3a6d8", Qt.PenStyle.SolidLine),
    ("disk", "Almacenamiento", "#e6bf82", Qt.PenStyle.DashLine),
)


def nearest_reading(history, at, start, end):
    """A hover never invents values or reports a reading across a missing gap."""
    choices = [sample for sample in history.samples
               if start <= sample.at <= end]
    if not choices:
        return None
    sample = min(choices, key=lambda s: abs(s.at-at))
    # Polls are nominally 3 s apart; a missing marker is not a measurement.
    tolerance = min(2.0, history.max_gap/2)
    if abs(sample.at-at)>tolerance or not any(
            getattr(sample,key) is not None for key,_,_,_ in SERIES_STYLE):
        return None
    return sample


def smooth_path(points):
    """Cubic segments pass through measured points and never overshoot endpoints.

    There is no extrapolation, and callers supply one contiguous segment only.
    """
    path=QPainterPath()
    path.moveTo(points[0])
    for a,b in zip(points,points[1:]):
        delta=(b.x()-a.x())/3
        path.cubicTo(QPointF(a.x()+delta,a.y()),QPointF(b.x()-delta,b.y()),b)
    return path


class HistoryChart(QWidget):
    def __init__(self, history, parent=None, clock=time.monotonic):
        super().__init__(parent)
        self.history = history
        self.clock = clock
        self.duration = 60
        self.setMinimumHeight(124)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Historial de CPU, RAM y almacenamiento")
        self.setObjectName("historyChart")
        self.setMouseTracking(True)
        self.hover = None
        self.last_sample = None
        self.last_view = None
        self.pan_start = self.pan_end = None
        self.pulse = 0.
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(240)
        self.animation.setStartValue(0.)
        self.animation.setEndValue(1.)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.animate)
        self.animation.finished.connect(self.finish_animation)

    def sizeHint(self):
        return QSize(440, 124)

    def plot_rect(self):
        return QRectF(39, 10, self.width()-51, self.height()-34)

    def set_duration(self, seconds):
        if seconds in (60,300):
            self.duration=seconds
            self.animation.stop()
            self.finish_animation()

    def redraw(self):
        now=self.clock()
        sample=self.history.samples[-1] if self.history.samples else None
        previous_view=self.last_view
        self.animation.stop()
        self.pan_start=self.pan_end=None
        self.pulse=0.
        if (self.isVisible() and sample is not None and sample != self.last_sample
                and any(getattr(sample,key) is not None for key,_,_,_ in SERIES_STYLE)):
            # Animate the time-axis translation, not the recorded measurements.
            # A long pause or cleared history starts a fresh view, without a jump
            # through stale data.
            if previous_view is not None and 0 <= now-previous_view <= self.history.max_gap:
                self.pan_start,self.pan_end=previous_view,now
            self.pulse=1.
            self.animation.start()
        self.last_sample=sample
        self.update()

    def animate(self, value):
        self.pulse=1.-float(value)
        self.update()

    def finish_animation(self):
        self.pan_start=self.pan_end=None
        self.pulse=0.
        self.update()

    def hideEvent(self,event):
        self.animation.stop()
        self.pan_start=self.pan_end=None
        self.pulse=0.
        self.hover=None
        super().hideEvent(event)

    def mouseMoveEvent(self,event):
        point=event.position() if hasattr(event,'position') else event.localPos()
        self.hover=QPointF(point) if self.plot_rect().contains(point) else None
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self,event):
        self.hover=None
        self.update()
        super().leaveEvent(event)

    @staticmethod
    def pen(color, width=1., style=Qt.PenStyle.SolidLine):
        return QPen(QColor(color),width,style,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin)

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font=QFont(self.font())
        font.setPixelSize(11)
        painter.setFont(font)
        plot=self.plot_rect()
        if plot.width()<40 or plot.height()<20:
            painter.end()
            return
        real_now=self.clock()
        now=(self.pan_start+(self.pan_end-self.pan_start)*(1-self.pulse)
             if self.pan_start is not None else real_now)
        self.last_view=now
        start=now-self.duration
        for value in (0,25,50,75,100):
            y=plot.bottom()-value/100*plot.height()
            painter.setPen(self.pen(QColor(191,159,184,45),.65))
            painter.drawLine(QPointF(plot.left(),y),QPointF(plot.right(),y))
            painter.setPen(QColor('#c3afbf'))
            painter.drawText(QRectF(0,y-8,34,16),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignRight,f'{value}%')
        for fraction in (0,.5,1):
            x=plot.left()+fraction*plot.width()
            painter.setPen(self.pen(QColor(191,159,184,28),.65))
            painter.drawLine(QPointF(x,plot.top()),QPointF(x,plot.bottom()))

        labels=('−1 min','−30 s','Ahora') if self.duration==60 else ('−5 min','−2 min 30 s','Ahora')
        for fraction,label,align in zip((0,.5,1),labels,(Qt.AlignmentFlag.AlignLeft,Qt.AlignmentFlag.AlignHCenter,Qt.AlignmentFlag.AlignRight)):
            x=plot.left()+fraction*plot.width()
            left=x if fraction==0 else x-45 if fraction==.5 else x-85
            painter.setPen(QColor('#c3afbf'))
            painter.drawText(QRectF(left,plot.bottom()+4,90 if fraction==.5 else 85,16),Qt.AlignmentFlag.AlignVCenter|align,label)

        def point(at,value):
            return QPointF(plot.left()+(at-start)/self.duration*plot.width(),plot.bottom()-value/100*plot.height())

        # Include the incoming real segment, even if part of it is beyond the
        # animated right edge; clipping reveals it smoothly as time advances.
        paths={}
        for key,_,color,style in SERIES_STYLE:
            segments=self.history.segments(key,self.duration,real_now)
            paths[key]=[(smooth_path(points),points) for segment in segments
                        if (points:=[point(*reading) for reading in segment])]
        painter.save()
        painter.setClipRect(plot.adjusted(-2,-2,2,2))
        # Soft tints independently beneath each uninterrupted series.
        for key,_,color,_ in reversed(SERIES_STYLE):
            gradient=QLinearGradient(0,plot.top(),0,plot.bottom())
            tint=QColor(color); tint.setAlpha(40 if key!='disk' else 18)
            fade=QColor(color); fade.setAlpha(2)
            gradient.setColorAt(0,tint)
            gradient.setColorAt(1,fade)
            for path,points in paths[key]:
                if len(points)<2:
                    continue
                fill=QPainterPath(path)
                fill.lineTo(QPointF(points[-1].x(),plot.bottom()))
                fill.lineTo(QPointF(points[0].x(),plot.bottom()))
                fill.closeSubpath()
                painter.fillPath(fill,QBrush(gradient))

        has_samples=False
        for key,_,color,style in reversed(SERIES_STYLE):
            for path,points in paths[key]:
                has_samples=True
                if len(points)>1:
                    halo=QColor(color); halo.setAlpha(46)
                    painter.setPen(self.pen(halo,4.4,style))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(path)
                    painter.setPen(self.pen(color,1.6,style))
                    painter.drawPath(path)
                # Isolated points stay dots; a pulse only decorates the newest
                # actual readings, not the intervening missing values.
                end=points[-1]
                if self.pulse>0 and (plot.right()-end.x())<plot.width()*4/self.duration:
                    halo=QColor(color); halo.setAlpha(round(self.pulse*75))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(halo)
                    painter.drawEllipse(end,3.1+self.pulse*2.5,3.1+self.pulse*2.5)
                painter.setBrush(QColor(color))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(end,2.3,2.3)

        hovered=None
        cursor_x=None
        if self.hover is not None and plot.contains(self.hover):
            cursor_x=self.hover.x()
            cursor_at=start+(cursor_x-plot.left())/plot.width()*self.duration
            hovered=nearest_reading(self.history,cursor_at,start,now)
            cursor_x=point(hovered.at,0).x() if hovered else cursor_x
            painter.setPen(self.pen(QColor(239,204,232,163),.9,Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(cursor_x,plot.top()),QPointF(cursor_x,plot.bottom()))
            if hovered is not None:
                for key,_,color,_ in SERIES_STYLE:
                    value=getattr(hovered,key)
                    if value is not None:
                        painter.setBrush(QColor(color))
                        painter.setPen(self.pen('#fff0f7',.8))
                        painter.drawEllipse(point(hovered.at,value),3.5,3.5)
        painter.restore()
        if not has_samples:
            painter.setPen(QColor('#c3afbf'))
            painter.drawText(plot,Qt.AlignmentFlag.AlignCenter,'Esperando muestras de la TV…')
        if cursor_x is not None:
            self.draw_hover(painter,plot,cursor_x,hovered,now)
        painter.end()

    def draw_hover(self,painter,plot,x,sample,now):
        width=170 if sample else 155
        height=78 if sample else 32
        left=x+9 if x+9+width<=plot.right() else x-width-9
        left=max(plot.left(),min(left,plot.right()-width))
        box=QRectF(left,plot.top()+4,width,height)
        gradient=QLinearGradient(box.topLeft(),box.bottomRight())
        gradient.setColorAt(0,QColor('#63465f'))
        gradient.setColorAt(1,QColor('#2e2334'))
        painter.setBrush(QBrush(gradient))
        painter.setPen(self.pen('#b48ba5',1))
        painter.drawRoundedRect(box,10,10)
        painter.setPen(QColor('#f4d9eb'))
        if sample is None:
            painter.drawText(box.adjusted(8,0,-8,0),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft,'Sin medición')
            return
        seconds=max(0,round(now-sample.at))
        painter.drawText(QRectF(left+10,box.top()+4,width-20,15),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,f'Hace {seconds} s')
        for index,(key,label,color,_) in enumerate(SERIES_STYLE):
            top=box.top()+21+index*17
            value=getattr(sample,key)
            painter.setPen(QColor(color))
            painter.drawText(QRectF(left+10,top,width-20,15),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,label)
            painter.drawText(QRectF(left+10,top,width-20,15),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,'—' if value is None else f'{value:.1f}%')


class MetricHistoryCard(GlassFrame):
    def __init__(self, history, parent=None):
        super().__init__(parent)
        self.setObjectName('card')
        layout=QVBoxLayout(self)
        layout.setContentsMargins(15,11,15,9)
        layout.setSpacing(5)
        heading=QHBoxLayout()
        title=QLabel('Rendimiento (tiempo real)')
        title.setObjectName('cardTitle')
        heading.addWidget(title,1)
        self.range=glass_combo(QComboBox())
        self.range.setObjectName('historyRange')
        self.range.addItem('1 minuto',60)
        self.range.addItem('5 minutos',300)
        self.range.setAccessibleName('Intervalo del historial de rendimiento')
        heading.addWidget(self.range)
        layout.addLayout(heading)
        self.graph=HistoryChart(history,self)
        layout.addWidget(self.graph)
        legend=QHBoxLayout()
        legend.setSpacing(12)
        for key,name,color,style in SERIES_STYLE:
            dot='┄' if key=='disk' else '━'
            label=QLabel(f'{dot} {name}')
            label.setStyleSheet(f'font-size: 12px; color: {color};')
            legend.addWidget(label)
        legend.addStretch(1)
        layout.addLayout(legend)
        self.range.currentIndexChanged.connect(lambda _: self.graph.set_duration(self.range.currentData()))

    def redraw(self):
        self.graph.redraw()
