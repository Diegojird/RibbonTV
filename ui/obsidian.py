"""Original RibbonTV Obsidian artwork and reusable dashboard components."""
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QRectF, QPointF, QPoint
from PySide6.QtGui import QPainter, QPixmap, QIcon, QColor, QLinearGradient, QRadialGradient, QBrush, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QLabel, QWidget, QVBoxLayout, QHBoxLayout, QSizePolicy, QToolButton,
    QBoxLayout, QGridLayout, QProgressBar,
)

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def icon(name):
    return QIcon(str(ASSETS / "icons" / f"{name}.svg"))


def glass_combo(combo):
    """Supply the real bundled chevron independently of the working directory."""
    url = (ASSETS / 'icons' / 'chevron-down.svg').as_posix()
    combo.setStyleSheet(f'QComboBox::down-arrow {{ image: url("{url}"); width: 16px; height: 16px; }}')
    view = combo.view()
    view.setObjectName('glassComboPopup')
    # Qt creates a separate popup container; style it too so the platform
    # cannot leave a white rectangular frame outside the rounded list.
    popup = view.window()
    if popup is not combo.window() and popup.isWindow():
        popup.setObjectName('glassComboContainer')
        popup.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        popup.setAutoFillBackground(False)
        popup.setStyleSheet('QFrame#glassComboContainer { background: #322638; '
                            'border: 1px solid #be94b1; border-radius: 10px; padding: 0; }')
    return combo


def picture(name, width, height):
    label = QLabel()
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setObjectName("ribbonArt")
    label.setFixedSize(width, height)
    pixmap = QPixmap(str(ASSETS / name))
    if not pixmap.isNull():
        label.setPixmap(pixmap.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
    return label


def glyph(name, size=22):
    label = QLabel()
    label.setObjectName("ribbonArt")
    label.setPixmap(icon(name).pixmap(QSize(size, size)))
    label.setFixedSize(size, size)
    return label


class ObsidianBackdrop:
    """One continuous satin scene in the original graphite, dusty rose and lavender palette."""

    def __init__(self):
        self.source = QPixmap(str(ASSETS / "obsidian-ribbon.png"))
        self.ribbon = self.source  # Original satin tones, no recolouring.
        self.cache = QPixmap()
        self.frosted = QPixmap()
        self.cache_key = None

    def render(self, width, height, ratio):
        if width < 1 or height < 1:
            return
        self.cache_key = (width, height, ratio)
        self.cache = QPixmap(max(1, round(width * ratio)), max(1, round(height * ratio)))
        self.cache.setDevicePixelRatio(ratio)
        self.cache.fill(QColor("#171419"))
        painter = QPainter(self.cache)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(0, 0, width, height)
        base = QLinearGradient(0, 0, width, height)
        base.setColorAt(0.0, QColor("#100e12"))
        base.setColorAt(0.35, QColor("#241b23"))
        base.setColorAt(0.72, QColor("#32242e"))
        base.setColorAt(1.0, QColor("#151116"))
        painter.fillRect(area, QBrush(base))

        # Two restrained pools of dusty rose and lavender light lend depth without competing with data.
        for cx, cy, radius, color in (
                (width * 0.83, height * 0.12, width * 0.60, QColor(139, 101, 153, 68)),
                (width * 0.18, height * 0.83, width * 0.58, QColor(173, 103, 103, 64))):
            glow = QRadialGradient(QPointF(cx, cy), max(1, radius))
            glow.setColorAt(0, color)
            fade = QColor(color)
            fade.setAlpha(0)
            glow.setColorAt(1, fade)
            painter.fillRect(area, QBrush(glow))

        if not self.ribbon.isNull():
            # Extend both ends outside the window, avoiding hard crop edges in the
            # middle of the header/sidebar. Keep the ribbon behind interactive panels.
            major = max(width * 1.46, height * 1.62)
            minor = major * self.ribbon.height() / self.ribbon.width()
            painter.save()
            painter.translate(width * 0.53, height * 0.63)
            painter.rotate(-11)
            painter.setOpacity(0.54)
            painter.drawPixmap(QRectF(-major / 2, -minor / 2, major, minor),
                               self.ribbon, QRectF(self.ribbon.rect()))
            painter.restore()

        # A gentle dark veil softens the bright ribbon without concealing its form.
        veil = QLinearGradient(0, 0, 0, height)
        veil.setColorAt(0.0, QColor(18, 13, 18, 28))
        veil.setColorAt(0.75, QColor(17, 12, 18, 14))
        veil.setColorAt(1.0, QColor(18, 13, 18, 45))
        painter.fillRect(area, QBrush(veil))
        painter.end()

        # Cache a low-frequency version of the entire scene. Smooth resampling
        # approximates frosted glass at no per-panel blur or screen capture cost.
        small = self.cache.scaled(max(1, round(width / 18)),
                                  max(1, round(height / 18)),
                                  Qt.AspectRatioMode.IgnoreAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
        self.frosted = small.scaled(self.cache.size(),
                                    Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        self.frosted.setDevicePixelRatio(ratio)

    def paint(self, widget, radius=0):
        key = (widget.width(), widget.height(), widget.devicePixelRatioF())
        if key != self.cache_key:
            self.render(*key)
        if not self.cache.isNull():
            painter = QPainter(widget)
            if radius:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                clip = QPainterPath()
                clip.addRoundedRect(QRectF(widget.rect()), radius, radius)
                painter.setClipPath(clip)
            painter.drawPixmap(0, 0, self.cache)
            painter.end()


class GlassFrame(QFrame):
    """Original liquid-glass-inspired surface: cached satin, tint and luminous rim.

    Only the local RibbonTV background is sampled, never desktop content.
    This is a lightweight visual approximation, not a live refraction shader.
    """

    def __init__(self, parent=None, radius=17):
        super().__init__(parent)
        self.radius = radius
        self.setProperty("liquidGlass", True)
        self.setAutoFillBackground(False)
        self.setFrameShape(QFrame.Shape.NoFrame)

    def paintEvent(self, event):
        if self.width() < 3 or self.height() < 3:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(0.8, 0.8, self.width() - 1.6, self.height() - 1.6)
        radius = min(self.radius, box.width() / 2, box.height() / 2)
        shape = QPainterPath()
        shape.addRoundedRect(box, radius, radius)

        p.save()
        p.setClipPath(shape)
        root = self.parentWidget()
        while root is not None and not isinstance(getattr(root, "backdrop", None), ObsidianBackdrop):
            root = root.parentWidget()
        if root is not None:
            backdrop = root.backdrop
            key = (root.width(), root.height(), root.devicePixelRatioF())
            if backdrop.cache_key != key:
                backdrop.render(*key)
            position = self.mapTo(root, QPoint(0, 0))
            if not backdrop.frosted.isNull():
                p.drawPixmap(QPointF(-position.x(), -position.y()), backdrop.frosted)
        else:
            p.fillRect(box, QColor("#201920"))

        # Dark, translucent body, more luminous at the upper shoulder.
        surface = QLinearGradient(box.topLeft(), box.bottomRight())
        surface.setColorAt(0, QColor(85, 65, 79, 105))
        surface.setColorAt(0.25, QColor(53, 42, 51, 110))
        surface.setColorAt(0.62, QColor(27, 22, 30, 150))
        surface.setColorAt(1, QColor(25, 20, 25, 157))
        p.fillRect(box, QBrush(surface))

        # Diffuse sheen and a small edge reflection, rather than a solid outline.
        sheen = QLinearGradient(box.topLeft(), QPointF(box.left(), box.top()+min(55, box.height()*0.65)))
        sheen.setColorAt(0, QColor(255, 237, 244, 41))
        sheen.setColorAt(0.12, QColor(249, 218, 234, 18))
        sheen.setColorAt(1, QColor(249, 218, 234, 0))
        p.fillRect(box, QBrush(sheen))
        p.restore()

        rim = QLinearGradient(box.topLeft(), box.bottomRight())
        rim.setColorAt(0, QColor(248, 223, 222, 170))
        rim.setColorAt(0.28, QColor(191, 151, 181, 105))
        rim.setColorAt(0.65, QColor(112, 85, 115, 95))
        rim.setColorAt(1, QColor(237, 175, 163, 130))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(rim), 1.2))
        p.drawPath(shape)

        # Narrow, soft internal glint suggests thickness along the top and edges.
        inner = box.adjusted(1.6, 1.6, -1.6, -1.6)
        if inner.width() > 0 and inner.height() > 0:
            r = max(0.0, radius - 1.6)
            edge = QLinearGradient(inner.topLeft(), inner.bottomLeft())
            edge.setColorAt(0, QColor(255, 243, 238, 60))
            edge.setColorAt(0.21, QColor(255, 237, 246, 8))
            edge.setColorAt(0.78, QColor(255, 237, 246, 0))
            edge.setColorAt(1, QColor(232, 175, 178, 25))
            p.setPen(QPen(QBrush(edge), 1.0))
            p.drawRoundedRect(inner, r, r)
        if self.property('activeLauncher'):
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(246,192,153,80), 5))
            p.drawRoundedRect(box.adjusted(2,2,-2,-2), radius-1,radius-1)
            p.setPen(QPen(QColor('#f8c8a6'), 2))
            p.drawRoundedRect(box.adjusted(1.3,1.3,-1.3,-1.3),radius-1,radius-1)
        p.end()


class SatinMeter(QProgressBar):
    """A genuinely rounded bar using measured values, independent of native theme."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.accent = QColor("#c3a6d8")
        self.setRange(0, 100)
        self.setTextVisible(False)
        self.setFixedHeight(12)

    def setAccent(self, color):
        self.accent = QColor(color)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = QRectF(0.5, 0.75, max(0, self.width() - 1.0), max(0, self.height() - 1.5))
        radius = track.height() / 2
        painter.setBrush(QColor("#4b3d49"))
        painter.drawRoundedRect(track, radius, radius)
        span = self.maximum() - self.minimum()
        if span > 0:
            fraction = min(1.0, max(0.0, (self.value() - self.minimum()) / span))
            amount = track.width() * fraction
            if amount > 0:
                fill = QRectF(track.left(), track.top(), amount, track.height())
                gradient = QLinearGradient(fill.topLeft(), fill.topRight())
                gradient.setColorAt(0, self.accent.lighter(106))
                gradient.setColorAt(1, self.accent)
                painter.setBrush(QBrush(gradient))
                r = min(radius, amount / 2)
                painter.drawRoundedRect(fill, r, r)
        painter.end()


class ResponsiveRow(QWidget):
    """Keep cards alongside one another on wide layouts; stack them on narrow layouts."""
    def __init__(self, threshold=610, parent=None):
        super().__init__(parent)
        self.setObjectName("transparentPanel")
        self.threshold = threshold
        self.row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(10)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def add(self, widget, stretch):
        self.row.addWidget(widget, stretch)

    def resizeEvent(self, event):
        direction = (QBoxLayout.Direction.LeftToRight if event.size().width() >= self.threshold
                     else QBoxLayout.Direction.TopToBottom)
        if self.row.direction() != direction:
            self.row.setDirection(direction)
        super().resizeEvent(event)


class AnimationCard(GlassFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 12, 13, 12)
        layout.setSpacing(7)
        header = QHBoxLayout()
        header.addWidget(glyph("launchers", 24))
        title = QLabel("Animaciones del sistema")
        title.setWordWrap(True)
        title.setObjectName("cardTitle")
        header.addWidget(title, 1)
        layout.addLayout(header)
        self.values = []
        for label, graphic in (("Ventana", "window"), ("Transición", "transition"), ("Duración", "clock")):
            frame = QFrame()
            frame.setObjectName("animationRow")
            row = QHBoxLayout(frame)
            row.setContentsMargins(8, 4, 8, 4)
            row.setSpacing(7)
            row.addWidget(glyph(graphic, 21))
            row.addWidget(QLabel(label), 1)
            value = QLabel("—")
            value.setObjectName("animationValue")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value.setMinimumWidth(51)
            self.values.append(value)
            row.addWidget(value)
            layout.addWidget(frame)
        layout.addStretch(1)

    def update_values(self, values):
        for label, value in zip(self.values, values):
            label.setText(value or "—")


def action_tile(title, graphic, tooltip):
    button = QToolButton()
    button.setObjectName("actionTile")
    button.setText(title)
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setIcon(icon(graphic))
    button.setIconSize(QSize(29, 29))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    button.setMinimumHeight(84)
    button.setMinimumWidth(68)
    return button

class ActionStrip(QWidget):
    def __init__(self, buttons, parent=None):
        super().__init__(parent)
        self.setObjectName("transparentPanel")
        self.buttons = list(buttons)
        self.grid = QGridLayout(self)
        self.grid.setSpacing(7)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.columns = None
        self.arrange(7)

    def arrange(self, columns):
        if columns == self.columns:
            return
        self.columns = columns
        for button in self.buttons:
            self.grid.removeWidget(button)
        for i, button in enumerate(self.buttons):
            self.grid.addWidget(button, i // columns, i % columns)
        for col in range(7):
            self.grid.setColumnStretch(col, 1 if col < columns else 0)

    def resizeEvent(self, event):
        self.arrange(7 if event.size().width() >= 585 else 4)
        super().resizeEvent(event)
