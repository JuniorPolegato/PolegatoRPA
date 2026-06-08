import sys
import time
import platform
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QTableWidget, QTableWidgetItem,
                             QPushButton, QLabel, QHeaderView)
from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot, QObject, QThread, QPoint
from pynput import mouse
import pyautogui

# Enable PyAutoGUI fail-safe (slam mouse cursor into any corner of the screen to abort execution)
pyautogui.FAILSAFE = True


class MouseListenerWorker(QObject):
    """
    Background worker that monitors low-level global mouse click events
    using pynput, preventing the PyQt main GUI loop from lagging.
    """
    click_captured = pyqtSignal(int, int)

    def __init__(self):
        super().__init__()
        self._listener = None

    def start_listening(self):
        self._listener = mouse.Listener(on_click=self._on_click)
        self._listener.start()

    def stop_listening(self):
        if self._listener:
            self._listener.stop()
            self._listener = None

    def _on_click(self, x, y, button, pressed):
        if pressed and button == mouse.Button.left:
            self.click_captured.emit(int(x), int(y))


class ClickRunnerWorker(QObject):
    """
    Sequentially simulates captured screen coordinate mouse clicks
    on a background worker thread using PyAutoGUI.
    Passes both the coordinate information and custom Description to the HUD.
    """
    current_step_update = pyqtSignal(str, int, int)
    finished = pyqtSignal()

    def __init__(self, macro_steps):
        super().__init__()
        self.macro_steps = macro_steps  # List of tuples: (description, x, y)
        self._is_running = True

    def stop(self):
        self._is_running = False

    def run_clicks(self):
        for desc, x, y in self.macro_steps:
            if not self._is_running:
                break

            # Emit step description details to update HUD layout right before clicking
            self.current_step_update.emit(desc, x, y)
            pyautogui.click(x, y)

            # Small incremental sleep intervals to allow responsive [Stop] interruptions
            for _ in range(10):
                if not self._is_running:
                    break
                time.sleep(0.1)

        self.finished.emit()


class FloatingPickerToolbar(QWidget):
    """
    Lightweight, frameless overlay HUD.
    Layout Format: [ 🧭 <description> (<x>, <y>) [Stop] ]
    Can be dynamically dragged on-screen by holding down over the 🧭 handle.
    """
    stop_clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint |
                            Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._drag_position = QPoint()
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)

        container = QWidget()
        container.setObjectName("Container")
        container.setStyleSheet("""
            QWidget#Container {
                background-color: rgba(30, 30, 30, 235);
                border: 1px solid #555555;
                border-radius: 6px;
            }
            QLabel {
                color: #ffffff;
                font-family: Arial, sans-serif;
                font-size: 13px;
            }
            QPushButton#StopBtn {
                background-color: #ef4444;
                color: white;
                border: none;
                padding: 3px 10px;
                border-radius: 4px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton#StopBtn:hover {
                background-color: #dc2626;
            }
        """)

        container_layout = QHBoxLayout(container)
        container_layout.setContentsMargins(8, 5, 8, 5)
        container_layout.setSpacing(10)

        # 🧭 Drag handle
        self.drag_handle = QLabel("🧭")
        self.drag_handle.setCursor(Qt.CursorShape.OpenHandCursor)
        self.drag_handle.setToolTip("Hold and drag here to reposition toolbar")
        container_layout.addWidget(self.drag_handle)

        # HUD Status string formatted dynamically as requested: <description> (<x>, <y>)
        self.status_label = QLabel("(Waiting...)")
        container_layout.addWidget(self.status_label)

        # [Stop] Action button
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("StopBtn")
        self.stop_btn.clicked.connect(self.stop_clicked.emit)
        container_layout.addWidget(self.stop_btn)

        layout.addWidget(container)
        self.adjustSize()

    def display_hud_status(self, description, x, y):
        self.status_label.setText(f"{description} ({x}, {y})")
        self.adjustSize()

    # --- Window Dragging Math Logic ---
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.childAt(event.position().toPoint()) == self.drag_handle:
                self._drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                self.drag_handle.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and not self._drag_position.isNull():
            self.move(event.globalPosition().toPoint() - self._drag_position)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_position = QPoint()
        self.drag_handle.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Macro Point Click Manager")
        self.resize(600, 480)

        self.is_running_macro = False
        self._bring_to_front_enabled = True

        # Thread containers
        self.listener_thread = None
        self.listener_worker = None
        self.runner_thread = None
        self.runner_worker = None

        # Floating tracking overlay HUD
        self.picker_toolbar = FloatingPickerToolbar()
        self.picker_toolbar.stop_clicked.connect(self.handle_hud_stop_triggered)

        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # Top Button: Enter Picking Mode
        self.start_btn = QPushButton("🎯 Start Picking Clicks")
        self.start_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563eb; color: white;
                font-size: 14px; font-weight: bold;
                padding: 10px; border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        self.start_btn.clicked.connect(self.activate_picking_mode)
        main_layout.addWidget(self.start_btn)

        # Grid Table View
        self.table = QTableWidget()
        self.table.setColumnCount(3)

        # Cosmetic Update: First column renamed to "Description"
        self.table.setHorizontalHeaderLabels(["Description", "Coordinate X", "Coordinate Y"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        main_layout.addWidget(self.table)

        # Bottom Command Execution Layout Bar
        control_layout = QHBoxLayout()
        control_layout.setSpacing(10)

        # Action Buttons configuration
        self.remove_btn = QPushButton("Remove")
        self.run_btn = QPushButton("Run")
        self.pick_btn = QPushButton("Pick")
        self.close_btn = QPushButton("Close")

        # Premium operational button stylesheets
        central_widget.setStyleSheet("""
            QPushButton {
                color: white; border: none;
                font-size: 13px; font-weight: bold;
                padding: 8px 24px; border-radius: 4px;
            }
        """)

        self.remove_btn.setStyleSheet("background-color: #4b5563;")  # Gray
        self.remove_btn.setToolTip("Remove selected rows from the table data sequence")

        self.run_btn.setStyleSheet("background-color: #10b981;")     # Green
        self.pick_btn.setStyleSheet("background-color: #f59e0b;")    # Amber
        self.close_btn.setStyleSheet("background-color: #ef4444;")   # Red

        # Connect operational triggers inside main loop
        self.remove_btn.clicked.connect(self.remove_selected_rows)
        self.run_btn.clicked.connect(self.execute_saved_sequence)
        self.pick_btn.clicked.connect(self.commit_selected_coordinates)
        self.close_btn.clicked.connect(self.close_application)

        # Order arrangement: [Remove] button placed right beside [Run] to the left
        control_layout.addWidget(self.remove_btn)
        control_layout.addWidget(self.run_btn)
        control_layout.addWidget(self.pick_btn)
        control_layout.addWidget(self.close_btn)
        main_layout.addLayout(control_layout)

    def _bring_to_front(self):
        """Force the window to the front across X11, Wayland, and Windows environments."""
        if self._bring_to_front_enabled:
            if platform.system() == "Windows":
                import ctypes
                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                hwnd = int(self.winId())

                foreground_hwnd = user32.GetForegroundWindow()
                foreground_tid = user32.GetWindowThreadProcessId(foreground_hwnd, None)
                current_tid = kernel32.GetCurrentThreadId()

                if foreground_tid != current_tid:
                    user32.AttachThreadInput(foreground_tid, current_tid, True)

                SW_RESTORE = 9
                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, SW_RESTORE)

                user32.SetForegroundWindow(hwnd)
                user32.BringWindowToTop(hwnd)
                user32.SetActiveWindow(hwnd)

                if foreground_tid != current_tid:
                    user32.AttachThreadInput(foreground_tid, current_tid, False)
            else:
                self.showMinimized()
                self.hide()
                self.showNormal()

        self.show()
        self.raise_()
        self.activateWindow()

    @pyqtSlot()
    def remove_selected_rows(self):
        """[Remove Button] Deletes all currently highlighted table sequence entries."""
        selected_ranges = self.table.selectedRanges()
        if not selected_ranges:
            return

        rows_to_delete = set()
        for selection in selected_ranges:
            for row in range(selection.topRow(), selection.bottomRow() + 1):
                rows_to_delete.add(row)

        # Bottom-up deletion lifecycle loops prevent coordinate shifting issues
        for row in sorted(rows_to_delete, reverse=True):
            self.table.removeRow(row)

    def _get_all_macro_steps(self):
        """Extracts complete matrix step metadata: (Description, X, Y) sequentially."""
        steps = []
        for r in range(self.table.rowCount()):
            item_desc = self.table.item(r, 0)
            item_x = self.table.item(r, 1)
            item_y = self.table.item(r, 2)
            if item_x and item_y:
                desc_text = item_desc.text() if item_desc else f"Point #{r + 1}"
                steps.append((desc_text, int(item_x.text()), int(item_y.text())))
        return steps

    def center_picker_hud(self):
        screen_geom = QApplication.primaryScreen().geometry()
        toolbar_geom = self.picker_toolbar.frameGeometry()
        self.picker_toolbar.move(
            (screen_geom.width() - toolbar_geom.width()) // 2,
            (screen_geom.height() - toolbar_geom.height()) // 2
        )

    @pyqtSlot()
    def activate_picking_mode(self):
        self.is_running_macro = False
        self.showMinimized()
        self.picker_toolbar.status_label.setText("(Waiting...)")
        self.picker_toolbar.show()
        self.center_picker_hud()

        # Spin up global low-level mouse hooks dynamically
        self.listener_thread = QThread()
        self.listener_worker = MouseListenerWorker()
        self.listener_worker.moveToThread(self.listener_thread)
        self.listener_thread.started.connect(self.listener_worker.start_listening)
        self.listener_worker.click_captured.connect(self.append_captured_coordinate)
        self.listener_thread.start()

    @pyqtSlot(int, int)
    def append_captured_coordinate(self, x, y):
        if self.picker_toolbar.frameGeometry().contains(QPoint(x, y)):
            return

        row = self.table.rowCount()
        default_desc = f"Point #{row + 1}"

        # Display updated coordinates matching layout format: [ Description (X, Y) ]
        self.picker_toolbar.display_hud_status(default_desc, x, y)

        # Inject layout changes back to main dataset table rows
        self.table.insertRow(row)

        # Custom Description item is left fully editable for inline workflow renames
        desc_item = QTableWidgetItem(default_desc)
        self.table.setItem(row, 0, desc_item)

        # Coordinate data items remain structurally flagged as non-editable reads
        coord_x_item = QTableWidgetItem(str(x))
        coord_x_item.setFlags(coord_x_item.flags() ^ Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, 1, coord_x_item)

        coord_y_item = QTableWidgetItem(str(y))
        coord_y_item.setFlags(coord_y_item.flags() ^ Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, 2, coord_y_item)

        self.table.scrollToBottom()

    @pyqtSlot()
    def execute_saved_sequence(self):
        """[Run Button] Drives PyAutoGUI automation actions across coordinates displaying descriptors."""
        steps = self._get_all_macro_steps()
        if not steps:
            return

        self.is_running_macro = True
        self.setEnabled(False)
        self.showMinimized()

        self.picker_toolbar.status_label.setText("Starting...")
        self.picker_toolbar.show()
        self.center_picker_hud()

        self.runner_thread = QThread()
        self.runner_worker = ClickRunnerWorker(steps)
        self.runner_worker.moveToThread(self.runner_thread)

        self.runner_thread.started.connect(self.runner_worker.run_clicks)
        self.runner_worker.current_step_update.connect(self.picker_toolbar.display_hud_status)
        self.runner_worker.finished.connect(self.on_sequence_execution_complete)

        self.runner_thread.start()

    @pyqtSlot()
    def handle_hud_stop_triggered(self):
        if self.is_running_macro:
            if self.runner_worker:
                self.runner_worker.stop()
        else:
            self.stop_picking_engine()

    @pyqtSlot()
    def on_sequence_execution_complete(self):
        if self.runner_thread:
            self.runner_thread.quit()
            self.runner_thread.wait()
        self.runner_thread = None
        self.runner_worker = None

        self.is_running_macro = False
        self.picker_toolbar.hide()

        self.setEnabled(True)
        self._bring_to_front()

    def stop_picking_engine(self):
        if self.listener_worker:
            self.listener_worker.stop_listening()
        if self.listener_thread:
            self.listener_thread.quit()
            self.listener_thread.wait()

        self.listener_thread = None
        self.listener_worker = None

        self.picker_toolbar.hide()
        self._bring_to_front()

    @pyqtSlot()
    def commit_selected_coordinates(self):
        """[Pick Button] Outputs user selections out of active highlighted entries."""
        selected_ranges = self.table.selectedRanges()
        if not selected_ranges:
            print("\n⚠️ No rows highlighted inside the table grid layout.")
            return

        print("\n=== Picked/Selected Grid Points ===")
        for selection_range in selected_ranges:
            for row in range(selection_range.topRow(), selection_range.bottomRow() + 1):
                item_desc = self.table.item(row, 0)
                item_x = self.table.item(row, 1)
                item_y = self.table.item(row, 2)
                if item_x and item_y:
                    desc_str = item_desc.text() if item_desc else f"Point #{row + 1}"
                    print(f"[{desc_str}] -> X: {item_x.text()}, Y: {item_y.text()}")
        print("===================================\n")
        self.close()

    @pyqtSlot()
    def close_application(self):
        self.close()

    def closeEvent(self, event):
        if self.listener_worker:
            self.listener_worker.stop_listening()
        if self.listener_thread:
            self.listener_thread.quit()
            self.listener_thread.wait()
        if self.runner_worker:
            self.runner_worker.stop()
        if self.runner_thread:
            self.runner_thread.quit()
            self.runner_thread.wait()

        self.picker_toolbar.close()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())