
# PolegatoRPA
Video: [See the demo](https://youtu.be/HBbd5EeYO6A)

<p align="center">
  <img src="images/polegatorpa_1024.png" alt="PolegatoRPA" width="900">
</p>


**PolegatoRPA** is a powerful RPA - a desktop GUI-automation
tool built with **PyQt6**, **PyAutoGUI**, and **OpenCV** support.
It replays sequences of mouse clicks, keystrokes, and
image-recognition actions across rows of data loaded from **CSV** or **XLSX**
files — perfect for any repetitive GUI task.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41cd52)
![License](https://img.shields.io/badge/license-GPLv3-a6e3a1)

---

## ✨ Features

- **Single-program-counter engine** with recovery jumps (`Go to Mark`, `Loop start`).
- **Data-driven runs** — one full pass per row of your CSV/XLSX file.
- **Image recognition** — click/move to on-screen images with configurable
  timeout and *on-timeout* behavior (stop or jump to a mark).
- **Coordinate actions** with an interactive **screen-point picker**.
- **Floating HUD overlay** with live progress, countdowns, and a Stop button
  that auto-dodges clicks landing on top of it.
- **Drag-to-reorder** action grid with image previews.
- **Locale-aware value formatting** (numbers, currency, dates, custom masks).
- **Accent-safe typing** via the system clipboard.
- **Catppuccin Mocha** theme.

---

## 📦 Requirements

- Python **3.10+**
- Dependencies:

```bash
pip install pyqt6 pyautogui openpyxl pynput pillow
```
>💡 Optional: install opencv-python only if you need confidence-based image matching.

## 💻 Platform Support

Tested on **Linux (X11)** and **Windows**.
On **Wayland**, run with the X11 backend:
`QT_QPA_PLATFORM=xcb python -m polegatorpa`

---

## 🚀 Getting Started

1. Clone the repository:

   ```bash
   git clone https://github.com/JuniorPolegato/PolegatoRPA.git
   cd PolegatoRPA
   ```

2. (Optional) Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate      # Linux/macOS
   .venv\Scripts\activate         # Windows
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Run the application:

   ```bash
   python -m polegatorpa
   # or
   python main.py
   ```

---

## 🧭 Usage

1. **Data tab** — load your `.csv` or `.xlsx` data file.
2. **Actions tab** — capture a screenshot or load an image, then add actions
   (clicks, keystrokes, typed column values, marks, jumps, etc.). Drag rows to
   reorder them.
3. **Run tab** — set a start delay and press **▶ RUN**. The floating HUD shows
   real-time progress for each row.

> ⚠️ **Failsafe:** slam the mouse to the **TOP-LEFT** corner of the screen to
> abort a running sequence at any time.

---

## 📁 Project Structure

```text
PolegatoRPA/
├── demo/
│   ├── feriados_nacionais.xlsx
│   └── test1.json
├── images/
│   ├── polegatorpa_1024.png
│   ├── polegatorpa_128.png
│   ├── polegatorpa_16.png
│   ├── polegatorpa_24.png
│   ├── polegatorpa_256.png
│   ├── polegatorpa_32.png
│   ├── polegatorpa_48.png
│   ├── polegatorpa_512.png
│   ├── polegatorpa_64.png
│   ├── polegatorpa.ico
│   ├── PolegatoRPA_ico.png
│   └── PolegatoRPA.png
├── LICENSE
├── main.py
├── polegatorpa/
│   ├── __init__.py
│   ├── __main__.py
│   ├── app.py
│   ├── theme/
│   │   ├── __init__.py
│   │   └── catppuccin.py
│   └── widgets/
│       ├── __init__.py
│       ├── about_tab.py
│       ├── action_form.py
│       ├── action_grid.py
│       ├── actions_tab.py
│       ├── capture_view.py
│       ├── click_picker_dialog.py
│       ├── framed_window.py
│       ├── image_dialog.py
│       ├── locale_format.py
│       ├── main_window.py
│       └── sequence_runner.py
├── tests/
│   ├── click_picker.py
│   ├── grid_row_move.py
│   ├── test_locale_2.py
│   ├── test_locale.py
│   └── theme_test.py
├── videos/
├── PolegatoRPA.desktop
├── README.md
├── requirements.txt
└── win_pack.bat
```

---

## 👤 Author

**Claudio Polegato Junior** — 2026

---

## 📜 License

This project is licensed under the **GNU General Public License v3.0** —
see the [![License](https://img.shields.io/badge/license-GPLv3-a6e3a1)](LICENSE) file for details.
