"""Exercise the receive loop without real sockets, USB traffic or delays."""

from unittest.mock import MagicMock, call

import pytest

from rb_dmx1_artnet_bridge import REPORT_PERIOD, Device, bridge


def art_dmx(channels: bytes, universe: int = 258, *, sequence: int = 0) -> bytes:
    header = b"Art-Net\0\x00P\x00\x0e" + bytes([sequence, 0])
    return header + universe.to_bytes(2, "little") + len(channels).to_bytes(2, "big") + channels


@pytest.fixture
def receiver(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    receiver = MagicMock()
    socket_module = MagicMock()
    socket_module.socket.return_value.__enter__.return_value = receiver
    monkeypatch.setattr(bridge, "socket", socket_module)
    return receiver


@pytest.fixture
def device(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    device = MagicMock(spec=Device)
    monkeypatch.setattr(bridge, "Device", MagicMock(return_value=device))
    return device


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    fake_time = MagicMock()
    fake_time.monotonic.return_value = 0.0
    monkeypatch.setattr(bridge, "time", fake_time)
    return fake_time


def test_idle_timeout_sends_blackout_and_exits(
    receiver: MagicMock, device: MagicMock, clock: MagicMock
) -> None:
    channels = bytes((127, 255))
    receiver.recv.side_effect = [art_dmx(channels), BlockingIOError, BlockingIOError]

    def expire_input(delay: float) -> None:
        assert delay == pytest.approx(0.012)
        clock.monotonic.return_value = 1.001

    clock.sleep.side_effect = expire_input
    bridge.run(258, exit_on_idle=True)

    receiver.bind.assert_called_once_with(("127.0.0.1", 6454))
    device.start.assert_called_once()
    assert device.send.call_args_list == [call(channels), call(bytes(512))]
    device.close.assert_called_once()


def test_startup_timeout_without_matching_data(
    receiver: MagicMock, device: MagicMock, clock: MagicMock
) -> None:
    receiver.recv.side_effect = [TimeoutError, art_dmx(bytes(2), universe=0)]
    clock.monotonic.side_effect = [0, 0, 1, 15]

    bridge.run(258, exit_on_idle=True)

    assert receiver.recv.call_count == 2
    device.start.assert_not_called()
    device.send.assert_not_called()
    device.close.assert_called_once()


def test_latest_frame_wins_and_input_recovers_after_blackout(
    receiver: MagicMock, device: MagicMock, clock: MagicMock
) -> None:
    receiver.recv.side_effect = [
        art_dmx(b"ab"),
        art_dmx(b"cd"),
        art_dmx(b"ef", universe=0),
        BlockingIOError,
        BlockingIOError,
        BlockingIOError,
        art_dmx(b"gh"),
        BlockingIOError,
        KeyboardInterrupt,
    ]

    def advance_after_frame(delay: float) -> None:
        clock.monotonic.return_value += 1.1

    clock.sleep.side_effect = advance_after_frame

    bridge.run(258)

    device.start.assert_called_once()
    assert device.send.call_args_list == [
        call(b"cd"),
        call(bytes(512)),
        call(bytes(512)),
        call(b"gh"),
        call(bytes(512)),
    ]
    device.close.assert_called_once()


def test_slow_input_reschedules_next_frame_instead_of_sending_a_burst(
    receiver: MagicMock, device: MagicMock, clock: MagicMock
) -> None:
    receiver.recv.side_effect = [art_dmx(b"ab"), BlockingIOError, KeyboardInterrupt]
    # Processing the first frame took longer than one 12 ms report period.
    clock.monotonic.side_effect = [0, 0, 0.1, 0.1]

    bridge.run(258)

    clock.sleep.assert_called_once_with(pytest.approx(0.012))
    assert device.send.call_args_list == [call(b"ab"), call(bytes(512))]


def test_queue_limit_and_arrival_order_ignore_sequence_numbers(
    receiver: MagicMock, device: MagicMock, clock: MagicMock
) -> None:
    # One startup packet, then 64 queued packets before the first write.
    receiver.recv.side_effect = [
        *(art_dmx(bytes([n, 0]), sequence=n) for n in range(66, 0, -1)),
        BlockingIOError,
        KeyboardInterrupt,
    ]

    bridge.run(258)

    assert device.send.call_args_list == [
        call(bytes([2, 0])),
        call(bytes([1, 0])),
        call(bytes(512)),
    ]


def test_queued_frames_share_one_deadline_per_nine_hid_reports(
    receiver: MagicMock, hid_api: MagicMock, clock: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Replay the four output cycles in the bridge guide, then interrupt."""
    monkeypatch.setattr(Device, "start", lambda self: None)
    receiver.recv.side_effect = [
        art_dmx(bytes(2)),
        art_dmx(bytes([20, 0]), sequence=44),
        art_dmx(bytes([30, 0]), sequence=43),
        art_dmx(bytes([50, 0]), universe=0),
        BlockingIOError,
        BlockingIOError,
        art_dmx(bytes([40, 0]), sequence=43),
        BlockingIOError,
        art_dmx(bytes([40, 0]), sequence=44),
        BlockingIOError,
        KeyboardInterrupt,
    ]
    reports: list[bytes] = []
    starts: list[float] = []

    def advance(seconds: float) -> None:
        clock.monotonic.return_value += seconds

    def write(report: bytes) -> int:
        if report[3] == 1:
            starts.append(clock.monotonic.return_value)
        reports.append(report)
        advance(0.003 / 9)  # Simulate 3 ms of USB work per frame.
        return len(report)

    hid_api.device.return_value.write.side_effect = write
    clock.sleep.side_effect = advance
    bridge.run(258)

    # The interrupt sends one final blackout without another sleep.
    assert starts == pytest.approx([0, 0.012, 0.024, 0.036, 0.048])
    assert [entry.args[0] for entry in clock.sleep.call_args_list] == pytest.approx(
        [REPORT_PERIOD - 0.003] * 4
    )
    assert [report[3] for report in reports] == list(range(1, 10)) * 5
    assert [report[8] for report in reports[::9]] == [30, 30, 40, 40, 0]
    assert reports[18:27] == reports[27:36]


def test_interrupt_before_first_frame_closes_device_without_writing(
    receiver: MagicMock, device: MagicMock, clock: MagicMock
) -> None:
    receiver.recv.side_effect = KeyboardInterrupt

    bridge.run(258)

    device.send.assert_not_called()
    device.close.assert_called_once()
    clock.sleep.assert_not_called()
