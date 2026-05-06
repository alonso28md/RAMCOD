"""
ramcod/matlab_bridge.py
────────────────────────
MATLAB Engine bridge for the RAMCOD hybrid architecture.

Responsibilities
----------------
1. Attempt to start the MATLAB Engine at import time (lazy, on first call).
2. Add the src/matlab/functions directory to the MATLAB path.
3. Expose process(), rms(), calibrate(), activate() — each tries MATLAB
   first and falls back silently to pure-SciPy/NumPy implementations
   if MATLAB is not available.
4. Report the active backend via MATLABBridge.backend ('matlab' | 'scipy').

This design means:
  • On a machine with MATLAB R2022a+: full MATLAB pipeline.
  • On any other machine: transparent SciPy fallback — identical results.
  • The caller never needs to know which backend is running.

Public API
----------
bridge = MATLABBridge()
bridge.backend          → 'matlab' | 'scipy'
bridge.filter(raw, fs)  → np.ndarray  (filtered)
bridge.rms(filtered)    → np.ndarray  (rms per sensor)
bridge.calibrate(filtered_data, active_sensors) → dict (noise profile)
bridge.activate(rms_vals, noise_profile, sensitivity, next_cmd) → int

Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026
"""

from __future__ import annotations
import os
import logging
import numpy as np
from typing import Optional

logger = logging.getLogger(__name__)

# Path to the MATLAB functions directory (relative to this file)
_MATLAB_FUNCTIONS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "matlab", "functions")
)

# ── SciPy fallback imports ─────────────────────────────────────────────────
try:
    from scipy.signal import butter, filtfilt as _filtfilt
    _SCIPY_AVAILABLE = True
except ImportError:
    _SCIPY_AVAILABLE = False
    logger.error("SciPy not found. Install via: pip install scipy")


class MATLABBridge:
    """
    Unified processing bridge. Uses MATLAB Engine when available,
    falls back to SciPy transparently.

    Instantiate once and reuse across the session — the MATLAB engine
    startup cost (~5 s) is paid only once.
    """

    def __init__(self):
        self._eng = None
        self.backend: str = "scipy"
        self._try_start_matlab()

    # ── Engine lifecycle ──────────────────────────────────────────────────

    def _try_start_matlab(self) -> None:
        """Attempt to start matlab.engine. Silently falls back if unavailable."""
        try:
            import matlab.engine  # type: ignore
            logger.info("Starting MATLAB Engine — this may take a few seconds…")
            self._eng = matlab.engine.start_matlab()
            # Add our functions directory to the MATLAB path
            self._eng.addpath(_MATLAB_FUNCTIONS_DIR, nargout=0)
            self.backend = "matlab"
            logger.info("MATLAB Engine started successfully. Backend: matlab")
        except ImportError:
            logger.info("matlab.engine not installed — using SciPy fallback.")
        except Exception as exc:
            logger.warning("MATLAB Engine failed to start (%s) — using SciPy fallback.", exc)

    def close(self) -> None:
        """Shut down the MATLAB engine cleanly."""
        if self._eng is not None:
            try:
                self._eng.quit()
            except Exception:
                pass
            self._eng = None

    # ── Public processing API ──────────────────────────────────────────────

    def filter(
        self,
        raw_data: np.ndarray,
        fs: float,
        low_hz: float = 10.0,
        high_hz: float = 200.0,
        order: int = 2,
    ) -> np.ndarray:
        """
        Zero-phase Butterworth bandpass filter.

        Parameters
        ----------
        raw_data : np.ndarray, shape (N, 4)
        fs       : float — sample rate in Hz
        low_hz   : float — high-pass cutoff (default 10)
        high_hz  : float — low-pass  cutoff (default 200)
        order    : int   — Butterworth order (default 2)

        Returns
        -------
        filtered : np.ndarray, shape (N, 4)
        """
        if self.backend == "matlab" and self._eng is not None:
            return self._matlab_filter(raw_data, fs, low_hz, high_hz, order)
        return self._scipy_filter(raw_data, fs, low_hz, high_hz, order)

    def rms(self, filtered_window: np.ndarray) -> np.ndarray:
        """
        RMS per sensor column.

        Parameters
        ----------
        filtered_window : np.ndarray, shape (N, 4)

        Returns
        -------
        rms_vals : np.ndarray, shape (4,)
        """
        if self.backend == "matlab" and self._eng is not None:
            return self._matlab_rms(filtered_window)
        return self._scipy_rms(filtered_window)

    def calibrate(
        self,
        filtered_data: np.ndarray,
        active_sensors: list[int],
    ) -> dict:
        """
        Compute baseline noise statistics from rest-state data.

        Parameters
        ----------
        filtered_data  : np.ndarray, shape (N, 4) — rest capture
        active_sensors : list[int] — 0-indexed sensor indices

        Returns
        -------
        noise_profile : dict with keys
            rms_baseline  : np.ndarray (4,)
            mean_baseline : np.ndarray (4,)
            std_baseline  : np.ndarray (4,)
            active        : list[int]
            is_calibrated : bool
            backend       : str
        """
        if self.backend == "matlab" and self._eng is not None:
            return self._matlab_calibrate(filtered_data, active_sensors)
        return self._scipy_calibrate(filtered_data, active_sensors)

    def activate(
        self,
        rms_vals: np.ndarray,
        noise_profile: dict,
        sensitivity: list[float],
        next_cmd: Optional[int],
    ) -> int:
        """
        Decide whether to fire a servo command.

        Parameters
        ----------
        rms_vals      : np.ndarray (4,)
        noise_profile : dict (output of calibrate())
        sensitivity   : list[float] (4 values)
        next_cmd      : int (6 or 2) | None — alternation control

        Returns
        -------
        cmd : int — servo byte (6, 2) or 0 if no activation
        """
        if self.backend == "matlab" and self._eng is not None:
            return self._matlab_activate(rms_vals, noise_profile, sensitivity, next_cmd)
        return self._scipy_activate(rms_vals, noise_profile, sensitivity, next_cmd)

    # ── MATLAB implementations ─────────────────────────────────────────────

    def _matlab_filter(self, raw, fs, low_hz, high_hz, order) -> np.ndarray:
        import matlab  # type: ignore
        try:
            mat_raw = matlab.double(raw.tolist())
            result  = self._eng.emg_filter(
                mat_raw, float(fs),
                "LowHz",  float(low_hz),
                "HighHz", float(high_hz),
                "Order",  float(order),
            )
            return np.array(result)
        except Exception as exc:
            logger.warning("MATLAB emg_filter failed (%s) — using SciPy.", exc)
            return self._scipy_filter(raw, fs, low_hz, high_hz, order)

    def _matlab_rms(self, filtered_window) -> np.ndarray:
        import matlab  # type: ignore
        try:
            mat = matlab.double(filtered_window.tolist())
            rms_mat, _ = self._eng.emg_rms(mat, nargout=2)
            return np.array(rms_mat).flatten()
        except Exception as exc:
            logger.warning("MATLAB emg_rms failed (%s) — using SciPy.", exc)
            return self._scipy_rms(filtered_window)

    def _matlab_calibrate(self, filtered_data, active_sensors) -> dict:
        import matlab  # type: ignore
        try:
            mat_data    = matlab.double(filtered_data.tolist())
            mat_sensors = matlab.double([float(s + 1) for s in active_sensors])  # 1-indexed
            profile_mat = self._eng.emg_calibrate(mat_data, mat_sensors)
            return {
                "rms_baseline":  np.array(profile_mat["rms_baseline"]).flatten(),
                "mean_baseline": np.array(profile_mat["mean_baseline"]).flatten(),
                "std_baseline":  np.array(profile_mat["std_baseline"]).flatten(),
                "active":        active_sensors,
                "is_calibrated": bool(profile_mat["is_calibrated"]),
                "backend":       "matlab",
            }
        except Exception as exc:
            logger.warning("MATLAB emg_calibrate failed (%s) — using SciPy.", exc)
            return self._scipy_calibrate(filtered_data, active_sensors)

    def _matlab_activate(self, rms_vals, noise_profile, sensitivity, next_cmd) -> int:
        import matlab  # type: ignore
        try:
            mat_rms   = matlab.double(rms_vals.tolist())
            mat_noise = {
                "rms_baseline":  matlab.double(noise_profile["rms_baseline"].tolist()),
                "mean_baseline": matlab.double(noise_profile["mean_baseline"].tolist()),
                "std_baseline":  matlab.double(noise_profile["std_baseline"].tolist()),
                "is_calibrated": bool(noise_profile["is_calibrated"]),
            }
            mat_sens  = matlab.double([float(s) for s in sensitivity])
            mat_next  = matlab.double([float(next_cmd)]) if next_cmd is not None else matlab.double([])
            cmd, _    = self._eng.emg_activate(mat_rms, mat_noise, mat_sens, mat_next, nargout=2)
            return int(cmd)
        except Exception as exc:
            logger.warning("MATLAB emg_activate failed (%s) — using SciPy.", exc)
            return self._scipy_activate(rms_vals, noise_profile, sensitivity, next_cmd)

    # ── SciPy / NumPy fallback implementations ─────────────────────────────

    def _scipy_filter(self, raw, fs, low_hz, high_hz, order) -> np.ndarray:
        if not _SCIPY_AVAILABLE:
            return raw.astype(np.float64)
        nyq  = fs / 2.0
        low  = max(low_hz  / nyq, 1e-6)
        high = min(high_hz / nyq, 1 - 1e-6)
        if raw.shape[0] < 3 * order + 1:
            return raw.astype(np.float64)
        b, a = butter(order, [low, high], btype="bandpass")
        return _filtfilt(b, a, raw.astype(np.float64), axis=0)

    @staticmethod
    def _scipy_rms(filtered_window: np.ndarray) -> np.ndarray:
        if filtered_window.size == 0:
            return np.zeros(4)
        return np.sqrt(np.mean(filtered_window ** 2, axis=0))

    @staticmethod
    def _scipy_calibrate(filtered_data: np.ndarray, active_sensors: list[int]) -> dict:
        profile = {
            "rms_baseline":  np.zeros(4),
            "mean_baseline": np.zeros(4),
            "std_baseline":  np.zeros(4),
            "active":        active_sensors,
            "is_calibrated": False,
            "backend":       "scipy",
        }
        for s in active_sensors:
            col = filtered_data[:, s]
            profile["rms_baseline"][s]  = float(np.sqrt(np.mean(col ** 2)))
            profile["mean_baseline"][s] = float(np.mean(col))
            profile["std_baseline"][s]  = float(np.std(col))
        profile["is_calibrated"] = True
        return profile

    @staticmethod
    def _scipy_activate(
        rms_vals: np.ndarray,
        noise_profile: dict,
        sensitivity: list[float],
        next_cmd: Optional[int],
    ) -> int:
        if not noise_profile.get("is_calibrated", False):
            return 0
        baseline = noise_profile["rms_baseline"]
        th1 = sensitivity[0] * baseline[0]
        th2 = sensitivity[1] * baseline[1]
        s1  = rms_vals[0] > th1
        s2  = rms_vals[1] > th2

        if next_cmd is None:
            if s1: return 6
            if s2: return 2
            return 0
        if s1 and next_cmd == 6: return 6
        if s2 and next_cmd == 2: return 2
        return 0
