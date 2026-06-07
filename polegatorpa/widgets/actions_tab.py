"""Actions tab: capture toolbar + capture view + action form + grid."""

import os
import time
import json
import base64
import tempfile

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QApplication, QMessageBox, QSplitter,
)
from PyQt6.QtGui import QGuiApplication, QPixmap
from PyQt6.QtCore import Qt, QByteArray, QBuffer, QIODevice

from .action_form import (
    ActionForm, _IMAGE_TYPES, _COORD_TYPES,
)

from .action_grid import ActionGrid
from .capture_view import CaptureView
from ..theme.catppuccin import Mocha


class ActionsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        # Last point picked on the image (image-space coords)
        self._picked_xy: tuple[int, int] | None = None
        self._cropped_pixmap: QPixmap | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter)

        # ── LEFT: image toolbar + capture view ──
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(10)

        # ── Image toolbar ─────────────────────────────────────
        cap_header = QLabel("Image:")
        cap_header.setStyleSheet(f"color: {Mocha.SUBTEXT0}; font-size: 11px;")
        left_lay.addWidget(cap_header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        self.btn_shot     = QPushButton("📷 Screenshot")
        self.btn_loadimg  = QPushButton("📂 Load file")
        self.btn_fit      = QPushButton("🔍 Fit")
        self.btn_100      = QPushButton("↺ 100%")
        self.btn_clearimg = QPushButton("🗑 Clear")

        for b in (self.btn_shot, self.btn_loadimg, self.btn_fit,
                  self.btn_100, self.btn_clearimg):
            toolbar.addWidget(b)
        toolbar.addStretch()
        left_lay.addLayout(toolbar)

        # ── Capture view ──────────────────────────────────────
        self.capture = CaptureView()
        left_lay.addWidget(self.capture, stretch=1)

        # Status line for picked coord / crop
        self.lbl_status = QLabel("No point / crop selected.")
        self.lbl_status.setStyleSheet(
            f"color: {Mocha.OVERLAY0}; font-size: 11px;")
        left_lay.addWidget(self.lbl_status)

        # Wire toolbar → actions
        self.btn_shot.clicked.connect(self._take_screenshot)
        self.btn_loadimg.clicked.connect(self._load_image_file)
        self.btn_fit.clicked.connect(self.capture.fit)
        self.btn_100.clicked.connect(self.capture.reset_zoom)
        self.btn_clearimg.clicked.connect(self._clear_image)

        # Wire capture view signals
        self.capture.image_changed.connect(lambda _: self._sync_image_buttons())
        self.capture.coordinate_picked.connect(self._on_coord_picked)
        self.capture.region_cropped.connect(self._on_region_cropped)
        self._sync_image_buttons()

        # ── RIGHT: form + grid + footer ──
        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)

        self.form = ActionForm()
        self.form.add_requested.connect(self._on_add)
        right_lay.addWidget(self.form)

        self.grid = ActionGrid()
        self.form.set_actions_provider(self.grid)
        right_lay.addWidget(self.grid, stretch=1)

        footer = QHBoxLayout()
        footer.addWidget(QLabel("Sequence (drag to reorder, double-click image rows):"))
        footer.addStretch()
        self.btn_save  = QPushButton("💾 Save")
        self.btn_loadseq = QPushButton("📂 Load")
        self.btn_del   = QPushButton("🗑 Delete")
        self.btn_clear = QPushButton("🚮 Clear")
        for b in (self.btn_save, self.btn_loadseq, self.btn_del, self.btn_clear):
            footer.addWidget(b)
        right_lay.addLayout(footer)

        self.btn_save.clicked.connect(self.save_actions)
        self.btn_loadseq.clicked.connect(self.load_actions)
        self.btn_del.clicked.connect(self.grid.remove_selected)
        self.btn_clear.clicked.connect(self.grid.clear_all)

        # ── Assemble ──
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([520, 360])

    # ── Public API for MainWindow ──

    def actions(self) -> list[dict]:
        return self.grid.actions()

    # ── Image buttons ──

    def _sync_image_buttons(self):
        has = self.capture.has_image
        self.btn_fit.setEnabled(has)
        self.btn_100.setEnabled(has)
        self.btn_clearimg.setEnabled(has)

    def _clear_image(self):
        self.capture.clear()
        self._picked_xy = None
        self._cropped_pixmap = None
        self._update_status()
        self._sync_image_buttons()

    # ── Status line (shows BOTH point and crop) ──

    def _update_status(self):
        parts = []
        if self._picked_xy is not None:
            parts.append(f"📍 point x={self._picked_xy[0]}, y={self._picked_xy[1]}")
        if self._cropped_pixmap is not None:
            parts.append(f"✂ crop {self._cropped_pixmap.width()}×"
                         f"{self._cropped_pixmap.height()}")
        self.lbl_status.setText("   |   ".join(parts)
                                if parts else "No point / crop selected.")

    # ── Capture callbacks ──

    def _on_coord_picked(self, x, y):
        self._picked_xy = (x, y)
        if self.form.current_type() in _COORD_TYPES:
            self.form.set_coord_xy(x, y)
        self._update_status()

    def _on_region_cropped(self, pixmap: QPixmap):
        # keep it persistent (drawn by CaptureView marker too) + save a temp file
        self._cropped_pixmap = pixmap
        tmp_dir = os.path.join(tempfile.gettempdir(), "polegatorpa_crops")
        os.makedirs(tmp_dir, exist_ok=True)
        path = os.path.join(tmp_dir, f"crop_{int(time.time()*1000)}.png")
        if pixmap.save(path, "PNG"):
            self.capture.current_path = path
        self._update_status()

    # ── base64 helper ──

    @staticmethod
    def _pixmap_to_b64(pixmap: QPixmap) -> str:
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pixmap.save(buf, "PNG")
        buf.close()
        return bytes(ba.toBase64()).decode("ascii")

    # ── Screenshot ──

    def _take_screenshot(self):
        win = self.window()
        was_max = win.isMaximized()

        # Hide app so it's NOT in the screenshot
        win.hide()
        QApplication.processEvents()
        time.sleep(0.4)

        screen = QGuiApplication.primaryScreen()
        pixmap = screen.grabWindow(0)

        # Restore the window
        win.showMaximized() if was_max else win.showNormal()

        if pixmap.isNull() or pixmap.width() == 0:
            QMessageBox.warning(
                self, "Screenshot failed",
                "Could not capture the screen.\n"
                "On Wayland, run with:  QT_QPA_PLATFORM=xcb python main.py",
            )
            return

        # Drop it straight into the image area (no overlay, no file dialog)
        self.capture.set_pixmap(pixmap)
        self._picked_xy = None
        self._cropped_pixmap = None
        self._update_status()
        self._sync_image_buttons()

    def _load_image_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load image", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All Files (*)")
        if path:
            self.capture.load_file(path)
            self._picked_xy = None
            self._cropped_pixmap = None
            self._update_status()
            self._sync_image_buttons()

    # ── Add action ──

    def _on_add(self, action_type, wait_after, extra):
        value = ""
        if action_type in _IMAGE_TYPES:
            if not self.capture.has_image and self._cropped_pixmap is None:
                QMessageBox.warning(
                    self, "No image",
                    "Crop a region (left-drag) or load a file first.")
                return

            # embed the cropped (or full) image as base64 — fully portable
            pm = self._cropped_pixmap or self.capture.pixmap()
            if pm is None or pm.isNull():
                QMessageBox.warning(
                    self, "No image",
                    "Crop a region (left-drag) or load a file first.")
                return

            # value = description (drives the grid display)
            value = extra.get("description", "")
            extra = {
                "image_b64":       self._pixmap_to_b64(pm),
                "timeout":         extra.get("timeout", 5.0),
                "on_timeout":      extra.get("on_timeout", "stop"),
                "on_timeout_mark": extra.get("on_timeout_mark", ""),
            }
        elif action_type in _COORD_TYPES:
            x = extra.get("x")
            y = extra.get("y")
            if x is None or y is None:
                if self._picked_xy is None:
                    QMessageBox.warning(
                        self, "No coordinate",
                        "Click a point on the image or type X/Y first.")
                    return
                x, y = self._picked_xy

            desc = extra.get("description", "")
            value = desc                       # description drives the grid
            extra = {"x": int(x), "y": int(y)} # coords live in extra
        elif action_type == "Type text":
            value = extra.get("text", "")
        elif action_type in {"Press key", "Hotkey (combo)"}:
            value = extra.get("key", "")
        elif action_type in {"Mark", "Go to Mark"}:
            value = extra.get("text", "")
        elif action_type == "Type column value":
            value = f"col#{extra.get('column', 0)}"
        # Scroll / others → value stays ""

        self.grid.add_action(action_type, value, wait_after, extra)

        # re-seed coord defaults from the still-active picked point
        if action_type in _COORD_TYPES and self._picked_xy is not None:
            self.form.set_coord_xy(*self._picked_xy)

    # ── Save / load ──

    def save_actions(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save", "", "JSON (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.grid.actions(), f, indent=2, ensure_ascii=False)
        QMessageBox.information(self, "Saved", "Sequence saved.")

    def load_actions(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not load:\n{e}")
            return
        self.grid.setRowCount(0)              # resets without Loop start
        for a in data:
            self.grid.add_action(
                a.get("type", ""), a.get("value", ""),
                float(a.get("wait", 1.0)), a.get("extra", {}),
            )
        self.grid.ensure_loop_start()         # add Loop start if needed
        self.grid.order_changed.emit()

    def picked_xy(self):
        """Return the last picked (x, y) on the capture view, or None."""
        return self._picked_xy
