import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QComboBox, QLabel, QTableWidget,
                             QTableWidgetItem, QLineEdit, QCheckBox, QHeaderView)
from PyQt6.QtCore import QLocale, QDateTime, Qt

class LocaleAdvancedExplorer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Advanced Locale & Format Editor")
        self.resize(950, 450)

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

        # Added Percentage to the rows
        self.row_keys = ["Number", "Currency/Personal", "Custom", "Date", "Time"]
        self.table.setRowCount(len(self.row_keys))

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

    def populate_locales(self):
        all_locales = QLocale.matchingLocales(
            QLocale.Language.AnyLanguage, QLocale.Script.AnyScript, QLocale.Country.AnyCountry
        )
        all_locales.sort(key=lambda loc: loc.nativeLanguageName() + " (" + loc.nativeCountryName() + ")")

        for locale in all_locales:
            display_name = f"{locale.nativeLanguageName()} ({locale.nativeCountryName()})"
            if locale.language() != QLocale.Language.C and display_name.strip():
                self.locale_combo.addItem(display_name, userData=locale)

    def on_locale_changed(self):
        locale = self.locale_combo.currentData()
        if not locale:
            return

        self._updating_masks = True

        native_date_mask = locale.dateFormat(QLocale.FormatType.ShortFormat)
        native_time_mask = locale.timeFormat(QLocale.FormatType.ShortFormat)

        # Setting up masks according to your custom pattern definitions
        self.table.cellWidget(0, 2).setText("#,##0.00")
        self.table.cellWidget(1, 2).setText("¤ #,##0.00")      # Currency token with ¤ placeholder
        self.table.cellWidget(2, 2).setText("#,##0.00 <%>")    # Percentage token with literal text block
        self.table.cellWidget(3, 2).setText(native_date_mask)
        self.table.cellWidget(4, 2).setText(native_time_mask)

        self._updating_masks = False
        self.update_live_examples()

    def on_mask_edited(self):
        if not self._updating_masks:
            self.update_live_examples()

    def parse_numeric_pattern(self, mask_str):
        """Extracts group layout behavior and decimal length from numeric tokens."""
        if not mask_str:
            return True, 2
        # Use simple presence flags for core QLocale configs
        use_grouping = ',' in mask_str
        decimals = sum(1 for char in mask_str.split('.')[-1] if char in ['#', '0']) if '.' in mask_str else 0
        return use_grouping, decimals

    # -----------------------------------------------------------------
    # THE BACKWARD PROCESSING ENGINE
    # -----------------------------------------------------------------
    def apply_custom_mask(self, input_value, mask_str):
        """
        Consumes an input number and builds the result string backward
        based on your token rules:
        - 0 or # grabs a digit. If digits run out, 0 pads it, # stops it.
        - <text> is output literally as is.
        - Any other symbol is output literally as is.
        """
        # Strip all non-digit characters from the raw input to isolate purely the sequence numbers
        input_digits = "".join([c for c in str(input_value) if c.isdigit()])

        # Parse the mask into structured tokens from left to right first
        tokens = []
        i = 0
        while i < len(mask_str):
            if mask_str[i] == '<':
                # Look for the closing bracket tag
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

        # Reverse both arrays to execute the logic backward
        tokens.reverse()
        digits_list = list(input_digits)

        result_tokens = []

        # Consume the reversed tokens
        for t_type, t_val in tokens:
            if t_type == 'LITERAL' or t_type == 'SYMBOL':
                result_tokens.append(t_val)
            elif t_type == 'DIGIT_PLACEHOLDER':
                if digits_list:
                    # Pop the rightmost available digit from the input sequence
                    result_tokens.append(digits_list.pop())
                else:
                    if t_val == '0':
                        result_tokens.append('0')  # Pad with zero if required by mask
                    elif t_val == '#':
                        continue  # Optional placeholder can be omitted if no digits remain

        # Flip the final result array back to the standard left-to-right reading layout direction
        result_tokens.reverse()
        return "".join(result_tokens)

    def update_live_examples(self):
        locale = self.locale_combo.currentData()
        if not locale:
            return

        # Read contents from all table line inputs
        num_mask = self.table.cellWidget(0, 2).text().strip()
        curr_mask = self.table.cellWidget(1, 2).text().strip()
        perc_mask = self.table.cellWidget(2, 2).text().strip()
        date_mask = self.table.cellWidget(3, 2).text()
        time_mask = self.table.cellWidget(4, 2).text()

        # Input raw values to test calculations against
        raw_num = 1234567.89
        raw_perc = 0.8567  # 85.67%

        # 1. Standard Number Formatting Row
        use_g, decs = self.parse_numeric_pattern(num_mask)
        locale.setNumberOptions(QLocale.NumberOption.DefaultNumberOptions if use_g else QLocale.NumberOption.OmitGroupSeparator)
        self.table.item(0, 1).setText(locale.toString(raw_num, 'f', decs))

        # 2. Currency Formatting Row with custom mask execution support
        # We replace the universal character currency token '¤' with the active locale's currency symbol (e.g. R$, $)
        resolved_curr_mask = curr_mask.replace('¤', locale.currencySymbol().strip())
        # Clean the locale formatted values into clean raw text chains for token processing
        use_g_c, decs_c = self.parse_numeric_pattern(curr_mask)
        locale.setNumberOptions(QLocale.NumberOption.DefaultNumberOptions if use_g_c else QLocale.NumberOption.OmitGroupSeparator)
        raw_curr_digits = locale.toString(1234.56, 'f', decs_c)
        self.table.item(1, 1).setText(self.apply_custom_mask(raw_curr_digits, resolved_curr_mask))

        # 3. Percentage Formatting Row with literal block calculations
        use_g_p, decs_p = self.parse_numeric_pattern(perc_mask)
        locale.setNumberOptions(QLocale.NumberOption.DefaultNumberOptions if use_g_p else QLocale.NumberOption.OmitGroupSeparator)
        # Shift input scale up into standard percentages before parsing
        raw_perc_digits = locale.toString(raw_perc * 100, 'f', decs_p)
        self.table.item(2, 1).setText(self.apply_custom_mask(raw_perc_digits, perc_mask))

        # 4. Date Row
        date_obj = QDateTime.currentDateTime().date()
        self.table.item(3, 1).setText(locale.toString(date_obj, date_mask))

        # 5. Time Row
        time_obj = QDateTime.currentDateTime().time()
        self.table.item(4, 1).setText(locale.toString(time_obj, time_mask))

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
