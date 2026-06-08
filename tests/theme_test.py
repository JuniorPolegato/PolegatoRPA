import sys
from PyQt6.QtWidgets import QApplication, QMainWindow, QLabel, QVBoxLayout, QHBoxLayout, QWidget, QPushButton
from PyQt6.QtCore import Qt, QPoint
import qdarkstyle

class CustomTitleBar(QWidget):
    """A completely custom, dark-themed title bar widget."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent

        # Set a distinct height for the title bar
        self.setFixedHeight(35)

        # Title bar layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)

        # Window Title text
        self.title_label = QLabel(self.parent.windowTitle() if parent else "App")
        layout.addWidget(self.title_label)

        layout.addStretch()

        # Close Button
        self.close_button = QPushButton("✕")
        self.close_button.setFixedSize(24, 24)
        # Subtle styling for the close button
        self.close_button.setStyleSheet("""
            QPushButton { border: none; font-size: 14px; }
            QPushButton:hover { background-color: #e81123; color: white; border-radius: 3px; }
        """)
        self.close_button.clicked.connect(self.parent.close)
        layout.addWidget(self.close_button)

        # Variables to track window dragging
        self.drag_start_position = QPoint()

    # Handle dragging the window from the custom title bar area
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_position = event.globalPosition().toPoint() - self.parent.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.parent.move(event.globalPosition().toPoint() - self.drag_start_position)
            event.accept()


class ThemeMatchedWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GNOME Matcher")
        self.resize(400, 250)

        # 1. Strip the native OS window frame entirely
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)

        # 2. Main container layout
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0) # No borders around our content
        main_layout.setSpacing(0)

        # 3. Add our custom title bar at the top
        self.title_bar = CustomTitleBar(self)
        main_layout.addWidget(self.title_bar)

        # 4. Add the body content area
        body_widget = QWidget()
        body_layout = QVBoxLayout(body_widget)

        label = QLabel("Look Mom, No Gray Title Bar!", alignment=Qt.AlignmentFlag.AlignCenter)
        body_layout.addWidget(label)

        main_layout.addWidget(body_widget)


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Force the dark stylesheet layout
    app.setStyleSheet(qdarkstyle.load_stylesheet_pyqt6())

    window = ThemeMatchedWindow()
    window.show()
    sys.exit(app.exec())