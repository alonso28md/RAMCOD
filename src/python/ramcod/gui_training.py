"""
ramcod/gui_training.py
────────────────────────
Training panel — redesigned with user card in sidebar.
Author : Alonso Martin Diez - Biomedical Engineering - UEM 2026
"""
from __future__ import annotations
import math
import numpy as np

from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QLabel, QSpinBox, QDoubleSpinBox,
    QFrame, QMessageBox, QSizePolicy,
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui  import (
    QPainter, QColor, QBrush, QLinearGradient, QPen, QFont,
)
import pyqtgraph as pg

from ramcod.serial_comm    import RAMCODSerial
from ramcod.matlab_bridge  import MATLABBridge
from ramcod.activation     import ActivationController
from ramcod.worker         import AcquisitionWorker
from ramcod.user_session   import UserSession
from ramcod.gui_constants  import (
    LEDIndicator, ActivationFlash, HRule, PAL, SENSOR_COLORS,
    N_SENSORS, SAMPLE_RATE, WINDOW_SAMPS, SCROLL_SEC,
)
from ramcod.user_select import AvatarCircle


# ── Mini signal preview (sparkline) ──────────────────────────────────────────

class SparkBar(QWidget):
    """Animated RMS level bar with glow."""
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self._color  = QColor(color)
        self._ratio  = 0.0
        self.setFixedHeight(8)

    def set_ratio(self, r: float):
        self._ratio = min(max(r, 0.0), 1.3)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        # Track
        p.setBrush(QBrush(QColor(PAL["mid"])))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, W, H, 3, 3)
        # Fill
        fill_w = int(min(self._ratio, 1.0) * W)
        if fill_w > 0:
            c = self._color if self._ratio < 1.0 else QColor(PAL["warn"])
            grad = QLinearGradient(0, 0, fill_w, 0)
            grad.setColorAt(0, QColor(PAL["accent_dk"]))
            grad.setColorAt(1, c)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(0, 0, fill_w, H, 3, 3)
        p.end()


# ══════════════════════════════════════════════════════════════════════════════
# Training Panel
# ══════════════════════════════════════════════════════════════════════════════

class TrainingPanel(QWidget):
    back_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._serial:  RAMCODSerial | None      = None
        self._bridge:  MATLABBridge | None      = None
        self._active:  list[int]                = []
        self._noise:   dict                     = {}
        self._sens:    list[float]              = [3.0] * N_SENSORS
        self._worker:  AcquisitionWorker | None = None
        self._ctrl:    ActivationController | None = None

        scroll_n         = int(SAMPLE_RATE * SCROLL_SEC)
        self._raw_buf    = np.zeros((scroll_n, N_SENSORS))
        self._flt_buf    = np.zeros((scroll_n, N_SENSORS))
        self._write_pos  = 0
        self._sample_idx = 0
        self._scroll_n   = scroll_n

        self._build_ui()

    # ── Build ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setSpacing(0)
        root.setContentsMargins(0, 0, 0, 0)

        # ── Plot area ──────────────────────────────────────────────
        plot_container = QWidget()
        plot_container.setStyleSheet(f"background: {PAL['dark']};")
        plot_lay = QVBoxLayout(plot_container)
        plot_lay.setSpacing(6)
        plot_lay.setContentsMargins(16, 12, 8, 12)

        # Header
        hdr = QHBoxLayout()
        title = QLabel("REAL-TIME EMG")
        title.setStyleSheet(
            f"font-size: 14px; font-weight: bold; color: {PAL['accent']};"
            f" font-family: 'Consolas'; letter-spacing: 4px;"
        )
        hdr.addWidget(title)
        hdr.addStretch()
        self._fs_lbl = QLabel("fs: —")
        self._fs_lbl.setStyleSheet(
            f"color: {PAL['text_sec']}; font-size: 11px; font-family: 'Consolas';"
        )
        hdr.addWidget(self._fs_lbl)
        self._mode_lbl = QLabel("")
        self._mode_lbl.setStyleSheet(
            f"color: {PAL['accent2']}; font-size: 10px; font-family: 'Consolas';"
            f" padding-left: 12px; letter-spacing: 1px;"
        )
        hdr.addWidget(self._mode_lbl)
        plot_lay.addLayout(hdr)

        # pyqtgraph setup
        pg.setConfigOptions(antialias=True, background=PAL["dark"], foreground=PAL["text_sec"])

        self._pg_raw  = []
        self._pg_flt  = []
        self._crv_raw = []
        self._crv_flt = []

        for row_title, is_raw in [("RAW SIGNAL", True), ("FILTERED  10–200 Hz", False)]:
            lbl = QLabel(row_title)
            lbl.setStyleSheet(
                f"color: {PAL['text_sec']}; font-size: 9px; font-family: 'Consolas';"
                f" letter-spacing: 3px; padding: 4px 0 2px 0;"
            )
            plot_lay.addWidget(lbl)

            row_w = QWidget()
            row_w.setStyleSheet("background: transparent;")
            row_lay = QHBoxLayout(row_w)
            row_lay.setSpacing(6)
            row_lay.setContentsMargins(0, 0, 0, 0)

            for i in range(N_SENSORS):
                color = SENSOR_COLORS[i]
                pw = pg.PlotWidget()
                pw.setBackground(PAL["dark2"])
                pw.showGrid(x=False, y=True, alpha=0.12)
                pw.setLabel("left", "ADC" if is_raw else "μV", color=PAL["text_sec"], size="9pt")
                pw.getAxis("left").setStyle(tickFont=QFont("Consolas", 8))
                pw.getAxis("bottom").setStyle(tickFont=QFont("Consolas", 8))
                pw.setTitle(f"S{i+1}", color=color, size="10pt")
                if is_raw:
                    pw.setYRange(-30, 1080)
                else:
                    pw.setYRange(-380, 380)
                pw.setMinimumHeight(160)
                # Style the plot frame
                pw.setStyleSheet(f"border: 1px solid {PAL['border']}; border-radius: 6px;")
                crv = pw.plot(pen=pg.mkPen(color=color, width=1.2))
                row_lay.addWidget(pw)
                if is_raw:
                    self._pg_raw.append(pw)
                    self._crv_raw.append(crv)
                else:
                    self._pg_flt.append(pw)
                    self._crv_flt.append(crv)

            plot_lay.addWidget(row_w)

        root.addWidget(plot_container, 5)

        # ── Sidebar ────────────────────────────────────────────────
        sidebar = QWidget()
        sidebar.setFixedWidth(220)
        sidebar.setStyleSheet(f"""
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                stop:0 {PAL['panel']}, stop:1 {PAL['dark']});
            border-left: 1px solid {PAL['border']};
        """)
        side_lay = QVBoxLayout(sidebar)
        side_lay.setSpacing(10)
        side_lay.setContentsMargins(14, 16, 14, 16)

        # ── User card ──────────────────────────────────────────────
        user_card = QWidget()
        user_card.setStyleSheet(f"""
            background: {PAL['mid']};
            border: 1px solid {PAL['border']};
            border-radius: 10px;
        """)
        user_lay = QVBoxLayout(user_card)
        user_lay.setSpacing(6)
        user_lay.setContentsMargins(12, 12, 12, 12)

        avatar_row = QHBoxLayout()
        avatar_row.addStretch()
        self._avatar = AvatarCircle("G", 52)
        avatar_row.addWidget(self._avatar)
        avatar_row.addStretch()
        user_lay.addLayout(avatar_row)

        self._username_lbl = QLabel("Guest")
        self._username_lbl.setAlignment(Qt.AlignCenter)
        self._username_lbl.setStyleSheet(
            f"color: {PAL['accent']}; font-size: 13px; font-weight: bold;"
            f" font-family: 'Consolas'; letter-spacing: 2px;"
        )
        user_lay.addWidget(self._username_lbl)

        self._save_sens_btn = QPushButton("SAVE SENSITIVITY")
        self._save_sens_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {PAL['accent2']};
                border: 1px solid {PAL['border']};
                border-radius: 4px;
                font-size: 9px;
                font-family: 'Consolas';
                letter-spacing: 1px;
                padding: 5px;
            }}
            QPushButton:hover {{
                border-color: {PAL['accent2']};
                background: {PAL['mid']};
            }}
        """)
        self._save_sens_btn.clicked.connect(self._save_sensitivity)
        user_lay.addWidget(self._save_sens_btn)
        side_lay.addWidget(user_card)

        side_lay.addWidget(HRule())

        # ── Start / Stop ───────────────────────────────────────────
        self._start_btn = QPushButton("▶  START")
        self._start_btn.setMinimumHeight(40)
        self._start_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {PAL['accent_dk']}, stop:1 {PAL['accent']});
                color: #070F18; font-size: 13px; font-weight: bold;
                font-family: 'Consolas'; letter-spacing: 2px;
                border: none; border-radius: 6px;
            }}
            QPushButton:hover {{
                background: {PAL['accent']};
            }}
        """)
        self._stop_btn = QPushButton("■  STOP")
        self._stop_btn.setMinimumHeight(40)
        self._stop_btn.setEnabled(False)
        self._stop_btn.setStyleSheet(f"""
            QPushButton {{
                background: {PAL['danger']};
                color: #fff; font-size: 13px; font-weight: bold;
                font-family: 'Consolas'; letter-spacing: 2px;
                border: none; border-radius: 6px;
            }}
            QPushButton:disabled {{
                background: {PAL['mid']}; color: #2A4A40;
            }}
        """)
        self._start_btn.clicked.connect(self._start)
        self._stop_btn.clicked.connect(self._stop)
        side_lay.addWidget(self._start_btn)
        side_lay.addWidget(self._stop_btn)

        # Duration
        dur_row = QHBoxLayout()
        dur_lbl = QLabel("DURATION")
        dur_lbl.setStyleSheet(
            f"color: {PAL['text_sec']}; font-size: 9px; font-family: 'Consolas'; letter-spacing: 2px;"
        )
        self._dur_spin = QSpinBox()
        self._dur_spin.setRange(10, 60)
        self._dur_spin.setSingleStep(10)
        self._dur_spin.setValue(30)
        self._dur_spin.setSuffix(" s")
        dur_row.addWidget(dur_lbl)
        dur_row.addStretch()
        dur_row.addWidget(self._dur_spin)
        side_lay.addLayout(dur_row)

        # Test mode
        self._test_btn = QPushButton("⚡  SINE TEST")
        self._test_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {PAL['accent2']};
                border: 1px solid {PAL['border']};
                border-radius: 4px;
                font-size: 10px;
                font-family: 'Consolas';
                letter-spacing: 1px;
                padding: 6px;
            }}
            QPushButton:hover {{
                border-color: {PAL['accent2']};
                background: {PAL['mid']};
            }}
        """)
        self._test_btn.clicked.connect(self._start_test)
        side_lay.addWidget(self._test_btn)

        side_lay.addWidget(HRule())

        # ── Sensitivity ────────────────────────────────────────────
        sens_lbl = QLabel("SENSITIVITY  ×  BASELINE")
        sens_lbl.setStyleSheet(
            f"color: {PAL['text_sec']}; font-size: 9px; font-family: 'Consolas'; letter-spacing: 2px;"
        )
        side_lay.addWidget(sens_lbl)

        self._sens_spins: list[QDoubleSpinBox] = []
        for i in range(N_SENSORS):
            row = QHBoxLayout()
            lbl = QLabel(f"S{i+1}")
            lbl.setFixedWidth(22)
            lbl.setStyleSheet(
                f"color: {SENSOR_COLORS[i]}; font-size: 11px;"
                f" font-family: 'Consolas'; font-weight: bold;"
            )
            sp = QDoubleSpinBox()
            sp.setRange(1.0, 10.0)
            sp.setSingleStep(0.5)
            sp.setDecimals(1)
            sp.setValue(3.0)
            sp.valueChanged.connect(self._update_sens)
            row.addWidget(lbl)
            row.addWidget(sp)
            side_lay.addLayout(row)
            self._sens_spins.append(sp)

        side_lay.addWidget(HRule())

        # ── RMS bars ───────────────────────────────────────────────
        rms_lbl = QLabel("RMS  LEVEL")
        rms_lbl.setStyleSheet(
            f"color: {PAL['text_sec']}; font-size: 9px; font-family: 'Consolas'; letter-spacing: 2px;"
        )
        side_lay.addWidget(rms_lbl)

        self._spark_bars:  list[SparkBar]        = []
        self._act_leds:    list[LEDIndicator]    = []
        self._act_flashes: list[ActivationFlash] = []

        for i in range(N_SENSORS):
            row = QHBoxLayout()
            lbl = QLabel(f"S{i+1}")
            lbl.setFixedWidth(22)
            lbl.setStyleSheet(
                f"color: {SENSOR_COLORS[i]}; font-size: 10px; font-family: 'Consolas';"
            )
            bar = SparkBar(SENSOR_COLORS[i])
            led = LEDIndicator(10)
            row.addWidget(lbl)
            row.addWidget(bar, 1)
            row.addWidget(led)
            side_lay.addLayout(row)

            flash = ActivationFlash(i, height=5)
            side_lay.addWidget(flash)

            self._spark_bars.append(bar)
            self._act_leds.append(led)
            self._act_flashes.append(flash)

        side_lay.addWidget(HRule())

        self._back_btn = QPushButton("←  MAIN MENU")
        self._back_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {PAL['text_sec']};
                border: 1px solid {PAL['border']};
                border-radius: 4px;
                font-size: 10px;
                font-family: 'Consolas';
                letter-spacing: 2px;
                padding: 7px;
            }}
            QPushButton:hover {{
                color: {PAL['text']};
                border-color: {PAL['text_sec']};
            }}
        """)
        self._back_btn.clicked.connect(self._go_back)
        side_lay.addWidget(self._back_btn)
        side_lay.addStretch()

        root.addWidget(sidebar, 0)

    # ── Configuration ──────────────────────────────────────────────────────

    def configure(self, serial, bridge, active, noise, sens):
        self._serial = serial
        self._bridge = bridge
        self._active = active
        self._noise  = noise
        self._sens   = sens

        # Update user card
        self._avatar.set_letter(UserSession.avatar)
        self._username_lbl.setText(UserSession.display_name())

        for i, sp in enumerate(self._sens_spins):
            sp.blockSignals(True)
            sp.setValue(sens[i] if i < len(sens) else 3.0)
            sp.blockSignals(False)

        mode    = getattr(serial, "mode", "hardware") if serial else "hardware"
        backend = noise.get("backend", "scipy") if noise else "scipy"
        self._mode_lbl.setText(
            f"{'MATLAB' if backend=='matlab' else 'SCIPY'}  |  "
            f"{'WOKWI SIM' if mode=='simulation' else 'HARDWARE'}"
        )

        self._reset_buffers()
        self._update_visibility()

    def _reset_buffers(self):
        self._raw_buf    = np.zeros((self._scroll_n, N_SENSORS))
        self._flt_buf    = np.zeros((self._scroll_n, N_SENSORS))
        self._write_pos  = 0
        self._sample_idx = 0
        for c in self._crv_raw: c.setData([])
        for c in self._crv_flt: c.setData([])

    def _update_visibility(self):
        for i in range(N_SENSORS):
            v = i in self._active
            self._pg_raw[i].setVisible(v)
            self._pg_flt[i].setVisible(v)

    # ── Acquisition ────────────────────────────────────────────────────────

    def _start(self):
        if not self._serial or not self._bridge: return
        self._reset_buffers()
        self._ctrl = ActivationController(
            bridge=self._bridge, noise_profile=self._noise,
            sensitivity=self._sens, fs=SAMPLE_RATE,
        )
        self._worker = AcquisitionWorker(
            serial=self._serial, bridge=self._bridge,
            controller=self._ctrl, duration_s=self._dur_spin.value(),
            active_sensors=self._active,
        )
        self._worker.data_ready.connect(self._on_data)
        self._worker.capture_done.connect(self._on_done)
        self._worker.error.connect(self._on_error)
        self._worker.start()
        self._start_btn.setEnabled(False)
        self._stop_btn.setEnabled(True)

    def _stop(self):
        if self._worker: self._worker.stop()
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)

    def _start_test(self):
        if not self._serial: return
        try:
            self._serial.start_sine()
            QMessageBox.information(self, "Sine Test",
                "Sine wave stream started.\nPress Start to visualise it, Stop to end.")
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))

    def _update_sens(self):
        self._sens = [sp.value() for sp in self._sens_spins]
        if self._ctrl: self._ctrl.sens = self._sens

    def _save_sensitivity(self):
        """Save current sensitivity into the loaded noise profile."""
        if not self._noise.get("is_calibrated"):
            QMessageBox.warning(self, "Not calibrated", "Calibrate first.")
            return
        from ramcod import profiles as ps
        from ramcod.gui_constants import PROFILES_DIR
        name = UserSession.display_name()
        ps.save_profile(PROFILES_DIR, name, self._noise, self._sens)
        QMessageBox.information(self, "Saved",
            f"Sensitivity saved to profile '{name}'.")

    # ── Data ───────────────────────────────────────────────────────────────

    def _on_data(self, raw: np.ndarray, filt: np.ndarray, rms: np.ndarray):
        n   = raw.shape[0]
        end = self._write_pos + n

        if end <= self._scroll_n:
            self._raw_buf[self._write_pos:end] = raw
            self._flt_buf[self._write_pos:end] = filt
            self._write_pos = end
        else:
            shift = end - self._scroll_n
            self._raw_buf = np.roll(self._raw_buf, -shift, axis=0)
            self._flt_buf = np.roll(self._flt_buf, -shift, axis=0)
            self._raw_buf[-n:] = raw
            self._flt_buf[-n:] = filt
            self._write_pos = self._scroll_n

        self._sample_idx += n
        x = np.arange(self._scroll_n)

        for i in self._active:
            self._crv_raw[i].setData(x, self._raw_buf[:, i])
            self._crv_flt[i].setData(x, self._flt_buf[:, i])

        self._update_rms(rms)

        if self._ctrl and self._noise.get("is_calibrated"):
            cmd = self._ctrl.evaluate(rms, self._sample_idx)
            if cmd is not None:
                s_idx = 0 if cmd >= 6 else 1
                if s_idx < N_SENSORS:
                    self._act_flashes[s_idx].flash()
                    self._act_leds[s_idx].set_state("teal")
                    QTimer.singleShot(500,
                        lambda idx=s_idx: self._act_leds[idx].set_state("off"))

    def _update_rms(self, rms: np.ndarray):
        for i in self._active:
            baseline  = self._noise["rms_baseline"][i] if self._noise.get("is_calibrated") else 1.0
            threshold = self._sens[i] * baseline + 1e-9
            ratio     = rms[i] / threshold
            self._spark_bars[i].set_ratio(ratio)

    def _on_done(self, fs: float):
        self._fs_lbl.setText(f"fs: {fs:.1f} Hz")
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)

    def _on_error(self, msg: str):
        QMessageBox.critical(self, "Acquisition Error", msg)
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)

    def _go_back(self):
        if self._worker and self._worker.isRunning():
            self._stop()
        self.back_requested.emit()
