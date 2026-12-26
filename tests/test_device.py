"""HIDAPI discovery, transport and cleanup without real USB access."""

from unittest.mock import MagicMock

import pytest

from rb_dmx1_artnet_bridge import Device


@pytest.mark.parametrize("path", [b"unit-a", b"unit-b"])
def test_open_by_model_and_interface_regardless_of_serial(hid_api: MagicMock, path: bytes) -> None:
    hid_api.enumerate.return_value = [
        {"interface_number": 0, "path": b"other-interface"},
        {"interface_number": 2, "path": path, "serial_number": path.decode()},
        {"interface_number": 2, "path": path, "usage_page": 1},
    ]
    with Device():
        hid_api.enumerate.assert_called_once_with(0x2B73, 0x0022)
        hid_api.device.return_value.open_path.assert_called_once_with(path)
    hid_api.device.return_value.close.assert_called_once()


def test_single_path_without_interface_number(hid_api: MagicMock) -> None:
    hid_api.enumerate.return_value = [{"interface_number": -1, "path": b"unique"}]
    with Device():
        hid_api.device.return_value.open_path.assert_called_once_with(b"unique")


@pytest.mark.parametrize(
    "numbers",
    [[], [0, 1], [2, 2], [-1, -1], [0, -1]],
    ids=["missing", "wrong-interface", "multiple-units", "ambiguous", "mixed-unknown"],
)
def test_refuse_missing_or_ambiguous_interface(hid_api: MagicMock, numbers: list[int]) -> None:
    hid_api.enumerate.return_value = [
        {"interface_number": number, "path": bytes([index])} for index, number in enumerate(numbers)
    ]
    with pytest.raises(RuntimeError, match="Expected one RB-DMX1"):
        Device()
    hid_api.device.assert_not_called()


def test_open_error_explains_permissions(hid_api: MagicMock) -> None:
    hid_api.device.return_value.open_path.side_effect = OSError("open failed")
    with pytest.raises(OSError, match="permissions"):
        Device()


def test_send_writes_all_blocks_in_order(hid_api: MagicMock) -> None:
    with Device() as device:
        device.send(b"\xff")
    reports = [entry.args[0] for entry in hid_api.device.return_value.write.call_args_list]
    assert all(len(report) == 65 and report[0] == 0 for report in reports)
    assert [report[3] for report in reports] == list(range(1, 10))
    assert b"".join(report[7:] for report in reports) == b"\0\xff" + bytes(520)


@pytest.mark.parametrize(("result", "message"), [(-1, "disconnected"), (64, "Short HID write")])
def test_failed_write_aborts_frame(hid_api: MagicMock, result: int, message: str) -> None:
    handle = hid_api.device.return_value
    handle.write.side_effect = None
    handle.write.return_value = result
    handle.error.return_value = "disconnected"
    with Device() as device, pytest.raises(OSError, match=message):
        device.send(b"\x01")
    handle.write.assert_called_once()
    handle.close.assert_called_once()


def test_close_is_idempotent(hid_api: MagicMock) -> None:
    device = Device()
    device.close()
    device.close()
    hid_api.device.return_value.close.assert_called_once()
    with pytest.raises(RuntimeError, match="^The RB-DMX1 device is closed$"):
        device.start()
    with pytest.raises(RuntimeError, match="^The RB-DMX1 device is closed$"):
        device.send(b"\0")
    hid_api.device.return_value.write.assert_not_called()
