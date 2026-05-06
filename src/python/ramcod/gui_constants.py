"""
ramcod/gui_constants.py
─────────────────────────
Shared constants, theme, palette, reusable widgets.
Author : Alonso Martin Diez - Biomedical Engineering - UEM 2026
"""
from __future__ import annotations
import os
from PyQt5.QtWidgets import QWidget, QLabel, QFrame
from PyQt5.QtCore    import Qt, QTimer
from PyQt5.QtGui     import QPainter, QColor, QPen, QBrush, QLinearGradient, QRadialGradient

# ── App info ───────────────────────────────────────────────────────────────
APP_NAME     = "RAMCOD"
APP_VERSION  = "2.0"
APP_SUBTITLE = "Myoelectric Control Training System"
APP_AUTHOR   = "Alonso Martín Díez · Biomedical Engineering · UEM 2026"

# ── Paths ──────────────────────────────────────────────────────────────────
_HERE        = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(_HERE, "..", "..", "profiles")
os.makedirs(PROFILES_DIR, exist_ok=True)  # auto-create on first run

# ── Acquisition ────────────────────────────────────────────────────────────
SAMPLE_RATE  = 1000.0
N_SENSORS    = 4
WINDOW_MS    = 50
WINDOW_SAMPS = int(SAMPLE_RATE * WINDOW_MS / 1000)
SCROLL_SEC   = 10
CALIB_SECS   = 10

# ── Palette ────────────────────────────────────────────────────────────────
PAL = {
    "dark":      "#070F18",
    "dark2":     "#0D1B2A",
    "mid":       "#112233",
    "panel":     "#0A1628",
    "card":      "#0F1E30",
    "accent":    "#00E5A0",
    "accent2":   "#00B4D8",
    "accent_dk": "#008A60",
    "accent_glow":"#00E5A055",
    "text":      "#E0F2EE",
    "text_sec":  "#5A9080",
    "warn":      "#FF7043",
    "danger":    "#F44336",
    "success":   "#00E5A0",
    "white":     "#FFFFFF",
    "border":    "#1A3A50",
}

SENSOR_COLORS = ["#00B4D8", "#FF5252", "#69F0AE", "#FFD740"]

# ── Global stylesheet ──────────────────────────────────────────────────────
APP_STYLESHEET = f"""
    * {{
        font-family: 'Consolas', 'Courier New', monospace;
    }}
    QMainWindow, QDialog, QWidget {{
        background: {PAL['dark']};
        color: {PAL['text']};
    }}
    QGroupBox {{
        border: 1px solid {PAL['border']};
        border-radius: 8px;
        margin-top: 12px;
        font-weight: bold;
        font-size: 12px;
        color: {PAL['accent']};
        padding: 12px 10px 10px 10px;
        letter-spacing: 1px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
        background: {PAL['dark']};
    }}
    QPushButton {{
        background: {PAL['mid']};
        color: {PAL['text']};
        border: 1px solid {PAL['border']};
        border-radius: 6px;
        padding: 8px 16px;
        font-size: 12px;
        font-family: 'Consolas', monospace;
        letter-spacing: 1px;
    }}
    QPushButton:hover {{
        background: {PAL['accent_dk']};
        border-color: {PAL['accent']};
        color: {PAL['accent']};
    }}
    QPushButton:pressed {{ background: #003322; }}
    QPushButton:disabled {{ color: #2A4A40; border-color: #0F2030; }}
    QLabel {{ color: {PAL['text']}; }}
    QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit {{
        background: {PAL['mid']};
        color: {PAL['accent']};
        border: 1px solid {PAL['border']};
        border-radius: 4px;
        padding: 4px 8px;
        font-family: 'Consolas', monospace;
        font-size: 12px;
    }}
    QListWidget {{
        background: {PAL['mid']};
        border: 1px solid {PAL['border']};
        border-radius: 6px;
        outline: none;
        font-family: 'Consolas', monospace;
    }}
    QListWidget::item {{ padding: 6px 10px; border-radius: 4px; }}
    QListWidget::item:selected {{
        background: {PAL['accent_dk']};
        color: {PAL['accent']};
    }}
    QListWidget::item:hover {{ background: #1A3A50; }}
    QProgressBar {{
        background: {PAL['mid']};
        border: 1px solid {PAL['accent']};
        border-radius: 4px;
        text-align: center;
        color: {PAL['accent']};
        font-family: 'Consolas', monospace;
        font-size: 11px;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
            stop:0 {PAL['accent_dk']}, stop:1 {PAL['accent']});
        border-radius: 3px;
    }}
    QCheckBox {{ color: {PAL['text']}; spacing: 8px; font-family: 'Consolas', monospace; }}
    QCheckBox::indicator {{
        width: 16px; height: 16px;
        border: 1px solid {PAL['border']};
        border-radius: 3px;
        background: {PAL['mid']};
    }}
    QCheckBox::indicator:checked {{
        background: {PAL['accent']};
        border-color: {PAL['accent']};
    }}
    QStatusBar {{
        background: {PAL['panel']};
        color: {PAL['text_sec']};
        font-size: 11px;
        font-family: 'Consolas', monospace;
        border-top: 1px solid {PAL['border']};
    }}
    QScrollBar:vertical {{
        background: {PAL['mid']}; width: 6px; border-radius: 3px;
    }}
    QScrollBar::handle:vertical {{
        background: {PAL['accent_dk']}; border-radius: 3px; min-height: 20px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""

# ══════════════════════════════════════════════════════════════════════════════
# Reusable widgets
# ══════════════════════════════════════════════════════════════════════════════

class LEDIndicator(QWidget):
    STATES = {
        "off":    QColor("#1A3A50"),
        "green":  QColor("#00E5A0"),
        "red":    QColor("#F44336"),
        "yellow": QColor("#FFD740"),
        "blue":   QColor("#00B4D8"),
        "teal":   QColor("#00E5A0"),
        "purple": QColor("#CE93D8"),
    }
    def __init__(self, size=16, parent=None):
        super().__init__(parent)
        self._color = self.STATES["off"]
        self.setFixedSize(size, size)

    def set_state(self, state: str):
        self._color = self.STATES.get(state, self.STATES["off"])
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # Glow effect
        glow = QRadialGradient(self.width()/2, self.height()/2, self.width()/2)
        glow.setColorAt(0, self._color)
        glow.setColorAt(0.6, self._color)
        glow.setColorAt(1, QColor(0,0,0,0))
        p.setBrush(QBrush(glow))
        p.setPen(Qt.NoPen)
        p.drawEllipse(0, 0, self.width(), self.height())


class ActivationFlash(QLabel):
    def __init__(self, sensor_idx: int, height: int = 6, parent=None):
        super().__init__(parent)
        c = SENSOR_COLORS[sensor_idx]
        self._on  = f"background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 transparent,stop:0.3 {c},stop:0.7 {c},stop:1 transparent); border-radius:3px;"
        self._off = "background: transparent; border-radius: 3px;"
        self.setFixedHeight(height)
        self.setStyleSheet(self._off)
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.timeout.connect(lambda: self.setStyleSheet(self._off))

    def flash(self, ms=400):
        self.setStyleSheet(self._on)
        self._t.start(ms)


class HRule(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.HLine)
        self.setStyleSheet(f"color: {PAL['border']}; margin: 2px 0;")


class GlowLabel(QLabel):
    """Label with neon glow text effect via stylesheet."""
    def __init__(self, text="", color=None, size=14, parent=None):
        super().__init__(text, parent)
        c = color or PAL["accent"]
        self.setStyleSheet(
            f"color: {c}; font-size: {size}px; font-weight: bold;"
            f" font-family: 'Consolas', monospace; letter-spacing: 2px;"
        )
