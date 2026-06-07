"""Single-program-counter sequence runner with recovery jumps + HUD.

Engine rule (from run_idea.txt):
    Reaching the PHYSICAL END of the script → advance the data row →
    jump back to 'Loop start'. Everything else is 'Go to Mark'.
    One pc, one row, one global label table. Jumps may go backward,
    across 'Loop start', into the setup/recovery marks above it.
"""

import os
import time
import base64
import hashlib
import tempfile
import traceback

import pyautogui
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot, Qt, QPoint, QRect
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton, QApplication

from .locale_format import format_value


# Detect OpenCV once — 'confidence' is only valid when it's installed.
try:
    import cv2  # noqa: F401
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False


pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0


_IMAGE_MOUSE = {"Click image", "Double-click image", "Right-click image", "Move to image"}
_COORD_MOUSE = {"Click coord", "Double-click coord", "Right-click coord", "Move to coord"}


# ─────────────────────────────────────────────────────────────
#  Floating HUD overlay (mirrors FloatingPickerToolbar)
# ─────────────────────────────────────────────────────────────
class RunHud(QWidget):
    """[ ⚙ <title> — <subtitle>   <countdown>   [Stop] ]

    Fixed-width, non-draggable. Auto-relocates itself when a click is
    about to land on top of it (see avoid_point()).
    """

    stop_clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._build()

    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 5, 10, 5)

        container = QWidget()
        container.setObjectName("Container")
        container.setStyleSheet("""
            QWidget#Container {
                background-color: rgba(30, 30, 30, 235);
                border: 1px solid #555555; border-radius: 6px;
            }
            QLabel { color:#fff; font-family:Arial, sans-serif; font-size:13px; }
            QLabel#Count { color:#fab387; font-weight:bold; }
            QPushButton#StopBtn {
                background-color:#ef4444; color:white; border:none;
                padding:3px 10px; border-radius:4px; font-weight:bold; font-size:11px;
            }
            QPushButton#StopBtn:hover { background-color:#dc2626; }
        """)

        clay = QHBoxLayout(container)
        clay.setContentsMargins(8, 5, 8, 5)
        clay.setSpacing(10)

        # Static icon (no longer a drag handle)
        self.icon_lbl = QLabel("⚙")
        self.icon_lbl.setFixedWidth(18)
        clay.addWidget(self.icon_lbl)

        # Title — fixed width, elide-friendly
        self.title_lbl = QLabel("Starting…")
        self.title_lbl.setFixedWidth(150)
        clay.addWidget(self.title_lbl)

        # Subtitle — fixed width so it never reflows the row
        self.sub_lbl = QLabel("")
        self.sub_lbl.setFixedWidth(220)
        clay.addWidget(self.sub_lbl)

        # Countdown — fixed width, right-aligned (sits BEFORE Stop)
        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("Count")
        self.count_lbl.setFixedWidth(55)
        self.count_lbl.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        clay.addWidget(self.count_lbl)

        # Stop — fixed size, parked on the far right, never moves
        self.stop_btn = QPushButton("⏹ Stop")
        self.stop_btn.setObjectName("StopBtn")
        self.stop_btn.setFixedSize(70, 26)
        self.stop_btn.clicked.connect(self.stop_clicked.emit)
        clay.addWidget(self.stop_btn)

        outer.addWidget(container)
        # Size ONCE, here — never again during the run.
        self.adjustSize()
        self.setFixedSize(self.size())

    # ── slots driven by the worker (NO adjustSize → no jitter) ──
    @pyqtSlot(str, str)
    def set_step(self, title, subtitle):
        self.title_lbl.setText(self._elide(title or "", 150))
        self.sub_lbl.setText(self._elide(subtitle or "", 220))

    @pyqtSlot(float)
    def set_countdown(self, seconds):
        if seconds is None or seconds < 0:
            self.count_lbl.setText("")
        else:
            self.count_lbl.setText(f"{seconds:.1f}s")

    @pyqtSlot(int, int)
    def set_progress(self, cur, total):
        self.title_lbl.setText(f"Row {cur}/{total}")

    def _elide(self, text, px_width):
        """Truncate text to fit the fixed label width (avoids reflow)."""
        fm = self.fontMetrics()
        return fm.elidedText(text, Qt.TextElideMode.ElideRight, px_width)

    def center_on_screen(self):
        screen = QApplication.primaryScreen().geometry()
        geo = self.frameGeometry()
        # Top-centre, away from the FAILSAFE corner (top-left).
        self.move((screen.width() - geo.width()) // 2, 40)

    # ── Collision avoidance ──
    @pyqtSlot(int, int)
    def avoid_point(self, x, y, margin=20):
        """If (x, y) is over the HUD (plus margin), jump to a safe spot.

        Runs on the GUI thread (queued from the worker). Tries a list of
        parking spots and moves to the first one that doesn't collide,
        always skipping the top-left FAILSAFE corner.
        """
        rect = self.frameGeometry().adjusted(-margin, -margin, margin, margin)
        if not rect.contains(QPoint(x, y)):
            return  # no collision → stay put

        screen = QApplication.primaryScreen().geometry()
        w, h = self.width(), self.height()
        pad = 40

        # Candidate parking spots (avoid the top-left FAILSAFE corner).
        candidates = [
            ((screen.width() - w) // 2, screen.height() - h - pad),  # bottom-centre
            (screen.width() - w - pad, screen.height() - h - pad),   # bottom-right
            (screen.width() - w - pad, pad),                         # top-right
            ((screen.width() - w) // 2, pad),                        # top-centre
        ]
        for cx, cy in candidates:
            cand = QRect(cx - margin, cy - margin,
                         w + 2 * margin, h + 2 * margin)
            if not cand.contains(QPoint(x, y)):
                self.move(cx, cy)
                return
        # Last resort: shove far bottom-right.
        self.move(screen.width() - w - pad, screen.height() - h - pad)


# ─────────────────────────────────────────────────────────────
#  Worker — single-pc engine with jumps, image timeout ladder
# ─────────────────────────────────────────────────────────────
class SequenceRunnerWorker(QObject):
    log          = pyqtSignal(str)
    progress     = pyqtSignal(int, int)     # current row, total
    hud_step     = pyqtSignal(str, str)     # title, subtitle
    hud_countdown= pyqtSignal(float)        # seconds left (-1 = clear)
    hud_avoid    = pyqtSignal(int, int)     # move HUD away from (x, y)
    set_clipboard= pyqtSignal(str)
    finished     = pyqtSignal()

    # sentinel returned by _execute to force the ONE RULE mid-list
    _END = -2

    def __init__(self, actions, data, start_delay=3.0):
        super().__init__()
        self.actions = actions
        self.data = data
        self.start_delay = max(0.0, float(start_delay))
        self._is_running = True
        self._labels = self._build_label_table()

    # ── label table: every Mark + Loop start, global address space ──
    def _build_label_table(self):
        labels = {}
        for i, act in enumerate(self.actions):
            t = act.get("type", "")
            if t in ("Mark", "Loop start"):
                name = (act.get("value", "") or "").strip()
                if t == "Loop start":
                    name = "Loop start"
                if name:
                    labels[name] = i
        labels.setdefault("Loop start", 0)
        return labels

    def _resolve(self, name):
        return self._labels.get((name or "").strip())

    @pyqtSlot()
    def stop(self):
        self._is_running = False

    # ── interruptible sleep with optional countdown ──
    def _sleep(self, seconds, countdown=True):
        seconds = max(0.0, float(seconds))
        ticks = int(round(seconds * 10))
        for tick in range(ticks):
            if not self._is_running:
                break
            if countdown:
                self.hud_countdown.emit(seconds - tick / 10)
            time.sleep(0.1)
        if countdown:
            self.hud_countdown.emit(-1)

    # ── ask the HUD to step aside before clicking (x, y) ──
    def _avoid_hud(self, x, y):
        """Tell the HUD (GUI thread) to move away from (x, y), then wait
        a beat so the queued move() is applied before we actually click."""
        self.hud_avoid.emit(int(x), int(y))
        time.sleep(0.12)   # let the queued move() apply before we click

    # ── clipboard-based typing (accent-safe, matches RpaWorker) ──
    def _type_text(self, text):
        if text == "":
            return
        self.set_clipboard.emit(text)
        time.sleep(0.10)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.05)

    # ── decode base64 image to a cached temp PNG for PyAutoGUI ──
    def _decode_image(self, extra):
        b64 = extra.get("image_b64")
        if b64:
            digest = hashlib.md5(b64.encode("ascii")).hexdigest()
            path = os.path.join(tempfile.gettempdir(), f"seqrun_{digest}.png")
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    f.write(base64.b64decode(b64))
            return path
        path = extra.get("path", "")
        return path if path and os.path.exists(path) else None

    # ── column formatting (mirrors RpaWorker logic) ──
    def _format_column(self, extra, row_idx):
        col = int(extra.get("column", 0))
        fmt_type = extra.get("format", "Number")
        mask = extra.get("mask", "")
        operator = extra.get("operator", "(none)")
        operand = extra.get("operand", 0.0)
        raw = self.data.value(row_idx, col) if self.data.nrows else ""

        # ── Text / Raw: return the cell exactly as-is, no math, no formatting ──
        if fmt_type in ("Text", "Raw", "Text/Raw"):
            return "" if raw is None else str(raw)

        # (numeric path below — operators + format_value)
        if operator and operator != "(none)":
            try:
                base = float(str(raw).replace(",", "."))
                if operator == "x":
                    base *= operand
                elif operator == "÷":
                    base = base / operand if operand else base
                elif operator == "+":
                    base += operand
                elif operator == "-":
                    base -= operand
                raw = base
            except (ValueError, TypeError):
                pass
        return format_value(raw, fmt_type, mask)

    # ─────────────────────────────────────────────────────────
    #  MAIN LOOP — the single rule
    # ─────────────────────────────────────────────────────────
    @pyqtSlot()
    def run(self):
        try:
            self.hud_step.emit("Starting…",
                               f"focus target window ({self.start_delay:.0f}s)")
            self.log.emit(f"Starting in {self.start_delay:.0f}s… "
                          f"(focus the target window now)")
            self._sleep(self.start_delay, countdown=True)

            total   = max(self.data.nrows, 1)
            loop_at = self._labels.get("Loop start", 0)

            pc = 0
            row = 0
            guard = 0
            max_steps = max(10_000, len(self.actions) * total * 50)

            self.progress.emit(1, total)
            self.log.emit(f"\n=== Row 1/{total} ===")

            while self._is_running:
                guard += 1
                if guard > max_steps:
                    self.log.emit("⚠ Step limit reached (possible infinite jump). Stopping.")
                    break

                # ── THE ONE RULE: physical end → advance row → restart at Loop start ──
                if pc >= len(self.actions):
                    row += 1
                    if row >= total:
                        break
                    pc = loop_at
                    self.progress.emit(row + 1, total)
                    self.log.emit(f"\n=== Row {row + 1}/{total} ===")
                    continue

                act = self.actions[pc]
                try:
                    result = self._execute(act, row, pc + 1)
                except pyautogui.FailSafeException:
                    raise
                except Exception as e:
                    self.log.emit(f"  ✗ Step {pc + 1} ERROR: {e}")
                    break

                if not self._is_running:        # e.g. on_timeout=stop fired
                    break

                # explicit End sugar → behave like physical end
                if result == self._END:
                    pc = len(self.actions)
                    continue

                # wait-after (the explicit 'Wait' handles its own dwell)
                if act.get("type") not in ("Wait",):
                    self._sleep(float(act.get("wait", 0.0)), countdown=True)

                # jump (forward OR backward) vs. fall through
                if result is not None:
                    pc = result                  # resume AFTER the mark
                else:
                    pc += 1

            if self._is_running:
                self.log.emit("\n✅ All rows finished.")

        except pyautogui.FailSafeException:
            self.log.emit("⏹ FAILSAFE triggered (mouse in corner). Stopped.")
        except Exception:
            self.log.emit("Fatal error:\n" + traceback.format_exc())
        finally:
            self.hud_step.emit("Idle", "")
            self.hud_countdown.emit(-1)
            self.finished.emit()

    # ─────────────────────────────────────────────────────────
    #  Execute one action.
    #  Returns: None → advance pc; int → jump to that pc;
    #           self._END → trigger end-of-row.
    # ─────────────────────────────────────────────────────────
    def _execute(self, act, row_idx, step_no):
        t = act.get("type", "")
        value = act.get("value", "")
        extra = act.get("extra", {}) or {}

        # ── Image-based actions (timeout + on_timeout ladder) ──
        if t in _IMAGE_MOUSE or t == "Wait for image":
            return self._do_image(t, value, extra, step_no)

        # ── Coordinate-based mouse actions ──
        if t in _COORD_MOUSE:
            x, y = int(extra.get("x", 0)), int(extra.get("y", 0))
            verb = t.replace(" coord", "")                 # "Click coord" → "Click"
            desc = f"'{value}' " if value else ""
            self.hud_step.emit(t, f"{value}  ({x}, {y})" if value else f"({x}, {y})")
            self.log.emit(f"  → [{step_no}] {verb} {desc}at coord ({x},{y})")
            self._avoid_hud(x, y)
            if t == "Click coord":
                pyautogui.click(x, y)
            elif t == "Double-click coord":
                pyautogui.doubleClick(x, y)
            elif t == "Right-click coord":
                pyautogui.rightClick(x, y)
            else:
                pyautogui.moveTo(x, y)
            return None

        # ── Keyboard ──
        if t == "Press key":
            self.hud_step.emit("Press key", value)
            self.log.emit(f"  → [{step_no}] Press '{value}'")
            pyautogui.press(value)
            return None

        if t == "Hotkey (combo)":
            keys = [k.strip() for k in value.split("+") if k.strip()]
            self.hud_step.emit("Hotkey", " + ".join(keys))
            self.log.emit(f"  → [{step_no}] Hotkey {keys}")
            pyautogui.hotkey(*keys)
            return None

        if t == "Type text":
            self.hud_step.emit("Type text", value[:30])
            self.log.emit(f"  → [{step_no}] Type '{value}'")
            self._type_text(value)
            return None

        if t == "Type column value":
            text = self._format_column(extra, row_idx)
            self.hud_step.emit("Type column", f"col#{extra.get('column', 0)} = {text}")
            self.log.emit(f"  → [{step_no}] Type col#{extra.get('column', 0)} = '{text}'")
            self._type_text(text)
            return None

        # ── Marks (no-op when reached top-down; just labels) ──
        if t in ("Mark", "Loop start"):
            self.hud_step.emit(t, value)
            self.log.emit(f"  → [{step_no}] {t} '{value}'")
            return None

        if t == "Go to Mark":
            target = self._resolve(value)
            if target is None:
                self.log.emit(f"  ⚠ [{step_no}] Mark '{value}' not found. Stopping.")
                self._is_running = False
                return None
            self.log.emit(f"  ↪ [{step_no}] Go to '{value}' (step {target + 1})")
            return target + 1            # resume AFTER the mark, per run_idea.txt

        # ── Optional End sugar (mark named "End" executed, not jumped over) ──
        if t == "End":
            self.log.emit(f"  ⏭ [{step_no}] End → next row.")
            return self._END

        # ── Scroll ──
        if t == "Scroll to begin":
            self.hud_step.emit("Scroll", "to begin")
            self.log.emit(f"  → [{step_no}] Scroll to begin")
            pyautogui.scroll(2000)
            return None

        if t == "Scroll to end":
            self.hud_step.emit("Scroll", "to end")
            self.log.emit(f"  → [{step_no}] Scroll to end")
            pyautogui.scroll(-2000)
            return None

        # ── Unknown type → no-op ──
        self.log.emit(f"  ? [{step_no}] Unknown action '{t}' (skipped).")
        return None

    # ── Image search with countdown + on_timeout ladder ──
    def _do_image(self, t, value, extra, step_no):
        desc = value or t
        timeout = float(extra.get("timeout", 5.0))
        img_path = self._decode_image(extra)

        if img_path is None:
            self.log.emit(f"  ✗ [{step_no}] No image data for '{desc}'.")
            return self._on_timeout_jump(extra, step_no)

        self.log.emit(f"  → [{step_no}] {t} '{desc}' (try {timeout:g}s)")
        deadline = time.time() + timeout
        loc = None
        while time.time() < deadline:
            if not self._is_running:
                return None
            self.hud_step.emit(desc, "searching…")
            self.hud_countdown.emit(max(0.0, deadline - time.time()))
            loc = self._locate(img_path)
            if loc:
                break
            time.sleep(0.25)
        self.hud_countdown.emit(-1)

        if loc is None:
            self.log.emit(f"  ⚠ [{step_no}] Image '{desc}' not found within {timeout:g}s.")
            return self._on_timeout_jump(extra, step_no)

        self.hud_step.emit(desc, f"found ({int(loc.x)}, {int(loc.y)})")
        if t == "Wait for image":
            return None
        self._avoid_hud(loc.x, loc.y)      # ← move HUD away from the match before clicking
        if t == "Click image":
            pyautogui.click(loc)
        elif t == "Double-click image":
            pyautogui.doubleClick(loc)
        elif t == "Right-click image":
            pyautogui.rightClick(loc)
        else:                                       # Move to image
            pyautogui.moveTo(loc)
        return None

    def _on_timeout_jump(self, extra, step_no):
        mode = extra.get("on_timeout", "stop")
        if mode == "jump":
            mark = extra.get("on_timeout_mark", "")
            target = self._resolve(mark)
            if target is not None:
                self.log.emit(f"  ↪ [{step_no}] Timeout → jump to '{mark}' (step {target + 1})")
                return target + 1
            self.log.emit(f"  ⚠ [{step_no}] Jump target '{mark}' not found.")
        self.log.emit(f"  ⏹ [{step_no}] Timeout → stop.")
        self._is_running = False
        return None

    def _locate(self, img_path):
        """Locate image center. Use confidence only if OpenCV is present."""
        try:
            if _HAS_CV2:
                return pyautogui.locateCenterOnScreen(img_path, confidence=0.8)
            return pyautogui.locateCenterOnScreen(img_path)
        except pyautogui.ImageNotFoundException:
            return None
        except Exception:
            # Any other transient failure → treat as "not found this tick"
            return None

