"""Application bootstrap for PolegatoRPA."""

import sys
import os
import ctypes
import platform
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon, QFont

from polegatorpa import __app_name__, __version__
from polegatorpa.theme.catppuccin import global_qss
from polegatorpa.widgets.main_window import MainWindow

# ── Base path (works for script, frozen exe, and any CWD) ──
BASE_DIR = Path(__file__).resolve().parent.parent
IMAGES_DIR = BASE_DIR / "images"


def run():
    """Build the QApplication and launch the main window."""
    app_id = __app_name__   # "PolegatoRPA"

    if platform.system() == "Windows":
        # 🛡️ Required for Windows + PyInstaller frozen builds
        import multiprocessing
        multiprocessing.freeze_support()

        # 🖥️ DPI awareness — MUST run before QApplication is created.
        #    Makes pixel-perfect template matching reliable under display
        #    scaling (125% / 150%). Per-monitor v2 when available.
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()    # fallback (Vista+)
            except Exception:
                pass

        # 🪟 Windows identity → makes the TASKBAR show our icon,
        #    not the generic Python interpreter icon.
        myappid = "polegatech.polegatorpa.v01"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        QApplication.setDesktopFileName(app_id)
    else:
        QApplication.setDesktopFileName(app_id)
        # 🐧 Linux / X11 integration
        os.environ["DESKTOP_STARTUP_ID"] = app_id
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
        os.environ.setdefault("QT_QPA_PLATFORMTHEME", "gtk3")
        os.environ.setdefault("GTK_THEME", "Adwaita:dark")
        os.environ["QT_LOGGING_RULES"] = (
            "qt.qpa.wayland.*=false;qt.qpa.services=false"
        )

    QApplication.setApplicationName(app_id)
    QApplication.setOrganizationName("Polegatech")

    app = QApplication(sys.argv)

    # 🌑 Force dark color scheme (affects the title bar on GNOME, PyQt6 ≥ 6.5)
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    except AttributeError:
        pass  # older PyQt6 without the color-scheme API

    # 🖼️ Window / taskbar icon
    icon_path = IMAGES_DIR / "polegatorpa_256.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    default_font = "Segoe UI" if platform.system() == "Windows" else "Sans"
    app.setFont(QFont(default_font, 10))
    app.setStyleSheet(global_qss())

    window = MainWindow()
    window.setWindowTitle(f"{app_id} v{__version__}")

    if icon_path.exists():
        # 🖼️ Also set the icon on the window itself (helps some WMs)
        window.setWindowIcon(QIcon(str(icon_path)))
        window.title_bar.set_icon(str(icon_path))

    window.show()

    sys.exit(app.exec())
