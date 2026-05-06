"""
RAMCOD — Main Window + Entry Point
Author : Alonso Martin Diez - Biomedical Engineering - UEM 2026
"""
from __future__ import annotations
import sys, os, math

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QStackedWidget,
    QVBoxLayout, QHBoxLayout, QGroupBox, QPushButton,
    QLabel, QSizePolicy, QStatusBar, QMessageBox, QFrame,
)
from PyQt5.QtCore  import Qt, QTimer, QPropertyAnimation, QEasingCurve, pyqtProperty
from PyQt5.QtGui   import (
    QFont, QColor, QPainter, QBrush, QLinearGradient,
    QRadialGradient, QPen, QPolygonF,
)
from PyQt5.QtCore import QPointF

from ramcod.serial_comm   import RAMCODSerial
from ramcod.matlab_bridge import MATLABBridge
from ramcod.gui_constants import (
    LEDIndicator, HRule, GlowLabel, PAL, SENSOR_COLORS,
    APP_NAME, APP_VERSION, APP_SUBTITLE, APP_AUTHOR,
    N_SENSORS, APP_STYLESHEET,
)
from ramcod.gui_setup    import ConnectionPanel, SensorPanel, CalibrationWizard, ProfilePanel
from ramcod.gui_training import TrainingPanel
from ramcod.user_session import UserSession
from ramcod.user_select  import UserSelectDialog, AvatarCircle


# ══════════════════════════════════════════════════════════════════════════════
# Animated background canvas
# ══════════════════════════════════════════════════════════════════════════════

class NeuralBackground(QWidget):
    """Animated grid + floating dots background."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._tick = 0
        t = QTimer(self)
        t.timeout.connect(self._advance)
        t.start(50)

    def _advance(self):
        self._tick += 1
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()

        # Dark gradient base
        grad = QLinearGradient(0, 0, 0, H)
        grad.setColorAt(0, QColor("#070F18"))
        grad.setColorAt(1, QColor("#0A1628"))
        p.fillRect(0, 0, W, H, grad)

        # Grid lines
        p.setPen(QPen(QColor(0, 229, 160, 12), 1))
        step = 48
        for x in range(0, W, step):
            p.drawLine(x, 0, x, H)
        for y in range(0, H, step):
            p.drawLine(0, y, W, y)

        # Animated accent line (horizontal scan)
        scan_y = int((self._tick * 2) % (H + 40)) - 20
        scan_grad = QLinearGradient(0, scan_y, W, scan_y)
        scan_grad.setColorAt(0,   QColor(0, 229, 160, 0))
        scan_grad.setColorAt(0.4, QColor(0, 229, 160, 30))
        scan_grad.setColorAt(0.5, QColor(0, 229, 160, 60))
        scan_grad.setColorAt(0.6, QColor(0, 229, 160, 30))
        scan_grad.setColorAt(1,   QColor(0, 229, 160, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(scan_grad)
        p.drawRect(0, scan_y - 1, W, 3)

        # Floating dots
        import math
        for i in range(8):
            phase = self._tick * 0.04 + i * 0.8
            x = int(W * (0.1 + 0.12 * i) + math.sin(phase * 0.7) * 30)
            y = int(H * 0.5 + math.cos(phase) * (H * 0.35))
            r = 3 + int(math.sin(phase * 1.3) * 1.5)
            alpha = 60 + int(math.sin(phase * 1.1) * 40)
            p.setBrush(QBrush(QColor(0, 229, 160, alpha)))
            p.setPen(Qt.NoPen)
            p.drawEllipse(x - r, y - r, r*2, r*2)

        p.end()


# ══════════════════════════════════════════════════════════════════════════════
# User badge widget (header)
# ══════════════════════════════════════════════════════════════════════════════

class UserBadge(QWidget):
    """Shows avatar circle + username in the header."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setSpacing(8)
        lay.setContentsMargins(0, 0, 0, 0)

        self._avatar = AvatarCircle("G", 32)
        self._name   = QLabel("Guest")
        self._name.setStyleSheet(
            f"color: {PAL['accent']}; font-size: 12px;"
            f" font-family: 'Consolas', monospace; letter-spacing: 1px;"
        )
        lay.addWidget(self._avatar)
        lay.addWidget(self._name)

    def refresh(self):
        self._avatar.set_letter(UserSession.avatar)
        self._name.setText(UserSession.display_name())


# ══════════════════════════════════════════════════════════════════════════════
# Main Window
# ══════════════════════════════════════════════════════════════════════════════

class MainWindow(QMainWindow):
    def __init__(self, bridge: MATLABBridge):
        super().__init__()
        self._bridge    = bridge
        self._serial: RAMCODSerial | None = None
        self._active: list[int]            = []
        self._noise:  dict                 = {}
        self._sens:   list[float]          = [3.0] * N_SENSORS

        self.setWindowTitle(f"{APP_NAME} — {APP_SUBTITLE}")
        self.setMinimumSize(1280, 820)
        self.setStyleSheet(APP_STYLESHEET)
        self._build_ui()
        self._update_backend_badge()

    # ── Build ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setSpacing(0)
        root.setContentsMargins(0, 0, 0, 0)

        root.addWidget(self._build_header())

        self._stack = QStackedWidget()
        root.addWidget(self._stack)

        self._setup_page = self._build_setup_page()
        self._stack.addWidget(self._setup_page)

        self._training = TrainingPanel()
        self._training.back_requested.connect(self._show_setup)
        self._stack.addWidget(self._training)

        sb = QStatusBar()
        self.setStatusBar(sb)
        sb.showMessage(f"  {APP_NAME} v{APP_VERSION}  —  {APP_AUTHOR}")

    def _build_header(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(58)
        bar.setStyleSheet(f"""
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                stop:0 {PAL['panel']}, stop:1 {PAL['dark']});
            border-bottom: 1px solid {PAL['border']};
        """)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 0, 20, 0)
        lay.setSpacing(16)

        # Logo
        logo = QLabel(APP_NAME)
        logo.setStyleSheet(
            f"font-size: 28px; font-weight: bold; color: {PAL['accent']};"
            f" font-family: 'Consolas', monospace; letter-spacing: 8px;"
        )
        lay.addWidget(logo)

        sep = QLabel("//")
        sep.setStyleSheet(f"color: {PAL['border']}; font-size: 18px;")
        lay.addWidget(sep)

        sub = QLabel(APP_SUBTITLE.upper())
        sub.setStyleSheet(
            f"color: {PAL['text_sec']}; font-size: 10px;"
            f" font-family: 'Consolas', monospace; letter-spacing: 3px;"
        )
        lay.addWidget(sub)
        lay.addStretch()

        self._backend_badge = QLabel("")
        self._backend_badge.setStyleSheet(
            f"background: {PAL['mid']}; color: {PAL['accent2']};"
            f" border: 1px solid {PAL['border']}; border-radius: 4px;"
            f" padding: 3px 10px; font-size: 10px; font-family: 'Consolas';"
            f" letter-spacing: 1px;"
        )
        lay.addWidget(self._backend_badge)

        self._conn_badge = QLabel("◉  DISCONNECTED")
        self._conn_badge.setStyleSheet(
            f"color: {PAL['danger']}; font-size: 10px;"
            f" font-family: 'Consolas', monospace; letter-spacing: 2px;"
            f" padding-left: 12px;"
        )
        lay.addWidget(self._conn_badge)

        # User badge
        self._user_badge = UserBadge()
        self._user_badge.refresh()
        lay.addWidget(self._user_badge)

        return bar

    def _build_setup_page(self) -> QWidget:
        # Animated background fills the page
        page = QWidget()
        page.setObjectName("setupPage")

        # Background
        self._bg = NeuralBackground(page)
        self._bg.setAttribute(Qt.WA_TransparentForMouseEvents)

        layout = QHBoxLayout(page)
        layout.setSpacing(20)
        layout.setContentsMargins(24, 20, 24, 20)

        # ── Left column ────────────────────────────────────────────
        left = QVBoxLayout()
        left.setSpacing(14)

        self._conn_panel = ConnectionPanel()
        self._conn_panel.connected.connect(self._on_connected)
        self._conn_panel.disconnected.connect(self._on_disconnected)
        self._conn_panel.setStyleSheet(self._card_style())
        left.addWidget(self._conn_panel)

        self._sensor_panel = SensorPanel()
        self._sensor_panel.sensors_confirmed.connect(self._on_sensors_ok)
        self._sensor_panel.setStyleSheet(self._card_style())
        left.addWidget(self._sensor_panel)

        # Training step
        step3 = QGroupBox("③  TRAINING")
        step3.setStyleSheet(self._card_style())
        s3lay = QVBoxLayout(step3)
        s3lay.setSpacing(10)

        note = QLabel(
            "Calibrate to record baseline noise on first session.\n"
            "Load a profile to skip calibration in future sessions."
        )
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {PAL['text_sec']}; font-size: 11px;")
        s3lay.addWidget(note)

        self._calib_btn = QPushButton("⚙  CALIBRATE")
        self._calib_btn.setEnabled(False)
        self._calib_btn.setMinimumHeight(36)
        self._calib_btn.clicked.connect(self._run_calibration)
        s3lay.addWidget(self._calib_btn)

        self._calib_status = QLabel("NOT CALIBRATED")
        self._calib_status.setAlignment(Qt.AlignCenter)
        self._calib_status.setStyleSheet(
            f"color: {PAL['warn']}; font-size: 10px;"
            f" font-family: 'Consolas', monospace; letter-spacing: 2px;"
        )
        s3lay.addWidget(self._calib_status)

        self._train_btn = QPushButton("▶  START TRAINING")
        self._train_btn.setEnabled(False)
        self._train_btn.setMinimumHeight(46)
        self._train_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {PAL['accent_dk']}, stop:1 {PAL['accent']});
                color: #070F18;
                border: none;
                border-radius: 8px;
                font-size: 14px;
                font-weight: bold;
                font-family: 'Consolas', monospace;
                letter-spacing: 3px;
                padding: 10px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {PAL['accent']}, stop:1 {PAL['accent2']});
            }}
            QPushButton:disabled {{
                background: {PAL['mid']};
                color: #1A3A50;
            }}
        """)
        self._train_btn.clicked.connect(self._show_training)
        s3lay.addWidget(self._train_btn)
        left.addWidget(step3)
        left.addStretch()
        layout.addLayout(left, 3)

        # ── Right column ───────────────────────────────────────────
        right = QVBoxLayout()
        right.setSpacing(14)

        self._profile_panel = ProfilePanel()
        self._profile_panel.profile_loaded.connect(self._on_profile_loaded)
        self._profile_panel.setStyleSheet(self._card_style())
        right.addWidget(self._profile_panel)

        right.addWidget(self._build_instructions())
        right.addStretch()
        layout.addLayout(right, 2)

        return page

    def _card_style(self) -> str:
        return f"""
            QGroupBox {{
                background: rgba(10, 22, 40, 0.85);
                border: 1px solid {PAL['border']};
                border-radius: 10px;
            }}
        """

    def _build_instructions(self) -> QGroupBox:
        box = QGroupBox("HOW TO USE")
        box.setStyleSheet(self._card_style())
        lay = QVBoxLayout(box)
        lay.setSpacing(4)
        steps = [
            ("01", "Connect the Arduino board and click Search Board."),
            ("02", "Attach EMG electrodes, select sensors, Check Electrodes."),
            ("03", "Click Calibrate — keep muscles relaxed for 10 s."),
            ("04", "Save your profile to skip calibration next time."),
            ("05", "Click Start Training. Contract muscle → servo activates."),
            ("06", "Adjust Sensitivity sliders to tune the threshold."),
        ]
        for num, text in steps:
            row = QHBoxLayout()
            n = QLabel(num)
            n.setFixedWidth(28)
            n.setStyleSheet(
                f"color: {PAL['accent']}; font-size: 11px;"
                f" font-family: 'Consolas'; font-weight: bold;"
            )
            t = QLabel(text)
            t.setWordWrap(True)
            t.setStyleSheet(f"color: {PAL['text_sec']}; font-size: 11px;")
            row.addWidget(n)
            row.addWidget(t, 1)
            lay.addLayout(row)
        return box

    # ── Navigation ──────────────────────────────────────────────────────────

    def _show_setup(self):
        self._stack.setCurrentIndex(0)

    def _show_training(self):
        self._training.configure(
            serial=self._serial, bridge=self._bridge,
            active=self._active, noise=self._noise, sens=self._sens,
        )
        self._stack.setCurrentIndex(1)

    # ── Handlers ────────────────────────────────────────────────────────────

    def _on_connected(self, serial: RAMCODSerial):
        self._serial = serial
        self._sensor_panel.set_serial(serial)
        mode = getattr(serial, "mode", "hardware")
        if mode == "simulation":
            self._conn_badge.setText("◉  WOKWI SIMULATION")
            self._conn_badge.setStyleSheet(
                f"color: {PAL['accent2']}; font-size: 10px;"
                f" font-family: 'Consolas'; letter-spacing: 2px; padding-left:12px;"
            )
        else:
            self._conn_badge.setText(f"◉  {serial.port}")
            self._conn_badge.setStyleSheet(
                f"color: {PAL['success']}; font-size: 10px;"
                f" font-family: 'Consolas'; letter-spacing: 2px; padding-left:12px;"
            )
        self.statusBar().showMessage(f"  Connected — {serial.port}  |  mode: {mode}")

    def _on_disconnected(self):
        self._serial = None
        self._conn_badge.setText("◉  DISCONNECTED")
        self._conn_badge.setStyleSheet(
            f"color: {PAL['danger']}; font-size: 10px;"
            f" font-family: 'Consolas'; letter-spacing: 2px; padding-left:12px;"
        )
        self._calib_btn.setEnabled(False)
        self._train_btn.setEnabled(False)

    def _on_sensors_ok(self, active: list[int]):
        self._active = active
        self._calib_btn.setEnabled(True)
        if self._noise.get("is_calibrated"):
            self._train_btn.setEnabled(True)

    def _run_calibration(self):
        if not self._serial or not self._active:
            return
        wiz = CalibrationWizard(self._serial, self._bridge, self._active, self)
        wiz.calibration_done.connect(self._on_calibrated)
        wiz.exec_()

    def _on_calibrated(self, noise: dict):
        self._noise = noise
        self._profile_panel.set_calibration(noise, self._sens)
        self._calib_status.setText("✔  CALIBRATED")
        self._calib_status.setStyleSheet(
            f"color: {PAL['success']}; font-size: 10px;"
            f" font-family: 'Consolas'; letter-spacing: 2px;"
        )
        self._train_btn.setEnabled(True)

    def _on_profile_loaded(self, noise: dict, sens: list[float]):
        self._noise = noise
        self._sens  = sens
        self._calib_status.setText("✔  PROFILE LOADED")
        self._calib_status.setStyleSheet(
            f"color: {PAL['success']}; font-size: 10px;"
            f" font-family: 'Consolas'; letter-spacing: 2px;"
        )
        if self._active:
            self._train_btn.setEnabled(True)

    def _update_backend_badge(self):
        if self._bridge.backend == "matlab":
            self._backend_badge.setText("MATLAB ENGINE ✔")
            self._backend_badge.setStyleSheet(
                f"background: {PAL['mid']}; color: {PAL['success']};"
                f" border: 1px solid {PAL['success']}; border-radius: 4px;"
                f" padding: 3px 10px; font-size: 10px; font-family: 'Consolas';"
            )
        else:
            self._backend_badge.setText("SCIPY BACKEND")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_bg"):
            self._bg.resize(self._setup_page.size())

    def closeEvent(self, event):
        if self._serial: self._serial.close()
        if self._bridge: self._bridge.close()
        super().closeEvent(event)


# ══════════════════════════════════════════════════════════════════════════════
# Entry point
# ══════════════════════════════════════════════════════════════════════════════

def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setFont(QFont("Consolas", 10))
    app.setStyleSheet(APP_STYLESHEET)

    # User selection screen
    dlg = UserSelectDialog()
    dlg.exec_()

    # Start MATLAB bridge
    bridge = MATLABBridge()

    win = MainWindow(bridge)
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
