"""Frameless main window with a custom Catppuccin title bar.

Real window experience: drag, double-click maximize, min/max/close,
and edge resizing (uses native startSystemResize when available).
"""

from PyQt6.QtWidgets import (
    QWidget, QMainWindow, QLabel, QHBoxLayout, QVBoxLayout, QPushButton,
)
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QPixmap

from ..theme.catppuccin import Mocha


# ─────────────────────────────────────────────────────────────
#  Custom title bar
# ─────────────────────────────────────────────────────────────
class CustomTitleBar(QWidget):
    """Catppuccin title bar: icon • title • min/max/close."""

    BTN = 30
    HEIGHT = 38

    def __init__(self, parent: QMainWindow):
        super().__init__(parent)
        self._win = parent
        self.setFixedHeight(self.HEIGHT)
        self.setObjectName("titleBar")
        self.setStyleSheet(f"""
            #titleBar {{ background-color: {Mocha.MANTLE}; }}
            QLabel#icon {{
                border-radius: 4px;
                padding: 0px;
                margin: 0px;
            }}
            QLabel#titleText {{
                color: {Mocha.TEXT};
                font-weight: bold;
                font-size: 12px;
                background: transparent;
            }}
            QPushButton {{
                background: transparent;
                border: none;
                color: {Mocha.SUBTEXT0};
                font-size: 10px;
                border-radius: 4px;
                padding: 0px;
                margin: 0px;
            }}
            QPushButton:hover {{
                background-color: {Mocha.SURFACE0};
                color: {Mocha.TEXT};
            }}
            QPushButton#closeBtn:hover {{
                background-color: {Mocha.RED};
                color: {Mocha.CRUST};
            }}
        """)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 6, 0)
        lay.setSpacing(4)

        self._icon_lbl = QLabel()
        self._icon_lbl.setObjectName("icon")
        lay.addWidget(self._icon_lbl)
        lay.addSpacing(6)

        self.title_label = QLabel(parent.windowTitle())
        self.title_label.setObjectName("titleText")
        lay.addWidget(self.title_label)
        lay.addStretch()

        self.btn_min = QPushButton("\u2014")     # —
        self.btn_max = QPushButton("\u2610")     # ☐
        self.btn_close = QPushButton("\u2715")   # ✕
        self.btn_close.setObjectName("closeBtn")

        for b in (self.btn_min, self.btn_max, self.btn_close):
            b.setFixedSize(self.BTN, self.BTN)
            lay.addWidget(b)

        self.btn_min.clicked.connect(self._win.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(self._win.close)

        self._drag_pos = QPoint()

    def set_icon(self, icon_path: str):
        if icon_path:
            self._icon_lbl.setPixmap(
                QPixmap(icon_path).scaled(
                    32, 32,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            self._icon_lbl.setStyleSheet("background: transparent;")
        else:
            self._icon_lbl.clear()

    def set_title(self, text: str):
        self.title_label.setText(text)

    def _toggle_max(self):
        if self._win.isMaximized():
            self._win.showNormal()
            self.btn_max.setText("\u2610")   # ☐
        else:
            self._win.showMaximized()
            self.btn_max.setText("\u2750")   # ❐

    # ── Drag the window (prefers native system move) ──
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self._win.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
            self._drag_pos = (
                event.globalPosition().toPoint()
                - self._win.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and not self._win.isMaximized():
            if not self._drag_pos.isNull():
                self._win.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = QPoint()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_max()
            event.accept()


# ─────────────────────────────────────────────────────────────
#  Frameless window base with edge resizing
# ─────────────────────────────────────────────────────────────
class FramelessWindow(QMainWindow):
    """QMainWindow with no native frame + custom title bar + resize grips."""

    RESIZE_MARGIN = 6

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setMouseTracking(True)

        self._resizing = False
        self._resize_edges = Qt.Edge(0)

        container = QWidget()
        container.setMouseTracking(True)
        self._root = QVBoxLayout(container)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)

        self.title_bar = CustomTitleBar(self)
        self._root.addWidget(self.title_bar)

        # Body holder — your real content goes here
        self._body = QWidget()
        self._body.setMouseTracking(True)
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 10, 0, 0)
        self._body_layout.setSpacing(0)
        self._root.addWidget(self._body)

        super().setCentralWidget(container)

    # ── Put real content below the title bar ──
    def setCentralWidget(self, widget: QWidget):
        widget.setMouseTracking(True)
        # clear previous
        while self._body_layout.count():
            item = self._body_layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        self._body_layout.addWidget(widget)

    def setWindowTitle(self, title: str):
        super().setWindowTitle(title)
        if hasattr(self, "title_bar"):
            self.title_bar.set_title(title)

    # ── Edge resizing ──
    def mouseMoveEvent(self, event):
        if not self.isMaximized():
            pos = event.position().toPoint()
            if self._resizing:
                self._do_resize(event.globalPosition().toPoint())
            else:
                self._update_cursor(pos)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.isMaximized():
            edges = self._edge_at(event.position().toPoint())
            if edges:
                handle = self.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    event.accept()
                    return
                self._resizing = True
                self._resize_edges = edges
                self._start_geom = self.geometry()
                self._start_mouse = event.globalPosition().toPoint()
                event.accept()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._resizing = False
        self._resize_edges = Qt.Edge(0)
        super().mouseReleaseEvent(event)

    def _edge_at(self, pos: QPoint) -> Qt.Edge:
        m = self.RESIZE_MARGIN
        r = self.rect()
        edges = Qt.Edge(0)
        if pos.x() <= m:
            edges |= Qt.Edge.LeftEdge
        if pos.x() >= r.width() - m:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= m:
            edges |= Qt.Edge.TopEdge
        if pos.y() >= r.height() - m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _update_cursor(self, pos: QPoint):
        e = self._edge_at(pos)
        L, R = Qt.Edge.LeftEdge, Qt.Edge.RightEdge
        T, B = Qt.Edge.TopEdge, Qt.Edge.BottomEdge
        if (e & L and e & T) or (e & R and e & B):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif (e & R and e & T) or (e & L and e & B):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif e & L or e & R:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif e & T or e & B:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def _do_resize(self, gpos: QPoint):
        delta = gpos - self._start_mouse
        g = self._start_geom
        x, y, w, h = g.x(), g.y(), g.width(), g.height()
        e = self._resize_edges
        if e & Qt.Edge.LeftEdge:
            x += delta.x(); w -= delta.x()
        if e & Qt.Edge.RightEdge:
            w += delta.x()
        if e & Qt.Edge.TopEdge:
            y += delta.y(); h -= delta.y()
        if e & Qt.Edge.BottomEdge:
            h += delta.y()
        if w >= self.minimumWidth() and h >= self.minimumHeight():
            self.setGeometry(x, y, w, h)
