"""
ramcod/serial_comm.py
─────────────────────
Serial communication with the RAMCOD Arduino board.

Supports two connection modes transparently:

  1. HARDWARE MODE  — real Arduino on a COM/ttyUSB port (230400 baud)
  2. SIMULATION MODE — Wokwi via RFC2217 TCP server (115200 baud)
                       URL: rfc2217://localhost:4000

find_board() tries hardware ports first, then RFC2217.
The caller never needs to know which mode is active — the API is identical.

Public API
----------
RAMCODSerial
    .find_board()           → bool
    .check_sensors()        → list[int]   4 values, 1=OK 0=fail
    .start_stream(secs)     → None
    .start_sine()           → None
    .stop_stream()          → None
    .read_sample()          → tuple[int,int,int,int]
    .send_servo(cmd)        → None
    .close()                → None
    .port                   → str | None
    .connected              → bool
    .mode                   → 'hardware' | 'simulation' | None

Author : Alonso Martin Diez - Biomedical Engineering - UEM 2026
"""

from __future__ import annotations
import serial
import serial.tools.list_ports
import struct
import time
import logging

logger = logging.getLogger(__name__)

# ── Protocol constants ─────────────────────────────────────────────────────────
BAUD_HARDWARE   = 230400          # Real Arduino
BAUD_SIM        = 115200          # Wokwi RFC2217
TIMEOUT_S       = 5.0
BYTES_PER_SAMPLE = 8              # 4 × uint16 LE

_HANDSHAKE_CMD  = b"C"
_HANDSHAKE_RESP = "RAMCOD"
_SENSOR_CMD     = b"A"
_SINE_CMD       = b"S"

# RFC2217 Wokwi endpoint
RFC2217_URL     = "rfc2217://localhost:4000"
RFC2217_BAUD    = BAUD_SIM


class RAMCODSerial:
    """
    Unified serial interface for hardware and Wokwi simulation.
    Call find_board() — it auto-detects the connection mode.
    """

    def __init__(self):
        self._port: serial.Serial | None = None
        self.port:  str | None  = None
        self.connected: bool    = False
        self.mode: str | None   = None   # 'hardware' | 'simulation'

    # ── Connection ─────────────────────────────────────────────────────────────

    def find_board(self) -> bool:
        """
        Try to find the RAMCOD board.

        Search order:
          1. All available hardware COM/ttyUSB ports (230400 baud)
          2. Wokwi RFC2217 simulation at localhost:4000 (115200 baud)

        Returns True and sets self.connected on success.
        """
        self.close()

        # ── 1. Hardware ports ────────────────────────────────────────────────
        candidates = [p.device for p in serial.tools.list_ports.comports()]
        logger.debug("Hardware ports found: %s", candidates)

        for device in candidates:
            if self._try_connect(device, BAUD_HARDWARE):
                self.mode = "hardware"
                logger.info("Connected to hardware board on %s", device)
                return True

        # ── 2. Wokwi RFC2217 simulation ──────────────────────────────────────
        logger.info("No hardware board found — trying Wokwi simulation at %s", RFC2217_URL)
        if self._try_connect(RFC2217_URL, RFC2217_BAUD):
            self.mode = "simulation"
            self.port = RFC2217_URL
            logger.info("Connected to Wokwi simulation via RFC2217")
            return True

        return False

    def _try_connect(self, url: str, baud: int) -> bool:
        """Attempt handshake on a given port/URL. Returns True on success."""
        try:
            ser = serial.serial_for_url(
                url,
                baudrate=baud,
                timeout=TIMEOUT_S,
            )
            # Give Arduino/Wokwi time to boot after DTR reset
            time.sleep(1.5)
            ser.reset_input_buffer()
            ser.write(_HANDSHAKE_CMD)
            line = ser.readline().decode("ascii", errors="ignore").strip()
            logger.debug("%s replied: %r", url, line)
            if line == _HANDSHAKE_RESP:
                self._port = ser
                self.port  = url
                self.connected = True
                return True
            ser.close()
        except (serial.SerialException, OSError) as exc:
            logger.debug("%s failed: %s", url, exc)
        return False

    def close(self) -> None:
        """Release the connection."""
        if self._port and self._port.is_open:
            try:
                self._port.close()
            except serial.SerialException:
                pass
        self._port     = None
        self.connected = False
        self.port      = None
        self.mode      = None

    # ── Sensor check ───────────────────────────────────────────────────────────

    def check_sensors(self) -> list[int]:
        """
        Query electrode contact status.
        Returns list[int] of 4 values: 1=OK, 0=fail.
        In simulation mode always returns [1,1,1,1] (LO pins wired to GND).
        """
        self._flush()
        self._port.write(_SENSOR_CMD)
        line   = self._port.readline().decode("ascii", errors="ignore").strip()
        parts  = [p.strip() for p in line.split(",") if p.strip() in ("0","1")]
        status = [int(p) for p in parts]
        while len(status) < 4:
            status.append(0)
        return status[:4]

    # ── Streaming ──────────────────────────────────────────────────────────────

    def start_stream(self, seconds: int) -> None:
        """Send stream command. Valid durations: 10–60 s (multiples of 10)."""
        n = max(1, min(6, seconds // 10))
        self._flush()
        self._port.write(str(n).encode("ascii"))

    def start_sine(self) -> None:
        """Start synthetic sine-wave test stream."""
        self._flush()
        self._port.write(_SINE_CMD)

    def stop_stream(self) -> None:
        """Stop an active stream."""
        try:
            self._port.write(_HANDSHAKE_CMD)
            time.sleep(0.1)
            self._flush()
        except Exception:
            pass

    def read_sample(self) -> tuple[int, int, int, int]:
        """
        Read one sample: 4 × uint16 LE = 8 bytes.
        Returns (s1, s2, s3, s4) ADC values [0–1023].
        """
        raw = self._port.read(BYTES_PER_SAMPLE)
        if len(raw) < BYTES_PER_SAMPLE:
            return (0, 0, 0, 0)
        return struct.unpack("<4H", raw)

    # ── Servo control ──────────────────────────────────────────────────────────

    def send_servo(self, cmd: int) -> None:
        """Send servo command byte: 2–4 = Position A, 6–9 = Position B."""
        if self._port and self._port.is_open:
            self._port.write(bytes([cmd]))

    # ── Utility ────────────────────────────────────────────────────────────────

    @property
    def bytes_available(self) -> int:
        return self._port.in_waiting if self._port else 0

    def _flush(self) -> None:
        if self._port and self._port.is_open:
            time.sleep(0.1)
            self._port.reset_input_buffer()

    def __repr__(self) -> str:
        return (
            f"RAMCODSerial(port={self.port!r}, "
            f"mode={self.mode!r}, connected={self.connected})"
        )
