"""DMX output configuration and HIDAPI report encoding."""

from collections.abc import Iterator

REPORT_PERIOD = 0.012
DMX_CONFIGURATION = bytes.fromhex("001001000100b000140000000c").ljust(64, b"\0")


def encode_reports(channels: bytes) -> Iterator[bytes]:
    """Encode a frame of 1 to 512 channel values as HIDAPI reports."""
    if not 1 <= len(channels) <= 512:
        raise ValueError("A DMX frame must contain 1 to 512 channel values")
    slots = (b"\0" + channels).ljust(9 * 58, b"\0")
    for block in range(9):
        # HIDAPI expects a leading report ID, which is absent on USB.
        yield bytes((0, 0, 0x11, block + 1, 0, 9, 0)) + slots[block * 58 : (block + 1) * 58]
