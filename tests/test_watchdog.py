"""Supervise worker progress without actually spawning or opening a device."""

import multiprocessing
from collections.abc import Callable
from unittest.mock import MagicMock, call

import pytest

from rb_dmx1_artnet_bridge import watchdog


@pytest.fixture
def context(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    spawn = MagicMock()
    monkeypatch.setattr(multiprocessing, "get_context", spawn)
    ctx: MagicMock = spawn.return_value
    ctx.Pipe.return_value = (MagicMock(), MagicMock())
    ctx.Process.return_value.is_alive.return_value = False
    ctx.Process.return_value.exitcode = 0
    return ctx


def test_progress_extends_deadline_and_requested_stop_does_not_restart(
    context: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader, sender = context.Pipe.return_value
    reader.poll.side_effect = [True, False, True]
    reader.recv_bytes.side_effect = [b".", b"stop"]
    clock = MagicMock()
    clock.monotonic.side_effect = [0, 0, 6, 9, 12]
    monkeypatch.setattr(watchdog, "time", clock)

    watchdog.supervise(291)

    context.Process.assert_called_once_with(target=watchdog._worker, args=(291, sender))
    process = context.Process.return_value
    process.join.assert_called_once_with(timeout=1.0)
    process.kill.assert_not_called()
    process.close.assert_called_once()
    clock.sleep.assert_not_called()


def test_stalled_worker_is_reaped_before_restarting(
    context: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader, _ = context.Pipe.return_value
    reader.recv_bytes.return_value = b"stop"
    process = context.Process.return_value
    process.is_alive.side_effect = [True, False]
    clock = MagicMock()
    clock.monotonic.side_effect = [0, 11, 12, 12]
    monkeypatch.setattr(watchdog, "time", clock)

    watchdog.supervise(0)

    assert process.method_calls == [
        call.start(),
        call.join(timeout=1.0),
        call.is_alive(),
        call.kill(),
        call.join(),
        call.close(),
        call.start(),
        call.join(timeout=1.0),
        call.is_alive(),
        call.close(),
    ]
    clock.sleep.assert_called_once_with(1.0)


def test_failed_launch_without_pid_releases_process_and_retries(
    context: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    failed = MagicMock(pid=None, exitcode=None)
    failed.start.side_effect = OSError("cannot start")
    replacement = context.Process.return_value
    context.Process.side_effect = [failed, replacement]
    reader, _ = context.Pipe.return_value
    reader.recv_bytes.return_value = b"stop"
    clock = MagicMock()
    clock.monotonic.return_value = 0.0
    clock.sleep.side_effect = [None, KeyboardInterrupt]
    monkeypatch.setattr(watchdog, "time", clock)

    watchdog.supervise(291)

    assert failed.method_calls == [call.start(), call.close()]
    clock.sleep.assert_called_once_with(1.0)
    replacement.start.assert_called_once()
    replacement.close.assert_called_once()


def test_lost_worker_and_nonzero_exit_retry_until_interrupt(
    context: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader, _ = context.Pipe.return_value
    reader.recv_bytes.side_effect = [EOFError, b"stop", KeyboardInterrupt]
    process = context.Process.return_value
    process.exitcode = 1
    clock = MagicMock()
    clock.monotonic.return_value = 0.0
    monkeypatch.setattr(watchdog, "time", clock)

    watchdog.supervise(0)

    assert process.start.call_count == 3
    assert clock.sleep.call_args_list == [call(1.0)] * 2


def test_worker_signals_progress_and_clean_stop_over_local_pipe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def serve(universe: int, exit_on_idle: bool, heartbeat: Callable[[], None]) -> None:
        heartbeat()

    monkeypatch.setattr(watchdog, "_serve", serve)
    reader, sender = multiprocessing.get_context("spawn").Pipe(duplex=False)
    with reader, sender:
        watchdog._worker(291, sender)
        assert sender.closed
        assert reader.recv_bytes() == b"."
        watchdog._monitor(reader)


def test_heartbeat_is_paced_and_broken_pipe_requests_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sender = MagicMock()
    sender.send_bytes.side_effect = [None, BrokenPipeError, BrokenPipeError]
    clock = MagicMock()
    clock.monotonic.side_effect = [0.0, 0.1, 0.25]
    monkeypatch.setattr(watchdog, "time", clock)

    def serve(universe: int, exit_on_idle: bool, heartbeat: Callable[[], None]) -> None:
        assert universe == 291
        assert not exit_on_idle
        heartbeat()
        heartbeat()
        sender.send_bytes.assert_called_once_with(b".")
        with pytest.raises(KeyboardInterrupt):
            heartbeat()

    monkeypatch.setattr(watchdog, "_serve", serve)
    watchdog._worker(291, sender)
    assert sender.send_bytes.call_args_list == [call(b"."), call(b"."), call(b"stop")]
