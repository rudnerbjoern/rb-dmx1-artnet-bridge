"""Opt-in USB test. Disconnect the DMX cable before running with --hardware."""

from unittest.mock import MagicMock, call

import pytest

from rb_dmx1_artnet_bridge import INPUT_TIMEOUT, REPORT_PERIOD, Device, bridge

pytestmark = pytest.mark.hardware


def test_output_resumes_in_one_usb_session(monkeypatch: pytest.MonkeyPatch) -> None:
    # Simulate only the sender and socket. Short frames distinguish input from
    # the 512-channel blackout while keeping every physical channel at zero.
    header = b"Art-Net\0\x00P\x00\x0e\x00\x00\x00\x00"
    socket_module = MagicMock()
    receiver = socket_module.socket.return_value.__enter__.return_value
    idle_cycles = int(INPUT_TIMEOUT / REPORT_PERIOD) + 3
    receiver.recv.side_effect = [
        header + b"\x00\x02" + bytes(2),
        *([BlockingIOError] * idle_cycles),
        header + b"\x00\x04" + bytes(4),
        BlockingIOError,
        KeyboardInterrupt,
    ]
    monkeypatch.setattr(bridge, "socket", socket_module)

    with Device() as hardware:
        observed = MagicMock(wraps=hardware)
        monkeypatch.setattr(bridge, "Device", lambda: observed)
        bridge.run(0)

    observed.start.assert_called_once()
    observed.close.assert_called_once()
    frames = observed.send.call_args_list
    assert frames[0] == call(bytes(2))
    assert frames[-3:] == [call(bytes(512)), call(bytes(4)), call(bytes(512))]
