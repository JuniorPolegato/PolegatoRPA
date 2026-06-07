"""Grid of sequence actions with drag-to-reorder rows + image preview."""

import os
import json

from PyQt6.QtWidgets import (
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
    QStyledItemDelegate, QDoubleSpinBox,
)
from PyQt6.QtGui import QPixmap, QPainter, QPen, QColor, QDrag, QRegion
from PyQt6.QtCore import Qt, QByteArray, QMimeData, QPoint, pyqtSignal

from .action_form import (
    _TEXT_TYPES, _KEY_TYPES, _IMAGE_TYPES, _COORD_TYPES,
    _COLUMN_TYPES, _MARK_TYPES, _SCROLL_TYPES,
)
from .image_dialog import ImageDialog


class WaitDelegate(QStyledItemDelegate):
    """Spin box editor for the 'Wait (s)' column (increment/decrement)."""

    def createEditor(self, parent, option, index):
        spin = QDoubleSpinBox(parent)
        spin.setDecimals(2)
        spin.setSingleStep(0.25)    # increment per click/arrow key
        spin.setRange(0.0, 3600.0)  # 0s … 1h
        spin.setSuffix(" s")
        return spin

    def setEditorData(self, editor, index):
        try:
            editor.setValue(float(str(index.data() or "0").replace(",", ".")))
        except (ValueError, TypeError):
            editor.setValue(0.0)

    def setModelData(self, editor, model, index):
        editor.interpretText()
        model.setData(index, f"{editor.value():.2f}")


class ActionGrid(QTableWidget):
    COLS = ["#", "Type", "Value", "Wait (s)"]
    WAIT_COL = 3
    order_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(0, len(self.COLS), parent)
        self.setHorizontalHeaderLabels(self.COLS)

        self.verticalHeader().setVisible(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        # Only the Wait column is editable (enforced per-item via flags)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )

        # ── Drag-to-reorder rows (InternalMove + custom preview/indicator) ──
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)          # we draw our own blue line
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDragDropOverwriteMode(False)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

        self._target_indicator_row = -1

        hh = self.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        # Spin-box editor for the Wait column (increment/decrement arrows)
        self.setItemDelegateForColumn(self.WAIT_COL, WaitDelegate(self))

        # Notify listeners when a Wait value is edited
        self.itemChanged.connect(self._on_item_changed)

        self.ensure_loop_start()

    # ── Public API ──

    def add_action(self, action_type, value="", wait_after=1.0, extra=None):
        extra = extra or {}
        row = self.rowCount()
        self.insertRow(row)

        self._set_cell(row, 0, str(row + 1))
        self._set_cell(row, 1, action_type)
        self._set_value_cell(row, 2, action_type, value, extra)
        self._set_cell(row, 3, f"{float(wait_after):.2f}")
        self._renumber()
        self.order_changed.emit()

    def ensure_loop_start(self):
        """Guarantee exactly one 'Loop start' row exists (position-independent)."""
        loop_rows = [r for r in range(self.rowCount())
                     if self._text(r, 1) == "Loop start"]

        if not loop_rows:
            # None present → add one at the top
            self.insertRow(0)
            self._set_cell(0, 0, "1")
            self._set_cell(0, 1, "Loop start")
            self._set_value_cell(0, 2, "Loop start",
                                 "start here for each data line", {})
            self._set_cell(0, 3, "0.00")
            self._renumber()
        elif len(loop_rows) > 1:
            # Too many → remove the extras (keep the first)
            for r in reversed(loop_rows[1:]):
                self.removeRow(r)
            self._renumber()

    def remove_selected(self):
        rows = sorted({i.row() for i in self.selectedIndexes()}, reverse=True)
        for r in rows:
            if self._text(r, 1) == "Loop start":
                continue                 # never delete it
            self.removeRow(r)
        self.ensure_loop_start()         # safety net (re-add if somehow gone)
        self._renumber()
        self.order_changed.emit()

    def clear_all(self):
        # need a confirmation
        self.setRowCount(0)
        self.ensure_loop_start()
        self.order_changed.emit()

    def actions(self) -> list[dict]:
        """Full sequence with RAW values + extra dict (for save / run)."""
        out = []
        for r in range(self.rowCount()):
            out.append({
                "type":  self._text(r, 1),
                "value": self._raw(r, 2),
                "wait":  float(self._text(r, 3) or 0),
                "extra": self._extra(r, 2),
            })
        return out

    # ── Internals ──

    def _set_cell(self, r, c, text):
        item = QTableWidgetItem(text)
        if c in (0, 3):
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        # Only the Wait (s) column is editable
        if c == self.WAIT_COL:
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        else:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

        self.setItem(r, c, item)

    def _set_value_cell(self, r, c, action_type, value, extra):
        """Show a friendly label, keep the raw value in UserRole + tooltip."""
        if action_type in _IMAGE_TYPES:
            display = self._image_display(value, extra)
        elif action_type in _COORD_TYPES:
            display = self._coord_display(value, extra)
        elif action_type in _TEXT_TYPES | _MARK_TYPES | {"Loop start"}:
            display = f'"{value}"' if value else "—"
        elif action_type in _KEY_TYPES:
            display = f"⌨ {value}"
        elif action_type in _COLUMN_TYPES:
            display = f"col#{extra.get('column', 0)} [{extra.get('format', '')}]"
        else:
            # Scroll / Wait / anything else → safe fallback (no crash!)
            display = value if value else action_type

        item = QTableWidgetItem(display)
        item.setData(Qt.ItemDataRole.UserRole, value)
        item.setData(Qt.ItemDataRole.UserRole + 1, json.dumps(extra))
        if value:
            item.setToolTip(value)

        # Value column is never editable
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

        self.setItem(r, c, item)

    @staticmethod
    def _image_display(value, extra) -> str:
        """Build 'description | try Xs | stop/jump → mark' for image rows."""
        desc = value or "🖼 (cropped)"

        timeout = extra.get("timeout")
        parts = [desc]
        if timeout is not None:
            parts.append(f"try {float(timeout):g}s")

        on_timeout = extra.get("on_timeout", "stop")
        if on_timeout == "jump":
            mark = extra.get("on_timeout_mark", "")
            parts.append(f"jump → {mark}" if mark else "jump")
        else:
            parts.append("stop")

        return "  |  ".join(parts)

    def _text(self, r, c) -> str:
        it = self.item(r, c)
        return it.text() if it else ""

    def _raw(self, r, c) -> str:
        """Raw value from UserRole, falling back to visible text."""
        it = self.item(r, c)
        if not it:
            return ""
        raw = it.data(Qt.ItemDataRole.UserRole)
        return raw if raw is not None else it.text()

    def _coord_display(self, value, extra):
        x = extra.get("x", "?")
        y = extra.get("y", "?")
        desc = value or ""
        if desc:
            return f"{desc}  |  ({x}, {y})"
        return f"({x}, {y})"

    def _extra(self, r, c) -> dict:
        it = self.item(r, c)
        if not it:
            return {}
        data = it.data(Qt.ItemDataRole.UserRole + 1)
        if not data:
            return {}
        try:
            return json.loads(data)
        except (ValueError, TypeError):
            return {}

    def _renumber(self):
        for r in range(self.rowCount()):
            self._set_cell(r, 0, str(r + 1))

    def _on_item_changed(self, item):
        """Normalize the Wait value after an edit and notify listeners."""
        if item.column() != self.WAIT_COL:
            return
        self.blockSignals(True)
        try:
            val = float(str(item.text()).replace(",", "."))
        except (ValueError, TypeError):
            val = 0.0
        item.setText(f"{val:.2f}")
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.blockSignals(False)
        self.order_changed.emit()

    # ── Double-click → preview image (path or base64) ──

    def mouseDoubleClickEvent(self, event):
        row = self.rowAt(event.position().toPoint().y())
        if row < 0:
            return super().mouseDoubleClickEvent(event)

        # Let the Wait column open its spin-box editor normally
        col = self.columnAt(event.position().toPoint().x())
        if col == self.WAIT_COL:
            return super().mouseDoubleClickEvent(event)

        atype = self._text(row, 1)
        if atype not in _IMAGE_TYPES:
            return super().mouseDoubleClickEvent(event)

        pixmap = self._pixmap_for_row(row)
        if pixmap is not None and not pixmap.isNull():
            ImageDialog(pixmap, title=atype, parent=self).exec()
        event.accept()

    def _pixmap_for_row(self, row) -> QPixmap | None:
        extra = self._extra(row, 2)
        b64 = extra.get("image_b64")
        if b64:
            data = QByteArray.fromBase64(b64.encode("ascii"))
            pm = QPixmap()
            if pm.loadFromData(data, "PNG"):
                return pm
        path = self._raw(row, 2)
        if path and os.path.exists(path):
            pm = QPixmap(path)
            if not pm.isNull():
                return pm
        return None

    # ──────────────────────────────────────────────────────────────
    #  Drag-to-reorder (InternalMove + floating preview + blue line)
    # ──────────────────────────────────────────────────────────────

    def startDrag(self, supportedActions):
        """High-fidelity floating snapshot of the row(s) being dragged."""
        sel = self.selectionModel().selectedRows()
        if not sel:
            return
        rows = sorted({idx.row() for idx in sel})

        total_width = self.viewport().width()
        total_height = 0
        row_geometries = []
        for row in rows:
            item = self.item(row, 0)
            if item:
                rect = self.visualItemRect(item)
                row_geometries.append((row, rect.y(), rect.height()))
                total_height += rect.height()

        if total_height == 0:
            return

        pixmap = QPixmap(total_width, total_height)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        current_y = 0
        for row, original_y, height in row_geometries:
            row_pixmap = QPixmap(total_width, height)
            row_pixmap.fill(Qt.GlobalColor.transparent)
            self.viewport().render(
                row_pixmap, targetOffset=QPoint(0, 0),
                sourceRegion=QRegion(0, original_y, total_width, height),
            )
            painter.setOpacity(0.85)
            painter.drawPixmap(0, current_y, row_pixmap)
            current_y += height
        painter.end()

        drag = QDrag(self)
        mime = QMimeData()
        mime.setData("application/x-qabstractitemmodeldatalist", b"")
        drag.setMimeData(mime)
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(total_width // 4, total_height // 2))
        drag.exec(supportedActions)

    def dragEnterEvent(self, event):
        if event.source() is self:
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.source() is self:
            event.acceptProposedAction()

            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item:
                row = item.row()
                rect = self.visualItemRect(item)
                if pos.y() > rect.y() + rect.height() / 2:
                    self._target_indicator_row = row + 1
                else:
                    self._target_indicator_row = row
            else:
                self._target_indicator_row = self.rowCount()

            self.viewport().update()
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event):
        self._target_indicator_row = -1
        self.viewport().update()
        super().dragLeaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)

        if 0 <= self._target_indicator_row <= self.rowCount() \
                and self._target_indicator_row - 1 < self.rowCount():
            painter = QPainter(self.viewport())
            pen = QPen(QColor("#3b82f6"), 3, Qt.PenStyle.SolidLine)
            painter.setPen(pen)

            if self._target_indicator_row < self.rowCount():
                rect = self.visualItemRect(self.item(self._target_indicator_row, 0))
                y_pos = rect.top()
            else:
                rect = self.visualItemRect(self.item(self.rowCount() - 1, 0))
                y_pos = rect.bottom()

            painter.drawLine(0, y_pos, self.viewport().width(), y_pos)
            painter.end()

    def dropEvent(self, event):
        if event.source() is not self:
            super().dropEvent(event)
            return

        target_row = self._target_indicator_row if self._target_indicator_row != -1 \
            else self.rowCount()
        self._target_indicator_row = -1

        sel = self.selectionModel().selectedRows()
        rows = sorted({idx.row() for idx in sel})
        if not rows:
            event.ignore()
            self.viewport().update()
            return

        # No-op drop (same place)
        if target_row in rows or target_row in [r + 1 for r in rows]:
            event.ignore()
            self.viewport().update()
            return

        self.blockSignals(True)

        # Snapshot every dragged row (text + UserRoles + tooltip + align, all cols)
        moved = []
        for row in rows:
            cells = []
            for c in range(self.columnCount()):
                it = self.item(row, c)
                cells.append((
                    it.text() if it else "",
                    it.data(Qt.ItemDataRole.UserRole) if it else None,
                    it.data(Qt.ItemDataRole.UserRole + 1) if it else None,
                    it.toolTip() if it else "",
                    it.textAlignment() if it else None,
                ))
            moved.append(cells)

        # Remove originals (high-to-low) and adjust target for removals
        adjusted = target_row
        for row in reversed(rows):
            self.removeRow(row)
            if row < adjusted:
                adjusted -= 1

        new_selection = []
        for i, cells in enumerate(moved):
            tgt = adjusted + i
            self.insertRow(tgt)
            new_selection.append(tgt)
            for c, (text, raw, extra, tip, align) in enumerate(cells):
                item = QTableWidgetItem(text)
                if raw is not None:
                    item.setData(Qt.ItemDataRole.UserRole, raw)
                if extra is not None:
                    item.setData(Qt.ItemDataRole.UserRole + 1, extra)
                if tip:
                    item.setToolTip(tip)
                if align is not None:
                    item.setTextAlignment(Qt.AlignmentFlag(align))

                # Preserve editability rule after reorder
                if c == self.WAIT_COL:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                else:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

                self.setItem(tgt, c, item)

        self.blockSignals(False)

        self.clearSelection()
        for r in new_selection:
            self.selectRow(r)

        self._renumber()
        self.viewport().update()
        self.order_changed.emit()
        event.acceptProposedAction()
