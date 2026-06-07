"""Locale-aware value formatter + an interactive format/mask picker dialog.

This single module replaces qlocale_format.py and embeds the
test_locale_2 explorer UI as a reusable QDialog.

Public API:
    format_value(raw, fmt_type, mask, locale=None) -> str
    LocaleFormatDialog(parent, initial_format, initial_mask) -> .result_values()
"""

from PyQt6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel,
    QTableWidget, QTableWidgetItem, QLineEdit, QCheckBox, QHeaderView,
    QDialogButtonBox,
)
from PyQt6.QtCore import QLocale, QDate, QTime, QDateTime, Qt


# ─────────────────────────────────────────────────────────────
#  Shared parsing helpers (identical to the explorer logic)
# ─────────────────────────────────────────────────────────────

def _parse_numeric_pattern(mask: str):
    if not mask:
        return True, 2
    use_grouping = "," in mask
    if "." in mask:
        decimals = sum(1 for c in mask.split(".")[-1] if c in "#0")
    else:
        decimals = 0
    return use_grouping, decimals


def _apply_custom_mask(input_value, mask: str) -> str:
    input_digits = "".join(c for c in str(input_value) if c.isdigit())
    tokens = []
    i = 0
    while i < len(mask):
        if mask[i] == "<":
            end = mask.find(">", i)
            if end != -1:
                tokens.append(("LITERAL", mask[i + 1:end]))
                i = end + 1
                continue
        if mask[i] in "0#":
            tokens.append(("DIGIT", mask[i]))
        else:
            tokens.append(("SYMBOL", mask[i]))
        i += 1

    tokens.reverse()
    digits = list(input_digits)
    out = []
    for ttype, tval in tokens:
        if ttype in ("LITERAL", "SYMBOL"):
            out.append(tval)
        elif ttype == "DIGIT":
            if digits:
                out.append(digits.pop())
            elif tval == "0":
                out.append("0")
    out.reverse()
    return "".join(out)


def _split_affixes(mask: str):
    """Split a currency mask into (prefix, numeric_core, suffix).

    The numeric core is the contiguous run of 0 # , . characters.
    Everything before it is the prefix, everything after is the suffix.
    <...> literals and any other chars become part of prefix/suffix.
    Example:  '¤ #,##0.00 <%>'  ->  ('¤ ', '#,##0.00', ' <%>')
    """
    if not mask:
        return "", "#,##0.00", ""

    # locate the numeric core (first to last char that belongs to a number pattern)
    num_chars = set("0#,.")
    start = next((i for i, c in enumerate(mask) if c in num_chars), None)
    if start is None:
        # no numeric part at all → treat whole mask as prefix
        return mask, "#,##0.00", ""
    end = max(i for i, c in enumerate(mask) if c in num_chars)

    prefix = mask[:start]
    core = mask[start:end + 1]
    suffix = mask[end + 1:]

    # unwrap <literal> markers in the affixes
    prefix = prefix.replace("<", "").replace(">", "")
    suffix = suffix.replace("<", "").replace(">", "")
    return prefix, core, suffix


def _to_float(raw):
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().replace(" ", "")
    if "," in s and "." in s:               # 1.234,56 → 1234.56
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _to_qdatetime(raw):
    if isinstance(raw, QDateTime):
        return raw
    s = str(raw).strip()
    for fmt in ("yyyy-MM-dd HH:mm:ss", "yyyy-MM-dd",
                "dd/MM/yyyy HH:mm", "dd/MM/yyyy"):
        dt = QDateTime.fromString(s, fmt)
        if dt.isValid():
            return dt
    iso = QDateTime.fromString(s, "yyyy-MM-ddTHH:mm:ss")
    return iso if iso.isValid() else None


# ─────────────────────────────────────────────────────────────
#  Public formatter (same signature your worker already uses)
# ─────────────────────────────────────────────────────────────

def format_value(raw, fmt_type: str, mask: str,
                 locale: QLocale | None = None) -> str:
    """fmt_type in: Number, Currency, Custom, Date, Time, Date & Time."""
    if raw is None or raw == "":
        return ""
    loc = locale or QLocale()

    if fmt_type == "Number":
        f = _to_float(raw)
        if f is None:
            return str(raw)
        use_g, decs = _parse_numeric_pattern(mask or "#,##0.00")
        loc.setNumberOptions(
            QLocale.NumberOption.DefaultNumberOptions if use_g
            else QLocale.NumberOption.OmitGroupSeparator)
        return loc.toString(f, "f", decs)

    if fmt_type == "Currency":
        f = _to_float(raw)
        if f is None:
            return str(raw)

        prefix, core, suffix = _split_affixes(mask or "¤ #,##0.00")

        # Resolve the currency symbol placeholder in the affixes
        symbol = loc.currencySymbol().strip()
        prefix = prefix.replace("¤", symbol)
        suffix = suffix.replace("¤", symbol)

        # Format the NUMBER exactly like the Number type (locale-aware)
        use_g, decs = _parse_numeric_pattern(core)
        loc.setNumberOptions(
            QLocale.NumberOption.DefaultNumberOptions if use_g
            else QLocale.NumberOption.OmitGroupSeparator)
        number = loc.toString(f, "f", decs)

        return f"{prefix}{number}{suffix}"

    if fmt_type == "Custom":
        return _apply_custom_mask(raw, mask or "")

    if fmt_type == "Date":
        dt = _to_qdatetime(raw)
        return loc.toString(dt.date(), mask) if dt else str(raw)

    if fmt_type == "Time":
        dt = _to_qdatetime(raw)
        return loc.toString(dt.time(), mask) if dt else str(raw)

    if fmt_type == "Date & Time":
        dt = _to_qdatetime(raw)
        return loc.toString(dt, mask) if dt else str(raw)

    return str(raw)


# ─────────────────────────────────────────────────────────────
#  Interactive picker dialog (the test_locale_2 explorer)
# ─────────────────────────────────────────────────────────────

# Maps the explorer's row labels → the format names used by ActionForm.
_ROW_TO_FORMAT = {
    "Number":          "Number",
    "Currency/Symbol": "Currency",
    "Custom":          "Custom",
    "Date":            "Date",
    "Time":            "Time",
    "DateTime":        "Date & Time",
}
_FORMAT_TO_ROW = {v: k for k, v in _ROW_TO_FORMAT.items()}


class LocaleFormatDialog(QDialog):
    """Pick a format line + tune its mask, then press OK.

    Use:
        dlg = LocaleFormatDialog(self, initial_format, initial_mask)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            fmt, mask = dlg.result_values()
    """

    ROW_KEYS = ["Number", "Currency/Symbol", "Custom", "Date", "Time", "DateTime"]

    def __init__(self, parent=None, initial_format="Number", initial_mask=""):
        super().__init__(parent)
        self.setWindowTitle("Select format & mask")
        self.setModal(True)
        self.resize(950, 620)

        self._updating_masks = False
        self.iso_time = QDateTime.currentDateTime().toString(Qt.DateFormat.ISODate)

        main_layout = QVBoxLayout(self)

        # ── Locale picker ──
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Select Locale:"))
        self.locale_combo = QComboBox()
        top_bar.addWidget(self.locale_combo, stretch=1)
        main_layout.addLayout(top_bar)

        self.iso_lbl = QLabel(f"<b>System ISO (with TZ):</b> {self.iso_time}")
        main_layout.addWidget(self.iso_lbl)

        # ── Table ──
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(
            ["Format Type", "Live Example", "Format Editor (Mask)", "Use this"])
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self.table.setRowCount(len(self.ROW_KEYS))
        main_layout.addWidget(self.table)

        # ── Help panel ──
        self._setup_help_panel(main_layout)

        # ── OK / Cancel ──
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        main_layout.addWidget(buttons)

        self._setup_table_ui()
        self._populate_locales()
        self.locale_combo.currentIndexChanged.connect(self._on_locale_changed)
        self._on_locale_changed()

        # Pre-select the row + mask passed in
        self._select_initial(initial_format, initial_mask)

    # ── Result accessor used by ActionForm ──
    def result_values(self):
        """Return (format_type, mask) for the checked/selected row."""
        row = self._selected_row()
        key = self.ROW_KEYS[row]
        fmt = _ROW_TO_FORMAT.get(key, "Number")
        mask = self.table.cellWidget(row, 2).text()
        return fmt, mask

    # ── UI construction ──
    def _setup_table_ui(self):
        for row, key in enumerate(self.ROW_KEYS):
            self.table.setItem(row, 0, QTableWidgetItem(f"{key} Format"))

            sample_item = QTableWidgetItem()
            sample_item.setFlags(sample_item.flags() ^ Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, sample_item)

            editor = QLineEdit()
            editor.textChanged.connect(self._on_mask_edited)
            self.table.setCellWidget(row, 2, editor)

            cb_container = QWidget()
            cb_layout = QHBoxLayout(cb_container)
            cb_layout.setContentsMargins(0, 0, 0, 0)
            cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            checkbox = QCheckBox()
            checkbox.setProperty("row_index", row)
            checkbox.clicked.connect(self._handle_exclusive_checkbox)
            cb_layout.addWidget(checkbox)
            self.table.setCellWidget(row, 3, cb_container)

    def _setup_help_panel(self, layout):
        help_label = QLabel()
        help_label.setWordWrap(True)
        help_label.setOpenExternalLinks(True)
        help_label.setText("""
        <hr>
        <table width="100%" cellpadding="4"
               style="font-family: sans-serif; font-size: 12px; color: #cdd6f4;">
            <tr>
                <td valign="top" width="50%">
                    <b>🔢 Numeric, Currency &amp; Custom Rules:</b><br>
                    • <code>0</code> : Required digit (shows 0 if input runs out).<br>
                    • <code>#</code> : Optional digit (omitted if none available).<br>
                    • <code>,</code> : Thousands grouping separators.<br>
                    • <code>¤</code> : Injects the locale's native currency symbol.<br>
                    • <code>&lt;text&gt;</code> : Literal characters (e.g. <code>&lt;%&gt;</code>).
                </td>
                <td valign="top" width="50%">
                    <b>📅 <a href="https://doc.qt.io/qt-6/qdate.html#toString">Date</a> &amp;
                          <a href="https://doc.qt.io/qt-6/qtime.html#toString">Time</a> Rules:</b><br>
                    • <code>d</code> / <code>dd</code> : Day (no / leading zero).<br>
                    • <code>M</code> / <code>MM</code> : Month (no / leading zero).<br>
                    • <code>yyyy</code> / <code>yy</code> : 4- or 2-digit year.<br>
                    • <code>h/hh/H/HH</code> : Hours (12h vs 24h).<br>
                    • <code>m/mm</code> / <code>s/ss</code> : Minutes / seconds.<br>
                    • <code>'text'</code> : Literal text (e.g. <code>dd 'de' MMMM</code>).
                </td>
            </tr>
        </table>
        <p style="font-size: 12px; margin-top: 8px;">
            🔗 Full reference:
            <a href="https://doc.qt.io/qt-6/qlocale.html"
               style="color: #89b4fa; font-weight: bold;">
               Qt6 QLocale Documentation</a>.
        </p>
        """)
        layout.addWidget(help_label)

    # ── Locale loading ──
    def _populate_locales(self):
        self.locale_combo.blockSignals(True)
        all_locales = QLocale.matchingLocales(
            QLocale.Language.AnyLanguage, QLocale.Script.AnyScript,
            QLocale.Country.AnyCountry)
        all_locales.sort(
            key=lambda loc: loc.nativeLanguageName()
            + " (" + loc.nativeCountryName() + ")")

        system_locale = QLocale.system()
        target_index = -1
        for n, locale in enumerate(all_locales):
            display = f"{locale.nativeLanguageName()} ({locale.nativeCountryName()})"
            if locale.language() != QLocale.Language.C and display.strip():
                self.locale_combo.addItem(display, userData=locale)
                if (locale.language() == system_locale.language()
                        and locale.country() == system_locale.country()
                        and target_index == -1):
                    target_index = self.locale_combo.count() - 1

        self.locale_combo.setCurrentIndex(target_index)
        self.locale_combo.blockSignals(False)

    # ── Live update logic ──
    def _on_locale_changed(self):
        locale = self.locale_combo.currentData()
        if not locale:
            return
        self._updating_masks = True
        d = locale.dateFormat(QLocale.FormatType.ShortFormat)
        t = locale.timeFormat(QLocale.FormatType.ShortFormat)
        self.table.cellWidget(0, 2).setText("#,##0.00")
        self.table.cellWidget(1, 2).setText("¤ #,##0.00")
        self.table.cellWidget(2, 2).setText("#,##0.00 <%>")
        self.table.cellWidget(3, 2).setText(d)
        self.table.cellWidget(4, 2).setText(t)
        self.table.cellWidget(5, 2).setText(f"{d} {t}")
        self._updating_masks = False
        self._update_live_examples()

    def _on_mask_edited(self):
        if not self._updating_masks:
            self._update_live_examples()

    def _update_live_examples(self):
        locale = self.locale_combo.currentData()
        if not locale:
            return

        num_mask  = self.table.cellWidget(0, 2).text().strip()
        curr_mask = self.table.cellWidget(1, 2).text().strip()
        perc_mask = self.table.cellWidget(2, 2).text().strip()
        date_mask = self.table.cellWidget(3, 2).text()
        time_mask = self.table.cellWidget(4, 2).text()
        dt_mask   = self.table.cellWidget(5, 2).text()

        raw_num = 1234567.890123456789

        use_g, decs = _parse_numeric_pattern(num_mask)
        locale.setNumberOptions(
            QLocale.NumberOption.DefaultNumberOptions if use_g
            else QLocale.NumberOption.OmitGroupSeparator)
        self.table.item(0, 1).setText(locale.toString(raw_num, "f", decs))

        resolved = curr_mask.replace("¤", locale.currencySymbol().strip())
        use_gc, decs_c = _parse_numeric_pattern(curr_mask)
        locale.setNumberOptions(
            QLocale.NumberOption.DefaultNumberOptions if use_gc
            else QLocale.NumberOption.OmitGroupSeparator)
        self.table.item(1, 1).setText(format_value(1234.56, "Currency", curr_mask, locale))


        self.table.item(2, 1).setText(_apply_custom_mask(self.iso_time, perc_mask))

        now = QDateTime.currentDateTime()
        self.table.item(3, 1).setText(locale.toString(now.date(), date_mask))
        self.table.item(4, 1).setText(locale.toString(now.time(), time_mask))
        self.table.item(5, 1).setText(locale.toString(now, dt_mask))

    # ── Exclusive checkbox (only one row "selected") ──
    def _handle_exclusive_checkbox(self):
        clicked = self.sender()
        clicked_row = clicked.property("row_index")
        for row in range(self.table.rowCount()):
            container = self.table.cellWidget(row, 3)
            if container:
                cb = container.findChild(QCheckBox)
                if cb and row != clicked_row:
                    cb.setChecked(False)
        # keep the clicked one checked
        clicked.setChecked(True)

    def _checkbox_at(self, row) -> QCheckBox | None:
        container = self.table.cellWidget(row, 3)
        return container.findChild(QCheckBox) if container else None

    def _selected_row(self) -> int:
        for row in range(self.table.rowCount()):
            cb = self._checkbox_at(row)
            if cb and cb.isChecked():
                return row
        # fall back to the currently highlighted row, else row 0
        cur = self.table.currentRow()
        return cur if cur >= 0 else 0

    def _select_initial(self, initial_format, initial_mask):
        key = _FORMAT_TO_ROW.get(initial_format, "Number")
        try:
            row = self.ROW_KEYS.index(key)
        except ValueError:
            row = 0
        cb = self._checkbox_at(row)
        if cb:
            cb.setChecked(True)
        self.table.selectRow(row)
        if initial_mask:
            self._updating_masks = True
            self.table.cellWidget(row, 2).setText(initial_mask)
            self._updating_masks = False
            self._update_live_examples()

    def _on_accept(self):
        # Make sure at least one row is chosen
        if not any(self._checkbox_at(r) and self._checkbox_at(r).isChecked()
                   for r in range(self.table.rowCount())):
            row = self.table.currentRow()
            cb = self._checkbox_at(row if row >= 0 else 0)
            if cb:
                cb.setChecked(True)
        self.accept()
