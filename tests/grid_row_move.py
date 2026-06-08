import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QTableWidget, QTableWidgetItem, QLineEdit,
                             QCheckBox, QHBoxLayout, QHeaderView)
from PyQt6.QtCore import Qt, QMimeData, QPoint
from PyQt6.QtGui import QPainter, QPen, QColor, QDrag, QPixmap, QRegion

class PersistentLabelItem(QTableWidgetItem):
    """
    A persistent QTableWidgetItem designed to behave like a standard QLabel.
    It blocks modification attempts, keeping data intact and styled uniformly
    during active drag-and-drop operations.
    """
    def __init__(self, text=""):
        super().__init__(text)
        self.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

    def setData(self, role, value):
        if role == Qt.ItemDataRole.EditRole:
            return
        super().setData(role, value)


class ReorderableTableWidget(QTableWidget):
    """
    An advanced QTableWidget that natively draws drop indicator insertion lines,
    preserves selection backgrounds, and generates crisp real-time drag previews.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)

        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QTableWidget.DragDropMode.InternalMove)

        self._target_indicator_row = -1

    def startDrag(self, supportedActions):
        """
        FIXES THE HOVER PREVIEW: Takes a dynamic, high-fidelity visual snapshot
        of the actual selected rows (including cell text/widgets) to float with the cursor.
        """
        selected_indexes = self.selectionModel().selectedRows()
        if not selected_indexes:
            return

        selected_rows = sorted(list(set(idx.row() for idx in selected_indexes)))

        # Calculate the combined bounding box area of all selected rows
        total_width = self.viewport().width()
        total_height = 0
        row_geometries = []

        for row in selected_rows:
            # Look up structural bounding height of column 0 for this row
            item = self.item(row, 0)
            if item:
                rect = self.visualItemRect(item)
                row_geometries.append((row, rect.y(), rect.height()))
                total_height += rect.height()

        if total_height == 0:
            return

        # Create a transparent master image canvas matching our selection footprint
        pixmap = QPixmap(total_width, total_height)
        pixmap.fill(Qt.GlobalColor.transparent)

        # Use a painter to stitch together row snapshots into a single image
        painter = QPainter(pixmap)
        current_y = 0

        for row, original_y, height in row_geometries:
            # Capture an exact snapshot of the grid viewport at this row's position
            row_pixmap = QPixmap(total_width, height)
            row_pixmap.fill(Qt.GlobalColor.transparent)

            # Use QWidget.render to paint the visual look (widgets included!) onto the canvas
            self.viewport().render(row_pixmap, targetOffset=QPoint(0, 0),
                                   sourceRegion=QRegion(0, original_y, total_width, height))

            # Combine it into our master drag image with slight translucent transparency
            painter.setOpacity(0.85)
            painter.drawPixmap(0, current_y, row_pixmap)
            current_y += height

        painter.end()

        # Build the standard drag action container
        drag = QDrag(self)
        mime_data = QMimeData()
        mime_data.setData("application/x-qabstractitemmodeldatalist", b"")
        drag.setMimeData(mime_data)

        # Set our beautiful newly stitched image canvas as the floating preview!
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(total_width // 4, total_height // 2))

        drag.exec(supportedActions)

    def dragEnterEvent(self, event):
        if event.source() == self:
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.source() == self:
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

        if self._target_indicator_row - 1 < self.rowCount() and self._target_indicator_row >= 0:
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
        if event.source() != self:
            super().dropEvent(event)
            return

        if self._target_indicator_row != -1:
            target_row = self._target_indicator_row
        else:
            target_row = self.rowCount()

        self._target_indicator_row = -1

        selected_model_rows = self.selectionModel().selectedRows()
        selected_rows = sorted(list(set(idx.row() for idx in selected_model_rows)))

        if not selected_rows:
            event.ignore()
            self.viewport().update()
            return

        if target_row in selected_rows or target_row in [r + 1 for r in selected_rows]:
            event.ignore()
            self.viewport().update()
            return

        self.blockSignals(True)

        moved_rows_data = []
        for row in selected_rows:
            text_item = self.item(row, 0)
            text_value = text_item.text() if text_item else ""

            row_data = {
                "col0_text": text_value,
                "col1_val": self.cellWidget(row, 1).text() if self.cellWidget(row, 1) else "",
                "col2_checked": False
            }

            container = self.cellWidget(row, 2)
            if container:
                cb = container.findChild(QCheckBox)
                if cb:
                    row_data["col2_checked"] = cb.isChecked()

            moved_rows_data.append(row_data)

        adjusted_target_row = target_row
        for row in reversed(selected_rows):
            self.removeRow(row)
            if row < adjusted_target_row:
                adjusted_target_row -= 1

        new_selection_rows = []
        for i, data in enumerate(moved_rows_data):
            current_target = adjusted_target_row + i
            self.insertRow(current_target)
            new_selection_rows.append(current_target)

            lbl_item = PersistentLabelItem(data["col0_text"])
            self.setItem(current_target, 0, lbl_item)

            le = QLineEdit()
            le.setText(data["col1_val"])
            self.setCellWidget(current_target, 1, le)

            cb_container = QWidget()
            cb_layout = QHBoxLayout(cb_container)
            cb_layout.setContentsMargins(0, 0, 0, 0)
            cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb = QCheckBox()
            cb.setChecked(data["col2_checked"])
            cb_layout.addWidget(cb)
            self.setCellWidget(current_target, 2, cb_container)

        self.blockSignals(False)

        self.clearSelection()
        for r in new_selection_rows:
            self.selectRow(r)

        self.viewport().update()
        event.acceptProposedAction()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Group Selection Grid Reordering")
        self.resize(650, 420)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        self.table = ReorderableTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Item Label", "Interactive Editor Input", "Status Flag"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

        self.populate_mock_data()

    def populate_mock_data(self):
        items = ["Row Element Alpha", "Row Element Beta", "Row Element Gamma",
                 "Row Element Delta", "Row Element Epsilon", "Row Element Zeta"]

        self.table.setRowCount(len(items))
        for row, name in enumerate(items):
            lbl_item = PersistentLabelItem(name)
            self.table.setItem(row, 0, lbl_item)

            le = QLineEdit()
            le.setText(f"Value Data {row + 1}")
            self.table.setCellWidget(row, 1, le)

            cb_container = QWidget()
            cb_layout = QHBoxLayout(cb_container)
            cb_layout.setContentsMargins(0, 0, 0, 0)
            cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb = QCheckBox()
            cb.setChecked(row % 2 == 0)
            cb_layout.addWidget(cb)
            self.table.setCellWidget(row, 2, cb_container)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())