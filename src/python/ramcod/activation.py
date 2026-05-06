"""
ramcod/activation.py
─────────────────────
Myoelectric activation controller.

Wraps the bridge's activate() call with:
  • Refractory period enforcement (default 1 s)
  • Alternating command sequencing (S1 → S2 → S1 → …)
  • Per-call state tracking

Public API
----------
ActivationController(bridge, noise_profile, sensitivity, refractory_ms, fs)
    .evaluate(rms_vals, sample_index) → int | None
    .reset()
    .next_cmd  → int

Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026
"""

from __future__ import annotations
import numpy as np
from ramcod.matlab_bridge import MATLABBridge

CMD_S1 = 6   # sensor 1 → servo Position A
CMD_S2 = 2   # sensor 2 → servo Position B


class ActivationController:
    """
    Wraps bridge.activate() with refractory period and alternation logic.

    Parameters
    ----------
    bridge        : MATLABBridge — shared processing bridge
    noise_profile : dict         — output of bridge.calibrate()
    sensitivity   : list[float]  — 4 values, per sensor
    refractory_ms : int          — min ms between commands (default 1000)
    fs            : float        — sample rate Hz (converts ms → samples)
    """

    def __init__(
        self,
        bridge: MATLABBridge,
        noise_profile: dict,
        sensitivity: list[float],
        refractory_ms: int = 1000,
        fs: float = 1000.0,
    ):
        self._bridge    = bridge
        self.noise      = noise_profile
        self.sens       = sensitivity
        self._refract   = int(refractory_ms * fs / 1000)
        self._last_fire = -(self._refract + 1)
        self.next_cmd   = CMD_S1

    def evaluate(self, rms_vals: np.ndarray, sample_index: int) -> int | None:
        """
        Decide whether to fire a servo command.

        Returns command byte (2 or 6) or None if refractory / below threshold.
        """
        if not self.noise.get("is_calibrated", False):
            return None

        # Refractory guard
        if sample_index - self._last_fire < self._refract:
            return None

        cmd = self._bridge.activate(
            rms_vals,
            self.noise,
            self.sens,
            self.next_cmd,
        )

        if cmd != 0:
            self._last_fire = sample_index
            self.next_cmd   = CMD_S2 if cmd == CMD_S1 else CMD_S1
            return cmd

        return None

    def reset(self) -> None:
        """Reset refractory state and command sequence."""
        self._last_fire = -(self._refract + 1)
        self.next_cmd   = CMD_S1
