import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QComboBox, QLabel, QTableWidget,
                             QTableWidgetItem, QLineEdit, QCheckBox, QHeaderView)
from PyQt6.QtCore import QLocale, QDateTime, Qt
from PyQt6.QtGui import QDesktopServices

class LocaleAdvancedExplorer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Advanced Locale & Format Editor")
        self.resize(950, 620)

        # Main Layout Setup
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # Top Control Bar
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Select Locale:"))
        self.locale_combo = QComboBox()
        top_bar.addWidget(self.locale_combo, stretch=1)
        main_layout.addLayout(top_bar)

        self.iso_time = QDateTime.currentDateTime().toString(Qt.DateFormat.ISODate)
        self.iso_lbl = QLabel(f"<b>System ISO (with TZ):</b> {self.iso_time}")
        main_layout.addWidget(self.iso_lbl)

        # Create Table Structure
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Format Type", "Live Example", "Format Editor (Mask)", "Exclusive Select"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        main_layout.addWidget(self.table)

        # Final Rows Configuration
        self.row_keys = ["Number", "Currency/Symbol", "Custom", "Date", "Time", "DateTime"]
        self.table.setRowCount(len(self.row_keys))

        # Add Rich-Text Help Box below the table
        self.setup_help_panel(main_layout)

        self._updating_masks = False

        self.setup_table_ui()
        self.populate_locales()

        self.locale_combo.currentIndexChanged.connect(self.on_locale_changed)
        self.on_locale_changed()

    def setup_table_ui(self):
        """Builds interactive input editors and checkboxes into the grid architecture."""
        for row, key in enumerate(self.row_keys):
            self.table.setItem(row, 0, QTableWidgetItem(f"{key} Format"))

            sample_item = QTableWidgetItem()
            sample_item.setFlags(sample_item.flags() ^ Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, sample_item)

            editor = QLineEdit()
            editor.textChanged.connect(self.on_mask_edited)
            self.table.setCellWidget(row, 2, editor)

            cb_container = QWidget()
            cb_layout = QHBoxLayout(cb_container)
            cb_layout.setContentsMargins(0, 0, 0, 0)
            cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            checkbox = QCheckBox()
            checkbox.setProperty("row_index", row)
            checkbox.clicked.connect(self.handle_exclusive_checkbox)

            cb_layout.addWidget(checkbox)
            self.table.setCellWidget(row, 3, cb_container)

    def setup_help_panel(self, layout):
        """Creates a dedicated HTML-friendly information block explaining the syntax masks."""
        help_label = QLabel()
        help_label.setWordWrap(True)
        help_label.setOpenExternalLinks(True) # Allows hyperlinks to automatically open in default web browser

        # HTML structured styling for clear documentation visibility
        help_text = """
        <hr>
        <table width="100%" cellpadding="4" style="font-family: sans-serif; font-size: 12px; color: #333;">
            <tr>
                <td valign="top" width="50%">
                    <b>🔢 Numeric, Currency & Custom Rules:</b><br>
                    • <code>0</code> : Required digit placeholder. Displays 0 if the input runs out.<br>
                    • <code>#</code> : Optional digit placeholder. Omitted if no digit is available.<br>
                    • <code>,</code> : Activates thousands grouping separators (RTL tracking layout).<br>
                    • <code>¤</code> : Dynamically injects the active locale's native currency symbol.<br>
                    • <code>&lt;text&gt;</code> : Escapes custom literal characters explicitly (e.g., <code>&lt;%&gt;</code>).
                </td>
                <td valign="top" width="50%">
                    <b>📅 <a href="https://doc.qt.io/qt-6/qdate.html#toString">Date</a> & <a href="https://doc.qt.io/qt-6/qtime.html#toString">Time</a> Rules:</b><br>
                    • <code>d</code> / <code>dd</code> : Day of the month without/with a leading zero.<br>
                    • <code>M</code> / <code>MM</code> : Month as a digit without/with a leading zero.<br>
                    • <code>yyyy</code> / <code>yy</code> : Year expressed as a 4-digit or 2-digit number.<br>
                    • <code>h</code> / <code>hh</code> / <code>H</code> / <code>HH</code> : Hours (12h vs 24h cycle formats).<br>
                    • <code>m</code> / <code>mm</code> / <code>s</code> / <code>ss</code> : Minute and Second token placeholders.<br>
                    • <code>'text'</code> : Quotes literal characters inside date expressions (e.g., <code>dd 'de' MMMM</code>).
                </td>
            </tr>
        </table>
        <p style="font-size: 12px; margin-top: 8px;">
            🔗 For full format syntax references, see the
            <a href="https://doc.qt.io/qt-6/qlocale.html" style="color: #0066cc; text-decoration: none; font-weight: bold;">
                Official Qt6 QLocale Documentation
            </a>.
        </p>
        """
        help_label.setText(help_text)
        layout.addWidget(help_label)

    def populate_locales(self):
        """Fetches all configurations and auto-selects the host system's current locale."""
        # 1. Temporarily block combo box signals so it doesn't trigger
        # update_live_examples hundreds of times while we load data
        self.locale_combo.blockSignals(True)

        all_locales = QLocale.matchingLocales(
            QLocale.Language.AnyLanguage, QLocale.Script.AnyScript, QLocale.Country.AnyCountry
        )
        all_locales.sort(key=lambda loc: loc.nativeLanguageName() + " (" + loc.nativeCountryName() + ")")

        # Get the running OS current locale settings
        system_locale = QLocale.system()
        target_index = -1

        for n, locale in enumerate(all_locales):
            display_name = f"{locale.nativeLanguageName()} ({locale.nativeCountryName()})"
            if locale.language() != QLocale.Language.C and display_name.strip():
                self.locale_combo.addItem(display_name, userData=locale)

                # Check if this iteration matches the system's current language and country
                if (locale.language() == system_locale.language() and
                            locale.country() == system_locale.country()):
                    if target_index == -1:
                        target_index = n

        # 2. Select the matched system locale index row
        self.locale_combo.setCurrentIndex(target_index)

        # 3. Unblock signals so the user can interact with it normally now
        self.locale_combo.blockSignals(False)

    def on_locale_changed(self):
        locale = self.locale_combo.currentData()
        if not locale:
            return

        self._updating_masks = True

        native_date_mask = locale.dateFormat(QLocale.FormatType.ShortFormat)
        native_time_mask = locale.timeFormat(QLocale.FormatType.ShortFormat)
        native_datetime_mask = f"{native_date_mask} {native_time_mask}"

        # Assign masks to row inputs
        self.table.cellWidget(0, 2).setText("#,##0.00")
        self.table.cellWidget(1, 2).setText("¤ #,##0.00")
        self.table.cellWidget(2, 2).setText("#,##0.00 <%>")
        self.table.cellWidget(3, 2).setText(native_date_mask)
        self.table.cellWidget(4, 2).setText(native_time_mask)
        self.table.cellWidget(5, 2).setText(native_datetime_mask)

        self._updating_masks = False
        self.update_live_examples()

    def on_mask_edited(self):
        if not self._updating_masks:
            self.update_live_examples()

    def parse_numeric_pattern(self, mask_str):
        if not mask_str:
            return True, 2
        use_grouping = ',' in mask_str
        decimals = sum(1 for char in mask_str.split('.')[-1] if char in ['#', '0']) if '.' in mask_str else 0
        return use_grouping, decimals

    def apply_custom_mask(self, input_value, mask_str):
        input_digits = "".join([c for c in str(input_value) if c.isdigit()])
        tokens = []
        i = 0
        while i < len(mask_str):
            if mask_str[i] == '<':
                end_idx = mask_str.find('>', i)
                if end_idx != -1:
                    tokens.append(('LITERAL', mask_str[i+1:end_idx]))
                    i = end_idx + 1
                    continue
            if mask_str[i] in ['0', '#']:
                tokens.append(('DIGIT_PLACEHOLDER', mask_str[i]))
            else:
                tokens.append(('SYMBOL', mask_str[i]))
            i += 1

        tokens.reverse()
        digits_list = list(input_digits)
        result_tokens = []

        for t_type, t_val in tokens:
            if t_type in ['LITERAL', 'SYMBOL']:
                result_tokens.append(t_val)
            elif t_type == 'DIGIT_PLACEHOLDER':
                if digits_list:
                    result_tokens.append(digits_list.pop())
                else:
                    if t_val == '0':
                        result_tokens.append('0')
                    elif t_val == '#':
                        continue

        result_tokens.reverse()
        return "".join(result_tokens)

    def update_live_examples(self):
        locale = self.locale_combo.currentData()
        if not locale:
            return

        # Read fields from line editors
        num_mask = self.table.cellWidget(0, 2).text().strip()
        curr_mask = self.table.cellWidget(1, 2).text().strip()
        perc_mask = self.table.cellWidget(2, 2).text().strip()
        date_mask = self.table.cellWidget(3, 2).text()
        time_mask = self.table.cellWidget(4, 2).text()
        datetime_mask = self.table.cellWidget(5, 2).text()

        raw_num = 1234567.890123456789

        # 1. Number Row
        use_g, decs = self.parse_numeric_pattern(num_mask)
        locale.setNumberOptions(QLocale.NumberOption.DefaultNumberOptions if use_g else QLocale.NumberOption.OmitGroupSeparator)
        self.table.item(0, 1).setText(locale.toString(raw_num, 'f', decs))

        # 2. Currency Row
        resolved_curr_mask = curr_mask.replace('¤', locale.currencySymbol().strip())
        use_g_c, decs_c = self.parse_numeric_pattern(curr_mask)
        locale.setNumberOptions(QLocale.NumberOption.DefaultNumberOptions if use_g_c else QLocale.NumberOption.OmitGroupSeparator)
        raw_curr_digits = locale.toString(1234.56, 'f', decs_c)
        self.table.item(1, 1).setText(self.apply_custom_mask(raw_curr_digits, resolved_curr_mask))

        # 3. Custom Row
        use_g_p, decs_p = self.parse_numeric_pattern(perc_mask)
        locale.setNumberOptions(QLocale.NumberOption.DefaultNumberOptions if use_g_p else QLocale.NumberOption.OmitGroupSeparator)
        self.table.item(2, 1).setText(self.apply_custom_mask(self.iso_time, perc_mask))

        # 4. Date Row
        current_datetime = QDateTime.currentDateTime()
        self.table.item(3, 1).setText(locale.toString(current_datetime.date(), date_mask))

        # 5. Time Row
        self.table.item(4, 1).setText(locale.toString(current_datetime.time(), time_mask))

        # 6. Combined DateTime Row
        self.table.item(5, 1).setText(locale.toString(current_datetime, datetime_mask))

    def handle_exclusive_checkbox(self):
        clicked_cb = self.sender()
        clicked_row = clicked_cb.property("row_index")
        for row in range(self.table.rowCount()):
            container = self.table.cellWidget(row, 3)
            if container:
                cb = container.findChild(QCheckBox)
                if cb and row != clicked_row:
                    cb.setChecked(False)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = LocaleAdvancedExplorer()
    window.show()
    sys.exit(app.exec())
