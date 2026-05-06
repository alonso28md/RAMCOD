"""
ramcod/gui_setup.py
────────────────────
Setup-page panels:
  ConnectionPanel   — board detection
  SensorPanel       — sensor selection + electrode check
  CalibrationWizard — guided 3-step calibration dialog
  ProfilePanel      — save / load user calibration profiles

Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026
"""

from __future__ import annotations
import numpy as np

from PyQt5.QtWidgets import (
    QGroupBox, QHBoxLayout, QVBoxLayout, QGridLayout,
    QLabel, QPushButton, QCheckBox, QListWidget,
    QProgressBar, QDialog, QDialogButtonBox,
    QMessageBox, QInputDialog, QApplication,
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal

from ramcod.serial_comm    import RAMCODSerial
from ramcod.matlab_bridge  import MATLABBridge
from ramcod.worker         import AcquisitionWorker
from ramcod.activation     import ActivationController
from ramcod import profiles as profile_store
from ramcod.gui_constants  import (
    LEDIndicator, HRule, PAL, SENSOR_COLORS,
    N_SENSORS, SAMPLE_RATE, CALIB_SECS, PROFILES_DIR,
)


# ══════════════════════════════════════════════════════════════════════════════
# ConnectionPanel
# ══════════════════════════════════════════════════════════════════════════════

class ConnectionPanel(QGroupBox):
    """Step 1: detect and connect to the RAMCOD Arduino board."""

    connected    = pyqtSignal(RAMCODSerial)
    disconnected = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__("① Connection", parent)
        self._serial = RAMCODSerial()
        self._build()

    def _build(self):
        lay = QHBoxLayout(self)
        lay.setSpacing(12)

        self._led = LEDIndicator(20)
        lay.addWidget(self._led)

        self._status = QLabel("No board connected")
        self._status.setStyleSheet(f"color:{PAL['text_sec']}; font-size:13px;")
        lay.addWidget(self._status, 1)

        self._port_lbl = QLabel("")
        self._port_lbl.setStyleSheet(f"color:{PAL['accent']}; font-size:12px;")
        lay.addWidget(self._port_lbl)

        self._btn = QPushButton("Search Board")
        self._btn.setFixedWidth(140)
        self._btn.clicked.connect(self._connect)
        lay.addWidget(self._btn)

    def _connect(self):
        self._btn.setEnabled(False)
        self._btn.setText("Searching…")
        self._status.setText("Scanning serial ports…")
        QApplication.processEvents()

        if self._serial.find_board():
            mode = getattr(self._serial, "mode", "hardware")
            if mode == "simulation":
                self._led.set_state("blue")
                self._status.setText("Wokwi simulation connected")
                self._port_lbl.setText("(RFC2217 localhost:4000)")
            else:
                self._led.set_state("green")
                self._status.setText("Board connected")
                self._port_lbl.setText(f"({self._serial.port})")
            self._btn.setText("Reconnect")
            self.connected.emit(self._serial)
        else:
            self._led.set_state("red")
            self._status.setText("Board not found — check USB")
            self._port_lbl.setText("")
            self._btn.setText("Retry")
            self.disconnected.emit()

        self._btn.setEnabled(True)


# ══════════════════════════════════════════════════════════════════════════════
# SensorPanel
# ══════════════════════════════════════════════════════════════════════════════

class SensorPanel(QGroupBox):
    """Step 2: select sensors and verify electrode contact."""

    sensors_confirmed = pyqtSignal(list)   # list of 0-indexed active sensor indices

    def __init__(self, parent=None):
        super().__init__("② Sensors", parent)
        self._serial: RAMCODSerial | None = None
        self._checks = []
        self._leds   = []
        self._build()
        self.setEnabled(False)

    def set_serial(self, serial: RAMCODSerial) -> None:
        self._serial = serial
        self.setEnabled(True)

    def _build(self):
        lay = QGridLayout(self)
        lay.setSpacing(8)

        for i in range(N_SENSORS):
            chk  = QCheckBox(f"Sensor {i+1}")
            chk.setChecked(i < 2)
            led  = LEDIndicator()
            info = QLabel("—")
            info.setStyleSheet(f"color:{PAL['text_sec']}; font-size:11px;")
            lay.addWidget(chk,  i, 0)
            lay.addWidget(led,  i, 1)
            lay.addWidget(info, i, 2)
            self._checks.append(chk)
            self._leds.append(led)

        self._check_btn = QPushButton("Check Electrodes")
        self._check_btn.clicked.connect(self._do_check)
        lay.addWidget(self._check_btn, N_SENSORS, 0, 1, 3)

        self._info = QLabel("")
        self._info.setAlignment(Qt.AlignCenter)
        self._info.setWordWrap(True)
        lay.addWidget(self._info, N_SENSORS + 1, 0, 1, 3)

    def _do_check(self):
        if not self._serial:
            return
        try:
            hw = self._serial.check_sensors()
        except Exception as e:
            self._info.setText(f"Error: {e}")
            return

        active = []
        for i, (chk, led) in enumerate(zip(self._checks, self._leds)):
            if chk.isChecked() and hw[i]:
                led.set_state("green")
                active.append(i)
            elif chk.isChecked():
                led.set_state("red")
            else:
                led.set_state("off")

        if active:
            names = ", ".join(f"S{s+1}" for s in active)
            self._info.setText(f"Active: {names}")
            self._info.setStyleSheet(f"color:{PAL['success']};")
            self.sensors_confirmed.emit(active)
        else:
            self._info.setText("No active sensors — check electrode placement")
            self._info.setStyleSheet(f"color:{PAL['danger']};")

    def get_selected(self) -> list[int]:
        return [i for i, c in enumerate(self._checks) if c.isChecked()]


# ══════════════════════════════════════════════════════════════════════════════
# CalibrationWizard
# ══════════════════════════════════════════════════════════════════════════════

class CalibrationWizard(QDialog):
    """
    Guided 3-step calibration dialog.

    Step 1 — Instructions: relax muscles
    Step 2 — 10-second rest capture with progress bar
    Step 3 — Results: baseline RMS per sensor, accept or redo
    """

    calibration_done = pyqtSignal(dict)   # emits noise_profile dict

    _STEPS = [
        ("Prepare",     "Relax your muscles completely.\n\nMake sure all electrodes are firmly attached and the skin is clean.\n\nPress  Start  when ready."),
        ("Capturing…",  "Keep muscles fully relaxed.\nDo not move, speak, or tense any muscle during this 10-second capture."),
        ("Complete",    "Calibration complete.\nBaseline noise levels have been recorded for each active sensor.\n\nPress  Accept  to continue to training."),
    ]

    def __init__(
        self,
        serial:         RAMCODSerial,
        bridge:         MATLABBridge,
        active_sensors: list[int],
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Calibration Wizard")
        self.setMinimumWidth(480)
        self.setModal(True)
        self._serial  = serial
        self._bridge  = bridge
        self._active  = active_sensors
        self._noise: dict = {}
        self._worker: AcquisitionWorker | None = None
        self._raw_acc: list[np.ndarray] = []
        self._flt_acc: list[np.ndarray] = []
        self._step    = 0
        self._elapsed = 0
        self._build()
        self._show_step(0)

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(16)

        self._step_lbl = QLabel()
        self._step_lbl.setAlignment(Qt.AlignCenter)
        self._step_lbl.setStyleSheet(
            f"font-size:18px; font-weight:bold; color:{PAL['accent']};"
        )
        lay.addWidget(self._step_lbl)

        self._inst_lbl = QLabel()
        self._inst_lbl.setWordWrap(True)
        self._inst_lbl.setAlignment(Qt.AlignCenter)
        self._inst_lbl.setStyleSheet(
            f"font-size:14px; color:{PAL['text']}; padding:8px;"
        )
        lay.addWidget(self._inst_lbl)

        self._progress = QProgressBar()
        self._progress.setRange(0, CALIB_SECS)
        self._progress.setValue(0)
        self._progress.setVisible(False)
        self._progress.setFormat("%v / %m s")
        lay.addWidget(self._progress)

        self._result_lbl = QLabel()
        self._result_lbl.setAlignment(Qt.AlignCenter)
        self._result_lbl.setStyleSheet(
            f"color:{PAL['text_sec']}; font-size:12px; font-family:'Courier New';"
        )
        self._result_lbl.setVisible(False)
        lay.addWidget(self._result_lbl)

        self._backend_lbl = QLabel()
        self._backend_lbl.setAlignment(Qt.AlignCenter)
        self._backend_lbl.setStyleSheet(f"color:{PAL['accent2']}; font-size:11px;")
        lay.addWidget(self._backend_lbl)

        bb = QDialogButtonBox()
        self._go_btn     = bb.addButton("Start",  QDialogButtonBox.AcceptRole)
        self._cancel_btn = bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        self._go_btn.clicked.connect(self._on_go)
        self._cancel_btn.clicked.connect(self.reject)
        lay.addWidget(bb)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._tick)

    def _show_step(self, step: int):
        self._step = step
        title, text = self._STEPS[step]
        self._step_lbl.setText(f"Step {step+1} / 3 — {title}")
        self._inst_lbl.setText(text)

    def _on_go(self):
        if self._step == 0:
            self._start_capture()
        elif self._step == 2:
            self.calibration_done.emit(self._noise)
            self.accept()

    def _start_capture(self):
        self._show_step(1)
        self._go_btn.setEnabled(False)
        self._progress.setValue(0)
        self._progress.setVisible(True)
        self._elapsed = 0
        self._raw_acc.clear()
        self._flt_acc.clear()
        self._tick_timer.start()

        self._worker = AcquisitionWorker(
            serial         = self._serial,
            bridge         = self._bridge,
            controller     = None,
            duration_s     = CALIB_SECS,
            active_sensors = self._active,
        )
        self._worker.data_ready.connect(self._on_data)
        self._worker.capture_done.connect(self._on_done)
        self._worker.start()

    def _tick(self):
        self._elapsed += 1
        self._progress.setValue(self._elapsed)

    def _on_data(self, raw: np.ndarray, filt: np.ndarray, _rms):
        self._raw_acc.append(raw.copy())
        self._flt_acc.append(filt.copy())

    def _on_done(self, _fs: float):
        self._tick_timer.stop()
        if self._flt_acc:
            all_filt   = np.vstack(self._flt_acc)
            self._noise = self._bridge.calibrate(all_filt, self._active)

        self._show_step(2)
        self._progress.setVisible(False)
        self._go_btn.setEnabled(True)
        self._go_btn.setText("Accept")

        lines = []
        for s in self._active:
            rms_b = self._noise["rms_baseline"][s]
            qual  = "✔ good" if rms_b < 30 else ("⚠ reposition?" if rms_b > 60 else "ok")
            lines.append(f"  Sensor {s+1}  →  RMS baseline = {rms_b:.2f}  ({qual})")
        self._result_lbl.setText("\n".join(lines))
        self._result_lbl.setVisible(True)

        backend = self._noise.get("backend", "?")
        self._backend_lbl.setText(f"Processing backend: {backend.upper()}")


# ══════════════════════════════════════════════════════════════════════════════
# ProfilePanel
# ══════════════════════════════════════════════════════════════════════════════

class ProfilePanel(QGroupBox):
    """Save and load per-user calibration profiles."""

    profile_loaded = pyqtSignal(dict, list)   # (noise_profile, sensitivity)

    def __init__(self, parent=None):
        super().__init__("User Profiles", parent)
        self._noise: dict       = {}
        self._sens: list[float] = [3.0] * N_SENSORS
        self._build()

    def set_calibration(self, noise: dict, sensitivity: list[float]) -> None:
        self._noise = noise
        self._sens  = sensitivity

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(8)

        self._list = QListWidget()
        self._list.setMaximumHeight(130)
        lay.addWidget(self._list)
        self._refresh()

        row = QHBoxLayout()
        self._save_btn = QPushButton("Save")
        self._load_btn = QPushButton("Load")
        self._save_btn.clicked.connect(self._save)
        self._load_btn.clicked.connect(self._load)
        row.addWidget(self._save_btn)
        row.addWidget(self._load_btn)
        lay.addLayout(row)

        self._lbl = QLabel("No profile loaded")
        self._lbl.setStyleSheet(f"color:{PAL['text_sec']}; font-size:11px;")
        lay.addWidget(self._lbl)

    def _refresh(self):
        self._list.clear()
        for name in profile_store.list_profiles(PROFILES_DIR):
            self._list.addItem(name)

    def _save(self):
        if not self._noise.get("is_calibrated"):
            QMessageBox.warning(self, "Not calibrated", "Run calibration before saving.")
            return
        name, ok = QInputDialog.getText(self, "Save Profile", "Profile name:")
        if not ok or not name.strip():
            return
        profile_store.save_profile(PROFILES_DIR, name.strip(), self._noise, self._sens)
        self._lbl.setText(f"Saved: {name.strip()}")
        self._refresh()

    def _load(self):
        item = self._list.currentItem()
        if not item:
            QMessageBox.information(self, "Select profile", "Select a profile from the list.")
            return
        result = profile_store.load_profile(PROFILES_DIR, item.text())
        if result is None:
            QMessageBox.warning(self, "Not found", "Profile file not found.")
            return
        noise, sens = result
        self._noise = noise
        self._sens  = sens
        self._lbl.setText(f"Loaded: {item.text()}")
        self.profile_loaded.emit(noise, sens)
