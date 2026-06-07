"""Compact action-entry row with type-dependent fields."""

from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QComboBox, QDoubleSpinBox, QDialog,
    QPushButton, QLineEdit, QStackedWidget, QSpinBox, QVBoxLayout,
    QMessageBox, QDialogButtonBox,
)
from PyQt6.QtCore import Qt, pyqtSignal, QLocale
from PyQt6.QtGui import QKeyEvent

from .locale_format import LocaleFormatDialog
from .click_picker_dialog import ClickPickerDialog
from ..theme.catppuccin import Mocha


_TEXT_TYPES   = {"Type text"}
_KEY_TYPES    = {"Press key", "Hotkey (combo)"}
_IMAGE_TYPES  = {"Click image", "Double-click image",
                 "Right-click image", "Move to image", "Wait for image"}
_COORD_TYPES  = {"Click coord", "Double-click coord",
                 "Right-click coord", "Move to coord"}
_COLUMN_TYPES = {"Type column value"}
_MARK_TYPES   = {"Mark", "Go to Mark"}
_SCROLL_TYPES = {"Scroll to begin", "Scroll to end"}

# Order matters for the combo, so use a list (sets are unordered!)
ACTION_TYPES = [
    "Click image", "Double-click image", "Right-click image", "Move to image",
    "Wait for image",
    "Click coord", "Double-click coord", "Right-click coord", "Move to coord",
    "Type text", "Press key", "Hotkey (combo)", "Type column value",
    "Mark", "Go to Mark", "Scroll to begin", "Scroll to end",
]

FORMAT_TYPES = ["Text", "Number", "Currency", "Custom", "Date", "Time", "Date & Time"]


class MarkComboBox(QComboBox):
    """A combo that refreshes its mark list every time it's opened."""

    refresh_requested = pyqtSignal()

    def showPopup(self):
        self.refresh_requested.emit()
        super().showPopup()


class CustomFloatLineEdit(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("0.00")
        self.setFixedWidth(70)

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        text = event.text()
        current = self.text()
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete, Qt.Key.Key_Left,
                   Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter,
                   Qt.Key.Key_Tab):
            super().keyPressEvent(event)
            return
        if text == "-":
            pos = self.cursorPosition()
            if current.startswith("-"):
                self.setText(current[1:])
                self.setCursorPosition(max(0, pos - 1))
            else:
                self.setText("-" + current)
                self.setCursorPosition(pos + 1)
            return
        if text in (".", ","):
            if "." in current:
                return
            mod = QKeyEvent(event.type(), Qt.Key.Key_Period,
                            event.modifiers(), ".")
            super().keyPressEvent(mod)
            return
        if text.isdigit():
            super().keyPressEvent(event)
            return
        event.ignore()

    def value(self) -> float:
        s = self.text().strip()
        if not s or s == "-":
            return 0.0
        try:
            return float(s)
        except ValueError:
            return 0.0


class ActionForm(QWidget):
    add_requested = pyqtSignal(str, float, dict)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setStyleSheet(f"""
            QPushButton {{
                border-radius: 4px;
                padding: 5px;
                margin: 0px;
            }}
        """)

        self._actions_provider = None

        block = QVBoxLayout(self)
        block.setContentsMargins(0, 0, 0, 0)
        block.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(8)

        row1.addWidget(QLabel("Type:"))
        self.cmb_type = QComboBox()
        self.cmb_type.addItems(ACTION_TYPES)
        self.cmb_type.setMinimumWidth(160)
        self.cmb_type.currentTextChanged.connect(self._on_type_changed)
        row1.addWidget(self.cmb_type)

        row1.addStretch()

        row1.addWidget(QLabel("Wait after (s):"))
        self.spn_wait = QDoubleSpinBox()
        self.spn_wait.setRange(0.0, 600.0)
        self.spn_wait.setSingleStep(0.25)
        self.spn_wait.setValue(1.0)
        self.spn_wait.setDecimals(2)
        self.spn_wait.setFixedWidth(90)
        row1.addWidget(self.spn_wait)

        row1.addStretch()

        self.btn_add = QPushButton("➕ Add action")
        self.btn_add.setObjectName("accent")
        self.btn_add.clicked.connect(self._emit_add)
        row1.addWidget(self.btn_add)

        block.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(8)

        self.lbl_extra = QLabel("Value:")
        row2.addWidget(self.lbl_extra)

        # Stacked dynamic field: empty / text / key / column+format / image
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(280)

        self._page_empty = QWidget()                        # index 0

        self.txt_value = QLineEdit()                        # index 1

        self.txt_key = QLineEdit()                          # index 2
        self.txt_key.setPlaceholderText("enter, tab, ctrl+c …")

        col_page = QWidget()                                # index 3
        col_lay = QHBoxLayout(col_page)
        col_lay.setContentsMargins(0, 0, 0, 0)
        col_lay.addWidget(QLabel("Col #:"))
        self.spn_column = QSpinBox()
        self.spn_column.setRange(0, 999)
        col_lay.addWidget(self.spn_column)

        col_lay.addWidget(QLabel("Op:"))
        self.cmb_operation = QComboBox()
        self.cmb_operation.addItems(("(none)", "x", "÷", "+", "-"))
        col_lay.addWidget(self.cmb_operation)
        self.operation_value = CustomFloatLineEdit()
        col_lay.addWidget(self.operation_value)

        col_lay.addWidget(QLabel("Format:"))
        self.btn_fmt_help = QPushButton("…")
        self.btn_fmt_help.setFixedWidth(28)
        self.btn_fmt_help.setToolTip("Open format & mask picker")
        self.btn_fmt_help.clicked.connect(self._show_mask_help)
        col_lay.addWidget(self.btn_fmt_help)
        self.cmb_format = QComboBox()
        self.cmb_format.addItems(FORMAT_TYPES)
        self.cmb_format.currentTextChanged.connect(self._on_format_changed)
        col_lay.addWidget(self.cmb_format)

        self.format_mask = QLineEdit()
        self.format_mask.setPlaceholderText("#,##0.00")
        col_lay.addWidget(self.format_mask)

        # ── Image options page (index 4) ──
        img_page = QWidget()
        img_lay = QHBoxLayout(img_page)
        img_lay.setContentsMargins(0, 0, 0, 0)
        img_lay.setSpacing(6)

        self.txt_image_desc = QLineEdit()
        self.txt_image_desc.setPlaceholderText("description (e.g. Login button)")
        img_lay.addWidget(self.txt_image_desc, stretch=1)

        img_lay.addWidget(QLabel("Try for (s):"))
        self.spn_timeout = QDoubleSpinBox()
        self.spn_timeout.setRange(0.0, 600.0)
        self.spn_timeout.setSingleStep(0.5)
        self.spn_timeout.setValue(5.0)
        self.spn_timeout.setDecimals(1)
        self.spn_timeout.setFixedWidth(70)
        img_lay.addWidget(self.spn_timeout)

        img_lay.addWidget(QLabel("On timeout:"))
        self.cmb_on_timeout = QComboBox()
        self.cmb_on_timeout.addItems(("stop", "jump"))
        self.cmb_on_timeout.currentTextChanged.connect(self._on_timeout_mode_changed)
        img_lay.addWidget(self.cmb_on_timeout)

        self.lbl_jump_mark = QLabel("→")
        img_lay.addWidget(self.lbl_jump_mark)
        self.cmb_timeout_mark = MarkComboBox()
        self.cmb_timeout_mark.setMinimumWidth(120)
        self.cmb_timeout_mark.refresh_requested.connect(self._refresh_marks)
        img_lay.addWidget(self.cmb_timeout_mark)

        # ── Coord options page (index 5) ──
        coord_page = QWidget()
        coord_lay = QHBoxLayout(coord_page)
        coord_lay.setContentsMargins(0, 0, 0, 0)
        coord_lay.setSpacing(6)

        self.txt_coord_desc = QLineEdit()
        self.txt_coord_desc.setPlaceholderText("description (e.g. Submit area)")
        coord_lay.addWidget(self.txt_coord_desc, stretch=1)

        self.btn_coord_pick = QPushButton("🎯")
        self.btn_coord_pick.setFixedWidth(34)
        self.btn_coord_pick.setToolTip("Pick a point on screen")
        self.btn_coord_pick.clicked.connect(self._show_click_picker)
        coord_lay.addWidget(self.btn_coord_pick)

        coord_lay.addWidget(QLabel("X:"))
        self.spn_coord_x = QSpinBox()
        self.spn_coord_x.setRange(0, 99999)
        self.spn_coord_x.setFixedWidth(80)
        coord_lay.addWidget(self.spn_coord_x)

        coord_lay.addWidget(QLabel("Y:"))
        self.spn_coord_y = QSpinBox()
        self.spn_coord_y.setRange(0, 99999)
        self.spn_coord_y.setFixedWidth(80)
        coord_lay.addWidget(self.spn_coord_y)

        self.stack.addWidget(self._page_empty)              # 0
        self.stack.addWidget(self.txt_value)                # 1
        self.stack.addWidget(self.txt_key)                  # 2
        self.stack.addWidget(col_page)                      # 3
        self.stack.addWidget(img_page)                      # 4
        self.stack.addWidget(coord_page)                    # 5
        row2.addWidget(self.stack)

        block.addLayout(row2)

        self._on_type_changed(self.cmb_type.currentText())
        self._on_format_changed(self.cmb_format.currentText())
        self._on_timeout_mode_changed(self.cmb_on_timeout.currentText())

        self._click_picker_dlg = None

    def set_actions_provider(self, provider):
        """Object exposing .actions() -> list[dict] (the ActionGrid)."""
        self._actions_provider = provider

    # ── Suggest a default mask per format (uses system locale) ──
    def _on_format_changed(self, fmt: str):
        loc = QLocale()
        if fmt == "Number":
            self.format_mask.setText("#,##0.00")
        elif fmt == "Currency":
            self.format_mask.setText("¤ #,##0.00")
        elif fmt == "Custom":
            self.format_mask.setText("#,##0.00 <%>")
        elif fmt == "Date":
            self.format_mask.setText(loc.dateFormat(QLocale.FormatType.ShortFormat))
        elif fmt == "Time":
            self.format_mask.setText(loc.timeFormat(QLocale.FormatType.ShortFormat))
        elif fmt == "Date & Time":
            self.format_mask.setText(
                f"{loc.dateFormat(QLocale.FormatType.ShortFormat)} "
                f"{loc.timeFormat(QLocale.FormatType.ShortFormat)}")

    def _show_mask_help(self):
        """Open the locale explorer as a picker and apply the chosen format/mask."""
        dlg = LocaleFormatDialog(
            self,
            initial_format=self.cmb_format.currentText(),
            initial_mask=self.format_mask.text(),
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            fmt, mask = dlg.result_values()
            idx = self.cmb_format.findText(fmt)
            if idx >= 0:
                # block the signal so it doesn't overwrite the chosen mask
                self.cmb_format.blockSignals(True)
                self.cmb_format.setCurrentIndex(idx)
                self.cmb_format.blockSignals(False)
            self.format_mask.setText(mask)

    def _show_click_picker(self):
        """Open the global screen-click picker and apply the chosen point."""
        initial_xy = (self.spn_coord_x.value(), self.spn_coord_y.value())
        if not self._click_picker_dlg:
            self._click_picker_dlg = ClickPickerDialog(
                self,
                initial_desc=self.txt_coord_desc.text().strip(),
                initial_xy=initial_xy if initial_xy != (0, 0) else None,
            )
            self._click_picker_dlg.buttons.clicked.connect(self._on_picker_finished)
            self._click_picker_dlg.setModal(True)

        self._click_picker_dlg.show()

    def _on_picker_finished(self, button):
        standard_button = self._click_picker_dlg.buttons.standardButton(button)
        if standard_button != QDialogButtonBox.StandardButton.Cancel:
            table = self._click_picker_dlg.table

            if standard_button == QDialogButtonBox.StandardButton.Ok:
                selected_ranges = table.selectedRanges()
                if not selected_ranges:
                    return
                rows = []
                for selection_range in selected_ranges:
                    rows += list(range(selection_range.topRow(), selection_range.bottomRow() + 1))

            else:  # QDialogButtonBox.StandardButton.YesToAll
                rows = list(range(table.rowCount()))

            for row in sorted(rows):
                item_desc = table.item(row, 0)
                item_x = table.item(row, 1)
                item_y = table.item(row, 2)

                self.txt_coord_desc.setText(item_desc.text())
                self.spn_coord_x.setValue(int(item_x.text()))
                self.spn_coord_y.setValue(int(item_y.text()))
                self._emit_add()

    # ── Show / hide the jump-mark combo ──
    def _on_timeout_mode_changed(self, mode: str):
        jump = (mode == "jump")
        self.lbl_jump_mark.setVisible(jump)
        self.cmb_timeout_mark.setVisible(jump)

    # ── Refresh the available marks from the current sequence ──
    def _refresh_marks(self):
        current = self.cmb_timeout_mark.currentText()
        self.cmb_timeout_mark.clear()

        marks = ["Loop start"]
        provider = self._actions_provider
        if provider is not None and hasattr(provider, "actions"):
            try:
                for a in provider.actions():
                    if a.get("type") == "Mark":
                        name = a.get("value", "")
                        if name and name not in marks:
                            marks.append(name)
            except Exception:
                pass

        self.cmb_timeout_mark.addItems(marks)
        idx = self.cmb_timeout_mark.findText(current)
        if idx >= 0:
            self.cmb_timeout_mark.setCurrentIndex(idx)

    def _on_type_changed(self, atype: str):
        if atype in _TEXT_TYPES:
            self.txt_value.setPlaceholderText("text to type")
            self.lbl_extra.setText("Text:")
            self.lbl_extra.setVisible(True)
            self.stack.setVisible(True)
            self.stack.setCurrentIndex(1)
        elif atype in _MARK_TYPES:
            self.txt_value.setPlaceholderText("mark name")
            self.lbl_extra.setText("Mark:")
            self.lbl_extra.setVisible(True)
            self.stack.setVisible(True)
            self.stack.setCurrentIndex(1)
        elif atype in _KEY_TYPES:
            self.lbl_extra.setText("Key:")
            self.lbl_extra.setVisible(True)
            self.stack.setVisible(True)
            self.stack.setCurrentIndex(2)
        elif atype in _COLUMN_TYPES:
            self.lbl_extra.setText("Column:")
            self.lbl_extra.setVisible(True)
            self.stack.setVisible(True)
            self.stack.setCurrentIndex(3)
        elif atype in _IMAGE_TYPES:
            self.lbl_extra.setText("Image:")
            self.lbl_extra.setVisible(True)
            self.stack.setVisible(True)
            self.stack.setCurrentIndex(4)
        elif atype in _COORD_TYPES:
            self.lbl_extra.setText("Coord:")
            self.lbl_extra.setVisible(True)
            self.stack.setVisible(True)
            self.stack.setCurrentIndex(5)
            self._seed_coord_defaults()
        else:
            # scroll / others
            self.lbl_extra.setVisible(False)
            self.stack.setVisible(False)
            self.stack.setCurrentIndex(0)

    def _emit_add(self):
        atype = self.cmb_type.currentText()
        extra: dict = {}
        if atype in _TEXT_TYPES or atype in _MARK_TYPES:
            extra = {"text": self.txt_value.text()}
        elif atype in _KEY_TYPES:
            extra = {"key": self.txt_key.text()}
        elif atype in _COLUMN_TYPES:
            extra = {
                "column":   self.spn_column.value(),
                "operator": self.cmb_operation.currentText(),
                "operand":  self.operation_value.value(),
                "format":   self.cmb_format.currentText(),
                "mask":     self.format_mask.text(),
            }
        elif atype in _COORD_TYPES:
            extra = {
                "description": self.txt_coord_desc.text().strip(),
                "x": self.spn_coord_x.value(),
                "y": self.spn_coord_y.value(),
            }
        elif atype in _IMAGE_TYPES:
            on_timeout = self.cmb_on_timeout.currentText()
            extra = {
                "description": self.txt_image_desc.text().strip(),
                "timeout":     self.spn_timeout.value(),
                "on_timeout":  on_timeout,
                "on_timeout_mark": (
                    self.cmb_timeout_mark.currentText()
                    if on_timeout == "jump" else ""
                ),
            }
        self.add_requested.emit(atype, self.spn_wait.value(), extra)

    def _seed_coord_defaults(self):
        """Default X/Y to the picked image-area point, if the tab provides one."""
        parent = self.parent()
        if parent is None or not hasattr(parent, "picked_xy"):
            return
        xy = parent.picked_xy()
        if xy is not None:
            self.spn_coord_x.setValue(int(xy[0]))
            self.spn_coord_y.setValue(int(xy[1]))

    def set_coord_xy(self, x: int, y: int):
        """Called by the tab when the user clicks a point on the capture view."""
        self.spn_coord_x.setValue(int(x))
        self.spn_coord_y.setValue(int(y))

    def current_type(self) -> str:
        return self.cmb_type.currentText()
