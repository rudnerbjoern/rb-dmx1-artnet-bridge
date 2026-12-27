"""Forward the latest valid ArtDmx frame at the device's output cadence."""

import socket
import time
from collections.abc import Callable

from .artnet import ARTNET_PORT, decode_dmx
from .device import Device
from .diagnostics import report
from .protocol import REPORT_PERIOD

INPUT_TIMEOUT = 1.0
BLACKOUT = bytes(512)
# Winsock raises WSAEMSGSIZE if recv cannot fit the entire datagram.
_MAX_UDP_PAYLOAD = 65_535 - 20 - 8  # IPv4 length minus IPv4 and UDP headers


def run(universe: int, exit_on_idle: bool = False) -> None:
    """Forward one Art-Net Port-Address until interrupted.

    Continuous operation retries failed sessions indefinitely. The explicit
    exit_on_idle mode runs a single session and propagates transport errors.
    """
    _serve(universe, exit_on_idle, lambda: None)


def _serve(universe: int, exit_on_idle: bool, heartbeat: Callable[[], None]) -> None:
    try:
        while True:
            heartbeat()
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
                    receiver.bind(("127.0.0.1", ARTNET_PORT))
                    _session(receiver, universe, exit_on_idle, heartbeat)
                return
            except Exception as error:
                if exit_on_idle:
                    raise
                report(
                    f"Bridge reset: {type(error).__name__}: {error}. Retrying in 1 s", error=True
                )
                time.sleep(1.0)
    except KeyboardInterrupt:
        return


def _session(
    receiver: socket.socket, universe: int, exit_on_idle: bool, heartbeat: Callable[[], None]
) -> None:
    # A new socket discards the previous session's backlog. Never replay a
    # cached scene after reconnecting, even if a partial USB write failed.
    channels = None
    started = False
    write_failed = False
    decode_failures = 0

    def receive() -> bytes | None:
        nonlocal decode_failures
        packet = receiver.recv(_MAX_UDP_PAYLOAD)
        try:
            decoded = decode_dmx(packet, universe)
        except Exception as error:
            # Malformed packets normally return None. Repeated exceptions
            # indicate a broken decoder, not ordinary unrelated traffic.
            decode_failures += 1
            if decode_failures >= 3:
                raise
            if decode_failures == 1:
                report(f"Skipping ArtDmx packet: {error}", error=True)
            return None
        decode_failures = 0
        return decoded

    device = Device()
    try:
        receiver.settimeout(0.1)
        report(f"Listening on 127.0.0.1:{ARTNET_PORT}, Art-Net universe {universe}")
        startup_deadline = time.monotonic() + 15
        while True:
            heartbeat()
            if channels is None:
                if exit_on_idle and time.monotonic() >= startup_deadline:
                    return
                try:
                    channels = receive()
                except TimeoutError:
                    continue
                if channels is None:
                    continue
                device.start()
                started = True
                next_report = last_packet = time.monotonic()
                receiver.setblocking(False)
                report(f"Received ArtDmx with {len(channels)} channels")

            # The last matching packet read wins, regardless of Sequence.
            for _ in range(64):
                try:
                    decoded = receive()
                except BlockingIOError:
                    break
                if decoded is not None:
                    channels = decoded
                    last_packet = time.monotonic()

            now = time.monotonic()
            if now - last_packet >= INPUT_TIMEOUT:
                channels = BLACKOUT
                if exit_on_idle:
                    device.send(channels)
                    return
            try:
                device.send(channels)
                write_failed = False
            except Exception as error:
                if write_failed or exit_on_idle:
                    raise
                # Retry from block one at the next deadline, using fresh input.
                write_failed = True
                report(f"Frame failed: {error}. Retrying next frame", error=True)

            next_report += REPORT_PERIOD
            if next_report <= now:
                next_report = now + REPORT_PERIOD
            time.sleep(max(0, next_report - time.monotonic()))
    except (Exception, KeyboardInterrupt):
        if started:
            try:
                device.send(BLACKOUT)
            except Exception as error:
                report(f"Blackout failed: {error}", error=True)
        raise
    finally:
        try:
            device.close()
        except Exception as error:
            report(f"USB close failed: {error}", error=True)
