"""
ramcod/worker.py
─────────────────
QThread worker that reads EMG samples and pushes processed data to the GUI.

Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026
"""

from __future__ import annotations
import time
import numpy as np

from PyQt5.QtCore import QThread, pyqtSignal

from ramcod.serial_comm  import RAMCODSerial
from ramcod.matlab_bridge import MATLABBridge
from ramcod.activation    import ActivationController
from ramcod.gui_constants  import SAMPLE_RATE, WINDOW_SAMPS, N_SENSORS


class AcquisitionWorker(QThread):
    """
    Runs in a dedicated thread.

    Signals (thread-safe Qt signals)
    ---------------------------------
    data_ready(raw_window, filtered_window, rms_vals)
        Emitted every WINDOW_SAMPS samples (50 ms at 1 kHz).
    capture_done(measured_fs)
        Emitted when capture ends; carries the measured sample rate.
    error(message)
        Emitted on serial or MATLAB error.
    """

    data_ready   = pyqtSignal(np.ndarray, np.ndarray, np.ndarray)
    capture_done = pyqtSignal(float)
    error        = pyqtSignal(str)

    def __init__(
        self,
        serial:         RAMCODSerial,
        bridge:         MATLABBridge,
        controller:     ActivationController | None,
        duration_s:     int,
        active_sensors: list[int],
        parent=None,
    ):
        super().__init__(parent)
        self._serial   = serial
        self._bridge   = bridge
        self._ctrl     = controller
        self._duration = duration_s
        self._active   = active_sensors
        self._running  = False

    # ── Thread entry ──────────────────────────────────────────────────────

    def run(self) -> None:
        self._running = True

        # Wokwi runs at 100 Hz (10 ms period) vs 1000 Hz hardware
        # Detect mode from serial object and adjust expected sample count
        mode = getattr(self._serial, "mode", "hardware")
        effective_fs = 100.0 if mode == "simulation" else SAMPLE_RATE
        total   = int(effective_fs * self._duration)
        buffer  = np.zeros((WINDOW_SAMPS, N_SENSORS), dtype=np.float64)
        buf_pos = 0
        sample_idx = 0
        t_start = time.perf_counter()

        try:
            self._serial.start_stream(self._duration)

            for _ in range(total):
                if not self._running:
                    break

                s1, s2, s3, s4 = self._serial.read_sample()
                buffer[buf_pos] = [s1, s2, s3, s4]
                buf_pos   += 1
                sample_idx += 1

                if buf_pos == WINDOW_SAMPS:
                    raw_win  = buffer.copy()
                    filtered = self._bridge.filter(raw_win, effective_fs)
                    rms_vals = self._bridge.rms(filtered)

                    if self._ctrl is not None:
                        cmd = self._ctrl.evaluate(rms_vals, sample_idx)
                        if cmd is not None:
                            self._serial.send_servo(cmd)

                    self.data_ready.emit(raw_win, filtered, rms_vals)
                    buf_pos = 0

        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            elapsed     = time.perf_counter() - t_start
            measured_fs = total / elapsed if elapsed > 0 else effective_fs
            self.capture_done.emit(measured_fs)
            self._running = False

    # ── Stop ──────────────────────────────────────────────────────────────

    def stop(self) -> None:
        self._running = False
        try:
            self._serial.stop_stream()
        except Exception:
            pass
