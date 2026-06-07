"""Catppuccin Mocha palette + reusable QSS for the whole app."""


class Mocha:
    # Base
    BASE     = "#1e1e2e"
    MANTLE   = "#181825"
    CRUST    = "#11111b"
    SURFACE0 = "#313244"
    SURFACE1 = "#45475a"
    SURFACE2 = "#585b70"
    # Text
    TEXT     = "#cdd6f4"
    SUBTEXT1 = "#bac2de"
    SUBTEXT0 = "#a6adc8"
    OVERLAY0 = "#6c7086"
    # Accents
    BLUE     = "#89b4fa"
    LAVENDER = "#b4befe"
    SAPPHIRE = "#74c7ec"
    GREEN    = "#a6e3a1"
    YELLOW   = "#f9e2af"
    PEACH    = "#fab387"
    RED      = "#f38ba8"
    MAUVE    = "#cba6f7"
    PINK     = "#f5c2e7"


def global_qss() -> str:
    """Application-wide stylesheet using the Mocha palette."""
    m = Mocha
    return f"""
    QWidget {{
        background-color: {m.BASE};
        color: {m.TEXT};
        font-size: 12px;
    }}
    QLabel {{ background: transparent; }}

    QPushButton {{
        background-color: {m.SURFACE0};
        color: {m.TEXT};
        border: 1px solid {m.SURFACE1};
        border-radius: 6px;
        padding: 5px 12px;
        font-weight: bold;
    }}
    QPushButton:hover  {{ background-color: {m.SURFACE1}; }}
    QPushButton:pressed{{ background-color: {m.SURFACE2}; }}
    QPushButton:disabled {{
        background-color: {m.MANTLE};
        color: {m.OVERLAY0};
        border: 1px solid {m.SURFACE0};
    }}

    QPushButton#accent {{
        background-color: {m.BLUE};
        color: {m.CRUST};
        border: 1px solid {m.BLUE};
    }}
    QPushButton#accent:hover {{ background-color: {m.LAVENDER}; }}

    QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {{
        background-color: {m.MANTLE};
        border: 1px solid {m.SURFACE0};
        border-radius: 5px;
        padding: 4px 6px;
        selection-background-color: {m.BLUE};
        selection-color: {m.CRUST};
    }}
    QLineEdit:focus, QComboBox:focus,
    QDoubleSpinBox:focus, QSpinBox:focus {{
        border: 1px solid {m.BLUE};
    }}
    QComboBox::drop-down {{ border: none; width: 18px; }}
    QComboBox QAbstractItemView {{
        background-color: {m.MANTLE};
        border: 1px solid {m.SURFACE0};
        selection-background-color: {m.SURFACE1};
    }}

    QTableWidget {{
        background-color: {m.MANTLE};
        gridline-color: {m.SURFACE0};
        border: 1px solid {m.SURFACE0};
        border-radius: 6px;
        selection-background-color: {m.SURFACE1};
        selection-color: {m.TEXT};
    }}
    QHeaderView::section {{
        background-color: {m.SURFACE0};
        color: {m.SUBTEXT1};
        padding: 4px;
        border: none;
        font-weight: bold;
    }}
    QTableWidget::item:selected {{ background-color: {m.SURFACE1}; }}

    QTabWidget::pane {{ border: 1px solid {m.SURFACE0}; }}
    QTabBar::tab {{
        background: {m.MANTLE};
        color: {m.SUBTEXT0};
        padding: 6px 14px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
    }}
    QTabBar::tab:selected {{
        background: {m.SURFACE0};
        color: {m.TEXT};
    }}

    QScrollBar:vertical {{
        background: {m.MANTLE}; width: 10px; margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {m.SURFACE1}; border-radius: 5px; min-height: 24px;
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    """
