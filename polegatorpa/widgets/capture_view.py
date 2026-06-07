"""Zoomable / pannable screenshot viewer.

Interactions:
  • Ctrl + Wheel        → zoom
  • Right-drag          → pan
  • Left-click (no drag) → pick a coordinate (x, y) in image space
  • Left-drag           → crop a rectangle (stays visible afterwards)
  • Double-click        → reset zoom (100%)
"""

from PyQt6.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QLabel,
    QGraphicsRectItem, QGraphicsEllipseItem,
)
from PyQt6.QtGui import (
    QPixmap, QPainter, QWheelEvent, QMouseEvent, QPen, QColor, QBrush,
)
from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal

from ..theme.catppuccin import Mocha


class CaptureView(QGraphicsView):

    capture_requested = pyqtSignal()
    browse_requested  = pyqtSignal()
    clear_requested   = pyqtSignal()
    image_changed     = pyqtSignal(str)

    # Emits the selected point in IMAGE coordinates
    coordinate_picked = pyqtSignal(int, int)
    # Emits the cropped region (QPixmap) so the parent can save it
    region_cropped    = pyqtSignal(QPixmap)

    ZOOM_STEP = 1.0015
    _DRAG_THRESHOLD = 5     # px before a left-press counts as a crop, not a click

    # Catppuccin Peach for the persistent overlays
    _ACCENT = QColor("#fab387")

    def __init__(self, parent=None):
        self._scene = QGraphicsScene()
        super().__init__(self._scene, parent)

        self._pixmap_item: QGraphicsPixmapItem | None = None
        self.current_path: str = ""

        # transient rubber-band while dragging
        self._rubber: QGraphicsRectItem | None = None
        # PERSISTENT overlays (stay on screen after the mouse is released)
        self._crop_item: QGraphicsRectItem | None = None
        self._marker: QGraphicsEllipseItem | None = None

        # left-press tracking
        self._press_scene_pos: QPointF | None = None
        self._is_cropping = False

        # right-drag pan tracking
        self._panning = False
        self._pan_start = None

        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(
            QGraphicsView.ViewportAnchor.AnchorUnderMouse
        )
        # We handle panning manually with right-drag, so NO ScrollHandDrag.
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setMouseTracking(True)
        self.setStyleSheet(
            f"border: 1px solid {Mocha.SURFACE0};"
            f"border-radius: 6px; background-color: {Mocha.CRUST};"
        )
        self.setMinimumHeight(220)

        self._hint = QLabel(
            "🖼️  Capture the screen or load a file\n"
            "Right-drag: pan • Left-click: pick point • Left-drag: crop • "
            "Ctrl+Wheel: zoom",
            self,
        )
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setStyleSheet(
            f"color: {Mocha.OVERLAY0}; background: transparent; font-size: 12px;"
        )

    # ── Public API ────────────────────────────────────────────

    def set_pixmap(self, pixmap: QPixmap, path: str = ""):
        self._scene.clear()
        self._rubber = None
        self._crop_item = None
        self._marker = None
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self.setSceneRect(QRectF(pixmap.rect()))
        self.resetTransform()
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)
        self.current_path = path
        self._hint.setVisible(False)
        if path:
            self.image_changed.emit(path)

    def load_file(self, path: str) -> bool:
        pm = QPixmap(path)
        if pm.isNull():
            return False
        self.set_pixmap(pm, path)
        return True

    def clear(self):
        self._scene.clear()
        self._pixmap_item = None
        self._rubber = None
        self._crop_item = None
        self._marker = None
        self.current_path = ""
        self._hint.setVisible(True)

    def reset_zoom(self):
        if self._pixmap_item:
            self.resetTransform()

    def fit(self):
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    @property
    def has_image(self) -> bool:
        return self._pixmap_item is not None

    def pixmap(self) -> QPixmap | None:
        if self._pixmap_item:
            return self._pixmap_item.pixmap()
        return None

    # ── Events ────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._hint.setGeometry(self.rect())

    def wheelEvent(self, event: QWheelEvent):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y() or event.pixelDelta().y()
            factor = self.ZOOM_STEP ** delta
            self.scale(factor, factor)
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        if not self.has_image:
            return super().mousePressEvent(event)

        # RIGHT button → start panning
        if event.button() == Qt.MouseButton.RightButton:
            self._panning = True
            self._pan_start = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        # LEFT button → maybe pick a point, maybe start a crop
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_scene_pos = self.mapToScene(event.position().toPoint())
            self._is_cropping = False
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        # RIGHT-drag pan
        if self._panning and self._pan_start is not None:
            cur = event.position().toPoint()
            delta = cur - self._pan_start
            self._pan_start = cur
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y())
            event.accept()
            return

        # LEFT-drag → crop rubber band
        if self._press_scene_pos is not None and (
                event.buttons() & Qt.MouseButton.LeftButton):
            cur_scene = self.mapToScene(event.position().toPoint())
            moved = (cur_scene - self._press_scene_pos).manhattanLength()
            if moved >= self._DRAG_THRESHOLD:
                self._is_cropping = True
            if self._is_cropping:
                self._update_rubber(self._press_scene_pos, cur_scene)
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        # End pan
        if event.button() == Qt.MouseButton.RightButton and self._panning:
            self._panning = False
            self._pan_start = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return

        # End left interaction
        if event.button() == Qt.MouseButton.LeftButton \
                and self._press_scene_pos is not None:
            if self._is_cropping:
                self._finish_crop(
                    self._press_scene_pos,
                    self.mapToScene(event.position().toPoint()),
                )
            else:
                # plain click → pick coordinate
                self._pick_point(self._press_scene_pos)
            self._press_scene_pos = None
            self._is_cropping = False
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        self.reset_zoom()
        event.accept()

    # ── Helpers ───────────────────────────────────────────────

    def _update_rubber(self, p1: QPointF, p2: QPointF):
        """Live rubber-band while the user is dragging."""
        rect = QRectF(p1, p2).normalized()
        if self._rubber is None:
            self._rubber = QGraphicsRectItem()
            pen = QPen(self._ACCENT)
            pen.setWidth(0)              # cosmetic, stays 1px at any zoom
            pen.setCosmetic(True)
            self._rubber.setPen(pen)
            self._rubber.setBrush(QBrush(QColor(250, 179, 135, 40)))
            self._rubber.setZValue(10)
            self._scene.addItem(self._rubber)
        self._rubber.setRect(rect)

    def _finish_crop(self, p1: QPointF, p2: QPointF):
        rect = QRectF(p1, p2).normalized()

        # remove the transient rubber-band
        if self._rubber is not None:
            self._scene.removeItem(self._rubber)
            self._rubber = None

        if rect.width() < 4 or rect.height() < 4:
            return

        src = self.pixmap()
        if src is None:
            return

        # clamp to image bounds
        bounds = QRectF(src.rect())
        rect = rect.intersected(bounds)
        cropped = src.copy(rect.toRect())
        if cropped.isNull():
            return

        # ── Draw a PERSISTENT crop rectangle on the scene ──
        if self._crop_item is not None:
            self._scene.removeItem(self._crop_item)
        self._crop_item = QGraphicsRectItem(rect)
        pen = QPen(self._ACCENT)
        pen.setWidth(2)
        pen.setCosmetic(True)           # constant thickness at any zoom
        self._crop_item.setPen(pen)
        fill = QColor(self._ACCENT)
        fill.setAlpha(50)
        self._crop_item.setBrush(QBrush(fill))
        self._crop_item.setZValue(9)
        self._scene.addItem(self._crop_item)

        self.region_cropped.emit(cropped)

    def _pick_point(self, scene_pos: QPointF):
        src = self.pixmap()
        if src is None:
            return
        x = int(scene_pos.x())
        y = int(scene_pos.y())
        if not (0 <= x < src.width() and 0 <= y < src.height()):
            return

        # remove any previous marker, then draw the persistent dot
        if self._marker is not None:
            self._scene.removeItem(self._marker)
        r = 4
        self._marker = QGraphicsEllipseItem(x - r, y - r, 2 * r, 2 * r)
        pen = QPen(QColor("#1e1e2e"))   # dark outline for contrast
        pen.setWidth(2)
        pen.setCosmetic(True)
        self._marker.setPen(pen)
        self._marker.setBrush(QBrush(self._ACCENT))
        self._marker.setZValue(11)
        self._scene.addItem(self._marker)

        self.coordinate_picked.emit(x, y)
