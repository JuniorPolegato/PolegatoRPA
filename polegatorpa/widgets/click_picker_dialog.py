"""Reusable global-click picker dialog (X11 / Windows).

Contract mirrors LocaleFormatDialog:

    dlg = ClickPickerDialog(parent, initial_desc, initial_xy)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        desc, x, y = dlg.result_values()

Adds a [Run] button that replays the whole table with PyAutoGUI,
showing each row's (possibly user-edited) Description in the HUD:
    [ 🧭 <description> (<x>, <y>) [Stop] ]

Picking uses *deferred commit*: clicking stages a point in the HUD
(editable name); the row is only added to the grid on the NEXT click
or when Done is pressed.
"""

import time

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QLineEdit, QHeaderView, QWidget, QApplication,
    QDialogButtonBox, QDoubleSpinBox,
)
from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot, QObject, QThread, QPoint

try:
    from pynput import mouse
    _HAS_PYNPUT = True
except ImportError:
    _HAS_PYNPUT = False

try:
    import pyautogui
    pyautogui.FAILSAFE = True   # slam cursor into a corner to abort
    _HAS_PYAUTOGUI = True
except ImportError:
    _HAS_PYAUTOGUI = False


# ─────────────────────────────────────────────────────────────
#  Background global mouse listener
# ─────────────────────────────────────────────────────────────
class MouseListenerWorker(QObject):
    click_captured = pyqtSignal(int, int)
    stopped = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._listener = None

    @pyqtSlot()
    def start_listening(self):
        if not _HAS_PYNPUT:
            self.stopped.emit()
            return
        self._listener = mouse.Listener(on_click=self._on_click)
        self._listener.daemon = True
        self._listener.start()

    @pyqtSlot()
    def stop_listening(self):
        """Runs INSIDE the worker thread (queued)."""
        if self._listener:
            self._listener.stop()
            self._listener = None
        self.stopped.emit()

    def _on_click(self, x, y, button, pressed):
        if pressed and button == mouse.Button.left:
            self.click_captured.emit(int(x), int(y))


# ─────────────────────────────────────────────────────────────
#  Background click runner (PyAutoGUI automation)
# ─────────────────────────────────────────────────────────────
class ClickRunnerWorker(QObject):
    """Replays (description, x, y) steps with PyAutoGUI on a worker thread."""
    current_step_update = pyqtSignal(str, int, int)
    timeout_update = pyqtSignal(float)
    finished = pyqtSignal()

    def __init__(self, macro_steps, pause_before=1.0, pause_after=1.0):
        super().__init__()
        self.macro_steps = macro_steps   # list of (description, x, y)
        self.pause_before = max(0.0, float(pause_before))
        self.pause_after = max(0.0, float(pause_after))
        self._is_running = True

    @pyqtSlot()
    def stop(self):
        self._is_running = False

    def _interruptible_sleep(self, seconds: float):
        """Sleep in 0.1s slices so Stop stays responsive."""
        ticks = int(round(seconds * 10))
        for tick in range(ticks):
            if not self._is_running:
                break
            self.timeout_update.emit(seconds - tick / 10)
            time.sleep(0.1)
        self.timeout_update.emit(-1)

    @pyqtSlot()
    def run_clicks(self):
        if not _HAS_PYAUTOGUI:
            self.finished.emit()
            return

        for desc, x, y in self.macro_steps:
            if not self._is_running:
                break

            # Update HUD right before clicking, then give the user time to
            # analyze WHERE the click is about to land.
            self.current_step_update.emit(desc, x, y)
            self._interruptible_sleep(self.pause_before)
            if not self._is_running:
                break

            try:
                pyautogui.click(x, y)
            except Exception:
                # e.g. FAILSAFE corner abort — stop gracefully
                break

            # Dwell AFTER the click so the user can observe the result.
            self._interruptible_sleep(self.pause_after)

        self.finished.emit()


# ─────────────────────────────────────────────────────────────
#  Floating HUD overlay
# ─────────────────────────────────────────────────────────────
class FloatingPickerToolbar(QWidget):
    """Layout: [ 🧭 [description] (<x>, <y>) [Stop/Done] ]

    Holds ONE pending point during picking. Emits `point_committed`
    when that pending point should be written to the grid (on the next
    click or when picking finishes).
    """
    stop_clicked    = pyqtSignal()
    point_committed = pyqtSignal(str, int, int)   # name, x, y

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint |
                            Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._drag_position = QPoint()
        self._pending = None         # (x, y) staged, not yet in grid
        self._index_provider = None  # callable -> next "Point #N" number
        self._build()

    def _build(self):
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
            QLabel { color: #ffffff; font-family: Arial, sans-serif; font-size: 13px; }
            QLineEdit#NameEdit {
                background-color: #1f1f1f; color: #ffffff;
                border: 1px solid #555; border-radius: 4px;
                padding: 2px 6px; font-size: 12px;
                selection-background-color: #2563eb;
            }
            QLineEdit#NameEdit:disabled {
                background-color: transparent; color: #ffffff;
                border: 1px solid transparent;
            }
            QPushButton#StopBtn {
                background-color: #ef4444; color: white; border: none;
                padding: 3px 10px; border-radius: 4px;
                font-weight: bold; font-size: 11px;
            }
            QPushButton#StopBtn:hover { background-color: #dc2626; }
        """)

        clay = QHBoxLayout(container)
        clay.setContentsMargins(8, 5, 8, 5)
        clay.setSpacing(10)

        # 🧭 drag handle
        self.drag_handle = QLabel("🧭")
        self.drag_handle.setCursor(Qt.CursorShape.OpenHandCursor)
        self.drag_handle.setToolTip("Hold and drag here to reposition")
        clay.addWidget(self.drag_handle)

        # [description] — editable name of the pending point.
        # Disabled at start so it reads like the idle hint.
        self.name_edit = QLineEdit("Point description")
        self.name_edit.setObjectName("NameEdit")
        self.name_edit.setEnabled(False)
        self.name_edit.setMinimumWidth(180)
        self.name_edit.setToolTip("Name this point, then click again or press Done")
        clay.addWidget(self.name_edit)

        # (x, y) — coordinate label (also reused for initial / run messages)
        self.coord_label = QLabel("Click anywhere to capture a point…")
        clay.addWidget(self.coord_label)

        # [Stop / Done]
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("StopBtn")
        self.stop_btn.clicked.connect(self.stop_clicked.emit)
        clay.addWidget(self.stop_btn)

        layout.addWidget(container)
        self.adjustSize()

    # ── Button label ──
    def set_stop_label(self, text):
        self.stop_btn.setText(text)
        self.adjustSize()

    # ── Picking: staging / committing the pending point ──
    def begin_picking(self, index_provider):
        """Reset to idle picking state. `index_provider()` returns the
        number to use for the next default 'Point #N' name."""
        self._index_provider = index_provider
        self._pending = None
        self.name_edit.setEnabled(False)
        self.name_edit.setText("Point description")
        self.coord_label.setText("Click anywhere to capture a point…")
        self.adjustSize()

    def capture_point(self, x, y):
        """Called on every click: commit the previous pending point, then
        stage this new one for editing."""
        self._commit_pending()
        n = self._index_provider() if self._index_provider else 1
        self._pending = (x, y)
        self.name_edit.setEnabled(True)
        self.name_edit.setText(f"Point #{n}")
        self.coord_label.setText(f"({x}, {y})")
        self.name_edit.selectAll()
        self.name_edit.setFocus()
        self.activateWindow()
        self.adjustSize()

    def _commit_pending(self):
        """Flush the staged point to the grid (if any)."""
        if self._pending is None:
            return
        x, y = self._pending
        name = self.name_edit.text().strip()
        if not name:
            n = self._index_provider() if self._index_provider else 1
            name = f"Point #{n}"
        self._pending = None
        self.point_committed.emit(name, x, y)

    def finish_picking(self):
        """Done pressed: commit the last pending point and go idle."""
        self._commit_pending()
        self.name_edit.setEnabled(False)
        self.name_edit.setText("Click anywhere to capture a point…")
        self.coord_label.setText("")
        self.adjustSize()

    # ── Run mode display ──
    def display_run_status(self, text):
        """Generic status text in the description slot (run mode)."""
        self.name_edit.setEnabled(False)
        self.name_edit.setText(text)
        self.coord_label.setText("")
        self.adjustSize()

    def display_hud_status(self, description, x, y):
        """Run-mode per-step format: <description> (x, y)"""
        self.name_edit.setEnabled(False)
        self.name_edit.setText(description)
        self.coord_label.setText(f"({x}, {y})")
        self.adjustSize()

    def display_hud_timeout(self, timeout):
        """Show timeout"""
        coord = self.coord_label.text().split(') ')[0].strip(')') + ')'
        if timeout < 0:
            self.coord_label.setText(f"{coord}")
        else:
            self.coord_label.setText(f"{coord} {timeout:.1f}s")
        self.adjustSize()

    # ── dragging ──
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.childAt(event.position().toPoint()) == self.drag_handle:
                self._drag_position = (event.globalPosition().toPoint()
                                       - self.frameGeometry().topLeft())
                self.drag_handle.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()

    def mouseMoveEvent(self, event):
        if (event.buttons() == Qt.MouseButton.LeftButton
                and not self._drag_position.isNull()):
            self.move(event.globalPosition().toPoint() - self._drag_position)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_position = QPoint()
        self.drag_handle.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()


# ─────────────────────────────────────────────────────────────
#  The reusable picker dialog
# ─────────────────────────────────────────────────────────────
class ClickPickerDialog(QDialog):
    """Pick screen points; return (description, x, y) of the chosen row.
    Also supports running the whole sequence with PyAutoGUI."""

    def __init__(self, parent=None, initial_desc="", initial_xy=None):
        super().__init__(parent)
        self.setWindowTitle("Pick a point on screen")
        self.setModal(True)
        self.resize(560, 440)

        # Listener (picking) thread
        self.listener_thread = None
        self.listener_worker = None

        # Runner (automation) thread
        self.runner_thread = None
        self.runner_worker = None
        self.is_running_macro = False

        self.picker_toolbar = FloatingPickerToolbar()
        self.picker_toolbar.stop_clicked.connect(self._handle_hud_stop)
        self.picker_toolbar.point_committed.connect(self._append_row)

        self._build_ui()

        if initial_xy is not None:
            self._append_row(initial_desc or "Point #1",
                             int(initial_xy[0]), int(initial_xy[1]))

    # ── Result accessor ──
    def result_values(self):
        row = self.table.currentRow()
        if row < 0:
            row = 0
        if row >= self.table.rowCount():
            return "", 0, 0
        desc = self.table.item(row, 0).text() if self.table.item(row, 0) else ""
        x = int(self.table.item(row, 1).text()) if self.table.item(row, 1) else 0
        y = int(self.table.item(row, 2).text()) if self.table.item(row, 2) else 0
        return desc, x, y

    def all_steps(self):
        """Full sequence as list of (description, x, y)."""
        steps = []
        for r in range(self.table.rowCount()):
            ix, iy = self.table.item(r, 1), self.table.item(r, 2)
            if ix and iy:
                idesc = self.table.item(r, 0)
                desc = idesc.text() if idesc else f"Point #{r + 1}"
                steps.append((desc, int(ix.text()), int(iy.text())))
        return steps

    # ── UI ──
    def _build_ui(self):
        layout = QVBoxLayout(self)

        if not _HAS_PYNPUT:
            warn = QLabel("⚠ pynput is not installed — screen picking is disabled.\n"
                          "Install it with:  pip install pynput")
            warn.setStyleSheet("color: #ef4444;")
            layout.addWidget(warn)

        self.btn_pick = QPushButton("🎯 Start Picking Clicks")
        self.btn_pick.setStyleSheet("""
            QPushButton {
                background-color: #2563eb; color: white;
                font-size: 14px; font-weight: bold;
                padding: 10px; border-radius: 6px; border: none;
            }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        self.btn_pick.setEnabled(_HAS_PYNPUT)
        self.btn_pick.clicked.connect(self._start_picking)
        layout.addWidget(self.btn_pick)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Description", "X", "Y"])
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.table)

        # Row action bar: [Remove]   …   Before:[ ] After:[ ]  [Run ▶]
        row_btns = QHBoxLayout()
        self.btn_remove = QPushButton("Remove")
        self.btn_remove.setStyleSheet(
            "QPushButton { background-color:#4b5563; color:white; border:none;"
            " padding:6px 16px; border-radius:4px; font-weight:bold; }")
        self.btn_remove.clicked.connect(self._remove_selected)
        row_btns.addWidget(self.btn_remove)

        row_btns.addStretch()

        # ── Run pacing controls ──
        row_btns.addWidget(QLabel("Pause before (s):"))
        self.spn_pause_before = QDoubleSpinBox()
        self.spn_pause_before.setRange(0.0, 60.0)
        self.spn_pause_before.setSingleStep(0.5)
        self.spn_pause_before.setDecimals(1)
        self.spn_pause_before.setValue(1.0)
        self.spn_pause_before.setFixedWidth(70)
        self.spn_pause_before.setToolTip(
            "Wait before each click so you can see where it will land")
        row_btns.addWidget(self.spn_pause_before)

        row_btns.addWidget(QLabel("Pause after (s):"))
        self.spn_pause_after = QDoubleSpinBox()
        self.spn_pause_after.setRange(0.0, 60.0)
        self.spn_pause_after.setSingleStep(0.5)
        self.spn_pause_after.setDecimals(1)
        self.spn_pause_after.setValue(1.0)
        self.spn_pause_after.setFixedWidth(70)
        self.spn_pause_after.setToolTip(
            "Wait after each click so you can observe the result")
        row_btns.addWidget(self.spn_pause_after)

        self.btn_run = QPushButton("▶ Run")
        self.btn_run.setStyleSheet(
            "QPushButton { background-color:#10b981; color:white; border:none;"
            " padding:6px 20px; border-radius:4px; font-weight:bold; }"
            "QPushButton:disabled { background-color:#6b7280; }")
        self.btn_run.setToolTip("Replay the whole sequence with PyAutoGUI")
        self.btn_run.setEnabled(_HAS_PYAUTOGUI)
        self.btn_run.clicked.connect(self._run_sequence)
        row_btns.addWidget(self.btn_run)
        layout.addLayout(row_btns)

        hint = QLabel("Pick points, rename their Description, then Run — "
                      "or select a row and press OK to use it.")
        hint.setStyleSheet("font-size: 11px;")
        layout.addWidget(hint)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.YesToAll
        )
        self.buttons.accepted.connect(self._on_accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    # ── Picking lifecycle ──
    @pyqtSlot()
    def _start_picking(self):
        if not _HAS_PYNPUT or self.listener_thread is not None:
            return
        self.is_running_macro = False
        self.picker_toolbar.set_stop_label("Done")
        # Stage: next default name is current row count + 1
        self.picker_toolbar.begin_picking(lambda: self.table.rowCount() + 1)
        self.hide()
        self.parent().window().hide()
        self.picker_toolbar.show()
        self._center_hud()

        self.listener_thread = QThread(self)
        self.listener_worker = MouseListenerWorker()
        self.listener_worker.moveToThread(self.listener_thread)

        self.listener_thread.started.connect(self.listener_worker.start_listening)
        self.listener_worker.click_captured.connect(self._on_click_captured)
        self.listener_worker.stopped.connect(self.listener_thread.quit)

        self.listener_thread.start()

    @pyqtSlot(int, int)
    def _on_click_captured(self, x, y):
        # Ignore clicks that land on the HUD itself (so the user can drag /
        # interact with it without registering a spurious point).
        if self.picker_toolbar.frameGeometry().contains(QPoint(x, y)):
            return
        # Stage the point in the HUD. Commit of the *previous* pending point
        # (if any) happens inside capture_point -> point_committed -> _append_row.
        self.picker_toolbar.capture_point(x, y)

    @pyqtSlot()
    def _stop_picking(self):
        # Done: commit the last staged point before tearing down.
        self.picker_toolbar.finish_picking()
        self._teardown_listener()
        self.picker_toolbar.hide()
        if self.table.rowCount() > 0:
            self.table.selectRow(self.table.rowCount() - 1)
        self.parent().window().show()
        self.parent().window().raise_()
        self.parent().window().activateWindow()
        self.show()
        self.raise_()
        self.activateWindow()

    def _teardown_listener(self):
        """Idempotent, safe listener-thread shutdown."""
        worker = self.listener_worker
        thread = self.listener_thread
        self.listener_worker = None
        self.listener_thread = None

        if thread is None:
            return
        try:
            if worker is not None:
                worker.stop_listening()
            if thread.isRunning():
                thread.quit()
                if not thread.wait(2000):
                    thread.terminate()
                    thread.wait()
        except RuntimeError:
            pass
        finally:
            if worker is not None:
                worker.deleteLater()
            thread.deleteLater()

    # ── Run lifecycle (PyAutoGUI) ──
    @pyqtSlot()
    def _run_sequence(self):
        if not _HAS_PYAUTOGUI or self.runner_thread is not None:
            return
        steps = self.all_steps()
        if not steps:
            self.picker_toolbar.display_run_status("No points to run.")
            return

        self.is_running_macro = True
        self._set_controls_enabled(False)
        self.picker_toolbar.set_stop_label("Stop")
        self.hide()
        self.parent().window().hide()
        self.picker_toolbar.display_run_status("Starting…")
        self.picker_toolbar.show()
        self._center_hud()

        self.runner_thread = QThread(self)
        self.runner_worker = ClickRunnerWorker(
            steps,
            pause_before=self.spn_pause_before.value(),
            pause_after=self.spn_pause_after.value(),
        )
        self.runner_worker.moveToThread(self.runner_thread)

        self.runner_thread.started.connect(self.runner_worker.run_clicks)
        self.runner_worker.current_step_update.connect(
            self.picker_toolbar.display_hud_status)
        self.runner_worker.timeout_update.connect(
            self.picker_toolbar.display_hud_timeout)
        self.runner_worker.finished.connect(self._on_run_finished)

        self.runner_thread.start()

    @pyqtSlot()
    def _on_run_finished(self):
        self._teardown_runner()
        self.is_running_macro = False
        self.picker_toolbar.hide()
        self._set_controls_enabled(True)
        self.parent().window().show()
        self.parent().window().raise_()
        self.parent().window().activateWindow()
        self.show()
        self.raise_()
        self.activateWindow()

    def _teardown_runner(self):
        worker = self.runner_worker
        thread = self.runner_thread
        self.runner_worker = None
        self.runner_thread = None

        if thread is None:
            return
        try:
            if worker is not None:
                worker.stop()
            if thread.isRunning():
                thread.quit()
                if not thread.wait(3000):
                    thread.terminate()
                    thread.wait()
        except RuntimeError:
            pass
        finally:
            if worker is not None:
                worker.deleteLater()
            thread.deleteLater()

    # ── Stop button routing (Done while picking / Stop while running) ──
    @pyqtSlot()
    def _handle_hud_stop(self):
        if self.is_running_macro:
            if self.runner_worker:
                self.runner_worker.stop()   # loop ends → _on_run_finished
        else:
            self._stop_picking()

    def _set_controls_enabled(self, enabled):
        self.btn_pick.setEnabled(enabled and _HAS_PYNPUT)
        self.btn_remove.setEnabled(enabled)
        self.btn_run.setEnabled(enabled and _HAS_PYAUTOGUI)
        self.spn_pause_before.setEnabled(enabled)
        self.spn_pause_after.setEnabled(enabled)
        self.table.setEnabled(enabled)
        self.buttons.setEnabled(enabled)

    # ── Table helpers ──
    @pyqtSlot(str, int, int)
    def _append_row(self, desc, x, y):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(desc))

        ix = QTableWidgetItem(str(x))
        ix.setFlags(ix.flags() ^ Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, 1, ix)

        iy = QTableWidgetItem(str(y))
        iy.setFlags(iy.flags() ^ Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, 2, iy)

        self.table.selectRow(row)
        self.table.scrollToBottom()

    def _remove_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()},
                      reverse=True)
        for r in rows:
            self.table.removeRow(r)

    def _center_hud(self):
        screen = QApplication.primaryScreen().geometry()
        geo = self.picker_toolbar.frameGeometry()
        self.picker_toolbar.move(
            (screen.width() - geo.width()) // 2,
            (screen.height() - geo.height()) // 2,
        )

    # ── Accept / cleanup ──
    def _on_accept(self):
        self._finalize()
        if self.table.rowCount() == 0:
            super().reject()
            return
        super().accept()

    def reject(self):
        self._finalize()
        super().reject()

    def _finalize(self):
        """One-shot full cleanup (idempotent)."""
        if getattr(self, "_finalized", False):
            return
        self._finalized = True
        # Commit any still-pending point so it isn't lost on close.
        self.picker_toolbar.finish_picking()
        self._teardown_listener()
        self._teardown_runner()
        self.picker_toolbar.close()

    def closeEvent(self, event):
        self._finalize()
        super().closeEvent(event)
