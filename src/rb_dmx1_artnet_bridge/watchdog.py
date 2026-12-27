"""Keep a single CLI worker alive, even if a native driver stops responding."""

import multiprocessing
import sys
import time
from contextlib import suppress

from .bridge import _serve
from .diagnostics import report

if sys.platform == "win32":
    from multiprocessing.connection import PipeConnection as Connection
else:
    from multiprocessing.connection import Connection

# Both startup reads can take three seconds each, plus device configuration.
_WATCHDOG_TIMEOUT = 10.0


def _worker(universe: int, sender: Connection) -> None:
    next_beat = 0.0

    def heartbeat() -> None:
        nonlocal next_beat
        now = time.monotonic()
        if now >= next_beat:
            try:
                sender.send_bytes(b".")
            except OSError as error:
                # The supervisor closed its end. Use the normal blackout path.
                raise KeyboardInterrupt from error
            next_beat = now + 0.25

    with sender:
        _serve(universe, False, heartbeat)
        with suppress(OSError):
            sender.send_bytes(b"stop")


def _monitor(reader: Connection) -> None:
    # Only the actual receive/output loop can renew this deadline.
    deadline = time.monotonic() + _WATCHDOG_TIMEOUT
    while time.monotonic() < deadline:
        if reader.poll(0.25):
            if reader.recv_bytes() == b"stop":
                return
            deadline = time.monotonic() + _WATCHDOG_TIMEOUT
    raise TimeoutError("No bridge progress for 10 s")


def _watch_once(universe: int) -> None:
    context = multiprocessing.get_context("spawn")
    reader, sender = context.Pipe(duplex=False)
    with reader, sender:
        process = context.Process(target=_worker, args=(universe, sender))
        try:
            process.start()
            sender.close()
            _monitor(reader)
        except EOFError as error:
            raise RuntimeError("Bridge worker disconnected") from error
        finally:
            # Give an interrupt or broken pipe time to trigger a blackout.
            reader.close()
            if process.pid is not None:
                process.join(timeout=1.0)
                if process.is_alive():
                    process.kill()
                    process.join()
            code = process.exitcode
            process.close()
    if code != 0:
        raise RuntimeError(f"Bridge worker exited with code {code}")


def supervise(universe: int) -> None:
    """Restart failed workers, never running two USB writers at once."""
    try:
        while True:
            try:
                _watch_once(universe)
                return
            except Exception as error:
                report(f"Watchdog: {error}. Restarting in 1 s", error=True)
                time.sleep(1.0)
    except KeyboardInterrupt:
        return
