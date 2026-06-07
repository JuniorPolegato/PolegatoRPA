"""Simple dialog that shows a QPixmap (for grid double-click preview)."""

from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QScrollArea
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import Qt


class ImageDialog(QDialog):
    def __init__(self, pixmap: QPixmap, title="Reference image", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(min(pixmap.width() + 40, 900),
                    min(pixmap.height() + 60, 700))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        lbl = QLabel()
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setPixmap(pixmap)
        scroll.setWidget(lbl)
        lay.addWidget(scroll)
