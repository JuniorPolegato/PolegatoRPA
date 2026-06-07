"""About tab for PolegatoRPA (embedded as the first tab, not a dialog)."""

from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QScrollArea,
)
from PyQt6.QtGui import QPixmap, QFont
from PyQt6.QtCore import Qt

from .. import __version__


# ── Resolve images directory relative to THIS file ──
# Adjust the number of .parent calls to match your project layout.
IMAGES_DIR = Path(__file__).resolve().parent.parent.parent / "images"


class AboutTab(QWidget):
    """About PolegatoRPA — same content as the dialog, but as a tab."""

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)

        # ── Logo ──
        logo_label = QLabel()
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_label.setStyleSheet("background-color: #181825; padding-top: 20px;")
        logo_path = IMAGES_DIR / "polegatorpa_512.png"
        if logo_path.exists():
            pixmap = QPixmap(str(logo_path)).scaled(
                256, 256,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_label.setPixmap(pixmap)
        else:
            logo_label.setText("🤖")
            logo_label.setStyleSheet(
                "font-size: 72px; background-color: #181825; padding-top: 20px;")
        layout.addWidget(logo_label)

        # ── Banner ──
        banner = QLabel("PolegatoRPA")
        banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        banner.setFont(QFont("Sans", 26, QFont.Weight.Bold))
        banner.setStyleSheet(
            "QLabel {"
            "  background-color: #181825; padding: 16px 24px 8px 24px;"
            "  color: #89b4fa;"
            "}"
        )
        layout.addWidget(banner)

        subtitle = QLabel(
            f"v{__version__}  —  GUI Automation with PyQt6, PyAutoGUI & OpenCV"
        )
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setFont(QFont("Sans", 9))
        subtitle.setStyleSheet(
            "QLabel {"
            "  background-color: #181825; padding: 0 0 14px 0;"
            "  color: #a6adc8; border-bottom: 3px solid #45475a;"
            "}"
        )
        layout.addWidget(subtitle)

        # ── Scrollable content ──
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(
            "QScrollArea { background-color: #1e1e2e; border: none; }"
            "QScrollBar:vertical {"
            "  background: #181825; width: 8px; border: none;"
            "}"
            "QScrollBar::handle:vertical {"
            "  background: #45475a; border-radius: 4px; min-height: 20px;"
            "}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {"
            "  height: 0px;"
            "}"
        )

        content = QWidget()
        content.setStyleSheet("QWidget { background-color: #1e1e2e; }")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 20, 28, 16)
        content_layout.setSpacing(14)

        description = QLabel(
            "PolegatoRPA is a powerful desktop automation tool that replays sequences of "
            "mouse, keyboard and image-recognition actions across data rows loaded "
            "from CSV/XLSX files. It features a single-program-counter engine with "
            "recovery jumps, a floating HUD overlay, drag-to-reorder actions, and "
            "locale-aware value formatting — ideal for repetitive GUI tasks."
        )
        description.setWordWrap(True)
        description.setFont(QFont("Sans", 14))
        description.setStyleSheet(
            "QLabel { color: #cdd6f4; background: transparent; }")
        content_layout.addWidget(description)

        # ── Cards ──
        content_layout.addWidget(self._make_card(
            "AUTHOR",
            [("Claudio Polegato Junior", True),
             ("2026 - All rights reserved", False)],
            "#f5c2e7",
        ))
        content_layout.addWidget(self._make_card(
            "LICENSE",
            [
                ("GPL v3", True),
                (
                    "This program is free software: you can redistribute it "
                    "and/or modify it under the terms of the GNU General "
                    "Public License v3 as published by the Free Software "
                    "Foundation.",
                    False,
                ),
            ],
            "#a6e3a1",
        ))

        content_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, stretch=1)

        # ── Footer ──
        footer = QWidget()
        footer.setStyleSheet(
            "QWidget { background-color: #181825; border-top: 1px solid #45475a; }"
        )
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(20, 10, 20, 10)

        tech_label = QLabel("Python  |  PyQt6  |  PyAutoGUI  |  OpenCV  |  Catppuccin Mocha")
        tech_label.setFont(QFont("Sans", 9))
        tech_label.setStyleSheet(
            "QLabel { color: #6c7086; background: transparent; }")
        footer_layout.addWidget(tech_label)
        footer_layout.addStretch()

        repo_label = QLabel(
            '<a href="https://github.com/JuniorPolegato/PolegatoRPA" '
            'style="color:#89b4fa; text-decoration:none;">GitHub Repository</a>'
        )
        repo_label.setOpenExternalLinks(True)
        repo_label.setFont(QFont("Sans", 9, QFont.Weight.Bold))
        repo_label.setStyleSheet("QLabel { background: transparent; }")
        footer_layout.addWidget(repo_label)

        layout.addWidget(footer)

    @staticmethod
    def _make_card(title: str, lines: list[tuple[str, bool]],
                   accent_color: str) -> QFrame:
        """Create a styled info card.

        Args:
            title: Small uppercase section title.
            lines: List of (text, is_bold) tuples.
            accent_color: Hex color for the accent.
        """
        card = QFrame()
        card.setStyleSheet(
            "QFrame {"
            "  background-color: #313244;"
            "  border-radius: 8px;"
            "  border: 1px solid #45475a;"
            "}"
            "QLabel { background: transparent; }"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 10, 16, 10)
        card_layout.setSpacing(2)

        # Section title (small, uppercase)
        title_label = QLabel(title)
        title_label.setFont(QFont("Sans", 8))
        title_label.setStyleSheet(
            "QLabel { color: #6c7086; letter-spacing: 1px; }")
        card_layout.addWidget(title_label)

        for text, is_bold in lines:
            label = QLabel(text)
            label.setWordWrap(True)
            if is_bold:
                label.setFont(QFont("Sans", 11, QFont.Weight.DemiBold))
                label.setStyleSheet(f"QLabel {{ color: {accent_color}; }}")
            else:
                label.setFont(QFont("Sans", 9))
                label.setStyleSheet("QLabel { color: #a6adc8; }")
            card_layout.addWidget(label)

        return card
