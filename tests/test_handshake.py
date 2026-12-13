"""Validate startup messages and handle cleanup with a fixed challenge."""

from unittest.mock import MagicMock, call, patch

import pytest

from rb_dmx1_artnet_bridge import REPORT_PERIOD, Device, handshake_response
from rb_dmx1_artnet_bridge.handshake import HANDSHAKE_HEADER
from rb_dmx1_artnet_bridge.protocol import DMX_CONFIGURATION

# Fixed test vector with host seed 0001020304050607 and device seed 12345678.
CHALLENGE = bytes.fromhex(
    "00f001000100 1329 010b50696f6e656572444a02085242444d5831"
    "040a 07010f0d060c0c02 030a 0102030405060708"
).ljust(64, b"\0")
RESPONSE = bytes.fromhex(
    "00f001000100 1438 010b50696f6e656572444a020b72656b6f7264626f78"
    "040a 0203060501090b0a 0516 090300020d050e0607090e0d000a090e0e0d0703"
).ljust(64, b"\0")
ACK = bytes.fromhex("00f001000100 1502").ljust(64, b"\0")


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (b"", "format"),
        (CHALLENGE[:46], "challenge"),
        (CHALLENGE[:39] + b"\x10" + CHALLENGE[40:], "challenge"),
        (CHALLENGE[:29] + bytes(8) + CHALLENGE[37:], "authenticate"),
    ],
    ids=["empty", "truncated-seed", "invalid-nibble", "wrong-digest"],
)
def test_invalid_handshake(reply: bytes, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        handshake_response(bytes(range(8)), reply)


def test_startup_and_configuration(hid_api: MagicMock) -> None:
    handle = hid_api.device.return_value
    handle.read.side_effect = [[], list(CHALLENGE), list(ACK)]
    with (
        Device() as device,
        patch("secrets.token_bytes", return_value=bytes(range(8))) as random_bytes,
        patch("time.sleep") as sleep,
    ):
        device.start()
        random_bytes.assert_called_once_with(8)
        writes = handle.write.call_args_list
        assert len(writes) == 3
        assert writes[0].args[0].startswith(b"\0" + HANDSHAKE_HEADER + b"\x12")
        assert writes[1] == call(b"\0" + RESPONSE)
        assert writes[2] == call(b"\0" + DMX_CONFIGURATION)
        assert sleep.call_args_list == [call(0.24), call(REPORT_PERIOD)]
    handle.close.assert_called_once()


def test_rejected_startup_never_configures_output(hid_api: MagicMock) -> None:
    handle = hid_api.device.return_value
    handle.read.side_effect = [list(CHALLENGE), list(ACK[:-1] + b"\x01")]
    with (
        pytest.raises(ValueError, match="rejected"),
        Device() as device,
        patch("secrets.token_bytes", return_value=bytes(range(8))),
    ):
        device.start()
    assert handle.write.call_count == 2
    handle.close.assert_called_once()


def test_startup_timeout_never_uses_blocking_zero_timeout(hid_api: MagicMock) -> None:
    handle = hid_api.device.return_value
    handle.read.side_effect = [list(ACK), []]
    with Device() as device, patch("rb_dmx1_artnet_bridge.device.time") as clock:
        clock.monotonic.side_effect = [0, 0, 2.9999, 3]
        with pytest.raises(TimeoutError, match="0x13"):
            device.wait_for_stage(0x13)
    assert handle.read.call_args_list == [call(64, 3000), call(64, 1)]


def test_read_failure_closes_device(hid_api: MagicMock) -> None:
    handle = hid_api.device.return_value
    handle.read.side_effect = OSError("read error")
    with pytest.raises(OSError, match="read error"), Device() as device:
        device.start()
    handle.close.assert_called_once()
