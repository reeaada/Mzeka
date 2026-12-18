"""Interactive framing for the Recently Played artwork."""
from dataclasses import dataclass, replace
from math import isfinite

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap, QRegion
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QSlider, QVBoxLayout, QWidget

from . import theme as T
from .widgets import label, pill


@dataclass(frozen=True)
class Framing:
    # Store each offset as a fraction of the available travel. Zero zoom means
    # fit at any window size. Otherwise 100% is the minimum edge-to-edge crop.
    x: float = .5
    y: float = .5
    zoom: int = 100
    vinyl: bool = False

    def encode(self):
        return f"{self.x} {self.y} {self.zoom} {int(self.vinyl)}"

    @classmethod
    def decode(cls, text):
        try:
            x, y, z, vinyl = text.split()
            x, y, z = float(x), float(y), int(z)
            if (isfinite(x) and isfinite(y) and 0 <= x <= 1 and 0 <= y <= 1
                    and 0 <= z <= 300 and vinyl in ("0", "1")):
                return cls(x, y, z, vinyl == "1")
        except (ValueError, TypeError):
            pass
        return cls()

    def reset(self):
        return Framing(.72 if self.vinyl else .5, vinyl=self.vinyl)

    def bounds(self, art, rect):
        sx, sy = rect.width() / art.width(), rect.height() / art.height()
        scale = max(min(sx, sy), max(sx, sy) * self.zoom / 100)
        w, h = art.width() * scale, art.height() * scale
        return QRectF(rect.x() + (rect.width() - w) * self.x,
                      rect.y() + (rect.height() - h) * self.y, w, h)


def backdrop(art):
    # A tiny, smoothly enlarged copy fills any space left by Fit.
    return art.scaled(24, 12, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)


def paint_cover(p, rect, art, frame, soft, lyrics=False):
    """Use identical placement and shading for the preview and saved cover."""
    p.save()
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(rect, 15, 15)
    p.setClipPath(clip)
    p.fillRect(rect, QColor(T.PANEL))
    if not art.isNull():
        target = frame.bounds(art, rect)
        if target.width() < rect.width() - .01 or target.height() < rect.height() - .01:
            p.drawPixmap(rect, soft, QRectF(soft.rect()))
            p.fillRect(rect, QColor(0, 0, 0, 90))
        # Paint only the visible part, even for very tall or panoramic images.
        visible = target.intersected(rect)
        k = art.width() / target.width()
        source = QRectF((visible.x() - target.x()) * k, (visible.y() - target.y()) * k,
                        visible.width() * k, visible.height() * k)
        p.drawPixmap(visible, art, source)
        shade = QLinearGradient(0, 0, rect.width(), 0)
        if frame.vinyl:
            shade.setColorAt(0, QColor(65, 0, 0, 115))
            shade.setColorAt(.64, QColor(65, 0, 0, 0))
        else:
            shade.setColorAt(0, QColor(0, 0, 0, 208))
            shade.setColorAt(.44, QColor(0, 0, 0, 160))
            shade.setColorAt(.89, QColor(0, 0, 0, 0))
        p.fillRect(rect, shade)
        if lyrics:
            p.fillRect(rect, QColor(0, 0, 0, 126 if frame.vinyl else 158))
    p.restore()


class CoverPreview(QWidget):
    zoom_step = Signal(int)

    def __init__(self, banner, art, frame, width):
        super().__init__()
        self.art, self.frame, self.soft = art, frame, backdrop(art)
        self.area = QRectF(banner.rect())
        self.setFixedSize(width, round(width * self.area.height() / self.area.width()))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("Cover preview. Use arrow keys to move the picture.")
        self.drag = None

        # Show the real text and controls at the exact scale of the current banner.
        self.overlay = QPixmap(banner.size())
        self.overlay.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self.overlay)
        banner.history.render(painter, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        banner.edit.render(painter, banner.edit.pos(), QRegion(), QWidget.RenderFlag.DrawChildren)
        painter.end()

    def paintEvent(self, event):
        p = QPainter(self)
        p.scale(self.width() / self.area.width(), self.height() / self.area.height())
        paint_cover(p, self.area, self.art, self.frame, self.soft)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self.overlay)
        if self.drag is not None:
            p.setPen(QColor(255, 255, 255, 75))
            for i in (1, 2):
                x, y = round(self.area.width() * i / 3), round(self.area.height() * i / 3)
                p.drawLine(x, 0, x, int(self.area.height()))
                p.drawLine(0, y, int(self.area.width()), y)
        p.end()

    def pan(self, dx, dy):
        bounds = self.frame.bounds(self.art, self.area)

        def move(value, delta, travel):
            if abs(travel) < .01:
                return value
            return min(1., max(0., value + delta / travel))

        self.frame = replace(self.frame,
            x=move(self.frame.x, dx, self.area.width() - bounds.width()),
            y=move(self.frame.y, dy, self.area.height() - bounds.height()))
        self.update()

    def set_zoom(self, zoom):
        # Preserve the source point at the center when magnifying a crop.
        before = self.frame.bounds(self.art, self.area)
        self.frame = replace(self.frame, zoom=zoom)
        after = self.frame.bounds(self.art, self.area)
        scale = after.width() / before.width()
        offset = (before.center() - self.area.center()) * scale - (after.center() - self.area.center())
        self.pan(offset.x() if before.width() > self.area.width() and after.width() > self.area.width() else 0,
                 offset.y() if before.height() > self.area.height() and after.height() > self.area.height() else 0)

    def drag_to(self, pos):
        delta = pos - self.drag
        self.drag = pos
        self.pan(delta.x() * self.area.width() / self.width(),
                 delta.y() * self.area.height() / self.height())

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.update()

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.drag_to(event.position())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.drag is not None:
            self.drag_to(event.position())
            self.drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.update()

    def wheelEvent(self, event):
        dy = event.angleDelta().y() or event.pixelDelta().y()
        if dy:
            self.zoom_step.emit(5 if dy > 0 else -5)
        event.accept()

    def keyPressEvent(self, event):
        arrows = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                  Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if event.key() in arrows:
            dx, dy = arrows[event.key()]
            step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            self.pan(dx * step, dy * step)
        else:
            super().keyPressEvent(event)


class CoverEditor(QDialog):
    def __init__(self, banner, art, frame, make_button):
        super().__init__(banner.win, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.banner = banner
        self.setWindowTitle("Adjust cover")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dialogCard")
        outer.addWidget(card)
        col = QVBoxLayout(card)
        col.setContentsMargins(24, 20, 24, 22)
        col.setSpacing(14)
        title = QHBoxLayout()
        title.addWidget(label("Adjust cover", "fullPanelTitle"))
        title.addStretch()
        title.addWidget(make_button("x", "Cancel changes", self.reject, 30, 18))
        col.addLayout(title)
        col.addWidget(label("Drag the picture to reposition it. Scroll to zoom.", "removeHint"))
        width = min(960, banner.win.width() - 96, banner.width(),
                    int((banner.win.height() - 260) * banner.width() / banner.height()))
        self.preview = CoverPreview(banner, art, frame, width)
        col.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setAccessibleName("Cover zoom")
        self.zoom.setCursor(Qt.CursorShape.PointingHandCursor)
        sx, sy = banner.width() / art.width(), banner.height() / art.height()
        self.minimum = min(100, max(1, round(100 * min(sx, sy) / max(sx, sy))))
        self.zoom.setRange(self.minimum, 300)
        self.zoom.setPageStep(10)
        self.zoom.valueChanged.connect(self.change_zoom)
        self.preview.zoom_step.connect(self.step)
        self.amount = label("", "songTitle", Qt.AlignmentFlag.AlignCenter)
        self.amount.setFixedWidth(48)
        controls = QHBoxLayout()
        controls.setSpacing(9)
        self.minus = make_button("minus", "Zoom out", lambda: self.step(-10))
        self.plus = make_button("plus", "Zoom in", lambda: self.step(10))
        controls.addWidget(self.minus)
        controls.addWidget(self.zoom, 1)
        controls.addWidget(self.plus)
        controls.addWidget(self.amount)
        self.reset = pill("Reset", "ghost", lambda: self.show_frame(frame.reset()), 32)
        controls.addWidget(self.reset)
        col.addLayout(controls)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.fit = pill("Fit", "secondary", lambda: self.show_frame(replace(self.preview.frame, zoom=0)))
        self.fit.setToolTip("Show the whole picture")
        self.fill = pill("Fill", "secondary", lambda: self.show_frame(replace(self.preview.frame, zoom=100)))
        self.fill.setToolTip("Fill the banner edge to edge")
        self.cancel = pill("Cancel", "ghost", self.reject)
        self.save = pill("Save", "primary", self.save_changes)
        self.save.setMinimumWidth(90)
        for b in (self.fit, self.fill, self.cancel, self.save):
            if b is self.cancel:
                actions.addStretch(1)
            actions.addWidget(b)
            b.setAutoDefault(False)
        self.reset.setAutoDefault(False)
        self.save.setDefault(True)
        col.addLayout(actions)
        self.show_frame(frame)
        self.preview.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        self.move(self.banner.win.frameGeometry().center() - self.rect().center())

    def show_frame(self, frame):
        self.preview.frame = frame
        self.preview.update()
        self.zoom.blockSignals(True)
        self.zoom.setValue(frame.zoom)
        self.zoom.blockSignals(False)
        self.amount.setText(f"{self.zoom.value()}%")

    def step(self, step):
        self.zoom.setValue(self.zoom.value() + step)

    def change_zoom(self, value):
        self.preview.set_zoom(0 if value == self.minimum and value < 100 else value)
        self.amount.setText(f"{value}%")

    def save_changes(self):
        if self.banner.save_background(self.preview.art, self.preview.frame):
            self.accept()
