"""
ramcod/profiles.py
───────────────────
User calibration profile save/load.

Profiles are stored as JSON files in the profiles/ directory.
Each profile contains the noise baseline and sensitivity settings
produced by one calibration session.

Public API
----------
save_profile(directory, name, noise_profile, sensitivity) → str (path)
load_profile(directory, name) → (noise_profile, sensitivity) | None
list_profiles(directory) → list[str]

Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026
"""

from __future__ import annotations
import os
import json
import numpy as np


def save_profile(
    directory: str,
    name: str,
    noise_profile: dict,
    sensitivity: list[float],
) -> str:
    """
    Persist a calibration profile to a JSON file.

    Parameters
    ----------
    directory     : str        — directory to save in (created if absent)
    name          : str        — profile name (used as filename)
    noise_profile : dict       — output of MATLABBridge.calibrate()
    sensitivity   : list[float]

    Returns
    -------
    path : str  — absolute path of the saved file
    """
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"{name}.json")

    payload = {
        "name":        name,
        "sensitivity": sensitivity,
        "noise_profile": {
            "rms_baseline":  _to_list(noise_profile.get("rms_baseline",  [0,0,0,0])),
            "mean_baseline": _to_list(noise_profile.get("mean_baseline", [0,0,0,0])),
            "std_baseline":  _to_list(noise_profile.get("std_baseline",  [0,0,0,0])),
            "active":        list(noise_profile.get("active", [])),
            "is_calibrated": bool(noise_profile.get("is_calibrated", False)),
            "backend":       noise_profile.get("backend", "unknown"),
        },
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path


def load_profile(
    directory: str,
    name: str,
) -> tuple[dict, list[float]] | None:
    """
    Load a calibration profile by name.

    Returns
    -------
    (noise_profile, sensitivity) or None if not found.
    """
    path = os.path.join(directory, f"{name}.json")
    if not os.path.exists(path):
        return None

    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    np_ = payload.get("noise_profile", {})
    noise_profile = {
        "rms_baseline":  np.array(np_.get("rms_baseline",  [0,0,0,0])),
        "mean_baseline": np.array(np_.get("mean_baseline", [0,0,0,0])),
        "std_baseline":  np.array(np_.get("std_baseline",  [0,0,0,0])),
        "active":        list(np_.get("active",        [])),
        "is_calibrated": bool(np_.get("is_calibrated", False)),
        "backend":       np_.get("backend", "unknown"),
    }
    sensitivity = payload.get("sensitivity", [3.0, 3.0, 3.0, 3.0])
    return noise_profile, sensitivity


def list_profiles(directory: str) -> list[str]:
    """Return names of all saved profiles in *directory*."""
    if not os.path.isdir(directory):
        return []
    return sorted(
        os.path.splitext(f)[0]
        for f in os.listdir(directory)
        if f.endswith(".json")
    )


def _to_list(val) -> list:
    if isinstance(val, np.ndarray):
        return val.tolist()
    return list(val)
