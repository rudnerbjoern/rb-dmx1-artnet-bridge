"""USB transport for a single Pioneer DJ RB-DMX1 using HIDAPI."""

from __future__ import annotations

import secrets
import time

import hid

from .diagnostics import report as status
from .handshake import (
    HANDSHAKE_HEADER,
    HOST_IDENTITY,
    handshake_response,
    make_handshake_report,
    pack_nibbles,
)
from .protocol import DMX_CONFIGURATION, REPORT_PERIOD, encode_reports

# Model identifiers shared by all RB-DMX1 units.
VENDOR_ID = 0x2B73
PRODUCT_ID = 0x0022
DMX_INTERFACE = 2


def _find_path() -> bytes:
    # HIDAPI may list one path repeatedly for different usage pages.
    entries = hid.enumerate(VENDOR_ID, PRODUCT_ID)
    paths = {e["path"] for e in entries if e["interface_number"] == DMX_INTERFACE}
    if not paths:
        # Some backends cannot determine the USB interface number.
        if all(e["interface_number"] == -1 for e in entries):
            paths = {e["path"] for e in entries}
    if len(paths) != 1:
        raise RuntimeError(f"Expected one RB-DMX1 HID interface, found {len(paths)}")
    return paths.pop()


class Device:
    """Open one RB-DMX1 and exchange unnumbered 64-byte HID reports."""

    def __init__(self) -> None:
        path = _find_path()
        handle = hid.device()
        try:
            handle.open_path(path)
        except OSError as error:
            raise OSError(
                "Cannot open RB-DMX1. Check USB permissions and other applications."
            ) from error
        self._handle: hid.device | None = handle

    @property
    def _connection(self) -> hid.device:
        if self._handle is None:
            raise RuntimeError("The RB-DMX1 device is closed")
        return self._handle

    def write(self, report: bytes) -> None:
        handle = self._connection
        written = handle.write(report)
        if written < 0:
            raise OSError(f"HID write failed: {handle.error()}")
        if written != len(report):
            raise OSError(f"Short HID write: {written} bytes")

    def wait_for_stage(self, stage: int) -> bytes:
        deadline = time.monotonic() + 3
        while (remaining := deadline - time.monotonic()) > 0:
            # HIDAPI includes the zero report ID only on output. A zero timeout blocks.
            report = bytes(self._connection.read(64, max(1, round(1000 * remaining))))
            if len(report) == 64 and report.startswith(HANDSHAKE_HEADER + bytes((stage,))):
                return report
        raise TimeoutError(f"RB-DMX1 did not return startup stage 0x{stage:02x}")

    def _handshake(self) -> None:
        seed = secrets.token_bytes(8)
        hello = make_handshake_report(0x12, HOST_IDENTITY + b"\x03\x12" + pack_nibbles(seed))
        self.write(b"\0" + hello)
        reply = self.wait_for_stage(0x13)
        self.write(b"\0" + handshake_response(seed, reply))
        if self.wait_for_stage(0x15) != make_handshake_report(0x15, b""):
            raise ValueError("RB-DMX1 rejected the startup response")

    def start(self) -> None:
        """Start the open device and configure DMX timing.

        Each stage (0x13, 0x15) has a separate three-second timeout.
        TimeoutError identifies the missing stage. Invalid replies can raise
        ValueError. Both start() and send() raise RuntimeError after close()
        and OSError on a failed or short 65-byte HIDAPI write.
        """
        self._handshake()
        time.sleep(0.24)
        self.write(b"\0" + DMX_CONFIGURATION)
        time.sleep(REPORT_PERIOD)
        status("RB-DMX1 startup acknowledged; DMX timing configured")

    def send(self, channels: bytes) -> None:
        """Write one frame in nine blocks, stopping at the first error.

        A short write raises OSError with the actual byte count. Each HIDAPI
        buffer includes a zero report ID plus 64 report bytes. A closed
        device raises RuntimeError on write. See docs/python-api.md for recovery.
        """
        for report in encode_reports(channels):
            self.write(report)

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def __enter__(self) -> Device:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
