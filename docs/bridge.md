# Install and run RB-DMX1 Art-Net Bridge

Use the CLI to forward **one** local ArtDmx stream to **one** Pioneer DJ
RB-DMX1. Run the sender and bridge on the same host. The bridge has no
remote listener, device selector, virtual output or hardware-free run mode.
After installation, CLI help and [packet decoding](artnet.md) work offline
without USB hardware.

## Install on Windows with PowerShell

Use Python 3.11 or newer. From a writable directory, run the virtual
environment's interpreter directly to avoid activation policy issues.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install rb-dmx1-artnet-bridge
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m rb_dmx1_artnet_bridge --help
```

## Install on macOS or Linux

Use Python 3.11 or newer with venv and pip available.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install rb-dmx1-artnet-bridge
.venv/bin/python -m pip check
.venv/bin/python -m rb_dmx1_artnet_bridge --help
```

## Check HIDAPI and the Python environment

The package requires `hidapi>=0.16.0`. Its Python import is `hid`.
Use the same interpreter for pip and your script. To use the short commands
below, activate the environment with `.\.venv\Scripts\Activate.ps1` in
PowerShell or `. .venv/bin/activate` in a POSIX shell. Alternatively, keep
using the full interpreter path with `-m rb_dmx1_artnet_bridge`.

```python
import sys
from importlib.metadata import version

import hid

print(sys.executable)
print(version("rb-dmx1-artnet-bridge"), version("hidapi"))
print(hid.__file__)
```

This checks installation and import without enumerating USB devices.
Even CLI help imports the binding. For import errors check `python -m pip show
hidapi` in that environment and whether a compatible build exists for your
Python version and operating system. Windows, macOS and Linux are project
targets. Automated tests on those systems simulate USB. Actual device access
depends on the HID backend, permissions and device availability.

## Start the CLI on one Art-Net Port-Address

Connect one RB-DMX1 via USB, close other software using the adapter and
disconnect the DMX output cable for initial checks. In an activated environment
start the bridge first, then [send ArtDmx](artnet.md) to `127.0.0.1:6454`.

```sh
rb-dmx1-artnet-bridge --universe 0
```

`--universe` takes the full decimal Port-Address. For Net 1, Sub-Net 2,
Universe 3, use `--universe 291` because `(1 << 8) | (2 << 4) | 3 = 291`.
The [ArtDmx sender](artnet.md) writes `\x23\x01` at offsets 14 and 15.

`python -m rb_dmx1_artnet_bridge` runs the same CLI. To stop automatically
on idle input on address 291, use the following command separately.
It keeps running as long as valid matching input continues.

```sh
python -m rb_dmx1_artnet_bridge --universe 291 --exit-on-idle
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--universe N` | `0` | Decimal Art-Net Port-Address from 0 to 32767 inclusive. |
| `--exit-on-idle` | Off | Run one session without retries or a watchdog. Stop after 15 seconds waiting for the first match or after a one-second signal timeout during output. |
| `-h`, `--help` | Off | Print usage without opening a socket or USB device. |

Normal completion and help exit with status 0. Invalid arguments such as
`--universe 32768` print usage and exit with 2. In single-session mode the CLI reports `OSError`
(including `TimeoutError`), `RuntimeError` and `ValueError` from `run` on
stderr and exits with 1. For exception handling in your application see the
[Python API](python-api.md).

## From Listening to the first USB frame

1. The bridge binds an IPv4 UDP socket to `127.0.0.1:6454` and opens the HID
   path. Both steps must succeed before `Listening` appears.
2. While waiting it checks input with a 0.1-second socket timeout. Malformed
   packets and other addresses are ignored. No DMX frames are written yet.
3. The first matching packet triggers `Device.start()`. The device must reply
   at stages `0x13` and `0x15`, each with a three-second wait deadline. After
   acknowledgement, the bridge waits 240 ms, writes the DMX configuration
   and waits another 12 ms.
4. Look for `RB-DMX1 startup acknowledged` and then `Received ArtDmx`.
   The latter gives the first accepted channel count. It appears before the
   first frame write and cannot confirm physical DMX output.

## Frame rate, queueing and signal loss

### Which queued ArtDmx frame wins?

The CLI and Python `run()` send the **last valid matching frame read** at
a target cadence of 12 ms per frame. After the first match starts USB,
each cycle reads up to 64 queued UDP datagrams without blocking, including
before the first write. A malformed packet or a different Port-Address
counts toward that limit but leaves the selected levels and timer unchanged.
Further queued packets wait for the next cycle.

The bridge ignores the ArtDmx Sequence byte at offset 12. It neither sorts
packets nor drops duplicates based on that byte. A late packet can overwrite
a newer scene. Use one sender per Port-Address because levels from different
senders are never merged.

For example, assume the first match starts the device and the following
packets are read in order. Each row represents one output cycle.

| Target time after startup | Matching packets read (Sequence → channel 1) | Channel 1 sent |
| --- | --- | --- |
| 0 ms | 44 → 20, then 43 → 30 | 30, despite the lower sequence number |
| 12 ms | None | 30, the previous level repeats |
| 24 ms | 43 → 40 | 40, even with a repeated sequence number |
| 36 ms | 44 → 40 | 40, with the same HID bytes as at 24 ms |

### How REPORT_PERIOD sets the HID report cadence

`REPORT_PERIOD = 0.012` seconds sets the target interval between complete
frames (about 83.3 frames/s on the host). Each `Device.send()` writes nine
HID reports back to back. **HID reports carry no sequence numbers.** The
block index runs from 1 to 9 and starts at 1 again for every frame.

The loop advances a monotonic deadline by one period per frame and sleeps
only for the time left after writing. For example, 3 ms of work leaves
about 9 ms to sleep. If the next deadline was already due at the pre-write
check, the loop schedules it one period from that check. If the write itself
runs past the deadline, the sleep can be zero. USB and OS delays can change
the actual interval. The target does not measure physical DMX refresh.

Check offline that changing only ArtDmx Sequence leaves all nine HIDAPI
buffers identical. The fourth byte of each buffer is its block index.

```python
from rb_dmx1_artnet_bridge import REPORT_PERIOD, decode_dmx, encode_reports


def reports_for(sequence: int) -> list[bytes]:
    # Port-Address 0, two channels at levels 40 and 0.
    packet = bytearray.fromhex("41 72 74 2d 4e 65 74 00 00 50 00 0e 00 00 00 00 00 02 28 00")
    packet[12] = sequence
    channels = decode_dmx(bytes(packet), 0)
    assert channels == bytes([40, 0])
    return list(encode_reports(channels))


assert REPORT_PERIOD == 0.012
reports = reports_for(43)
assert reports == reports_for(44)
assert [report[3] for report in reports] == list(range(1, 10))
```

### Signal loss and recovery

Keep transmitting even when levels stay constant. A sender at 25 frames/s
can send every 40 ms. The bridge repeats the last matching frame between
packets until `INPUT_TIMEOUT` (1.0 second) elapses.

| Event | Default behavior | With `--exit-on-idle` |
| --- | --- | --- |
| No matching input since opening | Keep waiting without startup or writes | Return after about 15 seconds without writing |
| Matching input stops during output | On timeout, keep sending 512 zero channels each cycle | Send one zero frame on timeout and return |
| Matching input resumes after blackout | Resume on the same USB session without a second startup | Restart the process if it already exited |

The initial signal timer starts after USB startup. Only valid matching
packets refresh it. The loop checks elapsed time after reading pending
packets, so timing depends on when it processes input.

## Automatic recovery

Use the default CLI for continuous output. Keep the sender streaming even if
the levels do not change. Only one worker owns the socket and USB handle.

| Fault | What happens in continuous mode |
| --- | --- |
| Malformed or unrelated UDP packet | Ignore it without extending the signal timeout. |
| Unexpected decoder exception | Skip that packet. Three consecutive exceptions trigger a session reset. |
| One failed frame write | Start again at block 1 on the next output cycle using the latest levels or blackout if input has expired. |
| Two consecutive failed frames or a receive error | Attempt a blackout if startup completed, close USB and UDP, then retry after one second. |
| Port busy, adapter missing or ambiguous, or startup failure | Wait one second after each failure and retry the full session without an attempt limit. |
| Unexpected worker exit or ten seconds without progress | The CLI watchdog replaces the worker after it has stopped. A blocked worker gets one second to exit before forced termination. The restart delay is one second. |

During ordinary signal loss, blackout and recovery use the **same** USB session.
After a reset the bridge discards saved levels and the old socket queue. It
waits for a fresh matching packet before starting the new USB session. Watch
stderr for `Bridge reset` and `Watchdog` messages. Repeated messages mean
the fault still needs attention. Normal input waits and retry delays are
healthy activity for the watchdog.

The watchdog cannot restore power, recover an unresponsive operating system
or restart itself if the supervisor exits. A disconnected adapter or a forced
stop can leave the last output in effect. Before a show, check actual DMX
output and each fixture's signal-loss behavior with the intended rig.
Use independent controls wherever a blackout must be guaranteed.

## Shutdown and troubleshooting

Press Ctrl+C to stop, including during retries. Before USB startup completes,
the bridge closes without sending a frame. During output it attempts one blackout. The loop
closes the device in `finally` and the socket context releases the port.
A write failure, unplug or forced termination can prevent blackout. Do not
rely on process termination to put fixtures in a particular state.

| Symptom | Check or action |
| --- | --- |
| Bind error or address already in use | Stop any other listener on UDP 6454. A sender can use an ephemeral source port. Changing `--universe` does not change the socket. |
| `Expected one RB-DMX1 HID interface` | Check USB connection and [interface selection](python-api.md). Leave one matching adapter connected. |
| `Cannot open RB-DMX1` | Close other controller software. Verify that your account can open the selected HID device, including device permissions on Linux. |
| Stuck at `Listening` | Check IPv4 loopback, destination port, Port-Address and even payload length. Try the [Python sender](artnet.md) alone. |
| `did not return startup stage` or rejected response | Check USB connectivity and competing access. Close the session and retry with one RB-DMX1. A startup timeout is independent of Art-Net idle timeouts. |
| `Short HID write` or `HID write failed` | Treat the frame as incomplete. Check the cable, power and USB access. The default CLI retries automatically. |
| Lights go dark on an unchanged scene | Send full frames continuously. A change-only sender can leave a gap of one second and trigger blackout. Also verify fixture addresses and output with a receiver. |

## Hardware-free tests and hardware limits

From a repository checkout with uv, run `uv run --locked pytest` for the
simulated suite. It exercises datagrams, timing, HID calls and documentation
examples. An optional USB check requires a single connected adapter with
the DMX cable disconnected and all other clients closed. Only then run
`uv run --locked pytest --hardware -m hardware -v`. It uses simulated
Art-Net input and sends zeros over real USB. A physical DMX receiver is
needed to check the output waveform, channel levels or refresh rate.
