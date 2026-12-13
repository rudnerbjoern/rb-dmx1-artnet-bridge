"""Forward the latest valid ArtDmx frame at the device's output cadence."""

import socket
import time

from .artnet import ARTNET_PORT, decode_dmx
from .device import Device
from .protocol import REPORT_PERIOD

INPUT_TIMEOUT = 1.0
BLACKOUT = bytes(512)


def run(universe: int, exit_on_idle: bool = False) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("127.0.0.1", ARTNET_PORT))
        device = Device()
        print(f"Listening on 127.0.0.1:{ARTNET_PORT}, Art-Net universe {universe}", flush=True)
        receiver.settimeout(0.1)
        startup_deadline = time.monotonic() + 15
        channels = None
        try:
            while True:
                if channels is None:
                    if exit_on_idle and time.monotonic() >= startup_deadline:
                        return
                    try:
                        channels = decode_dmx(receiver.recv(2048), universe)
                    except TimeoutError:
                        continue
                    if channels is None:
                        continue
                    device.start()
                    next_report = last_packet = time.monotonic()
                    receiver.setblocking(False)
                    print(f"Received ArtDmx with {len(channels)} channels", flush=True)

                # Keep the HID cadence independent of Art-Net packet arrival.
                for _ in range(64):
                    try:
                        decoded = decode_dmx(receiver.recv(2048), universe)
                    except BlockingIOError:
                        break
                    if decoded is not None:
                        channels = decoded
                        last_packet = time.monotonic()

                now = time.monotonic()
                if now - last_packet >= INPUT_TIMEOUT:
                    # Keep the active HID session alive. The device can ignore a
                    # second startup handshake while it is still outputting DMX.
                    channels = BLACKOUT
                    if exit_on_idle:
                        device.send(channels)
                        return
                device.send(channels)
                next_report += REPORT_PERIOD
                if next_report <= now:
                    next_report = now + REPORT_PERIOD
                time.sleep(max(0, next_report - time.monotonic()))
        except KeyboardInterrupt:
            if channels is not None:
                device.send(BLACKOUT)
        finally:
            device.close()
