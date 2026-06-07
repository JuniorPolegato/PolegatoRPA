import sys
import os
import csv

import pyautogui
from openpyxl import load_workbook

from PyQt6.QtCore import Qt, QThread
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QPushButton, QFileDialog, QTableWidget, QTableWidgetItem,
    QDoubleSpinBox, QLabel, QTextEdit, QMessageBox,
)

from .about_tab import AboutTab
from .actions_tab import ActionsTab
from .framed_window import FramelessWindow
from .sequence_runner import SequenceRunnerWorker, RunHud


# PyAutoGUI safety
pyautogui.FAILSAFE = True   # slam mouse to top-left corner to abort
pyautogui.PAUSE = 0.0       # we manage pauses manually

_IS_WINDOWS = sys.platform.startswith("win")


# -----------------------------------------------------------------------------
# Lightweight tabular data holder (replaces pandas)
# -----------------------------------------------------------------------------
class DataTable:
    """Minimal table: headers + list of rows (each row is a list of str)."""

    def __init__(self):
        self.headers = []
        self.rows = []

    @property
    def ncols(self):
        return len(self.headers)

    @property
    def nrows(self):
        return len(self.rows)

    def load_csv(self, path):
        for enc in ("utf-8-sig", "latin-1"):
            try:
                with open(path, newline="", encoding=enc) as f:
                    sample = f.read(4096)
                    f.seek(0)
                    try:
                        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
                    except csv.Error:
                        dialect = csv.excel
                    reader = csv.reader(f, dialect)
                    data = list(reader)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise RuntimeError("Could not decode the CSV file.")

        if not data:
            raise RuntimeError("Empty CSV file.")
        self.headers = [str(h) for h in data[0]]
        self.rows = [[("" if c is None else str(c)) for c in r] for r in data[1:]]

    def load_xlsx(self, path):
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header = next(rows_iter)
        except StopIteration:
            wb.close()
            raise RuntimeError("Empty worksheet.")
        self.headers = [("" if h is None else str(h)) for h in header]
        self.rows = []
        for r in rows_iter:
            if r is None or all(c is None for c in r):
                continue
            self.rows.append([("" if c is None else str(c)) for c in r])
        wb.close()

    def value(self, row_idx, col_idx):
        row = self.rows[row_idx]
        if col_idx < len(row):
            return row[col_idx]
        return ""


# -----------------------------------------------------------------------------
# Main window
# -----------------------------------------------------------------------------
class MainWindow(FramelessWindow):
    def __init__(self):
        super().__init__()
        self.resize(900, 650)

        self.data = DataTable()
        self.data_loaded = False
        self.thread = None
        self.worker = None
        self.run_hud = None

        self._build_ui()

    def _build_ui(self):
        self.tabs = QTabWidget()
        self.tabs.addTab(AboutTab(), "About")          # ← NEW: first tab
        self.tabs.addTab(self._build_data_tab(), "Data")
        self.actions_tab = ActionsTab()
        self.tabs.addTab(self.actions_tab, "Actions")
        self.tabs.addTab(self._build_run_tab(), "Run")

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(4)
        body_layout.addWidget(self.tabs)
        self.setCentralWidget(body)

    # ---- Data tab ----
    def _build_data_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        btn = QPushButton("Load .xlsx / .csv")
        btn.clicked.connect(self.load_file)
        layout.addWidget(btn)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        self.data_info = QLabel("No file loaded.")
        layout.addWidget(self.data_info)
        return w

    # ---- Run tab ----
    def _build_run_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        cfg = QHBoxLayout()
        cfg.addWidget(QLabel("Start delay (s):"))
        self.spn_start = QDoubleSpinBox(); self.spn_start.setRange(0, 30)
        self.spn_start.setValue(3)
        cfg.addWidget(self.spn_start); cfg.addStretch()
        layout.addLayout(cfg)

        btns = QHBoxLayout()
        self.btn_run = QPushButton("▶ RUN")
        self.btn_stop = QPushButton("⏹ STOP")
        self.btn_stop.setEnabled(False)
        self.btn_run.clicked.connect(self.start_run)
        self.btn_stop.clicked.connect(self.stop_run)
        btns.addWidget(self.btn_run); btns.addWidget(self.btn_stop)
        layout.addLayout(btns)

        self.lbl_progress = QLabel("Idle.")
        layout.addWidget(self.lbl_progress)
        self.log_box = QTextEdit(); self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box)
        layout.addWidget(QLabel(
            "⚠ Failsafe: slam the mouse to the TOP-LEFT corner to abort."))
        platform_name = "Windows" if _IS_WINDOWS else "Linux/X11"
        layout.addWidget(QLabel(
            f"Platform: {platform_name} | Typing via clipboard (accent-safe)."))
        return w

    # ---- Data handling ----
    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open data file", "", "Data (*.xlsx *.csv)")
        if not path:
            return
        try:
            self.data = DataTable()
            if path.lower().endswith(".csv"):
                self.data.load_csv(path)
            else:
                self.data.load_xlsx(path)
            self.data_loaded = True
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not read file:\n{e}")
            return
        self._populate_table()
        self.data_info.setText(
            f"Loaded: {os.path.basename(path)} | "
            f"{self.data.nrows} rows, {self.data.ncols} columns")

    def _populate_table(self):
        self.table.clear()
        self.table.setRowCount(self.data.nrows)
        self.table.setColumnCount(self.data.ncols)
        headers = [f"[{i}] {h}" for i, h in enumerate(self.data.headers)]
        self.table.setHorizontalHeaderLabels(headers)
        for r in range(self.data.nrows):
            for c in range(self.data.ncols):
                self.table.setItem(r, c, QTableWidgetItem(self.data.value(r, c)))

    # ---- Run ----
    def start_run(self):
        actions = self.actions_tab.actions()
        if not actions:
            QMessageBox.warning(self, "No actions", "Add at least one action.")
            return
        if not self.data_loaded and any(
                a.get("type") == "Type column value" for a in actions):
            QMessageBox.warning(self, "No data",
                                "This sequence uses column values. Load a data file.")
            return

        self.log_box.clear()
        self.btn_run.setEnabled(False)
        self.btn_stop.setEnabled(True)

        # ── HUD overlay (hide main window so it isn't clicked by the macro) ──
        self.run_hud = RunHud()
        self.run_hud.stop_clicked.connect(self.stop_run)
        self.run_hud.set_step("Starting…", "")
        self.hide()
        self.run_hud.show()
        self.run_hud.center_on_screen()

        # ── Worker thread ──
        self.thread = QThread()
        self.worker = SequenceRunnerWorker(actions, self.data, self.spn_start.value())
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.run)
        self.worker.log.connect(self._append_log)
        self.worker.progress.connect(self._on_progress)
        self.worker.progress.connect(self.run_hud.set_progress)
        self.worker.hud_step.connect(self.run_hud.set_step)
        self.worker.hud_countdown.connect(self.run_hud.set_countdown)
        self.worker.hud_avoid.connect(self.run_hud.avoid_point)
        self.worker.set_clipboard.connect(self._set_clipboard)
        self.worker.finished.connect(self._on_finished)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def stop_run(self):
        if self.worker:
            self.worker.stop()
        self.btn_stop.setEnabled(False)

    def _set_clipboard(self, text):
        """Runs on the GUI thread (Qt clipboard is happiest here)."""
        QApplication.clipboard().setText(text)

    def _append_log(self, msg):
        self.log_box.append(msg)
        self.log_box.ensureCursorVisible()

    def _on_progress(self, cur, total):
        self.lbl_progress.setText(f"Processing row {cur} of {total}")

    def _on_finished(self):
        if self.run_hud is not None:
            self.run_hud.close()
            self.run_hud = None
        self.show()
        self.raise_()
        self.activateWindow()
        self.btn_run.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.lbl_progress.setText("Done / Idle.")
